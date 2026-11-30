"""A2A push configuration, delivery, and SSRF policy tests."""

from __future__ import annotations

import asyncio
import hashlib
import json

import httpx
import pytest
from xaa.channels.a2a_push import A2APushService, validate_push_url
from xaa.runtime.states import RunState
from xaa.storage.runs import RunStore


class _Credentials:
    def __init__(self) -> None:
        self.values: dict[str, str] = {}

    def get(self, profile: str = "lm-studio") -> str | None:
        return self.values.get(profile)

    def set(self, token: str, profile: str = "lm-studio") -> None:
        self.values[profile] = token

    def delete(self, profile: str = "lm-studio") -> None:
        self.values.pop(profile, None)


def _queued_a2a_run(store: RunStore) -> str:
    run = store.create_run(
        objective="Push notification fixture",
        acceptance_criteria=[],
        workspace=None,
        mode="observe",
        model="fixture/model",
        client_request_id="a2a:push-notification-fixture",
        request_digest=hashlib.sha256(b"push-notification-fixture").hexdigest(),
    )
    return str(run["id"])


@pytest.mark.parametrize(
    "url",
    [
        "http://93.184.216.34/notify",
        "https://localhost/notify",
        "https://127.0.0.1/notify",
        "https://[::1]/notify",
        "https://user:password@example.com/notify",
        "https://example.com/notify#fragment",
    ],
)
def test_push_destination_rejects_unsafe_urls(url: str) -> None:
    with pytest.raises(ValueError):
        validate_push_url(url)


def test_push_destination_requires_public_dns_answers(monkeypatch: pytest.MonkeyPatch) -> None:
    from xaa.channels import a2a_push

    monkeypatch.setattr(
        a2a_push.socket,
        "getaddrinfo",
        lambda *_args, **_kwargs: [
            (2, 1, 6, "", ("93.184.216.34", 443)),
            (2, 1, 6, "", ("10.0.0.3", 443)),
        ],
    )
    with pytest.raises(ValueError, match="public addresses"):
        validate_push_url("https://notify.example.test/a2a")


def test_push_config_round_trip_keeps_callback_secrets_out_of_sqlite(
    workspace_tmp_path,
) -> None:
    store = RunStore(workspace_tmp_path / "a2a-push-config.sqlite3")
    credentials = _Credentials()
    service = A2APushService(store, credentials)  # type: ignore[arg-type]
    run_id = _queued_a2a_run(store)
    config = service.register(
        run_id,
        requested_id="fixture-push-config",
        url="https://1.1.1.1/notify?tenant=fixture",
        token="receiver-token",
        authentication={"scheme": "Basic", "credentials": "agent:password"},
    )
    assert config == {
        "id": "fixture-push-config",
        "taskId": run_id,
        "url": "https://1.1.1.1/notify?tenant=fixture",
        "token": "receiver-token",
        "authentication": {"scheme": "Basic", "credentials": "agent:password"},
    }
    with store.connection() as connection:
        row = connection.execute(
            "SELECT url_sha256,credential_profile FROM a2a_push_configs WHERE id=?",
            (config["id"],),
        ).fetchone()
    assert row is not None
    assert row["url_sha256"] == hashlib.sha256(config["url"].encode()).hexdigest()
    assert "agent:password" not in str(dict(row))
    assert "receiver-token" not in str(dict(row))
    profile = str(row["credential_profile"])
    assert credentials.get(profile) is not None
    assert service.get(run_id, "fixture-push-config") == config
    listed = service.list(run_id)
    assert listed["configs"] == [config]
    assert listed["nextPageToken"] is None
    assert service.delete(run_id, "fixture-push-config")
    assert not service.delete(run_id, "fixture-push-config")
    assert credentials.get(profile) is None


def test_push_state_notification_is_delivered_with_auth_and_dns_pinned(
    workspace_tmp_path,
) -> None:
    observed: list[httpx.Request] = []

    def deliver(request: httpx.Request) -> httpx.Response:
        observed.append(request)
        return httpx.Response(204)

    store = RunStore(workspace_tmp_path / "a2a-push-delivery.sqlite3")
    credentials = _Credentials()
    service = A2APushService(store, credentials, transport=httpx.MockTransport(deliver))  # type: ignore[arg-type]
    run_id = _queued_a2a_run(store)
    service.register(
        run_id,
        requested_id=None,
        url="https://1.1.1.1/notify",
        token="single-use-notification-token",
        authentication={"scheme": "Bearer", "credentials": "push-bearer"},
    )
    store.transition(run_id, RunState.PLANNING)

    async def send() -> None:
        service._enqueue_notifications()
        await service._dispatch_notifications()

    asyncio.run(send())
    assert len(observed) == 1
    request = observed[0]
    assert str(request.url) == "https://1.1.1.1/notify"
    assert request.headers["Authorization"] == "Bearer push-bearer"
    assert request.headers["X-A2A-Notification-Token"] == "single-use-notification-token"
    assert request.headers["Idempotency-Key"]
    assert request.headers["A2A-Version"] == "1.0"
    assert request.extensions["sni_hostname"] == b"1.1.1.1"
    body = json.loads(request.content)
    assert body["statusUpdate"]["taskId"] == run_id
    assert body["statusUpdate"]["status"]["state"] == "TASK_STATE_WORKING"
    with store.connection() as connection:
        row = connection.execute("SELECT state,attempts FROM a2a_push_outbox").fetchone()
    assert row is not None and row["state"] == "sent" and row["attempts"] == 1


def test_push_failures_retry_then_stop_after_bounded_attempts(workspace_tmp_path) -> None:
    attempts: list[str] = []

    def fail(request: httpx.Request) -> httpx.Response:
        attempts.append(request.headers["Idempotency-Key"])
        return httpx.Response(503)

    store = RunStore(workspace_tmp_path / "a2a-push-retries.sqlite3")
    credentials = _Credentials()
    service = A2APushService(store, credentials, transport=httpx.MockTransport(fail))  # type: ignore[arg-type]
    run_id = _queued_a2a_run(store)
    service.register(
        run_id,
        requested_id=None,
        url="https://1.1.1.1/notify",
        token=None,
        authentication=None,
    )
    store.transition(run_id, RunState.PLANNING)

    async def retry_all() -> None:
        service._enqueue_notifications()
        for _ in range(5):
            with store.connection() as connection:
                connection.execute(
                    "UPDATE a2a_push_outbox SET next_attempt_at='2000-01-01T00:00:00+00:00'"
                )
            await service._dispatch_notifications()

    asyncio.run(retry_all())
    assert len(attempts) == 5
    assert len(set(attempts)) == 1
    with store.connection() as connection:
        row = connection.execute("SELECT state,attempts,last_error FROM a2a_push_outbox").fetchone()
    assert row is not None
    assert row["state"] == "dead" and row["attempts"] == 5
    assert row["last_error"] == "Push delivery failed (HTTPStatusError)."


def test_push_ambiguous_timeout_retry_reuses_notification_key(workspace_tmp_path) -> None:
    observed: list[tuple[str, bytes]] = []

    def deliver(request: httpx.Request) -> httpx.Response:
        observed.append((request.headers["Idempotency-Key"], request.content))
        if len(observed) == 1:
            raise httpx.ReadTimeout("Receiver accepted the request but its response was lost.")
        return httpx.Response(204)

    store = RunStore(workspace_tmp_path / "a2a-push-ambiguous-timeout.sqlite3")
    credentials = _Credentials()
    service = A2APushService(store, credentials, transport=httpx.MockTransport(deliver))  # type: ignore[arg-type]
    run_id = _queued_a2a_run(store)
    service.register(
        run_id,
        requested_id=None,
        url="https://1.1.1.1/notify",
        token=None,
        authentication=None,
    )
    store.transition(run_id, RunState.PLANNING)

    async def retry_after_timeout() -> None:
        service._enqueue_notifications()
        await service._dispatch_notifications()
        with store.connection() as connection:
            row = connection.execute("SELECT state,attempts FROM a2a_push_outbox").fetchone()
            assert row is not None and row["state"] == "pending" and row["attempts"] == 1
            connection.execute(
                "UPDATE a2a_push_outbox SET next_attempt_at='2000-01-01T00:00:00+00:00'"
            )
        await service._dispatch_notifications()

    asyncio.run(retry_after_timeout())

    assert len(observed) == 2
    assert observed[0] == observed[1]
    with store.connection() as connection:
        row = connection.execute("SELECT state,attempts FROM a2a_push_outbox").fetchone()
    assert row is not None and row["state"] == "sent" and row["attempts"] == 2
