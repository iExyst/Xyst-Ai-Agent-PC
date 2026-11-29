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
    ):
        db.execute(f"DROP TABLE {table}")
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
    db.execute("DROP TABLE a2a_listener_settings")
    db.execute("PRAGMA user_version=35")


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
    if seeded_version != 35 or integrity != "ok" or foreign_keys:
        raise RuntimeError("Could not construct a valid schema-35 installed upgrade fixture.")
    if docker_session_table is not None:
        raise RuntimeError(
            "The schema-35 fixture unexpectedly contains the Docker session journal."
        )
    report["seeded_schema_version"] = seeded_version
    report["schema_downgrade_integrity"] = integrity
    report["schema_downgrade_foreign_key_violations"] = len(foreign_keys)
    report["docker_session_journal_absent_before_upgrade"] = docker_session_table is None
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
    args = parser.parse_args()
    if args.action == "seed":
        seed(args.directory, args.report)
    else:
        verify(args.directory, args.fixture, args.report)


if __name__ == "__main__":
    main()
