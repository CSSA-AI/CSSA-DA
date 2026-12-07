from pathlib import Path
import re

import pytest

from app.services import readiness
from app.services.rag.model_registry import ModelRegistryStatus


@pytest.fixture(autouse=True)
def ready_models(monkeypatch):
    monkeypatch.setattr(
        readiness.model_registry,
        "status",
        lambda: ModelRegistryStatus(
            embedding="ready",
            reranker="ready",
        ),
    )


class FakeCursor:
    def __init__(self, fetch_values):
        self.fetch_values = list(fetch_values)
        self.executed = []

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_value, traceback):
        return None

    def execute(self, query, params=None):
        self.executed.append((query, params))

    def fetchone(self):
        return (self.fetch_values.pop(0),)


class FakeConnection:
    def __init__(self, cursor):
        self._cursor = cursor

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_value, traceback):
        return None

    def cursor(self):
        return self._cursor


def test_check_readiness_reports_missing_database_url(monkeypatch):
    monkeypatch.setattr(readiness.settings, "DATABASE_URL", None)

    result = readiness.check_readiness()

    assert result.status == "not_ready"
    assert result.database == "missing"
    assert result.reason == "DATABASE_URL is not configured"


def test_check_readiness_reports_missing_knowledge_base_table(monkeypatch):
    cursor = FakeCursor([None])
    monkeypatch.setattr(
        readiness.psycopg2,
        "connect",
        lambda database_url, **kwargs: FakeConnection(cursor),
    )

    result = readiness.check_readiness("postgresql://test")

    assert result.status == "not_ready"
    assert result.database == "ok"
    assert result.knowledge_base_rows == 0
    assert result.reason == "knowledge_base table does not exist"


def test_check_readiness_reports_empty_matching_rows(monkeypatch):
    cursor = FakeCursor(["knowledge_base", 0])
    monkeypatch.setattr(
        readiness.psycopg2,
        "connect",
        lambda database_url, **kwargs: FakeConnection(cursor),
    )

    result = readiness.check_readiness("postgresql://test")

    assert result.status == "not_ready"
    assert result.database == "ok"
    assert result.knowledge_base_rows == 0
    assert result.reason == (
        "knowledge_base has no rows for the active embedding model/revision"
    )


def test_check_readiness_reports_ready_with_matching_rows(monkeypatch):
    cursor = FakeCursor(["knowledge_base", 12])
    monkeypatch.setattr(
        readiness.psycopg2,
        "connect",
        lambda database_url, **kwargs: FakeConnection(cursor),
    )

    result = readiness.check_readiness("postgresql://test")

    assert result.status == "ready"
    assert result.database == "ok"
    assert result.knowledge_base_rows == 12
    assert result.reason is None


def test_check_readiness_rejects_failed_models(monkeypatch):
    cursor = FakeCursor(["knowledge_base", 12])
    monkeypatch.setattr(
        readiness.psycopg2,
        "connect",
        lambda database_url, **kwargs: FakeConnection(cursor),
    )
    monkeypatch.setattr(
        readiness.model_registry,
        "status",
        lambda: ModelRegistryStatus(
            embedding="ready",
            reranker="failed",
        ),
    )

    result = readiness.check_readiness("postgresql://test")

    assert result.status == "not_ready"
    assert result.database == "ok"
    assert result.models.state == "failed"
    assert result.reason == "RAG models are not ready"


def test_check_readiness_reports_unavailable_database(monkeypatch, caplog):
    internal_error = "connection refused for internal-db.example:5432"
    monkeypatch.setattr(
        readiness.psycopg2,
        "connect",
        lambda database_url, **kwargs: (_ for _ in ()).throw(
            RuntimeError(internal_error)
        ),
    )

    result = readiness.check_readiness("postgresql://test")

    assert result.status == "not_ready"
    assert result.database == "unavailable"
    assert result.reason == "Database is unavailable"
    assert internal_error not in str(result.to_dict())
    assert "Database readiness check failed" in caplog.text
    assert internal_error in caplog.text


def test_check_readiness_passes_probe_timeouts_to_postgres(monkeypatch):
    cursor = FakeCursor([None])
    connect_arguments = {}

    def connect(database_url, **kwargs):
        connect_arguments.update(kwargs)
        return FakeConnection(cursor)

    monkeypatch.setattr(readiness.psycopg2, "connect", connect)

    readiness.check_readiness("postgresql://test")

    # The probe budget, not the request path's 5s/5000ms.
    pgvector_config = readiness.rag_config["pgvector"]
    assert connect_arguments["connect_timeout"] == (
        pgvector_config["probe_connect_timeout_seconds"]
    )
    assert connect_arguments["options"] == (
        "-c statement_timeout="
        f"{pgvector_config['probe_statement_timeout_milliseconds']}"
    )


def _alb_health_check_timeout_seconds() -> int:
    alb = (
        Path(__file__).resolve().parents[2] / "infra" / "alb.tf"
    ).read_text()
    health_check = re.search(r"health_check\s*\{(.*?)\}", alb, re.S)
    assert health_check, "no health_check block in infra/alb.tf"
    timeout = re.search(r"^\s*timeout\s*=\s*(\d+)", health_check.group(1), re.M)
    assert timeout, "no timeout in the health_check block of infra/alb.tf"
    return int(timeout.group(1))


def test_probe_worst_case_fits_inside_the_load_balancer_timeout(monkeypatch):
    """The whole probe, not each statement, has to beat the ALB.

    statement_timeout applies per statement, so the worst case is the connect
    timeout plus one statement timeout for every statement the probe runs.
    Both numbers are read from the real code and the real Terraform: adding a
    statement to check_readiness, raising a probe timeout, or lowering the
    ALB's timeout all fail here instead of in production, where the symptom
    is a target marked unhealthy with no reason anywhere in the logs.
    """
    # The ready path runs every statement the probe has.
    cursor = FakeCursor(["knowledge_base", 12])
    connect_arguments = {}

    def connect(database_url, **kwargs):
        connect_arguments.update(kwargs)
        return FakeConnection(cursor)

    monkeypatch.setattr(readiness.psycopg2, "connect", connect)

    assert readiness.check_readiness("postgresql://test").is_ready

    statement_timeout_ms = int(
        re.search(
            r"statement_timeout=(\d+)", connect_arguments["options"]
        ).group(1)
    )
    worst_case_ms = (
        connect_arguments["connect_timeout"] * 1000
        + len(cursor.executed) * statement_timeout_ms
    )
    # A second of headroom for everything that is not a database wait.
    assert worst_case_ms + 1000 <= _alb_health_check_timeout_seconds() * 1000


def test_a_missing_probe_key_falls_back_instead_of_failing_the_probe(
    monkeypatch,
):
    # The config is read inside the probe's try: a KeyError there would be
    # reported as "Database is unavailable" and pull a healthy task out of
    # the load balancer.
    pgvector_config = readiness.rag_config["pgvector"]
    monkeypatch.delitem(pgvector_config, "probe_connect_timeout_seconds")
    monkeypatch.delitem(pgvector_config, "probe_statement_timeout_milliseconds")
    cursor = FakeCursor(["knowledge_base", 12])
    monkeypatch.setattr(
        readiness.psycopg2,
        "connect",
        lambda database_url, **kwargs: FakeConnection(cursor),
    )

    assert readiness.check_readiness("postgresql://test").is_ready
