"""Seed and verify disposable backup data for installed-package acceptance."""

from __future__ import annotations

import argparse
import hashlib
import json
import sqlite3
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from xaa.storage.runs import DATABASE_SCHEMA_VERSION, RunStore
from xaa.storage.schedules import ScheduleStore, parse_local_time
from xaa.storage.tasks import TaskDefinition, TaskStore


def downgrade_to_schema_35(db: sqlite3.Connection) -> None:
    """Remove post-schema-35 structures from a freshly seeded current database."""
    for table in (
        "task_identity_memories",
        "ntfy_delivery_reconciliations",
        "ntfy_messages",
        "docker_sessions",
        "skill_python_dependency_locks",
        "skill_python_dependency_environments",
        "skill_npm_dependency_locks",
        "skill_npm_dependency_environments",
        "idempotent_schedule_requests",
        "a2a_outbound_tasks",
        "a2a_outbound_peers",
        "a2a_push_outbox",
        "a2a_push_configs",
        "deleted_api_responses",
        "openai_files",
    ):
        db.execute(f"DROP TABLE {table}")
    db.execute("DROP INDEX IF EXISTS schedules_job_id_idx")
    for table, column in (
        ("specialist_profiles", "procedure_skill_id"),
        ("specialist_profiles", "procedure_python_environment_digest"),
        ("specialist_profiles", "procedure_npm_environment_digest"),
        ("tasks", "procedure_snapshot"),
        ("artifacts", "original_filename"),
        ("memories", "source_uri"),
        ("a2a_listener_settings", "tls_cert_path"),
        ("a2a_listener_settings", "tls_key_path"),
    ):
        db.execute(f"ALTER TABLE {table} DROP COLUMN {column}")
    db.execute(
        "CREATE TABLE schedules_schema35 ("
        "id TEXT PRIMARY KEY,objective TEXT NOT NULL,recurrence TEXT NOT NULL,"
        "mode TEXT NOT NULL DEFAULT 'observe',timezone TEXT NOT NULL,"
        "missed_run_policy TEXT NOT NULL,overlap_policy TEXT NOT NULL,quiet_hours TEXT,"
        "delivery_destination TEXT,failure_notification_destination TEXT,"
        "enabled INTEGER NOT NULL DEFAULT 1,created_at TEXT NOT NULL,updated_at TEXT NOT NULL)"
    )
    db.execute(
        "INSERT INTO schedules_schema35 SELECT id,objective,recurrence,mode,timezone,"
        "missed_run_policy,overlap_policy,quiet_hours,delivery_destination,"
        "failure_notification_destination,enabled,created_at,updated_at FROM schedules"
    )
    db.execute("DROP TABLE schedules")
    db.execute("ALTER TABLE schedules_schema35 RENAME TO schedules")
    db.execute("DROP TABLE a2a_listener_settings")
    remaining_tables = {
        row[0]
        for row in db.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'"
        )
    }
    post_35_tables = {
        "a2a_listener_settings",
        "a2a_outbound_peers",
        "a2a_outbound_tasks",
        "a2a_push_configs",
        "a2a_push_outbox",
        "deleted_api_responses",
        "docker_sessions",
        "idempotent_schedule_requests",
        "ntfy_delivery_reconciliations",
        "ntfy_messages",
        "openai_files",
        "skill_npm_dependency_environments",
        "skill_npm_dependency_locks",
        "skill_python_dependency_environments",
        "skill_python_dependency_locks",
        "task_identity_memories",
    }
    if remaining_tables & post_35_tables:
        raise RuntimeError("Schema-35 fixture retains post-schema-35 tables.")
    for table, columns in {
        "specialist_profiles": {
            "procedure_skill_id",
            "procedure_python_environment_digest",
            "procedure_npm_environment_digest",
        },
        "tasks": {"procedure_snapshot"},
        "artifacts": {"original_filename"},
        "schedules": {"name", "job_id"},
    }.items():
        remaining_columns = {row[1] for row in db.execute(f'PRAGMA table_info("{table}")')}
        if remaining_columns & columns:
            raise RuntimeError(f"Schema-35 fixture retains post-schema-35 columns in {table}.")
    db.execute("PRAGMA user_version=35")


def downgrade_to_schema_1(db: sqlite3.Connection) -> None:
    """Reconstruct the populated schema-1 core from a current fixture database."""
    db.execute("PRAGMA foreign_keys=OFF")
    for row in db.execute("SELECT name FROM sqlite_master WHERE type='trigger'").fetchall():
        db.execute(f'DROP TRIGGER "{row["name"]}"')
    for index_name in ("conversation_fts", "cli_session_fts"):
        if db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (index_name,)
        ).fetchone():
            db.execute(f'DROP TABLE "{index_name}"')
    legacy_tables = {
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
    tables = {
        row["name"]
        for row in db.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'"
        ).fetchall()
    }
    if not legacy_tables.issubset(tables):
        raise RuntimeError("The schema-1 fixture is missing a legacy core table.")
    for table in tables - legacy_tables:
        db.execute(f'DROP TABLE "{table}"')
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
        existing = {row["name"] for row in db.execute(f'PRAGMA table_info("{table}")')}
        for column in columns:
            if column in existing:
                db.execute(f'ALTER TABLE "{table}" DROP COLUMN "{column}"')
    db.execute("DROP INDEX tool_calls_run_provider_idx")
    db.execute("ALTER TABLE tool_calls DROP COLUMN provider_call_id")
    db.execute("PRAGMA user_version=1")


def seed_schema_1(directory: Path, report_path: Path) -> None:
    directory.mkdir(parents=True, exist_ok=False)
    store = RunStore(directory / "xaa.sqlite3")
    attachment_bytes = b"schema-1 installed migration attachment\n\x00\xff"
    run = store.create_run(
        objective="Preserve schema-1 history through installed migration",
        acceptance_criteria=["Preserve run, task, schedule, attachment, and approval history"],
        workspace=None,
        mode="observe",
        model=None,
        document_bytes=attachment_bytes,
        document_media_type="application/pdf",
        document_text="Schema-1 migration evidence",
        document_filename="legacy-acceptance.pdf",
    )
    run_id = str(run["id"])
    artifact = next(
        item for item in store.list_artifacts(run_id) if item["provenance"] == "user.input_document"
    )
    lease = store.acquire_lease(run_id, "schema-1-migration-fixture")
    if lease is None:
        raise RuntimeError("Could not lease the schema-1 migration fixture run.")
    TaskStore(store).save_plan(
        run_id,
        lease,
        [TaskDefinition(id="legacy-task", objective="Preserve the schema-1 task")],
    )
    schedule = ScheduleStore(store).create(
        objective="Preserve the schema-1 schedule",
        acceptance_criteria=[],
        workspace=None,
        model="fixture/no-inference",
        start_at=parse_local_time("2030-01-02T12:00"),
        frequency="daily",
        timezone="UTC",
        missed_run_policy="skip",
        max_iterations=4,
        max_seconds=60,
    )
    now = datetime.now(UTC).isoformat()
    with store.connection() as connection:
        connection.execute(
            "INSERT INTO memories(id,kind,scope,content,provenance,confidence,created_at,updated_at,schema_version) "
            "VALUES ('legacy-preference', 'preference', 'local-user', 'Keep answers concise', 'user', 1.0, ?, ?, 1)",
            (now, now),
        )
        # The RunStore connection enforces foreign keys, and SQLite ignores a
        # foreign_keys PRAGMA while a transaction is active. Commit the seeded
        # preference before the schema downgrade so its explicit FK-off window
        # takes effect; re-enable enforcement before adding the legacy rows.
        connection.commit()
        downgrade_to_schema_1(connection)
        connection.commit()
        connection.execute("PRAGMA foreign_keys=ON")
        if connection.execute("PRAGMA foreign_keys").fetchone()[0] != 1:
            raise RuntimeError(
                "Could not restore foreign-key enforcement for the schema-1 fixture."
            )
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
            ("legacy-approval", run_id, "legacy-call", now),
        )
        store.record_event(
            connection,
            run_id,
            "tool.completed",
            {"call_id": "legacy-call", "internal": False},
        )
        if connection.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
            raise RuntimeError("The reconstructed schema-1 fixture failed SQLite integrity.")
        if connection.execute("PRAGMA foreign_key_check").fetchall():
            raise RuntimeError("The reconstructed schema-1 fixture has foreign-key errors.")
    report = {
        "seeded_schema_version": 1,
        "run_id": run_id,
        "task_id": f"{run_id}:legacy-task",
        "schedule_id": schedule["id"],
        "artifact_id": artifact["id"],
        "artifact_hex": attachment_bytes.hex(),
        "artifact_sha256": hashlib.sha256(attachment_bytes).hexdigest(),
        "attachment_size_bytes": len(attachment_bytes),
    }
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")


def verify_schema_1(directory: Path, fixture_path: Path, report_path: Path) -> None:
    fixture: dict[str, Any] = json.loads(fixture_path.read_text(encoding="utf-8"))
    store = RunStore(directory / "xaa.sqlite3")
    run_id = str(fixture["run_id"])
    run = store.get_run(run_id)
    tasks = TaskStore(store).records(run_id)
    schedule = ScheduleStore(store).get(str(fixture["schedule_id"]))
    artifact = store.get_artifact(str(fixture["artifact_id"]))
    if artifact is None:
        raise AssertionError("Schema-1 artifact metadata was not preserved.")
    attachment_path = directory / "artifacts" / str(artifact["storage_key"])
    attachment: bytes = attachment_path.read_bytes()
    expected_attachment = bytes.fromhex(str(fixture["artifact_hex"]))
    with store.connection() as connection:
        schema_version = int(connection.execute("PRAGMA user_version").fetchone()[0])
        integrity = str(connection.execute("PRAGMA integrity_check").fetchone()[0])
        foreign_keys = connection.execute("PRAGMA foreign_key_check").fetchall()
        tool_call = connection.execute(
            "SELECT id,provider_call_id FROM tool_calls WHERE id='legacy-call'"
        ).fetchone()
        approval = connection.execute(
            "SELECT tool_call_id FROM approvals WHERE id='legacy-approval'"
        ).fetchone()
        memory = connection.execute(
            "SELECT content FROM memories WHERE id='legacy-preference'"
        ).fetchone()
    checks: dict[str, bool] = {
        "seeded_from_schema_1": fixture.get("seeded_schema_version") == 1,
        "current_schema_after_upgrade": schema_version == DATABASE_SCHEMA_VERSION,
        "run_preserved": run is not None
        and run["objective"] == "Preserve schema-1 history through installed migration",
        "task_preserved": bool(tasks) and tasks[0]["objective"] == "Preserve the schema-1 task",
        "schedule_preserved": schedule is not None
        and schedule["objective"] == "Preserve the schema-1 schedule",
        "attachment_bytes_preserved": attachment == expected_attachment,
        "attachment_digest_preserved": hashlib.sha256(attachment).hexdigest()
        == str(fixture["artifact_sha256"]),
        "legacy_tool_call_reference_preserved": tool_call is not None
        and tuple(tool_call) == ("legacy-call", "legacy-call"),
        "legacy_approval_reference_preserved": approval is not None
        and approval["tool_call_id"] == "legacy-call",
        "preference_preserved": memory is not None and memory["content"] == "Keep answers concise",
        "database_integrity_ok": integrity == "ok",
        "foreign_key_check_empty": not foreign_keys,
    }
    if not all(checks.values()):
        raise AssertionError(f"Schema-1 installed migration verification failed: {checks}")
    report: dict[str, Any] = {
        "passed": True,
        "seeded_schema_version": 1,
        "current_schema_version": schema_version,
        "run_id": run_id,
        "attachment_sha256": str(fixture["artifact_sha256"]),
        "attachment_size_bytes": len(attachment),
        "database_integrity": integrity,
        "foreign_key_violations": len(foreign_keys),
        "checks": checks,
    }
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")


def seed(directory: Path, report_path: Path) -> None:
    directory.mkdir(parents=True, exist_ok=True)
    if any((directory / name).exists() for name in ("xaa.sqlite3", "artifacts", "backups")):
        raise FileExistsError(
            "The disposable backup fixture data path already contains X.A.A. data."
        )
    store = RunStore(directory / "xaa.sqlite3")
    run = store.create_run(
        objective="Installed package backup and restore acceptance",
        acceptance_criteria=["Restore the durable run and managed binary artifact"],
        workspace=None,
        mode="observe",
        model=None,
    )
    run_id = str(run["id"])
    lease = store.acquire_lease(run_id, "installed-backup-acceptance")
    if lease is None:
        raise RuntimeError("Could not acquire the disposable run lease.")
    payload = b"Installed X.A.A. backup fixture\n\x00\xff\n"
    artifact_key = "installed-acceptance.bin"
    artifact_root = directory / "artifacts"
    artifact_root.mkdir()
    (artifact_root / artifact_key).write_bytes(payload)
    artifact = store.register_artifact(
        run_id,
        lease,
        artifact_key,
        provenance="disposable installed-package acceptance fixture",
    )
    task_id = f"{run_id}:installed-upgrade-task"
    TaskStore(store).save_plan(
        run_id,
        lease,
        [
            TaskDefinition(
                id="installed-upgrade-task",
                objective="Preserve the legacy task through package upgrade",
            )
        ],
    )
    schedule = ScheduleStore(store).create(
        objective="Preserve the legacy schedule through package upgrade",
        acceptance_criteria=[],
        workspace=None,
        model="fixture/no-inference",
        start_at=parse_local_time("2030-01-02T12:00"),
        frequency="daily",
        timezone="UTC",
        missed_run_policy="skip",
        max_iterations=4,
        max_seconds=60,
    )
    if not store.release_lease(run_id, lease):
        raise RuntimeError("Could not release the disposable run lease.")
    persisted_run = store.get_run(run_id)
    if persisted_run is None:
        raise RuntimeError("The disposable run was not persisted.")
    expected_artifact = store.get_artifact(str(artifact["id"]))
    if expected_artifact is None:
        raise RuntimeError("The disposable artifact metadata was not persisted.")
    # original_filename was introduced after schema 35; the legacy row has no value.
    expected_artifact["original_filename"] = None
    report: dict[str, Any] = {
        "fixture": "installed-package-backup-restore",
        "directory": str(directory.resolve()),
        "run": persisted_run,
        "events": store.list_events(run_id),
        "artifact": expected_artifact,
        "artifact_key": artifact_key,
        "artifact_hex": payload.hex(),
        "artifact_sha256": hashlib.sha256(payload).hexdigest(),
        "task_id": task_id,
        "schedule_id": schedule["id"],
        "memory_id": "installed-legacy-preference",
    }
    # Build a populated current database, then reverse schema 36..48 so the
    # installed engine must apply those migrations to the preserved records.
    with sqlite3.connect(directory / "xaa.sqlite3") as db:
        db.execute(
            "INSERT INTO memories(id,kind,scope,content,provenance,confidence,created_at,updated_at,schema_version) "
            "VALUES (?, 'preference', 'local-user', 'Keep answers concise', 'user', 1.0, ?, ?, 1)",
            (
                report["memory_id"],
                datetime.now(UTC).isoformat(),
                datetime.now(UTC).isoformat(),
            ),
        )
        downgrade_to_schema_35(db)
        db.commit()
        seeded_version = int(db.execute("PRAGMA user_version").fetchone()[0])
        integrity = str(db.execute("PRAGMA integrity_check").fetchone()[0])
        foreign_keys = db.execute("PRAGMA foreign_key_check").fetchall()
        docker_session_table = db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='docker_sessions'"
        ).fetchone()
        post_35_tables = {
            "a2a_listener_settings",
            "a2a_outbound_peers",
            "a2a_outbound_tasks",
            "a2a_push_configs",
            "a2a_push_outbox",
            "deleted_api_responses",
            "docker_sessions",
            "idempotent_schedule_requests",
            "ntfy_delivery_reconciliations",
            "ntfy_messages",
            "openai_files",
            "skill_npm_dependency_environments",
            "skill_npm_dependency_locks",
            "skill_python_dependency_environments",
            "skill_python_dependency_locks",
            "task_identity_memories",
        }
        post_35_tables_present = sorted(
            table
            for table in post_35_tables
            if db.execute(
                "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (table,)
            ).fetchone()
        )
        post_35_columns_present = {
            table: sorted(columns & {row[1] for row in db.execute(f'PRAGMA table_info("{table}")')})
            for table, columns in {
                "specialist_profiles": {
                    "procedure_skill_id",
                    "procedure_python_environment_digest",
                    "procedure_npm_environment_digest",
                },
                "schedules": {"name", "job_id"},
                "tasks": {"procedure_snapshot"},
                "artifacts": {"original_filename"},
            }.items()
        }
    if (
        seeded_version != 35
        or integrity != "ok"
        or foreign_keys
        or post_35_tables_present
        or any(post_35_columns_present.values())
    ):
        raise RuntimeError("Could not construct a valid schema-35 installed upgrade fixture.")
    if docker_session_table is not None:
        raise RuntimeError(
            "The schema-35 fixture unexpectedly contains the Docker session journal."
        )
    report["seeded_schema_version"] = seeded_version
    report["schema_downgrade_integrity"] = integrity
    report["schema_downgrade_foreign_key_violations"] = len(foreign_keys)
    report["docker_session_journal_absent_before_upgrade"] = docker_session_table is None
    report["post_schema_35_tables_present"] = post_35_tables_present
    report["post_schema_35_columns_present"] = post_35_columns_present
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")


def verify(directory: Path, fixture_path: Path, report_path: Path) -> None:
    fixture: dict[str, Any] = json.loads(fixture_path.read_text(encoding="utf-8"))
    store = RunStore(directory / "xaa.sqlite3")
    run_id = str(fixture["run"]["id"])
    run = store.get_run(run_id)
    events = store.list_events(run_id)
    artifact = store.get_artifact(str(fixture["artifact"]["id"]))
    artifact_key = str(fixture["artifact_key"])
    artifact_bytes = (directory / "artifacts" / artifact_key).read_bytes()
    database_uri = (directory / "xaa.sqlite3").resolve().as_uri() + "?mode=ro"
    with sqlite3.connect(database_uri, uri=True) as db:
        schema_version = int(db.execute("PRAGMA user_version").fetchone()[0])
        integrity = db.execute("PRAGMA integrity_check").fetchone()[0]
        foreign_keys = db.execute("PRAGMA foreign_key_check").fetchall()
        docker_session_table = db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='docker_sessions'"
        ).fetchone()
        docker_session_index = db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='index' "
            "AND name='docker_sessions_state_updated'"
        ).fetchone()
    with sqlite3.connect(database_uri, uri=True) as db:
        tables = {row[0] for row in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        task = db.execute(
            "SELECT objective,procedure_snapshot FROM tasks WHERE id=?",
            (fixture["task_id"],),
        ).fetchone()
        schedule = db.execute(
            "SELECT objective FROM schedules WHERE id=?", (fixture["schedule_id"],)
        ).fetchone()
        memory = db.execute(
            "SELECT content,source_uri FROM memories WHERE id=?", (fixture["memory_id"],)
        ).fetchone()
    checks = {
        "seeded_from_schema_35": fixture.get("seeded_schema_version") == 35,
        "docker_session_journal_absent_before_upgrade": fixture.get(
            "docker_session_journal_absent_before_upgrade"
        )
        is True,
        "current_schema_after_upgrade": schema_version == DATABASE_SCHEMA_VERSION,
        "docker_session_journal_created": docker_session_table is not None,
        "docker_session_lifecycle_index_created": docker_session_index is not None,
        "push_notification_tables_created": {
            "a2a_push_configs",
            "a2a_push_outbox",
        }.issubset(tables),
        "run_matches": run == fixture["run"],
        "events_match": events == fixture["events"],
        "artifact_metadata_matches": artifact == fixture["artifact"],
        "artifact_bytes_match": artifact_bytes == bytes.fromhex(str(fixture["artifact_hex"])),
        "artifact_digest_matches": hashlib.sha256(artifact_bytes).hexdigest()
        == fixture["artifact_sha256"],
        "task_matches": task == ("Preserve the legacy task through package upgrade", None),
        "schedule_matches": schedule == ("Preserve the legacy schedule through package upgrade",),
        "preference_matches": memory == ("Keep answers concise", None),
        "database_integrity_ok": integrity == "ok",
        "foreign_key_check_empty": not foreign_keys,
    }
    if not all(checks.values()):
        raise AssertionError(f"Installed restore verification failed: {checks}")
    result = {
        "passed": True,
        "restored_directory": str(directory.resolve()),
        "run_id": run_id,
        "event_count": len(events),
        "artifact_id": fixture["artifact"]["id"],
        "artifact_size_bytes": len(artifact_bytes),
        "artifact_sha256": hashlib.sha256(artifact_bytes).hexdigest(),
        "seeded_schema_version": fixture["seeded_schema_version"],
        "current_schema_version": schema_version,
        "database_integrity": integrity,
        "foreign_key_violations": len(foreign_keys),
        "checks": checks,
    }
    report_path.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(result, indent=2))


def main() -> None:
    parser = argparse.ArgumentParser()
    subparsers = parser.add_subparsers(dest="action", required=True)
    seed_parser = subparsers.add_parser("seed")
    seed_parser.add_argument("--directory", type=Path, required=True)
    seed_parser.add_argument("--report", type=Path, required=True)
    verify_parser = subparsers.add_parser("verify")
    verify_parser.add_argument("--directory", type=Path, required=True)
    verify_parser.add_argument("--fixture", type=Path, required=True)
    verify_parser.add_argument("--report", type=Path, required=True)
    seed_v1_parser = subparsers.add_parser("seed-schema-1")
    seed_v1_parser.add_argument("--directory", type=Path, required=True)
    seed_v1_parser.add_argument("--report", type=Path, required=True)
    verify_v1_parser = subparsers.add_parser("verify-schema-1")
    verify_v1_parser.add_argument("--directory", type=Path, required=True)
    verify_v1_parser.add_argument("--fixture", type=Path, required=True)
    verify_v1_parser.add_argument("--report", type=Path, required=True)
    args = parser.parse_args()
    if args.action == "seed":
        seed(args.directory, args.report)
    elif args.action == "verify":
        verify(args.directory, args.fixture, args.report)
    elif args.action == "seed-schema-1":
        seed_schema_1(args.directory, args.report)
    else:
        verify_schema_1(args.directory, args.fixture, args.report)


if __name__ == "__main__":
    main()
