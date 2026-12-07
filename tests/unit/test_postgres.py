from app.core import postgres
from app.core.postgres import connection_kwargs


def test_every_connection_carries_the_dead_network_limits():
    # Case 3 in app/core/postgres.py: a connection that was up and then lost
    # its network is bounded by neither timeout, only by these.
    kwargs = connection_kwargs(
        "postgresql://user:pw@db:5432/app",
        connect_timeout_seconds=5,
    )

    assert kwargs["connect_timeout"] == 5
    assert kwargs["keepalives"] == 1
    assert kwargs["keepalives_idle"] == postgres.KEEPALIVES_IDLE_SECONDS
    assert kwargs["keepalives_interval"] == (
        postgres.KEEPALIVES_INTERVAL_SECONDS
    )
    assert kwargs["keepalives_count"] == postgres.KEEPALIVES_COUNT
    assert kwargs["tcp_user_timeout"] == (
        postgres.TCP_USER_TIMEOUT_MILLISECONDS
    )


def test_no_statement_timeout_means_no_options_keyword():
    kwargs = connection_kwargs(
        "postgresql://user:pw@db:5432/app",
        connect_timeout_seconds=5,
    )

    # Passing options="" would still replace options in the URL.
    assert "options" not in kwargs


def test_statement_timeout_goes_into_options():
    kwargs = connection_kwargs(
        "postgresql://user:pw@db:5432/app",
        connect_timeout_seconds=5,
        statement_timeout_milliseconds=800,
    )

    assert kwargs["options"] == "-c statement_timeout=800"


def test_options_already_in_a_url_are_kept():
    # libpq lets a keyword override the connection string, so passing only
    # the timeout would silently drop this search_path -- and to_regclass
    # would then look for the table in the wrong schema.
    kwargs = connection_kwargs(
        "postgresql://user:pw@db:5432/app?options=-c%20search_path%3Dkb",
        connect_timeout_seconds=5,
        statement_timeout_milliseconds=800,
    )

    assert kwargs["options"] == (
        "-c search_path=kb -c statement_timeout=800"
    )


def test_options_already_in_a_keyword_dsn_are_kept():
    kwargs = connection_kwargs(
        "host=db dbname=app options='-c search_path=kb'",
        connect_timeout_seconds=5,
        statement_timeout_milliseconds=800,
    )

    assert kwargs["options"] == (
        "-c search_path=kb -c statement_timeout=800"
    )
