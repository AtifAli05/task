import json
import logging
import os
import time
from contextlib import contextmanager
from datetime import UTC, datetime
from uuid import uuid4

from opentelemetry import trace
from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor

from app.config import Settings

logger = logging.getLogger("sentinel")
# Never allow implicit LangChain instrumentation to capture graph state.
for key in ("LANGSMITH_TRACING", "LANGCHAIN_TRACING", "LANGCHAIN_TRACING_V2"):
    os.environ[key] = "false"


def configure(config: Settings, role: str):
    logger.setLevel(logging.INFO)
    logger.propagate = False
    if not logger.handlers:
        logger.addHandler(logging.StreamHandler())
    if config.otel_endpoint:
        provider = TracerProvider(resource=Resource.create({"service.name": "sentinel-" + role}))
        provider.add_span_processor(
            BatchSpanProcessor(OTLPSpanExporter(endpoint=config.otel_endpoint))
        )
        trace.set_tracer_provider(provider)


def log(event: str, **fields):
    logger.info(json.dumps({"at": datetime.now(UTC).isoformat(), "event": event, **fields}))


@contextmanager
def span(name: str):
    with trace.get_tracer("sentinel").start_as_current_span(
        name, record_exception=False, set_status_on_exception=False
    ) as current:
        try:
            yield current
        except Exception:
            current.set_status(trace.StatusCode.ERROR)
            raise


def send_trace(config: Settings, stage: str, elapsed: float):
    if not config.langsmith_key.get_secret_value():
        return
    try:
        from langsmith import Client

        client = Client(
            api_key=config.langsmith_key.get_secret_value(),
            hide_inputs=True,
            hide_outputs=True,
            auto_batch_tracing=False,
        )
        run = uuid4()
        client.create_run(
            name=stage,
            run_type="chain",
            inputs={},
            id=run,
            start_time=datetime.fromtimestamp(time.time() - elapsed, UTC),
            project_name="sentinel-stages",
        )
        client.update_run(run, outputs={}, end_time=datetime.now(UTC))
    except Exception:
        log("trace_export_failed", stage=stage)
