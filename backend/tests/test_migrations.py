import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import async_sessionmaker

from app.database import migrations
from app.database.migrations import apply_migrations
from app.database.models import Base
from app.database.session import create_engine, initialize_database
from app.services import job_service


async def _version(engine) -> int | None:
    async with engine.connect() as connection:
        return await connection.scalar(text("SELECT version FROM schema_version"))


async def _stamp(engine, version: int) -> None:
    async with engine.begin() as connection:
        await connection.execute(
            text("CREATE TABLE IF NOT EXISTS schema_version (version INTEGER NOT NULL)")
        )
        await connection.execute(text("DELETE FROM schema_version"))
        await connection.execute(
            text("INSERT INTO schema_version (version) VALUES (:version)"),
            {"version": version},
        )


async def test_initialize_database_stamps_schema_version(tmp_path) -> None:
    engine = create_engine(f"sqlite+aiosqlite:///{tmp_path / 'fresh.db'}")
    factory = async_sessionmaker(engine, expire_on_commit=False)
    await initialize_database(engine, factory)
    assert await _version(engine) == migrations.SCHEMA_VERSION
    await engine.dispose()


async def test_unstamped_database_is_stamped_without_losing_data(tmp_path) -> None:
    engine = create_engine(f"sqlite+aiosqlite:///{tmp_path / 'legacy.db'}")
    async with engine.begin() as connection:
        await connection.run_sync(Base.metadata.create_all)
        await connection.execute(
            text(
                "INSERT INTO messages (role, content, created_at) "
                "VALUES ('user', 'kept', '2026-01-01 00:00:00')"
            )
        )
    assert await apply_migrations(engine) == migrations.SCHEMA_VERSION
    assert await _version(engine) == migrations.SCHEMA_VERSION
    async with engine.connect() as connection:
        assert await connection.scalar(text("SELECT content FROM messages")) == "kept"
    await engine.dispose()


async def test_migration_steps_run_in_order_and_stamp_each(tmp_path, monkeypatch) -> None:
    engine = create_engine(f"sqlite+aiosqlite:///{tmp_path / 'steps.db'}")
    await _stamp(engine, 1)

    async def to_two(connection) -> None:
        await connection.execute(text("CREATE TABLE marker_two (id INTEGER)"))

    async def to_three(connection) -> None:
        await connection.execute(text("CREATE TABLE marker_three (id INTEGER)"))

    monkeypatch.setattr(migrations, "SCHEMA_VERSION", 3)
    monkeypatch.setattr(migrations, "MIGRATIONS", {1: to_two, 2: to_three})
    assert await apply_migrations(engine) == 3
    assert await _version(engine) == 3
    async with engine.connect() as connection:
        names = set(
            await connection.scalars(text("SELECT name FROM sqlite_master WHERE type = 'table'"))
        )
    assert {"marker_two", "marker_three"} <= names
    await engine.dispose()


async def test_missing_step_stops_at_the_last_applied_version(tmp_path, monkeypatch) -> None:
    engine = create_engine(f"sqlite+aiosqlite:///{tmp_path / 'gap.db'}")
    await _stamp(engine, 1)

    async def to_two(connection) -> None:
        await connection.execute(text("CREATE TABLE marker_two (id INTEGER)"))

    monkeypatch.setattr(migrations, "SCHEMA_VERSION", 3)
    monkeypatch.setattr(migrations, "MIGRATIONS", {1: to_two})
    with pytest.raises(RuntimeError, match="No migration step"):
        await apply_migrations(engine)
    assert await _version(engine) == 2
    await engine.dispose()


async def test_v1_shaped_database_migrates_to_v2(tmp_path) -> None:
    engine = create_engine(f"sqlite+aiosqlite:///{tmp_path / 'v1.db'}")
    async with engine.begin() as connection:
        await connection.run_sync(Base.metadata.create_all)
        # Roll the fresh schema back to the v1 shape. Startup on a real
        # v1 database runs create_all first (which restores the table
        # below), then the migration step, so the step must tolerate
        # the table already existing.
        await connection.execute(text("DROP TABLE system_prompt_tokens"))
        await connection.execute(text("ALTER TABLE messages DROP COLUMN token"))
        await connection.execute(text("ALTER TABLE summaries DROP COLUMN token"))
    await _stamp(engine, 1)
    factory = async_sessionmaker(engine, expire_on_commit=False)
    await initialize_database(engine, factory)
    assert await _version(engine) == migrations.SCHEMA_VERSION
    async with engine.connect() as connection:
        message_columns = {
            row[1] for row in await connection.execute(text("PRAGMA table_info(messages)"))
        }
        summary_columns = {
            row[1] for row in await connection.execute(text("PRAGMA table_info(summaries)"))
        }
        tables = set(
            await connection.scalars(text("SELECT name FROM sqlite_master WHERE type = 'table'"))
        )
    assert "token" in message_columns
    assert "token" in summary_columns
    assert "system_prompt_tokens" in tables
    await engine.dispose()


async def test_v2_database_migrates_to_v3_keeping_jobs(tmp_path) -> None:
    engine = create_engine(f"sqlite+aiosqlite:///{tmp_path / 'v2.db'}")
    async with engine.begin() as connection:
        await connection.run_sync(Base.metadata.create_all)
        await connection.execute(text("DROP TABLE post_jobs"))
        await connection.execute(
            text(
                "CREATE TABLE post_jobs ("
                "id INTEGER NOT NULL, "
                "kind VARCHAR(30) NOT NULL, "
                "start_message_id INTEGER NOT NULL, "
                "end_message_id INTEGER NOT NULL, "
                "conversation_epoch INTEGER NOT NULL, "
                "status VARCHAR(20) NOT NULL, "
                "attempts INTEGER NOT NULL, "
                "error TEXT, "
                "result JSON, "
                "created_at DATETIME NOT NULL, "
                "updated_at DATETIME NOT NULL, "
                "PRIMARY KEY (id), "
                "CONSTRAINT uq_post_jobs_range UNIQUE "
                "(kind, conversation_epoch, start_message_id, end_message_id))"
            )
        )
        await connection.execute(text("CREATE INDEX ix_post_jobs_kind ON post_jobs (kind)"))
        await connection.execute(text("CREATE INDEX ix_post_jobs_status ON post_jobs (status)"))
        await connection.execute(
            text("CREATE INDEX ix_post_jobs_conversation_epoch ON post_jobs (conversation_epoch)")
        )
        await connection.execute(
            text(
                "CREATE TABLE conversation_meta ("
                "id INTEGER NOT NULL, "
                "epoch INTEGER NOT NULL, "
                "updated_at DATETIME NOT NULL, "
                "PRIMARY KEY (id))"
            )
        )
        await connection.execute(
            text(
                "INSERT INTO conversation_meta (id, epoch, updated_at) "
                "VALUES (1, 1, '2026-01-01 00:00:00')"
            )
        )
        await connection.execute(
            text(
                "INSERT INTO post_jobs ("
                "id, kind, start_message_id, end_message_id, conversation_epoch, "
                "status, attempts, error, result, created_at, updated_at"
                ") VALUES ("
                "7, 'summary', 3, 9, 1, 'failed', 2, 'llm_error', '{\"kept\": true}', "
                "'2026-06-01 00:00:00', '2026-06-01 01:00:00')"
            )
        )
    await _stamp(engine, 2)
    factory = async_sessionmaker(engine, expire_on_commit=False)
    await initialize_database(engine, factory)
    assert await _version(engine) == migrations.SCHEMA_VERSION
    async with engine.connect() as connection:
        columns = {row[1] for row in await connection.execute(text("PRAGMA table_info(post_jobs)"))}
        tables = set(
            await connection.scalars(text("SELECT name FROM sqlite_master WHERE type = 'table'"))
        )
        indexes = set(
            await connection.scalars(
                text(
                    "SELECT name FROM sqlite_master WHERE type = 'index' AND tbl_name = 'post_jobs'"
                )
            )
        )
        row = (
            await connection.execute(
                text(
                    "SELECT id, kind, start_message_id, end_message_id, status, attempts, "
                    "error, result, created_at, updated_at FROM post_jobs"
                )
            )
        ).one()
        table_sql = await connection.scalar(
            text("SELECT sql FROM sqlite_master WHERE type = 'table' AND name = 'post_jobs'")
        )
    assert "conversation_epoch" not in columns
    assert "conversation_meta" not in tables
    assert "ix_post_jobs_conversation_epoch" not in indexes
    assert {"ix_post_jobs_kind", "ix_post_jobs_status"} <= indexes
    assert "conversation_epoch" not in (table_sql or "")
    assert "UNIQUE (kind, start_message_id, end_message_id)" in " ".join((table_sql or "").split())
    assert row == (
        7,
        "summary",
        3,
        9,
        "failed",
        2,
        "llm_error",
        '{"kept": true}',
        "2026-06-01 00:00:00",
        "2026-06-01 01:00:00",
    )
    async with factory() as session:
        again = await job_service.enqueue_job(session, "summary", 3, 9)
        assert again.id == 7
        assert await session.scalar(text("SELECT COUNT(*) FROM post_jobs")) == 1
    await engine.dispose()


async def test_v3_database_migrates_to_v4_keeping_messages(tmp_path) -> None:
    engine = create_engine(f"sqlite+aiosqlite:///{tmp_path / 'v3.db'}")
    async with engine.begin() as connection:
        await connection.run_sync(Base.metadata.create_all)
        await connection.execute(text("DROP TABLE messages"))
        await connection.execute(
            text(
                "CREATE TABLE conversations ("
                "id INTEGER NOT NULL, "
                "created_at DATETIME NOT NULL, "
                "PRIMARY KEY (id))"
            )
        )
        await connection.execute(
            text(
                "CREATE TABLE messages ("
                "id INTEGER NOT NULL, "
                "conversation_id INTEGER NOT NULL, "
                "role VARCHAR(20) NOT NULL, "
                "content TEXT NOT NULL, "
                "token JSON, "
                "tool_calls JSON, "
                "tool_call_id VARCHAR(255), "
                "metadata JSON, "
                "archived_at DATETIME, "
                "created_at DATETIME NOT NULL, "
                "PRIMARY KEY (id), "
                "FOREIGN KEY(conversation_id) REFERENCES conversations (id) "
                "ON DELETE CASCADE)"
            )
        )
        await connection.execute(
            text("CREATE INDEX ix_messages_conversation_id ON messages (conversation_id)")
        )
        await connection.execute(
            text("CREATE INDEX ix_messages_archived_at ON messages (archived_at)")
        )
        await connection.execute(
            text("INSERT INTO conversations (id, created_at) VALUES (1, '2026-01-01 00:00:00')")
        )
        await connection.execute(
            text(
                "INSERT INTO messages ("
                "id, conversation_id, role, content, token, tool_calls, tool_call_id, "
                "metadata, archived_at, created_at"
                ") VALUES "
                "(4, 1, 'user', 'hello', '{\"m\": 3}', NULL, NULL, "
                "'{\"front_stage\": true}', NULL, '2026-06-01 00:00:00'), "
                "(5, 1, 'assistant', 'hi', NULL, '[{\"id\": \"c1\"}]', 'c1', "
                "NULL, '2026-06-02 00:00:00', '2026-06-01 01:00:00')"
            )
        )
    await _stamp(engine, 3)
    factory = async_sessionmaker(engine, expire_on_commit=False)
    await initialize_database(engine, factory)
    assert await _version(engine) == 4
    async with engine.connect() as connection:
        columns = {row[1] for row in await connection.execute(text("PRAGMA table_info(messages)"))}
        tables = set(
            await connection.scalars(text("SELECT name FROM sqlite_master WHERE type = 'table'"))
        )
        indexes = set(
            await connection.scalars(
                text(
                    "SELECT name FROM sqlite_master WHERE type = 'index' AND tbl_name = 'messages'"
                )
            )
        )
        rows = (
            await connection.execute(
                text(
                    "SELECT id, role, content, token, tool_calls, tool_call_id, "
                    "metadata, archived_at, created_at FROM messages ORDER BY id"
                )
            )
        ).all()
        table_sql = await connection.scalar(
            text("SELECT sql FROM sqlite_master WHERE type = 'table' AND name = 'messages'")
        )
    assert "conversation_id" not in columns
    assert columns == {
        "id",
        "role",
        "content",
        "token",
        "tool_calls",
        "tool_call_id",
        "metadata",
        "archived_at",
        "created_at",
    }
    assert "conversations" not in tables
    assert "ix_messages_conversation_id" not in indexes
    assert "ix_messages_archived_at" in indexes
    assert "conversation_id" not in (table_sql or "")
    assert [tuple(row) for row in rows] == [
        (
            4,
            "user",
            "hello",
            '{"m": 3}',
            None,
            None,
            '{"front_stage": true}',
            None,
            "2026-06-01 00:00:00",
        ),
        (
            5,
            "assistant",
            "hi",
            None,
            '[{"id": "c1"}]',
            "c1",
            None,
            "2026-06-02 00:00:00",
            "2026-06-01 01:00:00",
        ),
    ]
    await engine.dispose()


async def test_newer_database_is_refused(tmp_path) -> None:
    engine = create_engine(f"sqlite+aiosqlite:///{tmp_path / 'newer.db'}")
    await _stamp(engine, migrations.SCHEMA_VERSION + 1)
    with pytest.raises(RuntimeError, match="newer than this build"):
        await apply_migrations(engine)
    await engine.dispose()
