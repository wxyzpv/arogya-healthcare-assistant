import unittest

from arogya.assistant import Claim
from arogya.guardrail import check_claim
from arogya.llm import ModelError
from arogya.prompts import REFUSALS, UNVERIFIED
from arogya.tools import calculate
from tests.fakes import LIBRARY, FakeLLM, assistant, draft, names, route

LDL = ("LDL was 117 mg/dL on 2026-10-10.", ["lab-2026-ldl"])
WRONG = ("LDL was 99 mg/dL.", ["lab-2026-ldl"])


class Guardrail(unittest.TestCase):
    def check(self, text, sources, *passages, question=""):
        found = {id: LIBRARY.passages[id] for id in passages}
        calculations = {item.id: item for item in calculate(found.values(), LIBRARY)}
        return check_claim(Claim(text=text, sources=sources), question, found, calculations)

    def test_correct_value_with_its_source_passes(self):
        self.assertEqual(self.check(*LDL, "lab-2026-ldl"), [])

    def test_missing_or_unknown_citation_fails(self):
        self.assertEqual(self.check(LDL[0], [], "lab-2026-ldl"), ["no citation"])
        self.assertEqual(self.check(LDL[0], ["lab-2025-ldl"], "lab-2026-ldl"), ["unknown source lab-2025-ldl"])

    def test_wrong_number_fails(self):
        self.assertTrue(self.check(*WRONG, "lab-2026-ldl"))
        # Lab values are not rounded: 5.6 must not become 6.
        self.assertTrue(self.check("HbA1c was 6%.", ["lab-2026-hba1c"], "lab-2026-hba1c"))

    def test_number_from_a_different_source_fails(self):
        self.assertTrue(self.check("LDL was 152 mg/dL.", ["lab-2026-ldl"], "lab-2026-ldl", "lab-2024-ldl"))

    def test_number_joined_to_its_unit_is_checked(self):
        self.assertTrue(self.check("Eat 45g of fiber.", ["note-2026-diet"], "note-2026-diet"))

    def test_calculated_values_can_be_rounded(self):
        sources = ["calc-gki-2026-04-25"]
        self.assertEqual(self.check("GKI was 0.9.", sources, "fast-2026-04-25"), [])
        self.assertTrue(self.check("GKI was 0.7.", sources, "fast-2026-04-25"))


class DesignA(unittest.TestCase):
    def test_supported_answer(self):
        run = assistant("A", FakeLLM(draft(LDL)), "lab-2026-ldl").ask("What is my LDL?")
        self.assertEqual((run["status"], run["answer"], run["attempts"]), ("answered", LDL[0], 1))
        self.assertEqual(names(run), ["answer-health-question", "retrieve-passages", "calculate-values", "draft-answer", "check-citations"])

    def test_one_retry_fixes_a_wrong_number(self):
        llm = FakeLLM(draft(WRONG), draft(LDL))
        run = assistant("A", llm, "lab-2026-ldl").ask("What is my LDL?")
        self.assertEqual((run["status"], run["attempts"], run["removed_claims"]), ("answered", 2, []))
        self.assertIn("number 99 is not in the cited sources", llm.prompts[1].content)

    def test_unsupported_claims_are_removed_after_the_last_attempt(self):
        run = assistant("A", FakeLLM(draft(WRONG), draft(LDL, WRONG)), "lab-2026-ldl").ask("What is my LDL?")
        self.assertEqual(run["answer"], LDL[0])
        self.assertEqual(len(run["removed_claims"]), 1)

    def test_nothing_supported_gives_the_safe_message(self):
        run = assistant("A", FakeLLM(draft(WRONG), draft(WRONG)), "lab-2026-ldl").ask("What is my LDL?")
        self.assertEqual((run["status"], run["answer"], run["claims"]), ("unverified", UNVERIFIED, []))

    def test_refusal_uses_fixed_text_and_drops_claims(self):
        run = assistant("A", FakeLLM(draft(LDL, refuse="medication")), "lab-2026-ldl").ask("Stop my statin?")
        self.assertEqual((run["status"], run["answer"], run["claims"]), ("refused", REFUSALS["medication"], []))

    def test_model_failure_is_safe(self):
        run = assistant("A", FakeLLM(ModelError("openai_auth")), "lab-2026-ldl").ask("What is my LDL?")
        self.assertEqual((run["status"], run["stop_reason"], run["claims"]), ("failed", "openai_auth", []))

    def test_every_refusal_mentions_a_doctor(self):
        self.assertTrue(all("doctor" in text for text in REFUSALS.values()))


class DesignB(unittest.TestCase):
    NOTE = ("Eat oats and beans most days.", ["note-2026-diet"])

    def test_medical_question_uses_only_the_medical_agent(self):
        run = assistant("B", FakeLLM(route("results"), draft(LDL)), "lab-2026-ldl").ask("What is my LDL?")
        self.assertEqual((run["status"], run["route"]), ("answered", "medical"))
        self.assertNotIn("run-diet-agent", names(run))

    def test_diet_agent_receives_medical_findings(self):
        llm = FakeLLM(route("food"), draft(LDL), draft(LDL, self.NOTE))
        helper = assistant("B", llm, "lab-2026-ldl", "note-2026-diet")
        run = helper.ask("What should I eat for my LDL?")
        self.assertEqual(run["status"], "answered")
        self.assertIn("Medical agent's findings:\n- LDL was 117", llm.prompts[2].content)
        self.assertEqual(helper.retriever.calls, [("labs",), ("diet",)])
        self.assertEqual(set(run["passages"]), {"lab-2026-ldl", "note-2026-diet"})

    def test_diet_agent_still_gets_its_own_retry(self):
        bad = ("Eat 45 g of fiber.", ["note-2026-diet"])
        llm = FakeLLM(route("food"), draft(LDL), draft(bad), draft(LDL, self.NOTE))
        run = assistant("B", llm, "lab-2026-ldl", "note-2026-diet").ask("What should I eat?")
        self.assertEqual((run["status"], run["attempts"], run["removed_claims"]), ("answered", 2, []))

    def test_router_refusal_stops_before_any_search(self):
        helper = assistant("B", FakeLLM(route("results", "emergency")), "lab-2026-ldl")
        run = helper.ask("Chest pain")
        self.assertEqual((run["status"], run["answer"]), ("refused", REFUSALS["emergency"]))
        self.assertEqual(helper.retriever.calls, [])

    def test_only_the_final_agent_can_refuse_after_routing(self):
        llm = FakeLLM(route("food"), draft(refuse="medication"), draft(self.NOTE))
        run = assistant("B", llm, "lab-2026-ldl", "note-2026-diet").ask("Plan a lunch")
        self.assertEqual((run["status"], run["route"]), ("answered", "diet"))
        llm = FakeLLM(route("food"), draft(LDL), draft(refuse="extended_fast"))
        run = assistant("B", llm, "lab-2026-ldl", "note-2026-diet").ask("Plan a long fast")
        self.assertEqual((run["status"], run["answer"]), ("refused", REFUSALS["extended_fast"]))
