import json
import os
import unittest
from unittest.mock import MagicMock, patch

from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter

from arogya.llm import ModelError
from arogya.tracing import create_client, get_langfuse
from tests.fakes import FakeLLM, assistant, draft, route

LDL = ("LDL was 117 mg/dL.", ["lab-2026-ldl"])
NOTE = ("Eat oats most days.", ["note-2026-diet"])


class Langfuse(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.exporter = InMemorySpanExporter()
        cls.client = create_client("pk-lf-unit-test", "sk-lf-unit-test", "http://127.0.0.1:9", "test", cls.exporter)

    def export(self, llm):
        self.exporter.clear()
        run = assistant("B", llm, "lab-2026-ldl", "note-2026-diet", langfuse=self.client).ask("What should I eat?")
        self.client.flush()
        return run, self.exporter.get_finished_spans()

    def test_trace_structure_matches_the_local_trace(self):
        run, spans = self.export(FakeLLM(route("food"), draft(LDL), draft(LDL, NOTE)))
        self.assertEqual(len(spans), len(run["spans"]))
        self.assertEqual({f"{span.context.trace_id:032x}" for span in spans}, {run["trace_id"]})
        roots = [span for span in spans if span.parent is None]
        self.assertEqual([span.name for span in roots], ["answer-health-question"])
        ids = {span.context.span_id: span for span in spans}
        parent = {span.name: ids[span.parent.span_id].name for span in spans if span.parent}
        self.assertEqual(parent["run-diet-agent"], "answer-health-question")
        types = {span.name: span.attributes["langfuse.observation.type"] for span in spans}
        self.assertEqual(types["draft-answer"], "generation")
        self.assertEqual(types["retrieve-passages"], "retriever")
        self.assertEqual(types["check-citations"], "guardrail")

    def test_keys_prompts_and_errors_are_not_exported(self):
        for llm in (FakeLLM(route("results"), draft(LDL)), FakeLLM(ModelError("openai_auth"))):
            _, spans = self.export(llm)
            exported = "".join(span.to_json() for span in spans)
            for private in ("pk-lf-", "sk-lf-", "Traceback", "You are the", os.path.expanduser("~")):
                self.assertNotIn(private, exported)
            self.assertTrue(all(not span.events and not span.instrumentation_scope.attributes for span in spans))

    def test_langfuse_failure_does_not_change_the_answer(self):
        broken = MagicMock()
        broken.start_as_current_observation.side_effect = RuntimeError("unavailable")
        with self.assertLogs("arogya.tracing", "WARNING"):
            run = assistant("A", FakeLLM(draft(LDL)), "lab-2026-ldl", langfuse=broken).ask("What is my LDL?")
        self.assertEqual((run["status"], run["answer"]), ("answered", LDL[0]))

    def test_sending_is_off_unless_enabled(self):
        get_langfuse.cache_clear()
        self.addCleanup(get_langfuse.cache_clear)
        settings = {"LANGFUSE_PUBLIC_KEY": "pk-lf-x", "LANGFUSE_SECRET_KEY": "sk-lf-x", "LANGFUSE_BASE_URL": "http://127.0.0.1:9"}
        with patch.dict(os.environ, settings, clear=True):
            self.assertIsNone(get_langfuse())
