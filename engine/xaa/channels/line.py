"""Bounded LINE Messaging API webhook parsing for allowlisted text ingress."""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import re
from dataclasses import dataclass
from datetime import date, datetime, time
from typing import cast
from urllib.parse import quote

import httpx

MAX_LINE_WEBHOOK_BYTES = 1_048_576
MAX_LINE_EVENTS = 100
MAX_LINE_TEXT_CHARS = 5_000
MAX_LINE_POSTBACK_DATA_CHARS = 300
MAX_LINE_POSTBACK_PARAMS_CHARS = 128
MAX_LINE_LOCATION_FIELD_CHARS = 2_048
MAX_LINE_STICKER_KEYWORDS = 15
MAX_LINE_STICKER_KEYWORD_CHARS = 256
MAX_LINE_STICKER_KEYWORDS_TOTAL_CHARS = 2_048
LINE_REPLY_TOKEN_TTL_SECONDS = 50
MAX_LINE_IMAGE_BYTES = 3 * 1024 * 1024
MAX_LINE_IMAGES_PER_WEBHOOK = 2
MAX_LINE_DOCUMENT_BYTES = 4 * 1024 * 1024
MAX_LINE_DOCUMENTS_PER_WEBHOOK = 1
MAX_LINE_DOCUMENT_FILENAME_CHARS = 255
LINE_DOCUMENT_MEDIA_TYPES = {
    ".pdf": "application/pdf",
    ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    ".xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    ".txt": "text/plain",
    ".md": "text/markdown",
    ".markdown": "text/markdown",
    ".csv": "text/csv",
}
_EVENT_ID = re.compile(r"[A-Za-z0-9._:-]{1,128}\Z")
_USER_ID = re.compile(r"U[0-9a-f]{32}\Z")
_GROUP_ID = re.compile(r"C[0-9a-f]{32}\Z")
_ROOM_ID = re.compile(r"R[0-9a-f]{32}\Z")
_LINE_POSTBACK_PARAM_PATTERNS = {
    "date": re.compile(r"\d{4}-\d{2}-\d{2}\Z"),
    "time": re.compile(r"\d{2}:\d{2}\Z"),
    "datetime": re.compile(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}\Z"),
}
_LINE_RICH_MENU_SWITCH_STATUSES = {
    "SUCCESS",
    "RICHMENU_ALIAS_ID_NOTFOUND",
    "RICHMENU_NOTFOUND",
    "FAILED",
}


class InvalidLineWebhook(ValueError):
    """A LINE webhook failed authentication or bounded payload validation."""


class LineImageDownloadError(RuntimeError):
    """A LINE image content request failed and may be retried by the webhook sender."""


@dataclass(frozen=True, slots=True)
class LineInboundEvent:
    event_id: str
    user_id: str
    group_id: str | None
    room_id: str | None
    image_message_id: str | None
    document_message_id: str | None
    document_filename: str | None
    document_media_type: str | None
    document_size_bytes: int | None
    reply_token: str | None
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

    Text, bounded location labels/addresses, and postback action data and picker values are accepted.
    Group and room events are only admitted later when both source IDs are allowlisted.
    Lifecycle and unsupported media events are ignored; malformed supported events fail closed.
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
        image_message_id: str | None = None
        document_message_id: str | None = None
        document_filename: str | None = None
        document_media_type: str | None = None
        document_size_bytes: int | None = None
        if event_type == "message":
            message_value = event.get("message")
            if not isinstance(message_value, dict):
                raise InvalidLineWebhook("LINE message event is missing message data.")
            message = cast(dict[str, object], message_value)
            message_type = message.get("type")
            if message_type == "text":
                text = message.get("text")
            elif message_type == "image":
                message_id = message.get("id")
                content_provider_value = message.get("contentProvider")
                content_provider = (
                    cast(dict[str, object], content_provider_value)
                    if isinstance(content_provider_value, dict)
                    else None
                )
                if content_provider is not None and content_provider.get("type") == "external":
                    continue
                if not isinstance(message_id, str) or _EVENT_ID.fullmatch(message_id) is None:
                    raise InvalidLineWebhook("LINE image event is missing a valid message ID.")
                image_message_id = message_id
                caption = message.get("caption")
                text = (
                    caption
                    if isinstance(caption, str) and caption.strip()
                    else "Describe the attached image."
                )
            elif message_type == "file":
                message_id = message.get("id")
                filename = message.get("fileName")
                file_size = message.get("fileSize")
                if not isinstance(message_id, str) or _EVENT_ID.fullmatch(message_id) is None:
                    raise InvalidLineWebhook("LINE file event is missing a valid message ID.")
                if (
                    not isinstance(filename, str)
                    or not filename.strip()
                    or len(filename) > MAX_LINE_DOCUMENT_FILENAME_CHARS
                    or any(ord(character) < 32 or character in "/\\:" for character in filename)
                    or filename in {".", ".."}
                    or not isinstance(file_size, int)
                    or isinstance(file_size, bool)
                    or file_size <= 0
                ):
                    raise InvalidLineWebhook("LINE file event metadata is invalid.")
                media_type = LINE_DOCUMENT_MEDIA_TYPES.get(
                    "." + filename.rsplit(".", 1)[-1].lower() if "." in filename else ""
                )
                if media_type is None:
                    continue
                document_message_id = message_id
                document_filename = filename
                document_media_type = media_type
                document_size_bytes = file_size
                text = "Review the attached document."
            elif message_type == "sticker":
                keywords_value = message.get("keywords", [])
                if not isinstance(keywords_value, list):
                    raise InvalidLineWebhook("LINE sticker keywords must be a list.")
                keywords = cast(list[object], keywords_value)
                if len(keywords) > MAX_LINE_STICKER_KEYWORDS:
                    raise InvalidLineWebhook(
                        "LINE sticker keywords are invalid or exceed 15 entries."
                    )
                clean_keywords: list[str] = []
                total_keyword_chars = 0
                for keyword in keywords:
                    if (
                        not isinstance(keyword, str)
                        or len(keyword) > MAX_LINE_STICKER_KEYWORD_CHARS
                    ):
                        raise InvalidLineWebhook(
                            "LINE sticker keyword is invalid or exceeds 256 characters."
                        )
                    normalized = keyword.strip()
                    if not normalized:
                        continue
                    total_keyword_chars += len(normalized)
                    if total_keyword_chars > MAX_LINE_STICKER_KEYWORDS_TOTAL_CHARS:
                        raise InvalidLineWebhook(
                            "LINE sticker keywords exceed the total text limit."
                        )
                    clean_keywords.append(normalized)
                text = f"[sticker: {', '.join(clean_keywords)}]" if clean_keywords else "[sticker]"
            elif message_type == "location":
                title = message.get("title", "")
                address = message.get("address", "")
                if (
                    not isinstance(title, str)
                    or not isinstance(address, str)
                    or len(title) > MAX_LINE_LOCATION_FIELD_CHARS
                    or len(address) > MAX_LINE_LOCATION_FIELD_CHARS
                ):
                    raise InvalidLineWebhook(
                        "LINE location fields are invalid or exceed 2,048 characters."
                    )
                text = f"[location: {title} {address}]".strip()
            else:
                continue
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
            params_value = postback.get("params")
            if params_value is not None:
                if not isinstance(params_value, dict):
                    raise InvalidLineWebhook("LINE postback parameters must be an object.")
                params = cast(dict[str, object], params_value)
                if not params:
                    raise InvalidLineWebhook("LINE postback parameters are empty.")
                if all(key in _LINE_POSTBACK_PARAM_PATTERNS for key in params):
                    if len(params) != 1:
                        raise InvalidLineWebhook(
                            "LINE postback parameters must contain one picker value."
                        )
                    key, value = next(iter(params.items()))
                    if (
                        not isinstance(value, str)
                        or len(value) > MAX_LINE_POSTBACK_PARAMS_CHARS
                        or _LINE_POSTBACK_PARAM_PATTERNS[key].fullmatch(value) is None
                    ):
                        raise InvalidLineWebhook("LINE postback picker value is invalid.")
                    try:
                        if key == "date":
                            date.fromisoformat(value)
                        elif key == "time":
                            time.fromisoformat(value)
                        else:
                            datetime.fromisoformat(value)
                    except ValueError as exc:
                        raise InvalidLineWebhook("LINE postback picker value is invalid.") from exc
                    text += f"\nPostback selection ({key}): {value}"
                elif set(params).issubset({"newRichMenuAliasId", "status"}) and "status" in params:
                    status = params["status"]
                    alias = params.get("newRichMenuAliasId")
                    if (
                        not isinstance(status, str)
                        or status not in _LINE_RICH_MENU_SWITCH_STATUSES
                        or (
                            alias is not None
                            and (
                                not isinstance(alias, str)
                                or not alias
                                or len(alias) > MAX_LINE_POSTBACK_PARAMS_CHARS
                                or any(ord(character) < 33 for character in alias)
                            )
                        )
                    ):
                        raise InvalidLineWebhook("LINE rich menu switch parameters are invalid.")
                    text += f"\nRich menu switch status: {status}"
                    if alias is not None:
                        text += f"; alias: {alias}"
                else:
                    raise InvalidLineWebhook("LINE postback parameter shape is unsupported.")
        event_id = event.get("webhookEventId")
        reply_token_value = event.get("replyToken")
        if reply_token_value is not None and (
            not isinstance(reply_token_value, str)
            or not reply_token_value
            or len(reply_token_value) > 4_096
            or any(ord(character) < 33 for character in reply_token_value)
        ):
            raise InvalidLineWebhook("LINE reply token is invalid.")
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
        if not isinstance(text, str):
            raise InvalidLineWebhook("LINE event data is not valid text.")
        if event_type == "message" and len(text) > MAX_LINE_TEXT_CHARS:
            raise InvalidLineWebhook("LINE text or image caption exceeds 5,000 characters.")
        if not text.strip():
            raise InvalidLineWebhook("LINE text message is empty.")
        digest_event = {key: value for key, value in event.items() if key != "replyToken"}
        canonical = json.dumps(
            digest_event, sort_keys=True, ensure_ascii=False, separators=(",", ":")
        )
        parsed.append(
            LineInboundEvent(
                event_id=event_id,
                user_id=user_id,
                group_id=group_id,
                room_id=room_id,
                image_message_id=image_message_id,
                document_message_id=document_message_id,
                document_filename=document_filename,
                document_media_type=document_media_type,
                document_size_bytes=document_size_bytes,
                reply_token=(reply_token_value if isinstance(reply_token_value, str) else None),
                text=text,
                request_digest=hashlib.sha256(canonical.encode("utf-8")).hexdigest(),
            )
        )
    return parsed


async def download_line_message_image(
    *,
    message_id: str,
    access_token: str,
    transport: httpx.AsyncBaseTransport | None = None,
) -> tuple[bytes, str, bytes | None, str | None]:
    """Fetch and normalize one bounded image from LINE's fixed content API host."""
    content, media_type = await download_line_message_content(
        message_id=message_id,
        access_token=access_token,
        max_bytes=MAX_LINE_IMAGE_BYTES,
        allowed_media_types={"image/png", "image/jpeg", "image/gif", "image/webp"},
        transport=transport,
        content_label="image",
    )

    from xaa.runtime.image_input import decode_run_image_data_url

    data_url = f"data:{media_type};base64," + base64.b64encode(content).decode("ascii")
    try:
        return decode_run_image_data_url(data_url)
    except ValueError:
        raise ValueError("LINE image failed bounded image validation.") from None


async def download_line_message_document(
    *,
    message_id: str,
    access_token: str,
    transport: httpx.AsyncBaseTransport | None = None,
) -> bytes:
    """Fetch a bounded document from LINE's fixed content API host."""
    content, _ = await download_line_message_content(
        message_id=message_id,
        access_token=access_token,
        max_bytes=MAX_LINE_DOCUMENT_BYTES,
        allowed_media_types=None,
        transport=transport,
        content_label="document",
    )
    return content


async def download_line_message_content(
    *,
    message_id: str,
    access_token: str,
    max_bytes: int,
    allowed_media_types: set[str] | None,
    transport: httpx.AsyncBaseTransport | None,
    content_label: str,
) -> tuple[bytes, str]:
    """Stream bounded raw content from the fixed LINE content API host."""
    if _EVENT_ID.fullmatch(message_id) is None or not access_token:
        raise ValueError(f"LINE {content_label} reference or access token is invalid.")
    url = f"https://api-data.line.me/v2/bot/message/{quote(message_id, safe='')}/content"
    try:
        async with (
            httpx.AsyncClient(
                timeout=httpx.Timeout(8.0, connect=3.0),
                follow_redirects=False,
                trust_env=False,
                transport=transport,
            ) as client,
            client.stream(
                "GET",
                url,
                headers={
                    "Authorization": f"Bearer {access_token}",
                    "Accept-Encoding": "identity",
                },
            ) as response,
        ):
            if response.status_code != 200:
                if response.status_code == 429 or response.status_code >= 500:
                    raise LineImageDownloadError(
                        f"LINE {content_label} content service is temporarily unavailable."
                    )
                raise ValueError(f"LINE {content_label} content is unavailable.")
            declared_length = response.headers.get("content-length")
            if declared_length is not None:
                try:
                    parsed_length = int(declared_length)
                except ValueError:
                    raise ValueError(
                        f"LINE {content_label} has an invalid content length."
                    ) from None
                if parsed_length < 0:
                    raise ValueError(f"LINE {content_label} has an invalid content length.")
                if parsed_length > max_bytes:
                    raise ValueError(f"LINE {content_label} exceeds its size limit.")
            media_type = response.headers.get("content-type", "").split(";", 1)[0].lower()
            if allowed_media_types is not None and media_type not in allowed_media_types:
                raise ValueError(f"LINE returned an unsupported {content_label} media type.")
            content = bytearray()
            async for chunk in response.aiter_raw():
                content.extend(chunk)
                if len(content) > max_bytes:
                    raise ValueError(f"LINE {content_label} exceeds its size limit.")
    except httpx.HTTPError:
        raise LineImageDownloadError(f"LINE {content_label} content request failed.") from None
    return bytes(content), media_type


def line_request_identity(event_id: str) -> str:
    """Return a bounded idempotency key without retaining the provider event ID."""
    digest = hashlib.sha256(event_id.encode("ascii")).hexdigest()
    return f"line:{digest}"
