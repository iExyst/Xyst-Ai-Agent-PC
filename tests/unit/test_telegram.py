from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from pathlib import Path
from threading import Barrier

import httpx
import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr
from xaa.api.app import create_app
from xaa.channels.telegram import (
    MAX_TELEGRAM_DOCUMENT_BYTES,
    MAX_TELEGRAM_RESPONSE_BYTES,
    MAX_TEXT_CHARS,
    TELEGRAM_SEND_CONTRACT,
    TelegramApiError,
    TelegramBotApi,
    TelegramIdentity,
    TelegramService,
    TelegramStore,
)
from xaa.providers.lm_studio import LMStudioProvider
from xaa.storage.runs import RunStore, utc_now

TOKEN = "a-test-token-that-is-long-enough-to-pass-validation"
HEADERS = {"Authorization": f"Bearer {TOKEN}"}
IDENTITY = TelegramIdentity("42", "xaa_test_bot")
PAIR_CODE = "A_very_long_secure_pairing_code_987654321"


def test_telegram_send_contract_declares_bounded_external_delivery() -> None:
    contract = TELEGRAM_SEND_CONTRACT
    assert contract["name"] == "telegram.send_message"
    assert contract["version"] == "1"
    assert contract["effect"] == "external_message"
    assert contract["limits"]["text_chars"] == MAX_TEXT_CHARS
    assert contract["input_schema"]["properties"]["text"]["maxLength"] == MAX_TEXT_CHARS
    assert contract["input_schema"]["properties"]["message_thread_id"]["minimum"] == 1
    assert contract["output_schema"]["properties"]["message_id"]["type"] == "integer"
    assert "unknown" in contract["cancellation"]
    assert "Never retry an unknown outcome" in contract["retry"]
    assert "no remote" in contract["idempotency"]
    assert "delivery_state" in contract["audit_fields"]


def test_telegram_send_message_targets_forum_topic() -> None:
    import asyncio
    import json

    payloads: list[dict] = []

    async def handler(request: httpx.Request) -> httpx.Response:
        payloads.append(json.loads(request.content))
        return httpx.Response(200, json={"ok": True, "result": {"message_id": 17}})

    async def scenario() -> None:
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
            api = TelegramBotApi("fixture-token", client=client)
            assert await api.send_message("-100555", "Forum reply", message_thread_id=77) == 17

    asyncio.run(scenario())
    assert payloads == [{"chat_id": "-100555", "text": "Forum reply", "message_thread_id": 77}]


class MemoryCredentials:
    def __init__(self) -> None:
        self.values: dict[str, str] = {}

    def get(self, profile: str = "lm-studio") -> str | None:
        return self.values.get(profile)

    def set(self, token: str, profile: str = "lm-studio") -> None:
        self.values[profile] = token

    def delete(self, profile: str = "lm-studio") -> None:
        self.values.pop(profile, None)


class QuietProvider(LMStudioProvider):
    async def close(self) -> None:
        return None


class FakeTelegramBotApi:
    def __init__(self, token: str) -> None:
        self.token = token

    async def __aenter__(self):
        return self

    async def __aexit__(self, *_):
        return None

    async def get_me(self) -> TelegramIdentity:
        return IDENTITY


def private_update(update_id: int, user_id: int, text: str) -> dict:
    return {
        "update_id": update_id,
        "message": {
            "text": text,
            "from": {"id": user_id, "is_bot": False},
            "chat": {"id": user_id, "type": "private"},
        },
    }


def pair_user(store: TelegramStore, user_id: int = 123) -> str:
    store.create_pairing(PAIR_CODE)
    result = store.process_update(
        IDENTITY, private_update(1, user_id, f"/pair {PAIR_CODE}"), model="fixture/model"
    )
    assert result["state"] == "paired"
    return str(user_id)


def image_fixture(image_format: str) -> bytes:
    from io import BytesIO

    from PIL import Image

    output = BytesIO()
    Image.new("RGB", (2, 2), (12, 120, 210)).save(output, format=image_format)
    return output.getvalue()


def queued_scheduled_delivery(runs: RunStore) -> tuple[TelegramStore, str]:
    from xaa.scheduler.service import ScheduleService
    from xaa.storage.schedules import ScheduleStore

    store = TelegramStore(runs)
    pair_user(store, 123)
    current = datetime.now(UTC)
    schedule = ScheduleStore(runs).create(
        objective="Scheduled report",
        acceptance_criteria=[],
        workspace=None,
        model="fixture/model",
        start_at=current.replace(second=0, microsecond=0, tzinfo=None),
        frequency="once",
        timezone="UTC",
        missed_run_policy="skip",
        max_iterations=4,
        max_seconds=60,
        delivery_destination="telegram:42:123",
    )
    run_id = ScheduleService(runs, lambda _run_id: None).tick(current)[0]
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
    assert schedule["delivery_destination"] == "telegram:42:123"
    return store, schedule["id"]


def test_pairing_authorizes_private_user_and_duplicate_updates_create_one_run(
    workspace_tmp_path: Path,
) -> None:
    runs = RunStore(workspace_tmp_path / "telegram.sqlite3")
    with runs.connection() as connection:
        connection.execute(
            "UPDATE provider_profiles SET selected_model='fixture/model' WHERE id='lm-studio'"
        )
    channel = TelegramStore(runs)
    channel.save_bot(IDENTITY)
    pair_user(channel)

    message = private_update(2, 123, "Inspect the project and report its status")
    first = channel.process_update(IDENTITY, message, model="fixture/model")
    duplicate = channel.process_update(IDENTITY, message, model="fixture/model")

    assert first["state"] == "queued"
    assert first["run_id"] == duplicate["run_id"]
    assert duplicate["duplicate"] is True
    run = runs.get_run(str(first["run_id"]))
    assert run is not None
    assert (run["mode"], run["model"], run["workspace"]) == (
        "observe",
        "fixture/model",
        None,
    )
    with runs.connection() as connection:
        assert connection.execute("SELECT count(*) FROM runs").fetchone()[0] == 1
        assert connection.execute("SELECT count(*) FROM messages").fetchone()[0] == 1
        assert connection.execute("SELECT next_offset FROM telegram_offsets").fetchone()[0] == 3


def test_paired_private_photo_is_attached_once_to_the_durable_run(
    workspace_tmp_path: Path,
) -> None:
    runs = RunStore(workspace_tmp_path / "telegram-photo.sqlite3")
    store = TelegramStore(runs)
    pair_user(store)
    update = {
        "update_id": 2,
        "message": {
            "photo": [{"file_id": "fixture-file"}],
            "caption": "What is in this picture?",
            "from": {"id": 123},
            "chat": {"id": 123, "type": "private"},
        },
    }
    image = image_fixture("PNG")
    first = store.process_update(
        IDENTITY, update, model="fixture/vision", image_bytes=image, image_media_type="image/png"
    )
    duplicate = store.process_update(
        IDENTITY, update, model="fixture/vision", image_bytes=image, image_media_type="image/png"
    )
    assert first["state"] == "queued"
    assert duplicate["duplicate"] is True
    assert (
        runs.image_data_url(str(first["run_id"]))
        == "data:image/png;base64," + __import__("base64").b64encode(image).decode()
    )
    with runs.connection() as connection:
        assert (
            connection.execute(
                "SELECT count(*) FROM artifacts WHERE provenance='user.input_image'"
            ).fetchone()[0]
            == 1
        )


def test_paired_private_photo_without_vision_capability_creates_no_run(
    workspace_tmp_path: Path,
) -> None:
    runs = RunStore(workspace_tmp_path / "telegram-photo-no-vision.sqlite3")
    store = TelegramStore(runs)
    pair_user(store)
    update = {
        "update_id": 2,
        "message": {
            "photo": [{"file_id": "fixture-file"}],
            "from": {"id": 123},
            "chat": {"id": 123, "type": "private"},
        },
    }
    result = store.process_update(
        IDENTITY, update, model="fixture/text", image_rejection="vision_unavailable"
    )
    assert result["state"] == "vision_unavailable"
    delivery = store.claim_delivery(IDENTITY.account_id)
    assert delivery is not None
    assert delivery["run_id"] is None
    assert "vision-capable model" in delivery["text"]
    assert store.claim_delivery(IDENTITY.account_id) is None
    store.finish_delivery(
        IDENTITY.account_id,
        update["update_id"],
        state="sent",
        message_id=42,
        text=delivery["text"],
    )
    with runs.connection() as connection:
        assert connection.execute("SELECT count(*) FROM runs").fetchone()[0] == 0
        assert connection.execute("SELECT count(*) FROM artifacts").fetchone()[0] == 0
        assert tuple(
            connection.execute(
                "SELECT role,content,run_id FROM messages ORDER BY sequence DESC LIMIT 1"
            ).fetchone()
        ) == ("assistant", delivery["text"], None)


def test_paired_private_document_is_retained_once_with_extracted_text(
    workspace_tmp_path: Path,
) -> None:
    runs = RunStore(workspace_tmp_path / "telegram-document.sqlite3")
    store = TelegramStore(runs)
    pair_user(store)
    update = {
        "update_id": 3,
        "message": {
            "document": {"file_name": "../brief.txt", "mime_type": "text/plain"},
            "caption": "Summarize this file.",
            "from": {"id": 123},
            "chat": {"id": 123, "type": "private"},
        },
    }
    source = b"Private report marker: MAPLE-9207"
    extracted = source.decode("utf-8")

    first = store.process_update(
        IDENTITY,
        update,
        model="fixture/model",
        document_bytes=source,
        document_media_type="text/plain",
        document_filename="../brief.txt",
        document_text=extracted,
    )
    duplicate = store.process_update(
        IDENTITY,
        update,
        model="fixture/model",
        document_bytes=source,
        document_media_type="text/plain",
        document_filename="../brief.txt",
        document_text=extracted,
    )

    assert first["state"] == "queued"
    assert duplicate["duplicate"] is True
    assert runs.document_attachment(str(first["run_id"])) == (
        source,
        "text/plain",
        "brief.txt",
    )
    assert "MAPLE-9207" in (runs.document_text(str(first["run_id"])) or "")
    with runs.connection() as connection:
        assert connection.execute("SELECT COUNT(*) FROM artifacts").fetchone()[0] == 2


def test_invalid_telegram_photo_notice_does_not_blame_model_capability(
    workspace_tmp_path: Path,
) -> None:
    runs = RunStore(workspace_tmp_path / "telegram-photo-invalid.sqlite3")
    store = TelegramStore(runs)
    pair_user(store)
    update = {
        "update_id": 3,
        "message": {
            "photo": [{"file_id": "fixture-file"}],
            "from": {"id": 123},
            "chat": {"id": 123, "type": "private"},
        },
    }
    result = store.process_update(
        IDENTITY, update, model="fixture/vision", image_rejection="image_invalid"
    )
    assert result["state"] == "image_invalid"
    delivery = store.claim_delivery(IDENTITY.account_id)
    assert delivery is not None
    assert "couldn't read that image" in delivery["text"]
    assert "vision-capable" not in delivery["text"]
    with runs.connection() as connection:
        assert connection.execute("SELECT count(*) FROM runs").fetchone()[0] == 0
        assert connection.execute("SELECT count(*) FROM artifacts").fetchone()[0] == 0


def test_unpaired_users_and_group_chats_cannot_create_runs(workspace_tmp_path: Path) -> None:
    runs = RunStore(workspace_tmp_path / "telegram-auth.sqlite3")
    channel = TelegramStore(runs)
    unpaired = channel.process_update(
        IDENTITY, private_update(1, 555, "Do something"), model="fixture/model"
    )
    group = {
        "update_id": 2,
        "message": {
            "text": "Do something",
            "from": {"id": 555},
            "chat": {"id": -100555, "type": "supergroup"},
        },
    }
    group_result = channel.process_update(IDENTITY, group, model="fixture/model")
    assert unpaired["state"] == "ignored"
    assert group_result["state"] == "ignored"
    with runs.connection() as connection:
        assert connection.execute("SELECT count(*) FROM runs").fetchone()[0] == 0
        assert connection.execute("SELECT count(*) FROM channel_bindings").fetchone()[0] == 0


def test_telegram_start_command_returns_local_help_without_creating_a_run(
    workspace_tmp_path: Path,
) -> None:
    runs = RunStore(workspace_tmp_path / "telegram-help-command.sqlite3")
    channel = TelegramStore(runs)
    result = channel.process_update(
        IDENTITY,
        private_update(1, 555, "/start@xaa_test_bot"),
        model=None,
    )
    unknown_command = channel.process_update(
        IDENTITY, private_update(2, 555, "/not-a-command"), model=None
    )
    assert result["state"] == "help"
    assert unknown_command["state"] == "help"
    delivery = channel.claim_delivery(IDENTITY.account_id)
    assert delivery is not None
    assert delivery["chat_id"] == "555"
    assert "generate a one-time code" in delivery["text"]
    assert "/pair CODE" in delivery["text"]
    channel.finish_delivery(
        IDENTITY.account_id,
        delivery["update_id"],
        state="sent",
        message_id=18,
        text=delivery["text"],
    )
    assert channel.claim_delivery(IDENTITY.account_id) is not None
    with runs.connection() as connection:
        assert connection.execute("SELECT count(*) FROM runs").fetchone()[0] == 0
        assert connection.execute("SELECT count(*) FROM channel_bindings").fetchone()[0] == 0


def test_allowed_group_text_uses_isolated_forum_topic_sessions_and_delivery(
    workspace_tmp_path: Path,
) -> None:
    runs = RunStore(workspace_tmp_path / "telegram-group-topics.sqlite3")
    channel = TelegramStore(runs)
    pair_user(channel, 123)
    channel.save_bot(IDENTITY)
    assert channel.set_allowed_groups(IDENTITY.account_id, ["-100555"]) == ["-100555"]

    def group_update(update_id: int, topic_id: int, text: str = "Summarize this") -> dict:
        return {
            "update_id": update_id,
            "message": {
                "message_thread_id": topic_id,
                "text": text,
                "from": {"id": 123},
                "chat": {"id": -100555, "type": "supergroup"},
            },
        }

    first = channel.process_update(IDENTITY, group_update(2, 77), model="fixture/model")
    duplicate = channel.process_update(IDENTITY, group_update(2, 77), model="fixture/model")
    second_topic = channel.process_update(
        IDENTITY, group_update(3, 78, "Another topic"), model="fixture/model"
    )
    unpaired = group_update(4, 77)
    unpaired["message"]["from"]["id"] = 999
    denied = channel.process_update(IDENTITY, unpaired, model="fixture/model")
    bot_message = group_update(7, 77)
    bot_message["message"]["from"]["is_bot"] = True
    ignored_bot = channel.process_update(IDENTITY, bot_message, model="fixture/model")
    group_command = channel.process_update(
        IDENTITY, group_update(8, 77, "/help"), model="fixture/model"
    )
    media = group_update(5, 77)
    media["message"].pop("text")
    media["message"]["photo"] = [{"file_id": "must-not-fetch"}]
    ignored_media = channel.process_update(IDENTITY, media, model="fixture/model")

    assert first["state"] == second_topic["state"] == "queued"
    assert duplicate["duplicate"] is True
    assert denied["state"] == ignored_media["state"] == "ignored"
    assert ignored_bot["state"] == "ignored"
    assert group_command["state"] == "ignored"
    with runs.connection() as connection:
        sessions = connection.execute(
            "SELECT group_id,topic_id,session_id FROM telegram_group_sessions ORDER BY topic_id"
        ).fetchall()
        assert [(row["group_id"], row["topic_id"]) for row in sessions] == [
            ("-100555", 77),
            ("-100555", 78),
        ]
        assert sessions[0]["session_id"] != sessions[1]["session_id"]
        assert connection.execute("SELECT count(*) FROM runs").fetchone()[0] == 2
        connection.execute(
            "UPDATE runs SET state='completed',updated_at=? WHERE id=?",
            (utc_now(), first["run_id"]),
        )
        RunStore.record_event(
            connection,
            str(first["run_id"]),
            "model.message",
            {"message": {"role": "assistant", "content": "Topic reply."}},
        )
    delivery = channel.claim_delivery(IDENTITY.account_id)
    assert delivery is not None
    assert delivery["chat_id"] == "-100555"
    assert delivery["topic_id"] == 77
    assert channel.allowed_groups(IDENTITY.account_id) == ["-100555"]
    channel.finish_delivery(
        IDENTITY.account_id,
        delivery["update_id"],
        state="sent",
        message_id=89,
        text=delivery["text"],
    )

    with runs.connection() as connection:
        connection.execute(
            "UPDATE runs SET state='completed',updated_at=? WHERE id=?",
            (utc_now(), second_topic["run_id"]),
        )
        RunStore.record_event(
            connection,
            str(second_topic["run_id"]),
            "model.message",
            {"message": {"role": "assistant", "content": "Stale topic reply."}},
        )
    channel.set_allowed_groups(IDENTITY.account_id, [])
    assert channel.claim_delivery(IDENTITY.account_id) is None
    with runs.connection() as connection:
        assert (
            connection.execute(
                "SELECT delivery_state FROM telegram_updates WHERE update_id=3"
            ).fetchone()[0]
            == "failed"
        )

    channel.set_allowed_groups(IDENTITY.account_id, ["-100555"])
    last = channel.process_update(
        IDENTITY, group_update(6, 79, "A third topic"), model="fixture/model"
    )
    with runs.connection() as connection:
        connection.execute(
            "UPDATE runs SET state='completed',updated_at=? WHERE id=?",
            (utc_now(), last["run_id"]),
        )
        RunStore.record_event(
            connection,
            str(last["run_id"]),
            "model.message",
            {"message": {"role": "assistant", "content": "Reply from revoked user."}},
        )
    assert channel.revoke_users(IDENTITY.account_id) == 1
    assert channel.claim_delivery(IDENTITY.account_id) is None
    with runs.connection() as connection:
        assert (
            connection.execute(
                "SELECT delivery_state FROM telegram_updates WHERE update_id=6"
            ).fetchone()[0]
            == "failed"
        )


def test_pairing_is_single_use_and_requires_the_selected_model(workspace_tmp_path: Path) -> None:
    runs = RunStore(workspace_tmp_path / "telegram-pairing.sqlite3")
    channel = TelegramStore(runs)
    channel.create_pairing(PAIR_CODE)
    paired = channel.process_update(
        IDENTITY, private_update(1, 123, f"/pair {PAIR_CODE}"), model=None
    )
    rejected = channel.process_update(
        IDENTITY, private_update(2, 456, f"/pair {PAIR_CODE}"), model="fixture/model"
    )
    no_model = channel.process_update(IDENTITY, private_update(3, 123, "Run a task"), model=None)
    assert paired["state"] == "paired"
    assert rejected["state"] == "pairing_rejected"
    assert no_model["state"] == "model_unavailable"
    with runs.connection() as connection:
        assert connection.execute("SELECT count(*) FROM runs").fetchone()[0] == 0
        saved_hash = connection.execute("SELECT code_hash FROM telegram_pairing_codes").fetchone()[
            0
        ]
    assert PAIR_CODE not in saved_hash


def test_delivery_outbox_claims_once_and_persists_reply_to_session(
    workspace_tmp_path: Path,
) -> None:
    runs = RunStore(workspace_tmp_path / "telegram-delivery.sqlite3")
    channel = TelegramStore(runs)
    pair_user(channel)
    queued = channel.process_update(
        IDENTITY, private_update(2, 123, "Tell me a fact"), model="fixture/model"
    )
    run_id = str(queued["run_id"])
    with runs.connection() as connection:
        connection.execute(
            "UPDATE runs SET state='completed',updated_at=? WHERE id=?", (utc_now(), run_id)
        )
        RunStore.record_event(
            connection,
            run_id,
            "model.message",
            {"message": {"role": "assistant", "content": "A grounded final answer."}},
        )
    delivery = channel.claim_delivery(IDENTITY.account_id)
    assert delivery is not None
    assert delivery["text"] == "A grounded final answer."
    assert channel.claim_delivery(IDENTITY.account_id) is None
    channel.finish_delivery(
        IDENTITY.account_id,
        delivery["update_id"],
        state="sent",
        message_id=88,
        text=delivery["text"],
    )
    assert channel.claim_delivery(IDENTITY.account_id) is None
    with runs.connection() as connection:
        recorded_delivery = connection.execute(
            "SELECT delivery_state,delivery_message_id FROM telegram_updates WHERE update_id=2"
        ).fetchone()
        reply = connection.execute(
            "SELECT role,content FROM messages ORDER BY sequence DESC LIMIT 1"
        ).fetchone()
    assert tuple(recorded_delivery) == ("sent", 88)
    assert tuple(reply) == ("assistant", "A grounded final answer.")


def test_concurrent_delivery_workers_claim_a_reply_once(workspace_tmp_path: Path) -> None:
    runs = RunStore(workspace_tmp_path / "telegram-concurrent-delivery.sqlite3")
    channel = TelegramStore(runs)
    pair_user(channel)
    queued = channel.process_update(
        IDENTITY, private_update(2, 123, "Tell me a fact"), model="fixture/model"
    )
    run_id = str(queued["run_id"])
    with runs.connection() as connection:
        connection.execute(
            "UPDATE runs SET state='completed',updated_at=? WHERE id=?", (utc_now(), run_id)
        )
        RunStore.record_event(
            connection,
            run_id,
            "model.message",
            {"message": {"role": "assistant", "content": "A grounded final answer."}},
        )

    workers = [TelegramStore(RunStore(runs.path)) for _ in range(2)]
    barrier = Barrier(3)

    def claim(worker: TelegramStore):
        barrier.wait(timeout=5)
        return worker.claim_delivery(IDENTITY.account_id)

    with ThreadPoolExecutor(max_workers=2) as pool:
        futures = [pool.submit(claim, worker) for worker in workers]
        barrier.wait(timeout=5)
        claims = [future.result(timeout=10) for future in futures]

    deliveries = [delivery for delivery in claims if delivery is not None]
    assert len(deliveries) == 1
    assert deliveries[0]["update_id"] == 2
    assert deliveries[0]["text"] == "A grounded final answer."
    with runs.connection() as connection:
        state = connection.execute(
            "SELECT delivery_state FROM telegram_updates WHERE account_id=? AND update_id=2",
            (IDENTITY.account_id,),
        ).fetchone()[0]
    assert state == "sending"


def test_unknown_delivery_is_never_automatically_retried(workspace_tmp_path: Path) -> None:
    runs = RunStore(workspace_tmp_path / "telegram-unknown.sqlite3")
    channel = TelegramStore(runs)
    pair_user(channel)
    queued = channel.process_update(
        IDENTITY, private_update(2, 123, "Tell me something"), model="fixture/model"
    )
    run_id = str(queued["run_id"])
    with runs.connection() as connection:
        connection.execute("UPDATE runs SET state='completed' WHERE id=?", (run_id,))
        RunStore.record_event(
            connection,
            run_id,
            "model.message",
            {"message": {"role": "assistant", "content": "Reply."}},
        )
    delivery = channel.claim_delivery(IDENTITY.account_id)
    assert delivery is not None
    channel.finish_delivery(IDENTITY.account_id, delivery["update_id"], state="unknown")
    assert channel.claim_delivery(IDENTITY.account_id) is None


def test_unknown_delivery_reconciliation_is_account_scoped_atomic_and_audited(
    workspace_tmp_path: Path,
) -> None:
    runs = RunStore(workspace_tmp_path / "telegram-reconcile.sqlite3")
    channel = TelegramStore(runs)
    pair_user(channel)
    queued = channel.process_update(
        IDENTITY, private_update(2, 123, "Tell me something"), model="fixture/model"
    )
    with runs.connection() as connection:
        connection.execute(
            "UPDATE telegram_updates SET delivery_state='unknown' WHERE account_id=? AND update_id=2",
            (IDENTITY.account_id,),
        )
    uncertain = channel.profile(IDENTITY.account_id)["unknown_deliveries"]
    assert len(uncertain) == 1
    assert uncertain[0]["update_id"] == 2
    assert uncertain[0]["user_id"] == "123"
    assert uncertain[0]["run_id"] == queued["run_id"]

    assert channel.reconcile_delivery(IDENTITY.account_id, 2, "retry")
    assert not channel.reconcile_delivery("another-account", 2, "delivered")
    assert not channel.reconcile_delivery(IDENTITY.account_id, 2, "delivered")
    profile = channel.profile(IDENTITY.account_id)
    assert profile["unknown_deliveries"] == []
    assert profile["deliveries"]["pending"] == 1
    with runs.connection() as connection:
        row = connection.execute(
            "SELECT resolution FROM telegram_delivery_reconciliations WHERE account_id=? AND update_id=2",
            (IDENTITY.account_id,),
        ).fetchone()
        state = connection.execute(
            "SELECT delivery_state FROM telegram_updates WHERE account_id=? AND update_id=2",
            (IDENTITY.account_id,),
        ).fetchone()[0]
    assert row["resolution"] == "retry"
    assert state == "pending"


def test_confirmed_runless_image_notice_is_saved_in_linked_session(
    workspace_tmp_path: Path,
) -> None:
    runs = RunStore(workspace_tmp_path / "telegram-image-notice-reconcile.sqlite3")
    channel = TelegramStore(runs)
    pair_user(channel)
    result = channel.process_update(
        IDENTITY,
        {
            "update_id": 2,
            "message": {
                "photo": [{"file_id": "fixture-image"}],
                "from": {"id": 123},
                "chat": {"id": 123, "type": "private"},
            },
        },
        model=None,
        image_rejection="vision_unavailable",
    )
    assert result == {"state": "vision_unavailable", "run_id": None, "duplicate": False}
    with runs.connection() as connection:
        connection.execute(
            "UPDATE telegram_updates SET delivery_state='unknown' WHERE account_id=? AND update_id=2",
            (IDENTITY.account_id,),
        )

    assert channel.reconcile_delivery(IDENTITY.account_id, 2, "delivered")
    with runs.connection() as connection:
        update = connection.execute(
            "SELECT session_id,run_id,delivery_state FROM telegram_updates WHERE account_id=? AND update_id=2",
            (IDENTITY.account_id,),
        ).fetchone()
        messages = connection.execute(
            "SELECT run_id,role,content FROM messages WHERE session_id=? ORDER BY sequence",
            (update["session_id"],),
        ).fetchall()
    assert update["run_id"] is None
    assert update["delivery_state"] == "sent"
    assert [(row["run_id"], row["role"], row["content"]) for row in messages] == [
        (
            None,
            "assistant",
            "I couldn't accept that image. Choose a vision-capable model and send a valid PNG or JPEG image.",
        )
    ]


def test_confirmed_run_reply_is_saved_once_in_linked_session(
    workspace_tmp_path: Path,
) -> None:
    runs = RunStore(workspace_tmp_path / "telegram-run-reply-reconcile.sqlite3")
    channel = TelegramStore(runs)
    pair_user(channel)
    result = channel.process_update(
        IDENTITY, private_update(2, 123, "Tell me something"), model="fixture/model"
    )
    run_id = str(result["run_id"])
    with runs.connection() as connection:
        connection.execute("UPDATE runs SET state='completed' WHERE id=?", (run_id,))
        RunStore.record_event(
            connection,
            run_id,
            "model.message",
            {"message": {"role": "assistant", "content": "Confirmed answer."}},
        )
        connection.execute(
            "UPDATE telegram_updates SET delivery_state='unknown' WHERE account_id=? AND update_id=2",
            (IDENTITY.account_id,),
        )

    assert channel.reconcile_delivery(IDENTITY.account_id, 2, "delivered")
    assert not channel.reconcile_delivery(IDENTITY.account_id, 2, "delivered")
    with runs.connection() as connection:
        row = connection.execute(
            "SELECT session_id,run_id FROM telegram_updates WHERE account_id=? AND update_id=2",
            (IDENTITY.account_id,),
        ).fetchone()
        messages = connection.execute(
            "SELECT run_id,role,content FROM messages WHERE session_id=? ORDER BY sequence",
            (row["session_id"],),
        ).fetchall()
    assert row["run_id"] == run_id
    assert [(item["run_id"], item["role"], item["content"]) for item in messages] == [
        (run_id, "user", "Tell me something"),
        (run_id, "assistant", "Confirmed answer."),
    ]


def test_abandoned_send_intent_becomes_unknown_after_restart(workspace_tmp_path: Path) -> None:
    runs = RunStore(workspace_tmp_path / "telegram-recovery.sqlite3")
    channel = TelegramStore(runs)
    pair_user(channel)
    queued = channel.process_update(
        IDENTITY, private_update(2, 123, "Tell me something"), model="fixture/model"
    )
    with runs.connection() as connection:
        connection.execute("UPDATE runs SET state='completed' WHERE id=?", (queued["run_id"],))
        RunStore.record_event(
            connection,
            str(queued["run_id"]),
            "model.message",
            {"message": {"role": "assistant", "content": "Reply."}},
        )
    delivery = channel.claim_delivery(IDENTITY.account_id)
    assert delivery is not None
    reopened = TelegramStore(RunStore(runs.path))
    assert reopened.reconcile_abandoned_sends() == 1
    assert reopened.claim_delivery(IDENTITY.account_id) is None
    assert reopened.profile(IDENTITY.account_id)["deliveries"] == {"unknown": 1}


def test_scheduled_delivery_unknown_after_restart_is_never_retried(
    workspace_tmp_path: Path,
) -> None:
    from xaa.storage.schedules import ScheduleStore

    database = workspace_tmp_path / "scheduled-delivery-recovery.sqlite3"
    runs = RunStore(database)
    store, schedule_id = queued_scheduled_delivery(runs)
    claimed = store.claim_schedule_delivery(IDENTITY.account_id)
    assert claimed is not None
    assert claimed["text"] == "Scheduled report complete."

    reopened = RunStore(database)
    recovered = TelegramStore(reopened)
    assert recovered.reconcile_abandoned_sends() == 1
    assert recovered.claim_schedule_delivery(IDENTITY.account_id) is None
    schedule = ScheduleStore(reopened).get(schedule_id)
    assert schedule is not None
    assert schedule["executions"][0]["delivery_evidence"] == "unknown"
    with reopened.connection() as connection:
        assert (
            connection.execute("SELECT state FROM schedule_deliveries").fetchone()[0] == "unknown"
        )


def test_scheduled_delivery_reconciliation_is_scoped_audited_and_bounded(
    workspace_tmp_path: Path,
) -> None:
    from xaa.storage.schedules import ScheduleStore

    runs = RunStore(workspace_tmp_path / "scheduled-delivery-reconcile.sqlite3")
    channel, schedule_id = queued_scheduled_delivery(runs)
    delivery = channel.claim_schedule_delivery(IDENTITY.account_id)
    assert delivery is not None
    channel.finish_schedule_delivery(
        delivery["execution_id"],
        state="unknown",
        delivery_error="Telegram delivery outcome is unknown.",
    )
    with runs.connection() as connection:
        assert (
            connection.execute(
                "SELECT delivery_error FROM schedule_deliveries WHERE execution_id=?",
                (delivery["execution_id"],),
            ).fetchone()["delivery_error"]
            == "Telegram delivery outcome is unknown."
        )
    schedule_store = ScheduleStore(runs)
    schedule = schedule_store.get(schedule_id)
    assert schedule is not None
    execution_id = schedule["executions"][0]["id"]
    with runs.connection() as connection:
        for index in range(21):
            connection.execute(
                "INSERT INTO schedule_executions (id,schedule_id,occurrence_id,run_id,state,delivery_evidence,created_at,completed_at) VALUES (?,?,?,NULL,'overlap_skipped',NULL,?,?)",
                (
                    f"later-{index}",
                    schedule_id,
                    f"later-occurrence-{index}",
                    utc_now(),
                    utc_now(),
                ),
            )
    schedule = schedule_store.get(schedule_id)
    assert schedule is not None
    assert execution_id in {item["id"] for item in schedule["executions"]}

    assert schedule_store.reconcile_delivery(schedule_id, execution_id, "42", "retry") == "resolved"
    assert (
        schedule_store.reconcile_delivery(schedule_id, execution_id, "another-account", "delivered")
        == "not_unknown"
    )
    with runs.connection() as connection:
        audit = connection.execute(
            "SELECT resolution FROM schedule_delivery_reconciliations WHERE execution_id=?",
            (execution_id,),
        ).fetchone()
        state = connection.execute(
            "SELECT state FROM schedule_deliveries WHERE execution_id=?", (execution_id,)
        ).fetchone()[0]
        connection.execute(
            "UPDATE schedule_deliveries SET state='unknown',attempt_count=3 WHERE execution_id=?",
            (execution_id,),
        )
    assert audit["resolution"] == "retry"
    assert state == "pending"
    assert (
        schedule_store.reconcile_delivery(schedule_id, execution_id, "42", "retry")
        == "attempt_limit"
    )
    assert (
        schedule_store.reconcile_delivery(schedule_id, execution_id, "42", "delivered")
        == "resolved"
    )
    with runs.connection() as connection:
        assert (
            connection.execute(
                "SELECT delivery_error FROM schedule_deliveries WHERE execution_id=?",
                (execution_id,),
            ).fetchone()["delivery_error"]
            is None
        )


def test_service_cycle_reconciles_interrupted_scheduled_http_send_after_restart(
    workspace_tmp_path: Path,
) -> None:
    import asyncio

    database = workspace_tmp_path / "scheduled-http-send-restart.sqlite3"
    original_runs = RunStore(database)
    original_store, schedule_id = queued_scheduled_delivery(original_runs)
    claimed = original_store.claim_schedule_delivery(IDENTITY.account_id)
    assert claimed is not None
    sends: list[str] = []

    async def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith("/getMe"):
            return httpx.Response(
                200, json={"ok": True, "result": {"id": 42, "username": "xaa_test_bot"}}
            )
        if request.url.path.endswith("/getUpdates"):
            return httpx.Response(200, json={"ok": True, "result": []})
        if request.url.path.endswith("/sendMessage"):
            sends.append(request.url.path)
            return httpx.Response(200, json={"ok": True, "result": {"message_id": 77}})
        raise AssertionError(f"Unexpected Telegram API endpoint: {request.url.path}")

    transport = httpx.MockTransport(handler)

    class Credentials(MemoryCredentials):
        def __init__(self) -> None:
            super().__init__()
            self.values["telegram-bot"] = "fixture-token"

    class FixtureApi(TelegramBotApi):
        def __init__(self, token: str) -> None:
            super().__init__(token, client=httpx.AsyncClient(transport=transport))

    reopened = RunStore(database)
    service = TelegramService(reopened, Credentials(), lambda _run_id: None, api_factory=FixtureApi)

    asyncio.run(service.cycle())

    from xaa.storage.schedules import ScheduleStore

    saved = ScheduleStore(reopened).get(schedule_id)
    assert saved is not None
    assert saved["executions"][0]["delivery_evidence"] == "unknown"
    assert sends == []
    with reopened.connection() as connection:
        assert (
            connection.execute("SELECT state FROM schedule_deliveries").fetchone()[0] == "unknown"
        )


def test_revoked_telegram_identity_cannot_receive_scheduled_delivery(
    workspace_tmp_path: Path,
) -> None:
    runs = RunStore(workspace_tmp_path / "scheduled-delivery-revoked.sqlite3")
    store, _schedule_id = queued_scheduled_delivery(runs)
    assert store.revoke_users(IDENTITY.account_id) == 1
    assert store.claim_schedule_delivery(IDENTITY.account_id) is None
    with runs.connection() as connection:
        assert (
            connection.execute("SELECT state FROM schedule_deliveries").fetchone()[0] == "revoked"
        )


def test_scheduled_telegram_delivery_waits_until_local_quiet_hours_end(
    workspace_tmp_path: Path,
) -> None:
    runs = RunStore(workspace_tmp_path / "scheduled-delivery-quiet-hours.sqlite3")
    store, schedule_id = queued_scheduled_delivery(runs)
    with runs.connection() as connection:
        connection.execute(
            "UPDATE schedules SET quiet_hours='22:00-07:00',timezone='America/New_York' WHERE id=?",
            (schedule_id,),
        )

    # 23:00 local is quiet; the outbox remains pending and no send intent is written.
    assert (
        store.claim_schedule_delivery(
            IDENTITY.account_id, now=datetime(2026, 11, 5, 4, 0, tzinfo=UTC)
        )
        is None
    )
    with runs.connection() as connection:
        assert (
            connection.execute("SELECT state FROM schedule_deliveries").fetchone()[0] == "pending"
        )

    # 08:00 local is outside the window and the same occurrence becomes deliverable.
    delivery = store.claim_schedule_delivery(
        IDENTITY.account_id, now=datetime(2026, 11, 5, 13, 0, tzinfo=UTC)
    )
    assert delivery is not None
    assert delivery["execution_id"]


def test_scheduled_delivery_retries_only_explicit_rate_limits_with_bounded_attempts(
    workspace_tmp_path: Path,
) -> None:
    runs = RunStore(workspace_tmp_path / "scheduled-delivery-rate-limit.sqlite3")
    from xaa.storage.schedules import ScheduleStore

    store, schedule_id = queued_scheduled_delivery(runs)
    first_at = datetime(2026, 11, 5, 12, 0, tzinfo=UTC)

    first = store.claim_schedule_delivery(IDENTITY.account_id, now=first_at)
    assert first is not None
    store.finish_schedule_delivery(
        first["execution_id"],
        state="failed",
        retry_after_seconds=10,
        now=first_at,
    )
    assert (
        store.claim_schedule_delivery(IDENTITY.account_id, now=first_at + timedelta(seconds=9))
        is None
    )
    with runs.connection() as connection:
        row = connection.execute(
            "SELECT state,attempt_count,next_attempt_at FROM schedule_deliveries"
        ).fetchone()
        assert row["state"] == "pending"
        assert row["attempt_count"] == 1
        assert row["next_attempt_at"] == (first_at + timedelta(seconds=10)).isoformat()
        assert (
            connection.execute("SELECT delivery_evidence FROM schedule_executions").fetchone()[0]
            == "retrying"
        )
    history = ScheduleStore(runs).get(schedule_id)
    assert history is not None
    assert history["executions"][0]["delivery_attempt_count"] == 1
    assert (
        history["executions"][0]["delivery_next_attempt_at"]
        == (first_at + timedelta(seconds=10)).isoformat()
    )

    # A desktop restart preserves the due time and attempt count, and cannot
    # make the notification eligible before Telegram's requested delay.
    reopened_runs = RunStore(runs.path)
    reopened = TelegramStore(reopened_runs)
    assert (
        reopened.claim_schedule_delivery(IDENTITY.account_id, now=first_at + timedelta(seconds=9))
        is None
    )
    second = reopened.claim_schedule_delivery(
        IDENTITY.account_id, now=first_at + timedelta(seconds=10)
    )
    assert second is not None
    reopened.finish_schedule_delivery(
        second["execution_id"],
        state="failed",
        retry_after_seconds=10,
        now=first_at + timedelta(seconds=10),
    )
    third = store.claim_schedule_delivery(IDENTITY.account_id, now=first_at + timedelta(seconds=20))
    assert third is not None
    store.finish_schedule_delivery(
        third["execution_id"],
        state="failed",
        retry_after_seconds=10,
        now=first_at + timedelta(seconds=20),
    )
    assert (
        store.claim_schedule_delivery(IDENTITY.account_id, now=first_at + timedelta(seconds=40))
        is None
    )
    with runs.connection() as connection:
        row = connection.execute(
            "SELECT state,attempt_count,next_attempt_at FROM schedule_deliveries"
        ).fetchone()
        assert row["state"] == "failed"
        assert row["attempt_count"] == 3
        assert row["next_attempt_at"] is None


def test_revoking_telegram_identity_suppresses_a_pending_rate_limit_retry(
    workspace_tmp_path: Path,
) -> None:
    runs = RunStore(workspace_tmp_path / "scheduled-delivery-retry-revoked.sqlite3")
    store, _schedule_id = queued_scheduled_delivery(runs)
    first_at = datetime(2026, 11, 5, 12, 0, tzinfo=UTC)
    first = store.claim_schedule_delivery(IDENTITY.account_id, now=first_at)
    assert first is not None
    store.finish_schedule_delivery(
        first["execution_id"],
        state="failed",
        retry_after_seconds=10,
        now=first_at,
    )

    assert store.revoke_users(IDENTITY.account_id) == 1
    assert (
        store.claim_schedule_delivery(IDENTITY.account_id, now=first_at + timedelta(seconds=10))
        is None
    )
    with runs.connection() as connection:
        row = connection.execute("SELECT state,attempt_count FROM schedule_deliveries").fetchone()
        assert row["state"] == "revoked"
        assert row["attempt_count"] == 1


def test_telegram_rate_limit_exposes_only_bounded_retry_delay() -> None:
    async def scenario() -> None:
        async def handler(_request: httpx.Request) -> httpx.Response:
            return httpx.Response(
                429,
                json={
                    "ok": False,
                    "error_code": 429,
                    "description": "Too Many Requests",
                    "parameters": {"retry_after": 3},
                },
            )

        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
            api = TelegramBotApi("fixture-token", client=client)
            try:
                await api.send_message("123", "Scheduled result")
            except TelegramApiError as failure:
                assert failure.definitive
                assert failure.retry_after_seconds == 3
            else:
                raise AssertionError("Telegram rate limit was accepted as a successful send")

    import asyncio

    asyncio.run(scenario())


def test_telegram_image_download_uses_fixed_host_and_enforces_size_limit() -> None:
    import asyncio

    async def scenario() -> None:
        requests: list[httpx.Request] = []

        async def handler(request: httpx.Request) -> httpx.Response:
            requests.append(request)
            if request.url.path.endswith("/getFile"):
                return httpx.Response(
                    200, json={"ok": True, "result": {"file_path": "photos/image.jpg"}}
                )
            if request.url.path.endswith("/photos/large.jpg"):
                return httpx.Response(200, headers={"content-length": str(3 * 1024 * 1024 + 1)})
            return httpx.Response(200, content=b"\xff\xd8\xfffixture")

        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
            api = TelegramBotApi("fixture-token", client=client)
            path = await api.get_file("fixture-file-id")
            content = await api.download_file(path)
            assert content == b"\xff\xd8\xfffixture"
            assert all(request.url.host == "api.telegram.org" for request in requests)
            assert requests[-1].url.path.endswith("/file/botfixture-token/photos/image.jpg")
            try:
                await api.download_file("../outside.jpg")
            except ValueError:
                pass
            else:
                raise AssertionError("Traversal image path was accepted")
            try:
                await api.download_file("photos/large.jpg")
            except TelegramApiError as failure:
                assert failure.definitive
            else:
                raise AssertionError("Oversized Telegram image was accepted")

    asyncio.run(scenario())


def test_telegram_document_download_enforces_four_mib_limit() -> None:
    import asyncio

    async def scenario() -> None:
        async def handler(_request: httpx.Request) -> httpx.Response:
            return httpx.Response(
                200,
                headers={"content-length": str(MAX_TELEGRAM_DOCUMENT_BYTES + 1)},
            )

        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
            api = TelegramBotApi("fixture-token", client=client)
            try:
                await api.download_file(
                    "documents/brief.txt", max_bytes=MAX_TELEGRAM_DOCUMENT_BYTES
                )
            except TelegramApiError as failure:
                assert failure.definitive
                assert "4 MiB" in str(failure)
            else:
                raise AssertionError("Oversized Telegram document was accepted")

    asyncio.run(scenario())


def test_service_cycle_routes_vision_capable_private_photo_to_shared_run(
    workspace_tmp_path: Path,
) -> None:
    import asyncio
    from types import SimpleNamespace

    runs = RunStore(workspace_tmp_path / "telegram-photo-cycle.sqlite3")
    store = TelegramStore(runs)
    pair_user(store)
    with runs.connection() as connection:
        now = utc_now()
        connection.execute(
            "INSERT INTO provider_profiles VALUES ('lm-studio','lm-studio','http://127.0.0.1:1234','fixture/vision',NULL,NULL,?,?)",
            (now, now),
        )
    update = {
        "update_id": 2,
        "message": {
            "photo": [{"file_id": "fixture-file", "width": 1, "height": 1}],
            "from": {"id": 123},
            "chat": {"id": 123, "type": "private"},
        },
    }

    class FixtureApi(FakeTelegramBotApi):
        async def get_updates(self, _offset):
            return [update]

        async def get_file(self, _file_id):
            return "photos/fixture.jpg"

        async def download_file(self, _path):
            return image_fixture("JPEG")

    class Credentials(MemoryCredentials):
        def __init__(self) -> None:
            super().__init__()
            self.values["telegram-bot"] = "fixture-token"

    submitted: list[str] = []
    service = TelegramService(
        runs,
        Credentials(),
        submitted.append,
        api_factory=FixtureApi,
        model_catalog=lambda: asyncio.sleep(
            0,
            result=[
                SimpleNamespace(id="fixture/vision", capabilities=SimpleNamespace(vision=True))
            ],
        ),
    )
    asyncio.run(service.cycle())
    with runs.connection() as connection:
        row = connection.execute(
            "SELECT run_id,state FROM telegram_updates WHERE account_id=? AND update_id=2",
            (IDENTITY.account_id,),
        ).fetchone()
    assert row["state"] == "queued"
    assert submitted == [row["run_id"]]
    assert (
        runs.image_data_url(str(row["run_id"]))
        == "data:image/jpeg;base64,"
        + __import__("base64").b64encode(image_fixture("JPEG")).decode()
    )


def test_service_cycle_routes_supported_document_for_paired_private_user(
    workspace_tmp_path: Path,
) -> None:
    import asyncio

    runs = RunStore(workspace_tmp_path / "telegram-document-cycle.sqlite3")
    store = TelegramStore(runs)
    pair_user(store)
    with runs.connection() as connection:
        now = utc_now()
        connection.execute(
            "INSERT INTO provider_profiles VALUES ('lm-studio','lm-studio','http://127.0.0.1:1234','fixture/model',NULL,NULL,?,?)",
            (now, now),
        )
    source = b"Telegram document marker: CEDAR-617"
    update = {
        "update_id": 2,
        "message": {
            "document": {
                "file_id": "fixture-document",
                "file_name": "brief.txt",
                "mime_type": "text/plain",
                "file_size": len(source),
            },
            "caption": "Find the marker.",
            "from": {"id": 123},
            "chat": {"id": 123, "type": "private"},
        },
    }
    unpaired_update = {
        "update_id": 3,
        "message": {
            "document": {
                "file_id": "unpaired-document",
                "file_name": "brief.txt",
                "mime_type": "text/plain",
                "file_size": len(source),
            },
            "caption": "Do not fetch this file.",
            "from": {"id": 555},
            "chat": {"id": 555, "type": "private"},
        },
    }

    class FixtureApi(FakeTelegramBotApi):
        def __init__(self, token):
            super().__init__(token)
            self.fetched: list[str] = []

        async def get_updates(self, _offset):
            return [update, unpaired_update]

        async def get_file(self, file_id):
            self.fetched.append(file_id)
            return "documents/brief.txt"

        async def download_file(self, _path, *, max_bytes):
            assert max_bytes == MAX_TELEGRAM_DOCUMENT_BYTES
            return source

    class Credentials(MemoryCredentials):
        def __init__(self) -> None:
            super().__init__()
            self.values["telegram-bot"] = "fixture-token"

    submitted: list[str] = []
    apis: list[FixtureApi] = []

    def api_factory(token):
        api = FixtureApi(token)
        apis.append(api)
        return api

    service = TelegramService(
        runs,
        Credentials(),
        submitted.append,
        api_factory=api_factory,
    )
    asyncio.run(service.cycle())
    with runs.connection() as connection:
        row = connection.execute(
            "SELECT run_id,state FROM telegram_updates WHERE account_id=? AND update_id=2",
            (IDENTITY.account_id,),
        ).fetchone()

    assert row["state"] == "queued"
    assert submitted == [row["run_id"]]
    assert runs.document_attachment(row["run_id"]) == (
        source,
        "text/plain",
        "brief.txt",
    )
    assert "CEDAR-617" in (runs.document_text(row["run_id"]) or "")
    assert apis[0].fetched == ["fixture-document"]
    with runs.connection() as connection:
        unpaired = connection.execute(
            "SELECT state FROM telegram_updates WHERE account_id=? AND update_id=3",
            (IDENTITY.account_id,),
        ).fetchone()
        assert unpaired["state"] == "ignored"


def test_service_transcribes_bounded_wav_once_for_paired_private_user(
    workspace_tmp_path: Path,
) -> None:
    import asyncio
    import wave
    from io import BytesIO

    runs = RunStore(workspace_tmp_path / "telegram-wav-cycle.sqlite3")
    store = TelegramStore(runs)
    pair_user(store)
    with runs.connection() as connection:
        now = utc_now()
        connection.execute(
            "INSERT INTO provider_profiles VALUES ('lm-studio','lm-studio','http://127.0.0.1:1234','fixture/model',NULL,NULL,?,?)",
            (now, now),
        )
    wav_output = BytesIO()
    with wave.open(wav_output, "wb") as audio:
        audio.setnchannels(1)
        audio.setsampwidth(2)
        audio.setframerate(16_000)
        audio.writeframes(b"\x01\x00" * 1600)
    source = wav_output.getvalue()
    update = {
        "update_id": 2,
        "message": {
            "document": {
                "file_id": "fixture-wav",
                "file_name": "voice.wav",
                "mime_type": "audio/wav",
                "file_size": len(source),
            },
            "from": {"id": 123},
            "chat": {"id": 123, "type": "private"},
        },
    }

    class FixtureApi(FakeTelegramBotApi):
        def __init__(self, token: str) -> None:
            super().__init__(token)
            self.fetched: list[str] = []

        async def get_updates(self, _offset):
            return [update, update]

        async def get_file(self, file_id):
            self.fetched.append(file_id)
            return "documents/voice.wav"

        async def download_file(self, _path, *, max_bytes):
            assert max_bytes == MAX_TELEGRAM_DOCUMENT_BYTES
            return source

    class Credentials(MemoryCredentials):
        def __init__(self) -> None:
            super().__init__()
            self.values["telegram-bot"] = "fixture-token"

    transcribed: list[bytes] = []

    async def transcriber(audio: bytes) -> str:
        transcribed.append(audio)
        return "The meeting starts at noon."

    api = FixtureApi("fixture-token")
    submitted: list[str] = []
    service = TelegramService(
        runs,
        Credentials(),
        submitted.append,
        api_factory=lambda _token: api,
        audio_transcriber=transcriber,
    )
    asyncio.run(service.cycle())
    with runs.connection() as connection:
        row = connection.execute(
            "SELECT run_id,state FROM telegram_updates WHERE account_id=? AND update_id=2",
            (IDENTITY.account_id,),
        ).fetchone()

    assert row["state"] == "queued"
    assert submitted == [row["run_id"]]
    assert api.fetched == ["fixture-wav"]
    assert transcribed == [source]
    assert runs.document_attachment(row["run_id"]) == (source, "audio/wav", "voice.wav")
    assert runs.document_text(row["run_id"]) == "The meeting starts at noon."


def test_service_transcribes_bounded_ogg_voice_note_once_for_paired_private_user(
    workspace_tmp_path: Path,
) -> None:
    import asyncio
    from io import BytesIO

    import numpy as np
    import soundfile as sf

    runs = RunStore(workspace_tmp_path / "telegram-ogg-voice-cycle.sqlite3")
    store = TelegramStore(runs)
    pair_user(store)
    with runs.connection() as connection:
        now = utc_now()
        connection.execute(
            "INSERT INTO provider_profiles VALUES ('lm-studio','lm-studio','http://127.0.0.1:1234','fixture/model',NULL,NULL,?,?)",
            (now, now),
        )
    encoded = BytesIO()
    sf.write(
        encoded,
        np.zeros((48_000, 1), dtype="int16"),
        48_000,
        format="OGG",
        subtype="OPUS",
    )
    source = encoded.getvalue()
    update = {
        "update_id": 4,
        "message": {
            "voice": {
                "file_id": "fixture-voice",
                "mime_type": "audio/ogg",
                "file_size": len(source),
                "duration": 1,
            },
            "from": {"id": 123},
            "chat": {"id": 123, "type": "private"},
        },
    }

    class FixtureApi(FakeTelegramBotApi):
        def __init__(self, token: str) -> None:
            super().__init__(token)
            self.fetched: list[str] = []

        async def get_updates(self, _offset):
            return [update, update]

        async def get_file(self, file_id):
            self.fetched.append(file_id)
            return "voice/fixture.ogg"

        async def download_file(self, _path, *, max_bytes):
            assert max_bytes == MAX_TELEGRAM_DOCUMENT_BYTES
            return source

    class Credentials(MemoryCredentials):
        def __init__(self) -> None:
            super().__init__()
            self.values["telegram-bot"] = "fixture-token"

    transcribed: list[bytes] = []

    async def transcriber(audio: bytes) -> str:
        transcribed.append(audio)
        return "Voice note transcript."

    api = FixtureApi("fixture-token")
    submitted: list[str] = []
    service = TelegramService(
        runs,
        Credentials(),
        submitted.append,
        api_factory=lambda _token: api,
        ogg_transcriber=transcriber,
    )
    asyncio.run(service.cycle())
    with runs.connection() as connection:
        row = connection.execute(
            "SELECT run_id,state FROM telegram_updates WHERE account_id=? AND update_id=4",
            (IDENTITY.account_id,),
        ).fetchone()

    assert row["state"] == "queued"
    assert submitted == [row["run_id"]]
    assert api.fetched == ["fixture-voice"]
    assert transcribed == [source]
    assert runs.document_attachment(row["run_id"]) == (source, "audio/ogg", "voice-note.ogg")
    assert runs.document_text(row["run_id"]) == "Voice note transcript."


@pytest.mark.parametrize("telegram_mime_type", ["audio/mpeg", "audio/mp3"])
def test_service_transcribes_bounded_mp3_audio_file_once_for_paired_private_user(
    workspace_tmp_path: Path, telegram_mime_type: str
) -> None:
    import asyncio

    runs = RunStore(workspace_tmp_path / "telegram-mp3-cycle.sqlite3")
    store = TelegramStore(runs)
    pair_user(store)
    with runs.connection() as connection:
        now = utc_now()
        connection.execute(
            "INSERT INTO provider_profiles VALUES ('lm-studio','lm-studio','http://127.0.0.1:1234','fixture/model',NULL,NULL,?,?)",
            (now, now),
        )
    source = b"ID3\x04\x00\x00fixture-mp3-data"
    update = {
        "update_id": 5,
        "message": {
            "audio": {
                "file_id": "fixture-mp3",
                "file_name": "briefing.mp3",
                "mime_type": telegram_mime_type,
                "file_size": len(source),
                "duration": 1,
            },
            "from": {"id": 123},
            "chat": {"id": 123, "type": "private"},
        },
    }

    class FixtureApi(FakeTelegramBotApi):
        def __init__(self, token: str) -> None:
            super().__init__(token)
            self.fetched: list[str] = []

        async def get_updates(self, _offset):
            return [update, update]

        async def get_file(self, file_id):
            self.fetched.append(file_id)
            return "audio/fixture.mp3"

        async def download_file(self, _path, *, max_bytes):
            assert max_bytes == MAX_TELEGRAM_DOCUMENT_BYTES
            return source

    class Credentials(MemoryCredentials):
        def __init__(self) -> None:
            super().__init__()
            self.values["telegram-bot"] = "fixture-token"

    transcribed: list[bytes] = []

    async def transcriber(audio: bytes) -> str:
        transcribed.append(audio)
        return "Briefing transcript."

    api = FixtureApi("fixture-token")
    submitted: list[str] = []
    service = TelegramService(
        runs,
        Credentials(),
        submitted.append,
        api_factory=lambda _token: api,
        mp3_transcriber=transcriber,
    )
    asyncio.run(service.cycle())
    with runs.connection() as connection:
        row = connection.execute(
            "SELECT run_id,state FROM telegram_updates WHERE account_id=? AND update_id=5",
            (IDENTITY.account_id,),
        ).fetchone()

    assert row["state"] == "queued"
    assert submitted == [row["run_id"]]
    assert api.fetched == ["fixture-mp3"]
    assert transcribed == [source]
    assert runs.document_attachment(row["run_id"]) == (source, "audio/mpeg", "briefing.mp3")
    assert runs.document_text(row["run_id"]) == "Briefing transcript."


def test_telegram_rate_limit_above_policy_bound_is_not_retryable() -> None:
    async def scenario() -> None:
        async def handler(_request: httpx.Request) -> httpx.Response:
            return httpx.Response(
                429,
                json={
                    "ok": False,
                    "error_code": 429,
                    "parameters": {"retry_after": 301},
                },
            )

        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
            api = TelegramBotApi("fixture-token", client=client)
            try:
                await api.send_message("123", "Scheduled result")
            except TelegramApiError as failure:
                assert failure.definitive
                assert failure.retry_after_seconds is None
            else:
                raise AssertionError("Telegram rate limit was accepted as a successful send")

    import asyncio

    asyncio.run(scenario())


def test_failed_scheduled_run_sends_generic_notice(workspace_tmp_path: Path) -> None:
    runs = RunStore(workspace_tmp_path / "scheduled-delivery-failed.sqlite3")
    store, _schedule_id = queued_scheduled_delivery(runs)
    with runs.connection() as connection:
        run_id = connection.execute("SELECT run_id FROM schedule_executions").fetchone()[0]
        connection.execute("UPDATE runs SET state='failed' WHERE id=?", (run_id,))
    delivery = store.claim_schedule_delivery(IDENTITY.account_id)
    assert delivery is not None
    assert delivery["text"] == (
        "X.A.A. could not complete this scheduled objective. "
        "Open the desktop app to review the saved run status."
    )
    store.finish_schedule_delivery(delivery["execution_id"], state="sent", message_id=73)


def test_schedule_uses_separate_failure_notification_destination(workspace_tmp_path: Path) -> None:
    runs = RunStore(workspace_tmp_path / "scheduled-distinct-destinations.sqlite3")
    store = TelegramStore(runs)
    pair_user(store, 123)
    second_code = PAIR_CODE + "_second"
    store.create_pairing(second_code)
    assert (
        store.process_update(
            IDENTITY, private_update(2, 456, f"/pair {second_code}"), model="fixture/model"
        )["state"]
        == "paired"
    )
    from xaa.scheduler.service import ScheduleService
    from xaa.storage.schedules import ScheduleStore

    now = datetime.now(UTC)
    schedule = ScheduleStore(runs).create(
        objective="Distinct notification test",
        acceptance_criteria=[],
        workspace=None,
        model="fixture/model",
        start_at=now.replace(second=0, microsecond=0, tzinfo=None),
        frequency="once",
        timezone="UTC",
        missed_run_policy="skip",
        max_iterations=4,
        max_seconds=60,
        delivery_destination="telegram:42:123",
        failure_notification_destination="telegram:42:456",
    )
    run_id = ScheduleService(runs, lambda _run_id: None).tick(now)[0]
    with runs.connection() as connection:
        connection.execute("UPDATE runs SET state='failed' WHERE id=?", (run_id,))
    assert store.linked_users(IDENTITY.account_id) == ["123", "456"]
    delivery = store.claim_schedule_delivery(IDENTITY.account_id)
    assert delivery is not None
    assert delivery["chat_id"] == "456"
    assert "could not complete" in delivery["text"]
    assert schedule["failure_notification_destination"] == "telegram:42:456"
    saved = ScheduleStore(runs).get(schedule["id"])
    assert saved is not None
    assert saved["executions"][0]["delivery_destination"] == "telegram:42:456"


def test_schedule_keeps_result_on_result_destination_when_failure_is_separate(
    workspace_tmp_path: Path,
) -> None:
    runs = RunStore(workspace_tmp_path / "scheduled-result-and-failure-destinations.sqlite3")
    store = TelegramStore(runs)
    pair_user(store, 123)
    second_code = PAIR_CODE + "_result"
    store.create_pairing(second_code)
    assert (
        store.process_update(
            IDENTITY, private_update(2, 456, f"/pair {second_code}"), model="fixture/model"
        )["state"]
        == "paired"
    )
    from xaa.scheduler.service import ScheduleService
    from xaa.storage.schedules import ScheduleStore

    now = datetime.now(UTC)
    ScheduleStore(runs).create(
        objective="Result destination test",
        acceptance_criteria=[],
        workspace=None,
        model="fixture/model",
        start_at=now.replace(second=0, microsecond=0, tzinfo=None),
        frequency="once",
        timezone="UTC",
        missed_run_policy="skip",
        max_iterations=4,
        max_seconds=60,
        delivery_destination="telegram:42:123",
        failure_notification_destination="telegram:42:456",
    )
    run_id = ScheduleService(runs, lambda _run_id: None).tick(now)[0]
    with runs.connection() as connection:
        connection.execute("UPDATE runs SET state='completed' WHERE id=?", (run_id,))
        RunStore.record_event(
            connection,
            run_id,
            "model.message",
            {"message": {"role": "assistant", "content": "Scheduled result."}},
        )
    delivery = store.claim_schedule_delivery(IDENTITY.account_id)
    assert delivery is not None
    assert delivery["chat_id"] == "123"
    assert delivery["text"] == "Scheduled result."
    saved = ScheduleStore(runs).list()[0]
    assert saved["executions"][0]["delivery_destination"] == "telegram:42:123"


def test_failure_only_schedule_skips_success_delivery(workspace_tmp_path: Path) -> None:
    runs = RunStore(workspace_tmp_path / "scheduled-failure-only.sqlite3")
    store = TelegramStore(runs)
    second_code = PAIR_CODE + "_only"
    store.create_pairing(second_code)
    assert (
        store.process_update(
            IDENTITY, private_update(2, 456, f"/pair {second_code}"), model="fixture/model"
        )["state"]
        == "paired"
    )
    from xaa.scheduler.service import ScheduleService
    from xaa.storage.schedules import ScheduleStore

    now = datetime.now(UTC)
    ScheduleStore(runs).create(
        objective="Failure-only notification test",
        acceptance_criteria=[],
        workspace=None,
        model="fixture/model",
        start_at=now.replace(second=0, microsecond=0, tzinfo=None),
        frequency="once",
        timezone="UTC",
        missed_run_policy="skip",
        max_iterations=4,
        max_seconds=60,
        failure_notification_destination="telegram:42:456",
    )
    run_id = ScheduleService(runs, lambda _run_id: None).tick(now)[0]
    with runs.connection() as connection:
        connection.execute("UPDATE runs SET state='completed' WHERE id=?", (run_id,))
        RunStore.record_event(
            connection,
            run_id,
            "model.message",
            {"message": {"role": "assistant", "content": "All done."}},
        )
    assert store.claim_schedule_delivery(IDENTITY.account_id) is None
    with runs.connection() as connection:
        assert (
            connection.execute(
                "SELECT delivery_evidence FROM schedule_executions WHERE run_id=?", (run_id,)
            ).fetchone()[0]
            == "not_required"
        )


def test_old_poll_cursor_resets_before_telegram_randomizes_update_ids(
    workspace_tmp_path: Path,
) -> None:
    runs = RunStore(workspace_tmp_path / "telegram-offset.sqlite3")
    with runs.connection() as connection:
        connection.execute(
            "INSERT INTO telegram_offsets VALUES (?,?,?)",
            (IDENTITY.account_id, 500, (datetime.now(UTC) - timedelta(days=7)).isoformat()),
        )
    assert TelegramStore(runs).current_offset(IDENTITY.account_id) is None
    with runs.connection() as connection:
        assert connection.execute("SELECT count(*) FROM telegram_offsets").fetchone()[0] == 0


def test_terminal_run_sends_a_generic_failure_notice_to_the_paired_chat(
    workspace_tmp_path: Path,
) -> None:
    runs = RunStore(workspace_tmp_path / "telegram-failure.sqlite3")
    channel = TelegramStore(runs)
    pair_user(channel)
    queued = channel.process_update(
        IDENTITY, private_update(2, 123, "Analyze this"), model="fixture/model"
    )
    with runs.connection() as connection:
        connection.execute("UPDATE runs SET state='failed' WHERE id=?", (queued["run_id"],))
    delivery = channel.claim_delivery(IDENTITY.account_id)
    assert delivery is not None
    assert "could not complete" in delivery["text"]
    assert channel.claim_delivery(IDENTITY.account_id) is None


def test_telegram_api_uses_https_and_sanitizes_errors() -> None:
    token = "123456:super-secret-token"
    paths: list[str] = []

    async def handler(request: httpx.Request) -> httpx.Response:
        paths.append(str(request.url))
        return httpx.Response(200, json={"ok": False, "description": "invalid token"})

    async def scenario() -> None:
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
            api = TelegramBotApi(token, client=client)
            try:
                await api.get_me()
            except TelegramApiError as failure:
                assert token not in str(failure)
            else:
                raise AssertionError("Invalid token response was accepted")

    import asyncio

    asyncio.run(scenario())
    assert paths[0].startswith("https://api.telegram.org/bot")
    assert token in paths[0]  # Telegram Bot API authenticates in its HTTPS URL path.


def test_telegram_api_response_is_bounded_and_owned_client_ignores_proxy_environment() -> None:
    async def scenario() -> None:
        api = TelegramBotApi(TOKEN)
        try:
            assert api.client._trust_env is False
        finally:
            await api.close()

        async def handler(_request: httpx.Request) -> httpx.Response:
            return httpx.Response(200, content=b" " * (MAX_TELEGRAM_RESPONSE_BYTES + 1))

        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
            api = TelegramBotApi(TOKEN, client=client)
            try:
                await api.get_me()
            except TelegramApiError as failure:
                assert not failure.definitive
                assert "2 MiB" in str(failure)
                assert TOKEN not in str(failure)
            else:
                raise AssertionError("Oversized Telegram response was accepted")

    import asyncio

    asyncio.run(scenario())


def test_telegram_service_routes_paired_input_through_coordinator_and_delivers_once(
    workspace_tmp_path: Path,
) -> None:
    runs = RunStore(workspace_tmp_path / "telegram-service.sqlite3")
    create_app(QuietProvider(), SecretStr(TOKEN), store=runs)
    with runs.connection() as connection:
        connection.execute(
            "UPDATE provider_profiles SET selected_model='fixture/model' WHERE id='lm-studio'"
        )
    store = TelegramStore(runs)
    store.create_pairing(PAIR_CODE)
    credentials = MemoryCredentials()
    credentials.set("fixture-token", "telegram-bot")
    updates = [
        private_update(10, 123, f"/pair {PAIR_CODE}"),
        private_update(11, 123, "Summarize the project"),
    ]
    sent: list[tuple[str, str]] = []
    submitted: list[str] = []

    class FakeChannelApi:
        async def __aenter__(self):
            return self

        async def __aexit__(self, *_):
            return None

        async def get_me(self) -> TelegramIdentity:
            return IDENTITY

        async def get_updates(self, offset: int | None) -> list[dict]:
            batch, updates[:] = list(updates), []
            return batch

        async def send_message(
            self, chat_id: str, text: str, *, message_thread_id: int | None = None
        ) -> int:
            del message_thread_id
            sent.append((chat_id, text))
            return 91

    service = TelegramService(
        runs,
        credentials,
        submitted.append,
        api_factory=lambda _: FakeChannelApi(),
    )

    import asyncio

    async def scenario() -> None:
        await service.cycle()
        assert len(submitted) == 1
        with runs.connection() as connection:
            run_id = submitted[0]
            connection.execute(
                "UPDATE runs SET state='completed',updated_at=? WHERE id=?",
                (utc_now(), run_id),
            )
            RunStore.record_event(
                connection,
                run_id,
                "model.message",
                {"message": {"role": "assistant", "content": "Project summary."}},
            )
        await service.cycle()
        await service.cycle()

        from xaa.storage.schedules import ScheduleStore

        current = datetime.now(UTC)
        schedule = ScheduleStore(runs).create(
            objective="Scheduled report",
            acceptance_criteria=[],
            workspace=None,
            model="fixture/model",
            start_at=current.replace(second=0, microsecond=0, tzinfo=None),
            frequency="once",
            timezone="UTC",
            missed_run_policy="skip",
            max_iterations=4,
            max_seconds=60,
            delivery_destination="telegram:42:123",
        )
        from xaa.scheduler.service import ScheduleService

        scheduled_runs = ScheduleService(runs, submitted.append).tick(current)
        assert len(scheduled_runs) == 1
        queued_schedule = ScheduleStore(runs).get(schedule["id"])
        assert queued_schedule["executions"][0]["delivery_evidence"] == "pending"
        scheduled_run = scheduled_runs[0]
        with runs.connection() as connection:
            connection.execute(
                "UPDATE runs SET state='completed',updated_at=? WHERE id=?",
                (utc_now(), scheduled_run),
            )
            RunStore.record_event(
                connection,
                scheduled_run,
                "model.message",
                {"message": {"role": "assistant", "content": "Scheduled report complete."}},
            )
        await service.cycle()
        saved_schedule = ScheduleStore(runs).get(schedule["id"])
        assert saved_schedule["executions"][0]["delivery_evidence"] == "sent"

    asyncio.run(scenario())
    assert sent == [("123", "Project summary."), ("123", "Scheduled report complete.")]
    assert store.profile(IDENTITY.account_id)["deliveries"] == {"sent": 1}
    with runs.connection() as connection:
        assert connection.execute("SELECT count(*) FROM runs").fetchone()[0] == 2
        assistant_messages = connection.execute(
            "SELECT role,content FROM messages WHERE role='assistant'"
        ).fetchall()
    assert [tuple(row) for row in assistant_messages] == [("assistant", "Project summary.")]


def test_telegram_credential_and_pairing_api_never_returns_saved_token(
    workspace_tmp_path: Path, monkeypatch
) -> None:
    import xaa.api.app as app_module

    credentials = MemoryCredentials()
    monkeypatch.setattr(app_module, "TelegramBotApi", FakeTelegramBotApi)
    runs = RunStore(workspace_tmp_path / "telegram-api.sqlite3")
    telegram_store = TelegramStore(runs)
    app = create_app(
        QuietProvider(),
        SecretStr(TOKEN),
        store=runs,
        credential_store=credentials,
    )
    client = TestClient(app)
    assert client.get("/channels/telegram").status_code == 401
    saved = client.put(
        "/channels/telegram/credential",
        headers=HEADERS,
        json={"token": "telegram-secret-value"},
    )
    assert saved.status_code == 200
    assert saved.json()["bot_username"] == "xaa_test_bot"
    assert saved.json()["allowed_group_ids"] == []
    assert "telegram-secret-value" not in saved.text
    assert credentials.get("telegram-bot") == "telegram-secret-value"
    configured_groups = client.put(
        "/channels/telegram/groups",
        headers=HEADERS,
        json={"allowed_group_ids": ["-1001234567890"]},
    )
    assert configured_groups.status_code == 200
    assert configured_groups.json()["allowed_group_ids"] == ["-1001234567890"]
    invalid_groups = client.put(
        "/channels/telegram/groups",
        headers=HEADERS,
        json={"allowed_group_ids": ["public-name"]},
    )
    assert invalid_groups.status_code == 422
    assert client.get("/api/cron/delivery-targets", headers=HEADERS).json()["targets"] == [
        {
            "id": "local",
            "name": "Local (save only)",
            "home_target_set": True,
            "home_env_var": None,
        }
    ]
    pairing = client.post("/channels/telegram/pairing", headers=HEADERS)
    assert pairing.status_code == 201
    assert pairing.json()["code"]
    telegram_store.process_update(
        IDENTITY,
        private_update(10, 456, f"/pair {pairing.json()['code']}"),
        model="fixture/model",
    )
    assert client.get("/channels/telegram", headers=HEADERS).json()["linked_users"] == 1
    assert client.get("/channels/telegram/linked-users", headers=HEADERS).json() == {
        "bot_account_id": "42",
        "users": [{"user_id": "456"}],
    }
    telegram_targets = client.get("/api/cron/delivery-targets", headers=HEADERS)
    assert telegram_targets.status_code == 200
    assert [target["id"] for target in telegram_targets.json()["targets"]] == [
        "local",
        "telegram:456",
    ]
    assert "telegram-secret-value" not in telegram_targets.text
    uncertain = telegram_store.process_update(
        IDENTITY, private_update(12, 456, "uncertain reply"), model="fixture/model"
    )
    with runs.connection() as connection:
        connection.execute(
            "UPDATE telegram_updates SET delivery_state='unknown' WHERE account_id=? AND update_id=12",
            (IDENTITY.account_id,),
        )
    status = client.get("/channels/telegram", headers=HEADERS).json()
    assert status["unknown_deliveries"][0]["update_id"] == 12
    assert status["unknown_deliveries"][0]["run_id"] == uncertain["run_id"]
    rejected = client.post(
        "/channels/telegram/deliveries/12/reconcile",
        headers=HEADERS,
        json={"resolution": "retry", "confirmed_destination_checked": False},
    )
    assert rejected.status_code == 422
    reconciled = client.post(
        "/channels/telegram/deliveries/12/reconcile",
        headers=HEADERS,
        json={"resolution": "delivered", "confirmed_destination_checked": True},
    )
    assert reconciled.status_code == 200
    assert reconciled.json()["unknown_deliveries"] == []
    assert reconciled.json()["deliveries"]["sent"] == 1
    assert (
        client.post(
            "/channels/telegram/deliveries/12/reconcile",
            headers=HEADERS,
            json={"resolution": "retry", "confirmed_destination_checked": True},
        ).status_code
        == 409
    )
    from xaa.scheduler.service import ScheduleService
    from xaa.storage.schedules import ScheduleStore

    current = datetime.now(UTC)
    schedule = ScheduleStore(runs).create(
        objective="Scheduled status",
        acceptance_criteria=[],
        workspace=None,
        model="fixture/model",
        start_at=current.replace(second=0, microsecond=0, tzinfo=None),
        frequency="once",
        timezone="UTC",
        missed_run_policy="skip",
        max_iterations=4,
        max_seconds=60,
        delivery_destination="telegram:42:456",
    )
    scheduled_run = ScheduleService(runs, lambda _run_id: None).tick(current)[0]
    with runs.connection() as connection:
        connection.execute(
            "UPDATE runs SET state='completed',updated_at=? WHERE id=?",
            (utc_now(), scheduled_run),
        )
        RunStore.record_event(
            connection,
            scheduled_run,
            "model.message",
            {"message": {"role": "assistant", "content": "Scheduled result."}},
        )
    schedule_execution = ScheduleStore(runs).get(schedule["id"])["executions"][0]["id"]
    scheduled_delivery = telegram_store.claim_schedule_delivery(IDENTITY.account_id)
    assert scheduled_delivery is not None
    telegram_store.finish_schedule_delivery(scheduled_delivery["execution_id"], state="unknown")
    schedule_response = client.post(
        f"/schedules/{schedule['id']}/executions/{schedule_execution}/delivery/reconcile",
        headers=HEADERS,
        json={"resolution": "delivered", "confirmed_destination_checked": True},
    )
    assert schedule_response.status_code == 200
    assert schedule_response.json()["executions"][0]["delivery_evidence"] == "sent"
    with runs.connection() as connection:
        connection.execute(
            "UPDATE schedule_deliveries SET state='unknown' WHERE execution_id=?",
            (scheduled_delivery["execution_id"],),
        )
        connection.execute(
            "UPDATE schedule_executions SET delivery_evidence='unknown' WHERE id=?",
            (scheduled_delivery["execution_id"],),
        )
    schedule_retry = client.post(
        f"/schedules/{schedule['id']}/executions/{schedule_execution}/delivery/reconcile",
        headers=HEADERS,
        json={"resolution": "retry", "confirmed_destination_checked": True},
    )
    assert schedule_retry.status_code == 200
    retried_execution = next(
        item for item in schedule_retry.json()["executions"] if item["id"] == schedule_execution
    )
    assert retried_execution["delivery_evidence"] == "pending"
    revoked = client.delete("/channels/telegram/links", headers=HEADERS)
    assert revoked.json() == {"revoked_users": 1, "linked_users": 0}
    assert (
        telegram_store.process_update(
            IDENTITY, private_update(11, 456, "new request"), model="fixture/model"
        )["state"]
        == "ignored"
    )
    cleared = client.delete("/channels/telegram/credential", headers=HEADERS)
    assert cleared.json()["configured"] is False
    assert credentials.get("telegram-bot") is None
