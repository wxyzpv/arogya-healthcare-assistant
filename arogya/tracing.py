"""Record nested spans locally, with an optional copy sent to Langfuse.

Export needs LANGFUSE_ENABLED=true, both keys, a base URL, and synthetic data.
Traces exclude API keys, system prompts, error messages, and stack traces.
A Langfuse problem never changes an answer.
"""

import base64
import logging
import os
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import asdict, dataclass, field
from functools import lru_cache
from time import perf_counter
from uuid import uuid4

logger = logging.getLogger(__name__)
_next_trace_id = ContextVar("next_trace_id", default=None)


@dataclass
class Span:
    id: str
    parent_id: str | None
    name: str
    kind: str
    start_ms: float
    duration_ms: float = 0
    status: str = "ok"
    input: object = None
    output: object = None
    attributes: dict = field(default_factory=dict)

    def use(self, reply):
        """Record a model reply's model name, tokens, and estimated cost."""
        self.attributes.update(
            model=reply.model, input_tokens=reply.input_tokens,
            output_tokens=reply.output_tokens, cost_usd=round(reply.cost, 6),
        )


class Trace:
    def __init__(self, langfuse=None, tags=(), gateway=False):
        self.id = uuid4().hex
        self.spans = []
        self._active = []
        self._langfuse, self._tags = langfuse, list(tags)
        # The gateway records each model call itself, so our copy must not count it again.
        self._gateway = gateway
        self._start = perf_counter()

    @contextmanager
    def span(self, name, kind="span", input=None, **attributes):
        start = perf_counter()
        parent = self._active[-1].id if self._active else None
        span = Span(
            uuid4().hex[:16], parent, name, kind, round((start - self._start) * 1000, 2),
            input=input, attributes=attributes,
        )
        self.spans.append(span)
        self._active.append(span)
        observation = Observation(self._langfuse, self, span) if self._langfuse else None
        try:
            yield span
        except Exception as error:
            span.status = "error"
            span.attributes["error_type"] = type(error).__name__
            raise
        finally:
            span.duration_ms = round((perf_counter() - start) * 1000, 2)
            self._active.pop()
            if observation:
                observation.finish()

    def score(self, name, value, kind="NUMERIC"):
        if self._langfuse:
            try:
                self._langfuse.create_score(trace_id=self.id, name=name, value=value, data_type=kind)
            except Exception as error:
                _warn("record a score", error)

    def export(self):
        return [asdict(span) for span in self.spans]


def _warn(action, error):
    # Exception text can contain request details, so log only its type.
    logger.warning("Langfuse could not %s (%s). The answer is not affected.", action, type(error).__name__)


@lru_cache(maxsize=1)
def get_langfuse():
    """Return a client, or None when export is off. The data is always synthetic
    here, because ingest.py refuses to read any file without the synthetic marker."""
    if os.getenv("LANGFUSE_ENABLED", "").strip().lower() != "true":
        return None
    names = ("LANGFUSE_PUBLIC_KEY", "LANGFUSE_SECRET_KEY", "LANGFUSE_BASE_URL")
    values = [os.getenv(name, "").strip() for name in names]
    if not all(values):
        logger.warning("Langfuse export is off. Set %s in .env.", ", ".join(names))
        return None
    try:
        return create_client(*values, os.getenv("LANGFUSE_TRACING_ENVIRONMENT", "").strip() or "development")
    except Exception as error:
        _warn("start", error)
        return None


def create_client(public_key, secret_key, base_url, environment, span_exporter=None):
    from langfuse import Langfuse
    from langfuse.span_filter import is_langfuse_span
    from opentelemetry.sdk.resources import Resource
    from opentelemetry.sdk.trace import ReadableSpan, TracerProvider
    from opentelemetry.sdk.trace.export import SpanExporter
    from opentelemetry.sdk.trace.id_generator import RandomIdGenerator
    from opentelemetry.sdk.util.instrumentation import InstrumentationScope

    class RunIdGenerator(RandomIdGenerator):
        """Use the local trace ID in Langfuse too."""

        def generate_trace_id(self):
            trace_id = _next_trace_id.get()
            return int(trace_id, 16) if trace_id else super().generate_trace_id()

    class WithoutScopeAttributes(SpanExporter):
        """Remove the public key that the SDK adds to every span's scope."""

        def __init__(self, exporter):
            self.exporter = exporter

        def export(self, spans):
            return self.exporter.export([
                ReadableSpan(
                    name=span.name, context=span.context, parent=span.parent, resource=span.resource,
                    attributes=span.attributes, events=span.events, links=span.links, kind=span.kind,
                    status=span.status, start_time=span.start_time, end_time=span.end_time,
                    instrumentation_scope=InstrumentationScope(
                        span.instrumentation_scope.name, span.instrumentation_scope.version
                    ),
                )
                for span in spans
            ])

        def shutdown(self):
            self.exporter.shutdown()

        def force_flush(self, timeout_millis=30000):
            return self.exporter.force_flush(timeout_millis)

    return Langfuse(
        public_key=public_key, secret_key=secret_key, base_url=base_url, environment=environment,
        tracer_provider=TracerProvider(
            resource=Resource({"service.name": "arogya"}), id_generator=RunIdGenerator()
        ),
        should_export_span=is_langfuse_span,
        span_exporter=WithoutScopeAttributes(span_exporter or _otlp_exporter(public_key, secret_key, base_url)),
    )


def _otlp_exporter(public_key, secret_key, base_url):
    """Match the SDK's default exporter. Recheck this when upgrading Langfuse."""
    from importlib.metadata import version

    from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter

    credentials = base64.b64encode(f"{public_key}:{secret_key}".encode()).decode()
    return OTLPSpanExporter(
        endpoint=f"{base_url.rstrip('/')}/api/public/otel/v1/traces",
        headers={
            "Authorization": f"Basic {credentials}", "x-langfuse-sdk-name": "python",
            "x-langfuse-sdk-version": version("langfuse"), "x-langfuse-public-key": public_key,
            "x-langfuse-ingestion-version": "4",
        },
        timeout=10,
    )


def flush(client):
    if client is not None:
        try:
            client.flush()
        except Exception as error:
            _warn("send buffered data", error)


@contextmanager
def _empty_context():
    from opentelemetry import context

    token = context.attach(context.Context())
    try:
        yield
    finally:
        context.detach(token)


class Observation:
    """One Langfuse observation that mirrors one local span."""

    def __init__(self, client, trace, span):
        self.span, self.observation, self._contexts = span, None, []
        self.kind = "chain" if trace._gateway and span.kind == "generation" else span.kind
        root = span.parent_id is None
        try:
            if root:
                from langfuse import propagate_attributes

                self._enter(_empty_context())
                self._enter(propagate_attributes(trace_name=span.name, tags=trace._tags))
            token = _next_trace_id.set(trace.id if root else None)
            try:
                self.observation = self._enter(client.start_as_current_observation(
                    name=span.name, as_type=self.kind, input=span.input
                ))
            finally:
                _next_trace_id.reset(token)
        except Exception as error:
            _warn("start an observation", error)
            self._close()

    def _enter(self, context):
        value = context.__enter__()
        self._contexts.append(context)
        return value

    def _close(self):
        while self._contexts:
            try:
                # Never pass the exception on, because its stack trace would be exported.
                self._contexts.pop().__exit__(None, None, None)
            except Exception as error:
                _warn("finish an observation", error)

    def finish(self):
        if self.observation is not None:
            try:
                attributes = dict(self.span.attributes)
                result = {"output": self.span.output}
                if self.kind == "chain" and self.span.kind == "generation":
                    for name in ("model", "input_tokens", "output_tokens", "cost_usd"):
                        attributes.pop(name, None)
                elif self.kind == "generation" and "model" in attributes:
                    result["model"] = attributes.pop("model")
                    result["usage_details"] = {
                        "input": attributes.pop("input_tokens"), "output": attributes.pop("output_tokens"),
                    }
                    result["cost_details"] = {"total": attributes.pop("cost_usd")}
                if self.span.status == "error":
                    result.update(level="ERROR", status_message=attributes.get("error_type", "error"))
                self.observation.update(metadata=attributes, **result)
            except Exception as error:
                _warn("update an observation", error)
        self._close()
