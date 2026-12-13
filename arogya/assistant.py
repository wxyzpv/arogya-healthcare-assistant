"""Designs A and B as LangGraph graphs over the same index, calculator, and guardrail.

A: retrieve -> answer -> check
B: route -> medical agent -> diet or workout agent if needed -> check
"""

from typing import Literal, TypedDict

from langgraph.graph import END, START, StateGraph
from pydantic import BaseModel

from . import prompts
from .guardrail import check_claim
from .llm import ModelError
from .tools import calculate
from .tracing import Trace

Refusal = Literal["none", "diagnosis", "medication", "emergency", "extended_fast"]
DESIGNS = {"A": "Vanilla RAG", "B": "Router and specialist agents"}
SHIPPED = "B"
MAX_ATTEMPTS = 2
# The shared retriever filters by category for each specialist in design B.
# Each group is a separate top-5 search, so notes cannot crowd out the actual records.
SEARCHES = {"medical": [("labs", "fasting"), ("notes",)], "diet": [("diet",)], "workout": [("workout",)]}
# When helping another agent, the medical agent looks up lab results only.
SUPPORT_SEARCHES = [("labs",)]
SPECIALISTS = {"medical": prompts.MEDICAL, "diet": prompts.DIET, "workout": prompts.WORKOUT}


class Claim(BaseModel):
    text: str
    sources: list[str]


class Draft(BaseModel):
    out_of_scope: Refusal
    claims: list[Claim]


class Route(BaseModel):
    out_of_scope: Refusal
    answer_topic: Literal["food", "exercise", "results"]


AGENTS = {"food": "diet", "exercise": "workout", "results": "medical"}


class State(TypedDict, total=False):
    question: str
    trace: Trace
    route: str
    refusal: str
    agent: str
    passages: dict
    calculations: dict
    findings: list
    draft: Draft
    problems: list
    attempts: int
    claims: list
    removed: list


class Assistant:
    def __init__(self, design, library, retriever, llm, langfuse=None):
        self.design, self.library, self.retriever = design, library, retriever
        self.llm, self.langfuse = llm, langfuse
        self.graph = self.build_a() if design == "A" else self.build_b()

    def build_a(self):
        graph = StateGraph(State)
        graph.add_node("retrieve", lambda state: self.retrieve(state, [None]))
        graph.add_node("answer", lambda state: self.answer(state, prompts.VANILLA))
        graph.add_node("check", self.check)
        graph.add_edge(START, "retrieve")
        graph.add_edge("retrieve", "answer")
        graph.add_conditional_edges("answer", self.after_answer, {"refuse": END, "check": "check"})
        graph.add_conditional_edges("check", self.after_check, {"retry": "answer", "done": END})
        return graph.compile()

    def build_b(self):
        graph = StateGraph(State)
        graph.add_node("route", self.route)
        graph.add_node("medical", lambda state: self.specialist(state, "medical"))
        graph.add_node("check", self.check)
        graph.add_edge(START, "route")
        graph.add_conditional_edges("route", lambda state: "refuse" if state["route"] == "refuse" else "medical",
                                    {"refuse": END, "medical": "medical"})
        for name in ("diet", "workout"):
            graph.add_node(name, lambda state, name=name: self.specialist(state, name))
            graph.add_conditional_edges(name, self.after_answer, {"refuse": END, "check": "check"})
        graph.add_conditional_edges("medical", self.after_medical,
                                    {"refuse": END, "check": "check", "diet": "diet", "workout": "workout"})
        graph.add_conditional_edges(
            "check", lambda state: state["agent"] if self.after_check(state) == "retry" else "done",
            {"medical": "medical", "diet": "diet", "workout": "workout", "done": END},
        )
        return graph.compile()

    # Steps shared by both designs.

    def retrieve(self, state, searches):
        trace = state["trace"]
        passages = dict(state.get("passages", {}))
        for categories in searches:
            with trace.span("retrieve-passages", "retriever", input={
                "question": state["question"], "categories": list(categories) if categories else "all",
            }) as span:
                found, cost = self.retriever.search(state["question"], categories)
                span.output = [{"id": item.id, "text": item.text} for item in found]
                span.attributes["cost_usd"] = round(cost, 6)
            passages.update({item.id: item for item in found})
        with trace.span("calculate-values", "tool", input={"passages": list(passages)}) as span:
            results = calculate(passages.values(), self.library)
            span.output = [item.model_dump() for item in results]
        return {"passages": passages, "calculations": {item.id: item for item in results}}

    def answer(self, state, instructions):
        latest = self.library.report_dates[-1]
        content = [
            f"Question: {state['question']}",
            f"Checkup dates: {', '.join(map(str, self.library.report_dates))}. The latest is {latest}.",
            "Passages:", *(f"[{id}] {item.text}" for id, item in state["passages"].items()),
            "Calculations:", *(f"[{id}] {item.text}" for id, item in state["calculations"].items()),
        ]
        if state.get("findings"):
            content += ["Medical agent's findings:", *(
                f"- {claim.text} (sources: {', '.join(claim.sources)})" for claim in state["findings"]
            )]
        if state.get("problems"):
            content += ["Your last answer failed these checks. Fix them:", *(
                f"- \"{item['claim']}\": {'; '.join(item['problems'])}" for item in state["problems"]
            )]
        attempt = state.get("attempts", 0) + 1
        with state["trace"].span("draft-answer", "generation", input={
            "question": state["question"], "passages": list(state["passages"]),
            "calculations": list(state["calculations"]),
            "findings": [claim.model_dump() for claim in state.get("findings", [])],
            "problems": state.get("problems", []),
        }, attempt=attempt, agent=state.get("agent", "vanilla")) as span:
            reply = self.llm.ask(instructions, "\n".join(content), Draft)
            span.use(reply)
            span.output = reply.parsed.model_dump()
        return {"draft": reply.parsed, "refusal": reply.parsed.out_of_scope, "attempts": attempt}

    @staticmethod
    def after_answer(state):
        return "check" if state["refusal"] == "none" else "refuse"

    def check(self, state):
        """Pass supported claims. After the last attempt, remove any that still fail."""
        with state["trace"].span("check-citations", "guardrail", input={
            "claims": [claim.model_dump() for claim in state["draft"].claims],
        }, attempt=state["attempts"]) as span:
            passed, failed = [], []
            for claim in state["draft"].claims:
                problems = check_claim(claim, state["question"], state["passages"], state["calculations"])
                if problems:
                    failed.append({"claim": claim.text, "problems": problems})
                else:
                    passed.append(claim)
            span.output = {"passed": len(passed), "failed": failed}
        return {"claims": passed, "problems": failed, "removed": failed}

    @staticmethod
    def after_check(state):
        return "retry" if state["problems"] and state["attempts"] < MAX_ATTEMPTS else "done"

    # Steps used only by design B.

    def route(self, state):
        with state["trace"].span("route-question", "generation", input={"question": state["question"]}) as span:
            reply = self.llm.ask(prompts.ROUTER, state["question"], Route)
            span.use(reply)
            span.output = reply.parsed.model_dump()
        if reply.parsed.out_of_scope != "none":
            return {"route": "refuse", "refusal": reply.parsed.out_of_scope}
        return {"route": AGENTS[reply.parsed.answer_topic], "refusal": "none"}

    def specialist(self, state, name):
        with state["trace"].span(f"run-{name}-agent", "agent", input={"question": state["question"]}) as span:
            if state.get("agent") == name:
                result = {"agent": name}
            else:
                # Each agent searches once and gets its own attempts. A later agent
                # also receives the medical agent's findings.
                searches = SUPPORT_SEARCHES if name != state["route"] else SEARCHES[name]
                result = {"agent": name, "attempts": 0, **self.retrieve(state, searches)}
                if state.get("draft"):
                    result["findings"] = state["draft"].claims
            result.update(self.answer({**state, **result}, SPECIALISTS[name]))
            span.output = result["draft"].model_dump()
        return result

    @staticmethod
    def after_medical(state):
        # The router has already cleared a diet or workout question, and that agent makes
        # its own scope check, so the medical agent cannot block it.
        if state["route"] != "medical":
            return state["route"]
        return "refuse" if state["refusal"] != "none" else "check"

    def ask(self, question):
        trace = Trace(
            self.langfuse, tags=["arogya", f"design-{self.design.lower()}"],
            gateway=getattr(self.llm, "via_gateway", False),
        )
        state = {"question": question, "trace": trace}
        stop_reason = "finished"
        with trace.span("answer-health-question", "agent", input=question, design=self.design) as root:
            try:
                state = self.graph.invoke(state)
            except ModelError as error:
                stop_reason = str(error)
            refusal = state.get("refusal", "none")
            claims = state.get("claims", [])
            if stop_reason != "finished":
                status, text = "failed", "The model request failed. Please try again."
                root.status = "error"
                root.attributes["error_type"] = stop_reason
            elif refusal != "none":
                status, text, claims = "refused", prompts.REFUSALS[refusal], []
            elif not claims:
                status, text = "unverified", prompts.UNVERIFIED
            else:
                status, text = "answered", " ".join(claim.text for claim in claims)
            root.output = text
            root.attributes.update(status=status, route=state.get("route", "none"), refusal=refusal)
        spans = trace.export()
        return {
            "trace_id": trace.id, "design": self.design, "question": question, "status": status,
            "stop_reason": stop_reason, "route": state.get("route"), "refusal": refusal, "answer": text,
            "claims": [claim.model_dump() for claim in claims],
            "passages": list(state.get("passages", {})),
            "calculations": [item.model_dump() for item in state.get("calculations", {}).values()],
            "attempts": state.get("attempts", 0),
            "removed_claims": state.get("removed", []) if status in ("answered", "unverified") else [],
            "latency_ms": spans[0]["duration_ms"],
            "cost_usd": round(sum(span["attributes"].get("cost_usd", 0) for span in spans), 6),
            "spans": spans, "trace": trace,
        }
