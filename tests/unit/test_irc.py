from __future__ import annotations

import asyncio
import base64
import json
import ssl
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr
from xaa.api.app import create_app
from xaa.channels.irc import (
    IrcConfig,
    IrcMessage,
    IrcService,
    IrcStore,
    parse_irc_message,
    split_irc_privmsg,
)
from xaa.providers.lm_studio import LMStudioProvider
from xaa.storage.runs import RunStore, utc_now

TOKEN = "irc-api-test-token-is-long-enough-to-pass-validation"
HEADERS = {"Authorization": f"Bearer {TOKEN}"}


def _config(*, server: str = "irc.example", port: int = 6697) -> IrcConfig:
    return IrcConfig.parse(
        server,
        port,
        "XaaBot",
        "xaa-bot",
        "bot-password",
        ["#xaa", "#help"],
        ["Alice", "Bob"],
    )


@pytest.mark.parametrize(
    ("server", "nickname", "account", "password", "channels", "allowed"),
    [
        ("irc.example\r\nPASS leaked", "XaaBot", "xaa-bot", "p", ["#xaa"], ["alice"]),
        ("irc.example", "bad nick", "xaa-bot", "p", ["#xaa"], ["alice"]),
        ("irc.example", "XaaBot", "bad account!", "p", ["#xaa"], ["alice"]),
        ("irc.example", "XaaBot", "xaa-bot", "bad\nPASS x", ["#xaa"], ["alice"]),
        ("irc.example", "XaaBot", "xaa-bot", "p", ["#xaa", "#xaa"], ["alice"]),
        ("irc.example", "XaaBot", "xaa-bot", "p", ["#xaa"], []),
    ],
)
def test_irc_config_rejects_injection_and_missing_access_boundaries(
    server: str,
    nickname: str,
    account: str,
    password: str,
    channels: list[str],
    allowed: list[str],
) -> None:
    with pytest.raises(ValueError):
        IrcConfig.parse(server, 6697, nickname, account, password, channels, allowed)


def test_irc_message_requires_tls_server_account_tag_allowlist_and_stable_id() -> None:
    config = _config()
    accepted = parse_irc_message(
        b"@account=Alice;msgid=message/1 :alice!user@host PRIVMSG #xaa :hello world\r\n",
        config,
    )
    assert accepted == IrcMessage("message/1", "alice", "alice", "#xaa", "hello world")
    assert (
        parse_irc_message(
            b"@account=mallory;msgid=message-2 :mallory!u@h PRIVMSG #xaa :run this\r\n", config
        )
        is None
    )
    assert (
        parse_irc_message(b"@msgid=message-3 :alice!u@h PRIVMSG #xaa :missing account\r\n", config)
        is None
    )
    assert (
        parse_irc_message(b"@account=alice :alice!u@h PRIVMSG #xaa :missing id\r\n", config) is None
    )
    assert (
        parse_irc_message(
            b"@account=alice;msgid=message-4 :alice!u@h PRIVMSG #other :wrong channel\r\n", config
        )
        is None
    )
    assert (
        parse_irc_message(
            b"@account=xaa-bot;msgid=message-5 :XaaBot!bot@host PRIVMSG #xaa :own echo\r\n", config
        )
        is None
    )
    renamed_bot = IrcConfig.parse(
        "irc.example",
        6697,
        "XaaBot",
        "xaa-bot",
        "bot-password",
        ["#xaa", "#help"],
        ["Alice", "Bob", "xaa-bot"],
    )
    assert (
        parse_irc_message(
            b"@account=XAA-BOT;msgid=message-6 :GhostBot!bot@host PRIVMSG #xaa :own echo\r\n",
            renamed_bot,
        )
        is None
    )


def test_irc_parser_rejects_oversized_and_malformed_lines() -> None:
    config = _config()
    with pytest.raises(ValueError, match="512 bytes"):
        parse_irc_message(b"x" * 515, config)
    with pytest.raises(ValueError, match="UTF-8"):
        parse_irc_message(b"@account=alice;msgid=bad \xff\r\n", config)


def test_irc_replies_split_on_utf8_boundaries_and_stay_within_wire_limit() -> None:
    body = ("A🙂 line with words " * 90) + "\nfinal"
    lines = split_irc_privmsg("#xaa", body)
    assert len(lines) > 1
    assert all(line.endswith(b"\r\n") and len(line) <= 512 for line in lines)
    joined = b"".join(line.split(b" :", 1)[1].removesuffix(b"\r\n") for line in lines)
    assert joined.decode("utf-8") == body.replace("\n", " ")


def test_irc_store_deduplicates_and_keeps_channel_and_dm_sessions_isolated(
    workspace_tmp_path: Path,
) -> None:
    runs = RunStore(workspace_tmp_path / "irc.sqlite3")
    store = IrcStore(runs)
    config = _config()
    channel = IrcMessage("id-1", "alice", "Alice", "#xaa", "channel message")
    other_channel = IrcMessage("id-2", "alice", "Alice", "#help", "other channel")
    direct = IrcMessage("id-3", "alice", "Alice", "XaaBot", "direct message")

    first = store.accept_message(config, channel, "fixture/model")
    assert first is not None
    assert store.accept_message(config, channel, "fixture/model") is None
    second = store.accept_message(config, other_channel, "fixture/model")
    third = store.accept_message(config, direct, "fixture/model")
    assert second is not None and third is not None
    with runs.connection() as connection:
        rows = connection.execute(
            "SELECT m.session_id,s.channel FROM irc_messages m JOIN sessions s ON s.id=m.session_id "
            "ORDER BY m.message_id"
        ).fetchall()
        binding_count = connection.execute(
            "SELECT COUNT(*) FROM channel_bindings WHERE channel='irc' AND authorized=1"
        ).fetchone()[0]
        run = connection.execute("SELECT mode,state FROM runs WHERE id=?", (first,)).fetchone()
    assert len({str(row["session_id"]) for row in rows}) == 3
    assert all(row["channel"] == "irc" for row in rows)
    assert binding_count == 3
    assert tuple(run) == ("observe", "queued")


def test_irc_uncertain_reply_is_not_retried_after_connection_loss(
    workspace_tmp_path: Path,
) -> None:
    runs = RunStore(workspace_tmp_path / "irc-delivery.sqlite3")
    store = IrcStore(runs)
    config = _config()
    message = IrcMessage("id-uncertain", "alice", "Alice", "#xaa", "hello")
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
            {"message": {"role": "assistant", "content": "A🙂"}},
        )
    account_id = store.account_id(config)
    claim = store.claim_delivery(account_id)
    assert claim == {"message_id": "id-uncertain", "target": "#xaa", "body": "A🙂"}
    assert store.claim_delivery(account_id) is None
    store.finish_delivery(account_id, "id-uncertain", sent=False)
    assert store.claim_delivery(account_id) is None
    assert store.delivery_status(account_id) == {"unknown": 1}
    assert store.unknown_deliveries(account_id)[0]["run_id"] == run_id
    sent_message = IrcMessage("id-sent", "alice", "Alice", "#xaa", "also hello")
    sent_run_id = store.accept_message(config, sent_message, "fixture/model")
    assert sent_run_id is not None
    with runs.connection() as connection:
        connection.execute(
            "UPDATE runs SET state='completed',updated_at=? WHERE id=?",
            (utc_now(), sent_run_id),
        )
        runs.record_event(
            connection,
            sent_run_id,
            "model.message",
            {"message": {"role": "assistant", "content": "Saved IRC reply."}},
        )
    sent_claim = store.claim_delivery(account_id)
    assert sent_claim is not None and sent_claim["message_id"] == "id-sent"
    store.finish_delivery(account_id, "id-sent", sent=True)
    with runs.connection() as connection:
        assistant = connection.execute(
            "SELECT role,content FROM messages WHERE session_id=(SELECT session_id FROM irc_messages WHERE account_id=? AND message_id='id-sent') ORDER BY sequence DESC LIMIT 1",
            (account_id,),
        ).fetchone()
    assert tuple(assistant) == ("assistant", "Saved IRC reply.")


def test_irc_process_restart_marks_an_inflight_reply_unknown_and_preserves_dedup(
    workspace_tmp_path: Path,
) -> None:
    database = workspace_tmp_path / "irc-process-restart.sqlite3"
    runs = RunStore(database)
    store = IrcStore(runs)
    config = _config()
    message = IrcMessage("id-process-restart", "alice", "Alice", "#xaa", "hello")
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
            {"message": {"role": "assistant", "content": "Reply interrupted by process death."}},
        )

    account_id = store.account_id(config)
    assert store.claim_delivery(account_id) == {
        "message_id": "id-process-restart",
        "target": "#xaa",
        "body": "Reply interrupted by process death.",
    }

    restarted_store = IrcStore(RunStore(database))
    assert restarted_store.reconcile_abandoned_sends(account_id) == 1
    assert restarted_store.delivery_status(account_id) == {"unknown": 1}
    assert restarted_store.accept_message(config, message, "fixture/model") is None
    assert restarted_store.claim_delivery(account_id) is None
    with runs.connection() as connection:
        assert connection.execute("SELECT COUNT(*) FROM runs").fetchone()[0] == 1


def test_irc_owner_reconciliation_is_one_shot_and_only_retries_after_confirmation(
    workspace_tmp_path: Path,
) -> None:
    runs = RunStore(workspace_tmp_path / "irc-reconcile.sqlite3")
    store = IrcStore(runs)
    account_id = store.account_id(_config())
    message = IrcMessage("id-reconcile", "alice", "Alice", "#xaa", "hello")
    run_id = store.accept_message(_config(), message, "fixture/model")
    assert run_id is not None
    with runs.connection() as connection:
        connection.execute(
            "UPDATE runs SET state='completed',updated_at=? WHERE id=?", (utc_now(), run_id)
        )
        runs.record_event(
            connection,
            run_id,
            "model.message",
            {"message": {"role": "assistant", "content": "Saved reply."}},
        )
    assert store.claim_delivery(account_id) is not None
    store.finish_delivery(account_id, message.msgid, sent=False)
    assert store.reconcile_delivery(account_id, message.msgid, "retry")
    assert not store.reconcile_delivery(account_id, message.msgid, "delivered")
    assert store.claim_delivery(account_id) == {
        "message_id": message.msgid,
        "target": "#xaa",
        "body": "Saved reply.",
    }
    store.finish_delivery(account_id, message.msgid, sent=False)
    assert store.reconcile_delivery(account_id, message.msgid, "delivered")
    assert not store.reconcile_delivery(account_id, message.msgid, "retry")
    assert store.claim_delivery(account_id) is None
    with runs.connection() as connection:
        state = connection.execute(
            "SELECT delivery_state FROM irc_messages WHERE account_id=? AND message_id=?",
            (account_id, message.msgid),
        ).fetchone()[0]
        assistant_rows = connection.execute(
            "SELECT role,content FROM messages WHERE session_id=(SELECT session_id FROM irc_messages WHERE account_id=? AND message_id=?) AND role='assistant'",
            (account_id, message.msgid),
        ).fetchall()
        resolutions = connection.execute(
            "SELECT payload FROM run_events WHERE run_id=? AND event_type='channel.delivery_reconciled'",
            (run_id,),
        ).fetchall()
    assert state == "sent"
    assert [tuple(row) for row in assistant_rows] == [("assistant", "Saved reply.")]
    assert len(resolutions) == 2


@pytest.mark.asyncio
async def test_irc_tls_sasl_account_tag_inbound_and_reconnect_boundary(
    workspace_tmp_path: Path,
) -> None:
    fixture_dir = Path(__file__).parents[1] / "fixtures" / "webhook-receiver"
    server_context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    server_context.load_cert_chain(
        certfile=fixture_dir / "server-cert.pem", keyfile=fixture_dir / "server-key.pem"
    )
    client_context = ssl.create_default_context(cafile=str(fixture_dir / "server-cert.pem"))
    runs = RunStore(workspace_tmp_path / "irc-protocol.sqlite3")
    with runs.connection() as connection:
        connection.execute(
            "INSERT INTO provider_profiles(id,adapter,endpoint,selected_model,created_at,updated_at) "
            "VALUES('lm-studio','lm-studio','http://127.0.0.1:1234','fixture/model',?,?)",
            (utc_now(), utc_now()),
        )
    config = _config(server="localhost", port=6697)
    submitted: list[str] = []
    submitted_event = asyncio.Event()
    captured: list[str] = []

    async def irc_server(reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        try:
            while line := await asyncio.wait_for(reader.readline(), timeout=3):
                value = line.decode("utf-8").rstrip("\r\n")
                captured.append(value)
                if value == "CAP LS 302":
                    writer.write(
                        b":localhost CAP XaaBot LS * :message-tags\r\n"
                        b":localhost CAP XaaBot LS :account-tag sasl=PLAIN\r\n"
                    )
                elif value == "CAP REQ :sasl account-tag message-tags":
                    writer.write(
                        b":localhost CAP XaaBot ACK :sasl=PLAIN account-tag message-tags\r\n"
                    )
                elif value == "AUTHENTICATE PLAIN":
                    writer.write(b"AUTHENTICATE +\r\n")
                elif value.startswith("AUTHENTICATE ") and value != "AUTHENTICATE PLAIN":
                    payload = base64.b64decode(value.removeprefix("AUTHENTICATE ")).decode()
                    assert payload == "xaa-bot\0xaa-bot\0bot-password"
                    writer.write(b":localhost 903 XaaBot :SASL authentication successful\r\n")
                elif value == "CAP END":
                    writer.write(b":localhost 001 XaaBot :Welcome\r\n")
                elif value == "JOIN #xaa":
                    writer.write(
                        b"@account=mallory;msgid=forged :mallory!u@host PRIVMSG #xaa :forged\r\n"
                        b"@account=alice;msgid=good/1 :Alice!u@host PRIVMSG #xaa :hello XAA\r\n"
                        b"@account=alice;msgid=direct/1 :Alice!u@host PRIVMSG XaaBot :private text\r\n"
                    )
                await writer.drain()
                await asyncio.sleep(0.05)
                if submitted_event.is_set():
                    break
        finally:
            writer.close()
            await writer.wait_closed()

    server = await asyncio.start_server(irc_server, "127.0.0.1", 0, ssl=server_context)
    port = int(server.sockets[0].getsockname()[1])
    config = IrcConfig.parse(
        config.server,
        port,
        config.nickname,
        config.sasl_account,
        config.sasl_password,
        list(config.channels),
        list(config.allowed_accounts),
    )

    class Credentials:
        def get(self, profile: str = "lm-studio") -> str | None:
            return None

    def submit(run_id: str) -> None:
        submitted.append(run_id)
        submitted_event.set()

    service = IrcService(runs, Credentials(), submit, ssl_context_factory=lambda: client_context)  # type: ignore[arg-type]
    try:
        with pytest.raises(OSError):
            await asyncio.wait_for(service.cycle(config), timeout=5)
    finally:
        server.close()
        await server.wait_closed()
    assert len(submitted) == 2
    assert service.connected is False
    assert "AUTHENTICATE PLAIN" in captured
    assert "JOIN #xaa" in captured
    with runs.connection() as connection:
        messages = connection.execute(
            "SELECT message_id,reply_target FROM irc_messages ORDER BY message_id"
        ).fetchall()
        sessions = connection.execute(
            "SELECT session_id FROM irc_messages ORDER BY message_id"
        ).fetchall()
        run = connection.execute(
            "SELECT objective,mode FROM runs WHERE id=?", (submitted[0],)
        ).fetchone()
    assert [tuple(row) for row in messages] == [("direct/1", "Alice"), ("good/1", "#xaa")]
    assert sessions[0]["session_id"] != sessions[1]["session_id"]
    assert tuple(run) == ("hello XAA", "observe")


@pytest.mark.asyncio
async def test_irc_service_reconnects_after_an_interrupted_connection(
    workspace_tmp_path: Path,
) -> None:
    config = _config()

    class Credentials:
        def get(self, profile: str = "lm-studio") -> str | None:
            if profile != "irc-channel-config":
                return None
            return json.dumps(
                {
                    "server": config.server,
                    "port": config.port,
                    "nickname": config.nickname,
                    "sasl_account": config.sasl_account,
                    "sasl_password": config.sasl_password,
                    "channels": list(config.channels),
                    "allowed_accounts": list(config.allowed_accounts),
                }
            )

    service = IrcService(
        RunStore(workspace_tmp_path / "irc-reconnect.sqlite3"), Credentials(), lambda _: None
    )  # type: ignore[arg-type]
    retry_observed = asyncio.Event()
    attempts = 0

    async def interrupted_cycle(_: IrcConfig) -> None:
        nonlocal attempts
        attempts += 1
        if attempts >= 2:
            retry_observed.set()
        raise OSError("fixture disconnect")

    service.cycle = interrupted_cycle  # type: ignore[method-assign]
    task = asyncio.create_task(service.run())
    try:
        await asyncio.wait_for(retry_observed.wait(), timeout=3.5)
        assert attempts == 2
    finally:
        task.cancel()
        await asyncio.gather(task, return_exceptions=True)


def test_irc_settings_use_os_credential_store_and_never_return_password(
    workspace_tmp_path: Path,
) -> None:
    class Credentials:
        def __init__(self) -> None:
            self.values: dict[str, str] = {}

        def get(self, profile: str = "lm-studio") -> str | None:
            return self.values.get(profile)

        def set(self, token: str, profile: str = "lm-studio") -> None:
            self.values[profile] = token

        def delete(self, profile: str = "lm-studio") -> None:
            self.values.pop(profile, None)

    credentials = Credentials()
    app = create_app(
        LMStudioProvider(),
        SecretStr(TOKEN),
        store=RunStore(workspace_tmp_path / "irc-settings.sqlite3"),
        credential_store=credentials,  # type: ignore[arg-type]
    )
    with TestClient(app) as client:
        assert client.get("/channels/irc").status_code == 401
        empty = client.get("/channels/irc", headers=HEADERS)
        assert empty.status_code == 200
        assert empty.json()["configured"] is False
        invalid = client.put(
            "/channels/irc/credential",
            headers=HEADERS,
            json={
                "server": "127.0.0.1\r\nPASS leak",
                "port": 6697,
                "nickname": "XaaBot",
                "sasl_account": "xaa-bot",
                "sasl_password": "secret",
                "channels": ["#xaa"],
                "allowed_accounts": ["alice"],
            },
        )
        assert invalid.status_code == 422
        assert credentials.values == {}
        saved = client.put(
            "/channels/irc/credential",
            headers=HEADERS,
            json={
                "server": "127.0.0.1",
                "port": 1,
                "nickname": "XaaBot",
                "sasl_account": "xaa-bot",
                "sasl_password": "secret-password",
                "channels": ["#xaa"],
                "allowed_accounts": ["Alice"],
            },
        )
        assert saved.status_code == 200, saved.text
        status = saved.json()
        assert status["configured"] is True
        assert status["server"] == "127.0.0.1"
        assert status["allowed_accounts"] == ["alice"]
        assert "sasl_password" not in status
        assert "secret-password" not in saved.text
        deleted = client.delete("/channels/irc/credential", headers=HEADERS)
        assert deleted.status_code == 200
        assert deleted.json()["configured"] is False
        assert credentials.values == {}
