"""Each test runs in its own new database, which is dropped afterwards."""
import subprocess
import sys
from uuid import uuid4

import pytest
from alembic import command
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.pool import NullPool

from vector_backend.storage.pg import alembic_config, run_database_migrations, sync_pg_url

CHAT_TABLES, FEEDBACK_TABLE, HEAD = "ac8bbbe6d3cc", "b1f2e3d4c5a6", "c6d7e8f9a0b1"


@pytest.fixture
def db(empty_database_url):
    """A new, empty database, with its Alembic configuration in .alembic."""
    engine = create_engine(sync_pg_url(empty_database_url), poolclass=NullPool)
    engine.alembic = alembic_config(empty_database_url)
    return engine


def tables(db):
    """Helper: names of all tables except Alembic's own."""
    return set(inspect(db).get_table_names()) - {"alembic_version"}


def add_chat(connection):
    """Helper: insert a conversation with two answers and one tool call; return their IDs."""
    ids = {"thread": uuid4(), "rated": uuid4(), "unrated": uuid4(), "call": uuid4()}
    connection.execute(text("INSERT INTO conversations (id, user_id) VALUES (:thread, 'u')"), ids)
    connection.execute(text(
        "INSERT INTO messages (id, conversation_id, role, content) VALUES "
        "(:rated, :thread, 'assistant', 'a'), (:unrated, :thread, 'assistant', 'b')"), ids)
    connection.execute(text(
        "INSERT INTO tool_calls (id, message_id, tool_name, args_json) "
        "VALUES (:call, :rated, 'document_search', '{}')"), ids)
    return ids


def inline_ratings(db, ids):
    """Helper: the ratings of the rated answer, the unrated one, and the tool call."""
    with db.connect() as connection:
        messages = dict(connection.execute(text("SELECT id, feedback FROM messages")).all())
        call = connection.scalar(text("SELECT feedback FROM tool_calls WHERE id = :call"), ids)
    return messages[ids["rated"]], messages[ids["unrated"]], call


def test_ratings_survive_upgrade_downgrade_and_reupgrade(db):
    command.upgrade(db.alembic, CHAT_TABLES)
    assert tables(db) == {"conversations", "messages", "tool_calls"}
    assert "feedback" not in {c["name"] for c in inspect(db).get_columns("messages")}

    command.upgrade(db.alembic, FEEDBACK_TABLE)
    assert "feedback" in tables(db)
    with db.begin() as connection:
        ids = add_chat(connection)
        connection.execute(text("INSERT INTO feedback (message_id, feedback_value) VALUES (:rated, 1)"), ids)
        connection.execute(text("INSERT INTO feedback (tool_call_id, feedback_value) VALUES (:call, -1)"), ids)

    command.upgrade(db.alembic, "head")
    assert tables(db) == {"conversations", "messages", "tool_calls"}
    assert inline_ratings(db, ids) == (1, None, -1)

    command.downgrade(db.alembic, FEEDBACK_TABLE)
    with db.connect() as connection:
        rows = connection.execute(text(
            "SELECT message_id, tool_call_id, feedback_value FROM feedback")).all()
    assert {tuple(r) for r in rows} == {(ids["rated"], None, 1), (None, ids["call"], -1)}

    command.upgrade(db.alembic, "head")
    command.upgrade(db.alembic, "head")
    assert inline_ratings(db, ids) == (1, None, -1)

    command.downgrade(db.alembic, "base")
    assert tables(db) == set()


def test_constraints_indexes_and_cascades(db):
    command.upgrade(db.alembic, "head")
    with db.begin() as connection:
        ids = add_chat(connection)
    for table, key in (("messages", "rated"), ("tool_calls", "call")):
        for value in (0, 2):
            with pytest.raises(IntegrityError, match=f"{table}_feedback_check"), db.begin() as c:
                c.execute(text(f"UPDATE {table} SET feedback = {value} WHERE id = :{key}"), ids)

    indexes = {i["name"]: i["column_names"]
               for t in ("conversations", "messages") for i in inspect(db).get_indexes(t)}
    assert indexes == {"idx_conv_user_time": ["user_id", "created_at"],
                       "idx_msg_conv_ts": ["conversation_id", "ts"]}

    with db.begin() as connection:
        connection.execute(text("DELETE FROM conversations WHERE id = :thread"), ids)
        assert connection.scalar(text(
            "SELECT (SELECT count(*) FROM messages) + (SELECT count(*) FROM tool_calls)")) == 0


@pytest.mark.parametrize("columns, values", [
    ("message_id, tool_call_id", ":rated, :call"),      # two targets
    ("message_id, tool_call_id", "NULL, NULL"),         # no target
])
def test_intermediate_table_needs_exactly_one_target(db, columns, values):
    command.upgrade(db.alembic, FEEDBACK_TABLE)
    with db.begin() as connection:
        ids = add_chat(connection)
    with pytest.raises(IntegrityError, match="feedback_target_check"), db.begin() as connection:
        connection.execute(
            text(f"INSERT INTO feedback ({columns}, feedback_value) VALUES ({values}, 1)"), ids)


def test_processes_starting_together(empty_database_url, db):
    script = ("import asyncio, sys; from vector_backend.storage.pg import run_database_migrations; "
              "asyncio.run(run_database_migrations(sys.argv[1]))")
    processes = [subprocess.Popen([sys.executable, "-c", script, empty_database_url],
                                  stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
                 for _ in range(3)]
    for process in processes:
        _, errors = process.communicate(timeout=60)
        assert process.returncode == 0, errors.decode()
    with db.connect() as connection:
        assert connection.scalar(text("SELECT version_num FROM alembic_version")) == HEAD


@pytest.mark.asyncio
async def test_unreachable_database_gives_a_clear_error():
    with pytest.raises(RuntimeError, match="PG_URL") as error:
        await run_database_migrations("postgresql+asyncpg://u:hunter2@127.0.0.1:1/x_test")
    assert "hunter2" not in str(error.value)
