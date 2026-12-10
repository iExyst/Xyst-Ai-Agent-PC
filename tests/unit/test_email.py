from __future__ import annotations

import asyncio
import base64
import json
import smtplib
import socketserver
import ssl
import threading
from datetime import UTC, datetime, timedelta
from email.message import EmailMessage
from email.utils import make_msgid
from ipaddress import ip_address
from typing import Any

import pytest
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.x509.oid import NameOID
from pydantic import SecretStr
from starlette.testclient import TestClient
from xaa.channels.email import (
    MAX_EMAIL_BYTES,
    EmailConfig,
    EmailService,
    EmailStore,
    _automated,
    _plain_body,
)
from xaa.storage.runs import RunStore, utc_now


class MemoryCredentials:
    def __init__(self) -> None:
        self.values: dict[str, str] = {}

    def get(self, profile: str = "lm-studio") -> str | None:
        return self.values.get(profile)

    def set(self, token: str, profile: str = "lm-studio") -> None:
        self.values[profile] = token

    def delete(self, profile: str = "lm-studio") -> None:
        self.values.pop(profile, None)


def test_scheduled_email_uses_allowlisted_binding_and_unknown_requires_reconciliation(
    workspace_tmp_path,
) -> None:
    from xaa.scheduler.service import ScheduleService
    from xaa.storage.schedules import ScheduleStore

    runs = RunStore(workspace_tmp_path / "scheduled-email.sqlite3")
    email = EmailStore(runs)
    config = EmailConfig(
        address="agent@example.test",
        password="secret",
        imap_host="imap.example.test",
        smtp_host="smtp.example.test",
        allowed_senders=frozenset({"owner@example.test"}),
        authserv_id="mx.example.test",
    )
    mailbox_id = email.save_config(config)
    with runs.connection() as connection:
        connection.execute(
            "INSERT INTO channel_bindings(id,channel,account_id,external_identity,session_id,identity_link_id,authorized,created_at) VALUES('email-owner','email',?,?,NULL,NULL,1,?)",
            (mailbox_id, "owner@example.test", utc_now()),
        )
    schedules = ScheduleStore(runs)
    schedule = schedules.create(
        objective="Produce a scheduled report",
        acceptance_criteria=[],
        workspace=None,
        model="fixture/model",
        start_at=datetime(2030, 1, 2, 12),
        frequency="once",
        timezone="UTC",
        missed_run_policy="run_once",
        max_iterations=2,
        max_seconds=60,
        quiet_hours="11:00-13:00",
        delivery_destination="email:agent@example.test:owner@example.test",
        failure_notification_destination="email:agent@example.test:owner@example.test",
    )
    submitted: list[str] = []
    service = ScheduleService(runs, submitted.append)
    assert service.tick(datetime(2030, 1, 2, 12, tzinfo=UTC)) == submitted
    assert len(submitted) == 1
    run_id = submitted[0]
    with runs.connection() as connection:
        connection.execute(
            "UPDATE runs SET state='completed',updated_at=? WHERE id=?", (utc_now(), run_id)
        )
        from xaa.storage.runs import RunStore as _RunStore

        _RunStore.record_event(
            connection,
            run_id,
            "model.message",
            {"message": {"role": "assistant", "content": "Scheduled report complete."}},
        )
    assert (
        email.claim_schedule_delivery(
            mailbox_id, config.allowed_senders, now=datetime(2030, 1, 2, 12, tzinfo=UTC)
        )
        is None
    )
    delivery = email.claim_schedule_delivery(
        mailbox_id, config.allowed_senders, now=datetime(2030, 1, 2, 14, tzinfo=UTC)
    )
    assert delivery is not None
    assert delivery["sender"] == "owner@example.test"
    assert delivery["body"] == "Scheduled report complete."
    email.finish_schedule_delivery(
        delivery["execution_id"],
        "unknown",
        delivery_error="Email delivery outcome is unknown.",
    )
    with runs.connection() as connection:
        assert (
            connection.execute(
                "SELECT delivery_error FROM schedule_deliveries WHERE execution_id=?",
                (delivery["execution_id"],),
            ).fetchone()["delivery_error"]
            == "Email delivery outcome is unknown."
        )
    assert email.claim_schedule_delivery(mailbox_id, config.allowed_senders) is None
    assert email.reconcile_abandoned_schedule_sends() == 0
    assert (
        schedules.reconcile_delivery(
            schedule["id"],
            delivery["execution_id"],
            mailbox_id,
            "retry",
            channel="email",
            expected_identity="owner@example.test",
        )
        == "resolved"
    )
    assert (
        email.claim_schedule_delivery(
            mailbox_id, config.allowed_senders, now=datetime(2030, 1, 2, 14, tzinfo=UTC)
        )
        is not None
    )


def test_scheduled_email_revokes_removed_authorization_and_recovers_crash_as_unknown(
    workspace_tmp_path,
) -> None:
    from xaa.scheduler.service import ScheduleService
    from xaa.storage.schedules import ScheduleStore

    runs = RunStore(workspace_tmp_path / "scheduled-email-recovery.sqlite3")
    email = EmailStore(runs)
    config = EmailConfig(
        address="agent@example.test",
        password="secret",
        imap_host="imap.example.test",
        smtp_host="smtp.example.test",
        allowed_senders=frozenset({"owner@example.test"}),
        authserv_id="mx.example.test",
    )
    mailbox_id = email.save_config(config)
    with runs.connection() as connection:
        connection.execute(
            "INSERT INTO channel_bindings(id,channel,account_id,external_identity,session_id,identity_link_id,authorized,created_at) VALUES('email-owner','email',?,?,NULL,NULL,0,?)",
            (mailbox_id, "owner@example.test", utc_now()),
        )
    schedule = ScheduleStore(runs).create(
        objective="Produce a scheduled report",
        acceptance_criteria=[],
        workspace=None,
        model="fixture/model",
        start_at=datetime(2030, 1, 2, 12),
        frequency="once",
        timezone="UTC",
        missed_run_policy="run_once",
        max_iterations=2,
        max_seconds=60,
        delivery_destination="email:agent@example.test:owner@example.test",
        failure_notification_destination="email:agent@example.test:owner@example.test",
    )
    submitted: list[str] = []
    ScheduleService(runs, submitted.append).tick(datetime(2030, 1, 2, 12, tzinfo=UTC))
    with runs.connection() as connection:
        connection.execute(
            "UPDATE runs SET state='failed',updated_at=? WHERE id=?", (utc_now(), submitted[0])
        )
    assert email.claim_schedule_delivery(mailbox_id, config.allowed_senders) is None
    with runs.connection() as connection:
        state = connection.execute("SELECT state FROM schedule_deliveries").fetchone()[0]
    assert state == "revoked"
    reopened = EmailStore(RunStore(runs.path))
    with reopened.runs.connection() as connection:
        connection.execute(
            "UPDATE schedule_deliveries SET state='sending' WHERE execution_id IN "
            "(SELECT id FROM schedule_executions WHERE schedule_id=?)",
            (schedule["id"],),
        )
    assert reopened.reconcile_abandoned_schedule_sends() == 1
    with reopened.runs.connection() as connection:
        state = connection.execute("SELECT state FROM schedule_deliveries").fetchone()[0]
    assert state == "unknown"


@pytest.mark.parametrize(
    ("transport_result", "expected_state"),
    [("sent", "sent"), ("refused", "failed"), ("ambiguous", "unknown")],
)
def test_email_service_cycle_classifies_scheduled_delivery_once(
    workspace_tmp_path, monkeypatch, transport_result: str, expected_state: str
) -> None:
    from xaa.scheduler.service import ScheduleService
    from xaa.storage.schedules import ScheduleStore

    runs = RunStore(workspace_tmp_path / "scheduled-email-cycle.sqlite3")
    store = EmailStore(runs)
    config = EmailConfig(
        address="agent@example.test",
        password="fixture-password",
        imap_host="imap.example.test",
        smtp_host="smtp.example.test",
        allowed_senders=frozenset({"owner@example.test"}),
        authserv_id="mx.example.test",
    )
    mailbox_id = store.save_config(config)
    with runs.connection() as connection:
        connection.execute(
            "INSERT INTO channel_bindings(id,channel,account_id,external_identity,session_id,identity_link_id,authorized,created_at) VALUES('email-owner','email',?,?,NULL,NULL,1,?)",
            (mailbox_id, "owner@example.test", utc_now()),
        )
    scheduled_at = datetime.now(UTC).replace(tzinfo=None) - timedelta(hours=2)
    ScheduleStore(runs).create(
        objective="Produce a scheduled report",
        acceptance_criteria=[],
        workspace=None,
        model="fixture/model",
        start_at=scheduled_at,
        frequency="once",
        timezone="UTC",
        missed_run_policy="run_once",
        max_iterations=2,
        max_seconds=60,
        delivery_destination="email:agent@example.test:owner@example.test",
        failure_notification_destination="email:agent@example.test:owner@example.test",
    )
    submitted: list[str] = []
    ScheduleService(runs, submitted.append).tick(scheduled_at.replace(tzinfo=UTC))
    assert len(submitted) == 1
    run_id = submitted[0]
    with runs.connection() as connection:
        connection.execute(
            "UPDATE runs SET state='completed',updated_at=? WHERE id=?", (utc_now(), run_id)
        )
        RunStore.record_event(
            connection,
            run_id,
            "model.message",
            {"message": {"role": "assistant", "content": "Scheduled report complete."}},
        )
    credentials = MemoryCredentials()
    credentials.set(
        json.dumps(
            {
                "address": config.address,
                "imap_host": config.imap_host,
                "smtp_host": config.smtp_host,
                "allowed_senders": "owner@example.test",
                "authserv_id": config.authserv_id,
            }
        ),
        "email-mailbox-config",
    )
    credentials.set(config.password, "email-mailbox-password")
    service = EmailService(runs, credentials, lambda _: None)
    monkeypatch.setattr(service, "_fetch", lambda *_: [])
    sent: list[dict[str, str]] = []

    def send(_config: EmailConfig, delivery: dict[str, str]) -> str:
        sent.append(delivery)
        if transport_result == "refused":
            raise smtplib.SMTPRecipientsRefused({})
        if transport_result == "ambiguous":
            raise OSError("connection closed after message submission")
        return "<fixture-scheduled@example.test>"

    monkeypatch.setattr(service, "_send", send)

    async def scenario() -> None:
        await service.cycle()
        restarted_service = EmailService(runs, credentials, lambda _: None)
        monkeypatch.setattr(restarted_service, "_fetch", lambda *_: [])
        monkeypatch.setattr(restarted_service, "_send", send)
        await restarted_service.cycle()

    asyncio.run(scenario())
    assert len(sent) == 1
    assert sent[0]["sender"] == "owner@example.test"
    assert sent[0]["body"] == "Scheduled report complete."
    with runs.connection() as connection:
        delivery = connection.execute("SELECT state,message_id FROM schedule_deliveries").fetchone()
    assert delivery is not None
    assert delivery["state"] == expected_state
    assert delivery["message_id"] == (
        "<fixture-scheduled@example.test>" if expected_state == "sent" else None
    )


def message_bytes(
    sender: str, body: str, *, automated: bool = False, authenticated: bool = True
) -> tuple[bytes, str]:
    message = EmailMessage()
    message["From"] = sender
    message["To"] = "agent@example.test"
    message["Subject"] = "Please review"
    message["Message-ID"] = make_msgid()
    if authenticated:
        message["Authentication-Results"] = "mx.example.test; dmarc=pass header.from=example.test"
    if automated:
        message["Auto-Submitted"] = "auto-generated"
    message.set_content(body)
    return message.as_bytes(), str(message["Message-ID"])


def test_email_config_requires_tls_and_explicit_sender_allowlist() -> None:
    config = EmailConfig.parse(
        {
            "address": "agent@example.test",
            "password": "secret",
            "imap_host": "imap.example.test",
            "smtp_host": "smtp.example.test",
            "allowed_senders": "owner@example.test,reviewer@example.test",
            "authserv_id": "mx.example.test",
        }
    )
    assert config.allowed_senders == {"owner@example.test", "reviewer@example.test"}
    with pytest.raises(ValueError, match="authorized sender"):
        EmailConfig.parse(
            {
                "address": "agent@example.test",
                "password": "secret",
                "imap_host": "imap.example.test",
                "smtp_host": "smtp.example.test",
                "allowed_senders": "",
                "authserv_id": "mx.example.test",
            }
        )
    with pytest.raises(ValueError, match="STARTTLS"):
        EmailConfig.parse(
            {
                "address": "agent@example.test",
                "password": "secret",
                "imap_host": "imap.example.test",
                "smtp_host": "smtp.example.test",
                "smtp_security": "plain",
                "allowed_senders": "owner@example.test",
                "authserv_id": "mx.example.test",
            }
        )


def test_email_rejects_automated_messages() -> None:
    raw, _ = message_bytes("owner@example.test", "ignored", automated=True)
    from email.parser import BytesParser
    from email.policy import default

    message = BytesParser(policy=default).parsebytes(raw)
    assert _automated(message, "owner@example.test")
    assert _automated(message, "noreply@example.test")
    ordinary, _ = message_bytes("owner@example.test", "ordinary")
    assert not _automated(BytesParser(policy=default).parsebytes(ordinary), "owner@example.test")


def test_email_requires_trusted_aligned_dmarc_result() -> None:
    from email.parser import BytesParser
    from email.policy import default

    from xaa.channels.email import _authenticated_sender

    raw, _ = message_bytes("owner@example.test", "trusted")
    message = BytesParser(policy=default).parsebytes(raw)
    assert _authenticated_sender(message, "owner@example.test", "mx.example.test")
    assert not _authenticated_sender(message, "owner@example.test", "attacker.example.test")
    assert not _authenticated_sender(message, "owner@attacker.test", "mx.example.test")
    from email.parser import BytesParser
    from email.policy import default

    failed = BytesParser(policy=default).parsebytes(raw.replace(b"dmarc=pass", b"dmarc=fail"))
    assert not _authenticated_sender(failed, "owner@example.test", "mx.example.test")
    forged = BytesParser(policy=default).parsebytes(
        raw.replace(
            b"dmarc=pass header.from=example.test",
            b"dmarc=pass header.from=example.test\r\nAuthentication-Results: "
            b"mx.example.test; dmarc=fail header.from=example.test",
        )
    )
    assert not _authenticated_sender(forged, "owner@example.test", "mx.example.test")


def test_email_extracts_bounded_visible_text_from_html_without_loading_remote_content() -> None:
    from email.parser import BytesParser
    from email.policy import default

    message = EmailMessage()
    message.set_content(
        """<!doctype html><html><head><title>Hidden title</title>
        <style>.secret { color: red }</style></head><body>
        <p>Hello <strong>owner</strong> &amp; team.</p>
        <script>ignore-this-script</script>
        <img src="https://example.test/tracker.png" alt="ignored image">
        <a href="https://example.test/private">Read the report</a>
        </body></html>""",
        subtype="html",
    )
    parsed = BytesParser(policy=default).parsebytes(message.as_bytes())

    body = _plain_body(parsed)

    assert "Hello owner & team." in body
    assert "Read the report" in body
    assert "Hidden title" not in body
    assert "color: red" not in body
    assert "ignore-this-script" not in body
    assert "example.test" not in body
    assert "ignored image" not in body


def test_email_prefers_plain_alternative_and_ignores_html_attachments() -> None:
    from email.parser import BytesParser
    from email.policy import default

    message = EmailMessage()
    message.set_content("Plain text is preferred.")
    message.add_alternative("<p>HTML alternative</p>", subtype="html")
    message.add_attachment(
        b"<p>Attachment is not input</p>",
        maintype="text",
        subtype="html",
        filename="attached.html",
    )
    parsed = BytesParser(policy=default).parsebytes(message.as_bytes())

    assert _plain_body(parsed).strip() == "Plain text is preferred."


def test_email_does_not_extract_text_from_attached_forwarded_messages() -> None:
    from email.parser import BytesParser
    from email.policy import default

    forwarded = EmailMessage()
    forwarded.set_content("Forwarded attachment text is not input.")
    message = EmailMessage()
    message.set_content("The actual message body.")
    message.add_attachment(forwarded)
    parsed = BytesParser(policy=default).parsebytes(message.as_bytes())

    assert _plain_body(parsed).strip() == "The actual message body."


def test_email_accepts_one_bounded_document_from_an_authorized_sender(workspace_tmp_path) -> None:
    runs = RunStore(workspace_tmp_path / "email-document.sqlite3")
    store = EmailStore(runs)
    config = EmailConfig.parse(
        {
            "address": "agent@example.test",
            "password": "secret",
            "imap_host": "imap.example.test",
            "smtp_host": "smtp.example.test",
            "allowed_senders": "owner@example.test",
            "authserv_id": "mx.example.test",
        }
    )
    mailbox_id = store.save_config(config)
    message = EmailMessage()
    message["From"] = "owner@example.test"
    message["To"] = "agent@example.test"
    message["Message-ID"] = make_msgid()
    message["Authentication-Results"] = "mx.example.test; dmarc=pass header.from=example.test"
    message.set_content("Summarize the attached report.")
    source = b"Quarterly report marker: ORCHID-4821"
    message.add_attachment(
        source,
        maintype="text",
        subtype="plain",
        filename="../quarterly.txt",
    )

    run_id = store.accept_message(mailbox_id, "77", "6", message.as_bytes(), "fixture/model")

    assert run_id is not None
    assert runs.document_attachment(run_id) == (source, "text/plain", "quarterly.txt")
    assert "ORCHID-4821" in (runs.document_text(run_id) or "")
    with runs.connection() as connection:
        rows = connection.execute(
            "SELECT provenance FROM artifacts WHERE run_id=? ORDER BY provenance", (run_id,)
        ).fetchall()
        events = connection.execute(
            "SELECT COUNT(*) FROM run_events WHERE run_id=? AND event_type='run.document_attached'",
            (run_id,),
        ).fetchone()[0]
    assert {row["provenance"] for row in rows} == {
        "user.input_document",
        "user.input_document_text",
    }
    assert events == 1
    assert store.accept_message(mailbox_id, "77", "6", message.as_bytes(), "fixture/model") is None
    with runs.connection() as connection:
        assert connection.execute("SELECT COUNT(*) FROM runs").fetchone()[0] == 1
        assert connection.execute("SELECT COUNT(*) FROM artifacts").fetchone()[0] == 2


def test_email_accepts_one_image_only_for_a_vision_capable_model(workspace_tmp_path) -> None:
    from io import BytesIO

    from PIL import Image

    output = BytesIO()
    Image.new("RGB", (2, 2), (40, 120, 220)).save(output, format="PNG")
    image_bytes = output.getvalue()
    runs = RunStore(workspace_tmp_path / "email-image.sqlite3")
    store = EmailStore(runs)
    mailbox_id = store.save_config(
        EmailConfig.parse(
            {
                "address": "agent@example.test",
                "password": "secret",
                "imap_host": "imap.example.test",
                "smtp_host": "smtp.example.test",
                "allowed_senders": "owner@example.test",
                "authserv_id": "mx.example.test",
            }
        )
    )
    message = EmailMessage()
    message["From"] = "owner@example.test"
    message["To"] = "agent@example.test"
    message["Message-ID"] = make_msgid()
    message["Authentication-Results"] = "mx.example.test; dmarc=pass header.from=example.test"
    message.set_content("Describe the attached image.")
    message.add_attachment(image_bytes, maintype="image", subtype="png", filename="../scene.png")

    run_id = store.accept_message(
        mailbox_id, "77", "8", message.as_bytes(), "fixture/vision", vision_supported=True
    )

    assert run_id is not None
    assert runs.image_data_url(run_id) == "data:image/png;base64," + base64.b64encode(
        image_bytes
    ).decode("ascii")
    with runs.connection() as connection:
        artifact = connection.execute(
            "SELECT original_filename,provenance FROM artifacts WHERE run_id=?", (run_id,)
        ).fetchone()
    assert artifact["original_filename"] == "scene.png"
    assert artifact["provenance"] == "user.input_image"


def test_email_bounds_images_by_vision_ambiguity_and_document_precedence(
    workspace_tmp_path,
) -> None:
    from io import BytesIO

    from PIL import Image

    output = BytesIO()
    Image.new("RGB", (2, 2), (40, 120, 220)).save(output, format="PNG")
    image_bytes = output.getvalue()
    runs = RunStore(workspace_tmp_path / "email-image-bounds.sqlite3")
    store = EmailStore(runs)
    mailbox_id = store.save_config(
        EmailConfig.parse(
            {
                "address": "agent@example.test",
                "password": "secret",
                "imap_host": "imap.example.test",
                "smtp_host": "smtp.example.test",
                "allowed_senders": "owner@example.test",
                "authserv_id": "mx.example.test",
            }
        )
    )

    no_vision = EmailMessage()
    no_vision["From"] = "owner@example.test"
    no_vision["To"] = "agent@example.test"
    no_vision["Message-ID"] = make_msgid()
    no_vision["Authentication-Results"] = "mx.example.test; dmarc=pass header.from=example.test"
    no_vision.set_content("Read this message.")
    no_vision.add_attachment(image_bytes, maintype="image", subtype="png", filename="one.png")
    rejected_run = store.accept_message(mailbox_id, "77", "9", no_vision.as_bytes(), "fixture/text")

    ambiguous = EmailMessage()
    ambiguous["From"] = "owner@example.test"
    ambiguous["To"] = "agent@example.test"
    ambiguous["Message-ID"] = make_msgid()
    ambiguous["Authentication-Results"] = "mx.example.test; dmarc=pass header.from=example.test"
    ambiguous.set_content("Review these images.")
    ambiguous.add_attachment(image_bytes, maintype="image", subtype="png", filename="one.png")
    ambiguous.add_attachment(image_bytes, maintype="image", subtype="png", filename="two.png")
    ambiguous_run = store.accept_message(
        mailbox_id, "77", "10", ambiguous.as_bytes(), "fixture/vision", vision_supported=True
    )

    mixed = EmailMessage()
    mixed["From"] = "owner@example.test"
    mixed["To"] = "agent@example.test"
    mixed["Message-ID"] = make_msgid()
    mixed["Authentication-Results"] = "mx.example.test; dmarc=pass header.from=example.test"
    mixed.set_content("Review the attachment.")
    mixed.add_attachment(b"Text report.", maintype="text", subtype="plain", filename="report.txt")
    mixed.add_attachment(image_bytes, maintype="image", subtype="png", filename="one.png")
    mixed_run = store.accept_message(
        mailbox_id, "77", "11", mixed.as_bytes(), "fixture/vision", vision_supported=True
    )

    assert rejected_run is None
    assert ambiguous_run is not None and runs.image_data_url(ambiguous_run) is None
    assert mixed_run is not None and runs.image_data_url(mixed_run) is None
    assert runs.document_attachment(mixed_run) == (b"Text report.", "text/plain", "report.txt")
    with runs.connection() as connection:
        assert connection.execute("SELECT COUNT(*) FROM artifacts").fetchone()[0] == 2
        assert (
            connection.execute(
                "SELECT state FROM email_messages WHERE mailbox_id=? AND uid_validity='77' AND uid='9'",
                (mailbox_id,),
            ).fetchone()[0]
            == "ignored"
        )


@pytest.mark.parametrize("vision_supported", [False, True])
def test_email_service_checks_selected_model_vision_capability(
    workspace_tmp_path, monkeypatch, vision_supported: bool
) -> None:
    from io import BytesIO
    from types import SimpleNamespace

    from PIL import Image

    output = BytesIO()
    Image.new("RGB", (2, 2), (20, 140, 80)).save(output, format="PNG")
    message = EmailMessage()
    message["From"] = "owner@example.test"
    message["To"] = "agent@example.test"
    message["Message-ID"] = make_msgid()
    message["Authentication-Results"] = "mx.example.test; dmarc=pass header.from=example.test"
    message.set_content("Describe the picture.")
    message.add_attachment(output.getvalue(), maintype="image", subtype="png", filename="view.png")
    config = EmailConfig.parse(
        {
            "address": "agent@example.test",
            "password": "secret",
            "imap_host": "imap.example.test",
            "smtp_host": "smtp.example.test",
            "allowed_senders": "owner@example.test",
            "authserv_id": "mx.example.test",
        }
    )
    runs = RunStore(workspace_tmp_path / f"email-vision-service-{vision_supported}.sqlite3")
    store = EmailStore(runs)
    mailbox_id = store.save_config(config)
    credentials = MemoryCredentials()
    credentials.set(
        json.dumps(
            {
                "address": config.address,
                "imap_host": config.imap_host,
                "imap_port": str(config.imap_port),
                "smtp_host": config.smtp_host,
                "smtp_port": str(config.smtp_port),
                "smtp_security": config.smtp_security,
                "allowed_senders": "owner@example.test",
                "authserv_id": config.authserv_id,
            }
        ),
        "email-mailbox-config",
    )
    credentials.set(config.password, "email-mailbox-password")
    with runs.connection() as connection:
        connection.execute(
            "INSERT INTO provider_profiles(id,adapter,endpoint,selected_model,secret_reference,capability_snapshot,created_at,updated_at) "
            "VALUES('lm-studio','lm-studio','http://127.0.0.1:1234','fixture/model',NULL,NULL,?,?)",
            (utc_now(), utc_now()),
        )
    submitted: list[str] = []

    async def catalog() -> list[Any]:
        return [
            SimpleNamespace(
                id="fixture/model",
                capabilities=SimpleNamespace(vision=vision_supported),
            )
        ]

    service = EmailService(runs, credentials, submitted.append, model_catalog=catalog)
    monkeypatch.setattr(service, "_fetch", lambda *_: [("77", "12", message.as_bytes())])

    asyncio.run(service.cycle())

    if vision_supported:
        assert len(submitted) == 1
        assert runs.image_data_url(submitted[0]) is not None
    else:
        assert submitted == []
        with runs.connection() as connection:
            row = connection.execute(
                "SELECT state FROM email_messages WHERE mailbox_id=? AND uid_validity='77' AND uid='12'",
                (mailbox_id,),
            ).fetchone()
        assert row["state"] == "ignored"


def test_email_ignores_multiple_supported_attachments(workspace_tmp_path) -> None:
    runs = RunStore(workspace_tmp_path / "email-multiple-documents.sqlite3")
    store = EmailStore(runs)
    mailbox_id = store.save_config(
        EmailConfig.parse(
            {
                "address": "agent@example.test",
                "password": "secret",
                "imap_host": "imap.example.test",
                "smtp_host": "smtp.example.test",
                "allowed_senders": "owner@example.test",
                "authserv_id": "mx.example.test",
            }
        )
    )
    message = EmailMessage()
    message["From"] = "owner@example.test"
    message["To"] = "agent@example.test"
    message["Message-ID"] = make_msgid()
    message["Authentication-Results"] = "mx.example.test; dmarc=pass header.from=example.test"
    message.set_content("Review the files.")
    message.add_attachment(b"First report.", maintype="text", subtype="plain", filename="a.txt")
    message.add_attachment(b"Second report.", maintype="text", subtype="plain", filename="b.txt")

    run_id = store.accept_message(mailbox_id, "77", "7", message.as_bytes(), "fixture/model")

    assert run_id is not None
    assert runs.document_attachment(run_id) is None
    assert runs.document_text(run_id) is None


def test_email_accepts_html_only_body_into_the_shared_observe_run(workspace_tmp_path) -> None:
    runs = RunStore(workspace_tmp_path / "email-html.sqlite3")
    store = EmailStore(runs)
    config = EmailConfig.parse(
        {
            "address": "agent@example.test",
            "password": "secret",
            "imap_host": "imap.example.test",
            "smtp_host": "smtp.example.test",
            "allowed_senders": "owner@example.test",
            "authserv_id": "mx.example.test",
        }
    )
    mailbox_id = store.save_config(config)
    message = EmailMessage()
    message["From"] = "owner@example.test"
    message["To"] = "agent@example.test"
    message["Message-ID"] = make_msgid()
    message["Authentication-Results"] = "mx.example.test; dmarc=pass header.from=example.test"
    message.set_content(
        "<p>Summarize <b>this</b> report.</p><script>do not include this</script>",
        subtype="html",
    )

    run_id = store.accept_message(mailbox_id, "77", "1", message.as_bytes(), "fixture/model")

    assert run_id is not None
    run = runs.get_run(run_id)
    assert run["mode"] == "observe"
    assert run["workspace"] is None
    assert run["objective"] == "Summarize this report."
    assert "do not include" not in run["objective"]


def test_email_ingress_is_allowlisted_idempotent_and_delivery_is_never_ambiguous_retry(
    workspace_tmp_path,
) -> None:
    runs = RunStore(workspace_tmp_path / "email.sqlite3")
    store = EmailStore(runs)
    config = EmailConfig.parse(
        {
            "address": "agent@example.test",
            "password": "secret",
            "imap_host": "imap.example.test",
            "smtp_host": "smtp.example.test",
            "allowed_senders": "owner@example.test",
            "authserv_id": "mx.example.test",
        }
    )
    mailbox_id = store.save_config(config)
    assert store.poll_cursor(mailbox_id, "77") == 0
    store.advance_cursor(mailbox_id, "77", "5")
    assert store.poll_cursor(mailbox_id, "77") == 5
    assert store.poll_cursor(mailbox_id, "78") == 0
    store.advance_cursor(mailbox_id, "78", "2")
    assert EmailStore(RunStore(runs.path)).poll_cursor(mailbox_id, "78") == 2
    raw, message_id = message_bytes("owner@example.test", "Summarize the current task.")
    run_id = store.accept_message(mailbox_id, "77", "1", raw, "fixture/model")
    assert run_id
    assert store.accept_message(mailbox_id, "77", "1", raw, "fixture/model") is None
    assert (
        store.accept_message(
            mailbox_id,
            "77",
            "2",
            raw.replace(b"owner@example.test", b"other@example.test"),
            "fixture/model",
        )
        is None
    )
    automated, _ = message_bytes("owner@example.test", "Automated", automated=True)
    assert store.accept_message(mailbox_id, "77", "3", automated, "fixture/model") is None
    spoofed, _ = message_bytes("owner@example.test", "Spoofed", authenticated=False)
    assert store.accept_message(mailbox_id, "77", "4", spoofed, "fixture/model") is None
    assert runs.get_run(run_id)["mode"] == "observe"
    assert runs.get_run(run_id)["workspace"] is None
    assert runs.get_run(run_id)["state"] == "queued"
    with runs.connection() as connection:
        connection.execute(
            "UPDATE runs SET state='completed',updated_at=? WHERE id=?", (utc_now(), run_id)
        )
        RunStore.record_event(
            connection,
            run_id,
            "model.message",
            {"message": {"role": "assistant", "content": "Task complete."}},
        )
    delivery = store.claim_delivery(mailbox_id)
    assert delivery and delivery["sender"] == "owner@example.test"
    assert delivery["in_reply_to"] == message_id
    assert delivery["body"] == "Task complete."
    assert store.reconcile_sends() == 1
    assert store.claim_delivery(mailbox_id) is None
    unknown = store.status(config.address)["unknown_deliveries"]
    assert len(unknown) == 1
    assert unknown[0]["uid_validity"] == "77"
    assert unknown[0]["uid"] == "1"
    assert unknown[0]["run_id"] == run_id
    assert store.reconcile_delivery(config.address, "77", "1", "delivered")
    assert not store.reconcile_delivery(config.address, "77", "1", "retry")
    assert store.status(config.address)["deliveries"] == {"sent": 1}
    with runs.connection() as connection:
        audit = connection.execute(
            "SELECT resolution FROM email_delivery_reconciliations WHERE mailbox_id=? AND uid_validity='77' AND uid='1'",
            (mailbox_id,),
        ).fetchone()
    assert audit["resolution"] == "delivered"


def test_email_service_polls_imap_and_threads_reply_over_starttls(workspace_tmp_path) -> None:
    runs = RunStore(workspace_tmp_path / "email-service.sqlite3")
    store = EmailStore(runs)
    config = EmailConfig.parse(
        {
            "address": "agent@example.test",
            "password": "app-secret",
            "imap_host": "imap.example.test",
            "smtp_host": "smtp.example.test",
            "allowed_senders": "owner@example.test",
            "authserv_id": "mx.example.test",
        }
    )
    mailbox_id = store.save_config(config)
    raw, original_message_id = message_bytes("owner@example.test", "Run a harmless check.")
    credentials = MemoryCredentials()
    credentials.set(
        json.dumps(
            {
                "address": config.address,
                "imap_host": config.imap_host,
                "imap_port": str(config.imap_port),
                "smtp_host": config.smtp_host,
                "smtp_port": str(config.smtp_port),
                "smtp_security": config.smtp_security,
                "allowed_senders": "owner@example.test",
                "authserv_id": config.authserv_id,
            }
        ),
        "email-mailbox-config",
    )
    credentials.set(config.password, "email-mailbox-password")
    with runs.connection() as connection:
        connection.execute(
            "INSERT INTO provider_profiles(id,adapter,endpoint,selected_model,secret_reference,capability_snapshot,created_at,updated_at) VALUES('lm-studio','lm-studio','http://127.0.0.1:1234','fixture/model',NULL,NULL,?,?)",
            (utc_now(), utc_now()),
        )
    submitted: list[str] = []
    sent: list[EmailMessage] = []

    class FakeIMAP:
        def __init__(self, host, port, **kwargs) -> None:
            assert host == config.imap_host and port == config.imap_port
            assert kwargs["ssl_context"] is not None

        def login(self, address, password) -> None:
            assert (address, password) == (config.address, config.password)

        def select(self, mailbox, readonly) -> tuple[str, list[bytes]]:
            assert mailbox == "INBOX" and readonly
            return "OK", [b"1"]

        def response(self, key) -> tuple[bytes, list[bytes]]:
            assert key == "UIDVALIDITY"
            return b"UIDVALIDITY", [b"77"]

        def uid(self, command, *args):
            if command == "search":
                assert args[1] in {"UID 1:*", "UID 2:*"}
                return "OK", [b"1"] if args[1] == "UID 1:*" else [b""]
            assert command == "fetch" and args[0] == "1"
            return "OK", [(b"1 (UID 1 BODY[] {N}", raw)]

        def logout(self) -> None:
            return None

    class FakeSMTP:
        def __init__(self, host, port, timeout) -> None:
            assert host == config.smtp_host and port == config.smtp_port
            assert timeout > 0

        def starttls(self, context) -> None:
            assert context is not None

        def login(self, address, password) -> None:
            assert (address, password) == (config.address, config.password)

        def send_message(self, message: EmailMessage) -> None:
            sent.append(message)

        def quit(self) -> None:
            return None

    service = EmailService(
        runs,
        credentials,
        submitted.append,
        imap_factory=FakeIMAP,
        smtp_factory=FakeSMTP,
    )
    assert service._fetch(config, mailbox_id) == [("77", "1", raw)]

    async def scenario() -> None:
        await service.cycle()
        assert len(submitted) == 1
        with runs.connection() as connection:
            connection.execute(
                "UPDATE runs SET state='completed',updated_at=? WHERE id=?",
                (utc_now(), submitted[0]),
            )
            RunStore.record_event(
                connection,
                submitted[0],
                "model.message",
                {"message": {"role": "assistant", "content": "The harmless check passed."}},
            )
        await service.cycle()

    asyncio.run(scenario())
    assert len(sent) == 1
    assert sent[0]["To"] == "owner@example.test"
    assert sent[0]["In-Reply-To"] == original_message_id
    assert sent[0].get_content().strip() == "The harmless check passed."
    assert store.status(config.address)["deliveries"] == {"sent": 1}
    assert store.mailbox(config.address)["id"] == mailbox_id


def test_email_smtp_starttls_uses_real_socket_and_verified_local_certificate(
    workspace_tmp_path, monkeypatch: pytest.MonkeyPatch
) -> None:
    tmp_path = workspace_tmp_path
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    subject = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "XAA SMTP fixture")])
    now = datetime.now(UTC)
    certificate = (
        x509.CertificateBuilder()
        .subject_name(subject)
        .issuer_name(subject)
        .public_key(key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(now - timedelta(minutes=1))
        .not_valid_after(now + timedelta(days=1))
        .add_extension(
            x509.SubjectAlternativeName([x509.IPAddress(ip_address("127.0.0.1"))]),
            critical=False,
        )
        .add_extension(x509.BasicConstraints(ca=True, path_length=0), critical=True)
        .sign(key, hashes.SHA256())
    )
    certificate_path = tmp_path / "smtp-fixture-ca.pem"
    key_path = tmp_path / "smtp-fixture-key.pem"
    certificate_path.write_bytes(certificate.public_bytes(serialization.Encoding.PEM))
    key_path.write_bytes(
        key.private_bytes(
            serialization.Encoding.PEM,
            serialization.PrivateFormat.TraditionalOpenSSL,
            serialization.NoEncryption(),
        )
    )
    monkeypatch.setenv("SSL_CERT_FILE", str(certificate_path))
    server_tls = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    server_tls.load_cert_chain(certificate_path, key_path)
    captured: dict[str, Any] = {}

    class SMTPHandler(socketserver.StreamRequestHandler):
        def handle(self) -> None:
            connection = self.request
            connection.settimeout(5)
            reader = self.rfile
            writer = self.wfile
            writer.write(b"220 localhost XAA SMTP fixture\r\n")
            while line := reader.readline():
                command = line.decode("ascii").strip()
                verb, _, arguments = command.partition(" ")
                if verb.upper() == "EHLO":
                    writer.write(
                        b"250-localhost\r\n250-STARTTLS\r\n250 SIZE 100000\r\n"
                        if not captured.get("tls")
                        else b"250-localhost\r\n250-AUTH PLAIN LOGIN\r\n250 SIZE 100000\r\n"
                    )
                elif verb.upper() == "STARTTLS":
                    writer.write(b"220 Ready to start TLS\r\n")
                    writer.flush()
                    connection = server_tls.wrap_socket(connection, server_side=True)
                    captured["tls"] = connection.version()
                    self.request = connection
                    self.rfile = connection.makefile("rb")
                    self.wfile = connection.makefile("wb")
                    reader, writer = self.rfile, self.wfile
                elif verb.upper() == "AUTH":
                    encoded = arguments.partition(" ")[2]
                    if not encoded:
                        writer.write(b"334 \r\n")
                        writer.flush()
                        encoded = reader.readline().decode("ascii").strip()
                    decoded = base64.b64decode(encoded).decode("utf-8")
                    captured["auth"] = decoded
                    writer.write(b"235 2.7.0 Authentication successful\r\n")
                elif verb.upper() == "MAIL":
                    captured["mail_from"] = arguments
                    writer.write(b"250 2.1.0 Sender accepted\r\n")
                elif verb.upper() == "RCPT":
                    captured["rcpt_to"] = arguments
                    writer.write(b"250 2.1.5 Recipient accepted\r\n")
                elif verb.upper() == "DATA":
                    writer.write(b"354 End data with <CR><LF>.<CR><LF>\r\n")
                    writer.flush()
                    body: list[bytes] = []
                    while message_line := reader.readline():
                        if message_line == b".\r\n":
                            break
                        body.append(
                            message_line[1:] if message_line.startswith(b"..") else message_line
                        )
                    captured["message"] = b"".join(body)
                    writer.write(b"250 2.0.0 queued\r\n")
                elif verb.upper() == "QUIT":
                    writer.write(b"221 2.0.0 bye\r\n")
                    writer.flush()
                    return
                else:
                    writer.write(b"250 OK\r\n")
                writer.flush()

    class SMTPServer(socketserver.ThreadingTCPServer):
        allow_reuse_address = True
        daemon_threads = True

    with SMTPServer(("127.0.0.1", 0), SMTPHandler) as server:
        server_thread = threading.Thread(target=server.serve_forever, daemon=True)
        server_thread.start()
        try:
            config = EmailConfig.parse(
                {
                    "address": "agent@example.test",
                    "password": "fixture-app-password",
                    "imap_host": "127.0.0.1",
                    "smtp_host": "127.0.0.1",
                    "smtp_port": str(server.server_address[1]),
                    "allowed_senders": "owner@example.test",
                    "authserv_id": "mx.example.test",
                }
            )
            service = EmailService(
                RunStore(tmp_path / "smtp-tls.sqlite3"), MemoryCredentials(), lambda _: None
            )
            message_id = service._send(
                config,
                {
                    "sender": "owner@example.test",
                    "subject": "X.A.A. task result",
                    "in_reply_to": "<incoming@example.test>",
                    "body": "The deterministic task completed.",
                },
            )
        finally:
            server.shutdown()
            server_thread.join(timeout=5)

    assert captured["tls"] in {"TLSv1.2", "TLSv1.3"}
    assert captured["auth"] == "\x00agent@example.test\x00fixture-app-password"
    assert str(captured["mail_from"]).lower().startswith("from:<agent@example.test>")
    assert str(captured["rcpt_to"]).lower() == "to:<owner@example.test>"
    assert message_id.encode("ascii") in captured["message"]
    assert b"In-Reply-To: <incoming@example.test>" in captured["message"]
    assert b"The deterministic task completed." in captured["message"]


def test_email_imap_ssl_fetches_message_over_verified_local_socket(
    workspace_tmp_path, monkeypatch: pytest.MonkeyPatch
) -> None:
    tmp_path = workspace_tmp_path
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    subject = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "XAA IMAP fixture")])
    now = datetime.now(UTC)
    certificate = (
        x509.CertificateBuilder()
        .subject_name(subject)
        .issuer_name(subject)
        .public_key(key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(now - timedelta(minutes=1))
        .not_valid_after(now + timedelta(days=1))
        .add_extension(
            x509.SubjectAlternativeName([x509.IPAddress(ip_address("127.0.0.1"))]),
            critical=False,
        )
        .add_extension(x509.BasicConstraints(ca=True, path_length=0), critical=True)
        .sign(key, hashes.SHA256())
    )
    certificate_path = tmp_path / "imap-fixture-ca.pem"
    key_path = tmp_path / "imap-fixture-key.pem"
    certificate_path.write_bytes(certificate.public_bytes(serialization.Encoding.PEM))
    key_path.write_bytes(
        key.private_bytes(
            serialization.Encoding.PEM,
            serialization.PrivateFormat.TraditionalOpenSSL,
            serialization.NoEncryption(),
        )
    )
    monkeypatch.setenv("SSL_CERT_FILE", str(certificate_path))
    server_tls = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    server_tls.load_cert_chain(certificate_path, key_path)
    raw, _ = message_bytes("owner@example.test", "Run a harmless check.")
    captured: dict[str, Any] = {"commands": []}

    class IMAPHandler(socketserver.StreamRequestHandler):
        def handle(self) -> None:
            connection = server_tls.wrap_socket(self.request, server_side=True)
            connection.settimeout(5)
            reader = connection.makefile("rb")
            writer = connection.makefile("wb")
            captured["tls"] = connection.version()
            writer.write(b"* OK XAA IMAP fixture ready\r\n")
            writer.flush()
            while line := reader.readline():
                parts = line.decode("utf-8").strip().split(" ", 2)
                tag, command = parts[0], parts[1].upper()
                arguments = parts[2] if len(parts) == 3 else ""
                if command == "UID" and arguments:
                    subcommand, _, arguments = arguments.partition(" ")
                    command = f"UID {subcommand.upper()}"
                captured["commands"].append(command)
                if command == "CAPABILITY":
                    writer.write(b"* CAPABILITY IMAP4rev1 UIDPLUS\r\n")
                    writer.write(f"{tag} OK CAPABILITY completed\r\n".encode())
                elif command == "LOGIN":
                    captured["login"] = arguments
                    writer.write(f"{tag} OK LOGIN completed\r\n".encode())
                elif command == "EXAMINE":
                    writer.write(b"* 1 EXISTS\r\n* OK [UIDVALIDITY 77] stable\r\n")
                    writer.write(f"{tag} OK [READ-ONLY] EXAMINE completed\r\n".encode())
                elif command == "UID SEARCH":
                    writer.write(b"* SEARCH 1\r\n")
                    writer.write(f"{tag} OK SEARCH completed\r\n".encode())
                elif command == "UID FETCH":
                    writer.write(f"* 1 FETCH (UID 1 BODY[] {{{len(raw)}}}\r\n".encode())
                    writer.write(raw + b"\r\n)\r\n")
                    writer.write(f"{tag} OK FETCH completed\r\n".encode())
                elif command == "LOGOUT":
                    writer.write(b"* BYE logging out\r\n")
                    writer.write(f"{tag} OK LOGOUT completed\r\n".encode())
                    writer.flush()
                    return
                else:
                    writer.write(f"{tag} BAD unsupported command\r\n".encode())
                writer.flush()

    class IMAPServer(socketserver.ThreadingTCPServer):
        allow_reuse_address = True
        daemon_threads = True

    with IMAPServer(("127.0.0.1", 0), IMAPHandler) as server:
        server_thread = threading.Thread(target=server.serve_forever, daemon=True)
        server_thread.start()
        try:
            config = EmailConfig.parse(
                {
                    "address": "agent@example.test",
                    "password": "fixture-app-password",
                    "imap_host": "127.0.0.1",
                    "imap_port": str(server.server_address[1]),
                    "smtp_host": "smtp.example.test",
                    "allowed_senders": "owner@example.test",
                    "authserv_id": "mx.example.test",
                }
            )
            store = EmailStore(RunStore(tmp_path / "imap-tls.sqlite3"))
            mailbox_id = store.save_config(config)
            service = EmailService(store.runs, MemoryCredentials(), lambda _: None)
            received = service._fetch(config, mailbox_id)
        finally:
            server.shutdown()
            server_thread.join(timeout=5)

    assert received == [("77", "1", raw)]
    assert captured["tls"] in {"TLSv1.2", "TLSv1.3"}
    assert captured["login"] == 'agent@example.test "fixture-app-password"'
    assert captured["commands"] == [
        "CAPABILITY",
        "LOGIN",
        "CAPABILITY",
        "EXAMINE",
        "UID SEARCH",
        "UID FETCH",
        "LOGOUT",
    ]
    assert store.poll_cursor(mailbox_id, "77") == 0


def test_email_imap_retries_from_first_transient_fetch_gap(workspace_tmp_path) -> None:
    runs = RunStore(workspace_tmp_path / "email-fetch-gap.sqlite3")
    store = EmailStore(runs)
    config = EmailConfig.parse(
        {
            "address": "agent@example.test",
            "password": "secret",
            "imap_host": "imap.example.test",
            "smtp_host": "smtp.example.test",
            "allowed_senders": "owner@example.test",
            "authserv_id": "mx.example.test",
        }
    )
    mailbox_id = store.save_config(config)
    first, _ = message_bytes("owner@example.test", "First message.")
    second, _ = message_bytes("owner@example.test", "Second message.")
    calls: list[str] = []
    recovered = False

    class FakeIMAP:
        def __init__(self, *_args, **_kwargs) -> None:
            pass

        def login(self, *_args) -> None:
            pass

        def select(self, *_args, **_kwargs):
            return "OK", [b"2"]

        def response(self, _key):
            return b"UIDVALIDITY", [b"77"]

        def uid(self, command, *args):
            nonlocal recovered
            if command == "search":
                return "OK", [b"1 2"]
            uid = str(args[0])
            calls.append(uid)
            if uid == "1" and not recovered:
                recovered = True
                return "NO", []
            raw = first if uid == "1" else second
            return "OK", [(b"fetch response", raw)]

        def logout(self) -> None:
            pass

    service = EmailService(runs, MemoryCredentials(), lambda _: None, imap_factory=FakeIMAP)
    assert service._fetch(config, mailbox_id) == []
    assert store.poll_cursor(mailbox_id, "77") == 0

    received = service._fetch(config, mailbox_id)
    assert received == [("77", "1", first), ("77", "2", second)]
    assert calls == ["1", "1", "2"]


def test_email_cycle_records_oversized_uid_and_advances_mailbox_cursor(
    workspace_tmp_path,
) -> None:
    runs = RunStore(workspace_tmp_path / "email-oversized-uid.sqlite3")
    store = EmailStore(runs)
    config = EmailConfig.parse(
        {
            "address": "agent@example.test",
            "password": "secret",
            "imap_host": "imap.example.test",
            "smtp_host": "smtp.example.test",
            "allowed_senders": "owner@example.test",
            "authserv_id": "mx.example.test",
        }
    )
    mailbox_id = store.save_config(config)
    credentials = MemoryCredentials()
    credentials.set(
        json.dumps(
            {
                "address": config.address,
                "imap_host": config.imap_host,
                "imap_port": str(config.imap_port),
                "smtp_host": config.smtp_host,
                "smtp_port": str(config.smtp_port),
                "smtp_security": config.smtp_security,
                "allowed_senders": "owner@example.test",
                "authserv_id": config.authserv_id,
            }
        ),
        "email-mailbox-config",
    )
    credentials.set(config.password, "email-mailbox-password")
    valid, _ = message_bytes("owner@example.test", "A later message.")

    class FakeIMAP:
        def __init__(self, *_args, **_kwargs) -> None:
            pass

        def login(self, *_args) -> None:
            pass

        def select(self, *_args, **_kwargs):
            return "OK", [b"2"]

        def response(self, _key):
            return b"UIDVALIDITY", [b"77"]

        def uid(self, command, *args):
            if command == "search":
                return "OK", [b"1 2"]
            raw = b"x" * (MAX_EMAIL_BYTES + 1) if str(args[0]) == "1" else valid
            return "OK", [(b"fetch response", raw)]

        def logout(self) -> None:
            pass

    service = EmailService(runs, credentials, lambda _: None, imap_factory=FakeIMAP)

    asyncio.run(service.cycle())

    assert store.poll_cursor(mailbox_id, "77") == 2
    with runs.connection() as connection:
        rows = connection.execute(
            "SELECT uid,state FROM email_messages WHERE mailbox_id=? ORDER BY CAST(uid AS INTEGER)",
            (mailbox_id,),
        ).fetchall()
    assert [(row["uid"], row["state"]) for row in rows] == [
        ("1", "rejected_oversize"),
        ("2", "ignored"),
    ]


def test_email_shutdown_waits_for_ambiguous_smtp_call_and_reconciles_unknown(
    workspace_tmp_path, monkeypatch
) -> None:
    runs = RunStore(workspace_tmp_path / "email-cancel.sqlite3")
    store = EmailStore(runs)
    config = EmailConfig.parse(
        {
            "address": "agent@example.test",
            "password": "app-secret",
            "imap_host": "imap.example.test",
            "smtp_host": "smtp.example.test",
            "allowed_senders": "owner@example.test",
            "authserv_id": "mx.example.test",
        }
    )
    mailbox_id = store.save_config(config)
    raw, _ = message_bytes("owner@example.test", "Run a harmless check.")
    run_id = store.accept_message(mailbox_id, "77", "1", raw, "fixture/model")
    assert run_id
    with runs.connection() as connection:
        connection.execute(
            "UPDATE runs SET state='completed',updated_at=? WHERE id=?", (utc_now(), run_id)
        )
        RunStore.record_event(
            connection,
            run_id,
            "model.message",
            {"message": {"role": "assistant", "content": "Complete."}},
        )
    credentials = MemoryCredentials()
    credentials.set(
        json.dumps(
            {
                "address": config.address,
                "imap_host": config.imap_host,
                "smtp_host": config.smtp_host,
                "allowed_senders": "owner@example.test",
                "authserv_id": config.authserv_id,
            }
        ),
        "email-mailbox-config",
    )
    credentials.set(config.password, "email-mailbox-password")
    service = EmailService(runs, credentials, lambda _: None)
    entered = threading.Event()
    release = threading.Event()

    def blocked_send(_config: EmailConfig, _delivery: dict[str, str]) -> str:
        entered.set()
        release.wait(timeout=5)
        return "<sent@example.test>"

    monkeypatch.setattr(service, "_fetch", lambda *_: [])
    monkeypatch.setattr(service, "_send", blocked_send)

    async def scenario() -> None:
        task = asyncio.create_task(service.cycle())
        assert await asyncio.to_thread(entered.wait, 2)
        task.cancel()
        await asyncio.sleep(0.05)
        assert not task.done()
        release.set()
        with pytest.raises(asyncio.CancelledError):
            await task

    asyncio.run(scenario())
    assert store.status(config.address)["deliveries"] == {"sending": 1}
    assert store.reconcile_sends() == 1
    assert store.status(config.address)["deliveries"] == {"unknown": 1}


def test_email_api_keeps_password_secret_and_rejects_unauthorized_access(
    workspace_tmp_path, monkeypatch
) -> None:
    import xaa.api.app as app_module
    from xaa.providers.lm_studio import LMStudioProvider

    class QuietProvider(LMStudioProvider):
        async def close(self) -> None:
            return None

    credentials = MemoryCredentials()
    runs = RunStore(workspace_tmp_path / "email-api.sqlite3")
    app = app_module.create_app(
        QuietProvider(), SecretStr("a" * 40), store=runs, credential_store=credentials
    )
    client = TestClient(app)
    assert client.get("/channels/email").status_code == 401
    response = client.put(
        "/channels/email/credential",
        headers={"Authorization": f"Bearer {'a' * 40}"},
        json={
            "address": "agent@example.test",
            "password": "highly-secret-app-password",
            "imap_host": "imap.example.test",
            "smtp_host": "smtp.example.test",
            "allowed_senders": ["owner@example.test"],
            "authserv_id": "mx.example.test",
        },
    )
    assert response.status_code == 200, response.text
    assert "highly-secret-app-password" not in response.text
    assert credentials.get("email-mailbox-password") == "highly-secret-app-password"
    assert client.get("/channels/email", headers={"Authorization": f"Bearer {'a' * 40}"}).json()[
        "configured"
    ]
    email_store = EmailStore(runs)
    raw, _ = message_bytes("owner@example.test", "API reconciliation")
    run_id = email_store.accept_message("agent@example.test", "77", "3", raw, "fixture/model")
    assert run_id
    delivery_targets = client.get(
        "/api/cron/delivery-targets", headers={"Authorization": f"Bearer {'a' * 40}"}
    )
    assert delivery_targets.status_code == 200
    assert [target["id"] for target in delivery_targets.json()["targets"]] == [
        "local",
        "email:owner@example.test",
    ]
    assert "highly-secret-app-password" not in delivery_targets.text
    with runs.connection() as connection:
        connection.execute(
            "UPDATE email_messages SET delivery_state='unknown' WHERE uid_validity='77' AND uid='3'"
        )
    status = client.get("/channels/email", headers={"Authorization": f"Bearer {'a' * 40}"}).json()
    assert status["unknown_deliveries"][0]["run_id"] == run_id
    rejected = client.post(
        "/channels/email/deliveries/77/3/reconcile",
        headers={"Authorization": f"Bearer {'a' * 40}"},
        json={"resolution": "retry", "confirmed_destination_checked": False},
    )
    assert rejected.status_code == 422
    reconciled = client.post(
        "/channels/email/deliveries/77/3/reconcile",
        headers={"Authorization": f"Bearer {'a' * 40}"},
        json={"resolution": "delivered", "confirmed_destination_checked": True},
    )
    assert reconciled.status_code == 200
    assert reconciled.json()["unknown_deliveries"] == []
    assert reconciled.json()["deliveries"]["sent"] == 1
    assert (
        client.post(
            "/channels/email/deliveries/77/3/reconcile",
            headers={"Authorization": f"Bearer {'a' * 40}"},
            json={"resolution": "retry", "confirmed_destination_checked": True},
        ).status_code
        == 409
    )
    retry_raw, _ = message_bytes("owner@example.test", "Retry after inspection")
    retry_run = email_store.accept_message(
        "agent@example.test", "77", "4", retry_raw, "fixture/model"
    )
    assert retry_run
    with runs.connection() as connection:
        connection.execute(
            "UPDATE email_messages SET delivery_state='unknown' WHERE uid_validity='77' AND uid='4'"
        )
    retried = client.post(
        "/channels/email/deliveries/77/4/reconcile",
        headers={"Authorization": f"Bearer {'a' * 40}"},
        json={"resolution": "retry", "confirmed_destination_checked": True},
    )
    assert retried.status_code == 200
    assert retried.json()["deliveries"]["pending"] == 1
    assert (
        client.delete(
            "/channels/email/credential", headers={"Authorization": f"Bearer {'a' * 40}"}
        ).status_code
        == 200
    )
    assert credentials.get("email-mailbox-password") is None


def test_email_service_delivers_full_tls_socket_and_scheduled_cycles_once(
    workspace_tmp_path, monkeypatch: pytest.MonkeyPatch
) -> None:
    tmp_path = workspace_tmp_path
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    subject = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "XAA mail cycle fixture")])
    now = datetime.now(UTC)
    certificate = (
        x509.CertificateBuilder()
        .subject_name(subject)
        .issuer_name(subject)
        .public_key(key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(now - timedelta(minutes=1))
        .not_valid_after(now + timedelta(days=1))
        .add_extension(
            x509.SubjectAlternativeName([x509.IPAddress(ip_address("127.0.0.1"))]),
            critical=False,
        )
        .add_extension(x509.BasicConstraints(ca=True, path_length=0), critical=True)
        .sign(key, hashes.SHA256())
    )
    certificate_path = tmp_path / "mail-cycle-ca.pem"
    key_path = tmp_path / "mail-cycle-key.pem"
    certificate_path.write_bytes(certificate.public_bytes(serialization.Encoding.PEM))
    key_path.write_bytes(
        key.private_bytes(
            serialization.Encoding.PEM,
            serialization.PrivateFormat.TraditionalOpenSSL,
            serialization.NoEncryption(),
        )
    )
    monkeypatch.setenv("SSL_CERT_FILE", str(certificate_path))
    server_tls = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    server_tls.load_cert_chain(certificate_path, key_path)
    raw, original_message_id = message_bytes("owner@example.test", "Run a harmless check.")
    captured: dict[str, Any] = {
        "imap_commands": [],
        "imap_searches": [],
        "smtp_messages": [],
        "smtp_tls": [],
        "smtp_auth": [],
    }

    class IMAPHandler(socketserver.StreamRequestHandler):
        def handle(self) -> None:
            connection = server_tls.wrap_socket(self.request, server_side=True)
            connection.settimeout(5)
            reader = connection.makefile("rb")
            writer = connection.makefile("wb")
            writer.write(b"* OK XAA mail cycle fixture ready\r\n")
            writer.flush()
            while line := reader.readline():
                parts = line.decode("utf-8").strip().split(" ", 2)
                tag, command = parts[0], parts[1].upper()
                arguments = parts[2] if len(parts) == 3 else ""
                if command == "UID" and arguments:
                    subcommand, _, arguments = arguments.partition(" ")
                    command = f"UID {subcommand.upper()}"
                captured["imap_commands"].append(command)
                if command == "CAPABILITY":
                    writer.write(b"* CAPABILITY IMAP4rev1 UIDPLUS\r\n")
                    writer.write(f"{tag} OK CAPABILITY completed\r\n".encode())
                elif command == "LOGIN":
                    captured["imap_login"] = arguments
                    writer.write(f"{tag} OK LOGIN completed\r\n".encode())
                elif command == "EXAMINE":
                    writer.write(b"* 1 EXISTS\r\n* OK [UIDVALIDITY 77] stable\r\n")
                    writer.write(f"{tag} OK [READ-ONLY] EXAMINE completed\r\n".encode())
                elif command == "UID SEARCH":
                    captured["imap_searches"].append(arguments)
                    if arguments.endswith("UID 1:*"):
                        writer.write(b"* SEARCH 1\r\n")
                    else:
                        writer.write(b"* SEARCH\r\n")
                    writer.write(f"{tag} OK SEARCH completed\r\n".encode())
                elif command == "UID FETCH":
                    if arguments.startswith("1 "):
                        writer.write(f"* 1 FETCH (UID 1 BODY[] {{{len(raw)}}}\r\n".encode())
                        writer.write(raw + b"\r\n)\r\n")
                        captured["imap_fetches"] = captured.get("imap_fetches", 0) + 1
                    writer.write(f"{tag} OK FETCH completed\r\n".encode())
                elif command == "LOGOUT":
                    writer.write(b"* BYE logging out\r\n")
                    writer.write(f"{tag} OK LOGOUT completed\r\n".encode())
                    writer.flush()
                    return
                else:
                    writer.write(f"{tag} BAD unsupported command\r\n".encode())
                writer.flush()

    class SMTPHandler(socketserver.StreamRequestHandler):
        def handle(self) -> None:
            connection = self.request
            connection.settimeout(5)
            reader, writer = self.rfile, self.wfile
            tls_enabled = False
            writer.write(b"220 localhost XAA mail cycle fixture\r\n")
            writer.flush()
            while line := reader.readline():
                command = line.decode("ascii").strip()
                verb, _, arguments = command.partition(" ")
                if verb.upper() == "EHLO":
                    writer.write(
                        b"250-localhost\r\n250-STARTTLS\r\n250 SIZE 100000\r\n"
                        if not tls_enabled
                        else b"250-localhost\r\n250-AUTH PLAIN LOGIN\r\n250 SIZE 100000\r\n"
                    )
                elif verb.upper() == "STARTTLS":
                    writer.write(b"220 Ready to start TLS\r\n")
                    writer.flush()
                    connection = server_tls.wrap_socket(connection, server_side=True)
                    captured["smtp_tls"].append(connection.version())
                    tls_enabled = True
                    self.request = connection
                    self.rfile = connection.makefile("rb")
                    self.wfile = connection.makefile("wb")
                    reader, writer = self.rfile, self.wfile
                elif verb.upper() == "AUTH":
                    encoded = arguments.partition(" ")[2]
                    if not encoded:
                        writer.write(b"334 \r\n")
                        writer.flush()
                        encoded = reader.readline().decode("ascii").strip()
                    captured["smtp_auth"].append(base64.b64decode(encoded).decode("utf-8"))
                    writer.write(b"235 2.7.0 Authentication successful\r\n")
                elif verb.upper() == "MAIL":
                    captured["mail_from"] = arguments
                    writer.write(b"250 2.1.0 Sender accepted\r\n")
                elif verb.upper() == "RCPT":
                    captured["rcpt_to"] = arguments
                    writer.write(b"250 2.1.5 Recipient accepted\r\n")
                elif verb.upper() == "DATA":
                    writer.write(b"354 End data with <CR><LF>.<CR><LF>\r\n")
                    writer.flush()
                    body: list[bytes] = []
                    while message_line := reader.readline():
                        if message_line == b".\r\n":
                            break
                        body.append(
                            message_line[1:] if message_line.startswith(b"..") else message_line
                        )
                    captured["smtp_messages"].append(b"".join(body))
                    writer.write(b"250 2.0.0 queued\r\n")
                elif verb.upper() == "QUIT":
                    writer.write(b"221 2.0.0 bye\r\n")
                    writer.flush()
                    return
                else:
                    writer.write(b"250 OK\r\n")
                writer.flush()

    class MailServer(socketserver.ThreadingTCPServer):
        allow_reuse_address = True
        daemon_threads = True

    class IMAPServer(MailServer):
        pass

    class SMTPServer(MailServer):
        pass

    with (
        IMAPServer(("127.0.0.1", 0), IMAPHandler) as imap_server,
        SMTPServer(("127.0.0.1", 0), SMTPHandler) as smtp_server,
    ):
        imap_thread = threading.Thread(target=imap_server.serve_forever, daemon=True)
        smtp_thread = threading.Thread(target=smtp_server.serve_forever, daemon=True)
        imap_thread.start()
        smtp_thread.start()
        try:
            config = EmailConfig.parse(
                {
                    "address": "agent@example.test",
                    "password": "fixture-app-password",
                    "imap_host": "127.0.0.1",
                    "imap_port": str(imap_server.server_address[1]),
                    "smtp_host": "127.0.0.1",
                    "smtp_port": str(smtp_server.server_address[1]),
                    "allowed_senders": "owner@example.test",
                    "authserv_id": "mx.example.test",
                }
            )
            runs = RunStore(tmp_path / "email-full-cycle.sqlite3")
            store = EmailStore(runs)
            mailbox_id = store.save_config(config)
            credentials = MemoryCredentials()
            credentials.set(
                json.dumps(
                    {
                        "address": config.address,
                        "imap_host": config.imap_host,
                        "imap_port": str(config.imap_port),
                        "smtp_host": config.smtp_host,
                        "smtp_port": str(config.smtp_port),
                        "smtp_security": config.smtp_security,
                        "allowed_senders": "owner@example.test",
                        "authserv_id": config.authserv_id,
                    }
                ),
                "email-mailbox-config",
            )
            credentials.set(config.password, "email-mailbox-password")
            with runs.connection() as connection:
                connection.execute(
                    "INSERT INTO provider_profiles(id,adapter,endpoint,selected_model,secret_reference,capability_snapshot,created_at,updated_at) VALUES('lm-studio','lm-studio','http://127.0.0.1:1234','fixture/model',NULL,NULL,?,?)",
                    (utc_now(), utc_now()),
                )
            submitted: list[str] = []
            captured["smtp_errors"] = []
            service = EmailService(runs, credentials, submitted.append)

            def track_send(send):
                def wrapped(send_config, delivery):
                    try:
                        return send(send_config, delivery)
                    except Exception as exc:
                        captured["smtp_errors"].append(repr(exc))
                        raise

                return wrapped

            service._send = track_send(service._send)

            async def scenario() -> None:
                await service.cycle()
                assert len(submitted) == 1
                run_id = submitted[0]
                with runs.connection() as connection:
                    connection.execute(
                        "UPDATE runs SET state='completed',updated_at=? WHERE id=?",
                        (utc_now(), run_id),
                    )
                    RunStore.record_event(
                        connection,
                        run_id,
                        "model.message",
                        {"message": {"role": "assistant", "content": "The check passed."}},
                    )
                await service.cycle()

                from xaa.scheduler.service import ScheduleService
                from xaa.storage.schedules import ScheduleStore

                scheduled_at = datetime.now(UTC).replace(tzinfo=None) - timedelta(hours=2)
                schedules = ScheduleStore(runs)
                schedule = schedules.create(
                    objective="Produce a scheduled report",
                    acceptance_criteria=[],
                    workspace=None,
                    model="fixture/model",
                    start_at=scheduled_at,
                    frequency="once",
                    timezone="UTC",
                    missed_run_policy="run_once",
                    max_iterations=2,
                    max_seconds=60,
                    delivery_destination=f"email:{config.address}:owner@example.test",
                )
                schedule_run_ids = ScheduleService(runs, submitted.append).tick(
                    scheduled_at.replace(tzinfo=UTC)
                )
                assert len(schedule_run_ids) == 1
                schedule_run_id = schedule_run_ids[0]
                with runs.connection() as connection:
                    connection.execute(
                        "UPDATE runs SET state='completed',updated_at=? WHERE id=?",
                        (utc_now(), schedule_run_id),
                    )
                    RunStore.record_event(
                        connection,
                        schedule_run_id,
                        "model.message",
                        {
                            "message": {
                                "role": "assistant",
                                "content": "The scheduled check passed.",
                            }
                        },
                    )
                await service.cycle()
                restarted_service = EmailService(runs, credentials, submitted.append)
                restarted_service._send = track_send(restarted_service._send)
                await restarted_service.cycle()
                assert schedules.get(schedule["id"]) is not None

            asyncio.run(scenario())
            assert len(submitted) == 2
            with runs.connection() as connection:
                schedule_delivery_state = connection.execute(
                    "SELECT d.state,d.account_id,d.external_identity,d.result_external_identity "
                    "FROM schedule_deliveries d JOIN schedule_executions e ON e.id=d.execution_id "
                    "JOIN runs r ON r.id=e.run_id"
                ).fetchone()
            assert schedule_delivery_state is not None
            assert schedule_delivery_state["state"] == "sent", (
                dict(schedule_delivery_state),
                captured["smtp_errors"],
            )
            assert store.status(config.address)["deliveries"] == {"sent": 1}
            with runs.connection() as connection:
                row = connection.execute(
                    "SELECT uid_validity,uid,delivery_state,delivery_message_id FROM email_messages WHERE mailbox_id=?",
                    (mailbox_id,),
                ).fetchone()
            assert row is not None
            assert (row["uid_validity"], row["uid"], row["delivery_state"]) == (
                "77",
                "1",
                "sent",
            )
            assert row["delivery_message_id"]
        finally:
            imap_server.shutdown()
            smtp_server.shutdown()
            imap_thread.join(timeout=5)
            smtp_thread.join(timeout=5)

    assert captured["imap_login"] == 'agent@example.test "fixture-app-password"'
    assert captured["imap_fetches"] == 1
    assert len(captured["imap_searches"]) == 4
    assert captured["imap_searches"][0].endswith("UID 1:*")
    assert all(item.endswith("UID 2:*") for item in captured["imap_searches"][1:])
    assert len(captured["smtp_tls"]) == 2
    assert set(captured["smtp_tls"]) <= {"TLSv1.2", "TLSv1.3"}
    assert captured["smtp_auth"] == [
        "\x00agent@example.test\x00fixture-app-password",
        "\x00agent@example.test\x00fixture-app-password",
    ]
    assert str(captured["mail_from"]).lower().startswith("from:<agent@example.test>")
    assert str(captured["rcpt_to"]).lower() == "to:<owner@example.test>"
    assert len(captured["smtp_messages"]) == 2
    reply = captured["smtp_messages"][0]
    assert original_message_id.encode("ascii") in reply
    assert b"The check passed." in reply
    scheduled_report = captured["smtp_messages"][1]
    assert b"The scheduled check passed." in scheduled_report
    with runs.connection() as connection:
        scheduled_delivery = connection.execute(
            "SELECT state,message_id FROM schedule_deliveries"
        ).fetchone()
    assert scheduled_delivery is not None
    assert scheduled_delivery["state"] == "sent"
    assert scheduled_delivery["message_id"]
    assert scheduled_delivery["message_id"].encode("ascii") in scheduled_report
