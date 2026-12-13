import json
import os
import unittest
from types import SimpleNamespace
from unittest.mock import patch

import httpx
from openai import OpenAI
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter

from arogya.assistant import Assistant
from arogya.llm import ModelError, OpenAIClient, gateway_settings
from arogya.tracing import create_client
from tests.fakes import LIBRARY, FakeRetriever

SETTINGS = {
    "LANGFUSE_GATEWAY_ENABLED": "true", "LANGFUSE_GATEWAY_KEY": "gateway-test-key",
    "LANGFUSE_GATEWAY_HOST": "https://gateway.us.cloud.langfuse.com", "OPENAI_API_KEY": "sk-openai-test-key",
}
ANSWER = {"out_of_scope": "none", "claims": [{"text": "LDL was 117 mg/dL.", "sources": ["lab-2026-ldl"]}]}
LEDGER = SimpleNamespace(check=lambda: None, add=lambda *args: 0.001)


class FakeServer:
    """Capture requests in memory. Nothing is sent over the network."""

    def __init__(self, status=200):
        self.requests, self.status = [], status

    def __call__(self, request):
        self.requests.append(request)
        if self.status != 200:
            return httpx.Response(self.status, json={"error": {"message": "refused"}})
        return httpx.Response(200, json={
            "id": "r1", "object": "response", "created_at": 0, "status": "completed", "model": "gpt-4.1-mini",
            "parallel_tool_calls": False, "tool_choice": "auto", "tools": [],
            "output": [{"id": "m1", "type": "message", "role": "assistant", "status": "completed", "content": [
                {"type": "output_text", "text": json.dumps(ANSWER), "annotations": []}]}],
            "usage": {"input_tokens": 10, "output_tokens": 5, "total_tokens": 15,
                      "input_tokens_details": {"cached_tokens": 0}, "output_tokens_details": {"reasoning_tokens": 0}},
        })


def client(server):
    """Build the real client, but replace its network layer."""
    def offline(**options):
        return OpenAI(http_client=httpx.Client(transport=httpx.MockTransport(server)), **{**options, "max_retries": 0})

    with patch("arogya.llm.OpenAI", offline):
        return OpenAIClient(ledger=LEDGER)


class Gateway(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.exporter = InMemorySpanExporter()
        cls.langfuse = create_client("pk-lf-gateway-test", "sk-lf-gateway-test", "http://127.0.0.1:9", "test", cls.exporter)

    def ask(self, settings, status=200):
        server = FakeServer(status)
        self.exporter.clear()
        with patch.dict(os.environ, settings):
            helper = Assistant("A", LIBRARY, FakeRetriever("lab-2026-ldl"), client(server), self.langfuse)
            run = helper.ask("What is my LDL?")
        self.langfuse.flush()
        return run, server.requests[0], {span.name: span for span in self.exporter.get_finished_spans()}

    def test_off_by_default_and_calls_openai_directly(self):
        run, request, spans = self.ask({**SETTINGS, "LANGFUSE_GATEWAY_ENABLED": "false"})
        self.assertEqual((run["status"], request.url.host), ("answered", "api.openai.com"))
        self.assertNotIn("traceparent", request.headers)
        self.assertFalse([name for name in request.headers if name.startswith("langfuse")])
        self.assertEqual(spans["draft-answer"].attributes["langfuse.observation.type"], "generation")
        self.assertIn("langfuse.observation.usage_details", spans["draft-answer"].attributes)

    def test_uses_the_gateway_key_and_never_sends_the_openai_key(self):
        run, request, _ = self.ask(SETTINGS)
        self.assertEqual(run["status"], "answered")
        self.assertEqual(str(request.url), "https://gateway.us.cloud.langfuse.com/openai/v1/responses")
        self.assertEqual(request.headers["authorization"], "Bearer gateway-test-key")
        self.assertNotIn("sk-openai-test-key", str(request.headers.raw) + request.content.decode())

    def test_call_is_nested_in_the_trace_and_not_counted_twice(self):
        run, request, spans = self.ask(SETTINGS)
        step = spans["draft-answer"]
        _, trace_id, span_id, _ = request.headers["traceparent"].split("-")
        self.assertEqual((trace_id, span_id), (run["trace_id"], f"{step.context.span_id:016x}"))
        self.assertEqual(step.attributes["langfuse.observation.type"], "chain")
        exported = step.to_json()
        for counted in ("usage_details", "cost_details", "model.name", "input_tokens", "cost_usd"):
            self.assertNotIn(counted, exported)
        # The local trace still has them.
        local = next(span for span in run["spans"] if span["name"] == "draft-answer")
        self.assertEqual((local["kind"], local["attributes"]["input_tokens"]), ("generation", 10))

    def test_missing_settings_stop_instead_of_using_openai(self):
        for name in ("LANGFUSE_GATEWAY_KEY", "LANGFUSE_GATEWAY_HOST"):
            with self.subTest(name=name), patch.dict(os.environ, {**SETTINGS, name: ""}):
                with self.assertRaises(ModelError):
                    gateway_settings()

    def test_gateway_errors_are_safe(self):
        run, _, _ = self.ask(SETTINGS, status=401)
        self.assertEqual((run["status"], run["stop_reason"], run["claims"]), ("failed", "gateway_auth", []))
