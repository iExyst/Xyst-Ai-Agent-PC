"""Durable schedules and transactionally claimed run occurrences."""

from __future__ import annotations

import hashlib
import json
import re
import sqlite3
import uuid
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Literal, cast
from zoneinfo import ZoneInfo

from croniter import croniter

from xaa.runtime.states import RunState
from xaa.storage.runs import RunStore, utc_now

ScheduleFrequency = Literal["once", "once_utc", "daily", "weekly", "cron", "interval"]
OccurrenceOutcome = Literal["run", "missed", "overlap_skipped", "dst_skipped"]
MAX_SCHEDULE_DELIVERY_ATTEMPTS = 3
_QUIET_HOURS = re.compile(r"^(?:[01][0-9]|2[0-3]):[0-5][0-9]-(?:[01][0-9]|2[0-3]):[0-5][0-9]$")


def validate_quiet_hours(value: str | None) -> str | None:
    """Validate a local daily notification quiet window in HH:MM-HH:MM form."""
    if value is None:
        return None
    if not _QUIET_HOURS.fullmatch(value):
        raise ValueError("Quiet hours must use HH:MM-HH:MM in the schedule timezone.")
    start, end = value.split("-")
    if start == end:
        raise ValueError("Quiet hours must have different start and end times.")
    return value


def quiet_hours_active(value: str | None, timezone: str, now: datetime) -> bool:
    """Whether a notification is currently inside its local quiet window."""
    if value is None:
        return False
    validate_quiet_hours(value)
    local = now.astimezone(ZoneInfo(timezone))
    minute = local.hour * 60 + local.minute
    start_text, end_text = value.split("-")
    start_hour, start_minute = (int(part) for part in start_text.split(":"))
    end_hour, end_minute = (int(part) for part in end_text.split(":"))
    start = start_hour * 60 + start_minute
    end = end_hour * 60 + end_minute
    return start <= minute < end if start < end else minute >= start or minute < end


def parse_local_time(value: str, *, preserve_seconds: bool = False) -> datetime:
    try:
        parsed = datetime.fromisoformat(value)
    except ValueError as exc:
        raise ValueError("Schedule time must be an ISO local date and time.") from exc
    if parsed.tzinfo is not None:
        raise ValueError("Schedule time must be local to its named timezone, without an offset.")
    return (
        parsed.replace(microsecond=0)
        if preserve_seconds
        else parsed.replace(second=0, microsecond=0)
    )


def cron_uses_seconds(expression: str | None) -> bool:
    return expression is not None and len(expression.split()) == 6


def local_instant(value: datetime, timezone: str) -> datetime | None:
    """Resolve a local time, choosing the earlier occurrence when clocks move back.

    Nonexistent spring-forward wall times return None and are recorded as skipped.
    """
    zone = ZoneInfo(timezone)
    candidate = value.replace(tzinfo=zone, fold=0)
    roundtrip = candidate.astimezone(UTC).astimezone(zone).replace(tzinfo=None)
    return candidate.astimezone(UTC) if roundtrip == value else None


def advance_local(
    value: datetime,
    frequency: ScheduleFrequency,
    cron_expression: str | None = None,
    interval_minutes: int | None = None,
) -> datetime:
    if frequency == "daily":
        from datetime import timedelta

        return value + timedelta(days=1)
    if frequency == "weekly":
        from datetime import timedelta

        return value + timedelta(weeks=1)
    if frequency == "cron":
        if cron_expression is None:
            raise ValueError("Cron recurrence is missing its expression.")
        return croniter(cron_expression, value, max_years_between_matches=50).get_next(datetime)
    if frequency == "interval":
        if interval_minutes is None or interval_minutes < 1:
            raise ValueError("Interval recurrence requires a positive duration in minutes.")
        from datetime import timedelta

        return value + timedelta(minutes=interval_minutes)
    return value


class ScheduleStore:
    def __init__(self, runs: RunStore) -> None:
        self.runs = runs

    def create(
        self,
        *,
        name: str | None = None,
        job_id: str | None = None,
        repeat_limit: int | None = None,
        enabled: bool = True,
        paused_reason: str | None = None,
        objective: str,
        acceptance_criteria: list[str],
        workspace: str | None,
        model: str,
        start_at: datetime,
        frequency: ScheduleFrequency,
        cron_expression: str | None = None,
        interval_minutes: int | None = None,
        schedule_display: str | None = None,
        timezone: str,
        missed_run_policy: Literal["skip", "run_once"],
        grace_minutes: int | None = None,
        max_iterations: int,
        max_seconds: int,
        mode: Literal["observe", "authorized_automation"] = "observe",
        procedure_trial: dict[str, Any] | None = None,
        procedure_trials: list[dict[str, Any]] | None = None,
        delivery_destination: str | None = None,
        failure_notification_destination: str | None = None,
        quiet_hours: str | None = None,
        idempotency_key: str | None = None,
        idempotency_payload_digest: str | None = None,
    ) -> dict[str, Any]:
        resolved_name = (name or objective[:200]).strip()
        if not resolved_name or len(resolved_name) > 200:
            raise ValueError("Schedule name must contain 1–200 characters.")
        if job_id is not None and re.fullmatch(r"[a-f0-9]{12}", job_id) is None:
            raise ValueError("Job ID must be 12 lowercase hexadecimal characters.")
        if repeat_limit is not None and repeat_limit < 1:
            raise ValueError("Repeat limit must be at least one.")
        if grace_minutes is not None and not 0 <= grace_minutes <= 1440:
            raise ValueError("Job grace_minutes must be between 0 and 1440.")
        if paused_reason is not None and enabled:
            raise ValueError("A paused reason is valid only for a disabled schedule.")
        if procedure_trial is not None and procedure_trials is not None:
            raise ValueError("Choose either one legacy procedure or a procedure list.")
        if procedure_trials is not None and len(procedure_trials) > 50:
            raise ValueError("A job can select at most 50 saved procedure snapshots.")
        if procedure_trials is not None:
            from xaa.storage.skills import MAX_PROCEDURE_SELECTION_SNAPSHOT_BYTES

            if len(json.dumps(procedure_trials, ensure_ascii=False).encode("utf-8")) > (
                MAX_PROCEDURE_SELECTION_SNAPSHOT_BYTES
            ):
                raise ValueError("Job procedure snapshots exceed the 8 MiB storage limit.")
        ZoneInfo(timezone)
        if frequency == "cron":
            if (
                cron_expression is None
                or len(cron_expression) > 128
                or (
                    len(cron_expression.split()) not in {5, 6}
                    and not cron_expression.startswith("@")
                )
                or not croniter.is_valid(cron_expression)
                or not croniter.match(cron_expression, start_at)
            ):
                raise ValueError(
                    "Cron recurrence requires a valid five- or six-field expression matching start_at."
                )
        elif frequency == "interval":
            if interval_minutes is None or not 1 <= interval_minutes <= 5_256_000:
                raise ValueError("Interval recurrence must be between 1 minute and 10 years.")
            if cron_expression is not None:
                raise ValueError("An interval recurrence cannot include a cron expression.")
            if start_at.tzinfo is not None:
                raise ValueError("Interval start times must be represented as naive UTC.")
        elif frequency == "once_utc" and start_at.tzinfo is not None:
            raise ValueError("Absolute one-shot times must be represented as naive UTC.")
        elif cron_expression is not None:
            raise ValueError("A cron expression is valid only for cron recurrence.")
        if mode == "authorized_automation" and not workspace:
            raise ValueError("Authorized automation requires an explicitly selected workspace.")
        quiet_hours = validate_quiet_hours(quiet_hours)
        if frequency not in {"interval", "once_utc"} and local_instant(start_at, timezone) is None:
            raise ValueError("This local time does not exist because of a daylight-saving change.")
        if (
            idempotency_key is not None
            and re.fullmatch(r"[A-Za-z0-9._:-]{1,128}", idempotency_key) is None
        ):
            raise ValueError("Idempotency key must contain 1–128 safe characters.")
        request_payload: dict[str, Any] = {
            "name": resolved_name,
            "job_id": job_id,
            "objective": objective,
            "acceptance_criteria": acceptance_criteria,
            "workspace": workspace,
            "mode": mode,
            "model": model,
            "start_at": start_at.isoformat(
                timespec="seconds"
                if frequency in {"interval", "once_utc"}
                or (frequency == "cron" and cron_uses_seconds(cron_expression))
                else "minutes"
            ),
            "frequency": frequency,
            "cron_expression": cron_expression,
            "interval_minutes": interval_minutes,
            "timezone": timezone,
            "missed_run_policy": missed_run_policy,
            "max_iterations": max_iterations,
            "max_seconds": max_seconds,
            "delivery_destination": delivery_destination,
            "failure_notification_destination": failure_notification_destination,
            "quiet_hours": quiet_hours,
        }
        if procedure_trial is not None:
            request_payload["procedure_trial"] = procedure_trial
        if procedure_trials is not None:
            request_payload["procedure_trials"] = procedure_trials
        if repeat_limit is not None:
            request_payload["repeat_limit"] = repeat_limit
        if grace_minutes is not None:
            request_payload["grace_minutes"] = grace_minutes
        if not enabled:
            request_payload["enabled"] = False
        request_digest = (
            idempotency_payload_digest
            or hashlib.sha256(
                json.dumps(request_payload, sort_keys=True, separators=(",", ":")).encode()
            ).hexdigest()
        )
        if idempotency_key is not None:
            with self.runs.connection() as connection:
                existing = connection.execute(
                    "SELECT payload_digest,schedule_id FROM idempotent_schedule_requests WHERE request_id=?",
                    (idempotency_key,),
                ).fetchone()
            if existing is not None:
                if existing["payload_digest"] != request_digest:
                    raise ValueError(
                        "Idempotency key was already used for a different schedule payload."
                    )
                result = self.get(existing["schedule_id"])
                if result is None:
                    raise RuntimeError("Idempotent schedule request points to a missing schedule.")
                return result
        identity = str(uuid.uuid4())
        now = utc_now()
        recurrence: dict[str, Any] = {
            "frequency": frequency,
            "next_at": start_at.isoformat(
                timespec="seconds"
                if frequency in {"interval", "once_utc"}
                or (frequency == "cron" and cron_uses_seconds(cron_expression))
                else "minutes"
            ),
            "acceptance_criteria": acceptance_criteria,
            "workspace": workspace,
            "model": model,
            "max_iterations": max_iterations,
            "max_seconds": max_seconds,
        }
        if paused_reason is not None:
            request_payload["paused_reason"] = paused_reason
        if procedure_trial is not None:
            recurrence["procedure_trial"] = procedure_trial
        if grace_minutes is not None:
            recurrence["grace_minutes"] = grace_minutes
        if procedure_trials is not None:
            recurrence["procedure_trials"] = procedure_trials
        if job_id is not None or repeat_limit is not None:
            recurrence["repeat"] = {"times": repeat_limit, "completed": 0}
        if paused_reason is not None:
            recurrence["paused_reason"] = paused_reason
        if not enabled and job_id is not None:
            recurrence["paused_at"] = utc_now()
        if cron_expression is not None:
            recurrence["cron_expression"] = cron_expression
        if interval_minutes is not None:
            recurrence["interval_minutes"] = interval_minutes
        if schedule_display is not None:
            recurrence["schedule_display"] = schedule_display
        with self.runs.connection() as connection:
            if idempotency_key is not None:
                connection.execute("BEGIN IMMEDIATE")
                existing = connection.execute(
                    "SELECT payload_digest,schedule_id FROM idempotent_schedule_requests WHERE request_id=?",
                    (idempotency_key,),
                ).fetchone()
                if existing is not None:
                    if existing["payload_digest"] != request_digest:
                        raise ValueError(
                            "Idempotency key was already used for a different schedule payload."
                        )
                    identity = existing["schedule_id"]
                else:
                    connection.execute(
                        "INSERT INTO schedules (id,name,job_id,objective,recurrence,mode,timezone,missed_run_policy,overlap_policy,quiet_hours,delivery_destination,failure_notification_destination,enabled,created_at,updated_at) VALUES (?,?,?,?,?,?,?,?,'skip',?,?,?,?,?,?)",
                        (
                            identity,
                            resolved_name,
                            job_id,
                            objective,
                            json.dumps(recurrence),
                            mode,
                            timezone,
                            missed_run_policy,
                            quiet_hours,
                            delivery_destination,
                            failure_notification_destination,
                            int(enabled),
                            now,
                            now,
                        ),
                    )
                    connection.execute(
                        "INSERT INTO idempotent_schedule_requests(request_id,payload_digest,schedule_id) VALUES (?,?,?)",
                        (idempotency_key, request_digest, identity),
                    )
            else:
                connection.execute(
                    "INSERT INTO schedules (id,name,job_id,objective,recurrence,mode,timezone,missed_run_policy,overlap_policy,quiet_hours,delivery_destination,failure_notification_destination,enabled,created_at,updated_at) VALUES (?,?,?,?,?,?,?,?,'skip',?,?,?,?,?,?)",
                    (
                        identity,
                        resolved_name,
                        job_id,
                        objective,
                        json.dumps(recurrence),
                        mode,
                        timezone,
                        missed_run_policy,
                        quiet_hours,
                        delivery_destination,
                        failure_notification_destination,
                        int(enabled),
                        now,
                        now,
                    ),
                )
        result = self.get(identity)
        assert result is not None
        return result

    def get_idempotent_request(
        self, idempotency_key: str, payload_digest: str
    ) -> dict[str, Any] | None:
        if re.fullmatch(r"[A-Za-z0-9._:-]{1,128}", idempotency_key) is None:
            raise ValueError("Idempotency key must contain 1–128 safe characters.")
        if re.fullmatch(r"[0-9a-f]{64}", payload_digest) is None:
            raise ValueError("Idempotency payload digest must be a SHA-256 hex value.")
        with self.runs.connection() as connection:
            existing = connection.execute(
                "SELECT payload_digest,schedule_id FROM idempotent_schedule_requests WHERE request_id=?",
                (idempotency_key,),
            ).fetchone()
        if existing is None:
            return None
        if existing["payload_digest"] != payload_digest:
            raise ValueError("Idempotency key was already used for a different schedule payload.")
        result = self.get(existing["schedule_id"])
        if result is None:
            raise RuntimeError("Idempotent schedule request points to a missing schedule.")
        return result

    def get(self, schedule_id: str) -> dict[str, Any] | None:
        with self.runs.connection() as connection:
            schedule = connection.execute(
                "SELECT * FROM schedules WHERE id=?", (schedule_id,)
            ).fetchone()
            if schedule is None:
                return None
            executions = connection.execute(
                "SELECT e.id,e.occurrence_id,e.run_id,e.state,e.delivery_evidence,e.created_at,e.completed_at,CASE WHEN d.account_id GLOB 'ntfy:*' AND d.external_identity IS NOT NULL THEN 'ntfy:'||substr(d.account_id,6)||':'||d.external_identity WHEN d.external_identity IS NOT NULL AND d.account_id IN (SELECT id FROM email_mailboxes) THEN 'email:'||d.account_id||':'||d.external_identity WHEN d.external_identity IS NOT NULL THEN 'telegram:'||d.account_id||':'||d.external_identity ELSE NULL END AS delivery_destination,d.message_id AS delivery_message_id,d.attempt_count AS delivery_attempt_count,d.next_attempt_at AS delivery_next_attempt_at FROM schedule_executions e LEFT JOIN schedule_deliveries d ON d.execution_id=e.id WHERE e.schedule_id=? AND (e.id IN (SELECT id FROM schedule_executions WHERE schedule_id=? ORDER BY created_at DESC LIMIT 20) OR e.delivery_evidence='unknown') ORDER BY e.created_at DESC",
                (schedule_id, schedule_id),
            ).fetchall()
        result = dict(schedule)
        result["recurrence"] = json.loads(result["recurrence"])
        result["enabled"] = bool(result["enabled"])
        result["executions"] = [dict(item) for item in executions]
        return result

    def reconcile_delivery(
        self,
        schedule_id: str,
        execution_id: str,
        account_id: str,
        resolution: Literal["delivered", "retry"],
        *,
        channel: Literal["telegram", "ntfy", "email"] = "telegram",
        expected_identity: str | None = None,
    ) -> Literal["resolved", "not_unknown", "attempt_limit", "destination_revoked"]:
        state = "sent" if resolution == "delivered" else "pending"
        now = utc_now()
        with self.runs.connection() as connection:
            connection.execute("BEGIN IMMEDIATE")
            delivery = connection.execute(
                "SELECT d.external_identity,d.attempt_count FROM schedule_deliveries d JOIN schedule_executions e ON e.id=d.execution_id WHERE d.execution_id=? AND e.schedule_id=? AND d.account_id=? AND d.state='unknown'",
                (execution_id, schedule_id, account_id),
            ).fetchone()
            if delivery is None:
                return "not_unknown"
            if resolution == "retry":
                if int(delivery["attempt_count"]) >= MAX_SCHEDULE_DELIVERY_ATTEMPTS:
                    return "attempt_limit"
                if channel == "ntfy":
                    if (
                        expected_identity is None
                        or delivery["external_identity"] != expected_identity
                    ):
                        return "destination_revoked"
                elif channel == "email":
                    if (
                        expected_identity is None
                        or delivery["external_identity"] != expected_identity
                    ):
                        return "destination_revoked"
                    mailbox = connection.execute(
                        "SELECT config_json FROM email_mailboxes WHERE id=?", (account_id,)
                    ).fetchone()
                    binding = connection.execute(
                        "SELECT 1 FROM channel_bindings WHERE channel='email' AND account_id=? "
                        "AND external_identity=? AND authorized=1",
                        (account_id, expected_identity),
                    ).fetchone()
                    allowed: set[str] = set()
                    if mailbox is not None:
                        config = json.loads(mailbox["config_json"])
                        allowed = {
                            item.strip().lower()
                            for item in str(config.get("allowed_senders", "")).split(",")
                            if item.strip()
                        }
                    if expected_identity not in allowed or binding is None:
                        return "destination_revoked"
                else:
                    linked = connection.execute(
                        "SELECT 1 FROM channel_bindings WHERE channel='telegram' AND account_id=? AND external_identity=? AND authorized=1",
                        (account_id, delivery["external_identity"]),
                    ).fetchone()
                    if linked is None:
                        return "destination_revoked"
            changed = connection.execute(
                "UPDATE schedule_deliveries SET state=?,delivery_error=CASE WHEN ?='sent' THEN NULL ELSE delivery_error END,delivery_verified=CASE WHEN ?='sent' THEN 1 ELSE NULL END,next_attempt_at=NULL,updated_at=? WHERE execution_id=? AND account_id=? AND state='unknown'",
                (state, state, state, now, execution_id, account_id),
            ).rowcount
            if changed != 1:
                return "not_unknown"
            connection.execute(
                "UPDATE schedule_executions SET delivery_evidence=? WHERE id=?",
                (state, execution_id),
            )
            connection.execute(
                "INSERT INTO schedule_delivery_reconciliations (id,execution_id,resolution,resolved_at) VALUES (?,?,?,?)",
                (str(uuid.uuid4()), execution_id, resolution, now),
            )
        return "resolved"

    def list(self) -> list[dict[str, Any]]:
        with self.runs.connection() as connection:
            ids = [
                row[0]
                for row in connection.execute("SELECT id FROM schedules ORDER BY created_at DESC")
            ]
        return [schedule for identity in ids if (schedule := self.get(identity)) is not None]

    def list_jobs(self, *, include_disabled: bool = False) -> list[dict[str, Any]]:
        query = "SELECT id FROM schedules WHERE job_id IS NOT NULL"
        if not include_disabled:
            query += " AND enabled=1"
        query += " ORDER BY created_at DESC"
        with self.runs.connection() as connection:
            ids = [str(row[0]) for row in connection.execute(query)]
        return [job for identity in ids if (job := self.get(identity)) is not None]

    def get_by_job_id(self, job_id: str) -> dict[str, Any] | None:
        if re.fullmatch(r"[a-f0-9]{12}", job_id) is None:
            return None
        with self.runs.connection() as connection:
            row = connection.execute(
                "SELECT id FROM schedules WHERE job_id=?", (job_id,)
            ).fetchone()
        return self.get(str(row[0])) if row is not None else None

    def get_hermes_execution_summaries(self, schedule_id: str) -> dict[str, Any]:
        """Return Hermes job execution summaries and its last completed run fields."""
        now = utc_now()
        with self.runs.connection() as connection:
            rows = connection.execute(
                """SELECT e.id,e.occurrence_id,e.run_id,e.state,e.delivery_evidence,
                          e.created_at,e.completed_at,
                          r.state AS run_state,r.lease_expires_at,r.updated_at,
                          (SELECT created_at FROM run_events re WHERE re.run_id=r.id
                           AND re.event_type='run.state_changed'
                           AND json_extract(re.payload,'$.to')='planning'
                           ORDER BY re.sequence LIMIT 1) AS started_at,
                          (SELECT json_extract(re.payload,'$.reason') FROM run_events re
                           WHERE re.run_id=r.id AND re.event_type='run.state_changed'
                           AND json_extract(re.payload,'$.to')=r.state
                           ORDER BY re.sequence DESC LIMIT 1) AS error
                   FROM schedule_executions e LEFT JOIN runs r ON r.id=e.run_id
                   WHERE e.schedule_id=? AND (
                       e.id=(SELECT id FROM schedule_executions WHERE schedule_id=?
                             ORDER BY created_at DESC,id DESC LIMIT 1)
                       OR (r.state IN ('queued','planning','running','verifying')
                           AND r.lease_expires_at IS NOT NULL AND r.lease_expires_at>?)
                   )
                   ORDER BY e.created_at DESC,e.id DESC""",
                (schedule_id, schedule_id, now),
            ).fetchall()
            last_run = connection.execute(
                """SELECT r.state,r.updated_at,d.delivery_error,d.state AS delivery_state,
                          (SELECT json_extract(re.payload,'$.reason') FROM run_events re
                           WHERE re.run_id=r.id AND re.event_type='run.state_changed'
                           AND json_extract(re.payload,'$.to')=r.state
                           ORDER BY re.sequence DESC LIMIT 1) AS error,
                          e.completed_at
                   FROM schedule_executions e JOIN runs r ON r.id=e.run_id
                   LEFT JOIN schedule_deliveries d ON d.execution_id=e.id
                   WHERE e.schedule_id=? AND e.run_id IS NOT NULL AND e.completed_at IS NOT NULL
                   ORDER BY e.completed_at DESC,e.id DESC LIMIT 1""",
                (schedule_id,),
            ).fetchone()
            last_delivery = connection.execute(
                """SELECT d.chat_id,d.delivery_verified,
                          CASE WHEN d.account_id GLOB 'ntfy:*' THEN 'ntfy'
                               WHEN d.account_id IN (SELECT id FROM email_mailboxes) THEN 'email'
                               ELSE 'telegram' END AS platform
                   FROM schedule_executions e JOIN schedule_deliveries d ON d.execution_id=e.id
                   WHERE e.schedule_id=? AND e.completed_at IS NOT NULL AND d.state='sent'
                     AND d.delivery_verified IS NOT NULL
                   ORDER BY e.completed_at DESC,e.id DESC LIMIT 1""",
                (schedule_id,),
            ).fetchone()
            failure_stats = connection.execute(
                """WITH completed_runs AS (
                       SELECT e.id,e.completed_at,r.state,
                              (SELECT json_extract(re.payload,'$.reason')
                               FROM run_events re
                               WHERE re.run_id=r.id AND re.event_type='run.state_changed'
                               AND json_extract(re.payload,'$.to')=r.state
                               ORDER BY re.sequence DESC LIMIT 1) AS error
                       FROM schedule_executions e JOIN runs r ON r.id=e.run_id
                       WHERE e.schedule_id=? AND e.completed_at IS NOT NULL
                   ), latest_reset AS (
                       SELECT completed_at,id FROM completed_runs
                       WHERE state IN ('completed','cancelled')
                       ORDER BY completed_at DESC,id DESC LIMIT 1
                   )
                   SELECT
                       (SELECT COUNT(*) FROM completed_runs failed
                        WHERE failed.state IN ('failed','blocked')
                        AND NOT EXISTS (
                            SELECT 1 FROM latest_reset reset
                            WHERE reset.completed_at>failed.completed_at
                               OR (reset.completed_at=failed.completed_at AND reset.id>failed.id)
                        )) AS failure_streak,
                       (SELECT completed_at FROM completed_runs
                        WHERE state IN ('failed','blocked')
                        ORDER BY completed_at DESC,id DESC LIMIT 1) AS last_failure_at,
                       (SELECT state FROM completed_runs
                        WHERE state IN ('failed','blocked')
                        ORDER BY completed_at DESC,id DESC LIMIT 1) AS last_failure_status,
                       (SELECT error FROM completed_runs
                        WHERE state IN ('failed','blocked')
                        ORDER BY completed_at DESC,id DESC LIMIT 1) AS last_failure_error""",
                (schedule_id,),
            ).fetchone()

        def summary(row: sqlite3.Row) -> dict[str, Any]:
            run_state = row["run_state"]
            status = str(run_state) if run_state is not None else str(row["state"])
            finished_at = row["completed_at"]
            if finished_at is None and status in {"completed", "failed", "cancelled"}:
                finished_at = row["updated_at"]
            error = row["error"]
            if status not in {"failed", "cancelled", "blocked"} or not isinstance(error, str):
                error = None
            occurrence_id = str(row["occurrence_id"])
            return {
                "id": row["id"],
                "run_id": row["run_id"],
                "source": "manual" if ":manual:" in occurrence_id else "scheduled",
                "status": status,
                "claimed_at": row["created_at"],
                "started_at": row["started_at"],
                "finished_at": finished_at,
                "error": error,
                "delivery_outcome": row["delivery_evidence"],
            }

        latest: dict[str, Any] | None = None
        live: dict[str, Any] | None = None
        for row in rows:
            current = summary(row)
            if latest is None:
                latest = current
            if (
                live is None
                and row["lease_expires_at"] is not None
                and row["lease_expires_at"] > now
            ):
                live = current
        last_run_at: str | None = None
        last_status: str | None = None
        last_error: str | None = None
        last_delivery_error: str | None = None
        last_delivery_unverified: list[str] | None = None
        failure_streak = int(failure_stats["failure_streak"] or 0)
        last_failure: dict[str, str] | None = None
        if failure_stats["last_failure_at"] is not None:
            failure_status = str(failure_stats["last_failure_status"])
            failure_detail = failure_stats["last_failure_error"]
            last_failure = {
                "at": str(failure_stats["last_failure_at"]),
                "detail": (
                    failure_detail
                    if isinstance(failure_detail, str) and failure_detail
                    else failure_status or "run failed"
                ),
            }
        if last_run is not None:
            last_run_at = str(last_run["completed_at"] or last_run["updated_at"])
            run_state = str(last_run["state"])
            delivery_error = last_run["delivery_error"]
            last_delivery_error = delivery_error if isinstance(delivery_error, str) else None
            last_status = {
                RunState.COMPLETED.value: "ok",
                RunState.FAILED.value: "error",
            }.get(run_state, run_state)
            if (
                run_state == RunState.COMPLETED.value
                and last_run["delivery_state"] == "failed"
                and last_delivery_error is not None
            ):
                last_status = "delivery_failed"
            if run_state in {RunState.FAILED.value, RunState.BLOCKED.value}:
                error_value = last_run["error"]
                last_error = error_value if isinstance(error_value, str) else None
        if last_delivery is not None and not bool(last_delivery["delivery_verified"]):
            last_delivery_unverified = [f"{last_delivery['platform']}:{last_delivery['chat_id']}"]
        return {
            "latest_execution": latest,
            "live_execution": live,
            "last_run_at": last_run_at,
            "last_status": last_status,
            "last_error": last_error,
            "last_delivery_error": last_delivery_error,
            "last_delivery_unverified": last_delivery_unverified,
            "failure_streak": failure_streak,
            "last_failure": last_failure,
        }

    def update_job(self, job_id: str, updates: dict[str, Any]) -> dict[str, Any] | None:
        if not updates:
            raise ValueError("At least one supported job field must be updated.")
        allowed = {
            "name",
            "prompt",
            "schedule",
            "schedule_frequency",
            "schedule_start_at",
            "schedule_cron_expression",
            "schedule_interval_minutes",
            "schedule_display",
            "timezone",
            "enabled",
            "paused_reason",
            "repeat",
            "missed_run_policy",
            "grace_minutes",
            "workspace",
            "model",
            "procedure_trial",
            "procedure_trials",
            "delivery_destination",
            "failure_notification_destination",
        }
        if set(updates) - allowed:
            raise ValueError("The job update contains unsupported fields.")
        changed = 0
        schedule_id = ""
        with self.runs.connection() as connection:
            connection.execute("BEGIN IMMEDIATE")
            row = connection.execute("SELECT * FROM schedules WHERE job_id=?", (job_id,)).fetchone()
            if row is None:
                return None
            current = dict(row)
            schedule_id = str(current["id"])
            recurrence = json.loads(current["recurrence"])
            assignments: list[str] = []
            values: list[Any] = []
            if "name" in updates:
                name = updates["name"]
                if not isinstance(name, str) or not name.strip() or len(name.strip()) > 200:
                    raise ValueError("Job name must contain 1–200 characters.")
                assignments.append("name=?")
                values.append(name.strip())
            if "prompt" in updates:
                prompt = updates["prompt"]
                if not isinstance(prompt, str) or not prompt.strip() or len(prompt) > 5_000:
                    raise ValueError("Job prompt must contain 1–5000 characters.")
                assignments.append("objective=?")
                values.append(prompt.strip())
            if "model" in updates:
                model = updates["model"]
                if not isinstance(model, str) or not model.strip() or len(model) > 256:
                    raise ValueError("Job model must contain 1–256 characters.")
                recurrence["model"] = model.strip()
                assignments.append("recurrence=?")
                values.append(json.dumps(recurrence))
            if "workspace" in updates:
                workspace = updates["workspace"]
                if workspace is None:
                    normalized_workspace = None
                elif isinstance(workspace, str) and workspace.strip() and len(workspace) <= 4096:
                    path = Path(workspace.strip()).expanduser()
                    if not path.is_absolute():
                        raise ValueError("Job workdir must be an absolute path.")
                    try:
                        path = path.resolve(strict=True)
                    except (OSError, RuntimeError) as exc:
                        raise ValueError("Job workdir is unavailable.") from exc
                    if not path.is_dir():
                        raise ValueError("Job workdir must be an existing directory.")
                    normalized_workspace = str(path)
                else:
                    raise ValueError("Job workdir must be an absolute directory path or null.")
                recurrence["workspace"] = normalized_workspace
                assignments.append("recurrence=?")
                values.append(json.dumps(recurrence))
            if "missed_run_policy" in updates:
                missed_run_policy = updates["missed_run_policy"]
                if missed_run_policy not in {"skip", "run_once"}:
                    raise ValueError("Job missed-run policy must be skip or run_once.")
                assignments.append("missed_run_policy=?")
                values.append(missed_run_policy)
            if "grace_minutes" in updates:
                grace_minutes = updates["grace_minutes"]
                if grace_minutes is None:
                    recurrence.pop("grace_minutes", None)
                elif (
                    isinstance(grace_minutes, bool)
                    or not isinstance(grace_minutes, int)
                    or not 0 <= grace_minutes <= 1440
                ):
                    raise ValueError("Job grace_minutes must be between 0 and 1440.")
                else:
                    recurrence["grace_minutes"] = grace_minutes
                assignments.append("recurrence=?")
                values.append(json.dumps(recurrence))
            if "procedure_trial" in updates:
                procedure_trial = updates["procedure_trial"]
                recurrence.pop("procedure_trials", None)
                if procedure_trial is None:
                    recurrence.pop("procedure_trial", None)
                elif isinstance(procedure_trial, dict):
                    recurrence["procedure_trial"] = cast(dict[str, Any], procedure_trial)
                else:
                    raise ValueError("Job procedure selection must be a saved snapshot or null.")
                assignments.append("recurrence=?")
                values.append(json.dumps(recurrence))
            if "procedure_trials" in updates:
                raw_procedure_trials: object = updates["procedure_trials"]
                procedure_trials: list[dict[str, Any]] | None = None
                if isinstance(raw_procedure_trials, list):
                    parsed_trials: list[dict[str, Any]] = []
                    for trial in cast(list[object], raw_procedure_trials):
                        if not isinstance(trial, dict):
                            raise TypeError("Job procedure selections must be saved snapshots.")
                        parsed_trials.append(cast(dict[str, Any], trial))
                    procedure_trials = parsed_trials
                if procedure_trials is None:
                    if raw_procedure_trials is None:
                        recurrence.pop("procedure_trials", None)
                    else:
                        raise ValueError("Job procedure selections must be saved snapshots.")
                else:
                    if len(procedure_trials) > 50:
                        raise ValueError("A job can select at most 50 procedures.")
                    from xaa.storage.skills import MAX_PROCEDURE_SELECTION_SNAPSHOT_BYTES

                    if len(json.dumps(procedure_trials, ensure_ascii=False).encode("utf-8")) > (
                        MAX_PROCEDURE_SELECTION_SNAPSHOT_BYTES
                    ):
                        raise ValueError("Job procedure snapshots exceed the 8 MiB storage limit.")
                    recurrence["procedure_trials"] = procedure_trials
                    recurrence.pop("procedure_trial", None)
                assignments.append("recurrence=?")
                values.append(json.dumps(recurrence))
            for field in ("delivery_destination", "failure_notification_destination"):
                if field in updates:
                    destination = updates[field]
                    if destination is not None and (
                        not isinstance(destination, str) or len(destination) > 128
                    ):
                        raise ValueError("Job delivery destination is invalid.")
                    assignments.append(f"{field}=?")
                    values.append(destination)
            schedule_timezone = str(current["timezone"])
            if "timezone" in updates:
                timezone = updates["timezone"]
                if not isinstance(timezone, str) or not timezone.strip() or len(timezone) > 128:
                    raise ValueError("Job timezone must be a valid IANA timezone.")
                schedule_timezone = timezone.strip()
                try:
                    ZoneInfo(schedule_timezone)
                except (ValueError, KeyError) as exc:
                    raise ValueError("Job timezone must be a valid IANA timezone.") from exc
                assignments.append("timezone=?")
                values.append(schedule_timezone)
            if "schedule_frequency" in updates:
                frequency = updates["schedule_frequency"]
                start_at = updates["schedule_start_at"]
                cron_expression = updates["schedule_cron_expression"]
                interval_minutes = updates.get("schedule_interval_minutes")
                if frequency not in {"once", "once_utc", "cron", "interval"} or not isinstance(
                    start_at, datetime
                ):
                    raise ValueError("Job schedule is invalid.")
                if frequency == "interval" and (
                    not isinstance(interval_minutes, int)
                    or not 1 <= interval_minutes <= 5_256_000
                    or cron_expression is not None
                    or start_at.tzinfo is not None
                ):
                    raise ValueError("Interval recurrence must be between 1 minute and 10 years.")
                if frequency == "once_utc" and start_at.tzinfo is not None:
                    raise ValueError("Absolute one-shot times must be represented as naive UTC.")
                if frequency == "cron" and (
                    not isinstance(cron_expression, str)
                    or (
                        len(cron_expression.split()) not in {5, 6}
                        and not cron_expression.startswith("@")
                    )
                    or not croniter.is_valid(cron_expression)
                    or not croniter.match(cron_expression, start_at)
                ):
                    raise ValueError(
                        "Job schedule must be a valid five- or six-field cron expression."
                    )
                if (
                    frequency not in {"interval", "once_utc"}
                    and local_instant(start_at, schedule_timezone) is None
                ):
                    raise ValueError("Job schedule time does not exist in its timezone.")
                recurrence["frequency"] = frequency
                recurrence["cron_expression"] = cron_expression
                recurrence["interval_minutes"] = interval_minutes
                recurrence["next_at"] = start_at.isoformat(
                    timespec="seconds"
                    if frequency in {"interval", "once_utc"}
                    or (frequency == "cron" and cron_uses_seconds(cron_expression))
                    else "minutes"
                )
                display = updates.get("schedule_display")
                if isinstance(display, str):
                    recurrence["schedule_display"] = display
                assignments.append("recurrence=?")
                values.append(json.dumps(recurrence))
            elif "schedule" in updates or (
                "timezone" in updates and recurrence.get("frequency") == "cron"
            ):
                expression = updates.get("schedule", recurrence.get("cron_expression"))
                if (
                    not isinstance(expression, str)
                    or len(expression) > 128
                    or not croniter.is_valid(expression)
                    or (len(expression.split()) not in {5, 6} and not expression.startswith("@"))
                ):
                    raise ValueError(
                        "Job schedule must be a valid five- or six-field cron expression."
                    )
                zone = ZoneInfo(schedule_timezone)
                now = datetime.now(zone).replace(microsecond=0, tzinfo=None)
                if not cron_uses_seconds(expression):
                    now = now.replace(second=0)
                next_at = croniter(expression, now, max_years_between_matches=50).get_next(datetime)
                recurrence["frequency"] = "cron"
                recurrence["cron_expression"] = expression
                recurrence["next_at"] = next_at.isoformat(
                    timespec="seconds" if cron_uses_seconds(expression) else "minutes"
                )
                assignments.append("recurrence=?")
                values.append(json.dumps(recurrence))
            if "enabled" in updates:
                if not isinstance(updates["enabled"], bool):
                    raise ValueError("Job enabled must be a boolean.")
                repeat = recurrence.get("repeat", {"times": None, "completed": 0})
                if (
                    updates["enabled"]
                    and repeat.get("times") is not None
                    and int(repeat.get("completed", 0)) >= int(repeat["times"])
                ):
                    raise ValueError("Job has reached its configured repeat limit.")
                if updates["enabled"]:
                    recurrence.pop("paused_reason", None)
                    recurrence.pop("paused_at", None)
                else:
                    recurrence.pop("paused_reason", None)
                    recurrence["paused_at"] = utc_now()
                assignments.append("enabled=?")
                values.append(int(updates["enabled"]))
                assignments.append("recurrence=?")
                values.append(json.dumps(recurrence))
            if "paused_reason" in updates:
                paused_reason = updates["paused_reason"]
                enabled = updates.get("enabled", bool(current["enabled"]))
                if paused_reason is not None and (
                    not isinstance(paused_reason, str)
                    or not paused_reason.strip()
                    or len(paused_reason) > 500
                ):
                    raise ValueError("Paused reason must contain 1–500 characters or be null.")
                if paused_reason is not None and enabled:
                    raise ValueError("A paused reason requires the job to be disabled.")
                if paused_reason is None:
                    recurrence.pop("paused_reason", None)
                else:
                    recurrence["paused_reason"] = paused_reason.strip()
                assignments.append("recurrence=?")
                values.append(json.dumps(recurrence))
            if "repeat" in updates:
                repeat_limit = updates["repeat"]
                if repeat_limit is not None and (
                    not isinstance(repeat_limit, int) or repeat_limit < 1
                ):
                    raise ValueError("Job repeat must be a positive integer or null.")
                completed = int(recurrence.get("repeat", {}).get("completed", 0))
                if repeat_limit is not None and repeat_limit < completed:
                    raise ValueError("Job repeat cannot be lower than its existing run count.")
                recurrence["repeat"] = {"times": repeat_limit, "completed": completed}
                assignments.append("recurrence=?")
                values.append(json.dumps(recurrence))
            assignments.append("updated_at=?")
            values.append(utc_now())
            values.append(schedule_id)
            changed = connection.execute(
                f"UPDATE schedules SET {','.join(assignments)} WHERE id=?", values
            ).rowcount
        return self.get(schedule_id) if changed else None

    def delete(self, schedule_id: str) -> bool:
        with self.runs.connection() as connection:
            cursor = connection.execute(
                "UPDATE schedules SET enabled=0,updated_at=? WHERE id=?",
                (utc_now(), schedule_id),
            )
        return cursor.rowcount == 1

    def remove_job(self, job_id: str) -> bool:
        """Retire a Hermes job ID while retaining its native schedule and run history."""
        removed, _active_run_ids = self.remove_job_and_get_active_run_ids(job_id)
        return removed

    def remove_job_and_get_active_run_ids(self, job_id: str) -> tuple[bool, list[str]]:
        """Retire a job atomically and return runs that must be cancelled by the API layer."""
        with self.runs.connection() as connection:
            connection.execute("BEGIN IMMEDIATE")
            schedule = connection.execute(
                "SELECT id FROM schedules WHERE job_id=?", (job_id,)
            ).fetchone()
            if schedule is None:
                return False, []
            schedule_id = str(schedule["id"])
            active_run_ids = [
                str(row["run_id"])
                for row in connection.execute(
                    "SELECT DISTINCT r.id AS run_id FROM schedule_executions AS e "
                    "JOIN runs AS r ON r.id=e.run_id WHERE e.schedule_id=? "
                    "AND r.state IN ('queued','planning','running','verifying',"
                    "'waiting_for_approval','paused') ORDER BY r.created_at,r.id",
                    (schedule_id,),
                ).fetchall()
            ]
            cursor = connection.execute(
                "UPDATE schedules SET job_id=NULL,enabled=0,updated_at=? WHERE job_id=?",
                (utc_now(), job_id),
            )
            return cursor.rowcount == 1, active_run_ids

    def active_run_ids_for_job(self, job_id: str) -> tuple[bool, list[str]]:
        """Return whether a Hermes job exists and its queued or active coordinator runs."""
        with self.runs.connection() as connection:
            connection.execute("BEGIN IMMEDIATE")
            schedule = connection.execute(
                "SELECT id FROM schedules WHERE job_id=?", (job_id,)
            ).fetchone()
            if schedule is None:
                return False, []
            active_run_ids = [
                str(row["run_id"])
                for row in connection.execute(
                    "SELECT DISTINCT r.id AS run_id FROM schedule_executions AS e "
                    "JOIN runs AS r ON r.id=e.run_id WHERE e.schedule_id=? "
                    "AND r.state IN ('queued','planning','running','verifying',"
                    "'waiting_for_approval','paused') ORDER BY r.created_at,r.id",
                    (str(schedule["id"]),),
                ).fetchall()
            ]
            return True, active_run_ids

    def hermes_job_run_history(self, job_id: str, limit: int) -> tuple[bool, list[dict[str, Any]]]:
        """Return bounded coordinator execution history for a Hermes job, newest first."""
        if not 1 <= limit <= 100:
            raise ValueError("Run history limit must be between 1 and 100.")
        with self.runs.connection() as connection:
            schedule = connection.execute(
                "SELECT id FROM schedules WHERE job_id=?", (job_id,)
            ).fetchone()
            if schedule is None:
                return False, []
            rows = connection.execute(
                """SELECT e.id,e.occurrence_id,e.run_id,e.state AS execution_state,
                          e.delivery_evidence,e.created_at,e.completed_at,
                          r.state AS run_state,
                          (SELECT created_at FROM run_events re WHERE re.run_id=r.id
                           AND re.event_type='run.state_changed'
                           AND json_extract(re.payload,'$.to')='planning'
                           ORDER BY re.sequence LIMIT 1) AS started_at,
                          CASE WHEN r.state IN ('failed','blocked','cancelled') THEN
                            (SELECT json_extract(re.payload,'$.reason') FROM run_events re
                             WHERE re.run_id=r.id AND re.event_type='run.state_changed'
                             AND json_extract(re.payload,'$.to')=r.state
                             ORDER BY re.sequence DESC LIMIT 1)
                          ELSE NULL END AS error
                   FROM schedule_executions e
                   LEFT JOIN runs r ON r.id=e.run_id
                   WHERE e.schedule_id=?
                   ORDER BY e.created_at DESC,e.id DESC LIMIT ?""",
                (str(schedule["id"]), limit),
            ).fetchall()
        return True, [
            {
                "id": str(row["id"]),
                "occurrence_id": str(row["occurrence_id"]),
                "run_id": row["run_id"],
                "status": row["run_state"] or row["execution_state"],
                "created_at": str(row["created_at"]),
                "started_at": row["started_at"],
                "completed_at": row["completed_at"],
                "error": row["error"],
                "delivery_outcome": row["delivery_evidence"],
            }
            for row in rows
        ]

    def set_enabled(self, schedule_id: str, enabled: bool) -> bool:
        with self.runs.connection() as connection:
            connection.execute("BEGIN IMMEDIATE")
            row = connection.execute(
                "SELECT recurrence FROM schedules WHERE id=?", (schedule_id,)
            ).fetchone()
            if row is None:
                return False
            recurrence = json.loads(row["recurrence"])
            recurrence.pop("paused_reason", None)
            if enabled:
                recurrence.pop("paused_at", None)
            else:
                recurrence["paused_at"] = utc_now()
            repeat = recurrence.get("repeat", {})
            if (
                enabled
                and repeat.get("times") is not None
                and int(repeat.get("completed", 0)) >= int(repeat["times"])
            ):
                return False
            cursor = connection.execute(
                "UPDATE schedules SET recurrence=?,enabled=?,updated_at=? WHERE id=?",
                (json.dumps(recurrence), int(enabled), utc_now(), schedule_id),
            )
        return cursor.rowcount == 1

    def trigger_now(self, schedule_id: str, idempotency_key: str) -> tuple[str | None, str]:
        """Queue one immediate run, recording and deduplicating it atomically."""
        run_id, state, _created = self.trigger_now_with_status(schedule_id, idempotency_key)
        return run_id, state

    def trigger_now_with_status(
        self,
        schedule_id: str,
        idempotency_key: str,
        *,
        preserve_schedule: bool = False,
        extra_prompt: str | None = None,
        expected_job_id: str | None = None,
    ) -> tuple[str | None, str, bool]:
        """Queue an idempotent run and indicate whether this call created its execution."""
        if re.fullmatch(r"[A-Za-z0-9._:-]{1,128}", idempotency_key) is None:
            raise ValueError("Idempotency key must contain 1–128 safe characters.")
        key_digest = hashlib.sha256(idempotency_key.encode()).hexdigest()
        occurrence_id = f"{schedule_id}:manual:{key_digest}"
        with self.runs.connection() as connection:
            connection.execute("BEGIN IMMEDIATE")
            existing = connection.execute(
                "SELECT run_id,state FROM schedule_executions WHERE occurrence_id=?",
                (occurrence_id,),
            ).fetchone()
            if existing is not None:
                run_id = existing["run_id"]
                return (
                    str(run_id) if run_id is not None else None,
                    str(existing["state"]),
                    False,
                )
            schedule = connection.execute(
                "SELECT * FROM schedules WHERE id=?", (schedule_id,)
            ).fetchone()
            if schedule is None:
                raise KeyError(schedule_id)
            if expected_job_id is not None and schedule["job_id"] != expected_job_id:
                raise KeyError(expected_job_id)
            recurrence = json.loads(schedule["recurrence"])
            next_at = parse_local_time(
                str(recurrence["next_at"]),
                preserve_seconds=cron_uses_seconds(recurrence.get("cron_expression")),
            )
            run_id = self.claim_occurrence(
                connection,
                schedule=schedule,
                recurrence=recurrence,
                occurrence_id=occurrence_id,
                outcome="run",
                next_at=next_at,
                advance_schedule=not preserve_schedule,
                consume_repeat=not preserve_schedule,
                extra_prompt=extra_prompt,
            )
            execution = connection.execute(
                "SELECT state FROM schedule_executions WHERE occurrence_id=?",
                (occurrence_id,),
            ).fetchone()
            if execution is None:
                raise RuntimeError("Manual schedule execution was not durably recorded.")
            return run_id, str(execution["state"]), True

    def set_delivery_destinations(
        self,
        schedule_id: str,
        delivery_destination: str | None,
        failure_notification_destination: str | None,
    ) -> bool:
        """Update destinations used by future occurrences; existing deliveries are snapshots."""
        with self.runs.connection() as connection:
            cursor = connection.execute(
                "UPDATE schedules SET delivery_destination=?,failure_notification_destination=?,updated_at=? WHERE id=?",
                (delivery_destination, failure_notification_destination, utc_now(), schedule_id),
            )
        return cursor.rowcount == 1

    def update_execution_states(self) -> None:
        with self.runs.connection() as connection:
            rows = connection.execute(
                "SELECT e.id,e.run_id,r.state FROM schedule_executions e JOIN runs r ON r.id=e.run_id WHERE e.state IN ('queued','running')"
            ).fetchall()
            for row in rows:
                run_state = str(row["state"])
                if run_state in {"queued", "planning", "running", "verifying"}:
                    state = "running" if run_state != "queued" else "queued"
                    completed_at = None
                elif run_state == "completed":
                    state, completed_at = "completed", utc_now()
                elif run_state in {"failed", "cancelled", "blocked"}:
                    state, completed_at = "failed", utc_now()
                else:
                    continue
                connection.execute(
                    "UPDATE schedule_executions SET state=?,completed_at=COALESCE(completed_at,?) WHERE id=?",
                    (state, completed_at, row["id"]),
                )

    def active_run_exists(self, connection: sqlite3.Connection, schedule_id: str) -> bool:
        return (
            connection.execute(
                "SELECT 1 FROM schedule_executions e JOIN runs r ON r.id=e.run_id WHERE e.schedule_id=? AND r.state IN ('queued','planning','running','verifying','waiting_for_approval','paused') LIMIT 1",
                (schedule_id,),
            ).fetchone()
            is not None
        )

    def claim_occurrence(
        self,
        connection: sqlite3.Connection,
        *,
        schedule: sqlite3.Row,
        recurrence: dict[str, Any],
        occurrence_id: str,
        outcome: OccurrenceOutcome,
        next_at: datetime | None,
        advance_schedule: bool = True,
        consume_repeat: bool = True,
        extra_prompt: str | None = None,
    ) -> str | None:
        """Persist one unique occurrence and any resulting queued run atomically."""
        existing = connection.execute(
            "SELECT 1 FROM schedule_executions WHERE occurrence_id=?", (occurrence_id,)
        ).fetchone()
        if existing is not None:
            return None
        if outcome == "run" and self.active_run_exists(connection, str(schedule["id"])):
            outcome = "overlap_skipped"
        run_id: str | None = None
        state = "queued" if outcome == "run" else outcome
        if outcome == "run":
            repeat_value = recurrence.get("repeat")
            if consume_repeat and isinstance(repeat_value, dict):
                repeat = cast(dict[str, Any], repeat_value)
                times = repeat.get("times")
                completed = int(repeat.get("completed", 0))
                if times is not None and completed >= int(times):
                    raise ValueError("Job has reached its configured repeat limit.")
                repeat["completed"] = completed + 1
            run_id = str(uuid.uuid4())
            now = utc_now()
            connection.execute(
                "INSERT INTO runs VALUES (?,?,?,?,?,?,?,?,?,0,NULL,NULL)",
                (
                    run_id,
                    (
                        f"{schedule['objective']}\n\n## Run Context\n{extra_prompt}"
                        if extra_prompt
                        else str(schedule["objective"])
                    ),
                    json.dumps(recurrence["acceptance_criteria"]),
                    recurrence.get("workspace"),
                    str(schedule["mode"]),
                    recurrence["model"],
                    RunState.QUEUED.value,
                    now,
                    now,
                ),
            )
            RunStore.record_event(
                connection,
                run_id,
                "run.queued",
                {
                    "state": RunState.QUEUED.value,
                    "schedule_id": schedule["id"],
                    "memory_scope": "local-user",
                },
            )
            if extra_prompt is not None:
                RunStore.record_event(
                    connection,
                    run_id,
                    "schedule.manual_run_context",
                    {"prompt_sha256": hashlib.sha256(extra_prompt.encode("utf-8")).hexdigest()},
                )
            raw_procedure_trials: object = recurrence.get("procedure_trials")
            if raw_procedure_trials is None:
                procedure_trial = recurrence.get("procedure_trial")
                raw_procedure_trials = [procedure_trial] if procedure_trial is not None else []
            if not isinstance(raw_procedure_trials, list):
                raise ValueError("Saved job procedure selections are malformed.")
            procedure_trials: list[dict[str, Any]] = []
            for procedure_trial in cast(list[object], raw_procedure_trials):
                if not isinstance(procedure_trial, dict):
                    raise TypeError("Saved job procedure selections are malformed.")
                procedure_trials.append(cast(dict[str, Any], procedure_trial))
            if procedure_trials:
                from xaa.storage.skills import (
                    MAX_PROCEDURE_SELECTION_SNAPSHOT_BYTES,
                    snapshot_digest,
                )

                if len(procedure_trials) > 50:
                    raise ValueError("Saved job procedure selections are malformed.")
                if len(json.dumps(procedure_trials, ensure_ascii=False).encode("utf-8")) > (
                    MAX_PROCEDURE_SELECTION_SNAPSHOT_BYTES
                ):
                    raise ValueError("Saved job procedure selections exceed the storage limit.")
                for procedure_trial in procedure_trials:
                    trial = procedure_trial
                    if trial.get("purpose") != "active_use" or trial.get(
                        "snapshot_sha256"
                    ) != snapshot_digest(trial):
                        raise ValueError(
                            "Saved job procedure snapshot failed integrity verification."
                        )
                    RunStore.record_event(connection, run_id, "procedure.selected", trial)
            connection.execute(
                "INSERT INTO run_limits VALUES (?,?,?)",
                (run_id, recurrence["max_iterations"], recurrence["max_seconds"]),
            )
            connection.execute("INSERT INTO run_checks VALUES (?, '[]')", (run_id,))
        execution_id = str(uuid.uuid4())
        connection.execute(
            "INSERT INTO schedule_executions (id,schedule_id,occurrence_id,run_id,state,delivery_evidence,created_at,completed_at) VALUES (?,?,?,?,?,NULL,?,?)",
            (
                execution_id,
                schedule["id"],
                occurrence_id,
                run_id,
                state,
                utc_now(),
                utc_now() if outcome != "run" else None,
            ),
        )
        destination = schedule["delivery_destination"]
        failure_destination = schedule["failure_notification_destination"]
        if outcome == "run" and (destination is not None or failure_destination is not None):

            def parse_destination(value: str | None) -> tuple[str, str, str] | None:
                if value is None:
                    return None
                parts = str(value).split(":")
                if len(parts) == 3 and parts[0] == "telegram":
                    if not all(part.isdecimal() for part in parts[1:]):
                        raise ValueError("Saved schedule delivery destination is malformed.")
                    return parts[1], parts[2], parts[2]
                if (
                    len(parts) == 3
                    and parts[0] == "ntfy"
                    and re.fullmatch(r"[0-9a-f]{64}", parts[1])
                    and re.fullmatch(r"[A-Za-z0-9_-]{1,64}", parts[2])
                ):
                    return f"ntfy:{parts[1]}", parts[2], parts[2]
                if (
                    len(parts) == 3
                    and parts[0] == "email"
                    and re.fullmatch(r"[^:@\s]{1,64}@[^:@\s]{1,253}", parts[1])
                    and re.fullmatch(r"[^:@\s]{1,64}@[^:@\s]{1,253}", parts[2])
                ):
                    return parts[1], parts[2], parts[2]
                raise ValueError("Saved schedule delivery destination is malformed.")

            result_target = parse_destination(destination)
            failure_target = parse_destination(failure_destination)
            initial_target = result_target or failure_target
            assert initial_target is not None
            if any(
                target is not None and target[0] != initial_target[0]
                for target in (result_target, failure_target)
            ):
                raise ValueError("Result and failure notifications must use one delivery account.")
            connection.execute(
                "INSERT INTO schedule_deliveries (execution_id,account_id,external_identity,chat_id,result_external_identity,result_chat_id,failure_external_identity,failure_chat_id,state,message_id,created_at,updated_at) VALUES (?,?,?,?,?,?,?,?, 'pending',NULL,?,?)",
                (
                    execution_id,
                    initial_target[0],
                    initial_target[1],
                    initial_target[2],
                    result_target[1] if result_target else None,
                    result_target[2] if result_target else None,
                    failure_target[1] if failure_target else None,
                    failure_target[2] if failure_target else None,
                    utc_now(),
                    utc_now(),
                ),
            )
            connection.execute(
                "UPDATE schedule_executions SET delivery_evidence='pending' WHERE id=?",
                (execution_id,),
            )
        repeat_value = recurrence.get("repeat")
        repeat = cast(dict[str, Any], repeat_value) if isinstance(repeat_value, dict) else None
        if (
            outcome == "run"
            and consume_repeat
            and repeat is not None
            and repeat.get("times") is not None
            and int(repeat["completed"]) >= int(repeat["times"])
        ):
            connection.execute(
                "UPDATE schedules SET recurrence=?,enabled=0,updated_at=? WHERE id=?",
                (json.dumps(recurrence), utc_now(), schedule["id"]),
            )
        elif not advance_schedule:
            pass
        elif next_at is None:
            connection.execute(
                "UPDATE schedules SET enabled=0,updated_at=? WHERE id=?",
                (utc_now(), schedule["id"]),
            )
        else:
            recurrence["next_at"] = next_at.isoformat(
                timespec="seconds"
                if recurrence.get("frequency") == "interval"
                or (
                    recurrence.get("frequency") == "cron"
                    and cron_uses_seconds(recurrence.get("cron_expression"))
                )
                else "minutes"
            )
            connection.execute(
                "UPDATE schedules SET recurrence=?,updated_at=? WHERE id=?",
                (json.dumps(recurrence), utc_now(), schedule["id"]),
            )
        return run_id
