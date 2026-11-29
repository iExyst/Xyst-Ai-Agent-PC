from __future__ import annotations

from email.message import EmailMessage
from uuid import uuid4

import pytest
from xaa.channels.email import EmailConfig, EmailStore
from xaa.channels.telegram import TelegramIdentity, TelegramStore
from xaa.storage.channel_identity import ChannelIdentityLinks
from xaa.storage.runs import DATABASE_SCHEMA_VERSION, RunStore, utc_now


def _binding(store: RunStore, channel: str, account: str, external: str) -> tuple[str, str]:
    now = utc_now()
    session_id = uuid4().hex
    binding_id = uuid4().hex
    with store.connection() as connection:
        connection.execute(
            "INSERT INTO sessions(id,channel,account_id,title,created_at,updated_at) VALUES(?,?,?,?,?,?)",
            (session_id, channel, account, f"{channel} history", now, now),
        )
        connection.execute(
            "INSERT INTO channel_bindings(id,channel,account_id,external_identity,session_id,identity_link_id,authorized,created_at) VALUES(?,?,?,?,?,NULL,1,?)",
            (binding_id, channel, account, external, session_id, now),
        )
    return binding_id, session_id


def test_link_shares_selected_session_and_unlink_separates_future_history(workspace_tmp_path):
    store = RunStore(workspace_tmp_path / "identity-links.sqlite3")
    telegram_binding, telegram_session = _binding(store, "telegram", "bot-1", "user-1")
    email_binding, email_session = _binding(store, "email", "mailbox-1", "person@example.test")
    with store.connection() as connection:
        connection.execute(
            "INSERT INTO messages(id,session_id,run_id,sequence,role,content,created_at) VALUES(?,?,NULL,1,'user','selected history',?)",
            (uuid4().hex, telegram_session, utc_now()),
        )
        connection.execute(
            "INSERT INTO messages(id,session_id,run_id,sequence,role,content,created_at) VALUES(?,?,NULL,1,'user','private email history',?)",
            (uuid4().hex, email_session, utc_now()),
        )

    links = ChannelIdentityLinks(store)
    link_id = links.create_link(
        (telegram_binding, email_binding), shared_history_binding_id=telegram_binding
    )
    linked = {item["id"]: item for item in links.list_bindings()}
    assert linked[telegram_binding]["identity_link_id"] == link_id
    assert linked[email_binding]["identity_link_id"] == link_id
    assert linked[email_binding]["session_id"] == telegram_session
    assert linked[email_binding]["session_id"] != email_session
    with store.connection() as connection:
        shared_history = connection.execute(
            "SELECT content FROM messages WHERE session_id=? ORDER BY sequence",
            (linked[email_binding]["session_id"],),
        ).fetchall()
        assert [row["content"] for row in shared_history] == ["selected history"]
        connection.execute("UPDATE channel_bindings SET authorized=0 WHERE id=?", (email_binding,))
    listed_members = {item["id"]: item for item in links.list_bindings()}
    assert set(listed_members) == {telegram_binding, email_binding}
    assert listed_members[email_binding]["authorized"] == 0

    assert links.revoke_link(link_id) == 2
    unlinked = {item["id"]: item for item in links.list_bindings()}
    assert unlinked[telegram_binding]["identity_link_id"] is None
    assert unlinked[telegram_binding]["session_id"] != telegram_session
    with store.connection() as connection:
        email_after_unlink = connection.execute(
            "SELECT identity_link_id,session_id FROM channel_bindings WHERE id=?",
            (email_binding,),
        ).fetchone()
    assert email_after_unlink["identity_link_id"] is None
    assert email_after_unlink["session_id"] != telegram_session
    assert email_after_unlink["session_id"] != unlinked[telegram_binding]["session_id"]
    assert links.revoke_link(link_id) == 0
    with store.connection() as connection:
        retained = connection.execute(
            "SELECT content FROM messages WHERE session_id=?", (telegram_session,)
        ).fetchall()
        events = connection.execute(
            "SELECT action FROM channel_identity_link_events WHERE link_id=? ORDER BY created_at,id",
            (link_id,),
        ).fetchall()
    assert {row["action"] for row in events} == {"created", "revoked"}
    assert [row["content"] for row in retained] == ["selected history"]


def test_linked_telegram_and_email_ingress_use_the_selected_shared_session(workspace_tmp_path):
    store = RunStore(workspace_tmp_path / "identity-link-ingress.sqlite3")
    telegram_binding, telegram_session = _binding(store, "telegram", "bot-1", "1001")
    email_binding, _ = _binding(store, "email", "agent@example.test", "owner@example.test")
    ChannelIdentityLinks(store).create_link((telegram_binding, email_binding), telegram_binding)

    telegram = TelegramStore(store).process_update(
        TelegramIdentity("bot-1", "bot"),
        {
            "update_id": 10,
            "message": {
                "from": {"id": 1001},
                "chat": {"id": 1001, "type": "private"},
                "text": "message from Telegram",
            },
        },
        model="fixture/model",
    )
    email = EmailStore(store)
    mailbox_id = email.save_config(
        EmailConfig.parse(
            {
                "address": "agent@example.test",
                "password": "fixture-secret",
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
    message["Subject"] = "Linked identity test"
    message["Message-ID"] = "<identity-link@example.test>"
    message["Authentication-Results"] = "mx.example.test; dmarc=pass header.from=example.test"
    message.set_content("message from email")
    email_run_id = email.accept_message(mailbox_id, "1", "1", message.as_bytes(), "fixture/model")

    assert telegram["state"] == "queued"
    assert email_run_id is not None
    with store.connection() as connection:
        rows = connection.execute(
            "SELECT content FROM messages WHERE session_id=? ORDER BY sequence",
            (telegram_session,),
        ).fetchall()
        sessions = connection.execute(
            "SELECT DISTINCT session_id FROM messages WHERE run_id IN (?,?)",
            (telegram["run_id"], email_run_id),
        ).fetchall()
    assert [row["content"] for row in rows] == ["message from Telegram", "message from email"]
    assert {row["session_id"] for row in sessions} == {telegram_session}


def test_same_external_sender_stays_isolated_between_channel_accounts(workspace_tmp_path):
    """Account identity is part of the binding key; display names are not."""
    store = RunStore(workspace_tmp_path / "channel-account-isolation.sqlite3")
    telegram_store = TelegramStore(store)
    telegram_runs = []
    for index, account_id in enumerate(("bot-one", "bot-two")):
        pairing_code = f"account-pairing-code-{index}-with-enough-entropy"
        telegram_store.create_pairing(pairing_code)
        identity = TelegramIdentity(account_id, "bot")
        telegram_store.process_update(
            identity,
            {
                "update_id": 1,
                "message": {
                    "from": {"id": 1001},
                    "chat": {"id": 1001, "type": "private"},
                    "text": f"/pair {pairing_code}",
                },
            },
            model="fixture/model",
        )
        telegram_runs.append(
            telegram_store.process_update(
                identity,
                {
                    "update_id": 2,
                    "message": {
                        "from": {"id": 1001, "first_name": "Alex"},
                        "chat": {"id": 1001, "type": "private"},
                        "text": f"private to {account_id}",
                    },
                },
                model="fixture/model",
            )
        )

    email_store = EmailStore(store)
    mailbox_ids = [
        email_store.save_config(
            EmailConfig.parse(
                {
                    "address": address,
                    "password": "fixture-secret",
                    "imap_host": "imap.example.test",
                    "smtp_host": "smtp.example.test",
                    "allowed_senders": "alex@example.test",
                    "authserv_id": "mx.example.test",
                }
            )
        )
        for address in ("one@example.test", "two@example.test")
    ]
    email_runs = []
    for mailbox_id, address in zip(mailbox_ids, ("one@example.test", "two@example.test")):
        message = EmailMessage()
        message["From"] = "Alex <alex@example.test>"
        message["To"] = address
        message["Subject"] = "Private account fixture"
        message["Message-ID"] = "<same-sender@example.test>"
        message["Authentication-Results"] = "mx.example.test; dmarc=pass header.from=example.test"
        message.set_content(f"private to {address}")
        email_runs.append(
            email_store.accept_message(mailbox_id, "1", "1", message.as_bytes(), "fixture/model")
        )

    assert all(result["state"] == "queued" for result in telegram_runs)
    assert all(run_id is not None for run_id in email_runs)
    with store.connection() as connection:
        bindings = connection.execute(
            "SELECT channel,account_id,external_identity,session_id FROM channel_bindings ORDER BY channel,account_id"
        ).fetchall()

    assert len(bindings) == 4
    assert len({row["session_id"] for row in bindings}) == 4
    assert {row["channel"] for row in bindings} == {"telegram", "email"}
    assert {row["external_identity"] for row in bindings if row["channel"] == "telegram"} == {
        "1001"
    }
    assert {row["external_identity"] for row in bindings if row["channel"] == "email"} == {
        "alex@example.test"
    }
    binding_by_account = {(row["channel"], row["account_id"]): row for row in bindings}
    for result, account_id in zip(telegram_runs, ("bot-one", "bot-two")):
        assert store.memory_scope(result["run_id"]) == (
            "channel-session:" + binding_by_account[("telegram", account_id)]["session_id"]
        )
    for run_id, mailbox_id in zip(email_runs, mailbox_ids):
        email_binding = binding_by_account[("email", mailbox_id)]
        assert store.memory_scope(run_id) == "channel-session:" + email_binding["session_id"]


def test_link_can_add_more_channels_and_unlink_all_members(workspace_tmp_path):
    store = RunStore(workspace_tmp_path / "identity-link-members.sqlite3")
    telegram, session_id = _binding(store, "telegram", "bot-1", "1001")
    email, _ = _binding(store, "email", "mailbox", "owner@example.test")
    cli, _ = _binding(store, "cli", "bot-2", "3001")
    other_telegram, _ = _binding(store, "telegram", "bot-3", "1002")
    links = ChannelIdentityLinks(store)
    link_id = links.create_link((telegram, email), telegram)

    assert links.add_member(link_id, cli) == session_id
    members = [item for item in links.list_bindings() if item["identity_link_id"] == link_id]
    assert {item["channel"] for item in members} == {"telegram", "email", "cli"}
    assert {item["session_id"] for item in members} == {session_id}
    with pytest.raises(ValueError, match="only one identity from each channel"):
        links.add_member(link_id, other_telegram)
    assert links.revoke_link(link_id) == 3
    with store.connection() as connection:
        events = connection.execute(
            "SELECT action FROM channel_identity_link_events WHERE link_id=? ORDER BY created_at,id",
            (link_id,),
        ).fetchall()
    assert {row["action"] for row in events} == {"created", "member_added", "revoked"}
    assert len(events) == 3


def test_merge_keeps_target_history_and_retains_source_history(workspace_tmp_path):
    store = RunStore(workspace_tmp_path / "identity-link-merge.sqlite3")
    telegram, target_session = _binding(store, "telegram", "bot-1", "1001")
    email, _ = _binding(store, "email", "mailbox-1", "owner@example.test")
    cli, source_session = _binding(store, "cli", "bot-2", "3001")
    webhook, _ = _binding(store, "webhook", "endpoint-1", "sender-1")
    with store.connection() as connection:
        for session_id, content in (
            (target_session, "target history"),
            (source_session, "source history"),
        ):
            connection.execute(
                "INSERT INTO messages(id,session_id,run_id,sequence,role,content,created_at) VALUES(?,?,NULL,1,'user',?,?)",
                (uuid4().hex, session_id, content, utc_now()),
            )
    links = ChannelIdentityLinks(store)
    target_link = links.create_link((telegram, email), telegram)
    source_link = links.create_link((cli, webhook), cli)

    result = links.merge_links(target_link, source_link)

    assert result == {
        "target_link_id": target_link,
        "source_link_id": source_link,
        "merged_bindings": 2,
        "shared_session_id": target_session,
        "retained_source_session_id": source_session,
    }
    bindings = {item["id"]: item for item in links.list_bindings()}
    assert {
        bindings[binding_id]["identity_link_id"] for binding_id in (telegram, email, cli, webhook)
    } == {target_link}
    assert {
        bindings[binding_id]["session_id"] for binding_id in (telegram, email, cli, webhook)
    } == {target_session}
    with store.connection() as connection:
        source_messages = connection.execute(
            "SELECT content FROM messages WHERE session_id=?", (source_session,)
        ).fetchall()
        target_messages = connection.execute(
            "SELECT content FROM messages WHERE session_id=?", (target_session,)
        ).fetchall()
        source_link_row = connection.execute(
            "SELECT revoked_at FROM channel_identity_links WHERE id=?", (source_link,)
        ).fetchone()
        events = connection.execute(
            "SELECT link_id,action FROM channel_identity_link_events WHERE link_id IN (?,?)",
            (target_link, source_link),
        ).fetchall()
    assert [row["content"] for row in source_messages] == ["source history"]
    assert [row["content"] for row in target_messages] == ["target history"]
    assert source_link_row["revoked_at"] is not None
    assert {(row["link_id"], row["action"]) for row in events} >= {
        (target_link, "members_merged"),
        (source_link, "merged_into"),
    }


def test_merge_rejects_same_group_unauthorized_members_and_channel_collisions(workspace_tmp_path):
    store = RunStore(workspace_tmp_path / "identity-link-merge-rejected.sqlite3")
    target_telegram, _ = _binding(store, "telegram", "bot-1", "1001")
    target_email, _ = _binding(store, "email", "mailbox-1", "owner@example.test")
    source_cli, _ = _binding(store, "cli", "bot-2", "3001")
    source_webhook, _ = _binding(store, "webhook", "endpoint-1", "sender-1")
    source_telegram, _ = _binding(store, "telegram", "bot-3", "1002")
    links = ChannelIdentityLinks(store)
    target = links.create_link((target_telegram, target_email), target_telegram)
    source = links.create_link((source_cli, source_webhook), source_cli)

    with pytest.raises(ValueError, match="different active"):
        links.merge_links(target, target)
    with store.connection() as connection:
        connection.execute("UPDATE channel_bindings SET authorized=0 WHERE id=?", (source_webhook,))
    with pytest.raises(ValueError, match="currently authorized"):
        links.merge_links(target, source)
    with store.connection() as connection:
        connection.execute("UPDATE channel_bindings SET authorized=1 WHERE id=?", (source_webhook,))
        connection.execute(
            "UPDATE channel_bindings SET identity_link_id=?,session_id=(SELECT shared_session_id FROM channel_identity_links WHERE id=?) WHERE id=?",
            (source, source, source_telegram),
        )
    with pytest.raises(ValueError, match="only one identity from each channel"):
        links.merge_links(target, source)
    with store.connection() as connection:
        assignments = connection.execute(
            "SELECT id,identity_link_id FROM channel_bindings WHERE id IN (?,?,?)",
            (source_cli, source_webhook, source_telegram),
        ).fetchall()
        source_link = connection.execute(
            "SELECT revoked_at FROM channel_identity_links WHERE id=?", (source,)
        ).fetchone()
    assert {row["identity_link_id"] for row in assignments} == {source}
    assert source_link["revoked_at"] is None


@pytest.mark.parametrize(
    "channels,authorized,linked,same_channel",
    [
        (("telegram", "email"), (True, False), (None, None), False),
        (("telegram", "telegram"), (True, True), (None, None), True),
        (("telegram", "email"), (True, True), ("existing", None), False),
    ],
)
def test_link_rejects_untrusted_or_ambiguous_bindings(
    workspace_tmp_path, channels, authorized, linked, same_channel
):
    store = RunStore(workspace_tmp_path / "identity-links-rejected.sqlite3")
    first, _ = _binding(store, channels[0], "account-1", "identity-1")
    second, _ = _binding(store, channels[1], "account-2", "identity-2")
    if not authorized[1]:
        with store.connection() as connection:
            connection.execute("UPDATE channel_bindings SET authorized=0 WHERE id=?", (second,))
    if linked[0] is not None:
        now = utc_now()
        with store.connection() as connection:
            connection.execute(
                "INSERT INTO channel_identity_links(id,shared_session_id,created_at) VALUES('existing',(SELECT session_id FROM channel_bindings WHERE id=?),?)",
                (first, now),
            )
            connection.execute(
                "UPDATE channel_bindings SET identity_link_id='existing' WHERE id=?", (first,)
            )
    if same_channel or not all(authorized) or linked[0] is not None:
        with pytest.raises(ValueError):
            ChannelIdentityLinks(store).create_link((first, second), first)
    else:
        pytest.fail("test case must represent an invalid link")


def test_link_requires_selected_history_binding_to_be_a_member(workspace_tmp_path):
    store = RunStore(workspace_tmp_path / "identity-links-history.sqlite3")
    first, _ = _binding(store, "telegram", "bot", "one")
    second, _ = _binding(store, "email", "mailbox", "two")
    with pytest.raises(ValueError, match="choose whose history"):
        ChannelIdentityLinks(store).create_link((first, second), "unrelated")


def test_schema_20_database_migrates_identity_link_tables_without_losing_bindings(
    workspace_tmp_path,
):
    database = workspace_tmp_path / "identity-links-upgrade.sqlite3"
    store = RunStore(database)
    binding_id, _ = _binding(store, "telegram", "bot-1", "user-1")
    with store.connection() as connection:
        connection.execute("DROP TABLE channel_identity_link_events")
        connection.execute("DROP TABLE channel_identity_links")
        connection.execute("DROP INDEX channel_bindings_identity_link_idx")
        connection.execute("ALTER TABLE channel_bindings DROP COLUMN identity_link_id")
        connection.execute("PRAGMA user_version=20")

    upgraded = RunStore(database)
    with upgraded.connection() as connection:
        version = connection.execute("PRAGMA user_version").fetchone()[0]
        tables = {
            row["name"]
            for row in connection.execute(
                "SELECT name FROM sqlite_master WHERE type='table'"
            ).fetchall()
        }
        binding = connection.execute(
            "SELECT id FROM channel_bindings WHERE id=?", (binding_id,)
        ).fetchone()
        columns = {row["name"] for row in connection.execute("PRAGMA table_info(channel_bindings)")}
        indexes = {row["name"] for row in connection.execute("PRAGMA index_list(channel_bindings)")}
    assert version == DATABASE_SCHEMA_VERSION
    assert {"channel_identity_links", "channel_identity_link_events"} <= tables
    assert binding["id"] == binding_id
    assert "identity_link_id" in columns
    assert "channel_bindings_identity_link_idx" in indexes


def test_schema_21_identity_link_audit_table_migrates_for_member_additions_and_merges(
    workspace_tmp_path,
):
    database = workspace_tmp_path / "identity-link-events-upgrade.sqlite3"
    store = RunStore(database)
    first, session_id = _binding(store, "telegram", "bot", "1001")
    second, _ = _binding(store, "email", "mailbox", "owner@example.test")
    link_id = ChannelIdentityLinks(store).create_link((first, second), first)
    with store.connection() as connection:
        connection.execute(
            "ALTER TABLE channel_identity_link_events RENAME TO channel_identity_link_events_v22"
        )
        connection.execute(
            """CREATE TABLE channel_identity_link_events (
                   id TEXT PRIMARY KEY,
                   link_id TEXT NOT NULL,
                   action TEXT NOT NULL CHECK(action IN ('created','revoked')),
                   details TEXT NOT NULL,
                   created_at TEXT NOT NULL
               )"""
        )
        connection.execute(
            "INSERT INTO channel_identity_link_events SELECT * FROM channel_identity_link_events_v22"
        )
        connection.execute("DROP TABLE channel_identity_link_events_v22")
        connection.execute("PRAGMA user_version=21")

    upgraded = RunStore(database)
    with upgraded.connection() as connection:
        events = connection.execute(
            "SELECT action FROM channel_identity_link_events WHERE link_id=?", (link_id,)
        ).fetchall()
        table_sql = connection.execute(
            "SELECT sql FROM sqlite_master WHERE name='channel_identity_link_events'"
        ).fetchone()["sql"]
        saved_link = connection.execute(
            "SELECT shared_session_id FROM channel_identity_links WHERE id=?", (link_id,)
        ).fetchone()
    assert [row["action"] for row in events] == ["created"]
    assert all(action in table_sql for action in ("member_added", "members_merged", "merged_into"))
    assert saved_link["shared_session_id"] == session_id
