from __future__ import annotations

from datetime import UTC, datetime, timedelta
from pathlib import Path
from tempfile import TemporaryDirectory

import httpx
import pytest
from xaa.channels.line_delivery import LINE_REPLY_URL, LineReplyStore, send_line_reply
from xaa.storage.runs import RunStore


class MemoryCredentials:
    def __init__(self) -> None:
        self.values: dict[str, str] = {}

    def get(self, profile: str = "lm-studio") -> str | None:
        return self.values.get(profile)

    def set(self, token: str, profile: str = "lm-studio") -> None:
        self.values[profile] = token

    def delete(self, profile: str = "lm-studio") -> None:
        self.values.pop(profile, None)


def _completed_run(store: RunStore) -> str:
    run = store.create_run(
        objective="Reply to an authorized LINE message",
        acceptance_criteria=["Finish safely"],
        workspace=None,
        mode="observe",
        model="test-model",
    )
    with store.connection() as connection:
        connection.execute("UPDATE runs SET state='completed' WHERE id=?", (run["id"],))
    return str(run["id"])


def test_line_reply_token_stays_in_vault_and_is_never_replayed() -> None:
    with TemporaryDirectory(prefix=".test-line-reply-", dir=Path.cwd()) as directory:
        runs = RunStore(Path(directory) / "runs.sqlite3")
        credentials = MemoryCredentials()
        store = LineReplyStore(runs)
        event_id = "evt-one-shot"
        run_id = _completed_run(runs)
        now = datetime.now(UTC)

        assert store.enqueue(
            event_id=event_id,
            run_id=run_id,
            reply_token="secret-reply-token",
            credentials=credentials,
            now=now,
        )
        with runs.connection() as connection:
            row = connection.execute("SELECT * FROM line_reply_outbox").fetchone()
            assert "secret-reply-token" not in repr(dict(row))
        assert not store.enqueue(
            event_id=event_id,
            run_id=run_id,
            reply_token="new-redelivery-token",
            credentials=credentials,
            now=now,
        )

        delivery, expired = store.claim_ready(now=now + timedelta(seconds=1))
        assert expired == []
        assert delivery is not None
        assert delivery["event_key"] == store.event_key(event_id)
        assert store.recover_abandoned_sends() == [
            store.credential_profile(store.event_key(event_id))
        ]
        assert store.confirm_delivered(store.event_key(event_id))
        assert store.claim_ready(now=now + timedelta(seconds=2)) == (None, [])


def test_expired_line_reply_is_not_claimed_and_cleans_vault_token() -> None:
    with TemporaryDirectory(prefix=".test-line-reply-", dir=Path.cwd()) as directory:
        runs = RunStore(Path(directory) / "runs.sqlite3")
        credentials = MemoryCredentials()
        store = LineReplyStore(runs)
        now = datetime.now(UTC)
        run_id = _completed_run(runs)
        store.enqueue(
            event_id="evt-expired",
            run_id=run_id,
            reply_token="short-lived",
            credentials=credentials,
            now=now - timedelta(seconds=60),
        )

        delivery, expired_profiles = store.claim_ready(now=now)

        assert delivery is None
        assert expired_profiles == [store.credential_profile(store.event_key("evt-expired"))]


@pytest.mark.asyncio
async def test_line_reply_uses_fixed_endpoint_and_marks_ambiguous_responses_unknown() -> None:
    seen: list[httpx.Request] = []

    async def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(500)

    transport = httpx.MockTransport(handler)
    state, status = await send_line_reply(
        reply_token="reply-token",
        access_token="channel-token",
        text="Hello",
        transport=transport,
    )

    assert (state, status) == ("unknown", 500)
    assert seen[0].url == LINE_REPLY_URL
    assert seen[0].headers["Authorization"] == "Bearer channel-token"
    assert b"reply-token" in seen[0].content


@pytest.mark.asyncio
async def test_line_reply_success_is_recorded_as_sent() -> None:
    async def handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(200)

    assert await send_line_reply(
        reply_token="reply-token",
        access_token="channel-token",
        text="Hello",
        transport=httpx.MockTransport(handler),
    ) == ("sent", 200)
