"""Regression checks for the populated pre-upgrade profile fixture."""

import json
import sqlite3
import subprocess
import sys
from contextlib import closing
from pathlib import Path


def test_installed_backup_fixture_reconstructs_and_migrates_schema_35(workspace_tmp_path: Path):
    profile = workspace_tmp_path / "profile"
    fixture_path = workspace_tmp_path / "fixture.json"
    result_path = workspace_tmp_path / "verification.json"
    script = Path(__file__).resolve().parents[2] / "scripts/installed_backup_fixture.py"

    subprocess.run(
        [
            sys.executable,
            str(script),
            "seed",
            "--directory",
            str(profile),
            "--report",
            str(fixture_path),
        ],
        cwd=script.parents[1],
        check=True,
        capture_output=True,
        text=True,
    )
    fixture = json.loads(fixture_path.read_text(encoding="utf-8"))
    with closing(sqlite3.connect(profile / "xaa.sqlite3")) as connection:
        tables = {
            row[0]
            for row in connection.execute("SELECT name FROM sqlite_master WHERE type='table'")
        }
        assert connection.execute("PRAGMA user_version").fetchone()[0] == 35
        assert connection.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
        assert connection.execute("PRAGMA foreign_key_check").fetchall() == []
        assert "docker_sessions" not in tables
        assert "a2a_push_configs" not in tables
        assert "channel_identity_links" in tables
        assert "openai_files" not in tables
        assert "deleted_api_responses" not in tables
        assert "ntfy_messages" not in tables
        assert "ntfy_delivery_reconciliations" not in tables
        assert "idempotent_schedule_requests" not in tables
        assert "a2a_listener_settings" not in tables
        assert "a2a_outbound_peers" not in tables
        assert "a2a_outbound_tasks" not in tables
        assert "task_identity_memories" not in tables
        assert "skill_python_dependency_locks" not in tables
        assert "skill_python_dependency_environments" not in tables
        assert "skill_npm_dependency_locks" not in tables
        assert "skill_npm_dependency_environments" not in tables
        assert fixture["post_schema_35_tables_present"] == []
        assert not any(fixture["post_schema_35_columns_present"].values())
        for table, columns in {
            "specialist_profiles": {
                "procedure_skill_id",
                "procedure_python_environment_digest",
                "procedure_npm_environment_digest",
            },
            "schedules": {"name", "job_id"},
            "tasks": {"procedure_snapshot"},
            "artifacts": {"original_filename"},
        }.items():
            existing = {row[1] for row in connection.execute(f'PRAGMA table_info("{table}")')}
            assert not columns & existing

    subprocess.run(
        [
            sys.executable,
            str(script),
            "verify",
            "--directory",
            str(profile),
            "--fixture",
            str(fixture_path),
            "--report",
            str(result_path),
        ],
        cwd=script.parents[1],
        check=True,
        capture_output=True,
        text=True,
    )
    result = json.loads(result_path.read_text(encoding="utf-8"))
    assert fixture["seeded_schema_version"] == 35
    assert result["seeded_schema_version"] == 35
    assert result["current_schema_version"] > 35
    assert all(result["checks"].values())


def test_installed_backup_fixture_reconstructs_and_migrates_populated_schema_1(
    workspace_tmp_path: Path,
):
    profile = workspace_tmp_path / "schema-1-profile"
    fixture_path = workspace_tmp_path / "schema-1-fixture.json"
    result_path = workspace_tmp_path / "schema-1-verification.json"
    script = Path(__file__).resolve().parents[2] / "scripts/installed_backup_fixture.py"

    subprocess.run(
        [
            sys.executable,
            str(script),
            "seed-schema-1",
            "--directory",
            str(profile),
            "--report",
            str(fixture_path),
        ],
        cwd=script.parents[1],
        check=True,
        capture_output=True,
        text=True,
    )
    fixture = json.loads(fixture_path.read_text(encoding="utf-8"))
    with closing(sqlite3.connect(profile / "xaa.sqlite3")) as connection:
        assert connection.execute("PRAGMA user_version").fetchone()[0] == 1
        assert connection.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
        assert connection.execute("PRAGMA foreign_key_check").fetchall() == []
        tool_call_columns = {row[1] for row in connection.execute("PRAGMA table_info(tool_calls)")}
        assert "provider_call_id" not in tool_call_columns

    subprocess.run(
        [
            sys.executable,
            str(script),
            "verify-schema-1",
            "--directory",
            str(profile),
            "--fixture",
            str(fixture_path),
            "--report",
            str(result_path),
        ],
        cwd=script.parents[1],
        check=True,
        capture_output=True,
        text=True,
    )
    result = json.loads(result_path.read_text(encoding="utf-8"))
    assert fixture["seeded_schema_version"] == 1
    assert result["seeded_schema_version"] == 1
    assert result["current_schema_version"] > 1
    assert all(result["checks"].values())
