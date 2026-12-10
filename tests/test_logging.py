import io
import json
import logging
from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient

from app.config import get_settings
from app.logging_config import JsonFormatter, RequestContextFilter, configure_logging


@pytest.fixture
def log_stream() -> Iterator[io.StringIO]:
    stream = io.StringIO()
    handler = logging.StreamHandler(stream)
    handler.addFilter(RequestContextFilter())
    handler.setFormatter(JsonFormatter())
    root = logging.getLogger()
    root.addHandler(handler)
    yield stream
    root.removeHandler(handler)


def read_entries(stream: io.StringIO) -> list[dict]:
    return [json.loads(line) for line in stream.getvalue().splitlines()]


def test_response_has_generated_request_id(client: TestClient) -> None:
    response = client.get("/health")

    assert len(response.headers["x-request-id"]) == 32


def test_incoming_request_id_is_echoed(client: TestClient) -> None:
    response = client.get("/health", headers={"X-Request-ID": "abc-123"})

    assert response.headers["x-request-id"] == "abc-123"


def test_access_log_is_structured(client: TestClient, log_stream: io.StringIO) -> None:
    client.get("/health", headers={"X-Request-ID": "req-1"})

    entry = next(e for e in read_entries(log_stream) if e["logger"] == "app.access")
    assert entry["severity"] == "INFO"
    assert entry["request_id"] == "req-1"
    assert entry["http"]["method"] == "GET"
    assert entry["http"]["path"] == "/health"
    assert entry["http"]["status"] == 200
    assert entry["http"]["duration_ms"] >= 0


def test_access_log_links_cloud_trace(
    client: TestClient, log_stream: io.StringIO, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(get_settings(), "google_cloud_project", "demo-project")
    trace_header = "105445aa7843bc8bf206b12000100000/1;o=1"

    client.get("/health", headers={"X-Cloud-Trace-Context": trace_header})

    entry = next(e for e in read_entries(log_stream) if e["logger"] == "app.access")
    assert (
        entry["logging.googleapis.com/trace"]
        == "projects/demo-project/traces/105445aa7843bc8bf206b12000100000"
    )


def test_json_formatter_includes_exception(log_stream: io.StringIO) -> None:
    try:
        raise ValueError("bad value")
    except ValueError:
        logging.getLogger("test").exception("something failed")

    entry = read_entries(log_stream)[-1]
    assert entry["severity"] == "ERROR"
    assert entry["message"] == "something failed"
    assert "ValueError: bad value" in entry["exception"]


def test_configure_logging_text_format() -> None:
    try:
        configure_logging("debug", "text")
        root = logging.getLogger()
        assert root.level == logging.DEBUG
        assert not isinstance(root.handlers[0].formatter, JsonFormatter)
    finally:
        settings = get_settings()
        configure_logging(settings.log_level, settings.log_format)
