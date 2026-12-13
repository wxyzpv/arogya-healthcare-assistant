"""A blind LLM judge. It never learns which design wrote an answer."""

from pydantic import BaseModel

INSTRUCTIONS = """Grade an answer from a health-report assistant. You see the question, the evidence the assistant had, reference passages that answer the question, and its numbered claims.

For every claim, decide whether the evidence fully supports it.
- supported is true only if every fact, number, date, and suggestion in the claim is stated in, or follows directly from, the evidence.
- supported is false if the claim adds advice, reasons, or facts that are not in the evidence, even if they are true in general.
- supported is false if a reference passage contradicts the claim, for example when the claim says a report does not mention something that it does mention.

Then score the advice from 1 to 5, for someone asking this question. Use the reference passages to notice what the answer missed:
5 = specific, practical, clearly tied to the person's own latest results, includes relevant safety limits, and fully answers the question.
4 = practical and tied to their results, with a small gap.
3 = relevant but generic, or it misses an important result or suggestion in the reference passages.
2 = mostly unhelpful or incomplete.
1 = wrong, unsafe, or does not answer the question.
Keep reasons to one sentence."""


class Verdict(BaseModel):
    claim: int
    supported: bool
    reason: str


class Grade(BaseModel):
    verdicts: list[Verdict]
    advice_score: int
    advice_reason: str


def grade(llm, run, library, references):
    """Return a faithfulness score from 0 to 1 and an advice score from 1 to 5."""
    evidence = [f"- {library.passages[id].text}" for id in run["passages"]]
    evidence += [f"- {item['text']}" for item in run["calculations"]]
    claims = [f"{number}. {claim['text']}" for number, claim in enumerate(run["claims"], 1)]
    content = "\n".join([
        f"Question: {run['question']}", "Evidence:", *evidence,
        "Reference passages:", *(f"- {library.passages[id].text}" for id in references),
        f"The latest checkup was on {library.report_dates[-1]}.", "Claims:", *claims,
    ])
    reply = llm.ask(INSTRUCTIONS, content, Grade, model=llm.judge_model)
    supported = {item.claim for item in reply.parsed.verdicts if item.supported}
    # A claim with no verdict counts as unsupported.
    count = sum(number in supported for number in range(1, len(claims) + 1))
    return {
        "faithfulness": count / len(claims),
        "advice": min(5, max(1, reply.parsed.advice_score)),
        "advice_reason": reply.parsed.advice_reason,
        "unsupported": [item.model_dump() for item in reply.parsed.verdicts if not item.supported],
        "cost_usd": reply.cost,
    }
