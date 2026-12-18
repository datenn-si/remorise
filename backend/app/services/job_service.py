import asyncio
import logging
import time
from contextlib import nullcontext
from typing import Any

from openai import AsyncOpenAI
from sqlalchemy import delete, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.config import Settings
from app.database.models import Message, PostJob, Summary, utc_now
from app.schemas.character import CharacterConfig
from app.services import (
    context_budget,
    memory_lifecycle,
    raw_log_service,
    retention_service,
    summary_service,
)
from app.services.context_manager import count_tokens
from app.services.inference_status import BACKGROUND_RETENTION, InferenceActivity

logger = logging.getLogger(__name__)

JOB_SUMMARY = "summary"

# Retention and decay work on day-scale thresholds, so running them on
# every poll cycle (seconds) only holds the inference lock for full
# scans. Once an hour is plenty; jobs still run on every cycle.
RETENTION_INTERVAL_SECONDS = 3600.0


async def enqueue_job(
    session: AsyncSession,
    kind: str,
    start_message_id: int,
    end_message_id: int,
) -> PostJob:
    """Register a post-processing job, deduplicated by (kind, range)."""
    existing = await session.scalar(
        select(PostJob).where(
            PostJob.kind == kind,
            PostJob.start_message_id == start_message_id,
            PostJob.end_message_id == end_message_id,
        )
    )
    if existing is not None:
        return existing
    job = PostJob(
        kind=kind,
        start_message_id=start_message_id,
        end_message_id=end_message_id,
        status="pending",
    )
    session.add(job)
    try:
        await session.commit()
    except IntegrityError:
        await session.rollback()
        existing = await session.scalar(
            select(PostJob).where(
                PostJob.kind == kind,
                PostJob.start_message_id == start_message_id,
                PostJob.end_message_id == end_message_id,
            )
        )
        if existing is None:
            raise
        return existing
    await session.refresh(job)
    return job


def _latest_turn_usage(rows: list[Message]) -> int | None:
    """prompt_tokens + completion_tokens of the newest assistant turn.

    None when that turn stored no usage (or there is no assistant turn
    yet). An older turn's usage is not a substitute.
    """
    for row in reversed(rows):
        if row.role != "assistant":
            continue
        usage = (row.metadata_json or {}).get("usage")
        if not isinstance(usage, dict):
            return None
        try:
            prompt = int(usage.get("prompt_tokens") or 0)
            completion = int(usage.get("completion_tokens") or 0)
        except (TypeError, ValueError):
            return None
        return prompt + completion
    return None


async def _active_summary(session: AsyncSession) -> Summary | None:
    return await session.scalar(
        select(Summary)
        .where(Summary.active.is_(True), Summary.archived_at.is_(None))
        .order_by(Summary.id.desc())
    )


async def _unsummarized_messages(session: AsyncSession, covered_until: int) -> list[Message]:
    return list(
        (
            await session.scalars(
                select(Message)
                .where(Message.archived_at.is_(None), Message.id > covered_until)
                .order_by(Message.id.asc())
            )
        ).all()
    )


async def maybe_enqueue_summary(
    session: AsyncSession,
    settings: Settings,
    character: CharacterConfig,
    activity: InferenceActivity | None = None,
) -> PostJob | None:
    """Enqueue a summary when the latest turn's context crossed the ratio.

    The decision uses that turn's raw usage (prompt + completion), and
    only once per turn: a summary newer than the latest assistant turn
    means that turn already triggered one, so wait for the next turn
    instead of rejudging with its pre-summary usage. Only
    a turn with no usage falls back to tokenizing the unsummarized
    context. The range then keeps the protected tail and enough older
    messages to land on ``context_target_ratio``. Counting missing
    token keys happens here, inside the worker, and only for the model
    that is current at this decision.
    """
    summary = await _active_summary(session)
    covered_until = summary.end_message_id if summary else 0
    rows = await _unsummarized_messages(session, covered_until)
    if not rows:
        return None
    if summary is not None:
        latest_assistant = next((row for row in reversed(rows) if row.role == "assistant"), None)
        if latest_assistant is not None and summary.created_at >= latest_assistant.created_at:
            return None
    threshold = int(settings.llm_context_size * settings.context_summary_ratio)
    usage = _latest_turn_usage(rows)
    if usage is None:
        serialized = (
            (summary.content if summary else "")
            + "\n"
            + "\n".join(f"{row.role}: {row.content}" for row in rows)
        )
        usage = await count_tokens(serialized, settings)
    if usage < threshold:
        return None

    holder = activity.background(JOB_SUMMARY) if activity is not None else nullcontext()
    async with holder:
        await context_budget.fill_current_model_tokens(session, settings, rows, summary)
        profile = await context_budget.load_profile(session)
        fixed_tokens = await context_budget.fixed_prompt_tokens(
            session, settings, character, profile
        )
        state_tokens = await context_budget.state_line_tokens(session, settings)

    model = settings.llm_model
    previous = context_budget.model_count(summary.token if summary else None, model) or 0
    estimate = context_budget.summary_token_estimate(previous, settings.llm_max_tokens)
    budget = context_budget.older_keep_budget(
        settings,
        summary_tokens=estimate,
        fixed_tokens=fixed_tokens,
        state_tokens=state_tokens,
    )
    older, _protected = context_budget.split_protected(rows, settings.summary_protected_messages)
    if not older:
        await session.commit()
        return None
    tokens = {row.id: context_budget.model_count(row.token, model) or 0 for row in older}
    end_id = context_budget.summary_range_end(older, tokens, budget)
    if end_id is None:
        await session.commit()
        return None
    return await enqueue_job(session, JOB_SUMMARY, older[0].id, end_id)


async def pipeline_status(session: AsyncSession) -> dict[str, Any]:
    summary = await session.scalar(
        select(Summary)
        .where(Summary.active.is_(True), Summary.archived_at.is_(None))
        .order_by(Summary.id.desc())
    )
    covered_until = summary.end_message_id if summary else None
    unsummarized = await session.scalar(
        select(func.count(Message.id)).where(
            Message.archived_at.is_(None),
            Message.id > (covered_until or 0),
        )
    )
    pending = await session.scalar(
        select(func.count(PostJob.id)).where(PostJob.status == "pending")
    )
    running = await session.scalar(
        select(func.count(PostJob.id)).where(PostJob.status == "running")
    )
    return {
        "summarized_until_message_id": covered_until,
        "unsummarized_messages": int(unsummarized or 0),
        "pending_jobs": int(pending or 0),
        "running_jobs": int(running or 0),
    }


async def recover_jobs(session: AsyncSession, settings: Settings) -> None:
    jobs = list(
        (
            await session.scalars(select(PostJob).where(PostJob.status.in_(("running", "failed"))))
        ).all()
    )
    changed = False
    for job in jobs:
        if job.status == "running" or job.attempts < settings.job_max_attempts:
            job.status = "pending"
            job.updated_at = utc_now()
            changed = True
    if changed:
        await session.commit()


async def execute_job(
    session_factory: async_sessionmaker[AsyncSession],
    client: AsyncOpenAI,
    settings: Settings,
    job_id: int,
) -> bool:
    """Execute one job. Callers must hold the shared inference lock.

    Returns True when the job completed.
    """
    async with session_factory() as session:
        job = await session.get(PostJob, job_id)
        if job is None or job.status == "done":
            return True
        job.status = "running"
        job.attempts += 1
        job.updated_at = utc_now()
        await session.commit()
        kind, start_id, end_id = job.kind, job.start_message_id, job.end_message_id

    success = False
    error: str | None = None
    try:
        async with session_factory() as session:
            if kind == JOB_SUMMARY:
                success = await summary_service.summarize_range(
                    session, client, settings, start_id, end_id, job_id=job_id
                )
            else:
                error = f"unknown_job_kind:{kind}"
    except Exception as exc:  # noqa: BLE001 - job failures must not kill the worker
        logger.exception("Post-processing job %s failed", job_id)
        error = str(exc)

    async with session_factory() as session:
        job = await session.get(PostJob, job_id)
        if job is None:
            return success
        if success:
            job.status = "done"
            job.error = None
        else:
            job.status = "failed"
            job.error = error or "job_failed"
        job.updated_at = utc_now()
        await session.commit()
    return success


async def drain_pending_jobs(
    session_factory: async_sessionmaker[AsyncSession],
    client: AsyncOpenAI,
    settings: Settings,
    inference_lock: asyncio.Lock,
    activity: InferenceActivity | None = None,
) -> int:
    tracker = activity if activity is not None else InferenceActivity()
    executed = 0
    while True:
        async with session_factory() as session:
            row = (
                await session.execute(
                    select(PostJob.id, PostJob.kind)
                    .where(PostJob.status == "pending")
                    .order_by(PostJob.created_at.asc(), PostJob.id.asc())
                    .limit(1)
                )
            ).first()
        if row is None:
            return executed
        job_id, job_kind = row
        async with inference_lock, tracker.background(job_kind):
            await execute_job(session_factory, client, settings, job_id)
        executed += 1


async def purge_expired_archives(
    session: AsyncSession, settings: Settings, now: Any = None
) -> tuple[int, int]:
    from datetime import timedelta

    if settings.archive_retention_days <= 0:
        return 0, 0
    cutoff = (now or utc_now()) - timedelta(days=settings.archive_retention_days)
    messages = await session.execute(
        delete(Message).where(Message.archived_at.is_not(None), Message.archived_at < cutoff)
    )
    summaries = await session.execute(
        delete(Summary).where(Summary.archived_at.is_not(None), Summary.archived_at < cutoff)
    )
    await session.commit()
    return messages.rowcount or 0, summaries.rowcount or 0


async def worker_loop(app: Any) -> None:
    """Single background worker: FIFO jobs, retention, and archive purge.

    Every LLM call made here runs under the shared inference lock, so a
    background inference is never concurrent with (and is never interrupted
    by) a foreground chat generation; the next turn simply waits.
    """
    settings: Settings = app.state.settings
    session_factory = app.state.session_factory
    client: AsyncOpenAI = app.state.llm_client
    inference_lock: asyncio.Lock = app.state.inference_lock
    activity: InferenceActivity = app.state.inference_activity
    notify: asyncio.Event = app.state.job_notify
    next_retention_at = 0.0
    warmup = getattr(app.state, "model_warmup", None)
    if warmup is not None:
        await warmup
    while True:
        try:
            async with session_factory() as session:
                await recover_jobs(session, settings)
            # Token columns are merged here and on the chat turn. Both
            # hold this lock, so a recount cannot drop a count the turn
            # just wrote.
            async with inference_lock:
                async with session_factory() as session:
                    await maybe_enqueue_summary(session, settings, app.state.character, activity)
            await drain_pending_jobs(
                session_factory, client, settings, inference_lock, activity=activity
            )
            if time.monotonic() >= next_retention_at:
                next_retention_at = time.monotonic() + RETENTION_INTERVAL_SECONDS
                async with inference_lock, activity.background(BACKGROUND_RETENTION):
                    async with session_factory() as session:
                        await retention_service.process_expired_logs(session, settings)
                        await purge_expired_archives(session, settings)
                        await raw_log_service.purge_expired_raw_logs(session, settings)
                        await memory_lifecycle.apply_memory_decay(session, settings)
        except asyncio.CancelledError:
            raise
        except Exception:
            logger.exception("Post-processing worker cycle failed")
        try:
            await asyncio.wait_for(notify.wait(), timeout=settings.job_poll_interval_seconds)
        except TimeoutError:
            pass
        notify.clear()
