"""Owner-enabled, single-attempt LINE reply delivery."""

from __future__ import annotations

import asyncio
import hashlib
import json
import logging
import uuid
from datetime import UTC, datetime, timedelta
from typing import Any, cast

import httpx
from keyring.errors import KeyringError

from xaa.channels.line import LINE_REPLY_TOKEN_TTL_SECONDS
from xaa.credentials import CredentialStore
from xaa.runtime.states import RunState
from xaa.storage.runs import RunStore, utc_now

MAX_LINE_REPLY_CHARS = 5_000
LINE_REPLY_URL = "https://api.line.me/v2/bot/message/reply"
LINE_PUSH_URL = "https://api.line.me/v2/bot/message/push"
_TERMINAL_STATES = (
    RunState.COMPLETED.value,
    RunState.FAILED.value,
    RunState.BLOCKED.value,
    RunState.CANCELLED.value,
)
_FAILURE_REPLY = "X.A.A. could not complete this run. Please review its status in the desktop app."
logger = logging.getLogger(__name__)


class LineReplyStore:
    """Durable reply state; short-lived bearer tokens stay in the OS credential vault."""

    def __init__(self, runs: RunStore) -> None:
        self.runs = runs

    @staticmethod
    def event_key(event_id: str) -> str:
        return hashlib.sha256(event_id.encode("ascii")).hexdigest()

    @staticmethod
    def credential_profile(event_key: str) -> str:
        return f"line-reply-{event_key}"

    def enqueue(
        self,
        *,
        event_id: str,
        run_id: str,
        reply_token: str,
        push_target: str,
        credentials: CredentialStore,
        now: datetime | None = None,
    ) -> bool:
        event_key = self.event_key(event_id)
        profile = self.credential_profile(event_key)
        current = now or datetime.now(UTC)
        expires_at = (current + timedelta(seconds=LINE_REPLY_TOKEN_TTL_SECONDS)).isoformat()
        timestamp = current.isoformat()
        with self.runs.connection() as connection:
            connection.execute("BEGIN IMMEDIATE")
            existing = connection.execute(
                "SELECT state FROM line_reply_outbox WHERE event_key=?", (event_key,)
            ).fetchone()
            if existing is not None and str(existing["state"]) != "expired":
                return False
            credentials.set(
                json.dumps(
                    {"reply_token": reply_token, "push_target": push_target},
                    separators=(",", ":"),
                ),
                profile,
            )
            if existing is None:
                connection.execute(
                    "INSERT INTO line_reply_outbox"
                    "(event_key,run_id,credential_profile,expires_at,state,response_status,created_at,updated_at) "
                    "VALUES(?,?,?,?,'pending',NULL,?,?)",
                    (event_key, run_id, profile, expires_at, timestamp, timestamp),
                )
            else:
                connection.execute(
                    "UPDATE line_reply_outbox SET run_id=?,credential_profile=?,expires_at=?,"
                    "state='pending',response_status=NULL,updated_at=? WHERE event_key=? AND state='expired'",
                    (run_id, profile, expires_at, timestamp, event_key),
                )
        return True

    def recover_abandoned_sends(self) -> list[str]:
        """Never replay a request after process death because reply tokens are single-use."""
        now = utc_now()
        with self.runs.connection() as connection:
            connection.execute("BEGIN IMMEDIATE")
            rows = connection.execute(
                "SELECT credential_profile FROM line_reply_outbox WHERE state='sending'"
            ).fetchall()
            connection.execute(
                "UPDATE line_reply_outbox SET state='unknown',updated_at=? WHERE state='sending'",
                (now,),
            )
        return [str(row["credential_profile"]) for row in rows]

    def cancel_pending(self) -> list[str]:
        """Discard ephemeral reply tokens when the owner disables replies or clears config."""
        now = utc_now()
        with self.runs.connection() as connection:
            connection.execute("BEGIN IMMEDIATE")
            rows = connection.execute(
                "SELECT credential_profile FROM line_reply_outbox WHERE state='pending'"
            ).fetchall()
            connection.execute(
                "UPDATE line_reply_outbox SET state='expired',updated_at=? WHERE state='pending'",
                (now,),
            )
        return [str(row["credential_profile"]) for row in rows]

    def claim_ready(
        self, *, now: datetime | None = None
    ) -> tuple[dict[str, Any] | None, list[str]]:
        current = now or datetime.now(UTC)
        timestamp = current.isoformat()
        expired_profiles: list[str] = []
        with self.runs.connection() as connection:
            connection.execute("BEGIN IMMEDIATE")
            expired = connection.execute(
                "SELECT credential_profile FROM line_reply_outbox "
                "WHERE state='pending' AND expires_at<=?",
                (timestamp,),
            ).fetchall()
            if expired:
                expired_profiles = [str(row["credential_profile"]) for row in expired]
                connection.execute(
                    "UPDATE line_reply_outbox SET state='expired',updated_at=? "
                    "WHERE state='pending' AND expires_at<=?",
                    (timestamp, timestamp),
                )
            row = connection.execute(
                "SELECT o.event_key,o.run_id,o.credential_profile,r.state AS run_state "
                "FROM line_reply_outbox o JOIN runs r ON r.id=o.run_id "
                "WHERE o.state='pending' AND o.expires_at>? AND r.state IN (?,?,?,?) "
                "ORDER BY o.created_at,o.event_key LIMIT 1",
                (timestamp, *_TERMINAL_STATES),
            ).fetchone()
            if row is None:
                return None, expired_profiles
            run_id = str(row["run_id"])
            text: str | None = None
            if str(row["run_state"]) == RunState.COMPLETED.value:
                events = connection.execute(
                    "SELECT payload FROM run_events WHERE run_id=? AND event_type='model.message' "
                    "ORDER BY sequence DESC",
                    (run_id,),
                ).fetchall()
                for event in events:
                    payload: object = json.loads(event["payload"])
                    payload_map = (
                        cast(dict[str, object], payload) if isinstance(payload, dict) else {}
                    )
                    message = payload_map.get("message")
                    message_map = (
                        cast(dict[str, object], message) if isinstance(message, dict) else {}
                    )
                    candidate = message_map.get("content")
                    if isinstance(candidate, str) and candidate.strip():
                        text = candidate.strip()[:MAX_LINE_REPLY_CHARS]
                        break
            if text is None:
                text = _FAILURE_REPLY
            changed = connection.execute(
                "UPDATE line_reply_outbox SET state='sending',updated_at=? "
                "WHERE event_key=? AND state='pending'",
                (timestamp, str(row["event_key"])),
            ).rowcount
            if changed != 1:
                return None, expired_profiles
            return (
                {
                    "event_key": str(row["event_key"]),
                    "run_id": run_id,
                    "credential_profile": str(row["credential_profile"]),
                    "text": text,
                },
                expired_profiles,
            )

    def finish(self, event_key: str, *, state: str, response_status: int | None) -> None:
        if state not in {"sent", "failed", "unknown"}:
            raise ValueError("Invalid LINE reply delivery state.")
        with self.runs.connection() as connection:
            connection.execute("BEGIN IMMEDIATE")
            connection.execute(
                "UPDATE line_reply_outbox SET state=?,response_status=?,updated_at=? "
                "WHERE event_key=? AND state='sending'",
                (state, response_status, utc_now(), event_key),
            )

    def delivery_status(self) -> tuple[dict[str, int], list[dict[str, str]]]:
        with self.runs.connection() as connection:
            counts = connection.execute(
                "SELECT state,COUNT(*) AS total FROM line_reply_outbox GROUP BY state"
            ).fetchall()
            unknown = connection.execute(
                "SELECT event_key,run_id,updated_at FROM line_reply_outbox "
                "WHERE state='unknown' ORDER BY updated_at DESC LIMIT 100"
            ).fetchall()
        return (
            {str(row["state"]): int(row["total"]) for row in counts},
            [
                {
                    "event_key": str(row["event_key"]),
                    "run_id": str(row["run_id"]),
                    "updated_at": str(row["updated_at"]),
                }
                for row in unknown
            ],
        )

    def confirm_delivered(self, event_key: str) -> bool:
        with self.runs.connection() as connection:
            connection.execute("BEGIN IMMEDIATE")
            return (
                connection.execute(
                    "UPDATE line_reply_outbox SET state='sent',updated_at=? "
                    "WHERE event_key=? AND state='unknown'",
                    (utc_now(), event_key),
                ).rowcount
                == 1
            )


async def send_line_reply(
    *,
    reply_token: str,
    access_token: str,
    text: str,
    transport: httpx.AsyncBaseTransport | None = None,
) -> tuple[str, int | None, str | None]:
    """Attempt one bounded reply; never replay the single-use reply token."""
    try:
        async with httpx.AsyncClient(
            timeout=httpx.Timeout(8.0, connect=3.0),
            follow_redirects=False,
            trust_env=False,
            transport=transport,
        ) as client:
            response = await client.post(
                LINE_REPLY_URL,
                headers={"Authorization": f"Bearer {access_token}"},
                json={
                    "replyToken": reply_token,
                    "messages": [{"type": "text", "text": text[:MAX_LINE_REPLY_CHARS]}],
                },
            )
    except httpx.HTTPError:
        return "unknown", None, None
    if 200 <= response.status_code < 300:
        return "sent", response.status_code, None
    if response.status_code == 409 or response.status_code == 429 or response.status_code >= 500:
        return "unknown", response.status_code, None
    message: str | None = None
    try:
        payload: object = response.json()
    except ValueError:
        payload = None
    if isinstance(payload, dict):
        payload_map = cast(dict[str, object], payload)
        candidate = payload_map.get("message")
        message = candidate if isinstance(candidate, str) else None
    return "failed", response.status_code, message


async def send_line_push_fallback(
    *,
    event_key: str,
    push_target: str,
    access_token: str,
    text: str,
    transport: httpx.AsyncBaseTransport | None = None,
) -> tuple[str, int | None]:
    """Send a separately owner-enabled push with LINE's idempotency retry key."""
    retry_key = str(uuid.UUID(hex=event_key[:32]))
    try:
        async with httpx.AsyncClient(
            timeout=httpx.Timeout(8.0, connect=3.0),
            follow_redirects=False,
            trust_env=False,
            transport=transport,
        ) as client:
            response = await client.post(
                LINE_PUSH_URL,
                headers={
                    "Authorization": f"Bearer {access_token}",
                    "X-Line-Retry-Key": retry_key,
                },
                json={
                    "to": push_target,
                    "messages": [{"type": "text", "text": text[:MAX_LINE_REPLY_CHARS]}],
                },
            )
    except httpx.HTTPError:
        return "unknown", None
    if 200 <= response.status_code < 300:
        return "sent", response.status_code
    if response.status_code == 409:
        # LINE returns 409 when this retry key was already accepted.
        return "sent", response.status_code
    if response.status_code == 429 or response.status_code >= 500:
        return "unknown", response.status_code
    return "failed", response.status_code


class LineReplyService:
    """Dispatch enabled LINE replies while their short-lived token remains valid."""

    def __init__(
        self,
        store: LineReplyStore,
        credentials: CredentialStore,
        *,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self.store = store
        self.credentials = credentials
        self.transport = transport
        self.task: asyncio.Task[None] | None = None
        self._recovered = False

    def start(self) -> None:
        if self.task is None:
            self.task = asyncio.create_task(self.run(), name="line-replies")

    async def close(self) -> None:
        task, self.task = self.task, None
        if task is not None:
            task.cancel()
            await asyncio.gather(task, return_exceptions=True)

    def _configuration(self) -> tuple[bool, bool, str | None]:
        raw = self.credentials.get("line-channel-config")
        if not raw:
            return False, False, None
        try:
            value: object = json.loads(raw)
        except json.JSONDecodeError:
            return False, False, None
        if not isinstance(value, dict):
            return False, False, None
        config = cast(dict[str, object], value)
        enabled = config.get("reply_enabled") is True
        push_fallback_enabled = config.get("push_fallback_enabled") is True
        token = config.get("channel_access_token")
        return (
            enabled,
            push_fallback_enabled,
            token if isinstance(token, str) and token else None,
        )

    def _delete_profiles(self, profiles: list[str]) -> None:
        for profile in profiles:
            try:
                self.credentials.delete(profile)
            except (KeyringError, OSError, RuntimeError, ValueError):
                logger.warning("Could not clear an expired LINE reply token from the OS vault.")

    async def run(self) -> None:
        while True:
            try:
                if not self._recovered:
                    self._delete_profiles(self.store.recover_abandoned_sends())
                    self._recovered = True
                await self.process_once()
                await asyncio.sleep(0.25)
            except asyncio.CancelledError:
                raise
            except (KeyringError, OSError, RuntimeError, TimeoutError, ValueError) as exc:
                logger.warning("LINE reply service cycle failed (%s).", type(exc).__name__)
                await asyncio.sleep(1)

    async def process_once(self) -> bool:
        enabled, push_fallback_enabled, access_token = self._configuration()
        if not enabled or not access_token:
            self._delete_profiles(self.store.cancel_pending())
            return False
        delivery, expired_profiles = self.store.claim_ready()
        self._delete_profiles(expired_profiles)
        if delivery is None:
            return False
        profile = str(delivery["credential_profile"])
        credential_value = self.credentials.get(profile)
        if credential_value is None:
            self.store.finish(str(delivery["event_key"]), state="failed", response_status=None)
            return True
        try:
            credential: object = json.loads(credential_value)
        except json.JSONDecodeError:
            credential = credential_value
        credential_map = cast(dict[str, object], credential) if isinstance(credential, dict) else {}
        reply_token = credential_map.get("reply_token")
        push_target = credential_map.get("push_target")
        if not isinstance(reply_token, str):
            reply_token = credential_value
        state, response_status, response_message = await send_line_reply(
            reply_token=reply_token,
            access_token=access_token,
            text=str(delivery["text"]),
            transport=self.transport,
        )
        if (
            state == "failed"
            and response_status == 400
            and response_message == "Invalid reply token"
            and push_fallback_enabled
            and isinstance(push_target, str)
        ):
            state, response_status = await send_line_push_fallback(
                event_key=str(delivery["event_key"]),
                push_target=push_target,
                access_token=access_token,
                text=str(delivery["text"]),
                transport=self.transport,
            )
        self.store.finish(str(delivery["event_key"]), state=state, response_status=response_status)
        try:
            self.credentials.delete(profile)
        except (KeyringError, OSError, RuntimeError, ValueError):
            logger.warning("Could not clear a used LINE reply token from the OS vault.")
        return True
