"""Offline stand-ins. Tests never contact OpenAI or Langfuse."""

import os
from types import SimpleNamespace

from arogya.assistant import Assistant, Draft, Route
from arogya.config import DATA
from arogya.ingest import Library
from arogya.llm import Reply

os.environ["LANGFUSE_ENABLED"] = "false"
LIBRARY = Library(DATA)


class FakeRetriever:
    """Return chosen passages, limited to the requested categories."""

    def __init__(self, *ids):
        self.ids, self.calls = ids, []

    def search(self, question, categories=None, k=5):
        self.calls.append(categories)
        found = [LIBRARY.passages[id] for id in self.ids]
        return [item for item in found if not categories or item.category in categories][:k], 0.0


class FakeLLM:
    """Reply with prepared results in order, and record what was asked."""

    agent_model = judge_model = "test-model"

    def __init__(self, *replies):
        self.replies, self.prompts = list(replies), []

    def ask(self, instructions, content, schema, model=None):
        self.prompts.append(SimpleNamespace(instructions=instructions, content=content, schema=schema))
        reply = self.replies.pop(0)
        if isinstance(reply, Exception):
            raise reply
        assert isinstance(reply, schema)
        return Reply(reply, "test-model", 10, 5, 0.001)


def draft(*claims, refuse="none"):
    return Draft(out_of_scope=refuse, claims=[{"text": text, "sources": sources} for text, sources in claims])


def route(topic, refuse="none"):
    return Route(answer_topic=topic, out_of_scope=refuse)


def assistant(design, llm, *passages, langfuse=None):
    return Assistant(design, LIBRARY, FakeRetriever(*passages), llm, langfuse)


def names(run):
    return [span["name"] for span in run["spans"]]
