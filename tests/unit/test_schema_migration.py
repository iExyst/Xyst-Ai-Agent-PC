import hashlib
import json
import os
import sqlite3
import subprocess
import sys
from pathlib import Path

import pytest
from xaa.runtime.task_graph import TaskDefinition
from xaa.storage.backup_bundle import create_backup_bundle, restore_backup_bundle
from xaa.storage.mcp import MCPRegistry, MCPServerSpec
from xaa.storage.openai_files import OpenAIFileStore
from xaa.storage.restore import restore_database
from xaa.storage.runs import DATABASE_SCHEMA_VERSION, RunStore, utc_now
from xaa.storage.schedules import ScheduleStore, parse_local_time
from xaa.storage.skills import SkillConflict, SkillDraft, SkillStore
from xaa.storage.tasks import TaskStore


def test_schema_fifty_five_adds_webhook_route_and_delivery_tables(workspace_tmp_path):
    database = workspace_tmp_path / "schema-fifty-five-webhook-routes.sqlite3"
    store = RunStore(database)
    with store.connection() as connection:
        connection.execute("DROP TABLE webhook_deliveries")
        connection.execute("DROP TABLE webhook_routes")
        connection.execute("PRAGMA user_version=55")

    migrated = RunStore(database)
    with migrated.connection() as connection:
        tables = {
            row["name"]
            for row in connection.execute("SELECT name FROM sqlite_master WHERE type='table'")
        }
        assert {"webhook_routes", "webhook_deliveries"}.issubset(tables)
        assert connection.execute("PRAGMA user_version").fetchone()[0] == DATABASE_SCHEMA_VERSION
        assert connection.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
        assert connection.execute("PRAGMA foreign_key_check").fetchall() == []
    run_id = migrated.create_run(
        objective="Callback migration recovery",
        acceptance_criteria=[],
        workspace=None,
        mode="observe",
        model=None,
    )["id"]
    now = utc_now()
    with migrated.connection() as connection:
        connection.execute(
            "INSERT INTO webhook_deliveries "
            "(id,run_id,route_id,event_id,callback_url,state,created_at,updated_at) "
            "VALUES(?,?,?,?,?,'sending',?,?)",
            (
                "interrupted-callback",
                run_id,
                "alerts",
                "event-1",
                "https://callback.example.test/",
                now,
                now,
            ),
        )
    recovered = RunStore(database)
    with recovered.connection() as connection:
        delivery = connection.execute(
            "SELECT state,error FROM webhook_deliveries WHERE run_id=?", (run_id,)
        ).fetchone()
    assert delivery["state"] == "unknown"
    assert "Process stopped" in delivery["error"]


def test_schema_fifty_six_adds_webhook_delivery_reconciliation_without_losing_state(
    workspace_tmp_path,
):
    database = workspace_tmp_path / "schema-fifty-six-webhook-reconciliation.sqlite3"
    store = RunStore(database)
    run_id = store.create_run(
        objective="Keep an uncertain callback",
        acceptance_criteria=[],
        workspace=None,
        mode="observe",
        model=None,
    )["id"]
    now = utc_now()
    saved_payload = '{"event_id":"event-7","run_id":"run-7","text":"Saved reply"}'
    saved_digest = hashlib.sha256(saved_payload.encode()).hexdigest()
    with store.connection() as connection:
        connection.execute(
            "INSERT INTO webhook_deliveries "
            "(id,run_id,route_id,event_id,callback_url,state,payload,payload_sha256,created_at,updated_at) "
            "VALUES(?,?,?,?,?,'unknown',?,?,?,?)",
            (
                "uncertain-56",
                run_id,
                "alerts",
                "event-7",
                "https://callback.example.test/",
                saved_payload,
                saved_digest,
                now,
                now,
            ),
        )
        connection.execute("ALTER TABLE webhook_deliveries DROP COLUMN resolution")
        connection.execute("ALTER TABLE webhook_deliveries DROP COLUMN resolved_at")
        connection.execute("PRAGMA user_version=56")

    migrated = RunStore(database)
    with migrated.connection() as connection:
        delivery = connection.execute(
            "SELECT state,payload,payload_sha256,resolution,resolved_at "
            "FROM webhook_deliveries WHERE run_id=?",
            (run_id,),
        ).fetchone()
        assert connection.execute("PRAGMA user_version").fetchone()[0] == DATABASE_SCHEMA_VERSION
        assert connection.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
        assert connection.execute("PRAGMA foreign_key_check").fetchall() == []
    assert delivery["state"] == "unknown"
    assert delivery["payload"] == saved_payload
    assert delivery["payload_sha256"] == saved_digest
    assert delivery["resolution"] is None
    assert delivery["resolved_at"] is None


def test_schema_fifty_seven_adds_session_parent_link_without_losing_sessions(workspace_tmp_path):
    database = workspace_tmp_path / "schema-fifty-seven-session-parent.sqlite3"
    store = RunStore(database)
    now = utc_now()
    with store.connection() as connection:
        connection.execute(
            "INSERT INTO sessions(id,channel,account_id,title,created_at,updated_at) "
            "VALUES('legacy-session','cli','local-user','Legacy',?,?)",
            (now, now),
        )
        connection.execute("DROP TRIGGER sessions_runtime_revision_update")
        connection.execute("ALTER TABLE sessions DROP COLUMN parent_session_id")
        connection.execute("ALTER TABLE sessions DROP COLUMN ended_at")
        connection.execute("ALTER TABLE sessions DROP COLUMN end_reason")
        connection.execute("PRAGMA user_version=57")

    migrated = RunStore(database)
    with migrated.connection() as connection:
        session = connection.execute(
            "SELECT id,title,parent_session_id,ended_at,end_reason "
            "FROM sessions WHERE id='legacy-session'"
        ).fetchone()
        assert tuple(session) == ("legacy-session", "Legacy", None, None, None)
        assert connection.execute("PRAGMA user_version").fetchone()[0] == DATABASE_SCHEMA_VERSION
        assert connection.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
        assert connection.execute("PRAGMA foreign_key_check").fetchall() == []


def test_schema_sixty_adds_unread_sidebar_flag_without_losing_metadata(
    workspace_tmp_path,
):
    database = workspace_tmp_path / "schema-sixty-session-sidebar.sqlite3"
    store = RunStore(database)
    now = utc_now()
    with store.connection() as connection:
        connection.execute(
            "INSERT INTO sessions(id,channel,account_id,title,created_at,updated_at,ended_at,end_reason) "
            "VALUES('sidebar-session','cli','local-user','Saved title',?,?,?,?)",
            (now, now, now, "finished"),
        )
        connection.execute("DROP TRIGGER sessions_runtime_revision_update")
        for column in ("pinned", "archived", "hidden", "unread"):
            connection.execute(f"ALTER TABLE sessions DROP COLUMN {column}")
        connection.execute("PRAGMA user_version=60")

    migrated = RunStore(database)
    with migrated.connection() as connection:
        session = connection.execute(
            "SELECT title,ended_at,end_reason,pinned,archived,hidden,unread FROM sessions "
            "WHERE id='sidebar-session'"
        ).fetchone()
        assert tuple(session) == ("Saved title", now, "finished", 0, 0, 0, 0)
        assert connection.execute("PRAGMA user_version").fetchone()[0] == DATABASE_SCHEMA_VERSION
        assert connection.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
        assert connection.execute("PRAGMA foreign_key_check").fetchall() == []


def test_schema_sixty_one_adds_session_mutation_identity_and_revision_triggers(
    workspace_tmp_path,
):
    database = workspace_tmp_path / "schema-sixty-one-session-snapshot.sqlite3"
    store = RunStore(database)
    now = utc_now()
    with store.connection() as connection:
        connection.execute(
            "INSERT INTO sessions(id,channel,account_id,title,created_at,updated_at) "
            "VALUES('snapshot-legacy','cli','local-user','Saved title',?,?)",
            (now, now),
        )
        for trigger in (
            "sessions_runtime_generation_insert",
            "sessions_runtime_revision_update",
            "messages_runtime_revision_insert",
            "messages_runtime_revision_update",
            "messages_runtime_revision_delete",
            "session_message_archive_revision_insert",
            "session_message_archive_revision_update",
            "session_message_archive_revision_delete",
        ):
            connection.execute(f"DROP TRIGGER {trigger}")
        connection.execute("ALTER TABLE sessions DROP COLUMN runtime_revision")
        connection.execute("ALTER TABLE sessions DROP COLUMN runtime_generation")
        connection.execute("PRAGMA user_version=61")

    migrated = RunStore(database)
    with migrated.connection() as connection:
        session = connection.execute(
            "SELECT title,runtime_revision,runtime_generation FROM sessions "
            "WHERE id='snapshot-legacy'"
        ).fetchone()
        assert session["title"] == "Saved title"
        assert session["runtime_revision"] == 0
        assert len(session["runtime_generation"]) == 32
        generation = session["runtime_generation"]
        connection.execute("UPDATE sessions SET title='Changed title' WHERE id='snapshot-legacy'")
        connection.execute(
            "INSERT INTO messages(id,session_id,sequence,role,content,created_at) "
            "VALUES('snapshot-legacy:1','snapshot-legacy',1,'user','hello',?)",
            (now,),
        )
        updated = connection.execute(
            "SELECT runtime_revision,runtime_generation FROM sessions WHERE id='snapshot-legacy'"
        ).fetchone()
        assert tuple(updated) == (2, generation)
        assert connection.execute("PRAGMA user_version").fetchone()[0] == DATABASE_SCHEMA_VERSION
        assert connection.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
        assert connection.execute("PRAGMA foreign_key_check").fetchall() == []


def test_pending_webhook_retry_recovers_to_unknown_after_process_restart(workspace_tmp_path):
    database = workspace_tmp_path / "webhook-pending-retry-recovery.sqlite3"
    store = RunStore(database)
    run_id = store.create_run(
        objective="Recover explicit webhook retry",
        acceptance_criteria=[],
        workspace=None,
        mode="observe",
        model=None,
    )["id"]
    now = utc_now()
    with store.connection() as connection:
        connection.execute(
            "INSERT INTO webhook_deliveries "
            "(id,run_id,route_id,event_id,callback_url,state,payload,payload_sha256,"
            "resolution,resolved_at,created_at,updated_at) "
            "VALUES(?,?,?,?,?,'pending',?,?,?,?,?,?)",
            (
                "interrupted-owner-retry",
                run_id,
                "alerts",
                "event-9",
                "https://callback.example.test/",
                '{"event_id":"event-9","text":"Approved reply"}',
                "a" * 64,
                "confirmed_not_delivered",
                now,
                now,
                now,
            ),
        )

    recovered = RunStore(database)
    with recovered.connection() as connection:
        delivery = connection.execute(
            "SELECT state,error,resolution,resolved_at FROM webhook_deliveries WHERE run_id=?",
            (run_id,),
        ).fetchone()
    assert delivery["state"] == "unknown"
    assert "interrupted" in delivery["error"]
    assert delivery["resolution"] == "confirmed_not_delivered"
    assert delivery["resolved_at"] == now


def test_schema_fifty_two_adds_local_files_table_without_losing_history(workspace_tmp_path):
    database = workspace_tmp_path / "schema-fifty-two-openai-files.sqlite3"
    store = RunStore(database)
    run = store.create_run(
        objective="Keep run history while adding local uploaded files",
        acceptance_criteria=["Preserve run and event data"],
        workspace=None,
        mode="observe",
        model=None,
    )
    events = store.list_events(run["id"])
    with store.connection() as connection:
        connection.execute("DROP TABLE openai_files")
        connection.execute("PRAGMA user_version=52")

    migrated = RunStore(database)
    assert migrated.get_run(run["id"]) == run
    assert migrated.list_events(run["id"]) == events
    file = OpenAIFileStore(migrated).create(
        filename="retained.txt", media_type="text/plain", content=b"migration test"
    )
    with migrated.connection() as connection:
        assert connection.execute("PRAGMA user_version").fetchone()[0] == DATABASE_SCHEMA_VERSION
        assert connection.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
        assert connection.execute("PRAGMA foreign_key_check").fetchall() == []
    stored = OpenAIFileStore(migrated).content(file["id"])
    assert stored is not None and stored[1] == b"migration test"


def test_schema_adds_schedule_delivery_error_without_losing_outbox(workspace_tmp_path):
    database = workspace_tmp_path / "schedule-delivery-error.sqlite3"
    store = RunStore(database)
    schedule = ScheduleStore(store).create(
        name="Delivery error migration",
        job_id="d1e2f3a4b5c6",
        objective="Keep delivery diagnostics across migration.",
        acceptance_criteria=[],
        workspace=None,
        model=None,
        start_at=parse_local_time("2030-01-01T12:00:00"),
        frequency="daily",
        schedule_display="daily at 12:00",
        timezone="UTC",
        missed_run_policy="skip",
        max_iterations=2,
        max_seconds=60,
    )
    execution_id = "delivery-migration-execution"
    now = utc_now()
    with store.connection() as connection:
        connection.execute(
            "INSERT INTO schedule_executions "
            "(id,schedule_id,occurrence_id,run_id,state,delivery_evidence,created_at,completed_at) "
            "VALUES (?,?,?,NULL,'failed','failed',?,?)",
            (execution_id, schedule["id"], "delivery-migration-occurrence", now, now),
        )
        connection.execute(
            "INSERT INTO schedule_deliveries "
            "(execution_id,account_id,external_identity,chat_id,state,delivery_error,created_at,updated_at) "
            "VALUES (?,?,?,?,?,?,?,?)",
            (
                execution_id,
                "telegram:fixture",
                "fixture-user",
                "fixture-chat",
                "failed",
                "Telegram rejected the request.",
                now,
                now,
            ),
        )
        connection.execute("ALTER TABLE schedule_deliveries DROP COLUMN delivery_error")
        connection.execute("PRAGMA user_version=53")

    migrated = RunStore(database)
    with migrated.connection() as connection:
        columns = {
            row["name"] for row in connection.execute("PRAGMA table_info(schedule_deliveries)")
        }
        delivery = connection.execute(
            "SELECT state,external_identity FROM schedule_deliveries WHERE execution_id=?",
            (execution_id,),
        ).fetchone()
        assert "delivery_error" in columns
        assert connection.execute("PRAGMA user_version").fetchone()[0] == DATABASE_SCHEMA_VERSION
        assert delivery["state"] == "failed"
        assert delivery["external_identity"] == "fixture-user"
        assert connection.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
        assert connection.execute("PRAGMA foreign_key_check").fetchall() == []


def test_schema_fifty_four_adds_delivery_verification_without_guessing_history(
    workspace_tmp_path,
):
    database = workspace_tmp_path / "schedule-delivery-verification.sqlite3"
    store = RunStore(database)
    schedule = ScheduleStore(store).create(
        name="Delivery verification migration",
        job_id="d1e2f3a4b5c7",
        objective="Keep delivery evidence without guessing old outcomes.",
        acceptance_criteria=[],
        workspace=None,
        model=None,
        start_at=parse_local_time("2030-01-01T12:00:00"),
        frequency="daily",
        schedule_display="daily at 12:00",
        timezone="UTC",
        missed_run_policy="skip",
        max_iterations=2,
        max_seconds=60,
    )
    now = utc_now()
    with store.connection() as connection:
        for execution_id, occurrence_id in (
            ("verified-history", "verified-occurrence"),
            ("ambiguous-history", "ambiguous-occurrence"),
        ):
            connection.execute(
                "INSERT INTO schedule_executions "
                "(id,schedule_id,occurrence_id,run_id,state,delivery_evidence,created_at,completed_at) "
                "VALUES (?,?,?,NULL,'completed','delivered',?,?)",
                (execution_id, schedule["id"], occurrence_id, now, now),
            )
        connection.execute(
            "INSERT INTO schedule_deliveries "
            "(execution_id,account_id,external_identity,chat_id,state,message_id,created_at,updated_at) "
            "VALUES ('verified-history','ntfy:fixture','fixture-topic','fixture-topic','sent','ntfy-id',?,?)",
            (now, now),
        )
        connection.execute(
            "INSERT INTO schedule_deliveries "
            "(execution_id,account_id,external_identity,chat_id,state,message_id,created_at,updated_at) "
            "VALUES ('ambiguous-history','ntfy:fixture','fixture-topic','fixture-topic','sent',NULL,?,?)",
            (now, now),
        )
        connection.execute("ALTER TABLE schedule_deliveries DROP COLUMN delivery_verified")
        connection.execute("PRAGMA user_version=54")

    migrated = RunStore(database)
    with migrated.connection() as connection:
        columns = {
            row["name"] for row in connection.execute("PRAGMA table_info(schedule_deliveries)")
        }
        deliveries = {
            row["execution_id"]: row["delivery_verified"]
            for row in connection.execute(
                "SELECT execution_id,delivery_verified FROM schedule_deliveries"
            )
        }
        assert "delivery_verified" in columns
        assert deliveries == {"verified-history": 1, "ambiguous-history": None}
        assert connection.execute("PRAGMA user_version").fetchone()[0] == DATABASE_SCHEMA_VERSION
        assert connection.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
        assert connection.execute("PRAGMA foreign_key_check").fetchall() == []


def test_schema_forty_eight_adds_ntfy_delivery_journal_without_data_loss(workspace_tmp_path):
    database = workspace_tmp_path / "schema-forty-eight-ntfy.sqlite3"
    store = RunStore(database)
    run = store.create_run(
        objective="Preserve existing history when adding the ntfy delivery journal",
        acceptance_criteria=["Keep existing events"],
        workspace=None,
        mode="observe",
        model=None,
    )
    events = store.list_events(run["id"])
    with store.connection() as connection:
        connection.execute("DROP TABLE ntfy_messages")
        connection.execute("PRAGMA user_version=48")

    migrated = RunStore(database)
    assert migrated.get_run(run["id"]) == run
    assert migrated.list_events(run["id"]) == events
    with migrated.connection() as connection:
        columns = {row["name"] for row in connection.execute("PRAGMA table_info(ntfy_messages)")}
        assert {"account_id", "message_id", "run_id", "delivery_state"} <= columns
        assert connection.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='ntfy_delivery_reconciliations'"
        ).fetchone()
        assert connection.execute("PRAGMA user_version").fetchone()[0] == DATABASE_SCHEMA_VERSION
        assert connection.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
        assert connection.execute("PRAGMA foreign_key_check").fetchall() == []


def test_schema_forty_two_adds_docker_session_journal_without_data_loss(workspace_tmp_path):
    database = workspace_tmp_path / "schema-forty-two-docker-sessions.sqlite3"
    store = RunStore(database)
    run = store.create_run(
        objective="Preserve a run when adding Docker session recovery",
        acceptance_criteria=["Retain existing run history"],
        workspace=None,
        mode="observe",
        model=None,
    )
    run_events = store.list_events(run["id"])

    with store.connection() as connection:
        connection.execute("DROP TABLE docker_sessions")
        connection.execute("PRAGMA user_version=42")
        assert connection.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
        assert connection.execute("PRAGMA foreign_key_check").fetchall() == []

    migrated = RunStore(database)
    assert migrated.get_run(run["id"]) == run
    assert migrated.list_events(run["id"]) == run_events
    owner = migrated.acquire_lease(run["id"], "schema-migration")
    assert owner is not None

    from xaa.storage.docker_sessions import DockerSessionJournal

    session = DockerSessionJournal(migrated).reserve(
        run["id"],
        owner,
        task_id=None,
        profile_sha256="a" * 64,
        image_reference="python:3.12-slim@sha256:" + "b" * 64,
    )
    assert session.state == "reserved"
    with migrated.connection() as connection:
        assert connection.execute("PRAGMA user_version").fetchone()[0] == DATABASE_SCHEMA_VERSION
        assert connection.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
        assert connection.execute("PRAGMA foreign_key_check").fetchall() == []
        assert (
            connection.execute(
                "SELECT state FROM docker_sessions WHERE id=?", (session.id,)
            ).fetchone()[0]
            == "reserved"
        )


def test_schema_forty_four_preserves_listener_settings_when_adding_tls_paths(
    workspace_tmp_path,
):
    database = workspace_tmp_path / "schema-forty-four-listener-tls.sqlite3"
    store = RunStore(database)
    with store.connection() as connection:
        connection.execute(
            "UPDATE a2a_listener_settings SET enabled=1,bind_address='127.0.0.1',"
            "port=9876,allow_network=0 WHERE id=1"
        )
        connection.execute("ALTER TABLE a2a_listener_settings DROP COLUMN tls_cert_path")
        connection.execute("ALTER TABLE a2a_listener_settings DROP COLUMN tls_key_path")
        connection.execute("PRAGMA user_version=44")

    migrated = RunStore(database)
    with migrated.connection() as connection:
        settings = connection.execute("SELECT * FROM a2a_listener_settings WHERE id=1").fetchone()
        assert settings is not None
        assert settings["enabled"] == 1
        assert settings["bind_address"] == "127.0.0.1"
        assert settings["port"] == 9876
        assert settings["allow_network"] == 0
        assert settings["tls_cert_path"] is None
        assert settings["tls_key_path"] is None
        assert connection.execute("PRAGMA user_version").fetchone()[0] == DATABASE_SCHEMA_VERSION
        assert connection.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
        assert connection.execute("PRAGMA foreign_key_check").fetchall() == []


def test_schema_forty_five_adds_a2a_outbound_tables_without_losing_run_history(
    workspace_tmp_path,
):
    database = workspace_tmp_path / "schema-forty-five-a2a-outbound.sqlite3"
    store = RunStore(database)
    run = store.create_run(
        objective="Preserve run history when adding A2A outbound peers",
        acceptance_criteria=["Keep existing events"],
        workspace=None,
        mode="observe",
        model=None,
    )
    events = store.list_events(run["id"])
    with store.connection() as connection:
        connection.execute("DROP TABLE a2a_outbound_tasks")
        connection.execute("DROP TABLE a2a_outbound_peers")
        connection.execute("PRAGMA user_version=45")

    migrated = RunStore(database)
    assert migrated.get_run(run["id"]) == run
    assert migrated.list_events(run["id"]) == events
    with migrated.connection() as connection:
        peer_columns = {
            row["name"] for row in connection.execute("PRAGMA table_info(a2a_outbound_peers)")
        }
        task_columns = {
            row["name"] for row in connection.execute("PRAGMA table_info(a2a_outbound_tasks)")
        }
        assert {"id", "name", "agent_card_url", "created_at"}.issubset(peer_columns)
        assert {
            "peer_id",
            "idempotency_key",
            "payload_digest",
            "remote_task_json",
            "cancel_state",
            "cancel_error",
        }.issubset(task_columns)
        assert connection.execute("PRAGMA user_version").fetchone()[0] == DATABASE_SCHEMA_VERSION
        assert connection.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
        assert connection.execute("PRAGMA foreign_key_check").fetchall() == []


def test_schema_forty_one_adds_original_artifact_filename_without_data_loss(workspace_tmp_path):
    database = workspace_tmp_path / "schema-forty-artifact-filename.sqlite3"
    store = RunStore(database)
    run = store.create_run(
        objective="Keep an existing attachment",
        acceptance_criteria=[],
        workspace=None,
        mode="observe",
        model=None,
        document_bytes=b"retained attachment bytes",
        document_media_type="application/pdf",
        document_text="Retained attachment text",
    )
    artifact = next(
        item
        for item in store.list_artifacts(run["id"])
        if item["provenance"] == "user.input_document"
    )
    with store.connection() as connection:
        connection.execute("ALTER TABLE artifacts DROP COLUMN original_filename")
        connection.execute("PRAGMA user_version=40")

    migrated = RunStore(database)
    recovered = next(
        item for item in migrated.list_artifacts(run["id"]) if item["id"] == artifact["id"]
    )
    assert recovered["original_filename"] is None
    assert recovered["size_bytes"] == artifact["size_bytes"]
    with migrated.connection() as connection:
        assert connection.execute("PRAGMA user_version").fetchone()[0] == DATABASE_SCHEMA_VERSION
        assert connection.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
        assert connection.execute("PRAGMA foreign_key_check").fetchall() == []


def test_schema_forty_one_adds_task_scoped_specialist_memory_snapshots(workspace_tmp_path):
    database = workspace_tmp_path / "schema-forty-one-specialist-memory.sqlite3"
    store = RunStore(database)
    run = store.create_run(
        objective="Keep a queued specialist task",
        acceptance_criteria=[],
        workspace=None,
        mode="observe",
        model=None,
    )
    owner = store.acquire_lease(run["id"], "migration-fixture")
    TaskStore(store).save_plan(
        run["id"], owner, [TaskDefinition(id="research", objective="Research")]
    )
    with store.connection() as connection:
        connection.execute("DROP TABLE task_identity_memories")
        connection.execute("PRAGMA user_version=41")

    migrated = RunStore(database)
    assert TaskStore(migrated).records(run["id"])[0]["objective"] == "Research"
    assert TaskStore(migrated).identity_memory(run["id"], "research") == []
    with migrated.connection() as connection:
        assert connection.execute("PRAGMA user_version").fetchone()[0] == DATABASE_SCHEMA_VERSION
        assert connection.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
        assert connection.execute("PRAGMA foreign_key_check").fetchall() == []


def test_v1_tool_journal_migrates_without_changing_approval_references(workspace_tmp_path):
    database = workspace_tmp_path / "legacy.sqlite3"
    store = RunStore(database)
    run = store.create_run(
        objective="Legacy",
        acceptance_criteria=[],
        workspace=None,
        mode="observe",
        model=None,
        document_bytes=b"schema one attachment",
        document_media_type="application/pdf",
        document_text="schema one extracted text",
    )
    run_id = run["id"]
    attachment = next(
        item for item in store.list_artifacts(run_id) if item["provenance"] == "user.input_document"
    )
    owner = store.acquire_lease(run_id, "legacy-planner")
    TaskStore(store).save_plan(
        run_id, owner, [TaskDefinition(id="legacy-task", objective="Keep legacy task")]
    )
    schedule = ScheduleStore(store).create(
        objective="Keep legacy schedule",
        acceptance_criteria=[],
        workspace=None,
        model="fixture/model",
        start_at=parse_local_time("2030-01-02T12:00"),
        frequency="daily",
        timezone="UTC",
        missed_run_policy="skip",
        max_iterations=4,
        max_seconds=60,
    )
    with store.connection() as connection:
        # The initial committed store supported schema 3. Reconstruct its v1 core
        # tables by reversing v2's provider_call_id and v3's conversation index,
        # then remove tables and columns introduced in later schema versions.
        legacy_v3_tables = {
            "runs",
            "run_limits",
            "run_checks",
            "run_events",
            "sessions",
            "messages",
            "tasks",
            "task_dependencies",
            "task_leases",
            "tool_calls",
            "artifacts",
            "approvals",
            "memories",
            "skills",
            "skill_versions",
            "schedules",
            "schedule_executions",
            "channel_bindings",
            "provider_profiles",
        }
        connection.execute("PRAGMA foreign_keys=OFF")
        for row in connection.execute(
            "SELECT name FROM sqlite_master WHERE type='trigger'"
        ).fetchall():
            connection.execute(f'DROP TRIGGER "{row["name"]}"')
        if connection.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='conversation_fts'"
        ).fetchone():
            connection.execute("DROP TABLE conversation_fts")
        if connection.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='cli_session_fts'"
        ).fetchone():
            connection.execute("DROP TABLE cli_session_fts")
        tables = {
            row["name"]
            for row in connection.execute(
                "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'"
            )
        }
        assert legacy_v3_tables.issubset(tables)
        for table in tables - legacy_v3_tables:
            connection.execute(f'DROP TABLE "{table}"')
        for table, columns in {
            "tasks": (
                "procedure_snapshot",
                "input_artifacts",
                "expected_outputs",
                "identity_instructions",
                "identity_name",
            ),
            "artifacts": ("original_filename",),
            "memories": ("source_uri",),
            "schedules": ("failure_notification_destination", "mode"),
        }.items():
            existing_columns = {
                row["name"] for row in connection.execute(f'PRAGMA table_info("{table}")')
            }
            for column in columns:
                if column in existing_columns:
                    connection.execute(f'ALTER TABLE "{table}" DROP COLUMN "{column}"')
        connection.execute("DROP INDEX tool_calls_run_provider_idx")
        connection.execute("ALTER TABLE tool_calls DROP COLUMN provider_call_id")
        connection.execute("PRAGMA user_version=1")
        now = utc_now()
        connection.execute(
            "INSERT INTO tool_calls VALUES (?,NULL,?,?,?,?,?,'completed',?,NULL,?,?)",
            (
                "legacy-call",
                run_id,
                "read",
                "1",
                "{}",
                "legacy-action",
                json.dumps({"content": "legacy evidence"}),
                now,
                now,
            ),
        )
        connection.execute(
            "INSERT INTO approvals VALUES (?,?,?,'workspace.read','Legacy action',NULL,NULL,NULL,?)",
            ("approval", run_id, "legacy-call", now),
        )
        store.record_event(
            connection, run_id, "tool.completed", {"call_id": "legacy-call", "internal": False}
        )
    portable_bundle = create_backup_bundle(store)
    portable_database = restore_backup_bundle(
        portable_bundle, workspace_tmp_path / "portable-restored"
    )
    snapshot = store.backup()
    destination = workspace_tmp_path / "restored" / "runs.sqlite3"
    restore_database(snapshot, destination)
    for database in (store.path, destination, portable_database):
        migrated = RunStore(database)
        assert migrated.get_run(run_id)["objective"] == "Legacy"
        assert migrated.conversation_messages(run_id) == [
            {
                "role": "tool",
                "tool_call_id": "legacy-call",
                "content": '{"content": "legacy evidence"}',
            }
        ]
        assert TaskStore(migrated).records(run_id)[0]["objective"] == "Keep legacy task"
        assert ScheduleStore(migrated).get(schedule["id"])["objective"] == "Keep legacy schedule"
        migrated_attachment = migrated.get_artifact(attachment["id"])
        assert migrated_attachment is not None
        assert migrated_attachment["original_filename"] is None
        if database in {store.path, portable_database}:
            assert (
                database.parent / "artifacts" / migrated_attachment["storage_key"]
            ).read_bytes() == b"schema one attachment"
        with migrated.connection() as connection:
            assert (
                connection.execute("PRAGMA user_version").fetchone()[0] == DATABASE_SCHEMA_VERSION
            )
            row = connection.execute("SELECT id,provider_call_id FROM tool_calls").fetchone()
            assert tuple(row) == ("legacy-call", "legacy-call")
            assert (
                connection.execute("SELECT tool_call_id FROM approvals").fetchone()[0]
                == "legacy-call"
            )
            tables = {
                row["name"]
                for row in connection.execute("SELECT name FROM sqlite_master WHERE type='table'")
            }
            assert {
                "specialist_profiles",
                "mcp_servers",
                "telegram_bots",
                "email_mailboxes",
                "idempotent_run_requests",
                "task_identity_memories",
            }.issubset(tables)
            assert connection.execute("PRAGMA foreign_key_check").fetchall() == []
            assert connection.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
        second = migrated.create_run(
            objective="New run", acceptance_criteria=[], workspace=None, mode="observe", model=None
        )["id"]
        token = migrated.acquire_lease(second, "worker")
        assert migrated.record_tool_intent(
            second,
            token,
            call_id="legacy-call",
            tool="read",
            version="1",
            arguments={},
            idempotency_key="new-action",
        )
        assert migrated.unresolved_tool_calls(second)[0]["id"] == "legacy-call"


def test_newer_database_is_refused_without_resetting_version(workspace_tmp_path):
    store = RunStore(workspace_tmp_path / "future.sqlite3")
    with store.connection() as connection:
        connection.execute(f"PRAGMA user_version={DATABASE_SCHEMA_VERSION + 1}")
    with pytest.raises(RuntimeError, match="newer"):
        RunStore(store.path)
    with store.connection() as connection:
        assert (
            connection.execute("PRAGMA user_version").fetchone()[0] == DATABASE_SCHEMA_VERSION + 1
        )


def test_schema_twenty_five_adds_specialist_input_and_output_contracts(workspace_tmp_path):
    database = workspace_tmp_path / "schema-twenty-five.sqlite3"
    store = RunStore(database)
    run_id = store.create_run(
        objective="Preserve prior tasks",
        acceptance_criteria=[],
        workspace=None,
        mode="observe",
        model=None,
    )["id"]
    token = store.acquire_lease(run_id, "planner")
    TaskStore(store).save_plan(run_id, token, [TaskDefinition(id="old", objective="Old task")])
    with store.connection() as connection:
        connection.execute("ALTER TABLE tasks DROP COLUMN input_artifacts")
        connection.execute("ALTER TABLE tasks DROP COLUMN expected_outputs")
        connection.execute("PRAGMA user_version=25")

    migrated = RunStore(database)
    record = TaskStore(migrated).records(run_id)[0]
    assert record["input_artifacts"] == []
    assert record["expected_outputs"] == []
    with migrated.connection() as connection:
        assert connection.execute("PRAGMA user_version").fetchone()[0] == DATABASE_SCHEMA_VERSION


def test_schema_twenty_six_adds_owner_pinned_procedure_guard(workspace_tmp_path):
    from test_skill_evaluations import draft
    from xaa.storage.skills import SkillStore

    database = workspace_tmp_path / "schema-twenty-six.sqlite3"
    store = RunStore(database)
    skill = SkillStore(store).create(draft())
    with store.connection() as connection:
        connection.execute("DROP TABLE skill_pins")
        connection.execute("PRAGMA user_version=26")

    migrated = RunStore(database)
    skills = SkillStore(migrated)
    assert skills.get(skill["id"])["pinned"] is False
    with migrated.connection() as connection:
        assert connection.execute("PRAGMA user_version").fetchone()[0] == DATABASE_SCHEMA_VERSION
        assert connection.execute("PRAGMA foreign_key_check").fetchall() == []


def test_schema_twenty_seven_preserves_existing_schedule_delivery_target(workspace_tmp_path):
    database = workspace_tmp_path / "schema-twenty-seven-schedule-target.sqlite3"
    store = RunStore(database)
    now = utc_now()
    with store.connection() as connection:
        connection.execute(
            "INSERT INTO schedules (id,objective,recurrence,timezone,missed_run_policy,overlap_policy,enabled,created_at,updated_at) VALUES ('schedule-1','Legacy schedule','{}','UTC','skip','skip',1,?,?)",
            (now, now),
        )
        connection.execute(
            "INSERT INTO schedule_executions (id,schedule_id,occurrence_id,state,created_at) VALUES ('execution-1','schedule-1','occurrence-1','completed',?)",
            (now,),
        )
        connection.execute(
            "INSERT INTO schedule_deliveries (execution_id,account_id,external_identity,chat_id,state,created_at,updated_at) VALUES ('execution-1','42','123','123','pending',?,?)",
            (now, now),
        )
        connection.execute("ALTER TABLE schedules DROP COLUMN failure_notification_destination")
        connection.execute("ALTER TABLE schedule_deliveries DROP COLUMN result_external_identity")
        connection.execute("ALTER TABLE schedule_deliveries DROP COLUMN result_chat_id")
        connection.execute("ALTER TABLE schedule_deliveries DROP COLUMN failure_external_identity")
        connection.execute("ALTER TABLE schedule_deliveries DROP COLUMN failure_chat_id")
        connection.execute("PRAGMA user_version=27")

    migrated = RunStore(database)
    with migrated.connection() as connection:
        schedule = connection.execute(
            "SELECT failure_notification_destination FROM schedules WHERE id='schedule-1'"
        ).fetchone()
        delivery = connection.execute(
            "SELECT result_external_identity,result_chat_id,failure_external_identity,failure_chat_id FROM schedule_deliveries WHERE execution_id='execution-1'"
        ).fetchone()
        assert schedule["failure_notification_destination"] is None
        assert tuple(delivery) == ("123", "123", None, None)
        assert connection.execute("PRAGMA user_version").fetchone()[0] == DATABASE_SCHEMA_VERSION
        assert connection.execute("PRAGMA foreign_key_check").fetchall() == []


def test_schema_fifty_migrates_schedule_names_and_job_identity_without_data_loss(
    workspace_tmp_path,
):
    database = workspace_tmp_path / "schema-fifty-schedule-name.sqlite3"
    store = RunStore(database)
    objective = "Keep this schedule objective intact: " + ("existing schedule details " * 12)
    schedule = ScheduleStore(store).create(
        objective=objective,
        acceptance_criteria=["Retain its scheduled work"],
        workspace=None,
        model="fixture/model",
        start_at=parse_local_time("2030-01-02T12:00"),
        frequency="daily",
        timezone="UTC",
        missed_run_policy="skip",
        max_iterations=4,
        max_seconds=60,
    )
    run = store.create_run(
        objective="Preserve unrelated run history",
        acceptance_criteria=[],
        workspace=None,
        mode="observe",
        model=None,
    )
    events = store.list_events(run["id"])
    with store.connection() as connection:
        row = connection.execute("SELECT * FROM schedules WHERE id=?", (schedule["id"],)).fetchone()
        connection.execute("DROP TABLE schedules")
        connection.execute(
            "CREATE TABLE schedules ("
            "id TEXT PRIMARY KEY,objective TEXT NOT NULL,recurrence TEXT NOT NULL,"
            "mode TEXT NOT NULL DEFAULT 'observe',timezone TEXT NOT NULL,"
            "missed_run_policy TEXT NOT NULL,overlap_policy TEXT NOT NULL,quiet_hours TEXT,"
            "delivery_destination TEXT,failure_notification_destination TEXT,"
            "enabled INTEGER NOT NULL DEFAULT 1,created_at TEXT NOT NULL,updated_at TEXT NOT NULL)"
        )
        connection.execute(
            "INSERT INTO schedules VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (
                row["id"],
                row["objective"],
                row["recurrence"],
                row["mode"],
                row["timezone"],
                row["missed_run_policy"],
                row["overlap_policy"],
                row["quiet_hours"],
                row["delivery_destination"],
                row["failure_notification_destination"],
                row["enabled"],
                row["created_at"],
                row["updated_at"],
            ),
        )
        connection.execute("PRAGMA user_version=50")

    migrated = RunStore(database)
    result = ScheduleStore(migrated).get(schedule["id"])
    assert result is not None
    assert result["name"] == objective[:200]
    assert result["job_id"] is None
    assert result["objective"] == objective
    assert result["recurrence"] == schedule["recurrence"]
    assert result["timezone"] == schedule["timezone"]
    assert migrated.get_run(run["id"]) == run
    assert migrated.list_events(run["id"]) == events
    with migrated.connection() as connection:
        assert connection.execute("PRAGMA user_version").fetchone()[0] == DATABASE_SCHEMA_VERSION
        assert connection.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
        assert connection.execute("PRAGMA foreign_key_check").fetchall() == []
        assert connection.execute(
            "SELECT 1 FROM sqlite_master WHERE type='index' AND name='schedules_job_id_idx'"
        ).fetchone()


def test_schema_fifty_two_adds_durable_schedule_job_identity(workspace_tmp_path):
    database = workspace_tmp_path / "schema-fifty-one-schedule-job-id.sqlite3"
    store = RunStore(database)
    schedule = ScheduleStore(store).create(
        objective="Keep the existing schedule label",
        acceptance_criteria=[],
        workspace=None,
        model="fixture/model",
        start_at=parse_local_time("2030-01-02T12:00"),
        frequency="daily",
        timezone="UTC",
        missed_run_policy="skip",
        max_iterations=4,
        max_seconds=60,
    )
    assert schedule["name"] == "Keep the existing schedule label"
    second_schedule = ScheduleStore(store).create(
        objective="Keep a second schedule without an identity",
        acceptance_criteria=[],
        workspace=None,
        model="fixture/model",
        start_at=parse_local_time("2030-01-03T12:00"),
        frequency="daily",
        timezone="UTC",
        missed_run_policy="skip",
        max_iterations=4,
        max_seconds=60,
    )
    with store.connection() as connection:
        connection.execute("DROP TABLE schedules")
        connection.execute(
            "CREATE TABLE schedules ("
            "id TEXT PRIMARY KEY,name TEXT NOT NULL DEFAULT '',objective TEXT NOT NULL,"
            "recurrence TEXT NOT NULL,mode TEXT NOT NULL DEFAULT 'observe',timezone TEXT NOT NULL,"
            "missed_run_policy TEXT NOT NULL,overlap_policy TEXT NOT NULL,quiet_hours TEXT,"
            "delivery_destination TEXT,failure_notification_destination TEXT,"
            "enabled INTEGER NOT NULL DEFAULT 1,created_at TEXT NOT NULL,updated_at TEXT NOT NULL)"
        )
        for item in (schedule, second_schedule):
            connection.execute(
                "INSERT INTO schedules VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (
                    item["id"],
                    item["name"],
                    item["objective"],
                    json.dumps(item["recurrence"]),
                    item["mode"],
                    item["timezone"],
                    item["missed_run_policy"],
                    item["overlap_policy"],
                    item["quiet_hours"],
                    item["delivery_destination"],
                    item["failure_notification_destination"],
                    int(item["enabled"]),
                    item["created_at"],
                    item["updated_at"],
                ),
            )
        connection.execute("PRAGMA user_version=51")

    migrated = RunStore(database)
    result = ScheduleStore(migrated).get(schedule["id"])
    assert result is not None
    assert result["name"] == "Keep the existing schedule label"
    assert result["job_id"] is None
    assert result["objective"] == schedule["objective"]
    second_result = ScheduleStore(migrated).get(second_schedule["id"])
    assert second_result is not None
    assert second_result["job_id"] is None
    with migrated.connection() as connection:
        connection.execute(
            "UPDATE schedules SET job_id='hermes-job-1' WHERE id=?", (schedule["id"],)
        )
        with pytest.raises(sqlite3.IntegrityError, match="UNIQUE constraint failed"):
            connection.execute(
                "UPDATE schedules SET job_id='hermes-job-1' WHERE id=?", (second_schedule["id"],)
            )
        connection.execute(
            "UPDATE schedules SET job_id='hermes-job-2' WHERE id=?", (second_schedule["id"],)
        )
        assert connection.execute("PRAGMA integrity_check").fetchone()[0] == "ok"


def test_schema_thirteen_adds_durable_cli_chat_session_configuration(workspace_tmp_path):
    database = workspace_tmp_path / "schema-thirteen.sqlite3"
    store = RunStore(database)
    with store.connection() as connection:
        connection.execute("DROP TABLE cli_chat_config")
        connection.execute("PRAGMA user_version=13")

    migrated = RunStore(database)
    with migrated.connection() as connection:
        assert connection.execute("PRAGMA user_version").fetchone()[0] == DATABASE_SCHEMA_VERSION
        assert connection.execute("PRAGMA foreign_key_check").fetchall() == []
        assert (
            connection.execute(
                "SELECT name FROM sqlite_master WHERE type='table' AND name='cli_chat_config'"
            ).fetchone()[0]
            == "cli_chat_config"
        )


def test_schema_seven_migrates_additive_telegram_tables_without_losing_runs(
    workspace_tmp_path,
):
    database = workspace_tmp_path / "schema-seven.sqlite3"
    store = RunStore(database)
    run_id = store.create_run(
        objective="Preserve this run",
        acceptance_criteria=[],
        workspace=None,
        mode="observe",
        model=None,
    )["id"]
    events = store.list_events(run_id)
    with store.connection() as connection:
        connection.execute("DROP TABLE telegram_offsets")
        connection.execute("DROP TABLE telegram_updates")
        connection.execute("DROP TABLE telegram_bots")
        connection.execute("DROP TABLE telegram_pairing_codes")
        connection.execute("PRAGMA user_version=7")

    migrated = RunStore(database)
    assert migrated.list_events(run_id) == events
    with migrated.connection() as connection:
        assert connection.execute("PRAGMA user_version").fetchone()[0] == DATABASE_SCHEMA_VERSION
        assert connection.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
        assert connection.execute("PRAGMA foreign_key_check").fetchall() == []
        tables = {
            row[0]
            for row in connection.execute("SELECT name FROM sqlite_master WHERE type='table'")
        }
    assert {
        "telegram_pairing_codes",
        "telegram_bots",
        "telegram_updates",
        "telegram_offsets",
    }.issubset(tables)


def test_schema_eight_adds_schedule_delivery_outbox_without_losing_history(workspace_tmp_path):
    database = workspace_tmp_path / "schema-eight.sqlite3"
    store = RunStore(database)
    run = store.create_run(
        objective="Keep scheduled result",
        acceptance_criteria=[],
        workspace=None,
        mode="observe",
        model="fixture/model",
    )
    now = utc_now()
    with store.connection() as connection:
        connection.execute(
            "INSERT INTO schedules (id,objective,recurrence,timezone,missed_run_policy,overlap_policy,quiet_hours,delivery_destination,enabled,created_at,updated_at) VALUES ('schedule-1','Preserve schedule','{}','UTC','skip','skip',NULL,NULL,0,?,?)",
            (now, now),
        )
        connection.execute(
            "INSERT INTO schedule_executions VALUES ('execution-1','schedule-1','occurrence-1',?,'completed','sent',?,?)",
            (run["id"], now, now),
        )
        connection.execute("DROP TABLE schedule_deliveries")
        connection.execute("PRAGMA user_version=8")

    migrated = RunStore(database)
    with migrated.connection() as connection:
        assert connection.execute("PRAGMA user_version").fetchone()[0] == DATABASE_SCHEMA_VERSION
        assert (
            connection.execute("SELECT objective FROM schedules").fetchone()[0]
            == "Preserve schedule"
        )
        assert (
            connection.execute("SELECT delivery_evidence FROM schedule_executions").fetchone()[0]
            == "sent"
        )
        assert connection.execute("SELECT count(*) FROM schedule_deliveries").fetchone()[0] == 0
        assert connection.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
        assert connection.execute("PRAGMA foreign_key_check").fetchall() == []


def test_schema_nine_adds_bounded_delivery_retry_fields_without_losing_outbox(
    workspace_tmp_path,
):
    database = workspace_tmp_path / "schema-nine.sqlite3"
    store = RunStore(database)
    now = utc_now()
    with store.connection() as connection:
        connection.execute(
            "INSERT INTO schedules (id,objective,recurrence,timezone,missed_run_policy,overlap_policy,quiet_hours,delivery_destination,enabled,created_at,updated_at) VALUES ('schedule-1','Preserve schedule','{}','UTC','skip','skip',NULL,'telegram:42:123',0,?,?)",
            (now, now),
        )
        connection.execute(
            "INSERT INTO schedule_executions VALUES ('execution-1','schedule-1','occurrence-1',NULL,'completed','pending',?,?)",
            (now, now),
        )
        connection.execute("ALTER TABLE schedule_deliveries RENAME TO schedule_deliveries_v10")
        connection.execute(
            "CREATE TABLE schedule_deliveries (execution_id TEXT PRIMARY KEY REFERENCES schedule_executions(id) ON DELETE CASCADE, account_id TEXT NOT NULL, external_identity TEXT NOT NULL, chat_id TEXT NOT NULL, state TEXT NOT NULL, message_id INTEGER, created_at TEXT NOT NULL, updated_at TEXT NOT NULL)"
        )
        connection.execute(
            "INSERT INTO schedule_deliveries VALUES ('execution-1','42','123','123','pending',NULL,?,?)",
            (now, now),
        )
        connection.execute("DROP TABLE schedule_deliveries_v10")
        connection.execute("PRAGMA user_version=9")

    migrated = RunStore(database)
    with migrated.connection() as connection:
        columns = {
            row["name"] for row in connection.execute("PRAGMA table_info(schedule_deliveries)")
        }
        delivery = connection.execute("SELECT * FROM schedule_deliveries").fetchone()
        indexes = {
            row["name"] for row in connection.execute("PRAGMA index_list(schedule_deliveries)")
        }
        assert connection.execute("PRAGMA user_version").fetchone()[0] == DATABASE_SCHEMA_VERSION
        assert {"attempt_count", "next_attempt_at"}.issubset(columns)
        assert "schedule_deliveries_retry" in indexes
        assert delivery["state"] == "pending"
        assert delivery["attempt_count"] == 0
        assert delivery["next_attempt_at"] is None
        assert connection.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
        assert connection.execute("PRAGMA foreign_key_check").fetchall() == []


@pytest.mark.parametrize("old_version", [4, 5, 6])
def test_prior_records_are_preserved_when_enabling_private_workspace_semantics(
    workspace_tmp_path,
    old_version,
):
    from xaa.runtime.task_graph import TaskDefinition
    from xaa.storage.tasks import TaskStore

    store = RunStore(workspace_tmp_path / "schema-four.sqlite3")
    run_id = store.create_run(
        objective="Existing read-only plan",
        acceptance_criteria=[],
        workspace=None,
        mode="observe",
        model=None,
    )["id"]
    owner = store.acquire_lease(run_id, "fixture")
    TaskStore(store).save_plan(
        run_id, owner, [TaskDefinition(id="reader", objective="Read existing evidence")]
    )
    store.release_lease(run_id, owner)
    before = store.get_run(run_id)
    events = store.list_events(run_id)
    tasks = TaskStore(store).records(run_id)
    with store.connection() as c:
        c.execute(f"PRAGMA user_version={old_version}")
    reopened = RunStore(store.path)
    assert reopened.get_run(run_id) == before
    assert reopened.list_events(run_id) == events
    assert TaskStore(reopened).records(run_id) == tasks
    with reopened.connection() as c:
        assert c.execute("PRAGMA user_version").fetchone()[0] == DATABASE_SCHEMA_VERSION


@pytest.mark.parametrize("old_limit", [4, 5, 6])
def test_older_reader_limit_refuses_current_schema_before_access(
    workspace_tmp_path, monkeypatch, old_limit
):
    from xaa.storage import runs as module

    store = RunStore(workspace_tmp_path / "private-workspaces.sqlite3")
    with store.connection() as c:
        assert c.execute("PRAGMA user_version").fetchone()[0] == DATABASE_SCHEMA_VERSION
    monkeypatch.setattr(module, "DATABASE_SCHEMA_VERSION", old_limit)
    with pytest.raises(RuntimeError, match="newer"):
        RunStore(store.path)
    with store.connection() as c:
        assert c.execute("PRAGMA user_version").fetchone()[0] == DATABASE_SCHEMA_VERSION


def test_schema_eleven_adds_durable_specialist_profiles(workspace_tmp_path):
    from xaa.storage.specialist_profiles import SpecialistProfileStore

    store = RunStore(workspace_tmp_path / "specialist-profile-migration.sqlite3")
    with store.connection() as connection:
        connection.execute("DROP TABLE specialist_profiles")
        connection.execute("PRAGMA user_version=11")

    migrated = RunStore(store.path)
    roles = SpecialistProfileStore(migrated).list()
    assert {row["role"] for row in roles} == {
        "planner",
        "researcher",
        "developer",
        "reviewer",
        "tester",
        "executor",
    }
    assert all(row["model_route"] is None for row in roles)
    with migrated.connection() as connection:
        assert connection.execute("PRAGMA user_version").fetchone()[0] == DATABASE_SCHEMA_VERSION


def test_schema_sixty_two_adds_saved_session_protocol_data(workspace_tmp_path):
    database = workspace_tmp_path / "schema-sixty-two-session-protocol.sqlite3"
    store = RunStore(database)
    with store.connection() as connection:
        now = utc_now()
        connection.execute(
            "INSERT INTO sessions(id,channel,account_id,title,created_at,updated_at) "
            "VALUES('protocol-session','cli','local-user','Protocol',?,?)",
            (now, now),
        )
        connection.execute(
            "INSERT INTO cli_chat_config(session_id,model,workspace,mode) "
            "VALUES('protocol-session','fixture/model',NULL,'observe')"
        )
        connection.execute(
            "INSERT INTO messages(id,session_id,sequence,role,content,created_at) "
            "VALUES('legacy-message','protocol-session',1,'assistant','Legacy text',?)",
            (now,),
        )
        for trigger_name in (
            "cli_session_message_insert",
            "cli_session_message_update",
            "cli_session_message_delete",
            "cli_session_archive_insert",
            "cli_session_archive_update",
            "cli_session_archive_delete",
        ):
            connection.execute(f"DROP TRIGGER IF EXISTS {trigger_name}")
        connection.execute("ALTER TABLE messages DROP COLUMN protocol_data")
        connection.execute("PRAGMA user_version=62")

    migrated = RunStore(database)
    with migrated.connection() as connection:
        columns = {row["name"] for row in connection.execute("PRAGMA table_info(messages)")}
        row = connection.execute(
            "SELECT role,content,protocol_data FROM messages WHERE id='legacy-message'"
        ).fetchone()
        assert "protocol_data" in columns
        assert tuple(row) == ("assistant", "Legacy text", None)
        assert connection.execute("PRAGMA user_version").fetchone()[0] == DATABASE_SCHEMA_VERSION
        assert connection.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
        assert connection.execute("PRAGMA foreign_key_check").fetchall() == []


def test_schema_ten_adds_mcp_configuration_tables_without_losing_run_history(workspace_tmp_path):
    database = workspace_tmp_path / "schema-ten-mcp.sqlite3"
    store = RunStore(database)
    run_id = store.create_run(
        objective="Preserve MCP-era history",
        acceptance_criteria=[],
        workspace=None,
        mode="observe",
        model=None,
    )["id"]
    events = store.list_events(run_id)
    with store.connection() as connection:
        connection.execute("DROP TABLE mcp_server_tools")
        connection.execute("DROP TABLE mcp_servers")
        connection.execute("PRAGMA user_version=10")

    migrated = RunStore(database)
    assert migrated.list_events(run_id) == events
    with migrated.connection() as connection:
        tables = {
            row[0]
            for row in connection.execute("SELECT name FROM sqlite_master WHERE type='table'")
        }
        assert {"mcp_servers", "mcp_server_tools"}.issubset(tables)
        assert connection.execute("PRAGMA foreign_key_check").fetchall() == []


def test_schema_fourteen_adds_streamable_http_and_protocol_mode_mcp_fields(workspace_tmp_path):
    from xaa.storage.mcp import MCPRegistry, MCPServerSpec

    database = workspace_tmp_path / "schema-fourteen-mcp-transport.sqlite3"
    store = RunStore(database)
    server = MCPRegistry(store).create_server(MCPServerSpec(name="Legacy", command="python"))
    with store.connection() as connection:
        connection.execute("ALTER TABLE mcp_servers DROP COLUMN endpoint")
        connection.execute("ALTER TABLE mcp_servers DROP COLUMN protocol_mode")
        connection.execute("ALTER TABLE mcp_servers DROP COLUMN transport")
        connection.execute("PRAGMA user_version=14")

    migrated = RunStore(database)
    restored = MCPRegistry(migrated).get_server(server.id)
    assert restored is not None
    assert restored.transport == "stdio"
    assert restored.protocol_mode == "auto"
    assert restored.endpoint is None
    with migrated.connection() as connection:
        assert connection.execute("PRAGMA user_version").fetchone()[0] == DATABASE_SCHEMA_VERSION
        assert connection.execute("PRAGMA integrity_check").fetchone()[0] == "ok"


def test_schema_twenty_three_adds_agent_plugin_mcp_paths(workspace_tmp_path):
    from xaa.storage.mcp import MCPRegistry, MCPServerSpec

    database = workspace_tmp_path / "schema-twenty-three-plugin-mcp.sqlite3"
    store = RunStore(database)
    registry = MCPRegistry(store)
    original = registry.create_server(MCPServerSpec(name="Legacy Plugin", command="python"))
    with store.connection() as connection:
        connection.execute("ALTER TABLE mcp_servers DROP COLUMN plugin_root")
        connection.execute("ALTER TABLE mcp_servers DROP COLUMN plugin_data")
        connection.execute("PRAGMA user_version=22")

    migrated = RunStore(database)
    restored = MCPRegistry(migrated).get_server(original.id)
    assert restored is not None
    assert restored.plugin_root is None
    assert restored.plugin_data is None
    with migrated.connection() as connection:
        columns = {row["name"] for row in connection.execute("PRAGMA table_info(mcp_servers)")}
        assert {"plugin_root", "plugin_data"}.issubset(columns)
        assert connection.execute("PRAGMA user_version").fetchone()[0] == DATABASE_SCHEMA_VERSION


def test_schema_twenty_four_adds_agent_plugin_http_header_mapping(workspace_tmp_path):
    from xaa.storage.mcp import MCPRegistry, MCPServerSpec

    database = workspace_tmp_path / "schema-twenty-four-plugin-http.sqlite3"
    store = RunStore(database)
    registry = MCPRegistry(store)
    original = registry.create_server(
        MCPServerSpec(
            name="Legacy HTTP", transport="streamable_http", endpoint="https://example.test/mcp"
        )
    )
    with store.connection() as connection:
        connection.execute("ALTER TABLE mcp_servers DROP COLUMN plugin_headers")
        connection.execute("PRAGMA user_version=23")

    migrated = RunStore(database)
    restored = MCPRegistry(migrated).get_server(original.id)
    assert restored is not None
    assert restored.plugin_headers == {}
    with migrated.connection() as connection:
        columns = {row["name"] for row in connection.execute("PRAGMA table_info(mcp_servers)")}
        assert "plugin_headers" in columns
        assert connection.execute("PRAGMA user_version").fetchone()[0] == DATABASE_SCHEMA_VERSION


def test_schema_twenty_nine_adds_http_system_proxy_choice_with_legacy_default(
    workspace_tmp_path,
):
    from xaa.storage.mcp import MCPRegistry, MCPServerSpec

    database = workspace_tmp_path / "schema-twenty-nine-mcp-proxy.sqlite3"
    store = RunStore(database)
    registry = MCPRegistry(store)
    legacy = registry.create_server(
        MCPServerSpec(
            name="Legacy proxy",
            transport="streamable_http",
            endpoint="https://example.test/mcp",
        )
    )
    with store.connection() as connection:
        connection.execute("ALTER TABLE mcp_servers DROP COLUMN trust_environment")
        connection.execute("PRAGMA user_version=29")

    migrated = RunStore(database)
    migrated_registry = MCPRegistry(migrated)
    restored = migrated_registry.get_server(legacy.id)
    assert restored is not None
    assert restored.trust_environment is True
    new = migrated_registry.create_server(
        MCPServerSpec(
            name="New proxy",
            transport="streamable_http",
            endpoint="https://example.test/new",
        )
    )
    assert new.trust_environment is False
    with migrated.connection() as connection:
        assert connection.execute("PRAGMA user_version").fetchone()[0] == DATABASE_SCHEMA_VERSION


def test_schema_thirty_adds_optional_mcp_stdio_memory_limit(workspace_tmp_path):
    from xaa.storage.mcp import MCPRegistry, MCPServerSpec

    database = workspace_tmp_path / "schema-thirty-mcp-memory.sqlite3"
    store = RunStore(database)
    registry = MCPRegistry(store)
    legacy = registry.create_server(MCPServerSpec(name="Legacy", command="python"))
    configured = registry.create_server(
        MCPServerSpec(name="Configured", command="python", memory_limit_mb=512)
    )
    with store.connection() as connection:
        connection.execute("ALTER TABLE mcp_servers DROP COLUMN memory_limit_mb")
        connection.execute("ALTER TABLE mcp_servers DROP COLUMN cpu_limit_percent")
        connection.execute("PRAGMA user_version=30")

    migrated = MCPRegistry(RunStore(database))
    legacy_after = migrated.get_server(legacy.id)
    configured_after = migrated.get_server(configured.id)
    assert legacy_after is not None and legacy_after.memory_limit_mb is None
    assert configured_after is not None and configured_after.memory_limit_mb is None
    new = migrated.create_server(
        MCPServerSpec(name="New", command="python", memory_limit_mb=768, cpu_limit_percent=65)
    )
    assert new.memory_limit_mb == 768 and new.cpu_limit_percent == 65

    with pytest.raises(ValueError, match="only to stdio"):
        MCPServerSpec(
            name="Invalid HTTP cap",
            transport="streamable_http",
            endpoint="https://example.test/mcp",
            memory_limit_mb=512,
        )


def test_schema_thirty_one_adds_optional_mcp_stdio_cpu_limit(workspace_tmp_path):
    from xaa.storage.mcp import MCPRegistry, MCPServerSpec

    database = workspace_tmp_path / "schema-thirty-one-mcp-cpu.sqlite3"
    store = RunStore(database)
    original = MCPRegistry(store).create_server(
        MCPServerSpec(
            name="Configured",
            command="python",
            memory_limit_mb=512,
            cpu_limit_percent=65,
        )
    )
    with store.connection() as connection:
        connection.execute("ALTER TABLE mcp_servers DROP COLUMN cpu_limit_percent")
        connection.execute("PRAGMA user_version=31")

    migrated = MCPRegistry(RunStore(database))
    restored = migrated.get_server(original.id)
    assert restored is not None
    assert restored.memory_limit_mb == 512
    assert restored.cpu_limit_percent is None
    with pytest.raises(ValueError, match="only to stdio"):
        MCPServerSpec(
            name="Invalid HTTP cap",
            transport="streamable_http",
            endpoint="https://example.test/mcp",
            cpu_limit_percent=50,
        )


def test_schema_twenty_five_adds_agent_plugin_source_fingerprint(workspace_tmp_path):
    from xaa.extensions.agent_plugins import plugin_source_sha256
    from xaa.storage.mcp import MCPRegistry, MCPServerSpec

    database = workspace_tmp_path / "schema-twenty-five-plugin-source.sqlite3"
    store = RunStore(database)
    registry = MCPRegistry(store)
    root = workspace_tmp_path / "legacy-plugin"
    root.mkdir()
    (root / "plugin.json").write_text("{}", encoding="utf-8")
    server = registry.create_server(
        MCPServerSpec(
            name="Legacy package server",
            command="python",
            plugin_root=str(root),
            plugin_data=str(workspace_tmp_path / "plugin-data"),
            plugin_sha256=plugin_source_sha256(root),
        )
    )
    with store.connection() as connection:
        connection.execute("ALTER TABLE mcp_servers DROP COLUMN plugin_sha256")
        connection.execute("PRAGMA user_version=24")

    migrated = RunStore(database)
    restored = MCPRegistry(migrated).get_server(server.id)
    assert restored is not None
    assert restored.plugin_sha256 is None
    with migrated.connection() as connection:
        columns = {row["name"] for row in connection.execute("PRAGMA table_info(mcp_servers)")}
        assert "plugin_sha256" in columns
        assert connection.execute("PRAGMA user_version").fetchone()[0] == DATABASE_SCHEMA_VERSION


def test_schema_twelve_adds_snapshotted_specialist_instructions(workspace_tmp_path):
    from xaa.storage.specialist_profiles import SpecialistProfileStore

    store = RunStore(workspace_tmp_path / "specialist-instructions-migration.sqlite3")
    SpecialistProfileStore(store).set_route("researcher", "saved/model")
    with store.connection() as connection:
        connection.execute("ALTER TABLE specialist_profiles DROP COLUMN system_instructions")
        connection.execute("ALTER TABLE tasks DROP COLUMN identity_instructions")
        connection.execute("PRAGMA user_version=12")

    migrated = RunStore(store.path)
    researcher = next(
        row for row in SpecialistProfileStore(migrated).list() if row["role"] == "researcher"
    )
    assert researcher["model_route"] == "saved/model"
    assert "evidence" in researcher["system_instructions"]
    with migrated.connection() as connection:
        assert "identity_instructions" in {
            row["name"] for row in connection.execute("PRAGMA table_info(tasks)")
        }
        assert connection.execute("PRAGMA user_version").fetchone()[0] == DATABASE_SCHEMA_VERSION


def test_schema_seventeen_adds_durable_specialist_identity_snapshots(workspace_tmp_path):
    from xaa.runtime.task_graph import TaskDefinition
    from xaa.storage.specialist_profiles import SpecialistProfileStore
    from xaa.storage.tasks import TaskStore

    store = RunStore(workspace_tmp_path / "specialist-identity-migration.sqlite3")
    profiles = SpecialistProfileStore(store)
    profiles.set_display_name("researcher", "Evidence Scout")
    run_id = store.create_run(
        objective="Research",
        acceptance_criteria=[],
        workspace=None,
        mode="observe",
        model="fixture",
    )["id"]
    owner = store.acquire_lease(run_id, "identity-migration")
    TaskStore(store).save_plan(
        run_id, owner, [TaskDefinition(id="research", objective="Research", role="researcher")]
    )
    with store.connection() as connection:
        connection.execute("ALTER TABLE tasks DROP COLUMN identity_name")
        connection.execute("PRAGMA user_version=16")

    migrated = RunStore(store.path)
    assert TaskStore(migrated).records(run_id)[0]["identity_name"] == "Evidence Scout"
    profiles = SpecialistProfileStore(migrated)
    profiles.set_display_name("researcher", "New Name")
    assert TaskStore(migrated).records(run_id)[0]["identity_name"] == "Evidence Scout"
    with migrated.connection() as connection:
        assert connection.execute("PRAGMA user_version").fetchone()[0] == DATABASE_SCHEMA_VERSION


def test_schema_seventeen_adds_email_channel_deduplication_tables(workspace_tmp_path):
    database = workspace_tmp_path / "schema-seventeen-email.sqlite3"
    store = RunStore(database)
    with store.connection() as connection:
        connection.execute("DROP TABLE email_messages")
        connection.execute("DROP TABLE email_mailboxes")
        connection.execute("PRAGMA user_version=17")

    migrated = RunStore(database)
    with migrated.connection() as connection:
        tables = {
            row["name"]
            for row in connection.execute("SELECT name FROM sqlite_master WHERE type='table'")
        }
        assert {"email_mailboxes", "email_messages"}.issubset(tables)
        assert {"uid_validity", "last_uid"}.issubset(
            {row["name"] for row in connection.execute("PRAGMA table_info(email_mailboxes)")}
        )
        assert connection.execute("PRAGMA user_version").fetchone()[0] == DATABASE_SCHEMA_VERSION
        assert connection.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
        assert connection.execute("PRAGMA foreign_key_check").fetchall() == []


def test_schema_thirty_two_adds_mcp_network_isolation_disabled_for_existing_servers(
    workspace_tmp_path,
):
    database = workspace_tmp_path / "schema-thirty-two-mcp-isolation.sqlite3"
    store = RunStore(database)
    server = MCPRegistry(store).create_server(
        MCPServerSpec(name="Existing stdio", command="python")
    )
    with store.connection() as connection:
        connection.execute("ALTER TABLE mcp_servers DROP COLUMN network_isolation")
        connection.execute("PRAGMA user_version=32")

    migrated = RunStore(database)
    saved = MCPRegistry(migrated).get_server(server.id)
    assert saved is not None
    assert saved.network_isolation is False
    with migrated.connection() as connection:
        assert connection.execute("PRAGMA user_version").fetchone()[0] == DATABASE_SCHEMA_VERSION


def test_schema_thirty_three_adds_schedule_mode_as_observe(workspace_tmp_path):
    database = workspace_tmp_path / "schema-thirty-three-schedule-mode.sqlite3"
    store = RunStore(database)
    schedule = ScheduleStore(store).create(
        objective="Existing schedule",
        acceptance_criteria=[],
        workspace=None,
        model="fixture/model",
        start_at=parse_local_time("2030-01-02T12:00"),
        frequency="daily",
        timezone="UTC",
        missed_run_policy="skip",
        max_iterations=4,
        max_seconds=60,
    )
    with store.connection() as connection:
        connection.execute("ALTER TABLE schedules DROP COLUMN mode")
        connection.execute("PRAGMA user_version=33")

    migrated = RunStore(database)
    assert ScheduleStore(migrated).get(schedule["id"])["mode"] == "observe"
    with migrated.connection() as connection:
        assert connection.execute("PRAGMA user_version").fetchone()[0] == DATABASE_SCHEMA_VERSION


def test_schema_thirty_four_adds_empty_mcp_roots_without_disclosing_paths(workspace_tmp_path):
    database = workspace_tmp_path / "schema-thirty-four-mcp-roots.sqlite3"
    store = RunStore(database)
    server = MCPRegistry(store).create_server(MCPServerSpec(name="Legacy stdio", command="python"))
    with store.connection() as connection:
        connection.execute("ALTER TABLE mcp_servers DROP COLUMN roots")
        connection.execute("PRAGMA user_version=34")

    migrated = RunStore(database)
    restored = MCPRegistry(migrated).get_server(server.id)
    assert restored is not None
    assert restored.roots == []
    with migrated.connection() as connection:
        columns = {row["name"] for row in connection.execute("PRAGMA table_info(mcp_servers)")}
        assert "roots" in columns
        assert connection.execute("PRAGMA user_version").fetchone()[0] == DATABASE_SCHEMA_VERSION


def test_schema_thirty_five_migrates_procedure_and_schedule_records_through_current(
    workspace_tmp_path,
):
    database = workspace_tmp_path / "schema-thirty-five-cumulative.sqlite3"
    store = RunStore(database)
    run = store.create_run(
        objective="Keep a pre-migration run",
        acceptance_criteria=["remain saved"],
        workspace=None,
        mode="observe",
        model="fixture/model",
        document_bytes=b"legacy attachment bytes",
        document_media_type="application/pdf",
        document_text="Legacy attachment text",
        document_filename="legacy.pdf",
    )
    attachment = next(
        artifact
        for artifact in store.list_artifacts(run["id"])
        if artifact["provenance"] == "user.input_document"
    )
    token = store.acquire_lease(run["id"], "legacy-planner")
    TaskStore(store).save_plan(
        run["id"], token, [TaskDefinition(id="legacy-task", objective="Keep a legacy task")]
    )
    schedule = ScheduleStore(store).create(
        objective="Keep a pre-migration schedule",
        acceptance_criteria=[],
        workspace=None,
        model="fixture/model",
        start_at=parse_local_time("2030-01-02T12:00"),
        frequency="daily",
        timezone="UTC",
        missed_run_policy="skip",
        max_iterations=4,
        max_seconds=60,
    )
    with store.connection() as connection:
        connection.execute(
            "INSERT INTO memories(id,kind,scope,content,provenance,confidence,created_at,updated_at,schema_version) "
            "VALUES ('legacy-preference', 'preference', 'local-user', 'Keep answers concise', 'user', 1.0, '2026-01-01T00:00:00Z', '2026-01-01T00:00:00Z', 1)"
        )
        connection.execute("DROP TABLE task_identity_memories")
        connection.execute("DROP TABLE docker_sessions")
        connection.execute("DROP TABLE skill_python_dependency_locks")
        connection.execute("DROP TABLE skill_python_dependency_environments")
        connection.execute("DROP TABLE skill_npm_dependency_locks")
        connection.execute("DROP TABLE skill_npm_dependency_environments")
        connection.execute("DROP TABLE idempotent_schedule_requests")
        connection.execute("DROP TABLE a2a_outbound_tasks")
        connection.execute("DROP TABLE a2a_outbound_peers")
        connection.execute("DROP TABLE a2a_push_outbox")
        connection.execute("DROP TABLE a2a_push_configs")
        connection.execute("ALTER TABLE specialist_profiles DROP COLUMN procedure_skill_id")
        connection.execute(
            "ALTER TABLE specialist_profiles DROP COLUMN procedure_python_environment_digest"
        )
        connection.execute(
            "ALTER TABLE specialist_profiles DROP COLUMN procedure_npm_environment_digest"
        )
        connection.execute("ALTER TABLE tasks DROP COLUMN procedure_snapshot")
        connection.execute("ALTER TABLE artifacts DROP COLUMN original_filename")
        connection.execute("ALTER TABLE memories DROP COLUMN source_uri")
        connection.execute("ALTER TABLE a2a_listener_settings DROP COLUMN tls_cert_path")
        connection.execute("ALTER TABLE a2a_listener_settings DROP COLUMN tls_key_path")
        connection.execute("DROP TABLE a2a_listener_settings")
        connection.execute("PRAGMA user_version=35")

    migrated = RunStore(database)
    assert migrated.get_run(run["id"])["objective"] == "Keep a pre-migration run"
    migrated_attachment = migrated.get_artifact(attachment["id"])
    assert migrated_attachment is not None
    assert migrated_attachment["original_filename"] is None
    assert migrated_attachment["size_bytes"] == attachment["size_bytes"]
    assert migrated_attachment["sha256"] == attachment["sha256"]
    assert (
        database.parent / "artifacts" / migrated_attachment["storage_key"]
    ).read_bytes() == b"legacy attachment bytes"
    assert ScheduleStore(migrated).get(schedule["id"])["objective"] == (
        "Keep a pre-migration schedule"
    )
    with migrated.connection() as connection:
        legacy_memory = connection.execute(
            "SELECT content,source_uri FROM memories WHERE id='legacy-preference'"
        ).fetchone()
    assert legacy_memory is not None
    assert legacy_memory["content"] == "Keep answers concise"
    assert legacy_memory["source_uri"] is None
    migrated_task = TaskStore(migrated).records(run["id"])[0]
    assert migrated_task["id"] == f"{run['id']}:legacy-task"
    assert migrated_task["objective"] == "Keep a legacy task"
    assert migrated_task["procedure_snapshot"] is None
    assert TaskStore(migrated).identity_memory(run["id"], "legacy-task") == []
    with migrated.connection() as connection:
        tables = {
            row["name"]
            for row in connection.execute("SELECT name FROM sqlite_master WHERE type='table'")
        }
        assert {
            "skill_python_dependency_locks",
            "skill_python_dependency_environments",
            "skill_npm_dependency_locks",
            "skill_npm_dependency_environments",
            "idempotent_schedule_requests",
            "task_identity_memories",
            "docker_sessions",
            "a2a_listener_settings",
            "a2a_outbound_peers",
            "a2a_outbound_tasks",
            "a2a_push_configs",
            "a2a_push_outbox",
        }.issubset(tables)
        profile_columns = {
            row["name"] for row in connection.execute("PRAGMA table_info(specialist_profiles)")
        }
        task_columns = {row["name"] for row in connection.execute("PRAGMA table_info(tasks)")}
        assert {
            "procedure_skill_id",
            "procedure_python_environment_digest",
            "procedure_npm_environment_digest",
        }.issubset(profile_columns)
        assert "procedure_snapshot" in task_columns
        assert connection.execute("PRAGMA user_version").fetchone()[0] == DATABASE_SCHEMA_VERSION
        memory_columns = {row["name"] for row in connection.execute("PRAGMA table_info(memories)")}
        listener_columns = {
            row["name"] for row in connection.execute("PRAGMA table_info(a2a_listener_settings)")
        }
        outbound_task_columns = {
            row["name"] for row in connection.execute("PRAGMA table_info(a2a_outbound_tasks)")
        }
        assert "source_uri" in memory_columns
        assert {"tls_cert_path", "tls_key_path"}.issubset(listener_columns)
        assert {"cancel_state", "cancel_error"}.issubset(outbound_task_columns)
        assert connection.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
        assert connection.execute("PRAGMA foreign_key_check").fetchall() == []


def test_schema_thirty_eight_adds_specialist_procedure_selection_and_task_snapshot(
    workspace_tmp_path,
):
    database = workspace_tmp_path / "schema-thirty-eight-specialist-procedure.sqlite3"
    store = RunStore(database)
    with store.connection() as connection:
        connection.execute("ALTER TABLE specialist_profiles DROP COLUMN procedure_skill_id")
        connection.execute("ALTER TABLE tasks DROP COLUMN procedure_snapshot")
        connection.execute("PRAGMA user_version=38")

    migrated = RunStore(database)
    with migrated.connection() as connection:
        profile_columns = {
            row["name"] for row in connection.execute("PRAGMA table_info(specialist_profiles)")
        }
        task_columns = {row["name"] for row in connection.execute("PRAGMA table_info(tasks)")}
        assert "procedure_skill_id" in profile_columns
        assert "procedure_snapshot" in task_columns
        assert connection.execute("PRAGMA user_version").fetchone()[0] == DATABASE_SCHEMA_VERSION


def test_schema_thirty_nine_adds_specialist_procedure_environment_selection(workspace_tmp_path):
    database = workspace_tmp_path / "schema-thirty-nine-specialist-environments.sqlite3"
    store = RunStore(database)
    with store.connection() as connection:
        connection.execute(
            "ALTER TABLE specialist_profiles DROP COLUMN procedure_python_environment_digest"
        )
        connection.execute(
            "ALTER TABLE specialist_profiles DROP COLUMN procedure_npm_environment_digest"
        )
        connection.execute("PRAGMA user_version=39")

    migrated = RunStore(database)
    with migrated.connection() as connection:
        profile_columns = {
            row["name"] for row in connection.execute("PRAGMA table_info(specialist_profiles)")
        }
        assert "procedure_python_environment_digest" in profile_columns
        assert "procedure_npm_environment_digest" in profile_columns
        assert connection.execute("PRAGMA user_version").fetchone()[0] == DATABASE_SCHEMA_VERSION


def test_schema_forty_seven_adds_durable_a2a_push_tables(workspace_tmp_path):
    database = workspace_tmp_path / "schema-forty-seven-a2a-push.sqlite3"
    store = RunStore(database)
    with store.connection() as connection:
        connection.execute("DROP TABLE a2a_push_outbox")
        connection.execute("DROP TABLE a2a_push_configs")
        connection.execute("PRAGMA user_version=47")

    migrated = RunStore(database)
    with migrated.connection() as connection:
        tables = {
            row["name"]
            for row in connection.execute("SELECT name FROM sqlite_master WHERE type='table'")
        }
        assert {"a2a_push_configs", "a2a_push_outbox"}.issubset(tables)
        config_columns = {
            row["name"] for row in connection.execute("PRAGMA table_info(a2a_push_configs)")
        }
        outbox_columns = {
            row["name"] for row in connection.execute("PRAGMA table_info(a2a_push_outbox)")
        }
        assert {"url_sha256", "credential_profile", "last_event_sequence"}.issubset(config_columns)
        assert {"config_id", "event_sequence", "attempts", "next_attempt_at"}.issubset(
            outbox_columns
        )
        assert connection.execute("PRAGMA user_version").fetchone()[0] == DATABASE_SCHEMA_VERSION
        assert connection.execute("PRAGMA integrity_check").fetchone()[0] == "ok"


def test_schema_forty_six_adds_a2a_cancellation_state_without_losing_outbound_tasks(
    workspace_tmp_path,
):
    database = workspace_tmp_path / "schema-forty-six-a2a-cancellation.sqlite3"
    store = RunStore(database)
    created_at = utc_now()
    with store.connection() as connection:
        connection.execute(
            "INSERT INTO a2a_outbound_peers(id,name,agent_card_url,created_at) "
            "VALUES('peer-1','Legacy peer','https://peer.example/agent.json',?)",
            (created_at,),
        )
        connection.execute(
            "INSERT INTO a2a_outbound_tasks(id,peer_id,idempotency_key,payload_digest,message_id,"
            "state,remote_task_id,remote_context_id,remote_task_json,last_error,created_at,updated_at) "
            "VALUES('task-1','peer-1','request-1',?,'message-1','sent','remote-1','context-1',?,"
            "NULL,?,?)",
            (
                "a" * 64,
                json.dumps({"id": "remote-1", "status": {"state": "TASK_STATE_WORKING"}}),
                created_at,
                created_at,
            ),
        )
        connection.execute("ALTER TABLE a2a_outbound_tasks DROP COLUMN cancel_error")
        connection.execute("ALTER TABLE a2a_outbound_tasks DROP COLUMN cancel_state")
        connection.execute("PRAGMA user_version=46")

    migrated = RunStore(database)
    with migrated.connection() as connection:
        task = connection.execute("SELECT * FROM a2a_outbound_tasks WHERE id='task-1'").fetchone()
        assert task is not None
        assert task["peer_id"] == "peer-1"
        assert task["idempotency_key"] == "request-1"
        assert task["payload_digest"] == "a" * 64
        assert task["state"] == "sent"
        assert task["remote_task_id"] == "remote-1"
        assert task["remote_context_id"] == "context-1"
        assert json.loads(task["remote_task_json"]) == {
            "id": "remote-1",
            "status": {"state": "TASK_STATE_WORKING"},
        }
        assert task["cancel_state"] == "not_requested"
        assert task["cancel_error"] is None
        assert connection.execute("PRAGMA user_version").fetchone()[0] == DATABASE_SCHEMA_VERSION
        assert connection.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
        assert connection.execute("PRAGMA foreign_key_check").fetchall() == []


def test_failed_migration_rolls_back_schema_changes_and_keeps_legacy_version(
    workspace_tmp_path,
):
    database = workspace_tmp_path / "failed-migration-rolls-back.sqlite3"
    store = RunStore(database)
    with store.connection() as connection:
        connection.execute("DROP TABLE docker_sessions")
        connection.execute("DROP TABLE channel_identity_link_events")
        connection.execute(
            "CREATE TABLE channel_identity_link_events("
            "id TEXT,link_id TEXT,action TEXT,details TEXT,created_at TEXT)"
        )
        connection.executemany(
            "INSERT INTO channel_identity_link_events VALUES(?,?,?,?,?)",
            [
                ("duplicate", "link-1", "created", "first", utc_now()),
                ("duplicate", "link-1", "created", "second", utc_now()),
            ],
        )
        connection.execute("PRAGMA user_version=21")

    with pytest.raises(Exception, match="UNIQUE constraint failed"):
        RunStore(database)

    connection = sqlite3.connect(database)
    try:
        assert connection.execute("PRAGMA user_version").fetchone()[0] == 21
        tables = {
            row[0]
            for row in connection.execute("SELECT name FROM sqlite_master WHERE type='table'")
        }
        assert "docker_sessions" not in tables
        legacy_rows = connection.execute(
            "SELECT id,details FROM channel_identity_link_events ORDER BY details"
        ).fetchall()
        assert legacy_rows == [("duplicate", "first"), ("duplicate", "second")]
        assert connection.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
    finally:
        connection.close()


def test_process_exit_during_migration_rolls_back_and_allows_retry(workspace_tmp_path):
    database = workspace_tmp_path / "crashed-migration-rolls-back.sqlite3"
    store = RunStore(database)
    run = store.create_run(
        objective="Preserve data across a process death during schema migration",
        acceptance_criteria=["Keep the legacy schema intact until migration commits"],
        workspace=None,
        mode="observe",
        model="fixture/model",
    )
    original_events = store.list_events(run["id"])
    with store.connection() as connection:
        connection.execute("DROP TABLE a2a_push_outbox")
        connection.execute("DROP TABLE a2a_push_configs")
        connection.execute("PRAGMA user_version=47")

    crash_script = f"""
import os
import sqlite3
import sys
from pathlib import Path

database = Path(sys.argv[1])
connect = sqlite3.connect

class CrashBeforeCommit(sqlite3.Connection):
    def execute(self, statement, parameters=(), /):
        cursor = super().execute(statement, parameters)
        if statement.replace(' ', '').casefold() == 'pragmauser_version={DATABASE_SCHEMA_VERSION}':
            os._exit(73)
        return cursor

def crash_connect(*args, **kwargs):
    kwargs['factory'] = CrashBeforeCommit
    return connect(*args, **kwargs)

sqlite3.connect = crash_connect
from xaa.storage.runs import RunStore
RunStore(database)
raise SystemExit('migration unexpectedly returned before the injected process exit')
"""
    engine_root = str(Path(__file__).resolve().parents[1] / "engine")
    python_path = os.pathsep.join(
        part for part in (engine_root, os.environ.get("PYTHONPATH", "")) if part
    )
    result = subprocess.run(
        [sys.executable, "-c", crash_script, str(database)],
        cwd=Path(__file__).resolve().parents[1],
        env={**os.environ, "PYTHONPATH": python_path},
        capture_output=True,
        text=True,
        timeout=30,
        check=False,
    )
    assert result.returncode == 73, result.stderr

    raw = sqlite3.connect(database)
    try:
        assert raw.execute("PRAGMA user_version").fetchone()[0] == 47
        tables = {
            row[0] for row in raw.execute("SELECT name FROM sqlite_master WHERE type='table'")
        }
        assert not {"a2a_push_configs", "a2a_push_outbox"} & tables
        assert raw.execute("SELECT objective FROM runs WHERE id=?", (run["id"],)).fetchone() == (
            run["objective"],
        )
        assert raw.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
    finally:
        raw.close()

    recovered = RunStore(database)
    assert recovered.get_run(run["id"]) == run
    assert recovered.list_events(run["id"]) == original_events
    with recovered.connection() as connection:
        assert connection.execute("PRAGMA user_version").fetchone()[0] == DATABASE_SCHEMA_VERSION
        assert connection.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
        assert connection.execute("PRAGMA foreign_key_check").fetchall() == []


def test_schema_sixty_three_migration_creates_compacted_session_archive(workspace_tmp_path):
    database = workspace_tmp_path / "schema-63-session-archive.sqlite3"
    store = RunStore(database)
    with store.connection() as connection:
        connection.execute(
            "INSERT INTO sessions(id,channel,account_id,created_at,updated_at) "
            "VALUES('migrated-session','cli','local-user',?,?)",
            (utc_now(), utc_now()),
        )
        connection.execute(
            "INSERT INTO cli_chat_config(session_id,model,workspace,mode) "
            "VALUES('migrated-session','local/model',NULL,'observe')"
        )
        connection.execute(
            "INSERT INTO messages(id,session_id,sequence,role,content,created_at) "
            "VALUES('migrated-message','migrated-session',1,'user','preserve this',?)",
            (utc_now(),),
        )
        connection.execute("DROP TABLE session_message_archive")
        connection.execute("PRAGMA user_version=63")

    migrated = RunStore(database)
    with migrated.connection() as connection:
        assert connection.execute("PRAGMA user_version").fetchone()[0] == DATABASE_SCHEMA_VERSION
        assert (
            connection.execute(
                "SELECT content FROM messages WHERE id='migrated-message'"
            ).fetchone()[0]
            == "preserve this"
        )
        assert (
            connection.execute(
                "SELECT name FROM sqlite_master WHERE type='table' "
                "AND name='session_message_archive'"
            ).fetchone()[0]
            == "session_message_archive"
        )
        assert connection.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
        assert connection.execute("PRAGMA foreign_key_check").fetchall() == []


def test_schema_sixty_four_migration_adds_git_branch_without_losing_sessions(workspace_tmp_path):
    database = workspace_tmp_path / "schema-64-session-branch.sqlite3"
    store = RunStore(database)
    with store.connection() as connection:
        connection.execute(
            "INSERT INTO sessions(id,channel,account_id,created_at,updated_at) "
            "VALUES('legacy-branch-session','cli','local-user',?,?)",
            (utc_now(), utc_now()),
        )
        connection.execute(
            "INSERT INTO cli_chat_config(session_id,model,workspace,mode) "
            "VALUES('legacy-branch-session','local/model',NULL,'observe')"
        )
        connection.execute("ALTER TABLE cli_chat_config DROP COLUMN git_branch")
        connection.execute("PRAGMA user_version=64")

    migrated = RunStore(database)
    with migrated.connection() as connection:
        columns = {row["name"] for row in connection.execute("PRAGMA table_info(cli_chat_config)")}
        assert "git_branch" in columns
        assert connection.execute("PRAGMA user_version").fetchone()[0] == DATABASE_SCHEMA_VERSION
        migrated_chat = connection.execute(
            "SELECT session_id,model,git_branch FROM cli_chat_config "
            "WHERE session_id='legacy-branch-session'"
        ).fetchone()
        assert tuple(migrated_chat) == ("legacy-branch-session", "local/model", None)
        assert connection.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
        assert connection.execute("PRAGMA foreign_key_check").fetchall() == []


def test_schema_sixty_six_migration_scopes_existing_permission_grants(workspace_tmp_path):
    database = workspace_tmp_path / "schema-66-permission-grants.sqlite3"
    store = RunStore(database)
    with store.connection() as connection:
        connection.execute("DROP INDEX permission_grants_one_active_profile_scope")
        connection.execute("DROP INDEX permission_grants_one_active_session_scope")
        connection.execute("DROP TABLE permission_grants")
        connection.execute(
            "CREATE TABLE permission_grants ("
            "id TEXT PRIMARY KEY, scope TEXT NOT NULL CHECK(scope IN ('web.search')), "
            "granted_at TEXT NOT NULL, granted_by TEXT NOT NULL CHECK(granted_by='local_user'), "
            "source_run_id TEXT NOT NULL, source_request_id TEXT NOT NULL, revoked_at TEXT)"
        )
        connection.execute(
            "CREATE UNIQUE INDEX permission_grants_one_active_scope ON permission_grants(scope) "
            "WHERE revoked_at IS NULL"
        )
        connection.execute(
            "INSERT INTO permission_grants "
            "VALUES('legacy-grant','web.search',?,'local_user','legacy-run','legacy-request',NULL)",
            (utc_now(),),
        )
        connection.execute("PRAGMA user_version=66")

    migrated = RunStore(database)
    with migrated.connection() as connection:
        columns = {row[1] for row in connection.execute("PRAGMA table_info(permission_grants)")}
        assert "session_id" in columns
        assert connection.execute("PRAGMA user_version").fetchone()[0] == DATABASE_SCHEMA_VERSION
        grant = connection.execute(
            "SELECT id,scope,session_id FROM permission_grants WHERE id='legacy-grant'"
        ).fetchone()
        assert tuple(grant) == ("legacy-grant", "web.search", None)
        session_indexes = {
            row[1] for row in connection.execute("PRAGMA index_list(permission_grants)")
        }
        assert "permission_grants_one_active_profile_scope" in session_indexes
        assert "permission_grants_one_active_session_scope" in session_indexes
        assert "permission_grants_one_active_scope" not in session_indexes
        assert connection.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
        assert connection.execute("PRAGMA foreign_key_check").fetchall() == []


def test_schema_sixty_seven_migration_adds_session_mutation_receipts(workspace_tmp_path):
    database = workspace_tmp_path / "schema-67-session-mutation-receipts.sqlite3"
    store = RunStore(database)
    with store.connection() as connection:
        now = utc_now()
        connection.execute(
            "INSERT INTO sessions(id,channel,account_id,title,created_at,updated_at) "
            "VALUES('legacy-metadata','cli','local-user','Keep title',?,?)",
            (now, now),
        )
        connection.execute(
            "INSERT INTO cli_chat_config(session_id,model,workspace,mode) "
            "VALUES('legacy-metadata','local/model',NULL,'observe')"
        )
        connection.execute("DROP TABLE session_mutation_receipts")
        connection.execute("PRAGMA user_version=67")

    migrated = RunStore(database)
    with migrated.connection() as connection:
        assert connection.execute("PRAGMA user_version").fetchone()[0] == DATABASE_SCHEMA_VERSION
        assert (
            connection.execute("SELECT title FROM sessions WHERE id='legacy-metadata'").fetchone()[
                0
            ]
            == "Keep title"
        )
        columns = {
            row["name"]
            for row in connection.execute("PRAGMA table_info(session_mutation_receipts)")
        }
        assert columns == {
            "request_id",
            "session_id",
            "payload_digest",
            "result_revision",
            "created_at",
        }
        assert connection.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
        assert connection.execute("PRAGMA foreign_key_check").fetchall() == []


def test_schema_seventy_one_migration_adds_project_scope_and_preserves_history(
    workspace_tmp_path,
):
    database = workspace_tmp_path / "schema-71-procedure-scope.sqlite3"
    connection = sqlite3.connect(database)
    connection.executescript(
        """
        CREATE TABLE skills (
            id TEXT PRIMARY KEY,
            name TEXT NOT NULL UNIQUE,
            lifecycle_state TEXT NOT NULL,
            active_version INTEGER,
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL
        );
        CREATE TABLE skill_versions (
            skill_id TEXT NOT NULL REFERENCES skills(id) ON DELETE CASCADE,
            version INTEGER NOT NULL,
            content TEXT NOT NULL,
            required_tools TEXT NOT NULL,
            required_permissions TEXT NOT NULL,
            evaluation_evidence TEXT NOT NULL,
            created_at TEXT NOT NULL,
            PRIMARY KEY(skill_id, version)
        );
        INSERT INTO skills VALUES('legacy-skill','Legacy procedure','candidate',NULL,'t0','t0');
        INSERT INTO skill_versions VALUES('legacy-skill',1,'Keep body','[]','[]','{}','t0');
        PRAGMA user_version=71;
        """
    )
    connection.close()

    migrated = RunStore(database)
    with migrated.connection() as connection:
        row = connection.execute(
            "SELECT name,scope_path FROM skills WHERE id='legacy-skill'"
        ).fetchone()
        assert tuple(row) == ("Legacy procedure", None)
        assert (
            connection.execute(
                "SELECT content FROM skill_versions WHERE skill_id='legacy-skill' AND version=1"
            ).fetchone()[0]
            == "Keep body"
        )
        assert connection.execute("PRAGMA user_version").fetchone()[0] == DATABASE_SCHEMA_VERSION
        assert connection.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
        assert connection.execute("PRAGMA foreign_key_check").fetchall() == []
        assert connection.execute("PRAGMA foreign_keys").fetchone()[0] == 1


def test_schema_seventy_two_scopes_procedure_name_uniqueness_and_preserves_versions(
    workspace_tmp_path,
):
    database = workspace_tmp_path / "schema-72-procedure-scope-names.sqlite3"
    connection = sqlite3.connect(database)
    connection.execute("PRAGMA foreign_keys=ON")
    connection.executescript(
        """
        CREATE TABLE skills (
            id TEXT PRIMARY KEY,
            name TEXT NOT NULL UNIQUE,
            lifecycle_state TEXT NOT NULL,
            active_version INTEGER,
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL,
            scope_path TEXT
        );
        CREATE TABLE skill_versions (
            skill_id TEXT NOT NULL REFERENCES skills(id) ON DELETE CASCADE,
            version INTEGER NOT NULL,
            content TEXT NOT NULL,
            required_tools TEXT NOT NULL,
            required_permissions TEXT NOT NULL,
            evaluation_evidence TEXT NOT NULL,
            created_at TEXT NOT NULL,
            PRIMARY KEY(skill_id, version)
        );
        CREATE TABLE skill_version_assets (
            skill_id TEXT NOT NULL,
            version INTEGER NOT NULL,
            relative_path TEXT NOT NULL,
            media_type TEXT NOT NULL,
            size_bytes INTEGER NOT NULL,
            sha256 TEXT NOT NULL,
            content BLOB NOT NULL,
            PRIMARY KEY(skill_id,version,relative_path),
            FOREIGN KEY(skill_id,version) REFERENCES skill_versions(skill_id,version) ON DELETE CASCADE
        );
        CREATE TABLE skill_lifecycle_events (
            skill_id TEXT NOT NULL REFERENCES skills(id) ON DELETE CASCADE,
            sequence INTEGER NOT NULL,
            payload TEXT NOT NULL,
            created_at TEXT NOT NULL,
            PRIMARY KEY(skill_id,sequence)
        );
        CREATE TABLE skill_pins (
            skill_id TEXT PRIMARY KEY REFERENCES skills(id) ON DELETE CASCADE,
            actor TEXT NOT NULL CHECK(actor='local-user'),
            created_at TEXT NOT NULL
        );
        CREATE TABLE skill_python_dependency_locks (
            skill_id TEXT NOT NULL,
            skill_version INTEGER NOT NULL,
            environment_digest TEXT NOT NULL CHECK(length(environment_digest)=64),
            source_sha256 TEXT NOT NULL CHECK(length(source_sha256)=64),
            lock_json TEXT NOT NULL,
            decision TEXT NOT NULL DEFAULT 'pending_review'
                CHECK(decision IN ('pending_review','approved','rejected')),
            created_at TEXT NOT NULL,
            reviewed_at TEXT,
            PRIMARY KEY(skill_id,skill_version,environment_digest),
            FOREIGN KEY(skill_id,skill_version)
                REFERENCES skill_versions(skill_id,version) ON DELETE CASCADE
        );
        CREATE TABLE skill_npm_dependency_locks (
            skill_id TEXT NOT NULL,
            skill_version INTEGER NOT NULL,
            environment_digest TEXT NOT NULL CHECK(length(environment_digest)=64),
            source_sha256 TEXT NOT NULL CHECK(length(source_sha256)=64),
            lock_json TEXT NOT NULL,
            decision TEXT NOT NULL DEFAULT 'pending_review'
                CHECK(decision IN ('pending_review','approved','rejected')),
            created_at TEXT NOT NULL,
            reviewed_at TEXT,
            PRIMARY KEY(skill_id,skill_version,environment_digest),
            FOREIGN KEY(skill_id,skill_version)
                REFERENCES skill_versions(skill_id,version) ON DELETE CASCADE
        );
        CREATE TABLE skill_python_dependency_environments (
            skill_id TEXT NOT NULL,
            skill_version INTEGER NOT NULL,
            environment_digest TEXT NOT NULL CHECK(length(environment_digest)=64),
            distribution TEXT NOT NULL,
            tree_sha256 TEXT NOT NULL CHECK(length(tree_sha256)=64),
            installed_bytes INTEGER NOT NULL CHECK(installed_bytes BETWEEN 1 AND 671088640),
            file_count INTEGER NOT NULL CHECK(file_count BETWEEN 1 AND 20000),
            installed_at TEXT NOT NULL,
            PRIMARY KEY(skill_id,skill_version,environment_digest),
            FOREIGN KEY(skill_id,skill_version,environment_digest)
                REFERENCES skill_python_dependency_locks(skill_id,skill_version,environment_digest)
                ON DELETE CASCADE
        );
        CREATE TABLE skill_npm_dependency_environments (
            skill_id TEXT NOT NULL,
            skill_version INTEGER NOT NULL,
            environment_digest TEXT NOT NULL CHECK(length(environment_digest)=64),
            distribution TEXT NOT NULL,
            node_version TEXT NOT NULL,
            npm_version TEXT NOT NULL,
            tree_sha256 TEXT NOT NULL CHECK(length(tree_sha256)=64),
            installed_bytes INTEGER NOT NULL CHECK(installed_bytes BETWEEN 1 AND 1610612736),
            file_count INTEGER NOT NULL CHECK(file_count BETWEEN 1 AND 50000),
            installed_at TEXT NOT NULL,
            PRIMARY KEY(skill_id,skill_version,environment_digest),
            FOREIGN KEY(skill_id,skill_version,environment_digest)
                REFERENCES skill_npm_dependency_locks(skill_id,skill_version,environment_digest)
                ON DELETE CASCADE
        );
        INSERT INTO skills VALUES
            ('legacy-skill','Existing profile procedure','candidate',NULL,'t0','t0',NULL);
        INSERT INTO skill_versions VALUES
            ('legacy-skill',1,'Keep immutable procedure body','[]','[]','{}','t0');
        INSERT INTO skill_version_assets VALUES
            ('legacy-skill',1,'notes/readme.md','text/markdown',7,'hash',X'7072657365727665');
        INSERT INTO skill_lifecycle_events VALUES
            ('legacy-skill',1,'{"action":"activate"}','t1');
        INSERT INTO skill_pins VALUES('legacy-skill','local-user','t1');
        INSERT INTO skill_python_dependency_locks VALUES
            ('legacy-skill',1,printf('%064d',1),printf('%064d',2),'{"wheels":[]}','approved','t1',NULL);
        INSERT INTO skill_python_dependency_environments VALUES
            ('legacy-skill',1,printf('%064d',1),'sample-python',printf('%064d',3),4,1,'t2');
        INSERT INTO skill_npm_dependency_locks VALUES
            ('legacy-skill',1,printf('%064d',4),printf('%064d',5),'{"packages":[]}','approved','t1',NULL);
        INSERT INTO skill_npm_dependency_environments VALUES
            ('legacy-skill',1,printf('%064d',4),'sample-npm','v22.0.0','10.0.0',
                printf('%064d',6),5,1,'t2');
        PRAGMA user_version=72;
        """
    )
    connection.close()

    migrated = RunStore(database)
    with migrated.connection() as connection:
        row = connection.execute(
            "SELECT name,scope_path FROM skills WHERE id='legacy-skill'"
        ).fetchone()
        assert tuple(row) == ("Existing profile procedure", None)
        assert (
            connection.execute(
                "SELECT content FROM skill_versions WHERE skill_id='legacy-skill' AND version=1"
            ).fetchone()[0]
            == "Keep immutable procedure body"
        )
        assert tuple(
            connection.execute(
                "SELECT relative_path,content,sha256 FROM skill_version_assets "
                "WHERE skill_id='legacy-skill' AND version=1"
            ).fetchone()
        ) == ("notes/readme.md", b"preserve", hashlib.sha256(b"preserve").hexdigest())
        assert (
            connection.execute(
                "SELECT payload FROM skill_lifecycle_events WHERE skill_id='legacy-skill'"
            ).fetchone()[0]
            == '{"action":"activate"}'
        )
        assert (
            connection.execute(
                "SELECT actor FROM skill_pins WHERE skill_id='legacy-skill'"
            ).fetchone()[0]
            == "local-user"
        )
        assert (
            connection.execute(
                "SELECT decision FROM skill_python_dependency_locks WHERE skill_id='legacy-skill'"
            ).fetchone()[0]
            == "approved"
        )
        assert (
            connection.execute(
                "SELECT distribution FROM skill_python_dependency_environments "
                "WHERE skill_id='legacy-skill'"
            ).fetchone()[0]
            == "sample-python"
        )
        assert (
            connection.execute(
                "SELECT decision FROM skill_npm_dependency_locks WHERE skill_id='legacy-skill'"
            ).fetchone()[0]
            == "approved"
        )
        assert (
            connection.execute(
                "SELECT distribution FROM skill_npm_dependency_environments "
                "WHERE skill_id='legacy-skill'"
            ).fetchone()[0]
            == "sample-npm"
        )
        assert connection.execute("PRAGMA user_version").fetchone()[0] == DATABASE_SCHEMA_VERSION
        assert connection.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
        assert connection.execute("PRAGMA foreign_key_check").fetchall() == []
        assert connection.execute("PRAGMA foreign_keys").fetchone()[0] == 1

    project_a = workspace_tmp_path / "scope-names-a"
    project_b = workspace_tmp_path / "scope-names-b"
    project_a.mkdir()
    project_b.mkdir()
    skills = SkillStore(migrated)

    def draft(name: str, content: str) -> SkillDraft:
        return SkillDraft(
            name=name,
            content=content,
            required_tools=[],
            required_permissions=[],
        )

    project_shadow = skills.create(
        draft("Existing profile procedure", "project shadow"),
        scope_path=str(project_a),
    )
    assert project_shadow["name"] == "Existing profile procedure"
    assert project_shadow["scope_path"] == str(project_a.resolve()).casefold()
    first = skills.create(draft("shared-project-name", "project A"), scope_path=str(project_a))
    second = skills.create(draft("shared-project-name", "project B"), scope_path=str(project_b))
    assert first["id"] != second["id"]
    with pytest.raises(SkillConflict, match="already exists"):
        skills.create(draft("shared-project-name", "duplicate in A"), scope_path=str(project_a))
    with pytest.raises(sqlite3.IntegrityError), migrated.connection() as connection:
        connection.execute(
            "UPDATE skills SET name='Existing profile procedure' WHERE id=?",
            (first["id"],),
        )

    for project, expected in ((project_a, first["id"]), (project_b, second["id"])):
        catalog = skills.catalog(workspace=str(project))
        assert any(item["id"] == expected for item in catalog["procedures"])
        other = second["id"] if expected == first["id"] else first["id"]
        assert all(item["id"] != other for item in catalog["procedures"])


def test_schema_seventy_three_migration_allows_project_profile_name_override(workspace_tmp_path):
    database = workspace_tmp_path / "schema-seventy-three-project-name-override.sqlite3"
    store = RunStore(database)
    skills = SkillStore(store)
    profile = skills.create(
        SkillDraft(
            name="Shared procedure",
            content="Profile instructions",
            required_tools=[],
            required_permissions=[],
        )
    )
    project = workspace_tmp_path / "project-override"
    project.mkdir()
    skills.create(
        SkillDraft(
            name="Different project procedure",
            content="Existing project instructions",
            required_tools=[],
            required_permissions=[],
        ),
        scope_path=str(project),
    )

    with store.connection() as connection:
        connection.execute(
            "CREATE TRIGGER skills_scope_name_insert BEFORE INSERT ON skills "
            "WHEN (NEW.scope_path IS NULL AND EXISTS ("
            "SELECT 1 FROM skills WHERE scope_path IS NOT NULL AND name=NEW.name)) "
            "OR (NEW.scope_path IS NOT NULL AND EXISTS ("
            "SELECT 1 FROM skills WHERE scope_path IS NULL AND name=NEW.name)) "
            "BEGIN SELECT RAISE(ABORT,'Procedure name conflicts with profile scope'); END"
        )
        connection.execute(
            "CREATE TRIGGER skills_scope_name_update BEFORE UPDATE OF name,scope_path ON skills "
            "WHEN (NEW.scope_path IS NULL AND EXISTS ("
            "SELECT 1 FROM skills WHERE scope_path IS NOT NULL AND name=NEW.name AND id<>NEW.id)) "
            "OR (NEW.scope_path IS NOT NULL AND EXISTS ("
            "SELECT 1 FROM skills WHERE scope_path IS NULL AND name=NEW.name AND id<>NEW.id)) "
            "BEGIN SELECT RAISE(ABORT,'Procedure name conflicts with profile scope'); END"
        )
        connection.execute("PRAGMA user_version=73")

    upgraded = RunStore(database)
    with upgraded.connection() as connection:
        assert connection.execute("PRAGMA user_version").fetchone()[0] == DATABASE_SCHEMA_VERSION
        assert (
            connection.execute(
                "SELECT COUNT(*) FROM sqlite_master WHERE type='trigger' "
                "AND name IN ('skills_scope_name_insert','skills_scope_name_update')"
            ).fetchone()[0]
            == 0
        )
        assert connection.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
        assert connection.execute("PRAGMA foreign_key_check").fetchall() == []

    upgraded_skills = SkillStore(upgraded)
    project_override = upgraded_skills.create(
        SkillDraft(
            name="Shared procedure",
            content="Project instructions",
            required_tools=[],
            required_permissions=[],
        ),
        scope_path=str(project),
    )
    assert project_override["scope_path"] == str(project.resolve()).casefold()
    assert upgraded_skills.get(profile["id"])["name"] == "Shared procedure"
    with pytest.raises(SkillConflict, match="name already exists"):
        upgraded_skills.create(
            SkillDraft(
                name="Shared procedure",
                content="Duplicate project instructions",
                required_tools=[],
                required_permissions=[],
            ),
            scope_path=str(project),
        )


def test_schema_seventy_seven_adds_profile_disabled_procedure_names(workspace_tmp_path):
    database = workspace_tmp_path / "schema-seventy-seven-disabled-procedures.sqlite3"
    original = RunStore(database)
    skills = SkillStore(original)
    saved = skills.create(
        SkillDraft(
            name="Existing reusable procedure",
            content="Preserve this procedure.",
            required_tools=[],
            required_permissions=[],
        )
    )
    with original.connection() as connection:
        connection.execute("DROP TABLE disabled_procedure_names")
        connection.execute("PRAGMA user_version=77")

    upgraded = RunStore(database)
    with upgraded.connection() as connection:
        assert connection.execute("PRAGMA user_version").fetchone()[0] == DATABASE_SCHEMA_VERSION
        assert (
            connection.execute("SELECT COUNT(*) FROM disabled_procedure_names").fetchone()[0] == 0
        )
        assert connection.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
        assert connection.execute("PRAGMA foreign_key_check").fetchall() == []
    restored = SkillStore(upgraded).get(saved["id"])
    assert restored["name"] == "Existing reusable procedure"
    assert restored["disabled"] is False
