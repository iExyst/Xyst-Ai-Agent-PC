"""IMAP/SMTP channel with sender allowlists and durable deduplication."""

from __future__ import annotations

import asyncio
import base64
import imaplib
import json
import logging
import re
import smtplib
import sqlite3
import ssl
from collections.abc import Awaitable, Callable, Iterator
from dataclasses import dataclass
from email.message import EmailMessage, Message
from email.parser import BytesParser
from email.policy import default
from email.utils import make_msgid, parseaddr
from html.parser import HTMLParser
from typing import Any, ClassVar, cast
from uuid import uuid4

from xaa.credentials import CredentialStore
from xaa.runtime.document_input import extract_document_text
from xaa.storage.artifact_names import safe_upload_filename
from xaa.storage.runs import RunStore, utc_now
from xaa.storage.schedules import quiet_hours_active

logger = logging.getLogger(__name__)
MAX_EMAIL_BODY = 32_000
MAX_EMAIL_BYTES = 6 * 1024 * 1024
MAX_EMAIL_ATTACHMENT_BYTES = 4 * 1024 * 1024
MAX_EMAIL_IMAGE_BYTES = 3 * 1024 * 1024
IMAGE_MEDIA_TYPES = {"image/png", "image/jpeg", "image/gif", "image/webp"}
DOCUMENT_MEDIA_TYPES = {
    "application/pdf",
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    "text/plain",
    "text/markdown",
    "text/csv",
}
AUTOMATED_HEADERS = ("Auto-Submitted", "Precedence", "List-Unsubscribe", "X-Auto-Response-Suppress")
AUTOMATED_SENDERS = (
    "noreply",
    "no-reply",
    "no_reply",
    "donotreply",
    "mailer-daemon",
    "postmaster",
    "bounce",
)


@dataclass(frozen=True)
class EmailConfig:
    address: str
    password: str
    imap_host: str
    smtp_host: str
    allowed_senders: frozenset[str]
    authserv_id: str
    imap_port: int = 993
    smtp_port: int = 587
    smtp_security: str = "starttls"

    @classmethod
    def parse(cls, values: dict[str, str]) -> EmailConfig:
        address = values.get("address", "").strip().lower()
        parsed_address = parseaddr(address)[1]
        if not address or parsed_address.lower() != address or "@" not in address:
            raise ValueError("Enter a valid email address.")
        password = values.get("password", "")
        imap_host = values.get("imap_host", "").strip()
        smtp_host = values.get("smtp_host", "").strip()
        if not password or not imap_host or not smtp_host:
            raise ValueError("Email password, IMAP host and SMTP host are required.")
        if any(ch in host for host in (imap_host, smtp_host) for ch in "\r\n/@"):
            raise ValueError("Mail server host is invalid.")
        try:
            imap_port = int(values.get("imap_port", "993"))
            smtp_port = int(values.get("smtp_port", "587"))
        except ValueError as exc:
            raise ValueError("Mail server ports must be valid integers.") from exc
        if not 1 <= imap_port <= 65535 or not 1 <= smtp_port <= 65535:
            raise ValueError("Mail server ports must be between 1 and 65535.")
        security = values.get("smtp_security", "starttls").strip().lower()
        if security not in {"starttls", "tls"}:
            raise ValueError("SMTP must use STARTTLS or implicit TLS.")
        allowed = frozenset(
            item.strip().lower()
            for item in values.get("allowed_senders", "").split(",")
            if item.strip()
        )
        if not allowed or any(
            parseaddr(item)[1].lower() != item or "@" not in item for item in allowed
        ):
            raise ValueError("List at least one valid authorized sender email address.")
        authserv_id = values.get("authserv_id", "").strip().lower()
        if not re.fullmatch(r"[a-z0-9.-]{1,253}", authserv_id):
            raise ValueError("Configure the exact receiving mail server authserv-id.")
        return cls(
            address,
            password,
            imap_host,
            smtp_host,
            allowed,
            authserv_id,
            imap_port,
            smtp_port,
            security,
        )


def _automated(message: Message, sender: str) -> bool:
    lowered = sender.lower()
    if any(marker in lowered for marker in AUTOMATED_SENDERS):
        return True
    auto_submitted = (message.get("Auto-Submitted") or "no").lower()
    precedence = (message.get("Precedence") or "").lower()
    return (
        auto_submitted != "no"
        or precedence in {"bulk", "list", "junk"}
        or any(message.get(header) for header in AUTOMATED_HEADERS[2:])
    )


def _authenticated_sender(message: Message, sender: str, authserv_id: str) -> bool:
    results = message.get_all("Authentication-Results", [])
    if not results:
        return False
    trusted_headers: list[str] = []
    for raw_header in results:
        server, separator, assertions = str(raw_header).strip().partition(";")
        if not separator:
            continue
        if server.strip().lower() == authserv_id.lower():
            trusted_headers.append(assertions)
    if (
        not trusted_headers
        or str(results[0]).split(";", 1)[0].strip().lower() != authserv_id.lower()
    ):
        return False
    for assertions in trusted_headers:
        if not re.search(r"(?:^|;)\s*dmarc=pass(?:\s|;|$)", assertions, re.IGNORECASE):
            return False
        from_domain = re.search(r"(?:^|[;\s])header\.from=([^;\s]+)", assertions, re.IGNORECASE)
        if (
            not from_domain
            or from_domain.group(1).strip("<>").lower() != sender.rsplit("@", 1)[-1].lower()
        ):
            return False
    return True


def _decode_payload(payload: object, charset: str | None) -> str:
    if not isinstance(payload, bytes):
        return ""
    try:
        return payload.decode(charset or "utf-8", errors="replace")
    except LookupError:
        return payload.decode("utf-8", errors="replace")


class _EmailHtmlTextParser(HTMLParser):
    """Collect bounded visible HTML text without rendering or fetching remote content."""

    _SKIP: ClassVar[frozenset[str]] = frozenset(
        {"head", "script", "style", "template", "svg", "noscript"}
    )
    _BLOCK: ClassVar[frozenset[str]] = frozenset(
        {
            "address",
            "article",
            "blockquote",
            "br",
            "dd",
            "div",
            "dl",
            "dt",
            "fieldset",
            "figcaption",
            "figure",
            "footer",
            "form",
            "h1",
            "h2",
            "h3",
            "h4",
            "h5",
            "h6",
            "header",
            "hr",
            "li",
            "main",
            "ol",
            "p",
            "pre",
            "section",
            "table",
            "td",
            "th",
            "tr",
            "ul",
        }
    )

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self._skip_depth = 0
        self._parts: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        _ = attrs
        if tag in self._SKIP:
            self._skip_depth += 1
        elif self._skip_depth == 0 and tag in self._BLOCK:
            self._parts.append("\n")

    def handle_endtag(self, tag: str) -> None:
        if tag in self._SKIP and self._skip_depth:
            self._skip_depth -= 1
        elif self._skip_depth == 0 and tag in self._BLOCK:
            self._parts.append("\n")

    def handle_data(self, data: str) -> None:
        if self._skip_depth == 0:
            self._parts.append(data)

    def text(self) -> str:
        lines = (" ".join(line.split()) for line in "".join(self._parts).splitlines())
        return "\n".join(line for line in lines if line)[:MAX_EMAIL_BODY]


def _html_text(value: str) -> str:
    parser = _EmailHtmlTextParser()
    try:
        parser.feed(value[:MAX_EMAIL_BYTES])
        parser.close()
    except (AssertionError, ValueError):
        return ""
    return parser.text()


def _body_parts(message: Message[Any, Any]) -> Iterator[Message[Any, Any]]:
    if message.get_content_disposition() == "attachment" or message.get_filename():
        return
    if message.is_multipart():
        payload: object = message.get_payload()
        if isinstance(payload, list):
            for part in cast(list[object], payload):
                if isinstance(part, Message):
                    yield from _body_parts(cast("Message[Any, Any]", part))
        return
    yield message


def _plain_body(message: Message[Any, Any]) -> str:
    if message.is_multipart():
        html_body: str | None = None
        for part in _body_parts(message):
            content_type = part.get_content_type()
            if content_type not in {"text/plain", "text/html"}:
                continue
            payload = part.get_payload(decode=True)
            if not payload:
                continue
            decoded = _decode_payload(payload, part.get_content_charset())
            if content_type == "text/plain":
                return decoded[:MAX_EMAIL_BODY]
            if html_body is None:
                html_body = decoded
        return _html_text(html_body) if html_body is not None else ""
    for part in _body_parts(message):
        if part.get_content_type() not in {"text/plain", "text/html"}:
            continue
        payload = part.get_payload(decode=True)
        if not payload:
            continue
        decoded = _decode_payload(payload, part.get_content_charset())
        if part.get_content_type() == "text/html":
            return _html_text(decoded)
        return decoded[:MAX_EMAIL_BODY]
    return ""


def _document_attachment(
    message: Message[Any, Any],
) -> tuple[bytes, str, str, str] | None:
    """Return one bounded, extractable document attachment; ambiguity fails closed."""
    supported: list[tuple[bytes, str, str, str]] = []
    if not message.is_multipart():
        return None
    payload = message.get_payload()
    if not isinstance(payload, list):
        return None
    for item in cast(list[object], payload):
        if not isinstance(item, Message):
            continue
        if item.is_multipart() and item.get_content_type() != "message/rfc822":
            nested = _document_attachment(cast("Message[Any, Any]", item))
            if nested is not None:
                supported.append(nested)
            continue
        if item.get_content_type() == "message/rfc822":
            continue
        filename = item.get_filename()
        if item.get_content_disposition() != "attachment" and not filename:
            continue
        media_type = item.get_content_type().lower()
        if media_type not in DOCUMENT_MEDIA_TYPES:
            continue
        data = item.get_payload(decode=True)
        if not isinstance(data, bytes) or not data or len(data) > MAX_EMAIL_ATTACHMENT_BYTES:
            continue
        try:
            text = extract_document_text(data, media_type)
        except (ValueError, OSError):
            continue
        supported.append((data, media_type, safe_upload_filename(filename, media_type), text))
        # Extraction is bounded; a second candidate makes selection ambiguous.
        if len(supported) > 1:
            return None
    return supported[0] if len(supported) == 1 else None


def _has_document_attachment(message: Message[Any, Any]) -> bool:
    """Whether the message contains any named supported document attachment candidate."""
    if not message.is_multipart():
        return False
    payload = message.get_payload()
    if not isinstance(payload, list):
        return False
    for item in cast(list[object], payload):
        if not isinstance(item, Message) or item.get_content_type() == "message/rfc822":
            continue
        if item.is_multipart():
            if _has_document_attachment(cast("Message[Any, Any]", item)):
                return True
            continue
        if item.get_content_type().lower() in DOCUMENT_MEDIA_TYPES and (
            item.get_content_disposition() == "attachment" or item.get_filename()
        ):
            return True
    return False


def _image_attachment(message: Message[Any, Any]) -> tuple[bytes, str, str] | None:
    """Return one bounded image attachment; multiple images fail closed."""
    if not message.is_multipart():
        return None
    supported: list[tuple[bytes, str, str]] = []
    payload = message.get_payload()
    if not isinstance(payload, list):
        return None
    for item in cast(list[object], payload):
        if not isinstance(item, Message):
            continue
        if item.get_content_type() == "message/rfc822":
            continue
        if item.is_multipart():
            nested = _image_attachment(cast("Message[Any, Any]", item))
            if nested is not None:
                supported.append(nested)
            continue
        filename = item.get_filename()
        disposition = item.get_content_disposition()
        if disposition not in {"attachment", "inline"} and not filename:
            continue
        media_type = item.get_content_type().lower()
        if media_type not in IMAGE_MEDIA_TYPES:
            continue
        data = item.get_payload(decode=True)
        if not isinstance(data, bytes) or not data or len(data) > MAX_EMAIL_IMAGE_BYTES:
            continue
        supported.append((data, media_type, safe_upload_filename(filename, media_type)))
        if len(supported) > 1:
            return None
    return supported[0] if len(supported) == 1 else None


def _image_data(
    message: Message[Any, Any],
) -> tuple[bytes, str, bytes | None, str | None, str] | None:
    """Safely decode an attached image and normalize first-frame GIF/WebP input."""
    attachment = _image_attachment(message)
    if attachment is None:
        return None
    content, media_type, filename = attachment
    data_url = f"data:{media_type};base64," + base64.b64encode(content).decode("ascii")
    from xaa.runtime.image_input import decode_run_image_data_url

    try:
        normalized, normalized_type, original, original_type = decode_run_image_data_url(data_url)
        return normalized, normalized_type, original, original_type, filename
    except ValueError:
        return None


class EmailStore:
    def __init__(self, runs: RunStore) -> None:
        self.runs = runs

    def save_config(self, config: EmailConfig) -> str:
        identity = config.address
        values = {
            "imap_host": config.imap_host,
            "imap_port": str(config.imap_port),
            "smtp_host": config.smtp_host,
            "smtp_port": str(config.smtp_port),
            "smtp_security": config.smtp_security,
            "allowed_senders": ",".join(sorted(config.allowed_senders)),
            "authserv_id": config.authserv_id,
        }
        now = utc_now()
        with self.runs.connection() as connection:
            connection.execute(
                "INSERT INTO email_mailboxes(id,address,config_json,created_at,updated_at) VALUES(?,?,?,?,?) "
                "ON CONFLICT(address) DO UPDATE SET config_json=excluded.config_json,updated_at=excluded.updated_at",
                (identity, identity, json.dumps(values, separators=(",", ":")), now, now),
            )
        return identity

    def remove_config(self, address: str) -> None:
        with self.runs.connection() as connection:
            connection.execute("DELETE FROM email_mailboxes WHERE address=?", (address,))

    def mailbox(self, address: str) -> dict[str, Any] | None:
        with self.runs.connection() as connection:
            row = connection.execute(
                "SELECT * FROM email_mailboxes WHERE address=?", (address,)
            ).fetchone()
        return dict(row) if row else None

    def poll_cursor(self, mailbox_id: str, uid_validity: str) -> int:
        with self.runs.connection() as connection:
            connection.execute("BEGIN IMMEDIATE")
            row = connection.execute(
                "SELECT uid_validity,last_uid FROM email_mailboxes WHERE id=?", (mailbox_id,)
            ).fetchone()
            if row is None:
                raise ValueError("Email mailbox is no longer configured.")
            if row["uid_validity"] != uid_validity:
                connection.execute(
                    "UPDATE email_mailboxes SET uid_validity=?,last_uid=0,updated_at=? WHERE id=?",
                    (uid_validity, utc_now(), mailbox_id),
                )
                return 0
            return int(row["last_uid"])

    def advance_cursor(self, mailbox_id: str, uid_validity: str, uid: str) -> None:
        with self.runs.connection() as connection:
            connection.execute(
                "UPDATE email_mailboxes SET last_uid=max(last_uid,?),updated_at=? WHERE id=? AND uid_validity=?",
                (int(uid), utc_now(), mailbox_id, uid_validity),
            )

    def record_oversized_message(self, mailbox_id: str, uid_validity: str, uid: str) -> None:
        """Persist a bounded rejection so one oversized UID cannot stall mailbox polling."""
        now = utc_now()
        with self.runs.connection() as connection:
            connection.execute(
                "INSERT OR IGNORE INTO email_messages "
                "(mailbox_id,uid_validity,uid,message_id,sender,state,created_at,updated_at) "
                "VALUES(?,?,?,NULL,NULL,'rejected_oversize',?,?)",
                (mailbox_id, uid_validity, uid, now, now),
            )

    def status(self, address: str | None) -> dict[str, Any]:
        if address is None:
            return {
                "configured": False,
                "address": None,
                "processed_messages": 0,
                "authorized_senders": [],
                "deliveries": {},
                "unknown_deliveries": [],
            }
        with self.runs.connection() as connection:
            mailbox = connection.execute(
                "SELECT id,config_json FROM email_mailboxes WHERE address=?", (address,)
            ).fetchone()
            if mailbox is None:
                return {
                    "configured": False,
                    "address": None,
                    "processed_messages": 0,
                    "authorized_senders": [],
                    "deliveries": {},
                    "unknown_deliveries": [],
                }
            count = connection.execute(
                "SELECT count(*) FROM email_messages WHERE mailbox_id=?", (mailbox["id"],)
            ).fetchone()[0]
            rows = connection.execute(
                "SELECT delivery_state,count(*) AS amount FROM email_messages WHERE mailbox_id=? AND delivery_state IS NOT NULL GROUP BY delivery_state",
                (mailbox["id"],),
            ).fetchall()
            unknown_deliveries = connection.execute(
                "SELECT uid_validity,uid,sender,run_id,updated_at FROM email_messages WHERE mailbox_id=? AND delivery_state='unknown' ORDER BY updated_at,uid_validity,uid",
                (mailbox["id"],),
            ).fetchall()
            config = json.loads(mailbox["config_json"])
            allowed = {
                item.strip().lower()
                for item in str(config.get("allowed_senders", "")).split(",")
                if item.strip()
            }
            authorized_senders = [
                str(row[0])
                for row in connection.execute(
                    "SELECT external_identity FROM channel_bindings WHERE channel='email' "
                    "AND account_id=? AND authorized=1 ORDER BY external_identity",
                    (mailbox["id"],),
                ).fetchall()
                if str(row[0]) in allowed
            ]
        return {
            "configured": True,
            "address": address,
            "processed_messages": int(count),
            "authorized_senders": authorized_senders,
            "deliveries": {str(row["delivery_state"]): int(row["amount"]) for row in rows},
            "unknown_deliveries": [
                {
                    "uid_validity": str(row["uid_validity"]),
                    "uid": str(row["uid"]),
                    "sender": str(row["sender"]) if row["sender"] is not None else None,
                    "run_id": str(row["run_id"]) if row["run_id"] is not None else None,
                    "updated_at": str(row["updated_at"]),
                }
                for row in unknown_deliveries
            ],
        }

    def reconcile_delivery(
        self, address: str, uid_validity: str, uid: str, resolution: str
    ) -> bool:
        if resolution not in {"delivered", "retry"}:
            raise ValueError("Invalid email delivery reconciliation.")
        now = utc_now()
        state = "sent" if resolution == "delivered" else "pending"
        with self.runs.connection() as connection:
            connection.execute("BEGIN IMMEDIATE")
            mailbox = connection.execute(
                "SELECT id FROM email_mailboxes WHERE address=?", (address,)
            ).fetchone()
            if mailbox is None:
                return False
            mailbox_id = str(mailbox["id"])
            changed = connection.execute(
                "UPDATE email_messages SET delivery_state=?,updated_at=? WHERE mailbox_id=? AND uid_validity=? AND uid=? AND delivery_state='unknown'",
                (state, now, mailbox_id, uid_validity, uid),
            ).rowcount
            if changed != 1:
                return False
            connection.execute(
                "INSERT INTO email_delivery_reconciliations (id,mailbox_id,uid_validity,uid,resolution,resolved_at) VALUES (?,?,?,?,?,?)",
                (str(uuid4()), mailbox_id, uid_validity, uid, resolution, now),
            )
        return True

    def accept_message(
        self,
        mailbox_id: str,
        uid_validity: str,
        uid: str,
        raw: bytes,
        model: str | None,
        *,
        vision_supported: bool = False,
    ) -> str | None:
        if len(raw) > MAX_EMAIL_BYTES:
            return None
        message = cast(Message, BytesParser(policy=default).parsebytes(raw))
        raw_sender = str(message.get("From", ""))
        if len(raw_sender) > 2048:
            return None
        sender = parseaddr(raw_sender)[1].strip().lower()
        candidate_message_id = str(message.get("Message-ID", ""))
        message_id = (
            candidate_message_id
            if len(candidate_message_id) <= 998
            and "\r" not in candidate_message_id
            and "\n" not in candidate_message_id
            else None
        )
        with self.runs.connection() as connection:
            mailbox = connection.execute(
                "SELECT * FROM email_mailboxes WHERE id=?", (mailbox_id,)
            ).fetchone()
            if mailbox is None:
                return None
            options = json.loads(mailbox["config_json"])
            allowed = {
                item.strip().lower()
                for item in options["allowed_senders"].split(",")
                if item.strip()
            }
            connection.execute("BEGIN IMMEDIATE")
            inserted = connection.execute(
                "INSERT OR IGNORE INTO email_messages(mailbox_id,uid_validity,uid,message_id,sender,state,created_at,updated_at) VALUES(?,?,?,?,?,'processing',?,?)",
                (mailbox_id, uid_validity, uid, message_id, sender, utc_now(), utc_now()),
            ).rowcount
            if inserted == 0:
                return None
            body = _plain_body(message).strip()
            if (
                sender not in allowed
                or not _authenticated_sender(message, sender, str(options.get("authserv_id", "")))
                or _automated(message, sender)
                or not body
                or model is None
            ):
                connection.execute(
                    "UPDATE email_messages SET state=? WHERE mailbox_id=? AND uid_validity=? AND uid=?",
                    ("ignored", mailbox_id, uid_validity, uid),
                )
                return None
            attachment = _document_attachment(message)
            extracted_document_text = attachment[3] if attachment else None
            has_document_candidate = _has_document_attachment(message)
            image = _image_data(message) if not has_document_candidate else None
            if image is not None and not vision_supported:
                connection.execute(
                    "UPDATE email_messages SET state='ignored' WHERE mailbox_id=? AND uid_validity=? AND uid=?",
                    (mailbox_id, uid_validity, uid),
                )
                return None
            session = connection.execute(
                "SELECT s.id FROM channel_bindings b JOIN sessions s ON s.id=b.session_id WHERE b.channel='email' AND b.account_id=? AND b.external_identity=? AND b.authorized=1",
                (mailbox_id, sender),
            ).fetchone()
            session_id = str(session["id"]) if session else str(uuid4())
            now = utc_now()
            if session is None:
                connection.execute(
                    "INSERT INTO sessions(id,channel,account_id,title,created_at,updated_at) VALUES(?,?,?,?,?,?)",
                    (session_id, "email", mailbox_id, f"Email from {sender}", now, now),
                )
                connection.execute(
                    "INSERT INTO channel_bindings(id,channel,account_id,external_identity,session_id,identity_link_id,authorized,created_at) VALUES(?,?,?,?,?,NULL,1,?)",
                    (str(uuid4()), "email", mailbox_id, sender, session_id, now),
                )
            run_id = str(uuid4())
            connection.execute(
                "INSERT INTO runs(id,objective,acceptance_criteria,workspace,mode,model,state,created_at,updated_at) VALUES(?,?, '[]',NULL,'observe',?,'queued',?,?)",
                (run_id, body[:MAX_EMAIL_BODY], model, now, now),
            )
            connection.execute(
                "INSERT INTO run_limits(run_id,max_iterations,max_seconds) VALUES(?,8,900)",
                (run_id,),
            )
            connection.execute("INSERT INTO run_checks(run_id,checks) VALUES(?,'[]')", (run_id,))
            from xaa.storage.runs import RunStore as _RunStore

            _RunStore.record_event(
                connection,
                run_id,
                "run.created",
                {
                    "channel": "email",
                    "email_uid": uid,
                    "message_id": message_id,
                    "memory_scope": f"channel-session:{session_id}",
                },
            )
            _RunStore.record_event(
                connection,
                run_id,
                "message.user",
                {"message": {"role": "user", "content": body[:MAX_EMAIL_BODY]}},
            )
            sequence = connection.execute(
                "SELECT COALESCE(MAX(sequence),0)+1 FROM messages WHERE session_id=?", (session_id,)
            ).fetchone()[0]
            connection.execute(
                "INSERT INTO messages(id,session_id,sequence,role,content,created_at) VALUES(?,?,?,'user',?,?)",
                (str(uuid4()), session_id, sequence, body[:MAX_EMAIL_BODY], now),
            )
            connection.execute("UPDATE sessions SET updated_at=? WHERE id=?", (now, session_id))
            connection.execute(
                "UPDATE email_messages SET session_id=?,run_id=?,state='queued',delivery_state='pending',updated_at=? WHERE mailbox_id=? AND uid_validity=? AND uid=?",
                (session_id, run_id, now, mailbox_id, uid_validity, uid),
            )
            if attachment is not None and extracted_document_text is not None:
                self.runs.insert_document_artifacts(
                    connection,
                    run_id,
                    attachment[0],
                    attachment[1],
                    extracted_document_text,
                    attachment[2],
                )
            elif image is not None:
                self.runs.insert_image_artifacts(
                    connection,
                    run_id,
                    image[0],
                    image[1],
                    image[4],
                    original_content=image[2],
                    original_media_type=image[3],
                )
            return run_id

    def claim_delivery(self, mailbox_id: str) -> dict[str, str] | None:
        with self.runs.connection() as connection:
            connection.execute("BEGIN IMMEDIATE")
            row = connection.execute(
                "SELECT m.uid_validity,m.uid,m.message_id,m.sender,m.run_id,r.state FROM email_messages m JOIN runs r ON r.id=m.run_id WHERE m.mailbox_id=? AND m.delivery_state='pending' ORDER BY m.created_at LIMIT 1",
                (mailbox_id,),
            ).fetchone()
            if row is None or row["state"] not in {"completed", "failed", "blocked", "cancelled"}:
                return None
            content = connection.execute(
                "SELECT payload FROM run_events WHERE run_id=? AND event_type='model.message' ORDER BY sequence DESC LIMIT 1",
                (row["run_id"],),
            ).fetchone()
            if row["state"] == "completed" and content:
                answer = str(json.loads(content["payload"]).get("message", {}).get("content", ""))
            else:
                answer = (
                    "Your X.A.A. run needs attention. Please review its status in the desktop app."
                )
            answer = answer[:MAX_EMAIL_BODY]
            connection.execute(
                "UPDATE email_messages SET delivery_state='sending',updated_at=? WHERE mailbox_id=? AND uid_validity=? AND uid=? AND delivery_state='pending'",
                (utc_now(), mailbox_id, row["uid_validity"], row["uid"]),
            )
            return {
                "uid_validity": str(row["uid_validity"]),
                "uid": str(row["uid"]),
                "sender": str(row["sender"]),
                "subject": "X.A.A. task result",
                "in_reply_to": str(row["message_id"] or ""),
                "body": answer,
            }

    def finish_delivery(
        self, mailbox_id: str, delivery: dict[str, str], state: str, message_id: str | None = None
    ) -> None:
        if state not in {"sent", "failed", "unknown"}:
            raise ValueError("Invalid email delivery state.")
        with self.runs.connection() as connection:
            connection.execute(
                "UPDATE email_messages SET delivery_state=?,delivery_message_id=?,updated_at=? WHERE mailbox_id=? AND uid_validity=? AND uid=? AND delivery_state='sending'",
                (
                    state,
                    message_id,
                    utc_now(),
                    mailbox_id,
                    delivery["uid_validity"],
                    delivery["uid"],
                ),
            )

    def reconcile_sends(self) -> int:
        with self.runs.connection() as connection:
            return connection.execute(
                "UPDATE email_messages SET delivery_state='unknown',updated_at=? WHERE delivery_state='sending'",
                (utc_now(),),
            ).rowcount

    def claim_schedule_delivery(
        self,
        mailbox_id: str,
        allowed_senders: frozenset[str],
        *,
        now: Any = None,
    ) -> dict[str, str] | None:
        from datetime import UTC, datetime

        from xaa.runtime.states import RunState

        current = now or datetime.now(UTC)
        if current.tzinfo is None:
            raise ValueError("Delivery clock must be timezone-aware.")
        current = current.astimezone(UTC)
        with self.runs.connection() as connection:
            connection.execute("BEGIN IMMEDIATE")
            rows = connection.execute(
                "SELECT d.execution_id,d.external_identity,d.result_external_identity,"
                "d.failure_external_identity,e.run_id,r.state,s.quiet_hours,s.timezone "
                "FROM schedule_deliveries d JOIN schedule_executions e ON e.id=d.execution_id "
                "JOIN runs r ON r.id=e.run_id JOIN schedules s ON s.id=e.schedule_id "
                "WHERE d.account_id=? AND d.state='pending' "
                "AND COALESCE(d.next_attempt_at,'')<=? AND r.state IN (?,?,?,?) "
                "ORDER BY d.created_at",
                (
                    mailbox_id,
                    current.isoformat(),
                    RunState.COMPLETED.value,
                    RunState.FAILED.value,
                    RunState.BLOCKED.value,
                    RunState.CANCELLED.value,
                ),
            ).fetchall()
            for row in rows:
                completed = str(row["state"]) == RunState.COMPLETED.value
                if completed and row["result_external_identity"] is None:
                    connection.execute(
                        "UPDATE schedule_deliveries SET state='sent',updated_at=? "
                        "WHERE execution_id=? AND state='pending'",
                        (utc_now(), row["execution_id"]),
                    )
                    connection.execute(
                        "UPDATE schedule_executions SET delivery_evidence='not_required' WHERE id=?",
                        (row["execution_id"],),
                    )
                    continue
                recipient = (
                    row["result_external_identity"]
                    if completed
                    else row["failure_external_identity"]
                )
                recipient = recipient or row["external_identity"]
                binding = connection.execute(
                    "SELECT 1 FROM channel_bindings WHERE channel='email' AND account_id=? "
                    "AND external_identity=? AND authorized=1",
                    (mailbox_id, recipient),
                ).fetchone()
                if str(recipient) not in allowed_senders or binding is None:
                    connection.execute(
                        "UPDATE schedule_deliveries SET state='revoked',updated_at=? "
                        "WHERE execution_id=? AND state='pending'",
                        (utc_now(), row["execution_id"]),
                    )
                    connection.execute(
                        "UPDATE schedule_executions SET delivery_evidence='revoked' WHERE id=?",
                        (row["execution_id"],),
                    )
                    continue
                if quiet_hours_active(row["quiet_hours"], str(row["timezone"]), current):
                    continue
                content = (
                    connection.execute(
                        "SELECT payload FROM run_events WHERE run_id=? AND event_type='model.message' "
                        "ORDER BY sequence DESC",
                        (row["run_id"],),
                    ).fetchall()
                    if completed
                    else []
                )
                answer = None
                for event in content:
                    raw_payload: object = json.loads(event["payload"])
                    payload = (
                        cast(dict[object, object], raw_payload)
                        if isinstance(raw_payload, dict)
                        else {}
                    )
                    raw_message = payload.get("message")
                    message = (
                        cast(dict[object, object], raw_message)
                        if isinstance(raw_message, dict)
                        else {}
                    )
                    candidate = message.get("content")
                    if isinstance(candidate, str) and candidate.strip():
                        answer = candidate.strip()
                        break
                if completed and answer is None:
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
                    continue
                if answer is None:
                    answer = "X.A.A. could not complete this scheduled objective. Open the desktop app to review the saved run status."
                changed = connection.execute(
                    "UPDATE schedule_deliveries SET external_identity=?,chat_id=?,state='sending',"
                    "attempt_count=attempt_count+1,next_attempt_at=NULL,updated_at=? "
                    "WHERE execution_id=? AND state='pending'",
                    (recipient, recipient, current.isoformat(), row["execution_id"]),
                ).rowcount
                if changed != 1:
                    return None
                connection.execute(
                    "UPDATE schedule_executions SET delivery_evidence='sending' WHERE id=?",
                    (row["execution_id"],),
                )
                return {
                    "execution_id": str(row["execution_id"]),
                    "sender": str(recipient),
                    "subject": "X.A.A. scheduled task result",
                    "in_reply_to": "",
                    "body": answer[:MAX_EMAIL_BODY],
                }
        return None

    def finish_schedule_delivery(
        self,
        execution_id: str,
        state: str,
        delivery_message_id: str | None = None,
        delivery_error: str | None = None,
        delivery_verified: bool | None = None,
    ) -> None:
        if state not in {"sent", "failed", "unknown"}:
            raise ValueError("Invalid email schedule delivery state.")
        with self.runs.connection() as connection:
            connection.execute("BEGIN IMMEDIATE")
            changed = connection.execute(
                "UPDATE schedule_deliveries SET state=?,message_id=?,delivery_error=?,delivery_verified=?,next_attempt_at=NULL,updated_at=? "
                "WHERE execution_id=? AND state='sending'",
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

    def reconcile_abandoned_schedule_sends(self) -> int:
        with self.runs.connection() as connection:
            connection.execute("BEGIN IMMEDIATE")
            rows = connection.execute(
                "SELECT execution_id FROM schedule_deliveries WHERE account_id IN "
                "(SELECT id FROM email_mailboxes) AND state='sending'"
            ).fetchall()
            changed = connection.execute(
                "UPDATE schedule_deliveries SET state='unknown',"
                "delivery_error='Email delivery outcome is unknown after process interruption.',updated_at=? WHERE account_id IN "
                "(SELECT id FROM email_mailboxes) AND state='sending'",
                (utc_now(),),
            ).rowcount
            for row in rows:
                connection.execute(
                    "UPDATE schedule_executions SET delivery_evidence='unknown' WHERE id=?",
                    (row["execution_id"],),
                )
            return changed


class EmailService:
    """Poll one configured mailbox and route authorized senders via the shared supervisor."""

    def __init__(
        self,
        runs: RunStore,
        credentials: CredentialStore,
        submit: Callable[[str], None],
        *,
        imap_factory: Callable[..., Any] = imaplib.IMAP4_SSL,
        smtp_factory: Callable[..., Any] = smtplib.SMTP,
        smtps_factory: Callable[..., Any] = smtplib.SMTP_SSL,
        model_catalog: Callable[[], Awaitable[list[Any]]] | None = None,
    ) -> None:
        self.runs, self.store, self.credentials, self.submit = (
            runs,
            EmailStore(runs),
            credentials,
            submit,
        )
        self.imap_factory, self.smtp_factory, self.smtps_factory = (
            imap_factory,
            smtp_factory,
            smtps_factory,
        )
        self.model_catalog = model_catalog
        self.task: asyncio.Task[None] | None = None
        self._schedule_recovery_complete = False

    def start(self) -> None:
        if self.task is None:
            self.task = asyncio.create_task(self.run(), name="email-channel")

    async def close(self) -> None:
        task, self.task = self.task, None
        if task:
            task.cancel()
            await asyncio.gather(task, return_exceptions=True)

    async def run(self) -> None:
        while True:
            try:
                if not self._schedule_recovery_complete:
                    self.store.reconcile_abandoned_schedule_sends()
                    self._schedule_recovery_complete = True
                await self.cycle()
            except asyncio.CancelledError:
                raise
            except (
                OSError,
                RuntimeError,
                TypeError,
                ValueError,
                sqlite3.Error,
                smtplib.SMTPException,
                imaplib.IMAP4.error,
            ) as exc:
                logger.error("Email adapter cycle failed (%s)", type(exc).__name__)
            await asyncio.sleep(15)

    async def cycle(self) -> None:
        raw_config = self.credentials.get("email-mailbox-config")
        if not raw_config:
            return
        parsed_config: object = json.loads(raw_config)
        if not isinstance(parsed_config, dict):
            raise TypeError("Stored email configuration is malformed.")
        raw_values = cast(dict[object, object], parsed_config)
        if any(
            not isinstance(key, str) or not isinstance(value, str)
            for key, value in raw_values.items()
        ):
            raise TypeError("Stored email configuration is malformed.")
        values = cast(dict[str, str], parsed_config)
        values["password"] = self.credentials.get("email-mailbox-password") or ""
        config = EmailConfig.parse(values)
        mailbox = self.store.mailbox(config.address)
        if mailbox is None:
            return
        mailbox_id = str(mailbox["id"])
        self.store.reconcile_sends()
        model = None
        with self.runs.connection() as connection:
            row = connection.execute(
                "SELECT selected_model FROM provider_profiles WHERE id='lm-studio'"
            ).fetchone()
            model = str(row[0]) if row and row[0] else None
        received = await asyncio.to_thread(self._fetch, config, mailbox_id)
        for validity, uid, raw in received:
            if raw is None:
                self.store.record_oversized_message(mailbox_id, validity, uid)
            else:
                vision_supported = False
                if model is not None and self.model_catalog is not None:
                    parsed_message = cast(Message, BytesParser(policy=default).parsebytes(raw))
                    if _image_attachment(parsed_message) is not None:
                        try:
                            models = await self.model_catalog()
                            vision_supported = any(
                                getattr(item, "id", None) == model
                                and getattr(getattr(item, "capabilities", None), "vision", False)
                                for item in models
                            )
                        except (RuntimeError, ValueError, OSError):
                            vision_supported = False
                run_id = self.store.accept_message(
                    mailbox_id,
                    validity,
                    uid,
                    raw,
                    model,
                    vision_supported=vision_supported,
                )
                if run_id:
                    self.submit(run_id)
            self.store.advance_cursor(mailbox_id, validity, uid)
        while delivery := self.store.claim_delivery(mailbox_id):
            try:
                send_task = asyncio.create_task(asyncio.to_thread(self._send, config, delivery))
                try:
                    sent_id = await asyncio.shield(send_task)
                except asyncio.CancelledError:
                    try:
                        await asyncio.shield(send_task)
                    except (
                        OSError,
                        RuntimeError,
                        TypeError,
                        ValueError,
                        smtplib.SMTPException,
                        ssl.SSLError,
                    ):
                        pass
                    raise
            except smtplib.SMTPRecipientsRefused:
                self.store.finish_delivery(mailbox_id, delivery, "failed")
            except (smtplib.SMTPException, OSError, ssl.SSLError):
                self.store.finish_delivery(mailbox_id, delivery, "unknown")
            else:
                self.store.finish_delivery(mailbox_id, delivery, "sent", sent_id)
        while delivery := self.store.claim_schedule_delivery(mailbox_id, config.allowed_senders):
            execution_id = delivery["execution_id"]
            try:
                send_task = asyncio.create_task(asyncio.to_thread(self._send, config, delivery))
                try:
                    sent_id = await asyncio.shield(send_task)
                except asyncio.CancelledError:
                    try:
                        await asyncio.shield(send_task)
                    except (
                        OSError,
                        RuntimeError,
                        TypeError,
                        ValueError,
                        smtplib.SMTPException,
                        ssl.SSLError,
                    ):
                        pass
                    raise
            except smtplib.SMTPRecipientsRefused:
                self.store.finish_schedule_delivery(
                    execution_id,
                    "failed",
                    delivery_error="Email provider refused the scheduled recipient.",
                )
            except (smtplib.SMTPException, OSError, ssl.SSLError):
                self.store.finish_schedule_delivery(
                    execution_id,
                    "unknown",
                    delivery_error="Email delivery outcome is unknown after a transport error.",
                )
            else:
                self.store.finish_schedule_delivery(
                    execution_id, "sent", sent_id, delivery_verified=bool(sent_id)
                )

    def _fetch(self, config: EmailConfig, mailbox_id: str) -> list[tuple[str, str, bytes | None]]:
        client: Any = self.imap_factory(
            config.imap_host, config.imap_port, ssl_context=ssl.create_default_context(), timeout=15
        )
        try:
            client.login(config.address, config.password)
            status, data = client.select("INBOX", readonly=True)
            if status != "OK":
                return []
            validity_result = client.response("UIDVALIDITY")
            validity = ""
            try:
                validity = str(validity_result[1][0].decode("ascii", errors="strict"))
            except (IndexError, TypeError, AttributeError):
                raise ValueError("IMAP server did not provide UIDVALIDITY.") from None
            if not validity.isdigit() or validity == "0":
                raise ValueError("IMAP server returned invalid UIDVALIDITY.")
            last_uid = self.store.poll_cursor(mailbox_id, validity)
            status, data = client.uid("search", None, f"UID {last_uid + 1}:*")
            if status != "OK" or not data or not data[0]:
                return []
            results: list[tuple[str, str, bytes | None]] = []
            for raw_uid in bytes(data[0]).split()[:20]:
                uid = raw_uid.decode("ascii", errors="strict")
                fetch_status, fetched = client.uid(
                    "fetch", uid, f"(BODY.PEEK[]<0.{MAX_EMAIL_BYTES + 1}>)"
                )
                if fetch_status != "OK" or not fetched or not isinstance(fetched[0], tuple):
                    # Preserve the cursor at the first unresolved UID. Advancing past it
                    # would permanently lose a message after a transient server error.
                    break
                raw = bytes(fetched[0][1])
                results.append((validity, uid, raw if len(raw) <= MAX_EMAIL_BYTES else None))
            return results
        finally:
            try:
                client.logout()
            except (OSError, imaplib.IMAP4.error):
                pass

    def _send(self, config: EmailConfig, delivery: dict[str, str]) -> str:
        message = EmailMessage()
        message["From"] = config.address
        message["To"] = delivery["sender"]
        message["Subject"] = delivery["subject"]
        message["Message-ID"] = make_msgid(domain=config.address.rsplit("@", 1)[-1])
        message["Auto-Submitted"] = "auto-generated"
        if delivery["in_reply_to"]:
            message["In-Reply-To"] = delivery["in_reply_to"]
            message["References"] = delivery["in_reply_to"]
        message.set_content(delivery["body"][:MAX_EMAIL_BODY])
        client: smtplib.SMTP
        if config.smtp_security == "tls":
            client = self.smtps_factory(
                config.smtp_host, config.smtp_port, timeout=15, context=ssl.create_default_context()
            )
        else:
            client = self.smtp_factory(config.smtp_host, config.smtp_port, timeout=15)
            client.starttls(context=ssl.create_default_context())
        try:
            client.login(config.address, config.password)
            client.send_message(message)
            return str(message["Message-ID"])
        finally:
            try:
                client.quit()
            except (OSError, smtplib.SMTPException):
                client.close()
