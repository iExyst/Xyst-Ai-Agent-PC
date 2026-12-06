"""Configuration and trust-boundary validation for the ntfy channel."""

from __future__ import annotations

import asyncio
import hashlib
import json
import logging
import re
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from ipaddress import ip_address
from typing import Protocol, cast
from urllib.parse import urlsplit
from uuid import uuid4

import httpx

from xaa.runtime.states import RunState
from xaa.storage.runs import RunStore, utc_now
from xaa.storage.schedules import quiet_hours_active

logger = logging.getLogger(__name__)

MAX_EVENT_BYTES = 16 * 1024
MAX_MESSAGE_BYTES = 4096
_TOPIC = re.compile(r"[A-Za-z0-9_-]{1,64}\Z")
_MESSAGE_ID = re.compile(r"[A-Za-z0-9_-]{1,64}\Z")


@dataclass(frozen=True)
class NtfyConfig:
    """One protected shared topic; publishers are never treated as individuals."""

    server_url: str
    topic: str
    publish_topic: str

    @classmethod
    def parse(cls, server_url: str, topic: str, publish_topic: str | None = None) -> NtfyConfig:
        server = server_url.strip().rstrip("/")
        parsed = urlsplit(server)
        if (
            parsed.scheme not in {"https", "http"}
            or not parsed.hostname
            or parsed.username is not None
            or parsed.password is not None
            or parsed.query
            or parsed.fragment
            or parsed.path not in {"", "/"}
        ):
            raise ValueError("ntfy server must be an HTTPS origin without credentials or a path.")
        try:
            port = parsed.port
        except ValueError:
            raise ValueError("ntfy server port is invalid.") from None
        if port is not None and not 1 <= port <= 65535:
            raise ValueError("ntfy server port is invalid.")
        if parsed.scheme == "http" and not _is_loopback(parsed.hostname):
            raise ValueError("ntfy servers must use HTTPS except for loopback fixtures.")
        receive = topic.strip()
        publish = (publish_topic or receive).strip()
        if _TOPIC.fullmatch(receive) is None or _TOPIC.fullmatch(publish) is None:
            raise ValueError("ntfy topic names may contain letters, digits, '_' or '-' only.")
        return cls(server, receive, publish)


@dataclass(frozen=True)
class NtfyMessage:
    """Validated message data; intentionally contains no publisher identity or title."""

    message_id: str
    topic: str
    text: str
    timestamp: datetime | None
    own_echo: bool = False


def parse_stream_event(line: bytes, configured_topic: str) -> NtfyMessage | None:
    """Parse one bounded ntfy JSON stream line; ignore keepalives and reject other topics."""
    if len(line) > MAX_EVENT_BYTES:
        raise ValueError("ntfy event exceeds the configured size limit.")
    try:
        value: object = json.loads(line)
    except (UnicodeDecodeError, json.JSONDecodeError):
        raise ValueError("ntfy event is not valid JSON.") from None
    if not isinstance(value, dict):
        raise TypeError("ntfy event must be a JSON object.")
    event_value = cast(dict[str, object], value)
    event = event_value.get("event")
    if event != "message":
        return None
    message_id = event_value.get("id")
    topic = event_value.get("topic")
    text = event_value.get("message")
    if (
        not isinstance(message_id, str)
        or _MESSAGE_ID.fullmatch(message_id) is None
        or not isinstance(topic, str)
        or topic != configured_topic
        or not isinstance(text, str)
        or not text.strip()
        or len(text.encode("utf-8")) > MAX_MESSAGE_BYTES
    ):
        raise ValueError("ntfy message has invalid identity, topic, or content.")
    raw_time = event_value.get("time")
    timestamp: datetime | None = None
    if raw_time is not None:
        if type(raw_time) is not int or raw_time < 0:
            raise ValueError("ntfy message timestamp is invalid.")
        try:
            timestamp = datetime.fromtimestamp(raw_time, tz=UTC)
        except (OverflowError, OSError, ValueError):
            raise ValueError("ntfy message timestamp is outside the supported range.") from None
    raw_tags = event_value.get("tags", [])
    tags = cast(list[object], raw_tags) if isinstance(raw_tags, list) else []
    own_echo = (
        len(tags) <= 16
        and all(isinstance(tag, str) and len(tag) <= 64 for tag in tags)
        and "xaa-agent" in tags
    )
    return NtfyMessage(message_id, topic, text, timestamp, own_echo)


def _is_loopback(hostname: str) -> bool:
    normalized = hostname.rstrip(".").lower()
    if normalized == "localhost":
        return True
    try:
        return ip_address(normalized).is_loopback
    except ValueError:
        return False


class NtfyStore:
    """Durable topic-scoped inbound deduplication and reply claims."""

    def __init__(self, runs: RunStore) -> None:
        self.runs = runs

    @staticmethod
    def account_id(config: NtfyConfig) -> str:
        identity = f"{config.server_url}\0{config.topic}".encode()
        return hashlib.sha256(identity).hexdigest()

    def accept_message(
        self, config: NtfyConfig, message: NtfyMessage, model: str | None
    ) -> str | None:
        """Persist one shared-topic message; titles never participate in authorization."""
        account_id = self.account_id(config)
        now = utc_now()
        with self.runs.connection() as connection:
            connection.execute("BEGIN IMMEDIATE")
            inserted = connection.execute(
                "INSERT OR IGNORE INTO ntfy_messages(account_id,message_id,topic,state,created_at,updated_at) "
                "VALUES(?,?,?,'processing',?,?)",
                (account_id, message.message_id, config.topic, now, now),
            ).rowcount
            if inserted != 1:
                return None
            if model is None or not message.text.strip():
                connection.execute(
                    "UPDATE ntfy_messages SET state='ignored',updated_at=? WHERE account_id=? AND message_id=?",
                    (now, account_id, message.message_id),
                )
                return None
            binding = connection.execute(
                "SELECT s.id FROM channel_bindings b JOIN sessions s ON s.id=b.session_id "
                "WHERE b.channel='ntfy' AND b.account_id=? AND b.external_identity=? AND b.authorized=1",
                (account_id, config.topic),
            ).fetchone()
            session_id = str(binding["id"]) if binding else str(uuid4())
            if binding is None:
                connection.execute(
                    "INSERT INTO sessions(id,channel,account_id,title,created_at,updated_at) VALUES(?,?,?,?,?,?)",
                    (session_id, "ntfy", account_id, f"ntfy topic {config.topic}", now, now),
                )
                connection.execute(
                    "INSERT INTO channel_bindings(id,channel,account_id,external_identity,session_id,identity_link_id,authorized,created_at) "
                    "VALUES(?, 'ntfy', ?, ?, ?, NULL, 1, ?)",
                    (str(uuid4()), account_id, config.topic, session_id, now),
                )
            run_id = str(uuid4())
            connection.execute(
                "INSERT INTO runs(id,objective,acceptance_criteria,workspace,mode,model,state,created_at,updated_at) "
                "VALUES(?,?, '[]',NULL,'observe',?,'queued',?,?)",
                (run_id, message.text[:4000], model, now, now),
            )
            connection.execute(
                "INSERT INTO run_limits(run_id,max_iterations,max_seconds) VALUES(?,8,900)",
                (run_id,),
            )
            connection.execute("INSERT INTO run_checks(run_id,checks) VALUES(?,'[]')", (run_id,))
            RunStore.record_event(
                connection,
                run_id,
                "run.created",
                {
                    "channel": "ntfy",
                    "message_id": message.message_id,
                    "topic": config.topic,
                    "memory_scope": f"channel-session:{session_id}",
                },
            )
            RunStore.record_event(
                connection,
                run_id,
                "message.user",
                {"message": {"role": "user", "content": message.text[:4000]}},
            )
            sequence = connection.execute(
                "SELECT COALESCE(MAX(sequence),0)+1 FROM messages WHERE session_id=?", (session_id,)
            ).fetchone()[0]
            connection.execute(
                "INSERT INTO messages(id,session_id,sequence,role,content,created_at) VALUES(?,?,?,'user',?,?)",
                (str(uuid4()), session_id, sequence, message.text[:4000], now),
            )
            connection.execute("UPDATE sessions SET updated_at=? WHERE id=?", (now, session_id))
            connection.execute(
                "UPDATE ntfy_messages SET session_id=?,run_id=?,state='queued',delivery_state='pending',updated_at=? "
                "WHERE account_id=? AND message_id=?",
                (session_id, run_id, now, account_id, message.message_id),
            )
            return run_id

    def reconcile_sends(self, account_id: str) -> int:
        """Mark process-interrupted publishes unknown; they are never replayed automatically."""
        with self.runs.connection() as connection:
            return connection.execute(
                "UPDATE ntfy_messages SET delivery_state='unknown',updated_at=? "
                "WHERE account_id=? AND delivery_state='sending'",
                (utc_now(), account_id),
            ).rowcount

    def reconcile_schedule_sends(self) -> int:
        """Fence interrupted ntfy schedule sends and retain evidence for owner reconciliation."""
        with self.runs.connection() as connection:
            connection.execute("BEGIN IMMEDIATE")
            rows = connection.execute(
                "SELECT execution_id FROM schedule_deliveries "
                "WHERE account_id GLOB 'ntfy:*' AND state='sending'"
            ).fetchall()
            if not rows:
                return 0
            connection.execute(
                "UPDATE schedule_deliveries SET state='unknown',"
                "delivery_error='ntfy delivery outcome is unknown after process interruption.',updated_at=? "
                "WHERE account_id GLOB 'ntfy:*' AND state='sending'",
                (utc_now(),),
            )
            for row in rows:
                connection.execute(
                    "UPDATE schedule_executions SET delivery_evidence='unknown' WHERE id=?",
                    (row["execution_id"],),
                )
            return len(rows)

    def claim_delivery(self, account_id: str) -> dict[str, str] | None:
        with self.runs.connection() as connection:
            connection.execute("BEGIN IMMEDIATE")
            row = connection.execute(
                "SELECT m.message_id,m.run_id,r.state FROM ntfy_messages m JOIN runs r ON r.id=m.run_id "
                "WHERE m.account_id=? AND m.delivery_state='pending' ORDER BY m.created_at LIMIT 1",
                (account_id,),
            ).fetchone()
            if row is None or row["state"] not in {"completed", "failed", "blocked", "cancelled"}:
                return None
            answer = ""
            if row["state"] == "completed":
                content = connection.execute(
                    "SELECT payload FROM run_events WHERE run_id=? AND event_type='model.message' "
                    "ORDER BY sequence DESC LIMIT 1",
                    (row["run_id"],),
                ).fetchone()
                if content:
                    parsed: object = json.loads(content["payload"])
                    if isinstance(parsed, dict):
                        message_value = cast(dict[str, object], parsed).get("message")
                        if isinstance(message_value, dict):
                            answer_value = cast(dict[str, object], message_value).get("content")
                            if isinstance(answer_value, str):
                                answer = answer_value
            if not answer:
                answer = (
                    "Your X.A.A. run needs attention. Please review its status in the desktop app."
                )
            answer = answer.encode("utf-8")[:MAX_MESSAGE_BYTES].decode("utf-8", errors="ignore")
            connection.execute(
                "UPDATE ntfy_messages SET delivery_state='sending',updated_at=? WHERE account_id=? AND message_id=? AND delivery_state='pending'",
                (utc_now(), account_id, row["message_id"]),
            )
            return {"message_id": str(row["message_id"]), "body": answer}

    def claim_schedule_delivery(
        self, config: NtfyConfig, *, now: datetime | None = None
    ) -> dict[str, str] | None:
        """Claim one terminal scheduled result addressed to this exact ntfy profile/topic."""
        current = now or datetime.now(UTC)
        if current.tzinfo is None:
            raise ValueError("Delivery clock must be timezone-aware.")
        current = current.astimezone(UTC)
        account_id = f"ntfy:{self.account_id(config)}"
        terminal_states = (
            RunState.COMPLETED.value,
            RunState.FAILED.value,
            RunState.BLOCKED.value,
            RunState.CANCELLED.value,
        )
        with self.runs.connection() as connection:
            connection.execute("BEGIN IMMEDIATE")
            stale = connection.execute(
                "SELECT execution_id FROM schedule_deliveries WHERE account_id GLOB 'ntfy:*' "
                "AND account_id!=? AND state='pending'",
                (account_id,),
            ).fetchall()
            for item in stale:
                connection.execute(
                    "UPDATE schedule_deliveries SET state='revoked',updated_at=? "
                    "WHERE execution_id=? AND state='pending'",
                    (utc_now(), item["execution_id"]),
                )
                connection.execute(
                    "UPDATE schedule_executions SET delivery_evidence='revoked' WHERE id=?",
                    (item["execution_id"],),
                )

            wrong_topic = connection.execute(
                "SELECT execution_id FROM schedule_deliveries WHERE account_id=? "
                "AND external_identity!=? AND state='pending'",
                (account_id, config.publish_topic),
            ).fetchall()
            for item in wrong_topic:
                connection.execute(
                    "UPDATE schedule_deliveries SET state='revoked',updated_at=? "
                    "WHERE execution_id=? AND state='pending'",
                    (utc_now(), item["execution_id"]),
                )
                connection.execute(
                    "UPDATE schedule_executions SET delivery_evidence='revoked' WHERE id=?",
                    (item["execution_id"],),
                )

            terminal = connection.execute(
                "SELECT d.execution_id,d.result_external_identity,d.failure_external_identity,r.state "
                "FROM schedule_deliveries d JOIN schedule_executions e ON e.id=d.execution_id "
                "JOIN runs r ON r.id=e.run_id WHERE d.account_id=? AND d.state='pending' "
                "AND r.state IN (?,?,?,?)",
                (account_id, *terminal_states),
            ).fetchall()
            for item in terminal:
                if (
                    item["state"] == RunState.COMPLETED.value
                    and item["result_external_identity"] is None
                ):
                    connection.execute(
                        "UPDATE schedule_deliveries SET state='sent',updated_at=? "
                        "WHERE execution_id=? AND state='pending'",
                        (utc_now(), item["execution_id"]),
                    )
                    connection.execute(
                        "UPDATE schedule_executions SET delivery_evidence='not_required' WHERE id=?",
                        (item["execution_id"],),
                    )

            rows = connection.execute(
                "SELECT d.execution_id,d.external_identity,d.chat_id,e.run_id,r.state,"
                "s.quiet_hours,s.timezone FROM schedule_deliveries d "
                "JOIN schedule_executions e ON e.id=d.execution_id "
                "JOIN runs r ON r.id=e.run_id JOIN schedules s ON s.id=e.schedule_id "
                "WHERE d.account_id=? AND d.external_identity=? AND d.state='pending' "
                "AND COALESCE(d.next_attempt_at,'')<=? AND r.state IN (?,?,?,?) "
                "ORDER BY d.created_at",
                (
                    account_id,
                    config.publish_topic,
                    current.isoformat(),
                    *terminal_states,
                ),
            ).fetchall()
            row = next(
                (
                    candidate
                    for candidate in rows
                    if not quiet_hours_active(
                        candidate["quiet_hours"], str(candidate["timezone"]), current
                    )
                ),
                None,
            )
            if row is None:
                return None

            text: str | None = None
            if row["state"] == RunState.COMPLETED.value:
                events = connection.execute(
                    "SELECT payload FROM run_events WHERE run_id=? AND event_type='model.message' "
                    "ORDER BY sequence DESC",
                    (row["run_id"],),
                ).fetchall()
                for event in events:
                    parsed: object = json.loads(event["payload"])
                    if not isinstance(parsed, dict):
                        continue
                    event_payload = cast(dict[str, object], parsed)
                    message = event_payload.get("message")
                    if not isinstance(message, dict):
                        continue
                    assistant_message = cast(dict[str, object], message)
                    if assistant_message.get("tool_calls"):
                        continue
                    candidate = assistant_message.get("content")
                    if isinstance(candidate, str) and candidate.strip():
                        text = candidate.strip()
                        break
                if text is None:
                    connection.execute(
                        "UPDATE schedule_deliveries SET state='failed',delivery_error=?,updated_at=? "
                        "WHERE execution_id=? AND state='pending'",
                        (
                            "No assistant response was available for scheduled delivery.",
                            utc_now(),
                            row["execution_id"],
                        ),
                    )
                    connection.execute(
                        "UPDATE schedule_executions SET delivery_evidence='failed' WHERE id=?",
                        (row["execution_id"],),
                    )
                    return None
            else:
                text = (
                    "X.A.A. could not complete this scheduled objective. "
                    "Open the desktop app to review the saved run status."
                )
            changed = connection.execute(
                "UPDATE schedule_deliveries SET state='sending',attempt_count=attempt_count+1,"
                "next_attempt_at=NULL,updated_at=? WHERE execution_id=? AND state='pending'",
                (current.isoformat(), row["execution_id"]),
            ).rowcount
            if changed != 1:
                return None
            connection.execute(
                "UPDATE schedule_executions SET delivery_evidence='sending' WHERE id=?",
                (row["execution_id"],),
            )
            bounded = text.encode("utf-8")[:MAX_MESSAGE_BYTES].decode("utf-8", errors="ignore")
            return {
                "execution_id": str(row["execution_id"]),
                "publish_topic": str(row["chat_id"]),
                "body": bounded,
            }

    def finish_schedule_delivery(
        self,
        execution_id: str,
        state: str,
        delivery_message_id: str | None = None,
        delivery_error: str | None = None,
        delivery_verified: bool | None = None,
    ) -> None:
        if state not in {"sent", "unknown", "failed"}:
            raise ValueError("Invalid ntfy schedule delivery state.")
        with self.runs.connection() as connection:
            connection.execute("BEGIN IMMEDIATE")
            changed = connection.execute(
                "UPDATE schedule_deliveries SET state=?,message_id=?,delivery_error=?,delivery_verified=?,updated_at=? "
                "WHERE execution_id=? AND state='sending' AND account_id GLOB 'ntfy:*'",
                (
                    state,
                    delivery_message_id,
                    delivery_error[:500] if delivery_error else None,
                    int(delivery_verified) if delivery_verified is not None else None,
                    utc_now(),
                    execution_id,
                ),
            ).rowcount
            if changed == 1:
                connection.execute(
                    "UPDATE schedule_executions SET delivery_evidence=? WHERE id=?",
                    (state, execution_id),
                )

    def finish_delivery(
        self, account_id: str, message_id: str, state: str, delivery_message_id: str | None = None
    ) -> None:
        if state not in {"sent", "unknown", "failed"}:
            raise ValueError("Invalid ntfy delivery state.")
        with self.runs.connection() as connection:
            connection.execute(
                "UPDATE ntfy_messages SET delivery_state=?,delivery_message_id=?,updated_at=? "
                "WHERE account_id=? AND message_id=? AND delivery_state='sending'",
                (state, delivery_message_id, utc_now(), account_id, message_id),
            )

    def reconcile_delivery(self, account_id: str, message_id: str, resolution: str) -> bool:
        if resolution not in {"delivered", "retry"}:
            raise ValueError("Invalid ntfy delivery reconciliation.")
        state = "sent" if resolution == "delivered" else "pending"
        with self.runs.connection() as connection:
            connection.execute("BEGIN IMMEDIATE")
            changed = connection.execute(
                "UPDATE ntfy_messages SET delivery_state=?,updated_at=? "
                "WHERE account_id=? AND message_id=? AND delivery_state='unknown'",
                (state, utc_now(), account_id, message_id),
            ).rowcount
            if changed != 1:
                return False
            connection.execute(
                "INSERT INTO ntfy_delivery_reconciliations(id,account_id,message_id,resolution,resolved_at) "
                "VALUES(?,?,?,?,?)",
                (str(uuid4()), account_id, message_id, resolution, utc_now()),
            )
        return True

    def unknown_deliveries(self, account_id: str) -> list[dict[str, str | None]]:
        with self.runs.connection() as connection:
            rows = connection.execute(
                "SELECT message_id,run_id,updated_at FROM ntfy_messages "
                "WHERE account_id=? AND delivery_state='unknown' ORDER BY updated_at DESC LIMIT 100",
                (account_id,),
            ).fetchall()
        return [
            {
                "message_id": str(row["message_id"]),
                "run_id": str(row["run_id"]) if row["run_id"] is not None else None,
                "updated_at": str(row["updated_at"]),
            }
            for row in rows
        ]

    def status(self, account_id: str) -> dict[str, int]:
        with self.runs.connection() as connection:
            rows = connection.execute(
                "SELECT COALESCE(delivery_state,'received') AS state,COUNT(*) AS count "
                "FROM ntfy_messages WHERE account_id=? GROUP BY delivery_state",
                (account_id,),
            ).fetchall()
        return {str(row["state"]): int(row["count"]) for row in rows}


class NtfyCredentials(Protocol):
    def get(self, profile: str = "lm-studio") -> str | None: ...


class NtfyService:
    """Reconnectable topic reader and single-claim publisher for the shared coordinator."""

    def __init__(
        self,
        runs: RunStore,
        credentials: NtfyCredentials,
        submit: Callable[[str], None],
        *,
        client_factory: Callable[..., httpx.AsyncClient] = httpx.AsyncClient,
    ) -> None:
        self.store = NtfyStore(runs)
        self.credentials = credentials
        self.submit = submit
        self.client_factory = client_factory
        self.task: asyncio.Task[None] | None = None

    def start(self) -> None:
        if self.task is None:
            self.task = asyncio.create_task(self.run(), name="ntfy-channel")

    async def close(self) -> None:
        task, self.task = self.task, None
        if task is not None:
            task.cancel()
            await asyncio.gather(task, return_exceptions=True)

    async def run(self) -> None:
        while True:
            try:
                await self.cycle()
            except asyncio.CancelledError:
                raise
            except (httpx.HTTPError, OSError, RuntimeError, TypeError, ValueError) as exc:
                logger.warning("ntfy cycle failed (%s)", type(exc).__name__)
            await asyncio.sleep(3)

    async def cycle(self) -> None:
        raw_config = self.credentials.get("ntfy-channel-config")
        read_token = self.credentials.get("ntfy-read-token")
        publish_token = self.credentials.get("ntfy-publish-token")
        if not raw_config or not read_token or not publish_token:
            return
        parsed: object = json.loads(raw_config)
        if not isinstance(parsed, dict):
            raise TypeError("Stored ntfy configuration is malformed.")
        values = cast(dict[str, object], parsed)
        server_url = values.get("server_url")
        topic = values.get("topic")
        publish_topic = values.get("publish_topic")
        if not all(isinstance(item, str) for item in (server_url, topic, publish_topic)):
            raise ValueError("Stored ntfy configuration is malformed.")
        config = NtfyConfig.parse(cast(str, server_url), cast(str, topic), cast(str, publish_topic))
        account_id = self.store.account_id(config)
        self.store.reconcile_sends(account_id)
        self.store.reconcile_schedule_sends()
        timeout = httpx.Timeout(connect=10.0, read=None, write=15.0, pool=10.0)
        async with self.client_factory(
            timeout=timeout, follow_redirects=False, trust_env=False
        ) as client:
            subscriber = asyncio.create_task(
                self.subscribe_stream(client, config, read_token), name="ntfy-subscription"
            )
            publisher = asyncio.create_task(
                self._deliver(client, config, publish_token), name="ntfy-publisher"
            )
            tasks = {subscriber, publisher}
            try:
                done, pending = await asyncio.wait(tasks, return_when=asyncio.FIRST_COMPLETED)
            finally:
                pending = {task for task in tasks if not task.done()}
                for task in pending:
                    task.cancel()
                await asyncio.gather(*tasks, return_exceptions=True)
            for task in done:
                task.result()

    async def subscribe_stream(
        self, client: httpx.AsyncClient, config: NtfyConfig, token: str
    ) -> None:
        url = f"{config.server_url}/{config.topic}/json"
        async with client.stream(
            "GET",
            url,
            params={"poll": "false"},
            headers={"Authorization": f"Bearer {token}"},
        ) as response:
            response.raise_for_status()
            buffer = bytearray()
            async for chunk in response.aiter_bytes():
                buffer.extend(chunk)
                while b"\n" in buffer:
                    line, _, remaining = buffer.partition(b"\n")
                    buffer = bytearray(remaining)
                    if not line.strip():
                        continue
                    await self._accept_stream_line(bytes(line), config)
                if len(buffer) > MAX_EVENT_BYTES:
                    raise ValueError("ntfy stream line exceeds the configured size limit.")
            if buffer.strip():
                await self._accept_stream_line(bytes(buffer), config)

    async def _accept_stream_line(self, line: bytes, config: NtfyConfig) -> None:
        try:
            message = parse_stream_event(line, config.topic)
        except (TypeError, ValueError):
            logger.warning("ntfy ignored a malformed or mismatched topic event")
            return
        if message is None or message.own_echo:
            return
        run_id = self.store.accept_message(config, message, self._selected_model())
        if run_id:
            self.submit(run_id)

    async def _deliver(self, client: httpx.AsyncClient, config: NtfyConfig, token: str) -> None:
        while True:
            if not await self.deliver_one(client, config, token):
                await asyncio.sleep(1)

    async def deliver_one(self, client: httpx.AsyncClient, config: NtfyConfig, token: str) -> bool:
        """Claim and publish at most one reply; ambiguous requests remain unknown."""
        account_id = self.store.account_id(config)
        delivery = self.store.claim_delivery(account_id)
        if delivery is None:
            scheduled = self.store.claim_schedule_delivery(config)
            if scheduled is None:
                return False
            execution_id = scheduled["execution_id"]
            response_body = bytearray()
            try:
                async with client.stream(
                    "POST",
                    f"{config.server_url}/{scheduled['publish_topic']}",
                    content=scheduled["body"].encode("utf-8"),
                    headers={
                        "Authorization": f"Bearer {token}",
                        "Content-Type": "text/plain; charset=utf-8",
                        "X-Tags": "xaa-agent",
                    },
                ) as response:
                    sent_id = None
                    if 200 <= response.status_code < 300:
                        async for chunk in response.aiter_bytes(chunk_size=4096):
                            if len(response_body) + len(chunk) > MAX_EVENT_BYTES:
                                response_body.clear()
                                break
                            response_body.extend(chunk)
                        sent_id = self._response_message_id(bytes(response_body))
            except asyncio.CancelledError:
                self.store.finish_schedule_delivery(
                    execution_id,
                    "unknown",
                    delivery_error="ntfy delivery outcome is unknown after cancellation.",
                    delivery_verified=False,
                )
                raise
            except httpx.HTTPError:
                self.store.finish_schedule_delivery(
                    execution_id,
                    "unknown",
                    delivery_error="ntfy delivery outcome is unknown after a network error.",
                    delivery_verified=False,
                )
                raise
            if 200 <= response.status_code < 300:
                self.store.finish_schedule_delivery(
                    execution_id,
                    "sent",
                    sent_id,
                    delivery_verified=bool(sent_id or response_body),
                )
            elif 400 <= response.status_code < 500:
                self.store.finish_schedule_delivery(
                    execution_id,
                    "failed",
                    delivery_error=(
                        "ntfy rejected the scheduled publish request "
                        f"(HTTP {response.status_code})."
                    ),
                    delivery_verified=False,
                )
            else:
                self.store.finish_schedule_delivery(
                    execution_id,
                    "unknown",
                    delivery_error=(
                        "ntfy delivery outcome is unknown after an HTTP "
                        f"{response.status_code} response."
                    ),
                    delivery_verified=False,
                )
                raise httpx.HTTPStatusError(
                    "ntfy scheduled publish outcome is unknown",
                    request=response.request,
                    response=response,
                )
            return True
        message_id = delivery["message_id"]
        try:
            async with client.stream(
                "POST",
                f"{config.server_url}/{config.publish_topic}",
                content=delivery["body"]
                .encode("utf-8")[:MAX_MESSAGE_BYTES]
                .decode("utf-8", errors="ignore")
                .encode("utf-8"),
                headers={
                    "Authorization": f"Bearer {token}",
                    "Content-Type": "text/plain; charset=utf-8",
                    "X-Tags": "xaa-agent",
                },
            ) as response:
                sent_id = None
                if 200 <= response.status_code < 300:
                    body = bytearray()
                    async for chunk in response.aiter_bytes(chunk_size=4096):
                        if len(body) + len(chunk) > MAX_EVENT_BYTES:
                            body.clear()
                            break
                        body.extend(chunk)
                    sent_id = self._response_message_id(bytes(body))
        except asyncio.CancelledError:
            self.store.finish_delivery(account_id, message_id, "unknown")
            raise
        except httpx.HTTPError:
            self.store.finish_delivery(account_id, message_id, "unknown")
            raise
        if 200 <= response.status_code < 300:
            self.store.finish_delivery(account_id, message_id, "sent", sent_id)
        elif 400 <= response.status_code < 500:
            self.store.finish_delivery(account_id, message_id, "failed")
        else:
            self.store.finish_delivery(account_id, message_id, "unknown")
            raise httpx.HTTPStatusError(
                "ntfy publish outcome is unknown",
                request=response.request,
                response=response,
            )
        return True

    def _selected_model(self) -> str | None:
        with self.store.runs.connection() as connection:
            row = connection.execute(
                "SELECT selected_model FROM provider_profiles WHERE id='lm-studio'"
            ).fetchone()
        return str(row[0]) if row and row[0] else None

    @staticmethod
    def _response_message_id(body: bytes) -> str | None:
        try:
            parsed: object = json.loads(body)
        except ValueError:
            return None
        if not isinstance(parsed, dict):
            return None
        message_id = cast(dict[str, object], parsed).get("id")
        return message_id if isinstance(message_id, str) and len(message_id) <= 128 else None
