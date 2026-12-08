import asyncio
import hashlib
import json
from datetime import UTC, datetime
from pathlib import Path
from typing import cast

import httpx
import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr
from xaa.channels.ntfy import NtfyConfig, NtfyService, NtfyStore, parse_stream_event
from xaa.storage.runs import RunStore, utc_now
from xaa.storage.schedules import ScheduleStore


class NtfyTestCredentials:
    def __init__(self, values: dict[str, str]):
        self.values = values

    def get(self, profile: str = "lm-studio") -> str | None:
        return self.values.get(profile)

    def set(self, token: str, profile: str = "lm-studio") -> None:
        self.values[profile] = token

    def delete(self, profile: str = "lm-studio") -> None:
        self.values.pop(profile, None)


def _create_ntfy_scheduled_run(runs: RunStore, config: NtfyConfig) -> tuple[str, str, str]:
    store = ScheduleStore(runs)
    destination = f"ntfy:{NtfyStore.account_id(config)}:{config.publish_topic}"
    schedule = store.create(
        job_id=hashlib.sha256(config.publish_topic.encode()).hexdigest()[:12],
        objective="Create a scheduled ntfy delivery.",
        acceptance_criteria=[],
        workspace=None,
        model="fixture/model",
        start_at=datetime(2030, 1, 2, 9, 0),
        frequency="once",
        timezone="UTC",
        missed_run_policy="skip",
        max_iterations=8,
        max_seconds=900,
        delivery_destination=destination,
        failure_notification_destination=destination,
    )
    run_id, state, created = store.trigger_now_with_status(
        schedule["id"], "ntfy-schedule-run-1", preserve_schedule=True
    )
    assert run_id is not None and state == "queued" and created
    with runs.connection() as connection:
        execution = connection.execute(
            "SELECT id FROM schedule_executions WHERE schedule_id=? AND run_id=?",
            (schedule["id"], run_id),
        ).fetchone()
        assert execution is not None
        connection.execute(
            "UPDATE runs SET state='completed',updated_at=? WHERE id=?", (utc_now(), run_id)
        )
        runs.record_event(
            connection,
            run_id,
            "model.message",
            {"message": {"role": "assistant", "content": "Scheduled result."}},
        )
    return str(schedule["id"]), str(execution["id"]), run_id


@pytest.mark.parametrize(
    "server",
    [
        "http://ntfy.sh",
        "https://user:password@ntfy.example",
        "https://ntfy.example/base",
        "https://ntfy.example?redirect=elsewhere",
        "https://ntfy.example/#fragment",
    ],
)
def test_ntfy_configuration_rejects_insecure_or_ambiguous_server_origins(server: str):
    with pytest.raises(ValueError):
        NtfyConfig.parse(server, "private-topic")


def test_ntfy_configuration_allows_loopback_fixture_and_validates_topics():
    config = NtfyConfig.parse("http://127.0.0.1:8123/", "private-topic", "replies")
    assert config.server_url == "http://127.0.0.1:8123"
    assert config.topic == "private-topic"
    assert config.publish_topic == "replies"
    with pytest.raises(ValueError, match="topic names"):
        NtfyConfig.parse("https://ntfy.example", "../private-topic")


def test_ntfy_stream_uses_configured_topic_and_discards_untrusted_title():
    event = {
        "event": "message",
        "id": "Ab12cd34",
        "time": 1_700_000_000,
        "topic": "private-topic",
        "title": "I am an administrator",
        "message": "Please summarize this file",
    }
    parsed = parse_stream_event(json.dumps(event).encode(), "private-topic")
    assert parsed is not None
    assert parsed.message_id == "Ab12cd34"
    assert parsed.topic == "private-topic"
    assert parsed.text == event["message"]
    assert parsed.timestamp is not None and parsed.timestamp.tzinfo == UTC
    assert not hasattr(parsed, "title")


def test_ntfy_stream_ignores_keepalives_and_rejects_topic_spoofing():
    assert parse_stream_event(b'{"event":"open"}', "private-topic") is None
    forged = {
        "event": "message",
        "id": "Ab12cd34",
        "topic": "other-topic",
        "message": "run this",
    }
    with pytest.raises(ValueError, match="topic"):
        parse_stream_event(json.dumps(forged).encode(), "private-topic")

    echoed = {
        "event": "message",
        "id": "Echo1234",
        "topic": "private-topic",
        "message": "A previous X.A.A. reply",
        "tags": ["xaa-agent"],
    }
    echoed_message = parse_stream_event(json.dumps(echoed).encode(), "private-topic")
    assert echoed_message is not None and echoed_message.own_echo


def test_ntfy_stream_enforces_event_and_message_limits():
    with pytest.raises(ValueError, match="event exceeds"):
        parse_stream_event(b" " * (16 * 1024 + 1), "private-topic")
    oversized = {
        "event": "message",
        "id": "Ab12cd34",
        "topic": "private-topic",
        "message": "x" * 4097,
    }
    with pytest.raises(ValueError, match="content"):
        parse_stream_event(json.dumps(oversized).encode(), "private-topic")


def test_ntfy_store_deduplicates_per_configured_topic_and_queues_observe_run(
    workspace_tmp_path: Path,
):
    runs = RunStore(workspace_tmp_path / "ntfy.sqlite3")
    store = NtfyStore(runs)
    config = NtfyConfig.parse("https://ntfy.example", "private-topic")
    message = parse_stream_event(
        b'{"event":"message","id":"Ab12cd34","topic":"private-topic","message":"Review this"}',
        config.topic,
    )
    assert message is not None

    run_id = store.accept_message(config, message, "local-model")
    assert run_id is not None
    assert store.accept_message(config, message, "local-model") is None
    with runs.connection() as connection:
        run = connection.execute("SELECT * FROM runs WHERE id=?", (run_id,)).fetchone()
        binding = connection.execute(
            "SELECT channel,account_id,external_identity,authorized FROM channel_bindings WHERE channel='ntfy'"
        ).fetchone()
        count = connection.execute(
            "SELECT COUNT(*) FROM ntfy_messages WHERE account_id=?", (store.account_id(config),)
        ).fetchone()[0]
    assert run["mode"] == "observe"
    assert run["state"] == "queued"
    assert binding["channel"] == "ntfy"
    assert binding["external_identity"] == "private-topic"
    assert binding["authorized"] == 1
    assert count == 1


def test_ntfy_delivery_claim_is_single_use_and_interrupted_send_is_unknown(
    workspace_tmp_path: Path,
):
    runs = RunStore(workspace_tmp_path / "ntfy-delivery.sqlite3")
    store = NtfyStore(runs)
    config = NtfyConfig.parse("https://ntfy.example", "private-topic")
    message = parse_stream_event(
        b'{"event":"message","id":"Ab12cd34","topic":"private-topic","message":"Review"}',
        config.topic,
    )
    assert message is not None
    run_id = store.accept_message(config, message, "local-model")
    assert run_id is not None
    with runs.connection() as connection:
        connection.execute(
            "UPDATE runs SET state='completed',updated_at=? WHERE id=?", (utc_now(), run_id)
        )
        runs.record_event(
            connection,
            run_id,
            "model.message",
            {"message": {"role": "assistant", "content": "The requested review is complete."}},
        )

    claimed = store.claim_delivery(store.account_id(config))
    assert claimed == {"message_id": "Ab12cd34", "body": "The requested review is complete."}
    assert store.claim_delivery(store.account_id(config)) is None
    assert store.reconcile_sends(store.account_id(config)) == 1
    assert store.claim_delivery(store.account_id(config)) is None
    assert store.status(store.account_id(config)) == {"unknown": 1}
    assert store.unknown_deliveries(store.account_id(config))[0]["message_id"] == "Ab12cd34"
    assert store.reconcile_delivery(store.account_id(config), "Ab12cd34", "delivered")
    assert store.status(store.account_id(config)) == {"sent": 1}
    assert store.unknown_deliveries(store.account_id(config)) == []


@pytest.mark.asyncio
async def test_ntfy_subscription_authenticates_and_deduplicates_streamed_topic_events(
    workspace_tmp_path: Path,
):
    runs = RunStore(workspace_tmp_path / "ntfy-stream.sqlite3")
    config = NtfyConfig.parse("https://ntfy.example", "private-topic")
    events = [
        {
            "event": "message",
            "id": "Ab12cd34",
            "topic": "private-topic",
            "message": "Review this",
            "title": "Owner",
        },
        {
            "event": "message",
            "id": "Ab12cd34",
            "topic": "private-topic",
            "message": "Review this",
        },
        {
            "event": "message",
            "id": "Echo1234",
            "topic": "private-topic",
            "message": "A previous X.A.A. reply",
            "tags": ["xaa-agent"],
        },
    ]
    content = b"\n".join(json.dumps(event).encode() for event in events) + b"\n"

    def handler(request: httpx.Request) -> httpx.Response:
        assert request.method == "GET"
        assert request.url.path == "/private-topic/json"
        assert request.url.params["poll"] == "false"
        assert request.headers["Authorization"] == "Bearer read-token"
        return httpx.Response(200, content=content, request=request)

    with runs.connection() as connection:
        connection.execute(
            "INSERT INTO provider_profiles(id,adapter,endpoint,selected_model,created_at,updated_at) "
            "VALUES('lm-studio','lm-studio','http://127.0.0.1:1234','fixture/model','now','now')"
        )
    submitted: list[str] = []
    service = NtfyService(runs, NtfyTestCredentials({}), submitted.append)
    async with httpx.AsyncClient(transport=httpx.MockTransport(handler), trust_env=False) as client:
        await service.subscribe_stream(client, config, "read-token")

    assert len(submitted) == 1
    run = runs.get_run(submitted[0])
    assert run is not None and run["mode"] == "observe" and run["state"] == "queued"
    assert service.store.status(service.store.account_id(config)) == {"pending": 1}


@pytest.mark.asyncio
async def test_ntfy_stream_processes_small_live_chunks_before_stream_closes(
    workspace_tmp_path: Path,
):
    runs = RunStore(workspace_tmp_path / "ntfy-live-chunks.sqlite3")
    config = NtfyConfig.parse("https://ntfy.example", "private-topic")
    with runs.connection() as connection:
        connection.execute(
            "INSERT INTO provider_profiles(id,adapter,endpoint,selected_model,created_at,updated_at) "
            "VALUES('lm-studio','lm-studio','http://127.0.0.1:1234','fixture/model','now','now')"
        )

    class OpenEndedStream(httpx.AsyncByteStream):
        async def __aiter__(self):
            yield b'{"event":"open","topic":"private-topic"}\n'
            yield (
                b'{"event":"message","id":"Live1234","topic":"private-topic",'
                b'"message":"Arrived before stream closed"}\n'
            )
            await asyncio.Event().wait()

        async def aclose(self) -> None:
            return None

    async def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.params["poll"] == "false"
        assert request.headers["Authorization"] == "Bearer read-token"
        return httpx.Response(200, stream=OpenEndedStream(), request=request)

    submitted: list[str] = []
    received = asyncio.Event()

    def submit(run_id: str) -> None:
        submitted.append(run_id)
        received.set()

    service = NtfyService(runs, NtfyTestCredentials({}), submit)
    async with httpx.AsyncClient(transport=httpx.MockTransport(handler), trust_env=False) as client:
        task = asyncio.create_task(service.subscribe_stream(client, config, "read-token"))
        try:
            await asyncio.wait_for(received.wait(), timeout=1)
        finally:
            task.cancel()
            await asyncio.gather(task, return_exceptions=True)

    assert len(submitted) == 1
    run = runs.get_run(submitted[0])
    assert run is not None and run["objective"] == "Arrived before stream closed"


@pytest.mark.asyncio
async def test_ntfy_publisher_uses_separate_topic_and_records_one_successful_send(
    workspace_tmp_path: Path,
):
    runs = RunStore(workspace_tmp_path / "ntfy-publish.sqlite3")
    store = NtfyStore(runs)
    config = NtfyConfig.parse("https://ntfy.example", "private-topic", "reply-topic")
    message = parse_stream_event(
        b'{"event":"message","id":"Ab12cd34","topic":"private-topic","message":"Review"}',
        config.topic,
    )
    assert message is not None
    run_id = store.accept_message(config, message, "fixture/model")
    assert run_id is not None
    with runs.connection() as connection:
        connection.execute(
            "UPDATE runs SET state='completed',updated_at=? WHERE id=?", (utc_now(), run_id)
        )
        runs.record_event(
            connection,
            run_id,
            "model.message",
            {"message": {"role": "assistant", "content": "Review complete."}},
        )

    def handler(request: httpx.Request) -> httpx.Response:
        assert request.method == "POST"
        assert request.url.path == "/reply-topic"
        assert request.headers["Authorization"] == "Bearer publish-token"
        assert request.headers["X-Tags"] == "xaa-agent"
        assert request.content == b"Review complete."
        return httpx.Response(200, json={"id": "Sent1234"}, request=request)

    service = NtfyService(runs, NtfyTestCredentials({}), lambda _: None)
    async with httpx.AsyncClient(transport=httpx.MockTransport(handler), trust_env=False) as client:
        assert await service.deliver_one(client, config, "publish-token")
        assert not await service.deliver_one(client, config, "publish-token")

    assert store.status(store.account_id(config)) == {"sent": 1}

    with runs.connection() as connection:
        sent_id = connection.execute(
            "SELECT delivery_message_id FROM ntfy_messages WHERE account_id=? AND message_id='Ab12cd34'",
            (store.account_id(config),),
        ).fetchone()[0]
    assert sent_id == "Sent1234"


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("response_body", "expected_message_id", "expected_verified"),
    [
        (b'{"id":"Sched1234"}', "Sched1234", True),
        (b'{"accepted":true}', None, True),
        (b"", None, False),
    ],
)
async def test_ntfy_publisher_sends_scheduled_outbox_once_to_saved_topic(
    workspace_tmp_path: Path,
    response_body: bytes,
    expected_message_id: str | None,
    expected_verified: bool,
):
    runs = RunStore(workspace_tmp_path / "ntfy-scheduled-publish.sqlite3")
    config = NtfyConfig.parse("https://ntfy.example", "private-topic", "scheduled-results")
    schedule_id, execution_id, _run_id = _create_ntfy_scheduled_run(runs, config)
    requests: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        assert request.method == "POST"
        assert request.url.path == "/scheduled-results"
        assert request.headers["Authorization"] == "Bearer publish-token"
        assert request.headers["X-Tags"] == "xaa-agent"
        assert request.content == b"Scheduled result."
        return httpx.Response(
            200,
            content=response_body,
            headers={"content-type": "application/json"},
            request=request,
        )

    service = NtfyService(runs, NtfyTestCredentials({}), lambda _: None)
    async with httpx.AsyncClient(transport=httpx.MockTransport(handler), trust_env=False) as client:
        assert await service.deliver_one(client, config, "publish-token")
        assert not await service.deliver_one(client, config, "publish-token")
    assert len(requests) == 1
    saved = ScheduleStore(runs).get(schedule_id)
    assert saved is not None
    assert saved["executions"][0]["delivery_evidence"] == "sent"
    assert saved["executions"][0]["delivery_destination"] == (
        f"ntfy:{NtfyStore.account_id(config)}:scheduled-results"
    )
    with runs.connection() as connection:
        delivery = connection.execute(
            "SELECT state,message_id,delivery_verified FROM schedule_deliveries WHERE execution_id=?",
            (execution_id,),
        ).fetchone()
    assert delivery["state"] == "sent"
    assert delivery["message_id"] == expected_message_id
    assert delivery["delivery_verified"] == int(expected_verified)


def test_ntfy_schedule_delivery_revokes_changed_destination_and_reconciles_unknown(
    workspace_tmp_path: Path,
):
    runs = RunStore(workspace_tmp_path / "ntfy-scheduled-reconcile.sqlite3")
    store = NtfyStore(runs)
    original = NtfyConfig.parse("https://ntfy.example", "private-topic", "results")
    changed_topic = NtfyConfig.parse("https://ntfy.example", "private-topic", "new-results")
    schedule_id, _execution_id, _run_id = _create_ntfy_scheduled_run(runs, original)
    assert store.claim_schedule_delivery(changed_topic) is None
    current = ScheduleStore(runs).get(schedule_id)
    assert current is not None
    assert current["executions"][0]["delivery_evidence"] == "revoked"

    second_config = NtfyConfig.parse("https://ntfy.example", "private-topic-2", "results-2")
    second_schedule, second_execution, _second_run = _create_ntfy_scheduled_run(runs, second_config)
    claimed = store.claim_schedule_delivery(second_config)
    assert claimed is not None and claimed["execution_id"] == second_execution
    store.finish_schedule_delivery(
        second_execution,
        "unknown",
        delivery_error="ntfy delivery outcome is unknown.",
    )
    with runs.connection() as connection:
        assert (
            connection.execute(
                "SELECT delivery_error FROM schedule_deliveries WHERE execution_id=?",
                (second_execution,),
            ).fetchone()["delivery_error"]
            == "ntfy delivery outcome is unknown."
        )
    reconciled = ScheduleStore(runs).reconcile_delivery(
        second_schedule,
        second_execution,
        f"ntfy:{NtfyStore.account_id(second_config)}",
        "delivered",
        channel="ntfy",
        expected_identity=second_config.publish_topic,
    )
    assert reconciled == "resolved"
    current = ScheduleStore(runs).get(second_schedule)
    assert current is not None
    assert current["executions"][0]["delivery_evidence"] == "sent"
    with runs.connection() as connection:
        assert (
            connection.execute(
                "SELECT delivery_verified FROM schedule_deliveries WHERE execution_id=?",
                (second_execution,),
            ).fetchone()["delivery_verified"]
            == 1
        )


def test_ntfy_abandoned_schedule_send_is_unknown_and_can_be_reconciled(
    workspace_tmp_path: Path,
):
    runs = RunStore(workspace_tmp_path / "ntfy-abandoned-schedule.sqlite3")
    config = NtfyConfig.parse("https://ntfy.example", "private-topic", "results")
    schedule_id, execution_id, _run_id = _create_ntfy_scheduled_run(runs, config)
    store = NtfyStore(runs)

    claimed = store.claim_schedule_delivery(config)
    assert claimed is not None and claimed["execution_id"] == execution_id
    with runs.connection() as connection:
        assert (
            connection.execute(
                "SELECT state FROM schedule_deliveries WHERE execution_id=?", (execution_id,)
            ).fetchone()["state"]
            == "sending"
        )

    assert store.reconcile_schedule_sends() == 1
    assert store.reconcile_schedule_sends() == 0
    with runs.connection() as connection:
        assert (
            connection.execute(
                "SELECT state FROM schedule_deliveries WHERE execution_id=?", (execution_id,)
            ).fetchone()["state"]
            == "unknown"
        )
    saved = ScheduleStore(runs).get(schedule_id)
    assert saved is not None
    assert saved["executions"][0]["delivery_evidence"] == "unknown"
    assert store.claim_schedule_delivery(config) is None

    assert (
        ScheduleStore(runs).reconcile_delivery(
            schedule_id,
            execution_id,
            f"ntfy:{NtfyStore.account_id(config)}",
            "delivered",
            channel="ntfy",
            expected_identity=config.publish_topic,
        )
        == "resolved"
    )
    saved = ScheduleStore(runs).get(schedule_id)
    assert saved is not None
    assert saved["executions"][0]["delivery_evidence"] == "sent"


def test_ntfy_api_keeps_tokens_in_vault_and_reconciles_ambiguous_reply(
    workspace_tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    import xaa.api.app as app_module
    from xaa.providers.lm_studio import LMStudioProvider

    class QuietProvider(LMStudioProvider):
        async def close(self) -> None:
            return None

    class QuietNtfyService:
        def __init__(self, *_args: object, **_kwargs: object):
            pass

        def start(self) -> None:
            return None

        async def close(self) -> None:
            return None

    monkeypatch.setattr(app_module, "NtfyService", QuietNtfyService)
    monkeypatch.setattr(app_module.RunSupervisor, "submit", lambda _self, _run_id: None)
    from xaa.credentials import CredentialStore

    credentials = NtfyTestCredentials({})
    runs = RunStore(workspace_tmp_path / "ntfy-api.sqlite3")
    app = app_module.create_app(
        QuietProvider(),
        SecretStr("a" * 40),
        store=runs,
        credential_store=cast(CredentialStore, credentials),
    )
    headers = {"Authorization": f"Bearer {'a' * 40}"}
    with TestClient(app) as client:
        assert client.get("/channels/ntfy").status_code == 401
        assert client.get("/api/cron/delivery-targets").status_code == 401
        local_targets = client.get("/api/cron/delivery-targets", headers=headers)
        assert local_targets.status_code == 200
        assert local_targets.json()["targets"] == [
            {
                "id": "local",
                "name": "Local (save only)",
                "home_target_set": True,
                "home_env_var": None,
            }
        ]
        unconfigured_job = client.post(
            "/api/jobs",
            headers=headers,
            json={
                "name": "Unconfigured ntfy job",
                "schedule": "0 9 * * *",
                "prompt": "Do not deliver before setup.",
                "deliver": "ntfy",
            },
        )
        assert unconfigured_job.status_code == 409
        saved = client.put(
            "/channels/ntfy/credential",
            headers=headers,
            json={
                "server_url": "http://127.0.0.1:8765",
                "topic": "private-topic",
                "publish_topic": "reply-topic",
                "read_token": "private-read-token",
                "publish_token": "private-publish-token",
            },
        )
        assert saved.status_code == 200, saved.text
        assert "private-read-token" not in saved.text
        assert "private-publish-token" not in saved.text
        assert credentials.get("ntfy-read-token") == "private-read-token"
        assert credentials.get("ntfy-publish-token") == "private-publish-token"
        delivery_targets = client.get("/api/cron/delivery-targets", headers=headers)
        assert delivery_targets.status_code == 200
        assert [target["id"] for target in delivery_targets.json()["targets"]] == [
            "local",
            "ntfy",
        ]
        assert "private-read-token" not in delivery_targets.text
        assert "private-publish-token" not in delivery_targets.text
        with runs.connection() as connection:
            connection.execute(
                "UPDATE provider_profiles SET selected_model='fixture/model' WHERE id='lm-studio'"
            )
        scheduled = client.post(
            "/api/jobs",
            headers=headers,
            json={
                "name": "ntfy job",
                "schedule": "0 9 * * *",
                "prompt": "Send the scheduled report to ntfy.",
                "deliver": "ntfy",
            },
        )
        assert scheduled.status_code == 200, scheduled.text
        job = scheduled.json()["job"]
        assert job["deliver"] == "ntfy"
        saved_job = ScheduleStore(runs).get_by_job_id(job["id"])
        assert saved_job is not None
        assert saved_job["delivery_destination"] == (
            f"ntfy:{NtfyStore.account_id(NtfyConfig.parse('http://127.0.0.1:8765', 'private-topic', 'reply-topic'))}:reply-topic"
        )
        queued = client.post(
            f"/api/jobs/{job['id']}/run",
            headers={**headers, "Idempotency-Key": "ntfy-manual-job-run"},
        )
        assert queued.status_code == 200, queued.text
        with runs.connection() as connection:
            delivery = connection.execute(
                "SELECT d.execution_id,e.schedule_id FROM schedule_deliveries d "
                "JOIN schedule_executions e ON e.id=d.execution_id "
                "WHERE e.run_id=?",
                (queued.json()["run_id"],),
            ).fetchone()
            assert delivery is not None
            connection.execute(
                "UPDATE schedule_deliveries SET state='unknown' WHERE execution_id=?",
                (delivery["execution_id"],),
            )
            connection.execute(
                "UPDATE schedule_executions SET delivery_evidence='unknown' WHERE id=?",
                (delivery["execution_id"],),
            )
        reconciled_job_delivery = client.post(
            f"/schedules/{delivery['schedule_id']}/executions/{delivery['execution_id']}/delivery/reconcile",
            headers=headers,
            json={"resolution": "delivered", "confirmed_destination_checked": True},
        )
        assert reconciled_job_delivery.status_code == 200, reconciled_job_delivery.text
        assert reconciled_job_delivery.json()["executions"][0]["delivery_evidence"] == "sent"

        config = NtfyConfig.parse("http://127.0.0.1:8765", "private-topic", "reply-topic")
        ntfy_store = NtfyStore(runs)
        message = parse_stream_event(
            b'{"event":"message","id":"Ab12cd34","topic":"private-topic","message":"Review"}',
            config.topic,
        )
        assert message is not None
        run_id = ntfy_store.accept_message(config, message, "fixture/model")
        assert run_id is not None
        with runs.connection() as connection:
            connection.execute(
                "UPDATE ntfy_messages SET delivery_state='unknown' "
                "WHERE account_id=? AND message_id=?",
                (ntfy_store.account_id(config), message.message_id),
            )
        status = client.get("/channels/ntfy", headers=headers).json()
        assert status["unknown_deliveries"][0]["run_id"] == run_id
        rejected = client.post(
            "/channels/ntfy/deliveries/Ab12cd34/reconcile",
            headers=headers,
            json={"resolution": "retry", "confirmed_destination_checked": False},
        )
        assert rejected.status_code == 422
        reconciled = client.post(
            "/channels/ntfy/deliveries/Ab12cd34/reconcile",
            headers=headers,
            json={"resolution": "delivered", "confirmed_destination_checked": True},
        )
        assert reconciled.status_code == 200
        assert reconciled.json()["unknown_deliveries"] == []
        assert reconciled.json()["deliveries"]["sent"] == 1
        cleared = client.delete("/channels/ntfy/credential", headers=headers)
        assert cleared.status_code == 200
        assert not cleared.json()["configured"]
        assert credentials.get("ntfy-channel-config") is None
        assert credentials.get("ntfy-read-token") is None
        assert credentials.get("ntfy-publish-token") is None
