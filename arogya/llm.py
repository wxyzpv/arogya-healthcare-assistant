"""OpenAI calls that return typed results, with token counts and estimated cost.

Calls go straight to OpenAI, or through the Langfuse AI Gateway when it is enabled.
"""

import os
from dataclasses import dataclass

from openai import APIError, OpenAI

from .config import PRICES, Ledger, setting


class ModelError(Exception):
    """A safe stop reason for a failed model request."""


def gateway_settings():
    """Return the gateway's host and key, or None when it is off."""
    if setting("LANGFUSE_GATEWAY_ENABLED", "false").lower() != "true":
        return None
    host, key = setting("LANGFUSE_GATEWAY_HOST", "").rstrip("/"), setting("LANGFUSE_GATEWAY_KEY", "")
    if not host.startswith("https://") or not key:
        # Stop instead of quietly sending requests straight to OpenAI.
        raise ModelError("gateway_not_configured")
    return host, key


def trace_headers(purpose):
    """Link a gateway call to the current trace, or name it if there is no trace."""
    from opentelemetry.trace.propagation.tracecontext import TraceContextTextMapPropagator

    headers = {}
    TraceContextTextMapPropagator().inject(headers)
    return headers or {"langfuse-trace-name": purpose}


@dataclass
class Reply:
    parsed: object
    model: str
    input_tokens: int
    output_tokens: int
    cost: float


class OpenAIClient:
    def __init__(self, client=None, ledger=None):
        gateway = gateway_settings()
        self.via_gateway = gateway is not None
        if gateway:
            # The gateway holds the OpenAI key, so it is not sent from here.
            host, key = gateway
            options = {"api_key": key, "base_url": f"{host}/openai/v1", "default_headers": {
                "langfuse-tags": "arogya,gateway",
                "langfuse-environment": setting("LANGFUSE_TRACING_ENVIRONMENT", "development"),
            }}
        else:
            key = os.getenv("OPENAI_API_KEY", "").strip()
            options = {"api_key": key, "base_url": "https://api.openai.com/v1"}
        if client is None and not key:
            raise ModelError("missing_api_key")
        self.client = client or OpenAI(timeout=60, max_retries=2, **options)
        self.ledger = ledger or Ledger()
        self.agent_model = setting("AGENT_MODEL", "gpt-4.1-mini")
        self.judge_model = setting("JUDGE_MODEL", "gpt-4.1")
        self.embedding_model = setting("EMBEDDING_MODEL", "text-embedding-3-small")
        unpriced = {self.agent_model, self.judge_model, self.embedding_model} - PRICES.keys()
        if unpriced:
            raise ValueError(f"Add prices in arogya/config.py for: {', '.join(sorted(unpriced))}")

    def headers(self, purpose):
        return trace_headers(purpose) if self.via_gateway else {}

    def ask(self, instructions, content, schema, model=None):
        model = model or self.agent_model
        self.ledger.check()
        try:
            response = self.client.responses.parse(
                model=model, instructions=instructions, input=content, text_format=schema,
                temperature=0, max_output_tokens=1200, store=False,
                extra_headers=self.headers("judge-answer" if model == self.judge_model else "ask-model"),
            )
        except APIError as error:
            status = getattr(error, "status_code", None)
            service = "gateway" if self.via_gateway else "openai"
            raise ModelError(f"{service}_{'auth' if status in (401, 403) else 'request_failed'}") from None
        except ValueError:
            # The reply was cut off or did not match the schema.
            raise ModelError("invalid_model_response") from None
        usage = response.usage
        cost = self.ledger.add(model, usage.input_tokens, usage.output_tokens)
        if response.output_parsed is None:
            raise ModelError("invalid_model_response")
        return Reply(response.output_parsed, model, usage.input_tokens, usage.output_tokens, cost)

    def embed(self, texts):
        self.ledger.check()
        try:
            response = self.client.embeddings.create(
                model=self.embedding_model, input=texts, extra_headers=self.headers("embed-passages")
            )
        except APIError:
            raise ModelError(f"{'gateway' if self.via_gateway else 'openai'}_request_failed") from None
        cost = self.ledger.add(self.embedding_model, response.usage.prompt_tokens)
        return [item.embedding for item in response.data], cost
