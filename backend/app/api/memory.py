from datetime import datetime
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import and_, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database.models import Memory
from app.database.session import get_db
from app.schemas.memory import MemoryPage, MemoryResponse, MemorySearchResult
from app.services.memory_lifecycle import STATUS_ACTIVE, STATUS_FORGOTTEN
from app.services.memory_store import search_memories_simple

router = APIRouter(prefix="/api/memories", tags=["memories"])

MemoryStatusFilter = Literal["all", "active", "forgotten"]
MemoryCategoryFilter = Literal["all", "state", "event"]
MemorySort = Literal["relevance", "id_desc", "id_asc", "importance_desc", "updated_desc"]


def _sort_rows(rows: list[Memory], sort: str) -> list[Memory]:
    if sort == "id_desc":
        return sorted(rows, key=lambda row: row.id, reverse=True)
    if sort == "id_asc":
        return sorted(rows, key=lambda row: row.id)
    if sort == "importance_desc":
        return sorted(rows, key=lambda row: (row.importance or 0, row.id), reverse=True)
    if sort == "updated_desc":
        return sorted(
            rows,
            key=lambda row: (
                (row.content_updated_at or row.created_at).timestamp()
                if (row.content_updated_at or row.created_at)
                else 0.0,
                row.id,
            ),
            reverse=True,
        )
    return rows


def _cursor_of(row: Memory, sort: str) -> str:
    if sort == "importance_desc":
        return f"{row.importance or 0}|{row.id}"
    if sort == "updated_desc":
        stamp = row.content_updated_at or row.created_at
        return f"{stamp.isoformat() if stamp else ''}|{row.id}"
    return str(row.id)


def _apply_cursor(statement, sort: str, cursor: str):
    try:
        if sort in ("relevance", "id_desc"):
            return statement.where(Memory.id < int(cursor))
        if sort == "id_asc":
            return statement.where(Memory.id > int(cursor))
        value, _, raw_id = cursor.rpartition("|")
        cursor_id = int(raw_id)
        if sort == "importance_desc":
            importance = func.coalesce(Memory.importance, 0)
            return statement.where(
                or_(
                    importance < int(value),
                    and_(importance == int(value), Memory.id < cursor_id),
                )
            )
        if sort == "updated_desc":
            stamp = func.coalesce(Memory.content_updated_at, Memory.created_at)
            moment = datetime.fromisoformat(value) if value else None
            if moment is None:
                return statement.where(Memory.id < cursor_id)
            return statement.where(
                or_(stamp < moment, and_(stamp == moment, Memory.id < cursor_id))
            )
    except ValueError:
        return statement
    return statement


def _order_by(sort: str):
    if sort == "id_asc":
        return (Memory.id.asc(),)
    if sort == "importance_desc":
        return (func.coalesce(Memory.importance, 0).desc(), Memory.id.desc())
    if sort == "updated_desc":
        return (
            func.coalesce(Memory.content_updated_at, Memory.created_at).desc(),
            Memory.id.desc(),
        )
    return (Memory.id.desc(),)


@router.get("", response_model=MemoryPage)
async def list_memories(
    status: MemoryStatusFilter = "active",
    category: MemoryCategoryFilter = "all",
    limit: int = Query(default=50, ge=1, le=100),
    before_id: int | None = Query(default=None, ge=1),
    cursor: str | None = Query(default=None, max_length=100),
    sort: MemorySort = "id_desc",
    session: AsyncSession = Depends(get_db),
) -> MemoryPage:
    """One page of memories, highest id first.

    Written only by the front stage. There is no create, edit, or
    delete route, and no second query that prepends forgotten rows:
    ``status`` is the whole filter.
    """
    statement = select(Memory).order_by(*_order_by(sort))
    if cursor is not None:
        statement = _apply_cursor(statement, sort, cursor)
    elif before_id is not None:
        statement = statement.where(Memory.id < before_id)
    if status == STATUS_ACTIVE:
        statement = statement.where(Memory.status == STATUS_ACTIVE)
    elif status == STATUS_FORGOTTEN:
        statement = statement.where(Memory.status == STATUS_FORGOTTEN)
    if category != "all":
        statement = statement.where(Memory.category == category)
    count_statement = select(func.count()).select_from(Memory)
    if status == STATUS_ACTIVE:
        count_statement = count_statement.where(Memory.status == STATUS_ACTIVE)
    elif status == STATUS_FORGOTTEN:
        count_statement = count_statement.where(Memory.status == STATUS_FORGOTTEN)
    if category != "all":
        count_statement = count_statement.where(Memory.category == category)
    total = int(await session.scalar(count_statement) or 0)
    rows = list((await session.scalars(statement.limit(limit + 1))).all())
    has_more = len(rows) > limit
    page = rows[:limit]
    return MemoryPage(
        memories=[MemoryResponse.model_validate(row) for row in page],
        has_more=has_more,
        next_cursor=_cursor_of(page[-1], sort) if has_more and page else None,
        total=total,
    )


# Registered before /{memory_id} so the literal path is not parsed as an id.
@router.get("/search", response_model=MemorySearchResult)
async def search_memories(
    query: str = Query(min_length=1, max_length=500),
    status: MemoryStatusFilter = "active",
    category: MemoryCategoryFilter = "all",
    limit: int = Query(default=50, ge=1, le=100),
    sort: MemorySort = "relevance",
    session: AsyncSession = Depends(get_db),
) -> MemorySearchResult:
    """Relevance order, one shot.

    The search engine only — not ``agent_search`` — so recall,
    restore, and access stamps do not run. ``limit`` is passed
    through unchanged.
    """
    rows = await search_memories_simple(session, query, 10000, status=status)
    if category != "all":
        rows = [row for row in rows if row.category == category]
    total = len(rows)
    truncated = total > limit
    rows = _sort_rows(rows[:limit], sort)
    return MemorySearchResult(
        memories=[MemoryResponse.model_validate(row) for row in rows],
        truncated=truncated,
        total=total,
    )


@router.get("/{memory_id}", response_model=MemoryResponse)
async def get_memory(memory_id: int, session: AsyncSession = Depends(get_db)) -> Memory:
    memory = await session.get(Memory, memory_id)
    if memory is None:
        raise HTTPException(status_code=404, detail={"code": "memory_not_found"})
    return memory
