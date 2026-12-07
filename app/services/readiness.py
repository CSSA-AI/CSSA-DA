from dataclasses import dataclass
import logging
from typing import Any

import psycopg2
from psycopg2 import sql

from app.core.config import rag_config, settings
from app.core.postgres import connection_kwargs
from app.services.rag.model_registry import (
    ModelRegistryStatus,
    model_registry,
)


logger = logging.getLogger(__name__)


def probe_connection_kwargs(database_url: str) -> dict[str, object]:
    """Connection limits for the health endpoints (/ready, /status).

    The load balancer gives /ready a fixed time to answer (`timeout` in the
    health_check block of infra/alb.tf). The probe must fail inside that,
    so the 503 it builds -- with a reason -- reaches the caller instead of
    the load balancer cutting the request off and logging nothing useful.

    The statement timeout applies to each statement, not to the probe as a
    whole, so the worst case is connect + (number of statements x statement
    timeout). tests/unit/test_readiness.py recomputes that from the real
    statement count and the real ALB timeout, and fails if it stops fitting.

    `.get` with defaults, like every other read of this block: the lookup runs
    inside the probe's `try`, where a KeyError from a misspelled key would be
    reported as "Database is unavailable" on a database that is fine.
    """
    pgvector_config = rag_config["pgvector"]
    return connection_kwargs(
        database_url,
        connect_timeout_seconds=pgvector_config.get(
            "probe_connect_timeout_seconds", 2
        ),
        statement_timeout_milliseconds=pgvector_config.get(
            "probe_statement_timeout_milliseconds", 800
        ),
    )


@dataclass(frozen=True)
class ReadinessCheck:
    status: str
    database: str
    knowledge_base_rows: int
    embedding_model: str
    embedding_revision: str | None
    models: ModelRegistryStatus
    reason: str | None = None

    @property
    def is_ready(self) -> bool:
        return self.status == "ready"

    def to_dict(self) -> dict[str, Any]:
        payload = {
            "status": self.status,
            "database": self.database,
            "knowledge_base_rows": self.knowledge_base_rows,
            "embedding_model": self.embedding_model,
            "embedding_revision": self.embedding_revision,
            "models": self.models.to_dict(),
        }
        if self.reason:
            payload["reason"] = self.reason
        return payload


def check_readiness(database_url: str | None = None) -> ReadinessCheck:
    retriever_config = rag_config["retriever"]
    pgvector_config = rag_config["pgvector"]
    embedding_model = retriever_config["embedding_model"]
    embedding_revision = retriever_config.get("embedding_revision")
    table_name = pgvector_config["table_name"]
    database_url = database_url or settings.DATABASE_URL
    model_status = model_registry.status()

    if not database_url:
        return ReadinessCheck(
            status="not_ready",
            database="missing",
            knowledge_base_rows=0,
            embedding_model=embedding_model,
            embedding_revision=embedding_revision,
            models=model_status,
            reason="DATABASE_URL is not configured",
        )

    try:
        with psycopg2.connect(
            database_url,
            **probe_connection_kwargs(database_url),
        ) as connection:
            with connection.cursor() as cursor:
                # No separate "SELECT 1" first: this statement already proves
                # the database answers, and every statement here costs up to
                # one probe statement timeout against the ALB's deadline.
                cursor.execute("SELECT to_regclass(%s);", (table_name,))
                if cursor.fetchone()[0] is None:
                    return ReadinessCheck(
                        status="not_ready",
                        database="ok",
                        knowledge_base_rows=0,
                        embedding_model=embedding_model,
                        embedding_revision=embedding_revision,
                        models=model_status,
                        reason=f"{table_name} table does not exist",
                    )

                cursor.execute(
                    sql.SQL("""
                        SELECT COUNT(*)
                        FROM {table}
                        WHERE embedding_model = %s
                          AND embedding_revision IS NOT DISTINCT FROM %s;
                    """).format(table=sql.Identifier(table_name)),
                    (embedding_model, embedding_revision),
                )
                row_count = cursor.fetchone()[0]
    except Exception:
        logger.exception("Database readiness check failed")
        return ReadinessCheck(
            status="not_ready",
            database="unavailable",
            knowledge_base_rows=0,
            embedding_model=embedding_model,
            embedding_revision=embedding_revision,
            models=model_status,
            reason="Database is unavailable",
        )

    if row_count == 0:
        return ReadinessCheck(
            status="not_ready",
            database="ok",
            knowledge_base_rows=0,
            embedding_model=embedding_model,
            embedding_revision=embedding_revision,
            models=model_status,
            reason=(
                "knowledge_base has no rows for the active embedding "
                "model/revision"
            ),
        )

    if not model_status.is_ready:
        return ReadinessCheck(
            status="not_ready",
            database="ok",
            knowledge_base_rows=row_count,
            embedding_model=embedding_model,
            embedding_revision=embedding_revision,
            models=model_status,
            reason="RAG models are not ready",
        )

    return ReadinessCheck(
        status="ready",
        database="ok",
        knowledge_base_rows=row_count,
        embedding_model=embedding_model,
        embedding_revision=embedding_revision,
        models=model_status,
    )
