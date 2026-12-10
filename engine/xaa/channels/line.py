"""Bounded LINE Messaging API webhook parsing for allowlisted text ingress."""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import re
from dataclasses import dataclass
from typing import cast

MAX_LINE_WEBHOOK_BYTES = 1_048_576
MAX_LINE_EVENTS = 100
MAX_LINE_TEXT_CHARS = 5_000
MAX_LINE_POSTBACK_DATA_CHARS = 300
_EVENT_ID = re.compile(r"[A-Za-z0-9._:-]{1,128}\Z")
_USER_ID = re.compile(r"U[0-9a-f]{32}\Z")
_GROUP_ID = re.compile(r"C[0-9a-f]{32}\Z")
_ROOM_ID = re.compile(r"R[0-9a-f]{32}\Z")


class InvalidLineWebhook(ValueError):
    """A LINE webhook failed authentication or bounded payload validation."""


@dataclass(frozen=True, slots=True)
class LineInboundEvent:
    event_id: str
    user_id: str
    group_id: str | None
    room_id: str | None
    text: str
    request_digest: str


def verify_line_signature(*, secret: str, signature: str | None, body: bytes) -> bool:
    """Check X-Line-Signature against the exact request body."""
    if not secret or not signature or len(body) > MAX_LINE_WEBHOOK_BYTES:
        return False
    try:
        digest = hmac.new(secret.encode("utf-8"), body, hashlib.sha256).digest()
        expected = base64.b64encode(digest).decode("ascii")
        signature.encode("ascii")
    except (UnicodeEncodeError, ValueError):
        return False
    return hmac.compare_digest(expected, signature)


def parse_line_webhook(
    *, secret: str, signature: str | None, body: bytes
) -> list[LineInboundEvent]:
    """Authenticate and normalize at most 100 bounded user-authored events.

    Text messages and postback action data are accepted. Group and room events are only
    admitted later when both source IDs are allowlisted. Lifecycle and media events are
    ignored; malformed supported events fail closed.
    """
    if len(body) > MAX_LINE_WEBHOOK_BYTES:
        raise InvalidLineWebhook("LINE webhook body exceeds 1 MiB.")
    if not verify_line_signature(secret=secret, signature=signature, body=body):
        raise InvalidLineWebhook("LINE webhook signature did not match.")
    try:
        decoded: object = json.loads(body)
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise InvalidLineWebhook("LINE webhook body must be valid JSON.") from exc
    if not isinstance(decoded, dict):
        raise InvalidLineWebhook("LINE webhook must contain an events array.")
    payload = cast(dict[str, object], decoded)
    events_value = payload.get("events")
    if not isinstance(events_value, list):
        raise InvalidLineWebhook("LINE webhook must contain an events array.")
    raw_events = cast(list[object], events_value)
    if len(raw_events) > MAX_LINE_EVENTS:
        raise InvalidLineWebhook("LINE webhook contains too many events.")

    parsed: list[LineInboundEvent] = []
    for raw_event in raw_events:
        if not isinstance(raw_event, dict):
            raise InvalidLineWebhook("LINE webhook event must be an object.")
        event = cast(dict[str, object], raw_event)
        event_type = event.get("type")
        if not isinstance(event_type, str) or not event_type:
            raise InvalidLineWebhook("LINE webhook event is missing its type.")
        if event_type not in {"message", "postback"}:
            continue
        source_value = event.get("source")
        if not isinstance(source_value, dict):
            raise InvalidLineWebhook("LINE event is missing source data.")
        source = cast(dict[str, object], source_value)
        if event_type == "message":
            message_value = event.get("message")
            if not isinstance(message_value, dict):
                raise InvalidLineWebhook("LINE message event is missing message data.")
            message = cast(dict[str, object], message_value)
            if message.get("type") != "text":
                continue
            text = message.get("text")
        else:
            postback_value = event.get("postback")
            if not isinstance(postback_value, dict):
                raise InvalidLineWebhook("LINE postback event is missing postback data.")
            postback = cast(dict[str, object], postback_value)
            postback_data = postback.get("data")
            if (
                not isinstance(postback_data, str)
                or not postback_data.strip()
                or len(postback_data) > MAX_LINE_POSTBACK_DATA_CHARS
            ):
                raise InvalidLineWebhook("LINE postback data is empty or exceeds 300 characters.")
            text = f"Postback action data: {postback_data}"
        event_id = event.get("webhookEventId")
        user_id = source.get("userId")
        if not isinstance(event_id, str) or _EVENT_ID.fullmatch(event_id) is None:
            raise InvalidLineWebhook("LINE event is missing a valid webhookEventId.")
        if not isinstance(user_id, str) or _USER_ID.fullmatch(user_id) is None:
            continue
        source_type = source.get("type")
        group_id: str | None = None
        room_id: str | None = None
        if source_type == "group":
            candidate_group_id = source.get("groupId")
            if (
                not isinstance(candidate_group_id, str)
                or _GROUP_ID.fullmatch(candidate_group_id) is None
            ):
                raise InvalidLineWebhook("LINE group text event is missing a valid groupId.")
            group_id = candidate_group_id
        elif source_type == "room":
            candidate_room_id = source.get("roomId")
            if (
                not isinstance(candidate_room_id, str)
                or _ROOM_ID.fullmatch(candidate_room_id) is None
            ):
                raise InvalidLineWebhook("LINE room text event is missing a valid roomId.")
            room_id = candidate_room_id
        elif source_type != "user":
            continue
        if event_type == "message" and (
            not isinstance(text, str) or not text.strip() or len(text) > MAX_LINE_TEXT_CHARS
        ):
            raise InvalidLineWebhook("LINE text message is empty or exceeds 5,000 characters.")
        if not isinstance(text, str):
            raise InvalidLineWebhook("LINE event data is not valid text.")
        canonical = json.dumps(event, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
        parsed.append(
            LineInboundEvent(
                event_id=event_id,
                user_id=user_id,
                group_id=group_id,
                room_id=room_id,
                text=text,
                request_digest=hashlib.sha256(canonical.encode("utf-8")).hexdigest(),
            )
        )
    return parsed


def line_request_identity(event_id: str) -> str:
    """Return a bounded idempotency key without retaining the provider event ID."""
    digest = hashlib.sha256(event_id.encode("ascii")).hexdigest()
    return f"line:{digest}"
