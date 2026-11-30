"""Durable, SSRF-guarded A2A push notification delivery."""

from __future__ import annotations

import asyncio
import base64
import hashlib
import ipaddress
import json
import logging
import re
import socket
import sqlite3
import uuid
from datetime import UTC, datetime, timedelta
from typing import cast
from urllib.parse import urlsplit, urlunsplit

import httpx
from keyring.errors import KeyringError

from xaa.channels import a2a as a2a_channel
from xaa.credentials import CredentialStore
from xaa.storage.runs import RunStore, utc_now

logger = logging.getLogger(__name__)

MAX_PUSH_CONFIGS_PER_TASK = 10
MAX_PUSH_DELIVERY_ATTEMPTS = 5
MAX_PUSH_PAYLOAD_BYTES = 64 * 1024
_PRIVATE_HOST_SUFFIXES = (".localhost", ".local", ".internal", ".home", ".lan")


def _socket_host(result: tuple[object, ...]) -> str:
    address = result[4]
    if not isinstance(address, tuple) or not address or not isinstance(address[0], str):
        raise ValueError("A2A push DNS returned an invalid address.")
    return address[0].split("%", 1)[0]


def validate_push_url(value: str) -> str:
    """Require HTTPS and public DNS answers before accepting a webhook destination."""
    _resolve_push_url(value)
    return value


def _resolve_push_url(value: str) -> tuple[str, str, str]:
    """Return a DNS-pinned URL, the original HTTP host, and the TLS SNI hostname."""
    if len(value) > 2048:
        raise ValueError("A2A push URL exceeds 2048 characters.")
    try:
        parsed = urlsplit(value)
        hostname = parsed.hostname
        port = parsed.port or 443
    except ValueError as exc:
        raise ValueError("A2A push URL is invalid.") from exc
    if (
        parsed.scheme.casefold() != "https"
        or not hostname
        or parsed.username is not None
        or parsed.password is not None
        or parsed.fragment
        or port not in range(1, 65536)
    ):
        raise ValueError("A2A push URLs must be HTTPS without embedded credentials or fragments.")
    normalized_host = hostname.rstrip(".").casefold()
    if normalized_host == "localhost" or normalized_host.endswith(_PRIVATE_HOST_SUFFIXES):
        raise ValueError("A2A push URL cannot target a local hostname.")
    try:
        addresses = {ipaddress.ip_address(normalized_host)}
    except ValueError:
        try:
            addresses = {
                ipaddress.ip_address(_socket_host(item))
                for item in socket.getaddrinfo(normalized_host, port, type=socket.SOCK_STREAM)
            }
        except (OSError, ValueError) as exc:
            raise ValueError("A2A push URL hostname could not be resolved safely.") from exc
    if not addresses or any(
        not address.is_global
        or (isinstance(address, ipaddress.IPv6Address) and address.ipv4_mapped is not None)
        for address in addresses
    ):
        raise ValueError("A2A push URL must resolve only to public addresses.")
    pinned_ip = min(addresses, key=lambda item: (item.version, item.compressed))
    ip_host = f"[{pinned_ip.compressed}]" if pinned_ip.version == 6 else pinned_ip.compressed
    netloc = f"{ip_host}:{port}"
    pinned_url = urlunsplit(("https", netloc, parsed.path or "/", parsed.query, ""))
    original_host = normalized_host.encode("idna").decode("ascii")
    if ":" in original_host:
        original_host = f"[{original_host}]"
    host_header = original_host if port == 443 else f"{original_host}:{port}"
    return pinned_url, host_header, normalized_host.encode("idna").decode("ascii")


def credential_profile(config_id: str) -> str:
    return f"a2a-push:{config_id}"


class A2APushService:
    """Persist push configs/outbox in SQLite and keep callback credentials in Windows Vault."""

    def __init__(
        self,
        store: RunStore,
        credentials: CredentialStore | None,
        *,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self._store = store
        self._credentials = credentials
        self._transport = transport
        self._task: asyncio.Task[None] | None = None
        self._closed = False

    @property
    def available(self) -> bool:
        return self._credentials is not None

    async def start(self) -> None:
        if not self.available or self._task is not None:
            return
        self._closed = False
        with self._store.connection() as connection:
            connection.execute(
                "UPDATE a2a_push_outbox SET state='pending',updated_at=? WHERE state='sending'",
                (utc_now(),),
            )
        self._task = asyncio.create_task(self._run(), name="xaa-a2a-push-dispatcher")

    async def close(self) -> None:
        self._closed = True
        if self._task is not None:
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass
            self._task = None

    def register(
        self,
        run_id: str,
        *,
        requested_id: str | None,
        url: str,
        token: str | None,
        authentication: object,
    ) -> dict[str, object]:
        credentials = self._require_credentials()
        validate_push_url(url)
        if token is not None and (not token or len(token) > 512 or "\r" in token or "\n" in token):
            raise ValueError("A2A notification token must contain 1–512 safe characters.")
        auth = _normalize_authentication(authentication)
        if (
            requested_id is not None
            and re.fullmatch(r"[A-Za-z0-9._:-]{1,128}", requested_id) is None
        ):
            raise ValueError("A2A push configuration ID is invalid.")
        config_id = requested_id or str(uuid.uuid4())
        profile = credential_profile(config_id)
        secret = json.dumps(
            {"url": url, "token": token, "authentication": auth},
            separators=(",", ":"),
        )
        if len(secret) > 4096:
            raise ValueError("A2A push credentials exceed 4 KiB.")
        with self._store.connection() as connection:
            run = connection.execute("SELECT state FROM runs WHERE id=?", (run_id,)).fetchone()
            if run is None:
                raise KeyError(run_id)
            if run["state"] in {"completed", "failed", "cancelled"}:
                raise ValueError("Push notifications can only be configured for active tasks.")
            count = int(
                connection.execute(
                    "SELECT COUNT(*) FROM a2a_push_configs WHERE run_id=? AND active=1",
                    (run_id,),
                ).fetchone()[0]
            )
            if count >= MAX_PUSH_CONFIGS_PER_TASK:
                raise ValueError("A task cannot have more than 10 active push configurations.")
            latest_sequence = int(
                connection.execute(
                    "SELECT COALESCE(MAX(sequence),0) FROM run_events WHERE run_id=?", (run_id,)
                ).fetchone()[0]
            )
            existing = connection.execute(
                "SELECT 1 FROM a2a_push_configs WHERE id=?", (config_id,)
            ).fetchone()
            if existing is not None:
                raise ValueError("A2A push configuration ID is already in use.")
            credentials.set(secret, profile)
            try:
                connection.execute(
                    "INSERT INTO a2a_push_configs"
                    "(id,run_id,url_sha256,credential_profile,last_event_sequence,active,created_at)"
                    " VALUES(?,?,?,?,?,1,?)",
                    (
                        config_id,
                        run_id,
                        hashlib.sha256(url.encode("utf-8")).hexdigest(),
                        profile,
                        latest_sequence,
                        utc_now(),
                    ),
                )
            except BaseException:
                credentials.delete(profile)
                raise
        return self.get(run_id, config_id) or {}

    def get(self, run_id: str, config_id: str) -> dict[str, object] | None:
        with self._store.connection() as connection:
            row = connection.execute(
                "SELECT id,run_id,credential_profile FROM a2a_push_configs "
                "WHERE run_id=? AND id=? AND active=1",
                (run_id, config_id),
            ).fetchone()
        return self._public_config(dict(row)) if row is not None else None

    def list(
        self, run_id: str, *, page_size: int = 50, page_token: str | None = None
    ) -> dict[str, object]:
        if not 1 <= page_size <= 50:
            raise ValueError("A2A push page size must be between 1 and 50.")
        cursor: str | None = None
        if page_token:
            try:
                raw = base64.b64decode(
                    page_token + "=" * (-len(page_token) % 4), altchars=b"-_", validate=True
                )
                decoded: object = json.loads(raw)
                value = _json_object(decoded) or {}
                if not isinstance(value.get("id"), str):
                    raise TypeError("Invalid cursor.")
                cursor = cast(str, value["id"])
            except (ValueError, TypeError):
                raise ValueError("A2A push page token is invalid.") from None
        clauses = ["run_id=?", "active=1"]
        values: list[object] = [run_id]
        if cursor is not None:
            clauses.append("id>? ")
            values.append(cursor)
        with self._store.connection() as connection:
            rows = connection.execute(
                "SELECT id,run_id,credential_profile FROM a2a_push_configs WHERE "
                + " AND ".join(clauses)
                + " ORDER BY id LIMIT ?",
                (*values, page_size + 1),
            ).fetchall()
        selected = rows[:page_size]
        next_token = None
        if len(rows) > page_size and selected:
            next_token = (
                base64.urlsafe_b64encode(
                    json.dumps({"id": selected[-1]["id"]}, separators=(",", ":")).encode()
                )
                .decode()
                .rstrip("=")
            )
        return {
            "configs": [self._public_config(dict(row)) for row in selected],
            "nextPageToken": next_token,
        }

    def delete(self, run_id: str, config_id: str) -> bool:
        credentials = self._require_credentials()
        with self._store.connection() as connection:
            row = connection.execute(
                "SELECT credential_profile FROM a2a_push_configs WHERE run_id=? AND id=?",
                (run_id, config_id),
            ).fetchone()
            if row is None:
                return False
            connection.execute(
                "DELETE FROM a2a_push_configs WHERE run_id=? AND id=?", (run_id, config_id)
            )
        credentials.delete(str(row["credential_profile"]))
        return True

    def _public_config(self, row: dict[str, object]) -> dict[str, object]:
        value = self._read_secret(str(row["credential_profile"]))
        result: dict[str, object] = {
            "id": str(row["id"]),
            "taskId": str(row["run_id"]),
            "url": value["url"],
        }
        if value.get("token") is not None:
            result["token"] = value["token"]
        if value.get("authentication") is not None:
            result["authentication"] = value["authentication"]
        return result

    def read_secret_profiles(self) -> list[str]:
        with self._store.connection() as connection:
            return [
                str(row["credential_profile"])
                for row in connection.execute(
                    "SELECT credential_profile FROM a2a_push_configs WHERE active=1"
                )
            ]

    def read_secret_values(self) -> list[str]:
        values: list[str] = []
        if self._credentials is None:
            return values
        for profile in self.read_secret_profiles():
            try:
                secret = self._credentials.get(profile)
                decoded: object = json.loads(secret) if secret else {}
            except (KeyringError, OSError, RuntimeError, ValueError):
                continue
            if not isinstance(decoded, dict):
                continue
            parsed = _json_object(cast(object, decoded)) or {}
            for value in parsed.values():
                if isinstance(value, str) and value:
                    values.append(value)
                elif isinstance(value, dict):
                    nested = _json_object(cast(object, value)) or {}
                    auth_credentials = nested.get("credentials")
                    if isinstance(auth_credentials, str) and auth_credentials:
                        values.append(auth_credentials)
        return values

    def _read_secret(self, profile: str) -> dict[str, object]:
        credentials = self._require_credentials()
        raw = credentials.get(profile)
        if raw is None:
            raise RuntimeError("The A2A push configuration credential is unavailable.")
        decoded: object = json.loads(raw)
        value = _json_object(decoded)
        if value is None or not isinstance(value.get("url"), str):
            raise TypeError("The A2A push configuration credential is invalid.")
        return value

    def _require_credentials(self) -> CredentialStore:
        if self._credentials is None:
            raise RuntimeError("OS credential storage is unavailable.")
        return self._credentials

    async def _run(self) -> None:
        while not self._closed:
            try:
                self._enqueue_notifications()
                await self._dispatch_notifications()
            except asyncio.CancelledError:
                raise
            except (
                sqlite3.Error,
                ValueError,
                TypeError,
                OSError,
                RuntimeError,
                KeyError,
                httpx.HTTPError,
                KeyringError,
            ) as exc:  # keep the long-lived dispatcher alive after one bad row
                logger.warning("A2A push dispatcher recovered from %s", type(exc).__name__)
            await asyncio.sleep(0.5)

    def _enqueue_notifications(self) -> None:
        now = utc_now()
        with self._store.connection() as connection:
            connection.execute("BEGIN IMMEDIATE")
            configs = connection.execute(
                "SELECT id,run_id,last_event_sequence FROM a2a_push_configs WHERE active=1 "
                "ORDER BY created_at,id LIMIT 200"
            ).fetchall()
            for config in configs:
                run_id = str(config["run_id"])
                rows = connection.execute(
                    "SELECT sequence,event_type,payload FROM run_events "
                    "WHERE run_id=? AND sequence>? ORDER BY sequence LIMIT 100",
                    (run_id, int(config["last_event_sequence"])),
                ).fetchall()
                last_sequence = int(config["last_event_sequence"])
                for event in rows:
                    sequence = int(event["sequence"])
                    last_sequence = sequence
                    event_type = str(event["event_type"])
                    payload_value: object = json.loads(str(event["payload"]))
                    payload = _json_object(payload_value) or {}
                    update: dict[str, object] | None = None
                    if event_type == "run.state_changed":
                        destination = payload.get("to")
                        if isinstance(destination, str):
                            context_row = connection.execute(
                                "SELECT payload FROM run_events WHERE run_id=? "
                                "AND event_type='a2a.task_bound' ORDER BY sequence LIMIT 1",
                                (run_id,),
                            ).fetchone()
                            context_id = run_id
                            if context_row is not None:
                                bound: object = json.loads(str(context_row["payload"]))
                                bound_object = _json_object(bound) or {}
                                context_value = bound_object.get("context_id")
                                if isinstance(context_value, str):
                                    context_id = context_value
                            update = a2a_channel.status_update(
                                run_id, context_id, a2a_channel.task_state(destination)
                            )
                    elif event_type == "model.delta":
                        text = payload.get("text")
                        if isinstance(text, str) and text:
                            context_row = connection.execute(
                                "SELECT payload FROM run_events WHERE run_id=? "
                                "AND event_type='a2a.task_bound' ORDER BY sequence LIMIT 1",
                                (run_id,),
                            ).fetchone()
                            context_id = run_id
                            if context_row is not None:
                                bound: object = json.loads(str(context_row["payload"]))
                                bound_object = _json_object(bound) or {}
                                context_value = bound_object.get("context_id")
                                if isinstance(context_value, str):
                                    context_id = context_value
                            update = a2a_channel.artifact_update(
                                run_id, context_id, text, append=True
                            )
                    if update is not None:
                        encoded = json.dumps(update, ensure_ascii=False, separators=(",", ":"))
                        if len(encoded.encode("utf-8")) <= MAX_PUSH_PAYLOAD_BYTES:
                            connection.execute(
                                "INSERT OR IGNORE INTO a2a_push_outbox"
                                "(id,config_id,event_sequence,payload,state,attempts,next_attempt_at,last_error,created_at,updated_at)"
                                " VALUES(?,?,?,?, 'pending',0,?,NULL,?,?)",
                                (
                                    str(uuid.uuid4()),
                                    str(config["id"]),
                                    sequence,
                                    encoded,
                                    now,
                                    now,
                                    now,
                                ),
                            )
                if rows:
                    connection.execute(
                        "UPDATE a2a_push_configs SET last_event_sequence=? WHERE id=?",
                        (last_sequence, str(config["id"])),
                    )
            connection.commit()

    async def _dispatch_notifications(self) -> None:
        credentials = self._require_credentials()
        for _ in range(20):
            now = utc_now()
            with self._store.connection() as connection:
                connection.execute("BEGIN IMMEDIATE")
                row = connection.execute(
                    "SELECT o.id,o.payload,o.attempts,c.credential_profile "
                    "FROM a2a_push_outbox o JOIN a2a_push_configs c ON c.id=o.config_id "
                    "WHERE o.state='pending' AND o.next_attempt_at<=? AND c.active=1 "
                    "ORDER BY o.created_at,o.id LIMIT 1",
                    (now,),
                ).fetchone()
                if row is None:
                    connection.commit()
                    return
                attempts = int(row["attempts"]) + 1
                changed = connection.execute(
                    "UPDATE a2a_push_outbox SET state='sending',attempts=?,updated_at=? "
                    "WHERE id=? AND state='pending'",
                    (attempts, now, str(row["id"])),
                ).rowcount
                connection.commit()
            if changed != 1:
                continue
            outbox_id = str(row["id"])
            try:
                secret_raw = credentials.get(str(row["credential_profile"]))
                if secret_raw is None:
                    raise RuntimeError("CredentialUnavailable")
                secret: object = json.loads(secret_raw)
                secret_value = _json_object(secret)
                url_value = secret_value.get("url") if secret_value is not None else None
                if secret_value is None or not isinstance(url_value, str):
                    raise TypeError("CredentialInvalid")
                pinned_url, host_header, server_hostname = _resolve_push_url(url_value)
                headers = _notification_headers(secret_value)
                # Delivery is intentionally at-least-once. Keep a stable key across
                # retries so receivers that support HTTP idempotency can deduplicate.
                headers["Idempotency-Key"] = outbox_id
                headers["Host"] = host_header
                async with httpx.AsyncClient(
                    transport=self._transport,
                    timeout=httpx.Timeout(10.0, connect=5.0),
                    follow_redirects=False,
                    trust_env=False,
                    limits=httpx.Limits(max_connections=2, max_keepalive_connections=1),
                ) as client:
                    request = client.build_request(
                        "POST",
                        pinned_url,
                        content=str(row["payload"]).encode("utf-8"),
                        headers=headers,
                    )
                    request.extensions["sni_hostname"] = server_hostname.encode("ascii")
                    response = await client.send(request)
                response.raise_for_status()
            except asyncio.CancelledError:
                with self._store.connection() as connection:
                    connection.execute(
                        "UPDATE a2a_push_outbox SET state='pending',updated_at=? "
                        "WHERE id=? AND state='sending'",
                        (utc_now(), outbox_id),
                    )
                raise
            except (
                httpx.HTTPError,
                KeyringError,
                sqlite3.Error,
                OSError,
                ValueError,
                TypeError,
                RuntimeError,
                KeyError,
            ) as exc:
                retry_at = utc_now()
                state = "dead"
                if attempts < MAX_PUSH_DELIVERY_ATTEMPTS:
                    delay = min(60, 2 ** (attempts - 1))
                    retry_at = (datetime.now(UTC) + timedelta(seconds=delay)).isoformat()
                    state = "pending"
                with self._store.connection() as connection:
                    connection.execute(
                        "UPDATE a2a_push_outbox SET state=?,next_attempt_at=?,last_error=?,updated_at=? "
                        "WHERE id=? AND state='sending'",
                        (
                            state,
                            retry_at,
                            f"Push delivery failed ({type(exc).__name__}).",
                            utc_now(),
                            outbox_id,
                        ),
                    )
            else:
                with self._store.connection() as connection:
                    connection.execute(
                        "UPDATE a2a_push_outbox SET state='sent',last_error=NULL,updated_at=? "
                        "WHERE id=? AND state='sending'",
                        (utc_now(), outbox_id),
                    )


def _normalize_authentication(value: object) -> dict[str, str] | None:
    if value is None:
        return None
    value_object = _json_object(value)
    if value_object is None:
        raise ValueError("A2A push authentication must be an object.")
    scheme = value_object.get("scheme")
    credentials = value_object.get("credentials")
    if (
        not isinstance(scheme, str)
        or scheme.casefold() not in {"bearer", "basic"}
        or not isinstance(credentials, str)
        or not credentials
        or len(credentials) > 2048
        or any(character in credentials for character in "\r\n")
    ):
        raise ValueError("A2A push authentication must use bounded Bearer or Basic credentials.")
    if scheme.casefold() == "basic" and ":" not in credentials:
        raise ValueError("A2A Basic credentials must be a username:password pair.")
    return {
        "scheme": "Bearer" if scheme.casefold() == "bearer" else "Basic",
        "credentials": credentials,
    }


def _notification_headers(secret: dict[str, object]) -> dict[str, str]:
    headers = {"Content-Type": "application/json", "A2A-Version": "1.0"}
    token = secret.get("token")
    if isinstance(token, str) and token:
        headers["X-A2A-Notification-Token"] = token
    authentication = _json_object(secret.get("authentication"))
    if authentication is not None:
        scheme = authentication.get("scheme")
        credentials = authentication.get("credentials")
        if isinstance(scheme, str) and isinstance(credentials, str):
            if scheme.casefold() == "basic":
                encoded = base64.b64encode(credentials.encode("utf-8")).decode("ascii")
                headers["Authorization"] = f"Basic {encoded}"
            else:
                headers["Authorization"] = f"{scheme} {credentials}"
    return headers


def _json_object(value: object) -> dict[str, object] | None:
    if not isinstance(value, dict):
        return None
    entries = cast(dict[object, object], value)
    return {key: item for key, item in entries.items() if isinstance(key, str)}
