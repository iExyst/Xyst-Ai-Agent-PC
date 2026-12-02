"""Configuration and trust-boundary validation for the ntfy channel."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from datetime import UTC, datetime
from ipaddress import ip_address
from typing import cast
from urllib.parse import urlsplit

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
    return NtfyMessage(message_id, topic, text, timestamp)


def _is_loopback(hostname: str) -> bool:
    normalized = hostname.rstrip(".").lower()
    if normalized == "localhost":
        return True
    try:
        return ip_address(normalized).is_loopback
    except ValueError:
        return False
