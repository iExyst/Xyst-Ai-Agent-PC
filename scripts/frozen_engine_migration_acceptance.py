"""Verify the frozen Windows engine migrates a populated schema-35 profile."""

from __future__ import annotations

import hashlib
import json
import os
import secrets
import socket
import sqlite3
import subprocess
import sys
import time
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import httpx
from xaa.storage.runs import DATABASE_SCHEMA_VERSION, RunStore
from xaa.storage.schedules import ScheduleStore, parse_local_time
from xaa.storage.tasks import TaskDefinition, TaskStore

ROOT = Path(__file__).resolve().parents[1]
ENGINE = ROOT / "apps/desktop/src-tauri/binaries/xaa-engine-x86_64-pc-windows-msvc.exe"
ATTACHMENT_BYTES = b"frozen-engine migration acceptance attachment"


def _require(condition: bool, message: str) -> None:
    if not condition:
        raise RuntimeError(message)


def _make_schema_35_profile(data_root: Path) -> tuple[Path, dict[str, str]]:
    database = data_root / "XAA" / "xaa.sqlite3"
    store = RunStore(database)
    run = store.create_run(
        objective="Preserve the schema-35 run",
        acceptance_criteria=["records and attachment survive migration"],
        workspace=None,
        mode="observe",
        model="fixture/no-inference",
        document_bytes=ATTACHMENT_BYTES,
        document_media_type="application/pdf",
        document_text="Migration acceptance fixture",
        document_filename="legacy-acceptance.pdf",
    )
    artifact = next(
        item
        for item in store.list_artifacts(run["id"])
        if item["provenance"] == "user.input_document"
    )
    lease = store.acquire_lease(run["id"], "frozen-migration-fixture")
    if lease is None:
        raise RuntimeError("Could not lease the fixture run before migration.")
    TaskStore(store).save_plan(
        run["id"],
        lease,
        [TaskDefinition(id="legacy-task", objective="Preserve the schema-35 task")],
    )
    schedule = ScheduleStore(store).create(
        objective="Preserve the schema-35 schedule",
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
    with store.connection() as connection:
        connection.execute(
            "INSERT INTO memories(id,kind,scope,content,provenance,confidence,created_at,updated_at,schema_version) "
            "VALUES ('legacy-preference', 'preference', 'local-user', 'Keep answers concise', 'user', 1.0, ?, ?, 1)",
            (datetime.now(UTC).isoformat(), datetime.now(UTC).isoformat()),
        )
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
            connection.execute(f"DROP TABLE {table}")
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
            connection.execute(f"ALTER TABLE {table} DROP COLUMN {column}")
        connection.execute("DROP TABLE a2a_listener_settings")
        connection.execute("PRAGMA user_version=35")
    return database, {
        "run_id": run["id"],
        "task_id": f"{run['id']}:legacy-task",
        "schedule_id": schedule["id"],
        "artifact_id": artifact["id"],
        "artifact_sha256": hashlib.sha256(ATTACHMENT_BYTES).hexdigest(),
    }


def _port() -> int:
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        return int(listener.getsockname()[1])


def _verify_database(database: Path, ids: dict[str, str]) -> dict[str, Any]:
    with sqlite3.connect(database) as connection:
        connection.row_factory = sqlite3.Row
        version = int(connection.execute("PRAGMA user_version").fetchone()[0])
        _require(
            version == DATABASE_SCHEMA_VERSION,
            f"Expected schema {DATABASE_SCHEMA_VERSION}, got {version}.",
        )
        _require(
            connection.execute("PRAGMA integrity_check").fetchone()[0] == "ok",
            "SQLite integrity check failed.",
        )
        _require(
            not connection.execute("PRAGMA foreign_key_check").fetchall(),
            "SQLite foreign-key check failed.",
        )
        run = connection.execute(
            "SELECT objective FROM runs WHERE id=?", (ids["run_id"],)
        ).fetchone()
        task = connection.execute(
            "SELECT objective FROM tasks WHERE id=?", (ids["task_id"],)
        ).fetchone()
        schedule = connection.execute(
            "SELECT objective FROM schedules WHERE id=?", (ids["schedule_id"],)
        ).fetchone()
        memory = connection.execute(
            "SELECT content FROM memories WHERE id='legacy-preference'"
        ).fetchone()
        artifact = connection.execute(
            "SELECT storage_key,sha256,size_bytes,original_filename FROM artifacts WHERE id=?",
            (ids["artifact_id"],),
        ).fetchone()
        tables = {
            row[0]
            for row in connection.execute("SELECT name FROM sqlite_master WHERE type='table'")
        }
        if run is None or task is None or schedule is None or memory is None or artifact is None:
            raise RuntimeError("One or more populated legacy records were lost during migration.")
        _require(run["objective"] == "Preserve the schema-35 run", "Run was not preserved.")
        _require(task["objective"] == "Preserve the schema-35 task", "Task was not preserved.")
        _require(
            schedule["objective"] == "Preserve the schema-35 schedule",
            "Schedule was not preserved.",
        )
        _require(memory["content"] == "Keep answers concise", "Preference was not preserved.")
        _require(
            artifact["sha256"] == ids["artifact_sha256"], "Attachment metadata was not preserved."
        )
        _require(artifact["size_bytes"] == len(ATTACHMENT_BYTES), "Attachment size changed.")
        _require(artifact["original_filename"] is None, "Legacy filename migration did not apply.")
        _require(
            {
                "a2a_push_configs",
                "a2a_push_outbox",
                "docker_sessions",
                "task_identity_memories",
            }.issubset(tables),
            "Post-schema-35 tables were not recreated.",
        )
        attachment_path = database.parent / "artifacts" / artifact["storage_key"]
        _require(attachment_path.read_bytes() == ATTACHMENT_BYTES, "Attachment bytes changed.")
        return {
            "schema_version": version,
            "integrity": "ok",
            "foreign_key_errors": 0,
            "records_preserved": True,
            "attachment_sha256": artifact["sha256"],
            "attachment_bytes": artifact["size_bytes"],
            "post_35_tables_restored": True,
        }


def main() -> None:
    if sys.platform != "win32":
        raise SystemExit("This acceptance must run on Windows against the frozen Windows engine.")
    if not ENGINE.is_file():
        raise SystemExit(f"Frozen engine not found: {ENGINE}. Run scripts/build_engine.py first.")
    run_id = os.environ.get("GITHUB_RUN_ID", f"local-{int(time.time())}")
    report_dir = ROOT / ".acceptance" / f"frozen-migration-{run_id}"
    report_dir.mkdir(parents=True, exist_ok=True)
    data_root = report_dir / "profile"
    data_root.mkdir()
    database, ids = _make_schema_35_profile(data_root)
    with sqlite3.connect(database) as connection:
        _require(
            connection.execute("PRAGMA user_version").fetchone()[0] == 35,
            "Fixture did not downgrade to schema 35.",
        )
    token = secrets.token_urlsafe(48)
    port = _port()
    log_path = report_dir / "engine.log"
    env = os.environ.copy()
    env.update({"XAA_DATA_DIR": str(data_root), "XAA_API_TOKEN": token, "XAA_API_PORT": str(port)})
    process: subprocess.Popen[bytes] | None = None
    api = f"http://127.0.0.1:{port}"
    try:
        with log_path.open("wb") as log:
            process = subprocess.Popen(
                [str(ENGINE)],
                cwd=ROOT,
                env=env,
                stdout=log,
                stderr=subprocess.STDOUT,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
        client = httpx.Client(
            base_url=api, headers={"Authorization": f"Bearer {token}"}, timeout=3.0, trust_env=False
        )
        deadline = time.monotonic() + 120
        last_error = "engine did not become ready"
        while time.monotonic() < deadline:
            if process.poll() is not None:
                raise RuntimeError(
                    f"Frozen engine exited early with code {process.returncode}; see {log_path}."
                )
            try:
                response = client.get("/runs", params={"limit": 50})
                if response.status_code == 200:
                    runs = response.json().get("items", [])
                    _require(
                        any(item.get("id") == ids["run_id"] for item in runs),
                        "Authenticated engine API did not expose the migrated run.",
                    )
                    break
                last_error = f"API returned {response.status_code}: {response.text[:300]}"
            except httpx.HTTPError as error:
                last_error = str(error)
            time.sleep(0.5)
        else:
            raise RuntimeError(f"Frozen engine startup timed out: {last_error}; see {log_path}.")
        db_report = _verify_database(database, ids)
        shutdown = client.post("/shutdown")
        _require(
            shutdown.status_code == 200, f"Authenticated shutdown failed: {shutdown.status_code}."
        )
        process.wait(timeout=30)
        _require(
            process.returncode == 0,
            f"Frozen engine shutdown exited {process.returncode}; see {log_path}.",
        )
        report = {
            "status": "passed",
            "engine_sha256": hashlib.sha256(ENGINE.read_bytes()).hexdigest(),
            "database_from_schema": 35,
            "database_to_schema": DATABASE_SCHEMA_VERSION,
            "model_inference_requested": False,
            "physical_microphone_used": False,
            "authenticated_api_startup": True,
            "clean_shutdown": True,
            **db_report,
        }
        (report_dir / "report.json").write_text(
            json.dumps(report, indent=2) + "\n", encoding="utf-8"
        )
        print(json.dumps(report, indent=2))
    finally:
        if process is not None and process.poll() is None:
            process.terminate()
            try:
                process.wait(timeout=10)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait(timeout=10)


if __name__ == "__main__":
    main()
