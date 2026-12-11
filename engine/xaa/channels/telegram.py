"""Telegram Bot API polling and idempotent delivery through the shared run store."""

from __future__ import annotations

import asyncio
import base64
import hashlib
import json
import logging
import os
import re
import sqlite3
from collections.abc import Awaitable, Callable, Mapping
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any, Self, cast
from uuid import uuid4

import httpx

from xaa.credentials import CredentialStore
from xaa.runtime.document_input import extract_document_text
from xaa.storage.runs import RunState, RunStore, utc_now
from xaa.storage.schedules import MAX_SCHEDULE_DELIVERY_ATTEMPTS, quiet_hours_active

logger = logging.getLogger(__name__)
PAIR_COMMAND = re.compile(r"^/pair(?:@[A-Za-z0-9_]+)?\s+([A-Za-z0-9_-]{24,128})$")
MAX_TEXT_CHARS = 4096
OFFSET_RESET_AFTER = timedelta(days=6)
MAX_TELEGRAM_RETRY_AFTER_SECONDS = 300
TELEGRAM_API_TIMEOUT_SECONDS = 35
TELEGRAM_API_CONNECT_TIMEOUT_SECONDS = 10
MAX_TELEGRAM_RESPONSE_BYTES = 2 * 1024 * 1024
MAX_TELEGRAM_IMAGE_BYTES = 3 * 1024 * 1024
MAX_TELEGRAM_DOCUMENT_BYTES = 4 * 1024 * 1024
TELEGRAM_DOCUMENT_MEDIA_TYPES = {
    "application/pdf",
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    "text/plain",
    "text/markdown",
    "text/csv",
    "audio/wav",
    "audio/ogg",
    "audio/mpeg",
}
TELEGRAM_SEND_CONTRACT: dict[str, Any] = {
    "name": "telegram.send_message",
    "version": "1",
    "input_schema": {
        "type": "object",
        "properties": {
            "chat_id": {"type": "string", "minLength": 1, "maxLength": 128},
            "text": {"type": "string", "minLength": 1, "maxLength": MAX_TEXT_CHARS},
            "message_thread_id": {"type": "integer", "minimum": 1},
        },
        "required": ["chat_id", "text"],
        "additionalProperties": False,
    },
    "output_schema": {
        "type": "object",
        "properties": {"message_id": {"type": "integer", "minimum": 1}},
        "required": ["message_id"],
        "additionalProperties": False,
    },
    "permission": "configured Telegram bot and destination bound to an authorized account",
    "effect": "external_message",
    "timeout_seconds": TELEGRAM_API_TIMEOUT_SECONDS,
    "cancellation": (
        "An interrupted send remains unknown after recovery; reconcile delivery state before "
        "sending again."
    ),
    "retry": (
        "Never retry an unknown outcome. Scheduled delivery may retry a definitive rejection "
        "only under the bounded attempt and Retry-After policy."
    ),
    "limits": {
        "text_chars": MAX_TEXT_CHARS,
        "connect_timeout_seconds": TELEGRAM_API_CONNECT_TIMEOUT_SECONDS,
        "retry_after_seconds": MAX_TELEGRAM_RETRY_AFTER_SECONDS,
    },
    "input_normalization": "Truncate outgoing text to text_chars before calling Telegram.",
    "idempotency": (
        "Local outbox identity prevents duplicate claims; Telegram sendMessage has no remote "
        "idempotency key."
    ),
    "audit_fields": [
        "account_id",
        "update_id_or_execution_id",
        "chat_id",
        "topic_id",
        "delivery_state",
        "message_id",
    ],
}


def as_mapping(value: object) -> Mapping[str, Any] | None:
    return cast(Mapping[str, Any], value) if isinstance(value, Mapping) else None


class TelegramApiError(RuntimeError):
    def __init__(
        self, message: str, *, definitive: bool, retry_after_seconds: int | None = None
    ) -> None:
        super().__init__(message)
        self.definitive = definitive
        self.retry_after_seconds = retry_after_seconds


@dataclass(frozen=True)
class TelegramIdentity:
    account_id: str
    username: str | None


class TelegramBotApi:
    """Small HTTPS-only Bot API client. Error text never includes the token URL."""

    def __init__(self, token: str, *, client: httpx.AsyncClient | None = None) -> None:
        if not token or len(token) > 512 or "\n" in token or "\r" in token:
            raise ValueError("Telegram bot token is malformed.")
        self.token = token
        self.client = client or httpx.AsyncClient(
            timeout=httpx.Timeout(
                TELEGRAM_API_TIMEOUT_SECONDS,
                connect=TELEGRAM_API_CONNECT_TIMEOUT_SECONDS,
            ),
            trust_env=False,
        )
        self.owns_client = client is None

    async def close(self) -> None:
        if self.owns_client:
            await self.client.aclose()

    async def __aenter__(self) -> Self:
        return self

    async def __aexit__(self, *_: object) -> None:
        await self.close()

    async def call(self, method: str, payload: Mapping[str, object] | None = None) -> object:
        if not re.fullmatch(r"[A-Za-z][A-Za-z0-9]{0,63}", method):
            raise ValueError("Invalid Telegram method name.")
        try:
            async with self.client.stream(
                "POST",
                f"https://api.telegram.org/bot{self.token}/{method}",
                json=dict(payload or {}),
                follow_redirects=False,
            ) as response:
                declared_length = response.headers.get("content-length")
                if declared_length is not None:
                    try:
                        if int(declared_length) > MAX_TELEGRAM_RESPONSE_BYTES:
                            raise TelegramApiError(
                                "Telegram response exceeded the 2 MiB size limit.",
                                definitive=False,
                            )
                    except ValueError:
                        pass
                body_bytes = bytearray()
                async for chunk in response.aiter_bytes():
                    body_bytes.extend(chunk)
                    if len(body_bytes) > MAX_TELEGRAM_RESPONSE_BYTES:
                        raise TelegramApiError(
                            "Telegram response exceeded the 2 MiB size limit.",
                            definitive=False,
                        )
                status_code = response.status_code
        except httpx.HTTPError:
            raise TelegramApiError(
                "Telegram request failed before a response was received.", definitive=False
            ) from None
        try:
            body = as_mapping(json.loads(body_bytes))
        except ValueError as exc:
            raise TelegramApiError(
                "Telegram returned an invalid response.", definitive=False
            ) from exc
        error_code = body.get("error_code") if body is not None else None
        if status_code >= 500 or (type(error_code) is int and error_code >= 500):
            raise TelegramApiError("Telegram service returned a server error.", definitive=False)
        if status_code == 429 or error_code == 429:
            parameters = as_mapping(body.get("parameters")) if body is not None else None
            retry_after = parameters.get("retry_after") if parameters is not None else None
            delay = (
                retry_after
                if type(retry_after) is int and 1 <= retry_after <= MAX_TELEGRAM_RETRY_AFTER_SECONDS
                else None
            )
            raise TelegramApiError(
                "Telegram rate limited the request.",
                definitive=True,
                retry_after_seconds=delay,
            )
        if body is None or body.get("ok") is not True:
            raise TelegramApiError("Telegram rejected the request.", definitive=True)
        return body.get("result")

    async def get_me(self) -> TelegramIdentity:
        result = as_mapping(await self.call("getMe"))
        if result is None or not isinstance(result.get("id"), int):
            raise TelegramApiError("Telegram returned an invalid bot identity.", definitive=False)
        username = result.get("username")
        return TelegramIdentity(str(result["id"]), username if isinstance(username, str) else None)

    async def get_updates(self, offset: int | None) -> list[dict[str, Any]]:
        payload: dict[str, object] = {"timeout": 20, "limit": 100, "allowed_updates": ["message"]}
        if offset is not None:
            payload["offset"] = offset
        result = await self.call("getUpdates", payload)
        if not isinstance(result, list):
            raise TelegramApiError("Telegram returned malformed updates.", definitive=False)
        updates = cast(list[object], result)
        if any(as_mapping(item) is None for item in updates):
            raise TelegramApiError("Telegram returned malformed updates.", definitive=False)
        return [cast(dict[str, Any], item) for item in updates]

    async def get_file(self, file_id: str) -> str:
        if not file_id or len(file_id) > 512:
            raise TelegramApiError("Telegram returned an invalid media reference.", definitive=True)
        result = as_mapping(await self.call("getFile", {"file_id": file_id}))
        path = result.get("file_path") if result is not None else None
        if (
            not isinstance(path, str)
            or len(path) > 1024
            or path.startswith("/")
            or "\\" in path
            or "%" in path
            or any(part in {"", ".", ".."} for part in path.split("/"))
            or re.fullmatch(r"[A-Za-z0-9_./-]+", path) is None
        ):
            raise TelegramApiError("Telegram returned an invalid media path.", definitive=True)
        return path

    async def download_file(self, path: str, *, max_bytes: int = MAX_TELEGRAM_IMAGE_BYTES) -> bytes:
        if (
            not path
            or path.startswith("/")
            or "\\" in path
            or "%" in path
            or any(part in {"", ".", ".."} for part in path.split("/"))
            or re.fullmatch(r"[A-Za-z0-9_./-]+", path) is None
        ):
            raise ValueError("Invalid Telegram file path.")
        try:
            async with self.client.stream(
                "GET",
                f"https://api.telegram.org/file/bot{self.token}/{path}",
                follow_redirects=False,
            ) as response:
                if response.status_code != 200:
                    raise TelegramApiError("Telegram media download failed.", definitive=False)
                declared = response.headers.get("content-length")
                if declared is not None and int(declared) > max_bytes:
                    size = "3 MiB" if max_bytes == MAX_TELEGRAM_IMAGE_BYTES else "4 MiB"
                    raise TelegramApiError(
                        f"Telegram media exceeds the {size} limit.", definitive=True
                    )
                body = bytearray()
                async for chunk in response.aiter_bytes():
                    body.extend(chunk)
                    if len(body) > max_bytes:
                        size = "3 MiB" if max_bytes == MAX_TELEGRAM_IMAGE_BYTES else "4 MiB"
                        raise TelegramApiError(
                            f"Telegram media exceeds the {size} limit.", definitive=True
                        )
                return bytes(body)
        except (httpx.HTTPError, ValueError):
            raise TelegramApiError("Telegram media download failed.", definitive=False) from None

    async def send_message(
        self, chat_id: str, text: str, *, message_thread_id: int | None = None
    ) -> int:
        if message_thread_id is not None and (
            type(message_thread_id) is not int or message_thread_id < 1
        ):
            raise ValueError("Telegram forum topic ID must be a positive integer.")
        payload: dict[str, Any] = {
            "chat_id": chat_id,
            "text": text[: TELEGRAM_SEND_CONTRACT["limits"]["text_chars"]],
        }
        if message_thread_id is not None:
            payload["message_thread_id"] = message_thread_id
        result = as_mapping(
            await self.call(
                "sendMessage",
                payload,
            )
        )
        if result is None or not isinstance(result.get("message_id"), int):
            raise TelegramApiError("Telegram returned an invalid send result.", definitive=False)
        return int(result["message_id"])


class TelegramStore:
    def __init__(self, runs: RunStore) -> None:
        self.runs = runs

    @staticmethod
    def hash_pairing_code(code: str) -> str:
        return hashlib.sha256(code.encode("utf-8")).hexdigest()

    def create_pairing(self, code: str, *, ttl: timedelta = timedelta(minutes=5)) -> str:
        now = datetime.now(UTC)
        expires = now + ttl
        with self.runs.connection() as connection:
            connection.execute("BEGIN IMMEDIATE")
            connection.execute(
                "DELETE FROM telegram_pairing_codes WHERE expires_at<=? OR consumed_at IS NOT NULL",
                (now.isoformat(),),
            )
            connection.execute(
                "INSERT INTO telegram_pairing_codes (code_hash,created_at,expires_at,consumed_at) VALUES (?,?,?,NULL)",
                (self.hash_pairing_code(code), now.isoformat(), expires.isoformat()),
            )
        return expires.isoformat()

    def save_bot(self, identity: TelegramIdentity) -> None:
        now = utc_now()
        with self.runs.connection() as connection:
            connection.execute(
                "INSERT INTO telegram_bots (account_id,username,created_at,updated_at) VALUES (?,?,?,?) ON CONFLICT(account_id) DO UPDATE SET username=excluded.username,updated_at=excluded.updated_at",
                (identity.account_id, identity.username, now, now),
            )

    def allowed_groups(self, account_id: str) -> list[str]:
        with self.runs.connection() as connection:
            rows = connection.execute(
                "SELECT group_id FROM telegram_allowed_groups WHERE account_id=? ORDER BY group_id",
                (account_id,),
            ).fetchall()
        return [str(row["group_id"]) for row in rows]

    def set_allowed_groups(self, account_id: str, group_ids: list[str]) -> list[str]:
        if len(group_ids) > 100 or any(
            not group_id.startswith("-")
            or not group_id[1:].isdigit()
            or not 2 <= len(group_id) <= 21
            for group_id in group_ids
        ):
            raise ValueError("Telegram group IDs must be bounded negative numeric IDs.")
        normalized = sorted(set(group_ids))
        now = utc_now()
        with self.runs.connection() as connection:
            connection.execute("BEGIN IMMEDIATE")
            connection.execute(
                "DELETE FROM telegram_allowed_groups WHERE account_id=?", (account_id,)
            )
            connection.executemany(
                "INSERT INTO telegram_allowed_groups (account_id,group_id,created_at) VALUES (?,?,?)",
                [(account_id, group_id, now) for group_id in normalized],
            )
        return normalized

    def is_authorized_private_update(
        self, identity: TelegramIdentity, update: Mapping[str, Any]
    ) -> bool:
        message = as_mapping(update.get("message"))
        user = as_mapping(message.get("from")) if message else None
        chat = as_mapping(message.get("chat")) if message else None
        user_id = user.get("id") if user else None
        if (
            type(user_id) is not int
            or not chat
            or chat.get("type") != "private"
            or chat.get("id") != user_id
        ):
            return False
        with self.runs.connection() as connection:
            return (
                connection.execute(
                    "SELECT 1 FROM channel_bindings WHERE channel='telegram' AND account_id=? AND external_identity=? AND authorized=1",
                    (identity.account_id, str(user_id)),
                ).fetchone()
                is not None
            )

    def revoke_users(self, account_id: str) -> int:
        """Remove authorization for every user paired to this bot account."""
        with self.runs.connection() as connection:
            connection.execute("BEGIN IMMEDIATE")
            connection.execute("DELETE FROM telegram_pairing_codes")
            revoked = connection.execute(
                "UPDATE channel_bindings SET authorized=0 WHERE channel='telegram' AND account_id=? AND authorized=1",
                (account_id,),
            ).rowcount
            pending = connection.execute(
                "SELECT execution_id FROM schedule_deliveries WHERE account_id=? AND state='pending' AND external_identity IN (SELECT external_identity FROM channel_bindings WHERE channel='telegram' AND account_id=? AND authorized=0)",
                (account_id, account_id),
            ).fetchall()
            connection.execute(
                "UPDATE schedule_deliveries SET state='revoked',updated_at=? WHERE account_id=? AND state='pending' AND external_identity IN (SELECT external_identity FROM channel_bindings WHERE channel='telegram' AND account_id=? AND authorized=0)",
                (utc_now(), account_id, account_id),
            )
            for row in pending:
                connection.execute(
                    "UPDATE schedule_executions SET delivery_evidence='revoked' WHERE id=?",
                    (row["execution_id"],),
                )
            return revoked

    def linked_users(self, account_id: str) -> list[str]:
        with self.runs.connection() as connection:
            rows = connection.execute(
                "SELECT external_identity FROM channel_bindings WHERE channel='telegram' AND account_id=? AND authorized=1 ORDER BY external_identity",
                (account_id,),
            ).fetchall()
        return [str(row["external_identity"]) for row in rows]

    def latest_account_id(self) -> str | None:
        with self.runs.connection() as connection:
            row = connection.execute(
                "SELECT account_id FROM telegram_bots ORDER BY updated_at DESC LIMIT 1"
            ).fetchone()
        return str(row["account_id"]) if row is not None else None

    def profile(self, account_id: str | None = None) -> dict[str, Any]:
        unknown_deliveries: list[sqlite3.Row]
        with self.runs.connection() as connection:
            if account_id is None:
                bot = connection.execute(
                    "SELECT * FROM telegram_bots ORDER BY updated_at DESC LIMIT 1"
                ).fetchone()
                bindings = connection.execute(
                    "SELECT count(*) FROM channel_bindings WHERE channel='telegram' AND authorized=1"
                ).fetchone()[0]
                updates = connection.execute("SELECT count(*) FROM telegram_updates").fetchone()[0]
                deliveries = connection.execute(
                    "SELECT delivery_state,count(*) AS amount FROM telegram_updates WHERE delivery_state IS NOT NULL GROUP BY delivery_state"
                ).fetchall()
                unknown_deliveries = []
                allowed_group_ids: list[str] = []
            else:
                bot = connection.execute(
                    "SELECT * FROM telegram_bots WHERE account_id=?", (account_id,)
                ).fetchone()
                bindings = connection.execute(
                    "SELECT count(*) FROM channel_bindings WHERE channel='telegram' AND account_id=? AND authorized=1",
                    (account_id,),
                ).fetchone()[0]
                updates = connection.execute(
                    "SELECT count(*) FROM telegram_updates WHERE account_id=?", (account_id,)
                ).fetchone()[0]
                deliveries = connection.execute(
                    "SELECT delivery_state,count(*) AS amount FROM telegram_updates WHERE account_id=? AND delivery_state IS NOT NULL GROUP BY delivery_state",
                    (account_id,),
                ).fetchall()
                unknown_deliveries = connection.execute(
                    "SELECT update_id,user_id,chat_id,topic_id,run_id,updated_at FROM telegram_updates WHERE account_id=? AND delivery_state='unknown' ORDER BY updated_at,update_id",
                    (account_id,),
                ).fetchall()
                allowed_group_ids = [
                    str(row["group_id"])
                    for row in connection.execute(
                        "SELECT group_id FROM telegram_allowed_groups WHERE account_id=? ORDER BY group_id",
                        (account_id,),
                    ).fetchall()
                ]
        return {
            "account_id": bot["account_id"] if bot else None,
            "username": bot["username"] if bot else None,
            "linked_users": int(bindings),
            "allowed_group_ids": allowed_group_ids,
            "processed_updates": int(updates),
            "deliveries": {str(row["delivery_state"]): int(row["amount"]) for row in deliveries},
            "unknown_deliveries": [
                {
                    "update_id": int(row["update_id"]),
                    "user_id": str(row["user_id"]) if row["user_id"] is not None else None,
                    "chat_id": str(row["chat_id"]) if row["chat_id"] is not None else None,
                    "topic_id": int(row["topic_id"]),
                    "run_id": str(row["run_id"]) if row["run_id"] is not None else None,
                    "updated_at": str(row["updated_at"]),
                }
                for row in unknown_deliveries
            ],
        }

    def reconcile_delivery(self, account_id: str, update_id: int, resolution: str) -> bool:
        if resolution not in {"delivered", "retry"}:
            raise ValueError("Invalid Telegram delivery reconciliation.")
        now = utc_now()
        state = "sent" if resolution == "delivered" else "pending"
        with self.runs.connection() as connection:
            connection.execute("BEGIN IMMEDIATE")
            row = connection.execute(
                "SELECT session_id,run_id,state FROM telegram_updates WHERE account_id=? AND update_id=? AND delivery_state='unknown'",
                (account_id, update_id),
            ).fetchone()
            changed = connection.execute(
                "UPDATE telegram_updates SET delivery_state=?,updated_at=? WHERE account_id=? AND update_id=? AND delivery_state='unknown'",
                (state, now, account_id, update_id),
            ).rowcount
            if changed != 1:
                return False
            connection.execute(
                "INSERT INTO telegram_delivery_reconciliations (id,account_id,update_id,resolution,resolved_at) VALUES (?,?,?,?,?)",
                (str(uuid4()), account_id, update_id, resolution, now),
            )
            if resolution == "delivered" and row is not None and row["session_id"] is not None:
                content: str | None = None
                if row["state"] == "vision_unavailable":
                    content = "I couldn't accept that image. Choose a vision-capable model and send a valid PNG or JPEG image."
                elif row["state"] == "image_invalid":
                    content = "I couldn't read that image. Send a valid PNG or JPEG image within the documented size and dimension limits."
                elif row["run_id"] is not None:
                    run = connection.execute(
                        "SELECT state FROM runs WHERE id=?", (row["run_id"],)
                    ).fetchone()
                    if run is not None and run["state"] != RunState.COMPLETED.value:
                        content = "X.A.A. could not complete this objective. Open the desktop app to review the saved run status."
                    else:
                        events = connection.execute(
                            "SELECT payload FROM run_events WHERE run_id=? AND event_type='model.message' ORDER BY sequence DESC",
                            (row["run_id"],),
                        ).fetchall()
                        for event in events:
                            payload = as_mapping(json.loads(event["payload"]))
                            message = (
                                as_mapping(payload.get("message")) if payload is not None else None
                            )
                            candidate = message.get("content") if message is not None else None
                            if isinstance(candidate, str) and candidate.strip():
                                content = candidate.strip()[:MAX_TEXT_CHARS]
                                break
                if content is None:
                    content = "X.A.A. could not complete this objective. Open the desktop app to review the saved run status."
                session_id = str(row["session_id"])
                sequence = connection.execute(
                    "SELECT COALESCE(MAX(sequence),0)+1 FROM messages WHERE session_id=?",
                    (session_id,),
                ).fetchone()[0]
                connection.execute(
                    "INSERT INTO messages (id,session_id,run_id,sequence,role,content,created_at) VALUES (?,?,?,?,'assistant',?,?)",
                    (str(uuid4()), session_id, row["run_id"], sequence, content, now),
                )
                connection.execute("UPDATE sessions SET updated_at=? WHERE id=?", (now, session_id))
        return True

    def current_offset(self, account_id: str, now: datetime | None = None) -> int | None:
        current = now or datetime.now(UTC)
        with self.runs.connection() as connection:
            row = connection.execute(
                "SELECT next_offset,last_update_at FROM telegram_offsets WHERE account_id=?",
                (account_id,),
            ).fetchone()
        if row is None:
            return None
        last_update = datetime.fromisoformat(str(row["last_update_at"]))
        if current - last_update > OFFSET_RESET_AFTER:
            # Telegram may randomize the next update_id after a week without updates.
            with self.runs.connection() as connection:
                connection.execute("DELETE FROM telegram_offsets WHERE account_id=?", (account_id,))
            return None
        return int(row["next_offset"])

    def has_update(self, account_id: str, update_id: object) -> bool:
        """Avoid re-fetching or re-transcribing media already journaled for this bot."""
        if isinstance(update_id, bool) or not isinstance(update_id, int) or update_id < 0:
            return False
        with self.runs.connection() as connection:
            return (
                connection.execute(
                    "SELECT 1 FROM telegram_updates WHERE account_id=? AND update_id=?",
                    (account_id, update_id),
                ).fetchone()
                is not None
            )

    def process_update(
        self,
        identity: TelegramIdentity,
        update: Mapping[str, Any],
        *,
        model: str | None,
        image_bytes: bytes | None = None,
        image_media_type: str | None = None,
        image_rejection: str | None = None,
        document_bytes: bytes | None = None,
        document_media_type: str | None = None,
        document_filename: str | None = None,
        document_text: str | None = None,
    ) -> dict[str, Any]:
        document_values = (document_bytes, document_media_type, document_text)
        if any(value is not None for value in document_values) and not all(
            value is not None for value in document_values
        ):
            raise ValueError(
                "Telegram document bytes, media type, and extracted text are required together."
            )
        if document_bytes is not None and (
            image_bytes is not None
            or document_media_type not in TELEGRAM_DOCUMENT_MEDIA_TYPES
            or not document_bytes
            or len(document_bytes) > MAX_TELEGRAM_DOCUMENT_BYTES
            or not document_text
        ):
            raise ValueError("Telegram document failed media, extraction, or size validation.")
        update_id = update.get("update_id")
        if isinstance(update_id, bool) or not isinstance(update_id, int) or update_id < 0:
            return {"state": "invalid", "run_id": None}
        now = utc_now()
        message = as_mapping(update.get("message"))
        user = as_mapping(message.get("from")) if message is not None else None
        chat = as_mapping(message.get("chat")) if message is not None else None
        user_id = user.get("id") if isinstance(user, dict) else None
        chat_id = chat.get("id") if isinstance(chat, dict) else None
        text = message.get("text") if isinstance(message, dict) else None
        private = (
            isinstance(user_id, int)
            and not isinstance(user_id, bool)
            and isinstance(chat_id, int)
            and not isinstance(chat_id, bool)
            and chat_id == user_id
            and chat is not None
            and chat.get("type") == "private"
        )
        user_key = str(user_id) if private else None
        chat_key = str(chat_id) if private else None
        chat_type = chat.get("type") if isinstance(chat, dict) else None
        thread_value = message.get("message_thread_id") if isinstance(message, dict) else None
        topic_id = thread_value if type(thread_value) is int and thread_value > 0 else 0
        group_candidate = (
            user is not None
            and user.get("is_bot") is not True
            and type(user_id) is int
            and user_id > 0
            and type(chat_id) is int
            and chat_id < 0
            and chat_type in {"group", "supergroup"}
        )
        group_media_fields = (
            "photo",
            "video",
            "animation",
            "audio",
            "voice",
            "video_note",
            "document",
            "sticker",
        )
        group_has_media = isinstance(message, dict) and any(
            message.get(field) is not None for field in group_media_fields
        )
        group = bool(
            group_candidate
            and (thread_value is None or topic_id > 0)
            and not group_has_media
            and isinstance(text, str)
        )
        topic_key = topic_id if group else 0
        if group:
            user_key = str(user_id)
            chat_key = str(chat_id)
        run_id: str | None = None
        state = "ignored"
        session_id: str | None = None
        delivery_state: str | None = None
        caption = message.get("caption") if isinstance(message, dict) else None
        content = (
            text.strip()
            if isinstance(text, str) and (private or group)
            else caption.strip()
            if private and isinstance(caption, str)
            else ""
        )
        if image_bytes is not None and not content:
            content = "Describe the attached image."
        if document_bytes is not None and not content:
            content = (
                "Transcribe and respond to the attached audio."
                if document_media_type in {"audio/wav", "audio/ogg", "audio/mpeg"}
                else "Summarize the attached document."
            )
        with self.runs.connection() as connection:
            connection.execute("BEGIN IMMEDIATE")
            inserted = connection.execute(
                "INSERT OR IGNORE INTO telegram_updates (account_id,update_id,user_id,chat_id,topic_id,session_id,run_id,state,delivery_state,delivery_message_id,received_at,updated_at) VALUES (?,?,?,?,?,NULL,NULL,'processing',NULL,NULL,?,?)",
                (identity.account_id, update_id, user_key, chat_key, topic_key, now, now),
            ).rowcount
            if inserted == 0:
                previous = connection.execute(
                    "SELECT state,run_id FROM telegram_updates WHERE account_id=? AND update_id=?",
                    (identity.account_id, update_id),
                ).fetchone()
                connection.execute(
                    "INSERT INTO telegram_offsets (account_id,next_offset,last_update_at) VALUES (?,?,?) ON CONFLICT(account_id) DO UPDATE SET next_offset=max(next_offset,excluded.next_offset),last_update_at=excluded.last_update_at",
                    (identity.account_id, update_id + 1, now),
                )
                return {"state": previous["state"], "run_id": previous["run_id"], "duplicate": True}

            if private and (
                content
                or image_bytes is not None
                or image_rejection is not None
                or document_bytes is not None
            ):
                bot_suffix = f"@{identity.username.casefold()}" if identity.username else ""
                is_help = content.casefold() in {
                    "/start",
                    "/help",
                    f"/start{bot_suffix}" if bot_suffix else "/start",
                    f"/help{bot_suffix}" if bot_suffix else "/help",
                }
                pair_match = PAIR_COMMAND.fullmatch(content)
                if is_help:
                    existing_binding = connection.execute(
                        "SELECT session_id FROM channel_bindings WHERE channel='telegram' AND account_id=? AND external_identity=? AND authorized=1",
                        (identity.account_id, user_key),
                    ).fetchone()
                    if existing_binding is not None:
                        session_id = str(existing_binding["session_id"])
                    state = "help"
                    delivery_state = "pending"
                elif pair_match is not None:
                    code_hash = self.hash_pairing_code(pair_match.group(1))
                    pairing = connection.execute(
                        "SELECT code_hash FROM telegram_pairing_codes WHERE code_hash=? AND expires_at>? AND consumed_at IS NULL",
                        (code_hash, now),
                    ).fetchone()
                    if pairing is not None:
                        connection.execute(
                            "UPDATE telegram_pairing_codes SET consumed_at=? WHERE code_hash=? AND consumed_at IS NULL",
                            (now, code_hash),
                        )
                        binding = connection.execute(
                            "SELECT id,session_id FROM channel_bindings WHERE channel='telegram' AND account_id=? AND external_identity=?",
                            (identity.account_id, user_key),
                        ).fetchone()
                        if binding is None:
                            session_id = str(__import__("uuid").uuid4())
                            connection.execute(
                                "INSERT INTO sessions (id,channel,account_id,title,created_at,updated_at) VALUES (?,?,?,?,?,?)",
                                (
                                    session_id,
                                    "telegram",
                                    identity.account_id,
                                    f"Telegram user {user_key}",
                                    now,
                                    now,
                                ),
                            )
                            connection.execute(
                                "INSERT INTO channel_bindings (id,channel,account_id,external_identity,session_id,identity_link_id,authorized,created_at) VALUES (?,?,?,?,?,NULL,1,?)",
                                (
                                    str(__import__("uuid").uuid4()),
                                    "telegram",
                                    identity.account_id,
                                    user_key,
                                    session_id,
                                    now,
                                ),
                            )
                        else:
                            session_id = str(binding["session_id"])
                            connection.execute(
                                "UPDATE channel_bindings SET authorized=1 WHERE id=?",
                                (binding["id"],),
                            )
                        state = "paired"
                    else:
                        state = "pairing_rejected"
                elif content.startswith("/"):
                    state = "help"
                    delivery_state = "pending"
                elif user_key is not None:
                    binding = connection.execute(
                        "SELECT session_id FROM channel_bindings WHERE channel='telegram' AND account_id=? AND external_identity=? AND authorized=1",
                        (identity.account_id, user_key),
                    ).fetchone()
                    if binding is not None:
                        session_id = str(binding["session_id"])
                        if image_rejection is not None:
                            if image_rejection not in {"vision_unavailable", "image_invalid"}:
                                raise ValueError("Unsupported Telegram image rejection reason.")
                            state = image_rejection
                            delivery_state = "pending"
                        elif model is None:
                            state = "model_unavailable"
                        elif len(content) > MAX_TEXT_CHARS:
                            state = "message_too_long"
                        else:
                            run_id = str(uuid4())
                            message_id = str(uuid4())
                            sequence = connection.execute(
                                "SELECT COALESCE(MAX(sequence),0)+1 FROM messages WHERE session_id=?",
                                (session_id,),
                            ).fetchone()[0]
                            connection.execute(
                                "INSERT INTO runs (id,objective,acceptance_criteria,workspace,mode,model,state,created_at,updated_at,revision,lease_owner,lease_expires_at) VALUES (?,?,?,?,?,?,?,?,?,0,NULL,NULL)",
                                (
                                    run_id,
                                    content,
                                    "[]",
                                    None,
                                    "observe",
                                    model,
                                    RunState.QUEUED.value,
                                    now,
                                    now,
                                ),
                            )
                            connection.execute(
                                "INSERT INTO messages (id,session_id,run_id,sequence,role,content,created_at) VALUES (?,?,?,?,?,?,?)",
                                (message_id, session_id, run_id, sequence, "user", content, now),
                            )
                            RunStore.record_event(
                                connection,
                                run_id,
                                "run.queued",
                                {
                                    "state": RunState.QUEUED.value,
                                    "channel": "telegram",
                                    "telegram_update_id": update_id,
                                    "memory_scope": f"channel-session:{session_id}",
                                },
                            )
                            connection.execute(
                                "INSERT INTO run_limits VALUES (?,?,?)", (run_id, 8, 900)
                            )
                            connection.execute("INSERT INTO run_checks VALUES (?, '[]')", (run_id,))
                            if image_bytes is not None:
                                if (
                                    image_media_type not in {"image/png", "image/jpeg"}
                                    or not image_bytes
                                    or len(image_bytes) > MAX_TELEGRAM_IMAGE_BYTES
                                    or not image_bytes.startswith(
                                        b"\x89PNG\r\n\x1a\n"
                                        if image_media_type == "image/png"
                                        else b"\xff\xd8\xff"
                                    )
                                ):
                                    raise ValueError(
                                        "Telegram image failed media or size validation."
                                    )
                                artifact_id = str(uuid4())
                                extension = "png" if image_media_type == "image/png" else "jpg"
                                artifact_name = f"{uuid4().hex}.{extension}"
                                artifact_dir = self.runs.path.parent / "artifacts"
                                artifact_dir.mkdir(parents=True, exist_ok=True)
                                with (artifact_dir / artifact_name).open("xb") as artifact_file:
                                    artifact_file.write(image_bytes)
                                connection.execute(
                                    "INSERT INTO artifacts (id,run_id,task_id,media_type,storage_key,size_bytes,sha256,provenance,created_at,original_filename) VALUES (?, ?, NULL, ?, ?, ?, ?, 'user.input_image', ?, NULL)",
                                    (
                                        artifact_id,
                                        run_id,
                                        image_media_type,
                                        artifact_name,
                                        len(image_bytes),
                                        hashlib.sha256(image_bytes).hexdigest(),
                                        now,
                                    ),
                                )
                                RunStore.record_event(
                                    connection,
                                    run_id,
                                    "run.image_attached",
                                    {"artifact_id": artifact_id, "media_type": image_media_type},
                                )
                            if document_bytes is not None:
                                assert document_media_type is not None
                                assert document_text is not None
                                self.runs.insert_document_artifacts(
                                    connection,
                                    run_id,
                                    document_bytes,
                                    document_media_type,
                                    document_text,
                                    document_filename,
                                )
                            connection.execute(
                                "UPDATE sessions SET updated_at=? WHERE id=?", (now, session_id)
                            )
                            state = "queued"
                            delivery_state = "pending"
            elif group and content and not content.startswith("/"):
                authorized_sender = connection.execute(
                    "SELECT 1 FROM channel_bindings WHERE channel='telegram' AND account_id=? AND external_identity=? AND authorized=1",
                    (identity.account_id, user_key),
                ).fetchone()
                allowed_group = connection.execute(
                    "SELECT 1 FROM telegram_allowed_groups WHERE account_id=? AND group_id=?",
                    (identity.account_id, chat_key),
                ).fetchone()
                if authorized_sender is not None and allowed_group is not None:
                    group_session = connection.execute(
                        "SELECT session_id FROM telegram_group_sessions WHERE account_id=? AND group_id=? AND topic_id=?",
                        (identity.account_id, chat_key, topic_key),
                    ).fetchone()
                    if group_session is None:
                        session_id = str(uuid4())
                        connection.execute(
                            "INSERT INTO sessions (id,channel,account_id,title,created_at,updated_at) VALUES (?,?,?,?,?,?)",
                            (
                                session_id,
                                "telegram",
                                identity.account_id,
                                f"Telegram group {chat_key}"
                                + (f" topic {topic_key}" if topic_key else ""),
                                now,
                                now,
                            ),
                        )
                        connection.execute(
                            "INSERT INTO telegram_group_sessions (account_id,group_id,topic_id,session_id,created_at) VALUES (?,?,?,?,?)",
                            (identity.account_id, chat_key, topic_key, session_id, now),
                        )
                    else:
                        session_id = str(group_session["session_id"])
                    if model is None:
                        state = "model_unavailable"
                    elif len(content) > MAX_TEXT_CHARS:
                        state = "message_too_long"
                    else:
                        run_id = str(uuid4())
                        message_id = str(uuid4())
                        sequence = connection.execute(
                            "SELECT COALESCE(MAX(sequence),0)+1 FROM messages WHERE session_id=?",
                            (session_id,),
                        ).fetchone()[0]
                        connection.execute(
                            "INSERT INTO runs (id,objective,acceptance_criteria,workspace,mode,model,state,created_at,updated_at,revision,lease_owner,lease_expires_at) VALUES (?,?,?,?,?,?,?,?,?,0,NULL,NULL)",
                            (
                                run_id,
                                content,
                                "[]",
                                None,
                                "observe",
                                model,
                                RunState.QUEUED.value,
                                now,
                                now,
                            ),
                        )
                        connection.execute(
                            "INSERT INTO messages (id,session_id,run_id,sequence,role,content,created_at) VALUES (?,?,?,?,?,?,?)",
                            (message_id, session_id, run_id, sequence, "user", content, now),
                        )
                        RunStore.record_event(
                            connection,
                            run_id,
                            "run.queued",
                            {
                                "state": RunState.QUEUED.value,
                                "channel": "telegram",
                                "telegram_update_id": update_id,
                                "memory_scope": f"channel-session:{session_id}",
                            },
                        )
                        connection.execute(
                            "INSERT INTO run_limits VALUES (?,?,?)", (run_id, 8, 900)
                        )
                        connection.execute("INSERT INTO run_checks VALUES (?, '[]')", (run_id,))
                        connection.execute(
                            "UPDATE sessions SET updated_at=? WHERE id=?", (now, session_id)
                        )
                        state = "queued"
                        delivery_state = "pending"
            connection.execute(
                "UPDATE telegram_updates SET session_id=?,run_id=?,state=?,delivery_state=?,updated_at=? WHERE account_id=? AND update_id=?",
                (session_id, run_id, state, delivery_state, now, identity.account_id, update_id),
            )
            connection.execute(
                "INSERT INTO telegram_offsets (account_id,next_offset,last_update_at) VALUES (?,?,?) ON CONFLICT(account_id) DO UPDATE SET next_offset=max(next_offset,excluded.next_offset),last_update_at=excluded.last_update_at",
                (identity.account_id, update_id + 1, now),
            )
        return {"state": state, "run_id": run_id, "duplicate": False}

    def claim_delivery(self, account_id: str) -> dict[str, Any] | None:
        with self.runs.connection() as connection:
            connection.execute("BEGIN IMMEDIATE")
            connection.execute(
                "UPDATE telegram_updates SET delivery_state='failed',updated_at=? "
                "WHERE account_id=? AND delivery_state='pending' AND chat_id<>user_id "
                "AND (NOT EXISTS (SELECT 1 FROM channel_bindings b WHERE b.channel='telegram' "
                "AND b.account_id=telegram_updates.account_id "
                "AND b.external_identity=telegram_updates.user_id AND b.authorized=1) "
                "OR NOT EXISTS (SELECT 1 FROM telegram_allowed_groups g "
                "WHERE g.account_id=telegram_updates.account_id "
                "AND g.group_id=telegram_updates.chat_id))",
                (utc_now(), account_id),
            )
            row = connection.execute(
                "SELECT u.update_id,u.chat_id,u.topic_id,u.run_id,u.state,r.state AS run_state FROM telegram_updates u LEFT JOIN runs r ON r.id=u.run_id WHERE u.account_id=? AND u.delivery_state='pending' AND (u.state IN ('vision_unavailable','image_invalid','help') OR r.state IN (?,?,?,?)) ORDER BY u.update_id LIMIT 1",
                (
                    account_id,
                    RunState.COMPLETED.value,
                    RunState.FAILED.value,
                    RunState.BLOCKED.value,
                    RunState.CANCELLED.value,
                ),
            ).fetchone()
            if row is None:
                return None
            if str(row["state"]) == "vision_unavailable":
                text = "I couldn't accept that image. Choose a vision-capable model and send a valid PNG or JPEG image."
            elif str(row["state"]) == "image_invalid":
                text = "I couldn't read that image. Send a valid PNG or JPEG image within the documented size and dimension limits."
            elif str(row["state"]) == "help":
                text = (
                    "X.A.A. can accept text objectives in private chats after pairing, and in "
                    "owner-approved groups when your account is paired. To pair, open Messaging "
                    "channels → Telegram in the desktop app, generate a one-time code, then send "
                    "`/pair CODE` here within five minutes. Group messages are text-only; forum "
                    "topic replies stay in their original topic. Use the desktop app to review "
                    "runs and permissions."
                )
            else:
                events = connection.execute(
                    "SELECT payload FROM run_events WHERE run_id=? AND event_type='model.message' ORDER BY sequence DESC",
                    (row["run_id"],),
                ).fetchall()
                text = None
                for event in events:
                    payload = json.loads(event["payload"])
                    payload_mapping = as_mapping(payload)
                    message = (
                        as_mapping(payload_mapping.get("message")) if payload_mapping else None
                    )
                    candidate = message.get("content") if message is not None else None
                    if isinstance(candidate, str) and candidate.strip():
                        text = candidate.strip()
                        break
                if str(row["run_state"]) != RunState.COMPLETED.value:
                    text = "X.A.A. could not complete this objective. Open the desktop app to review the saved run status."
            if text is None:
                connection.execute(
                    "UPDATE telegram_updates SET delivery_state='failed',updated_at=? WHERE account_id=? AND update_id=? AND delivery_state='pending'",
                    (utc_now(), account_id, row["update_id"]),
                )
                return None
            changed = connection.execute(
                "UPDATE telegram_updates SET delivery_state='sending',updated_at=? WHERE account_id=? AND update_id=? AND delivery_state='pending'",
                (utc_now(), account_id, row["update_id"]),
            ).rowcount
            if changed != 1:
                return None
            return {
                "update_id": int(row["update_id"]),
                "chat_id": str(row["chat_id"]),
                "topic_id": int(row["topic_id"]),
                "run_id": str(row["run_id"]) if row["run_id"] is not None else None,
                "text": text[:MAX_TEXT_CHARS],
            }

    def finish_delivery(
        self,
        account_id: str,
        update_id: int,
        *,
        state: str,
        message_id: int | None = None,
        text: str | None = None,
    ) -> None:
        if state not in {"sent", "failed", "unknown"}:
            raise ValueError("Invalid Telegram delivery state.")
        with self.runs.connection() as connection:
            connection.execute("BEGIN IMMEDIATE")
            row = connection.execute(
                "SELECT session_id,run_id FROM telegram_updates WHERE account_id=? AND update_id=? AND delivery_state='sending'",
                (account_id, update_id),
            ).fetchone()
            changed = connection.execute(
                "UPDATE telegram_updates SET delivery_state=?,delivery_message_id=?,updated_at=? WHERE account_id=? AND update_id=? AND delivery_state='sending'",
                (state, message_id, utc_now(), account_id, update_id),
            ).rowcount
            if (
                changed == 1
                and state == "sent"
                and row is not None
                and row["session_id"] is not None
                and text
            ):
                session_id = str(row["session_id"])
                sequence = connection.execute(
                    "SELECT COALESCE(MAX(sequence),0)+1 FROM messages WHERE session_id=?",
                    (session_id,),
                ).fetchone()[0]
                connection.execute(
                    "INSERT INTO messages (id,session_id,run_id,sequence,role,content,created_at) VALUES (?,?,?,?,?,?,?)",
                    (
                        str(uuid4()),
                        session_id,
                        row["run_id"],
                        sequence,
                        "assistant",
                        text,
                        utc_now(),
                    ),
                )
                connection.execute(
                    "UPDATE sessions SET updated_at=? WHERE id=?", (utc_now(), session_id)
                )

    def claim_schedule_delivery(
        self, account_id: str, *, now: datetime | None = None
    ) -> dict[str, Any] | None:
        current = now or datetime.now(UTC)
        if current.tzinfo is None:
            raise ValueError("Delivery clock must be timezone-aware.")
        current = current.astimezone(UTC)
        with self.runs.connection() as connection:
            connection.execute("BEGIN IMMEDIATE")
            terminal = connection.execute(
                "SELECT d.execution_id,d.result_external_identity,d.result_chat_id,d.failure_external_identity,d.failure_chat_id,d.external_identity,d.chat_id,r.state FROM schedule_deliveries d JOIN schedule_executions e ON e.id=d.execution_id JOIN runs r ON r.id=e.run_id WHERE d.account_id=? AND d.state='pending' AND r.state IN (?,?,?,?)",
                (
                    account_id,
                    RunState.COMPLETED.value,
                    RunState.FAILED.value,
                    RunState.BLOCKED.value,
                    RunState.CANCELLED.value,
                ),
            ).fetchall()
            for candidate in terminal:
                completed = str(candidate["state"]) == RunState.COMPLETED.value
                if completed and candidate["result_external_identity"] is None:
                    connection.execute(
                        "UPDATE schedule_deliveries SET state='sent',updated_at=? WHERE execution_id=? AND state='pending'",
                        (utc_now(), candidate["execution_id"]),
                    )
                    connection.execute(
                        "UPDATE schedule_executions SET delivery_evidence='not_required' WHERE id=?",
                        (candidate["execution_id"],),
                    )
                    continue
                target_identity = (
                    candidate["result_external_identity"]
                    if completed or candidate["failure_external_identity"] is None
                    else candidate["failure_external_identity"]
                )
                target_chat = (
                    candidate["result_chat_id"]
                    if completed or candidate["failure_chat_id"] is None
                    else candidate["failure_chat_id"]
                )
                if target_identity is not None and target_chat is not None:
                    connection.execute(
                        "UPDATE schedule_deliveries SET external_identity=?,chat_id=? WHERE execution_id=? AND state='pending'",
                        (target_identity, target_chat, candidate["execution_id"]),
                    )
            revoked = connection.execute(
                "SELECT execution_id FROM schedule_deliveries d WHERE account_id=? AND state='pending' AND NOT EXISTS (SELECT 1 FROM channel_bindings b WHERE b.channel='telegram' AND b.account_id=d.account_id AND b.external_identity=d.external_identity AND b.authorized=1)",
                (account_id,),
            ).fetchall()
            for row in revoked:
                connection.execute(
                    "UPDATE schedule_deliveries SET state='revoked',updated_at=? WHERE execution_id=? AND state='pending'",
                    (utc_now(), row["execution_id"]),
                )
                connection.execute(
                    "UPDATE schedule_executions SET delivery_evidence='revoked' WHERE id=?",
                    (row["execution_id"],),
                )
            rows = connection.execute(
                "SELECT d.execution_id,d.chat_id,e.run_id,r.state,s.quiet_hours,s.timezone FROM schedule_deliveries d JOIN schedule_executions e ON e.id=d.execution_id JOIN runs r ON r.id=e.run_id JOIN schedules s ON s.id=e.schedule_id WHERE d.account_id=? AND d.state='pending' AND COALESCE(d.next_attempt_at,'')<=? AND r.state IN (?,?,?,?) AND EXISTS (SELECT 1 FROM channel_bindings b WHERE b.channel='telegram' AND b.account_id=d.account_id AND b.external_identity=d.external_identity AND b.authorized=1) ORDER BY d.created_at",
                (
                    account_id,
                    current.isoformat(),
                    RunState.COMPLETED.value,
                    RunState.FAILED.value,
                    RunState.BLOCKED.value,
                    RunState.CANCELLED.value,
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
            if str(row["state"]) == RunState.COMPLETED.value:
                events = connection.execute(
                    "SELECT payload FROM run_events WHERE run_id=? AND event_type='model.message' ORDER BY sequence DESC",
                    (row["run_id"],),
                ).fetchall()
                for event in events:
                    payload = as_mapping(json.loads(event["payload"]))
                    message = as_mapping(payload.get("message")) if payload else None
                    candidate = message.get("content") if message else None
                    if isinstance(candidate, str) and candidate.strip():
                        text = candidate.strip()
                        break
                if text is None:
                    connection.execute(
                        "UPDATE schedule_deliveries SET state='failed',delivery_error=?,updated_at=? WHERE execution_id=? AND state='pending'",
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
                text = "X.A.A. could not complete this scheduled objective. Open the desktop app to review the saved run status."
            changed = connection.execute(
                "UPDATE schedule_deliveries SET state='sending',attempt_count=attempt_count+1,next_attempt_at=NULL,updated_at=? WHERE execution_id=? AND state='pending'",
                (current.isoformat(), row["execution_id"]),
            ).rowcount
            if changed != 1:
                return None
            connection.execute(
                "UPDATE schedule_executions SET delivery_evidence='sending' WHERE id=?",
                (row["execution_id"],),
            )
            return {
                "execution_id": str(row["execution_id"]),
                "chat_id": str(row["chat_id"]),
                "text": text[:MAX_TEXT_CHARS],
            }

    def finish_schedule_delivery(
        self,
        execution_id: str,
        *,
        state: str,
        message_id: int | None = None,
        retry_after_seconds: int | None = None,
        delivery_error: str | None = None,
        delivery_verified: bool | None = None,
        now: datetime | None = None,
    ) -> None:
        if state not in {"sent", "failed", "unknown"}:
            raise ValueError("Invalid Telegram schedule delivery state.")
        if (
            retry_after_seconds is not None
            and not 1 <= retry_after_seconds <= MAX_TELEGRAM_RETRY_AFTER_SECONDS
        ):
            raise ValueError("Telegram retry delay is outside the bounded policy.")
        with self.runs.connection() as connection:
            connection.execute("BEGIN IMMEDIATE")
            current = connection.execute(
                "SELECT attempt_count FROM schedule_deliveries WHERE execution_id=? AND state='sending'",
                (execution_id,),
            ).fetchone()
            if current is None:
                return
            if (
                state == "failed"
                and retry_after_seconds is not None
                and current["attempt_count"] < MAX_SCHEDULE_DELIVERY_ATTEMPTS
            ):
                current_time = now or datetime.now(UTC)
                if current_time.tzinfo is None:
                    raise ValueError("Delivery clock must be timezone-aware.")
                retry_at = current_time.astimezone(UTC) + timedelta(seconds=retry_after_seconds)
                connection.execute(
                    "UPDATE schedule_deliveries SET state='pending',next_attempt_at=?,updated_at=? WHERE execution_id=? AND state='sending'",
                    (retry_at.isoformat(), utc_now(), execution_id),
                )
                connection.execute(
                    "UPDATE schedule_executions SET delivery_evidence='retrying' WHERE id=?",
                    (execution_id,),
                )
                return
            changed = connection.execute(
                "UPDATE schedule_deliveries SET state=?,message_id=?,delivery_error=?,delivery_verified=?,next_attempt_at=NULL,updated_at=? WHERE execution_id=? AND state='sending'",
                (
                    state,
                    message_id,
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

    def reconcile_abandoned_sends(self) -> int:
        """Fence requests interrupted after send intent; never replay an ambiguous send."""
        with self.runs.connection() as connection:
            changed = connection.execute(
                "UPDATE telegram_updates SET delivery_state='unknown',updated_at=? WHERE delivery_state='sending'",
                (utc_now(),),
            ).rowcount
            executions = connection.execute(
                "SELECT execution_id FROM schedule_deliveries WHERE state='sending'"
            ).fetchall()
            connection.execute(
                "UPDATE schedule_deliveries SET state='unknown',delivery_error='Telegram delivery outcome is unknown after process interruption.',updated_at=? WHERE state='sending'",
                (utc_now(),),
            )
            for row in executions:
                connection.execute(
                    "UPDATE schedule_executions SET delivery_evidence='unknown' WHERE id=?",
                    (row["execution_id"],),
                )
            return changed + len(executions)


class TelegramService:
    """Poll authorized private chats and submit Observe runs to the shared supervisor."""

    def __init__(
        self,
        runs: RunStore,
        credentials: CredentialStore,
        submit: Callable[[str], None],
        *,
        api_factory: Callable[[str], TelegramBotApi] = TelegramBotApi,
        model_catalog: Callable[[], Awaitable[list[Any]]] | None = None,
        audio_transcriber: Callable[[bytes], Awaitable[str]] | None = None,
        ogg_transcriber: Callable[[bytes], Awaitable[str]] | None = None,
        mp3_transcriber: Callable[[bytes], Awaitable[str]] | None = None,
    ) -> None:
        self.runs = runs
        self.store = TelegramStore(runs)
        self.credentials = credentials
        self.submit = submit
        self.api_factory = api_factory
        self.model_catalog = model_catalog
        if audio_transcriber is None and os.name == "nt":
            from xaa.runtime.windows_speech import transcribe_windows_wav

            audio_transcriber = transcribe_windows_wav
        if ogg_transcriber is None and os.name == "nt":
            from xaa.runtime.windows_speech import transcribe_windows_ogg_opus

            ogg_transcriber = transcribe_windows_ogg_opus
        if mp3_transcriber is None and os.name == "nt":
            from xaa.runtime.windows_speech import transcribe_windows_mp3

            mp3_transcriber = transcribe_windows_mp3
        self.audio_transcriber = audio_transcriber
        self.ogg_transcriber = ogg_transcriber
        self.mp3_transcriber = mp3_transcriber
        self.task: asyncio.Task[None] | None = None

    def start(self) -> None:
        if self.task is None:
            self.task = asyncio.create_task(self.run(), name="telegram-channel")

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
            except (TelegramApiError, sqlite3.Error, OSError, RuntimeError, ValueError) as exc:
                logger.error("Telegram adapter cycle failed (%s)", type(exc).__name__)
            await asyncio.sleep(2)

    async def cycle(self) -> None:
        """Process one poll and delivery pass; injectable for deterministic acceptance."""
        token = self.credentials.get("telegram-bot")
        if not token:
            return
        self.store.reconcile_abandoned_sends()
        async with self.api_factory(token) as api:
            identity = await api.get_me()
            self.store.save_bot(identity)
            offset = self.store.current_offset(identity.account_id)
            for update in await api.get_updates(offset):
                with self.runs.connection() as connection:
                    selected = connection.execute(
                        "SELECT selected_model FROM provider_profiles WHERE id='lm-studio'"
                    ).fetchone()
                selected_model = str(selected[0]) if selected and selected[0] else None
                if self.store.has_update(identity.account_id, update.get("update_id")):
                    self.store.process_update(identity, update, model=selected_model)
                    continue
                image_bytes: bytes | None = None
                image_media_type: str | None = None
                image_rejection: str | None = None
                document_bytes: bytes | None = None
                document_media_type: str | None = None
                document_filename: str | None = None
                document_text: str | None = None
                message = as_mapping(update.get("message"))
                photos = message.get("photo") if message else None
                if (
                    isinstance(photos, list)
                    and photos
                    and self.store.is_authorized_private_update(identity, update)
                ):
                    vision_ready = False
                    if selected_model is not None and self.model_catalog is not None:
                        try:
                            models = await self.model_catalog()
                            vision_ready = any(
                                getattr(item, "id", None) == selected_model
                                and getattr(getattr(item, "capabilities", None), "vision", False)
                                for item in models
                            )
                        except (RuntimeError, ValueError, OSError):
                            vision_ready = False
                    if not vision_ready:
                        image_rejection = "vision_unavailable"
                    else:
                        raw_photos = cast(list[object], photos)
                        photo_entries = [as_mapping(item) for item in raw_photos]
                        photo_entries = [entry for entry in photo_entries if entry is not None]

                        def photo_area(item: Mapping[str, Any]) -> int:
                            width, height = item.get("width"), item.get("height")
                            return (
                                width * height
                                if type(width) is int
                                and type(height) is int
                                and width > 0
                                and height > 0
                                else 0
                            )

                        best = max(
                            photo_entries,
                            key=photo_area,
                            default=None,
                        )
                        file_id = best.get("file_id") if best else None
                        file_size = best.get("file_size") if best else None
                        if isinstance(file_id, str) and (
                            file_size is None
                            or (type(file_size) is int and file_size <= MAX_TELEGRAM_IMAGE_BYTES)
                        ):
                            path = await api.get_file(file_id)
                            raw_image = await api.download_file(path)
                            from xaa.runtime.image_input import decode_run_image_data_url

                            try:
                                image_bytes, image_media_type, _, _ = decode_run_image_data_url(
                                    "data:image/jpeg;base64,"
                                    + base64.b64encode(raw_image).decode("ascii")
                                )
                            except ValueError:
                                image_rejection = "image_invalid"
                                image_bytes = None
                                image_media_type = None
                        else:
                            image_rejection = "image_invalid"
                document = as_mapping(message.get("document")) if message else None
                voice = as_mapping(message.get("voice")) if message else None
                audio = as_mapping(message.get("audio")) if message else None
                is_voice = document is None and voice is not None
                is_audio = document is None and voice is None and audio is not None
                media_input = voice if is_voice else audio if is_audio else document
                if (
                    image_bytes is None
                    and media_input is not None
                    and selected_model is not None
                    and self.store.is_authorized_private_update(identity, update)
                ):
                    media_type = "audio/ogg" if is_voice else media_input.get("mime_type")
                    if isinstance(media_type, str):
                        media_type = media_type.lower()
                        if media_type == "audio/mp3":
                            media_type = "audio/mpeg"
                    file_id = media_input.get("file_id")
                    file_size = media_input.get("file_size")
                    transcriber = (
                        self.ogg_transcriber
                        if is_voice
                        else self.audio_transcriber
                        if media_type == "audio/wav"
                        else self.mp3_transcriber
                        if media_type == "audio/mpeg"
                        else None
                    )
                    if (
                        isinstance(media_type, str)
                        and media_type.lower() in TELEGRAM_DOCUMENT_MEDIA_TYPES
                        and (
                            media_type.lower() not in {"audio/wav", "audio/ogg", "audio/mpeg"}
                            or transcriber
                        )
                        and (not is_voice or media_type.lower() == "audio/ogg")
                        and isinstance(file_id, str)
                        and (
                            file_size is None
                            or (type(file_size) is int and file_size <= MAX_TELEGRAM_DOCUMENT_BYTES)
                        )
                    ):
                        path = await api.get_file(file_id)
                        raw_document = await api.download_file(
                            path, max_bytes=MAX_TELEGRAM_DOCUMENT_BYTES
                        )
                        try:
                            if media_type.lower() in {"audio/wav", "audio/ogg", "audio/mpeg"}:
                                from xaa.runtime.local_transcription import (
                                    MAX_TRANSCRIPT_BYTES,
                                )

                                if media_type.lower() == "audio/wav":
                                    from xaa.runtime.local_transcription import validate_wav

                                    validate_wav(raw_document)
                                assert transcriber is not None
                                document_text = await transcriber(raw_document)
                                if (
                                    not document_text.strip()
                                    or len(document_text) > MAX_TRANSCRIPT_BYTES
                                ):
                                    raise ValueError("Telegram WAV transcript failed validation.")
                            else:
                                document_text = extract_document_text(
                                    raw_document, media_type.lower()
                                )
                        except (ValueError, OSError):
                            document_text = None
                        else:
                            document_bytes = raw_document
                            document_media_type = media_type.lower()
                            filename = (
                                "voice-note.ogg" if is_voice else media_input.get("file_name")
                            )
                            document_filename = filename if isinstance(filename, str) else None
                result = self.store.process_update(
                    identity,
                    update,
                    model=selected_model,
                    image_bytes=image_bytes,
                    image_media_type=image_media_type,
                    image_rejection=image_rejection,
                    document_bytes=document_bytes,
                    document_media_type=document_media_type,
                    document_filename=document_filename,
                    document_text=document_text,
                )
                if result["run_id"]:
                    self.submit(str(result["run_id"]))
            while (delivery := self.store.claim_delivery(identity.account_id)) is not None:
                try:
                    message_id = await api.send_message(
                        delivery["chat_id"],
                        delivery["text"],
                        message_thread_id=delivery["topic_id"] or None,
                    )
                except TelegramApiError as exc:
                    self.store.finish_delivery(
                        identity.account_id,
                        delivery["update_id"],
                        state="failed" if exc.definitive else "unknown",
                    )
                except httpx.HTTPError as exc:
                    self.store.finish_delivery(
                        identity.account_id, delivery["update_id"], state="unknown"
                    )
                    logger.error("Telegram delivery outcome is unknown (%s)", type(exc).__name__)
                else:
                    self.store.finish_delivery(
                        identity.account_id,
                        delivery["update_id"],
                        state="sent",
                        message_id=message_id,
                        text=delivery["text"],
                    )
            while (delivery := self.store.claim_schedule_delivery(identity.account_id)) is not None:
                try:
                    message_id = await api.send_message(delivery["chat_id"], delivery["text"])
                except TelegramApiError as exc:
                    definitive = exc.definitive
                    self.store.finish_schedule_delivery(
                        delivery["execution_id"],
                        state="failed" if definitive else "unknown",
                        retry_after_seconds=(exc.retry_after_seconds if definitive else None),
                        delivery_error=(
                            str(exc)
                            if definitive
                            else "Telegram delivery outcome is unknown after a server error."
                        ),
                    )
                except httpx.HTTPError as exc:
                    self.store.finish_schedule_delivery(
                        delivery["execution_id"],
                        state="unknown",
                        delivery_error="Telegram delivery outcome is unknown after a network error.",
                    )
                    logger.error(
                        "Telegram schedule delivery outcome is unknown (%s)",
                        type(exc).__name__,
                    )
                else:
                    self.store.finish_schedule_delivery(
                        delivery["execution_id"],
                        state="sent",
                        message_id=message_id,
                        delivery_verified=True,
                    )
