"""How this service opens a Postgres connection.

Every connection the service opens -- the retriever's pool, the readiness
probe, /status, the chat_interactions writer, the ops CLI -- gets its limits
from here, so "how long may talking to the database take" has one answer per
kind of caller instead of five hand-written copies of it.

Three different things can leave a caller waiting, and each needs its own
limit:

1. The connection never gets established. A host that drops packets sends no
   reply at all, and libpq would wait for the operating system to give up on
   the TCP handshake (~127s on Linux). `connect_timeout` bounds that. libpq
   treats anything below 2 seconds as 2, so 2 is the floor, not a choice.

2. The connection is up but a query runs long -- a lock wait, a sequential
   scan where an index was expected. `statement_timeout` bounds that, and it
   is enforced by the server: Postgres cancels the statement itself.

3. The connection was up, and then the network went away. The server never
   receives the query, so (2) has nothing to cancel, and (1) does not apply
   because no new connection is being made. This is the case that matters
   for the retriever's pool, whose connections live for the whole process.
   TCP keepalives notice a dead peer on an idle connection, and
   `tcp_user_timeout` (Linux only; libpq ignores it elsewhere) caps how long
   sent data may sit unacknowledged. Without them a checked-out connection
   blocks for the kernel's retransmission timeout, about 15 minutes.

Callers pass `**connection_kwargs(...)` to `psycopg2.connect` or to a pool.
Nothing here opens a connection or reads configuration; the callers decide the
budget, because only they know whose deadline they are answering to.
"""

from psycopg2.extensions import parse_dsn

# Case 3 above. A dead idle connection is noticed after roughly
# 10 + 5 * 3 = 25 seconds, and data the peer never acknowledges fails the
# connection after 15 seconds. Both are far longer than any query this
# service expects to run, so they never fire on a healthy network.
KEEPALIVES_IDLE_SECONDS = 10
KEEPALIVES_INTERVAL_SECONDS = 5
KEEPALIVES_COUNT = 3
TCP_USER_TIMEOUT_MILLISECONDS = 15_000


def connection_kwargs(
    database_url: str,
    *,
    connect_timeout_seconds: int,
    statement_timeout_milliseconds: int | None = None,
) -> dict[str, object]:
    """Connection keywords carrying the limits described in the module docstring.

    `statement_timeout_milliseconds=None` means no statement timeout at all,
    which is right for a caller with no deadline of its own (the ops CLI).

    The statement timeout travels in libpq's `options` keyword, and a keyword
    replaces whatever the connection string already said for it. So any
    `options` already present in `database_url` -- a `search_path`, say -- is
    kept and the timeout appended to it, rather than silently dropped.
    """
    kwargs: dict[str, object] = {
        "connect_timeout": connect_timeout_seconds,
        "keepalives": 1,
        "keepalives_idle": KEEPALIVES_IDLE_SECONDS,
        "keepalives_interval": KEEPALIVES_INTERVAL_SECONDS,
        "keepalives_count": KEEPALIVES_COUNT,
        "tcp_user_timeout": TCP_USER_TIMEOUT_MILLISECONDS,
    }
    if statement_timeout_milliseconds is not None:
        existing_options = parse_dsn(database_url).get("options", "")
        kwargs["options"] = " ".join(
            part
            for part in (
                existing_options,
                f"-c statement_timeout={statement_timeout_milliseconds}",
            )
            if part
        )
    return kwargs
