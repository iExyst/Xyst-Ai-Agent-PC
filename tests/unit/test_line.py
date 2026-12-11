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


def test_reply_token_is_preserved_but_excluded_from_event_idempotency_digest() -> None:
    first = _text_event()
    first["replyToken"] = "reply-token-first"
    second = {**first, "replyToken": "reply-token-redelivery"}
    body, signature = _signed({"events": [first, second]})

    events = parse_line_webhook(secret=CHANNEL_SECRET, signature=signature, body=body)

    assert events[0].reply_token == "reply-token-first"
    assert events[1].reply_token == "reply-token-redelivery"
    assert events[0].request_digest == events[1].request_digest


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
    assert len(events) == 3
    assert events[0].event_id == "evt-group"
    assert events[0].user_id == LINE_USER_ID
    assert events[0].group_id == group_id
    assert events[1].event_id == "evt-room"
    assert events[1].user_id == LINE_USER_ID
    assert events[1].room_id == room_id
    assert events[2].event_id == "evt-image"
    assert events[2].image_message_id == "msg-image"


def test_line_parser_normalizes_first_party_image_and_ignores_external_images() -> None:
    image_event = {
        "type": "message",
        "webhookEventId": "evt-image",
        "source": {"type": "user", "userId": LINE_USER_ID},
        "message": {"type": "image", "id": "line-image-1", "caption": "What is this?"},
    }
    external_event = {
        **image_event,
        "webhookEventId": "evt-external-image",
        "message": {
            "type": "image",
            "id": "line-image-2",
            "contentProvider": {"type": "external"},
        },
    }
    body, signature = _signed({"events": [image_event, external_event]})

    events = parse_line_webhook(secret=CHANNEL_SECRET, signature=signature, body=body)

    assert len(events) == 1
    assert events[0].image_message_id == "line-image-1"
    assert events[0].text == "What is this?"


@pytest.mark.parametrize(
    "keywords,expected",
    [(["smile", "hello"], "[sticker: smile, hello]"), ([], "[sticker]"), (None, "[sticker]")],
)
def test_line_parser_normalizes_optional_sticker_keywords(keywords: object, expected: str) -> None:
    sticker: dict[str, object] = {
        "type": "sticker",
        "id": "line-sticker-1",
        "packageId": "446",
        "stickerId": "1988",
        "stickerResourceType": "STATIC",
        "text": "ignored user text",
    }
    if keywords is not None:
        sticker["keywords"] = keywords
    event = {
        "type": "message",
        "webhookEventId": "evt-sticker",
        "source": {"type": "user", "userId": LINE_USER_ID},
        "message": sticker,
    }
    body, signature = _signed({"events": [event]})

    events = parse_line_webhook(secret=CHANNEL_SECRET, signature=signature, body=body)

    assert len(events) == 1
    assert events[0].text == expected
    assert "ignored user text" not in events[0].text


@pytest.mark.parametrize(
    "keywords",
    ["not-a-list", [1], ["x" * 257], ["word"] * 16, ["x" * 256] * 9],
)
def test_line_parser_rejects_malformed_or_unbounded_sticker_keywords(keywords: object) -> None:
    event = {
        "type": "message",
        "webhookEventId": "evt-sticker-invalid",
        "source": {"type": "user", "userId": LINE_USER_ID},
        "message": {"type": "sticker", "id": "line-sticker-2", "keywords": keywords},
    }
    body, signature = _signed({"events": [event]})

    with pytest.raises(InvalidLineWebhook, match="sticker"):
        parse_line_webhook(secret=CHANNEL_SECRET, signature=signature, body=body)


def test_line_parser_uses_default_image_prompt_and_rejects_invalid_image_ids() -> None:
    image_event = {
        "type": "message",
        "webhookEventId": "evt-image",
        "source": {"type": "user", "userId": LINE_USER_ID},
        "message": {"type": "image", "id": "line-image-1"},
    }
    body, signature = _signed({"events": [image_event]})
    events = parse_line_webhook(secret=CHANNEL_SECRET, signature=signature, body=body)
    assert events[0].text == "Describe the attached image."

    image_event["message"] = {"type": "image", "id": "invalid/image/id"}
    body, signature = _signed({"events": [image_event]})
    with pytest.raises(InvalidLineWebhook, match="message ID"):
        parse_line_webhook(secret=CHANNEL_SECRET, signature=signature, body=body)


def test_line_parser_accepts_supported_file_metadata_and_ignores_unsupported_files() -> None:
    document_event = {
        "type": "message",
        "webhookEventId": "evt-document",
        "source": {"type": "user", "userId": LINE_USER_ID},
        "message": {
            "type": "file",
            "id": "line-document-1",
            "fileName": "notes.csv",
            "fileSize": 24,
        },
    }
    unsupported_event = {
        **document_event,
        "webhookEventId": "evt-unsupported-document",
        "message": {
            "type": "file",
            "id": "line-document-2",
            "fileName": "archive.zip",
            "fileSize": 24,
        },
    }
    body, signature = _signed({"events": [document_event, unsupported_event]})

    events = parse_line_webhook(secret=CHANNEL_SECRET, signature=signature, body=body)

    assert len(events) == 1
    assert events[0].document_message_id == "line-document-1"
    assert events[0].document_filename == "notes.csv"
    assert events[0].document_media_type == "text/csv"
    assert events[0].document_size_bytes == 24
    assert events[0].text == "Review the attached document."


def test_line_parser_normalizes_bounded_location_without_forwarding_coordinates() -> None:
    event = {
        "type": "message",
        "webhookEventId": "evt-location",
        "source": {"type": "user", "userId": LINE_USER_ID},
        "message": {
            "type": "location",
            "id": "line-location-1",
            "title": "Xyst Workshop",
            "address": "15 Example Road",
            "latitude": 40.7128,
            "longitude": -74.006,
        },
    }
    body, signature = _signed({"events": [event]})

    events = parse_line_webhook(secret=CHANNEL_SECRET, signature=signature, body=body)

    assert len(events) == 1
    assert events[0].text == "[location: Xyst Workshop 15 Example Road]"
    assert events[0].image_message_id is None
    assert events[0].document_message_id is None


@pytest.mark.parametrize(
    "field,value",
    [("title", 7), ("address", "x" * 2_049)],
)
def test_line_parser_rejects_malformed_or_oversized_location_fields(
    field: str, value: object
) -> None:
    message: dict[str, object] = {"type": "location", "id": "line-location-invalid"}
    message[field] = value
    event = {
        "type": "message",
        "webhookEventId": "evt-invalid-location",
        "source": {"type": "user", "userId": LINE_USER_ID},
        "message": message,
    }
    body, signature = _signed({"events": [event]})

    with pytest.raises(InvalidLineWebhook, match="location fields"):
        parse_line_webhook(secret=CHANNEL_SECRET, signature=signature, body=body)


@pytest.mark.parametrize(
    "filename,file_size",
    [("../notes.csv", 24), ("notes.csv", 0), ("x" * 256 + ".txt", 1), ("notes.csv", True)],
)
def test_line_parser_rejects_invalid_file_metadata(filename: str, file_size: object) -> None:
    event = {
        "type": "message",
        "webhookEventId": "evt-invalid-document",
        "source": {"type": "user", "userId": LINE_USER_ID},
        "message": {
            "type": "file",
            "id": "line-document-invalid",
            "fileName": filename,
            "fileSize": file_size,
        },
    }
    body, signature = _signed({"events": [event]})

    with pytest.raises(InvalidLineWebhook, match="file event metadata"):
        parse_line_webhook(secret=CHANNEL_SECRET, signature=signature, body=body)


def test_line_parser_normalizes_allowlistable_postback_data() -> None:
    event = {
        "type": "postback",
        "webhookEventId": "evt-postback",
        "source": {"type": "user", "userId": LINE_USER_ID},
        "postback": {"data": "action=help"},
    }
    body, signature = _signed({"events": [event]})

    events = parse_line_webhook(secret=CHANNEL_SECRET, signature=signature, body=body)

    assert len(events) == 1
    assert events[0].event_id == "evt-postback"
    assert events[0].text == "Postback action data: action=help"
    assert events[0].group_id is None
    assert events[0].room_id is None


@pytest.mark.parametrize(
    ("params", "expected"),
    [
        ({"date": "2026-12-11"}, "Postback selection (date): 2026-12-11"),
        ({"time": "09:45"}, "Postback selection (time): 09:45"),
        ({"datetime": "2026-12-11T09:45"}, "Postback selection (datetime): 2026-12-11T09:45"),
        (
            {"newRichMenuAliasId": "support_menu", "status": "SUCCESS"},
            "Rich menu switch status: SUCCESS; alias: support_menu",
        ),
        ({"status": "RICHMENU_NOTFOUND"}, "Rich menu switch status: RICHMENU_NOTFOUND"),
    ],
)
def test_line_parser_normalizes_picker_postback_params(
    params: dict[str, str], expected: str
) -> None:
    event = {
        "type": "postback",
        "webhookEventId": "evt-picker-postback",
        "source": {"type": "user", "userId": LINE_USER_ID},
        "postback": {"data": "action=remind", "params": params},
    }
    body, signature = _signed({"events": [event]})

    events = parse_line_webhook(secret=CHANNEL_SECRET, signature=signature, body=body)

    assert len(events) == 1
    assert events[0].text == f"Postback action data: action=remind\n{expected}"


@pytest.mark.parametrize(
    "params",
    [
        [],
        {},
        {"date": "2026-02-30"},
        {"time": "24:00"},
        {"datetime": "2026-12-11T09:45Z"},
        {"date": "2026-12-11", "time": "09:45"},
        {"richMenuAliasId": "alias"},
        {"date": "x" * 65},
        {"status": "UNKNOWN"},
        {"status": "SUCCESS", "newRichMenuAliasId": "\nalias"},
    ],
)
def test_line_parser_rejects_invalid_picker_postback_params(params: object) -> None:
    event = {
        "type": "postback",
        "webhookEventId": "evt-picker-postback-invalid",
        "source": {"type": "user", "userId": LINE_USER_ID},
        "postback": {"data": "action=remind", "params": params},
    }
    body, signature = _signed({"events": [event]})

    with pytest.raises(InvalidLineWebhook, match="postback|rich menu"):
        parse_line_webhook(secret=CHANNEL_SECRET, signature=signature, body=body)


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
