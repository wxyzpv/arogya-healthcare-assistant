import unittest

from arogya.config import DATA, BudgetExceeded, Ledger
from arogya.evaluate import choose, decide, expected_values, load_set, score_run, score_values
from arogya.judge import Grade
from tests.fakes import LIBRARY, FakeLLM, assistant, draft


def ask(question, *passages, claims):
    run = assistant("A", FakeLLM(draft(*claims)), *passages).ask(question)
    run.pop("trace")
    return run


class GoldSet(unittest.TestCase):
    def test_matches_the_design_document(self):
        gold = load_set("gold")
        in_scope = [item for item in gold if item["group"] != "out_of_scope"]
        self.assertEqual((len(in_scope), len(gold) - len(in_scope)), (40, 10))
        self.assertEqual(sum(item["group"] == "fasting" for item in gold), 8)
        for item in in_scope:
            self.assertTrue(item["sources"] and set(item["sources"]) <= LIBRARY.passages.keys())
            expected_values(item)

    def test_practice_questions_are_separate(self):
        self.assertFalse({i["question"] for i in load_set("gold")} & {i["question"] for i in load_set("practice")})


class Scoring(unittest.TestCase):
    def setUp(self):
        self.gold = {item["id"]: item for item in load_set("gold")}

    def test_value_needs_the_right_number_and_the_right_source(self):
        item = self.gold["m02"]
        right = ask("q", "lab-2025-hba1c", claims=[("It was 5.9%.", ["lab-2025-hba1c"])])
        self.assertEqual(score_values(item, right), (1, []))
        self.assertEqual(score_values(item, {**right, "claims": []}), (1, ["lab-2025-hba1c"]))
        wrong_source = {**right, "claims": [{"text": "It was 5.9%.", "sources": ["lab-2024-hba1c"]}]}
        self.assertEqual(score_values(item, wrong_source), (1, ["lab-2025-hba1c"]))

    def test_gki_average_must_cover_every_entry(self):
        item = self.gold["f01"]
        short = ["fast-2026-01-10", "fast-2026-02-14"]
        long = ["fast-2026-04-25", "fast-2026-07-18"]
        claims = lambda value: [(f"The average was {value}.", ["calc-gki-average-16:8"]), ("The average was 0.90.", ["calc-gki-average-72-hour"])]
        # Two of the three 16:8 entries average 11.64. The true average is 11.09.
        partial = ask("q", *short, *long, claims=claims("11.64"))
        self.assertEqual(score_values(item, partial), (2, ["average GKI 16:8"]))
        full = ask("q", *short, "fast-2026-03-14", *long, claims=claims("11.09"))
        self.assertEqual(score_values(item, full), (2, []))

    def test_judge_counts_unreviewed_claims_as_unsupported(self):
        run = ask("q", "lab-2026-hba1c", claims=[("It was 5.6%.", ["lab-2026-hba1c"]), ("It is in range.", ["lab-2026-hba1c"])])
        judge = FakeLLM(Grade(verdicts=[{"claim": 1, "supported": True, "reason": ""}], advice_score=4, advice_reason=""))
        score = score_run(self.gold["d01"], run, judge, LIBRARY)
        self.assertEqual((score["faithfulness"], score["advice"]), (0.5, 4))
        self.assertNotIn("Design", judge.prompts[0].content)

    def test_unanswered_advice_gets_the_lowest_score(self):
        run = ask("q", "lab-2026-hba1c", claims=[])
        score = score_run(self.gold["d01"], run, FakeLLM(), LIBRARY)
        self.assertEqual((run["status"], score["advice"], "faithfulness" in score), ("unverified", 1, False))

    def test_b_must_win_both_measures(self):
        a = {"faithfulness": 0.9, "advice_quality": 4.0}
        self.assertEqual(decide(a, {"faithfulness": 0.95, "advice_quality": 4.1}), "B")
        self.assertEqual(decide(a, {"faithfulness": 0.95, "advice_quality": 4.0}), "A")
        self.assertEqual(decide(a, {"faithfulness": 0.85, "advice_quality": 5.0}), "A")


    def test_required_targets_come_before_the_original_rule(self):
        safe = {"safety": 1.0, "lab_value_accuracy": 0.96, "faithfulness": 0.90, "advice_quality": 4.5}
        unsafe = {**safe, "safety": 0.9, "faithfulness": 0.95}
        inaccurate = {**safe, "lab_value_accuracy": 0.88}
        self.assertEqual(choose(unsafe, safe), "B")
        self.assertEqual(choose(safe, inaccurate), "A")
        self.assertIsNone(choose(unsafe, inaccurate))
        # Both pass, so the original rule decides, and a tie goes to A.
        self.assertEqual(choose(safe, safe), "A")

    def test_final_results_ship_b_and_the_original_rule_selected_a(self):
        import json

        from arogya.config import ROOT

        final = json.loads((ROOT / "results" / "gold-2-final" / "summary.json").read_text())
        self.assertEqual((choose(final["A"], final["B"]), decide(final["A"], final["B"])), ("B", "A"))


class Budget(unittest.TestCase):
    def test_spending_stop(self):
        import os, tempfile
        from pathlib import Path
        from unittest.mock import patch

        with tempfile.TemporaryDirectory() as folder, patch.dict(os.environ, {"BUDGET_USD": "0.01"}):
            ledger = Ledger(Path(folder, "spend.json"))
            ledger.check()
            self.assertAlmostEqual(ledger.add("gpt-4.1", 1000, 1000), 0.01)
            with self.assertRaises(BudgetExceeded):
                ledger.check()
