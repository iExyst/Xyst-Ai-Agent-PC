"""Poll durable local-time schedules and submit runs to the shared supervisor."""

from __future__ import annotations

import asyncio
import json
import logging
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo

from croniter import croniter

from xaa.storage.runs import RunStore
from xaa.storage.schedules import (
    OccurrenceOutcome,
    ScheduleStore,
    advance_local,
    cron_uses_seconds,
    local_instant,
    parse_local_time,
)

logger = logging.getLogger(__name__)
MIN_MISSED_GRACE_SECONDS = 120
MAX_MISSED_GRACE_SECONDS = 7200
MAX_DST_CATCHUP_LOOKBACK = 8


def missed_run_grace(
    frequency: str,
    recurrence: dict[str, Any],
    *,
    occurrence: datetime,
) -> timedelta:
    """Return Hermes' explicit or cadence-derived missed-run window."""
    grace_minutes = recurrence.get("grace_minutes")
    if (
        isinstance(grace_minutes, int)
        and not isinstance(grace_minutes, bool)
        and 0 <= grace_minutes <= 1440
    ):
        return timedelta(seconds=max(MIN_MISSED_GRACE_SECONDS, grace_minutes * 60))

    period_seconds: float | None = None
    if frequency == "daily":
        period_seconds = 24 * 60 * 60
    elif frequency == "weekly":
        period_seconds = 7 * 24 * 60 * 60
    elif frequency == "interval":
        interval_minutes = recurrence.get("interval_minutes")
        if isinstance(interval_minutes, int) and not isinstance(interval_minutes, bool):
            period_seconds = interval_minutes * 60
    elif frequency == "cron":
        expression = recurrence.get("cron_expression")
        if isinstance(expression, str):
            try:
                next_occurrence = croniter(
                    expression, occurrence, max_years_between_matches=50
                ).get_next(datetime)
            except (TypeError, ValueError, OverflowError):
                next_occurrence = occurrence
            period_seconds = (next_occurrence - occurrence).total_seconds()

    if period_seconds is None or period_seconds <= 0:
        return timedelta(seconds=MIN_MISSED_GRACE_SECONDS)
    return timedelta(
        seconds=max(
            MIN_MISSED_GRACE_SECONDS,
            min(int(period_seconds) // 2, MAX_MISSED_GRACE_SECONDS),
        )
    )


def _occurrence_at(start: datetime, frequency: str, index: int) -> datetime:
    """Calculate a recurrence wall time without walking missed occurrences."""
    if frequency == "daily":
        return start + timedelta(days=index)
    if frequency == "weekly":
        return start + timedelta(weeks=index)
    if frequency == "once":
        return start
    if frequency == "once_utc":
        return start
    raise ValueError("Unsupported saved schedule frequency.")


def due_occurrence(
    recurrence: dict[str, Any], timezone: str, now: datetime
) -> tuple[datetime, datetime | None, int] | None:
    """Return the latest due occurrence, its UTC instant and missed count."""
    frequency = recurrence["frequency"]
    current_instant = now.astimezone(UTC)
    if frequency in {"interval", "once_utc"}:
        start = datetime.fromisoformat(str(recurrence["next_at"]))
        if start.tzinfo is not None:
            raise ValueError("Unsupported saved UTC recurrence.")
        start_instant = start.replace(tzinfo=UTC)
        if start_instant > current_instant:
            return None
        if frequency == "once_utc":
            return start, start_instant, 1
        interval_minutes = recurrence.get("interval_minutes")
        if not isinstance(interval_minutes, int) or not 1 <= interval_minutes <= 5_256_000:
            raise ValueError("Unsupported saved interval recurrence.")
        interval = timedelta(minutes=interval_minutes)
        count = int((current_instant - start_instant) // interval) + 1
        latest_instant = start_instant + (interval * (count - 1))
        return latest_instant.replace(tzinfo=None), latest_instant, count
    expression = recurrence.get("cron_expression") if frequency == "cron" else None
    seconds_cron = cron_uses_seconds(expression if isinstance(expression, str) else None)
    start = parse_local_time(str(recurrence["next_at"]), preserve_seconds=seconds_cron)
    zone = ZoneInfo(timezone)
    local_now = now.astimezone(zone).replace(tzinfo=None, microsecond=0)
    if frequency == "cron":
        if not isinstance(expression, str) or (
            len(expression.split()) not in {5, 6} and not expression.startswith("@")
        ):
            raise ValueError("Unsupported saved cron expression.")
        if not seconds_cron:
            local_now = local_now.replace(second=0)
        latest = croniter(
            expression,
            local_now + (timedelta(seconds=1) if seconds_cron else timedelta(minutes=1)),
            max_years_between_matches=50,
        ).get_prev(datetime)
        if latest < start:
            return None
        previous = croniter(expression, latest, max_years_between_matches=50).get_prev(datetime)
        count = 2 if previous >= start else 1
        return latest, local_instant(latest, timezone), count
    if start > local_now:
        if start.date() != local_now.date():
            return None
        start_instant = local_instant(start, timezone)
        if start_instant is None or start_instant > current_instant:
            return None
    if frequency == "once":
        count = 1
    elif frequency == "daily":
        count = (local_now.date() - start.date()).days + 1
    elif frequency == "weekly":
        count = (local_now.date() - start.date()).days // 7 + 1
    else:
        raise ValueError("Unsupported saved schedule frequency.")
    latest = _occurrence_at(start, frequency, count - 1)
    instant = local_instant(latest, timezone)
    if latest > local_now and (instant is None or instant > current_instant):
        count -= 1
        if count == 0:
            return None
        latest = _occurrence_at(start, frequency, count - 1)
        instant = local_instant(latest, timezone)
    return latest, instant, count


class ScheduleService:
    def __init__(self, store: RunStore, submit: Callable[[str], None]) -> None:
        self.runs = store
        self.schedules = ScheduleStore(store)
        self.submit = submit
        self.task: asyncio.Task[None] | None = None

    def start(self) -> None:
        if self.task is None:
            self.task = asyncio.create_task(self.run(), name="schedule-service")

    async def close(self) -> None:
        task, self.task = self.task, None
        if task is not None:
            task.cancel()
            await asyncio.gather(task, return_exceptions=True)

    async def run(self) -> None:
        while True:
            try:
                self.tick()
                poll_interval = 0.25 if self._has_seconds_cron() else 2
            except Exception as exc:  # noqa: BLE001 - keep durable polling alive after a bad tick.
                logger.error("Schedule poll failed (%s)", type(exc).__name__)
                poll_interval = 2
            await asyncio.sleep(poll_interval)

    def _has_seconds_cron(self) -> bool:
        with self.runs.connection() as connection:
            rows = connection.execute("SELECT recurrence FROM schedules WHERE enabled=1").fetchall()
        for row in rows:
            try:
                recurrence = json.loads(row["recurrence"])
            except (TypeError, ValueError):
                continue
            if recurrence.get("frequency") == "cron" and cron_uses_seconds(
                recurrence.get("cron_expression")
            ):
                return True
        return False

    def tick(self, now: datetime | None = None) -> list[str]:
        current = now or datetime.now(UTC)
        if current.tzinfo is None:
            raise ValueError("Schedule clock must be timezone-aware.")
        current = current.astimezone(UTC)
        self.schedules.update_execution_states()
        run_ids: list[str] = []
        with self.runs.connection() as connection:
            connection.execute("BEGIN IMMEDIATE")
            rows = connection.execute("SELECT * FROM schedules WHERE enabled=1").fetchall()
            for schedule in rows:
                recurrence = json.loads(schedule["recurrence"])
                due = due_occurrence(recurrence, str(schedule["timezone"]), current)
                if due is None:
                    continue
                occurrence, instant, count = due
                frequency = recurrence["frequency"]
                policy = str(schedule["missed_run_policy"])
                if instant is None:
                    # A spring-forward gap can be the newest due wall time after
                    # downtime. Under run_once, still catch up one recent valid
                    # occurrence, then let the next poll record the gap as skipped.
                    if policy == "run_once" and frequency == "cron":
                        expression = str(recurrence["cron_expression"])
                        start = parse_local_time(
                            str(recurrence["next_at"]),
                            preserve_seconds=cron_uses_seconds(recurrence.get("cron_expression")),
                        )
                        iterator = croniter(expression, occurrence, max_years_between_matches=50)
                        for _ in range(MAX_DST_CATCHUP_LOOKBACK):
                            candidate = iterator.get_prev(datetime)
                            if candidate < start:
                                break
                            candidate_instant = local_instant(candidate, str(schedule["timezone"]))
                            if candidate_instant is not None:
                                occurrence, instant = candidate, candidate_instant
                                break
                    elif policy == "run_once" and count > 1:
                        start = parse_local_time(str(recurrence["next_at"]))
                        earliest = max(0, count - 1 - MAX_DST_CATCHUP_LOOKBACK)
                        for index in range(count - 2, earliest - 1, -1):
                            candidate = _occurrence_at(start, frequency, index)
                            candidate_instant = local_instant(
                                candidate,
                                str(schedule["timezone"]),
                            )
                            if candidate_instant is not None:
                                occurrence, instant = candidate, candidate_instant
                                break
                    if instant is None:
                        outcome: OccurrenceOutcome = "dst_skipped"
                    else:
                        outcome = "run"
                else:
                    late_by = current - instant
                    grace = missed_run_grace(
                        frequency,
                        recurrence,
                        occurrence=occurrence,
                    )
                    outcome = (
                        "missed" if policy == "skip" and (late_by > grace or count > 1) else "run"
                    )
                next_at = (
                    advance_local(
                        occurrence,
                        frequency,
                        str(recurrence["cron_expression"]) if frequency == "cron" else None,
                        int(recurrence["interval_minutes"]) if frequency == "interval" else None,
                    )
                    if frequency not in {"once", "once_utc"}
                    else None
                )
                occurrence_id = f"{schedule['id']}:{occurrence.isoformat(timespec='seconds' if cron_uses_seconds(recurrence.get('cron_expression')) else 'minutes')}"
                run_id = self.schedules.claim_occurrence(
                    connection,
                    schedule=schedule,
                    recurrence=recurrence,
                    occurrence_id=occurrence_id,
                    outcome=outcome,
                    next_at=next_at,
                )
                if run_id is not None:
                    run_ids.append(run_id)
        for run_id in run_ids:
            try:
                self.submit(run_id)
            except Exception as exc:  # noqa: BLE001 - later IDs and future polls must continue.
                logger.error(
                    "Scheduled run dispatch failed for %s (%s); the queued run remains durable "
                    "for supervisor recovery.",
                    run_id,
                    type(exc).__name__,
                )
        return run_ids
