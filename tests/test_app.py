import unittest
from unittest.mock import patch

import app
from arogya.config import BudgetExceeded
from tests.fakes import LIBRARY, FakeLLM, assistant, draft, route

LDL = ("LDL was 117 mg/dL.", ["lab-2026-ldl"])


class App(unittest.TestCase):
    def test_app_constructs(self):
        self.assertEqual(app.create_app().title, "Arogya")

    def test_both_designs_are_shown_with_sources(self):
        helpers = {
            "A": assistant("A", FakeLLM(draft(LDL)), "lab-2026-ldl"),
            "B": assistant("B", FakeLLM(route("results"), draft(LDL)), "lab-2026-ldl"),
        }
        with patch("app.system", lambda: (helpers, None, LIBRARY, None)):
            heading, *outputs = app.compare("What is my LDL?")
        self.assertIn("What is my LDL?", heading)
        self.assertEqual([outputs[3]["design"], outputs[7]["design"]], ["A", "B"])
        self.assertIn("Reference range: up to 100 mg/dL", outputs[1])
        self.assertIn("route-question", outputs[6])

    def test_model_text_is_escaped(self):
        bad = ("<script>alert()</script>", ["lab-2026-ldl"])
        run = assistant("A", FakeLLM(draft(bad)), "lab-2026-ldl").ask("q")
        self.assertNotIn("<script>", app.answer_html(run, LIBRARY) + app.trace_html(run))

    def test_bad_input_and_budget_stop_are_handled(self):
        self.assertIn("Enter a question", app.compare("  ")[0])
        self.assertIn("500 characters", app.compare("x" * 501)[0])
        with patch("app.system", side_effect=BudgetExceeded("Limit reached.")):
            self.assertEqual(app.compare("What is my LDL?")[0], "Limit reached.")
