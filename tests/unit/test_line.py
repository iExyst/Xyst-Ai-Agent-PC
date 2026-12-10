from __future__ import annotations

import base64
import hashlib
import hmac
import json

import pytest
from xaa.channels.line import (
    InvalidLineWebhook,
    line_request_identity,
    parse_line_webhook,
    verify_line_signature,
)

CHANNEL_SECRET = "a" * 32
LINE_USER_ID = "U" + "a" * 32


def _signed(payload: dict[str, object]) -> tuple[bytes, str]:
    body = json.dumps(payload, separators=(",", ":")).encode()
    digest = hmac.new(CHANNEL_SECRET.encode(), body, hashlib.sha256).digest()
    return body, base64.b64encode(digest).decode()


def _text_event(*, event_id: str = "evt-1", text: str = "Hello") -> dict[str, object]:
    return {
        "type": "message",
        "webhookEventId": event_id,
        "source": {"type": "user", "userId": LINE_USER_ID},
        "message": {"type": "text", "id": "msg-1", "text": text},
    }


def test_line_signature_and_direct_text_event_are_normalized() -> None:
    body, signature = _signed({"events": [_text_event()]})

    assert verify_line_signature(secret=CHANNEL_SECRET, signature=signature, body=body)
    events = parse_line_webhook(secret=CHANNEL_SECRET, signature=signature, body=body)

    assert len(events) == 1
    assert events[0].event_id == "evt-1"
    assert events[0].user_id == LINE_USER_ID
    assert events[0].text == "Hello"
    assert len(events[0].request_digest) == 64
    assert line_request_identity("evt-1") == line_request_identity("evt-1")
    assert len(line_request_identity("evt-1")) == 69


def test_line_signature_rejects_tampered_body_and_non_ascii_header() -> None:
    body, signature = _signed({"events": [_text_event()]})

    assert not verify_line_signature(secret=CHANNEL_SECRET, signature=signature, body=body + b" ")
    assert not verify_line_signature(secret=CHANNEL_SECRET, signature="é", body=body)
    with pytest.raises(InvalidLineWebhook, match="signature"):
        parse_line_webhook(secret=CHANNEL_SECRET, signature="invalid", body=body)


def test_line_parser_normalizes_allowlistable_group_and_room_text() -> None:
    group = _text_event(event_id="evt-group")
    group_id = "C" + "b" * 32
    group["source"] = {"type": "group", "groupId": group_id, "userId": LINE_USER_ID}
    room = _text_event(event_id="evt-room")
    room_id = "R" + "c" * 32
    room["source"] = {"type": "room", "roomId": room_id, "userId": LINE_USER_ID}
    media = _text_event(event_id="evt-image")
    media["message"] = {"type": "image", "id": "msg-image"}
    payload = {
        "events": [
            group,
            room,
            media,
            {"type": "follow", "webhookEventId": "evt-follow", "source": {"type": "user"}},
        ]
    }
    body, signature = _signed(payload)

    events = parse_line_webhook(secret=CHANNEL_SECRET, signature=signature, body=body)
    assert len(events) == 2
    assert events[0].event_id == "evt-group"
    assert events[0].user_id == LINE_USER_ID
    assert events[0].group_id == group_id
    assert events[1].event_id == "evt-room"
    assert events[1].user_id == LINE_USER_ID
    assert events[1].room_id == room_id


def test_line_parser_normalizes_allowlistable_postback_data() -> None:
    event = {
        "type": "postback",
        "webhookEventId": "evt-postback",
        "source": {"type": "user", "userId": LINE_USER_ID},
        "postback": {"data": "action=help", "params": {"date": "2026-12-10"}},
    }
    body, signature = _signed({"events": [event]})

    events = parse_line_webhook(secret=CHANNEL_SECRET, signature=signature, body=body)

    assert len(events) == 1
    assert events[0].event_id == "evt-postback"
    assert events[0].text == "Postback action data: action=help"
    assert events[0].group_id is None
    assert events[0].room_id is None


def test_line_parser_rejects_group_message_without_valid_group_id() -> None:
    event = _text_event()
    event["source"] = {"type": "group", "groupId": "invalid", "userId": LINE_USER_ID}
    body, signature = _signed({"events": [event]})

    with pytest.raises(InvalidLineWebhook, match="groupId"):
        parse_line_webhook(secret=CHANNEL_SECRET, signature=signature, body=body)


def test_line_parser_rejects_room_message_without_valid_room_id() -> None:
    event = _text_event()
    event["source"] = {"type": "room", "roomId": "invalid", "userId": LINE_USER_ID}
    body, signature = _signed({"events": [event]})

    with pytest.raises(InvalidLineWebhook, match="roomId"):
        parse_line_webhook(secret=CHANNEL_SECRET, signature=signature, body=body)


@pytest.mark.parametrize(
    "payload",
    [
        {},
        {"events": [{}]},
        {"events": [_text_event(event_id="bad/event")]},
        {"events": [_text_event(text=" ")]},
        {"events": [_text_event(text="x" * 5001)]},
        {
            "events": [
                {
                    "type": "postback",
                    "webhookEventId": "evt-large-postback",
                    "source": {"type": "user", "userId": LINE_USER_ID},
                    "postback": {"data": "x" * 301},
                }
            ]
        },
        {"events": [None]},
    ],
)
def test_line_parser_rejects_malformed_or_unbounded_events(payload: dict[str, object]) -> None:
    body, signature = _signed(payload)

    with pytest.raises(InvalidLineWebhook):
        parse_line_webhook(secret=CHANNEL_SECRET, signature=signature, body=body)


def test_line_parser_rejects_oversized_body_and_event_batch() -> None:
    large = b"{" + b" " * (1_048_576) + b"}"
    with pytest.raises(InvalidLineWebhook, match="1 MiB"):
        parse_line_webhook(secret=CHANNEL_SECRET, signature="", body=large)

    payload = {"events": [_text_event(event_id=f"evt-{index}") for index in range(101)]}
    body, signature = _signed(payload)
    with pytest.raises(InvalidLineWebhook, match="too many"):
        parse_line_webhook(secret=CHANNEL_SECRET, signature=signature, body=body)
