import logging
from collections.abc import Awaitable, Callable

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncConnection, AsyncEngine

logger = logging.getLogger(__name__)

# The schema version of the current model definitions. An unstamped
# database was just built by create_all from these definitions, so it
# is stamped at SCHEMA_VERSION without running steps. A database
# stamped by an older build runs the steps from that version.
SCHEMA_VERSION = 5

Migration = Callable[[AsyncConnection], Awaitable[None]]

# Steps keyed by the version they upgrade FROM: MIGRATIONS[v] takes a
# database at version v to version v + 1. A schema change that must
# rewrite existing data ships as one step here in the same change, and
# SCHEMA_VERSION is bumped to match. Steps run one transaction each,
# and the stamp is written inside the step's transaction, so a failed
# step leaves the database at its previous version.


async def _migrate_v1_to_v2(connection: AsyncConnection) -> None:
    """Add per-model token counts. Values are filled when used, not here."""
    await connection.execute(text("ALTER TABLE messages ADD COLUMN token JSON"))
    await connection.execute(text("ALTER TABLE summaries ADD COLUMN token JSON"))
    await connection.execute(
        text(
            "CREATE TABLE IF NOT EXISTS system_prompt_tokens ("
            "model_id VARCHAR(200) NOT NULL, "
            "content_hash VARCHAR(64) NOT NULL, "
            "token_count INTEGER NOT NULL, "
            "PRIMARY KEY (model_id, content_hash))"
        )
    )


async def _migrate_v2_to_v3(connection: AsyncConnection) -> None:
    """Drop conversation generation bookkeeping.

    ``conversation_epoch`` is part of the unique constraint, so SQLite
    has to rebuild the table to drop the column. ``create_all`` runs
    before this step and already builds the table without the column,
    so a database stamped below v3 can meet the new shape.
    """
    columns = {row[1] for row in await connection.execute(text("PRAGMA table_info(post_jobs)"))}
    if "conversation_epoch" in columns:
        await connection.execute(
            text(
                "CREATE TABLE post_jobs_new ("
                "id INTEGER NOT NULL, "
                "kind VARCHAR(30) NOT NULL, "
                "start_message_id INTEGER NOT NULL, "
                "end_message_id INTEGER NOT NULL, "
                "status VARCHAR(20) NOT NULL, "
                "attempts INTEGER NOT NULL, "
                "error TEXT, "
                "result JSON, "
                "created_at DATETIME NOT NULL, "
                "updated_at DATETIME NOT NULL, "
                "PRIMARY KEY (id), "
                "CONSTRAINT uq_post_jobs_range UNIQUE "
                "(kind, start_message_id, end_message_id))"
            )
        )
        await connection.execute(
            text(
                "INSERT INTO post_jobs_new ("
                "id, kind, start_message_id, end_message_id, status, attempts, "
                "error, result, created_at, updated_at"
                ") SELECT "
                "id, kind, start_message_id, end_message_id, status, attempts, "
                "error, result, created_at, updated_at "
                "FROM post_jobs"
            )
        )
        await connection.execute(text("DROP TABLE post_jobs"))
        await connection.execute(text("ALTER TABLE post_jobs_new RENAME TO post_jobs"))
        await connection.execute(text("CREATE INDEX ix_post_jobs_kind ON post_jobs (kind)"))
        await connection.execute(text("CREATE INDEX ix_post_jobs_status ON post_jobs (status)"))
    await connection.execute(text("DROP TABLE IF EXISTS conversation_meta"))


async def _migrate_v3_to_v4(connection: AsyncConnection) -> None:
    """Drop the leftover single-conversation table and column.

    ``conversation_id`` is a foreign key, so SQLite has to rebuild
    ``messages`` to drop the column. ``create_all`` runs before this
    step and already builds the table without the column, so a
    database stamped below v4 can meet the new shape.
    """
    columns = {row[1] for row in await connection.execute(text("PRAGMA table_info(messages)"))}
    if "conversation_id" in columns:
        await connection.execute(
            text(
                "CREATE TABLE messages_new ("
                "id INTEGER NOT NULL, "
                "role VARCHAR(20) NOT NULL, "
                "content TEXT NOT NULL, "
                "token JSON, "
                "tool_calls JSON, "
                "tool_call_id VARCHAR(255), "
                "metadata JSON, "
                "archived_at DATETIME, "
                "created_at DATETIME NOT NULL, "
                "PRIMARY KEY (id))"
            )
        )
        await connection.execute(
            text(
                "INSERT INTO messages_new ("
                "id, role, content, token, tool_calls, tool_call_id, "
                "metadata, archived_at, created_at"
                ") SELECT "
                "id, role, content, token, tool_calls, tool_call_id, "
                "metadata, archived_at, created_at "
                "FROM messages"
            )
        )
        await connection.execute(text("DROP TABLE messages"))
        await connection.execute(text("ALTER TABLE messages_new RENAME TO messages"))
        await connection.execute(
            text("CREATE INDEX ix_messages_archived_at ON messages (archived_at)")
        )
    await connection.execute(text("DROP TABLE IF EXISTS conversations"))


async def _migrate_v4_to_v5(connection: AsyncConnection) -> None:
    """Add the reading of the user's name to the profile row.

    ``create_all`` runs before this step and already builds the table
    with the column, so a database stamped below v5 can meet the new
    shape; only add the column when it is missing.
    """
    columns = {row[1] for row in await connection.execute(text("PRAGMA table_info(user_profile)"))}
    if "name_reading" not in columns:
        await connection.execute(
            text("ALTER TABLE user_profile ADD COLUMN name_reading VARCHAR(200)")
        )


MIGRATIONS: dict[int, Migration] = {
    1: _migrate_v1_to_v2,
    2: _migrate_v2_to_v3,
    3: _migrate_v3_to_v4,
    4: _migrate_v4_to_v5,
}


async def _read_version(connection: AsyncConnection) -> int | None:
    await connection.execute(
        text("CREATE TABLE IF NOT EXISTS schema_version (version INTEGER NOT NULL)")
    )
    return await connection.scalar(text("SELECT version FROM schema_version"))


async def _write_version(connection: AsyncConnection, version: int) -> None:
    await connection.execute(text("DELETE FROM schema_version"))
    await connection.execute(
        text("INSERT INTO schema_version (version) VALUES (:version)"),
        {"version": version},
    )


async def apply_migrations(engine: AsyncEngine) -> int:
    """Bring the database schema to SCHEMA_VERSION and return it.

    An unstamped database is stamped at SCHEMA_VERSION without running
    steps (see the note at SCHEMA_VERSION). A database stamped newer
    than this build is refused: running older code against a newer
    schema could corrupt data the newer build relies on.
    """
    async with engine.begin() as connection:
        current = await _read_version(connection)
        if current is None:
            await _write_version(connection, SCHEMA_VERSION)
            logger.info("Stamped unstamped database at schema version %d", SCHEMA_VERSION)
            return SCHEMA_VERSION
    if current > SCHEMA_VERSION:
        raise RuntimeError(
            f"Database schema version {current} is newer than this build "
            f"supports ({SCHEMA_VERSION}); refusing to start"
        )
    while current < SCHEMA_VERSION:
        step = MIGRATIONS.get(current)
        if step is None:
            raise RuntimeError(f"No migration step from schema version {current}")
        async with engine.begin() as connection:
            await step(connection)
            await _write_version(connection, current + 1)
        logger.info("Migrated database schema %d -> %d", current, current + 1)
        current += 1
    return current
