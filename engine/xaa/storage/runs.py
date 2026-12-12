"""SQLite-backed runs and durable ordered events."""

from __future__ import annotations

import base64
import hashlib
import json
import math
import os
import re
import sqlite3
import uuid
from collections.abc import Generator
from contextlib import contextmanager
from contextvars import ContextVar, Token
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path, PurePosixPath, PureWindowsPath
from typing import Any, cast

from xaa.providers.contracts import public_assistant_message, public_run_event
from xaa.runtime.file_handles import opened_file_path
from xaa.runtime.states import ALLOWED_TRANSITIONS, RunState
from xaa.storage.artifact_names import safe_upload_filename
from xaa.storage.conversation_index import install_cli_session_index, install_index
from xaa.storage.skill_snapshots import package_snapshot_digest, package_snapshot_manifest

DATABASE_SCHEMA_VERSION = 81

_SKILL_SCOPE_MIGRATION_TABLES = (
    "skills",
    "skill_versions",
    "skill_python_dependency_locks",
    "skill_npm_dependency_locks",
    "skill_lifecycle_events",
    "skill_pins",
    "skill_version_assets",
    "skill_version_provenance",
    "skill_python_dependency_environments",
    "skill_npm_dependency_environments",
)
_SKILL_SCOPE_MIGRATION_DDL = {
    "skills": (
        (
            "id",
            "name",
            "scope_path",
            "lifecycle_state",
            "active_version",
            "created_at",
            "updated_at",
        ),
        (
            "CREATE TABLE skills (id TEXT PRIMARY KEY,name TEXT NOT NULL,scope_path TEXT,"
            "lifecycle_state TEXT NOT NULL,active_version INTEGER,created_at TEXT NOT NULL,"
            "updated_at TEXT NOT NULL)"
        ),
    ),
    "skill_versions": (
        (
            "skill_id",
            "version",
            "content",
            "required_tools",
            "required_permissions",
            "evaluation_evidence",
            "created_at",
        ),
        (
            "CREATE TABLE skill_versions (skill_id TEXT NOT NULL REFERENCES skills(id) ON DELETE CASCADE,"
            "version INTEGER NOT NULL,content TEXT NOT NULL,required_tools TEXT NOT NULL,"
            "required_permissions TEXT NOT NULL,evaluation_evidence TEXT NOT NULL,created_at TEXT NOT NULL,"
            "PRIMARY KEY(skill_id,version))"
        ),
    ),
    "skill_python_dependency_locks": (
        (
            "skill_id",
            "skill_version",
            "environment_digest",
            "source_sha256",
            "lock_json",
            "decision",
            "created_at",
            "reviewed_at",
        ),
        (
            "CREATE TABLE skill_python_dependency_locks (skill_id TEXT NOT NULL,skill_version INTEGER NOT NULL,"
            "environment_digest TEXT NOT NULL CHECK(length(environment_digest)=64),"
            "source_sha256 TEXT NOT NULL CHECK(length(source_sha256)=64),lock_json TEXT NOT NULL,"
            "decision TEXT NOT NULL DEFAULT 'pending_review' CHECK(decision IN ('pending_review','approved','rejected')),"
            "created_at TEXT NOT NULL,reviewed_at TEXT,PRIMARY KEY(skill_id,skill_version,environment_digest),"
            "FOREIGN KEY(skill_id,skill_version) REFERENCES skill_versions(skill_id,version) ON DELETE CASCADE)"
        ),
    ),
    "skill_npm_dependency_locks": (
        (
            "skill_id",
            "skill_version",
            "environment_digest",
            "source_sha256",
            "lock_json",
            "decision",
            "created_at",
            "reviewed_at",
        ),
        (
            "CREATE TABLE skill_npm_dependency_locks (skill_id TEXT NOT NULL,skill_version INTEGER NOT NULL,"
            "environment_digest TEXT NOT NULL CHECK(length(environment_digest)=64),"
            "source_sha256 TEXT NOT NULL CHECK(length(source_sha256)=64),lock_json TEXT NOT NULL,"
            "decision TEXT NOT NULL DEFAULT 'pending_review' CHECK(decision IN ('pending_review','approved','rejected')),"
            "created_at TEXT NOT NULL,reviewed_at TEXT,PRIMARY KEY(skill_id,skill_version,environment_digest),"
            "FOREIGN KEY(skill_id,skill_version) REFERENCES skill_versions(skill_id,version) ON DELETE CASCADE)"
        ),
    ),
    "skill_lifecycle_events": (
        ("skill_id", "sequence", "payload", "created_at"),
        (
            "CREATE TABLE skill_lifecycle_events (skill_id TEXT NOT NULL REFERENCES skills(id) ON DELETE CASCADE,"
            "sequence INTEGER NOT NULL,payload TEXT NOT NULL,created_at TEXT NOT NULL,"
            "PRIMARY KEY(skill_id,sequence))"
        ),
    ),
    "skill_pins": (
        ("skill_id", "actor", "created_at"),
        (
            "CREATE TABLE skill_pins (skill_id TEXT PRIMARY KEY REFERENCES skills(id) ON DELETE CASCADE,"
            "actor TEXT NOT NULL CHECK(actor='local-user'),created_at TEXT NOT NULL)"
        ),
    ),
    "skill_version_assets": (
        ("skill_id", "version", "relative_path", "media_type", "size_bytes", "sha256", "content"),
        (
            "CREATE TABLE skill_version_assets (skill_id TEXT NOT NULL,version INTEGER NOT NULL,"
            "relative_path TEXT NOT NULL,media_type TEXT NOT NULL,size_bytes INTEGER NOT NULL,"
            "sha256 TEXT NOT NULL,content BLOB NOT NULL,PRIMARY KEY(skill_id,version,relative_path),"
            "FOREIGN KEY(skill_id,version) REFERENCES skill_versions(skill_id,version) ON DELETE CASCADE)"
        ),
    ),
    "skill_version_provenance": (
        (
            "skill_id",
            "version",
            "package_name",
            "snapshot_sha256",
            "actor",
            "operation",
            "parent_version",
            "parent_sha256",
            "source_json",
            "created_at",
        ),
        (
            "CREATE TABLE skill_version_provenance (skill_id TEXT NOT NULL,version INTEGER NOT NULL,"
            "package_name TEXT NOT NULL,snapshot_sha256 TEXT NOT NULL CHECK(length(snapshot_sha256)=64),"
            "actor TEXT NOT NULL CHECK(actor IN ('local-user','model','legacy')),"
            "operation TEXT NOT NULL CHECK(operation IN ('create','import','revise','model_draft',"
            "'model_revision','model_resource_revision','model_resource_removal','legacy')),"
            "parent_version INTEGER,parent_sha256 TEXT,source_json TEXT NOT NULL,created_at TEXT NOT NULL,"
            "PRIMARY KEY(skill_id,version),FOREIGN KEY(skill_id,version) "
            "REFERENCES skill_versions(skill_id,version) ON DELETE CASCADE,"
            "CHECK((parent_version IS NULL AND parent_sha256 IS NULL) OR "
            "(parent_version IS NOT NULL AND parent_sha256 IS NOT NULL AND length(parent_sha256)=64)),"
            "CHECK(length(source_json)<=32768))"
        ),
    ),
    "skill_python_dependency_environments": (
        (
            "skill_id",
            "skill_version",
            "environment_digest",
            "distribution",
            "tree_sha256",
            "installed_bytes",
            "file_count",
            "installed_at",
        ),
        (
            "CREATE TABLE skill_python_dependency_environments (skill_id TEXT NOT NULL,skill_version INTEGER NOT NULL,"
            "environment_digest TEXT NOT NULL CHECK(length(environment_digest)=64),distribution TEXT NOT NULL,"
            "tree_sha256 TEXT NOT NULL CHECK(length(tree_sha256)=64),"
            "installed_bytes INTEGER NOT NULL CHECK(installed_bytes BETWEEN 1 AND 671088640),"
            "file_count INTEGER NOT NULL CHECK(file_count BETWEEN 1 AND 20000),installed_at TEXT NOT NULL,"
            "PRIMARY KEY(skill_id,skill_version,environment_digest),FOREIGN KEY(skill_id,skill_version,environment_digest) "
            "REFERENCES skill_python_dependency_locks(skill_id,skill_version,environment_digest) ON DELETE CASCADE)"
        ),
    ),
    "skill_npm_dependency_environments": (
        (
            "skill_id",
            "skill_version",
            "environment_digest",
            "distribution",
            "node_version",
            "npm_version",
            "tree_sha256",
            "installed_bytes",
            "file_count",
            "installed_at",
        ),
        (
            "CREATE TABLE skill_npm_dependency_environments (skill_id TEXT NOT NULL,skill_version INTEGER NOT NULL,"
            "environment_digest TEXT NOT NULL CHECK(length(environment_digest)=64),distribution TEXT NOT NULL,"
            "node_version TEXT NOT NULL,npm_version TEXT NOT NULL,tree_sha256 TEXT NOT NULL CHECK(length(tree_sha256)=64),"
            "installed_bytes INTEGER NOT NULL CHECK(installed_bytes BETWEEN 1 AND 1610612736),"
            "file_count INTEGER NOT NULL CHECK(file_count BETWEEN 1 AND 50000),installed_at TEXT NOT NULL,"
            "PRIMARY KEY(skill_id,skill_version,environment_digest),FOREIGN KEY(skill_id,skill_version,environment_digest) "
            "REFERENCES skill_npm_dependency_locks(skill_id,skill_version,environment_digest) ON DELETE CASCADE)"
        ),
    ),
}


def _migrate_skill_scope_names(connection: sqlite3.Connection) -> None:
    """Install procedure-name indexes unique within profile or canonical project scope."""
    tables = set(_SKILL_SCOPE_MIGRATION_TABLES)
    existing_tables = {
        str(row[0])
        for row in connection.execute("SELECT name FROM sqlite_master WHERE type='table'")
    }
    if not tables.issubset(existing_tables):
        raise RuntimeError("Procedure scope migration is missing a required table.")

    triggers = connection.execute(
        "SELECT name,tbl_name FROM sqlite_master WHERE type='trigger' AND tbl_name IN ("
        + ",".join("?" for _ in _SKILL_SCOPE_MIGRATION_TABLES)
        + ")",
        _SKILL_SCOPE_MIGRATION_TABLES,
    ).fetchall()
    if any(
        not (
            row["name"] in {"skills_scope_name_insert", "skills_scope_name_update"}
            and row["tbl_name"] == "skills"
        )
        and not (
            row["name"] == "skill_version_provenance_immutable_update"
            and row["tbl_name"] == "skill_version_provenance"
        )
        for row in triggers
    ):
        raise RuntimeError("Procedure scope migration requires an explicit trigger migration.")

    for table_name in existing_tables:
        safe_table_name = table_name.replace('"', '""')
        for foreign_key in connection.execute(f'PRAGMA foreign_key_list("{safe_table_name}")'):
            if str(foreign_key["table"]) in tables and table_name not in tables:
                raise RuntimeError("Procedure scope migration found an unhandled dependent table.")
    for table_name in _SKILL_SCOPE_MIGRATION_TABLES:
        expected_columns, _ddl = _SKILL_SCOPE_MIGRATION_DDL[table_name]
        actual_columns = tuple(
            str(row["name"]) for row in connection.execute(f'PRAGMA table_info("{table_name}")')
        )
        if len(actual_columns) != len(expected_columns) or set(actual_columns) != set(
            expected_columns
        ):
            raise RuntimeError("Procedure scope migration found an unexpected table layout.")
    extra_index = connection.execute(
        "SELECT 1 FROM sqlite_master WHERE type='index' AND sql IS NOT NULL AND tbl_name IN ("
        + ",".join("?" for _ in _SKILL_SCOPE_MIGRATION_TABLES)
        + ") AND NOT (tbl_name='skills' AND name IN ('skills_scope_path_name',"
        "'skills_profile_name_unique','skills_project_name_unique')) LIMIT 1",
        _SKILL_SCOPE_MIGRATION_TABLES,
    ).fetchone()
    if extra_index is not None:
        raise RuntimeError("Procedure scope migration requires an explicit index migration.")

    for table_name in _SKILL_SCOPE_MIGRATION_TABLES:
        connection.execute(f'ALTER TABLE "{table_name}" RENAME TO "{table_name}_schema72"')
    for table_name in _SKILL_SCOPE_MIGRATION_TABLES:
        connection.execute(_SKILL_SCOPE_MIGRATION_DDL[table_name][1])
    for table_name in _SKILL_SCOPE_MIGRATION_TABLES:
        columns = ",".join(f'"{column}"' for column in _SKILL_SCOPE_MIGRATION_DDL[table_name][0])
        connection.execute(
            f'INSERT INTO "{table_name}" ({columns}) SELECT {columns} FROM "{table_name}_schema72"'
        )
    for table_name in reversed(_SKILL_SCOPE_MIGRATION_TABLES):
        connection.execute(f'DROP TABLE "{table_name}_schema72"')
    connection.execute("CREATE INDEX skills_scope_path_name ON skills(scope_path,name)")

    connection.execute(
        "CREATE UNIQUE INDEX skills_profile_name_unique ON skills(name) WHERE scope_path IS NULL"
    )
    connection.execute(
        "CREATE UNIQUE INDEX skills_project_name_unique ON skills(scope_path,name) "
        "WHERE scope_path IS NOT NULL"
    )


def _is_normalized_relative_workspace_path(path: str) -> bool:
    """Reject corrupt journal paths that are absolute or escape a workspace."""
    posix = PurePosixPath(path)
    windows = PureWindowsPath(path)
    return (
        bool(path)
        and len(path) <= 2048
        and not posix.is_absolute()
        and posix.as_posix() == path
        and not windows.drive
        and not windows.root
        and "\\" not in path
        and all(part not in {"", ".", ".."} for part in posix.parts)
    )


SAFE_READ_TOOL_VERSIONS: dict[str, str] = {
    "workspace.read_file": "1",
    "workspace.list_directory": "1",
    "workspace.search": "1",
    "procedure.read_resource": "2",
    "procedure.view": "4",
    "procedure.catalog": "6",
    "procedure.candidate_view": "3",
    "git.status": "2",
    "git.diff": "2",
    "git.staged_diff": "2",
    "git.branch": "2",
    "git.log": "2",
    "mcp.call": "2",
}
LEGACY_SAFE_READ_TOOL_VERSIONS: dict[str, frozenset[str]] = {
    "procedure.candidate_view": frozenset({"1", "2"}),
    "procedure.catalog": frozenset({"1", "2", "3", "4", "5"}),
    "procedure.read_resource": frozenset({"1"}),
    "procedure.view": frozenset({"1", "2", "3"}),
}

SAFE_READ_PROPOSALS: dict[str, set[str]] = {
    "workspace.read_file": {"workspace_read_file"},
    "workspace.list_directory": {"workspace_list_directory"},
    "workspace.search": {"workspace_search"},
    "procedure.read_resource": {"procedure_read_resource"},
    "procedure.view": {"procedure_view"},
    "procedure.catalog": {"procedure_catalog"},
    "procedure.candidate_view": {"procedure_candidate_view"},
    "git.status": {"workspace_git_inspect"},
    "git.diff": {"workspace_git_inspect"},
    "git.staged_diff": {"workspace_git_inspect"},
    "git.branch": {"workspace_git_inspect"},
    "git.log": {"workspace_git_inspect"},
}


@dataclass(frozen=True)
class TaskReadScope:
    run_id: str
    parent_token: str
    task_id: str
    task_token: str


class InvalidTransition(ValueError):
    """Raised when a requested run transition is not allowed."""


class LeaseLost(RuntimeError):
    """Worker no longer owns a live lease and must stop persisting results."""


class TokenBudgetExceeded(RuntimeError):
    """Measured token threshold reached or usage cannot be established."""


class IterationBudgetExceeded(RuntimeError):
    """The shared run allowance was exhausted before an inference attempt."""


def utc_now() -> str:
    return datetime.now(UTC).isoformat()


def _is_safe_read_intent(tool_name: str, version: str, arguments: str) -> bool:
    if SAFE_READ_TOOL_VERSIONS.get(
        tool_name
    ) != version and version not in LEGACY_SAFE_READ_TOOL_VERSIONS.get(tool_name, frozenset()):
        return False
    try:
        payload: Any = json.loads(arguments)
    except (TypeError, json.JSONDecodeError):
        return False
    if not isinstance(payload, dict):
        return False
    typed_payload = cast(dict[str, Any], payload)
    if tool_name != "mcp.call":
        return True
    permission = typed_payload.get("permission")
    qualified_name = typed_payload.get("tool")
    return (
        permission == "read"
        and isinstance(qualified_name, str)
        and re.fullmatch(r"mcp_[a-f0-9]{32}_[A-Za-z0-9_-]{1,24}", qualified_name) is not None
    )


def _is_reconcilable_workspace_write(tool_name: str, version: str, arguments: str) -> bool:
    if version != "1":
        return False
    try:
        payload: Any = json.loads(arguments)
    except (TypeError, json.JSONDecodeError):
        return False
    if not isinstance(payload, dict):
        return False
    typed_payload = cast(dict[str, Any], payload)
    path = typed_payload.get("path")
    if not isinstance(path, str) or not 1 <= len(path) <= 2048:
        return False
    if tool_name == "workspace.create_file":
        return (
            set(typed_payload) == {"path", "content"}
            and isinstance(typed_payload.get("content"), str)
            and len(typed_payload["content"]) <= 65536
        )
    if tool_name == "workspace.write_file":
        return (
            set(typed_payload) == {"path", "content", "expected_sha256"}
            and isinstance(typed_payload.get("content"), str)
            and len(typed_payload["content"]) <= 65536
            and isinstance(typed_payload.get("expected_sha256"), str)
            and re.fullmatch(r"[a-f0-9]{64}", typed_payload["expected_sha256"]) is not None
        )
    if tool_name == "workspace.delete_file":
        return (
            set(typed_payload) == {"path", "expected_sha256"}
            and isinstance(typed_payload.get("expected_sha256"), str)
            and re.fullmatch(r"[a-f0-9]{64}", typed_payload["expected_sha256"]) is not None
        )
    return False


def _has_reconcilable_command_launch(
    connection: sqlite3.Connection, run_id: str, item: sqlite3.Row
) -> bool:
    """Only queue a command intent when its exact launch is durably journaled.

    The coordinator can then inspect the saved backend receipt without replaying
    the command. An intent that stopped before snapshot and launch stays blocked.
    """
    if (item["tool_name"], item["tool_version"]) != ("workspace.run_command", "1"):
        return False
    try:
        intent = json.loads(item["arguments"])
    except (TypeError, json.JSONDecodeError):
        return False
    if not isinstance(intent, dict):
        return False
    intent = cast(dict[str, Any], intent)
    execution_id = intent.get("execution_id")
    profile_sha256 = intent.get("profile_sha256")
    if (
        not isinstance(execution_id, str)
        or re.fullmatch(r"[a-f0-9]{32}", execution_id) is None
        or not isinstance(profile_sha256, str)
        or re.fullmatch(r"[a-f0-9]{64}", profile_sha256) is None
    ):
        return False
    call_id = item["provider_call_id"]
    events = connection.execute(
        "SELECT event_type,payload FROM run_events WHERE run_id=? AND event_type IN "
        "('execution.reserved','execution.snapshot','tool.executing') "
        "AND json_extract(payload,'$.call_id')=?",
        (run_id, call_id),
    ).fetchall()
    by_type = {event["event_type"]: json.loads(event["payload"]) for event in events}
    reservation = by_type.get("execution.reserved")
    snapshot = by_type.get("execution.snapshot")
    launch = by_type.get("tool.executing")
    return bool(
        reservation
        and snapshot
        and launch
        and reservation.get("execution_id") == execution_id
        and reservation.get("profile_sha256") == profile_sha256
        and snapshot.get("execution_id") == execution_id
        and isinstance(snapshot.get("sha256"), str)
        and re.fullmatch(r"[a-f0-9]{64}", snapshot["sha256"]) is not None
        and launch.get("execution_id") == execution_id
    )


def has_completed_workspace_read(
    connection: sqlite3.Connection,
    *,
    run_id: str,
    task_id: str | None,
    path: str,
    sha256: str,
    before_sequence: int | None = None,
) -> bool:
    """Check for a completed same-scope read of the exact path/version before a write."""
    return (
        connection.execute(
            "SELECT 1 FROM tool_calls AS calls "
            "JOIN run_events AS completed ON completed.run_id=calls.run_id "
            "AND completed.event_type='tool.completed' "
            "AND json_extract(completed.payload,'$.call_id')=calls.provider_call_id "
            "WHERE calls.run_id=? AND calls.task_id IS ? "
            "AND calls.tool_name='workspace.read_file' AND calls.tool_version='1' "
            "AND calls.state='completed' "
            "AND json_extract(calls.arguments,'$.path')=? "
            "AND json_extract(calls.result,'$.sha256')=? "
            "AND json_extract(calls.result,'$.truncated')=0 "
            "AND (? IS NULL OR completed.sequence < ?) LIMIT 1",
            (run_id, task_id, path, sha256, before_sequence, before_sequence),
        ).fetchone()
        is not None
    )


def default_database_path() -> Path:
    root = os.environ.get("XAA_DATA_DIR") or os.environ.get("LOCALAPPDATA")
    if root:
        return Path(root) / "XAA" / "xaa.sqlite3"
    return Path.home() / ".xaa" / "xaa.sqlite3"


class RunStore:
    @staticmethod
    def count_inference_attempts(connection: sqlite3.Connection, run_id: str) -> int:
        return connection.execute(
            "SELECT COUNT(*) FROM run_events WHERE run_id=? AND (event_type IN ('model.inference.started','task.inference.started') OR (event_type IN ('model.message','model.incomplete') AND json_extract(payload,'$.inference_id') IS NULL))",
            (run_id,),
        ).fetchone()[0]

    def inference_attempts(self, run_id: str) -> int:
        with self.connection() as connection:
            return self.count_inference_attempts(connection, run_id)

    def reserve_parent_inference(self, run_id: str, token: str, *, limit: int) -> str:
        with self.connection() as connection:
            connection.execute("BEGIN IMMEDIATE")
            self.require_lease(connection, run_id, token)
            saved_limit = connection.execute(
                "SELECT max_iterations FROM run_limits WHERE run_id=?", (run_id,)
            ).fetchone()[0]
            if self.count_inference_attempts(connection, run_id) >= min(limit, saved_limit):
                raise IterationBudgetExceeded("Shared iteration budget exhausted.")
            identity = str(uuid.uuid4())
            self.record_event(
                connection, run_id, "model.inference.started", {"inference_id": identity}
            )
            return identity

    def register_artifact(
        self,
        run_id: str,
        token: str,
        filename: str,
        *,
        provenance: str,
        media_type: str = "text/plain",
    ) -> dict[str, Any]:
        if media_type not in {
            "text/plain",
            "image/png",
            "image/jpeg",
            "application/octet-stream",
            "application/x-tar",
        }:
            raise ValueError("Managed artifacts support plain text, PNG and JPEG images.")
        root = (self.path.parent / "artifacts").resolve(strict=True)
        if Path(filename).name != filename:
            raise ValueError("Artifact name must not contain a path.")
        artifact = (root / filename).resolve(strict=True)
        if not artifact.is_relative_to(root):
            raise PermissionError("Artifact escaped managed storage.")
        with artifact.open("rb") as source:
            if not opened_file_path(source).is_relative_to(root):
                raise PermissionError("Opened artifact escaped managed storage.")
            content = source.read(8 * 1024 * 1024 + 1)
        size = len(content)
        if size > 8 * 1024 * 1024:
            raise ValueError("Artifact exceeds the current storage limit.")
        identity = str(uuid.uuid4())
        digest = hashlib.sha256(content).hexdigest()
        created = utc_now()
        with self._connection() as connection:
            connection.execute("BEGIN IMMEDIATE")
            self.require_lease(connection, run_id, token)
            connection.execute(
                "INSERT INTO artifacts (id,run_id,task_id,media_type,storage_key,size_bytes,sha256,provenance,created_at,original_filename) "
                "VALUES (?, ?, NULL, ?, ?, ?, ?, ?, ?, NULL)",
                (identity, run_id, media_type, filename, size, digest, provenance, created),
            )
            self.record_event(
                connection,
                run_id,
                "artifact.created",
                {"artifact_id": identity, "size_bytes": size},
            )
        return {
            "id": identity,
            "run_id": run_id,
            "media_type": media_type,
            "size_bytes": size,
            "sha256": digest,
            "provenance": provenance,
            "created_at": created,
        }

    def list_artifacts(self, run_id: str) -> list[dict[str, Any]]:
        with self._connection() as connection:
            rows = connection.execute(
                "SELECT id, run_id, media_type, size_bytes, sha256, provenance, created_at, original_filename FROM artifacts WHERE run_id = ? ORDER BY created_at",
                (run_id,),
            ).fetchall()
        return [dict(row) for row in rows]

    def get_artifact(self, artifact_id: str) -> dict[str, Any] | None:
        with self._connection() as connection:
            row = connection.execute(
                "SELECT * FROM artifacts WHERE id = ?", (artifact_id,)
            ).fetchone()
        return dict(row) if row is not None else None

    def __init__(
        self,
        path: Path | None = None,
        *,
        task_scope: TaskReadScope | None = None,
        internal_tools: bool = False,
    ) -> None:
        self._ambient_connection: ContextVar[sqlite3.Connection | None] = ContextVar(
            f"xaa_run_store_connection_{id(self)}", default=None
        )
        self.task_scope = task_scope
        self.internal_tools = internal_tools
        self.path = path or default_database_path()
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self._connection() as connection:
            previous_schema_version = int(connection.execute("PRAGMA user_version").fetchone()[0])
            if previous_schema_version > DATABASE_SCHEMA_VERSION:
                raise RuntimeError(
                    "Database schema is newer than this engine; upgrade the engine before opening it."
                )
            connection.execute("PRAGMA journal_mode=WAL")
            connection.execute("PRAGMA foreign_keys=ON")
            connection.executescript(
                """
                BEGIN IMMEDIATE;
                CREATE TABLE IF NOT EXISTS runs (
                    id TEXT PRIMARY KEY,
                    objective TEXT NOT NULL,
                    acceptance_criteria TEXT NOT NULL,
                    workspace TEXT,
                    mode TEXT NOT NULL,
                    model TEXT,
                    state TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    revision INTEGER NOT NULL DEFAULT 0,
                    lease_owner TEXT,
                    lease_expires_at TEXT
                );
                CREATE TABLE IF NOT EXISTS idempotent_run_requests (
                    request_id TEXT PRIMARY KEY,
                    payload_digest TEXT NOT NULL,
                    run_id TEXT NOT NULL UNIQUE REFERENCES runs(id) ON DELETE CASCADE
                );
                CREATE INDEX IF NOT EXISTS runs_state_updated ON runs(state, updated_at);
                CREATE INDEX IF NOT EXISTS runs_unfinished_updated ON runs(updated_at DESC, created_at DESC, id DESC)
                    WHERE state NOT IN ('cancelled', 'completed', 'failed');
                CREATE TABLE IF NOT EXISTS run_limits (
                    run_id TEXT PRIMARY KEY REFERENCES runs(id) ON DELETE CASCADE,
                    max_iterations INTEGER NOT NULL CHECK(max_iterations BETWEEN 1 AND 100),
                    max_seconds INTEGER NOT NULL CHECK(max_seconds BETWEEN 1 AND 86400)
                );
                CREATE TABLE IF NOT EXISTS run_checks (
                    run_id TEXT PRIMARY KEY REFERENCES runs(id) ON DELETE CASCADE,
                    checks TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS run_events (
                    run_id TEXT NOT NULL REFERENCES runs(id) ON DELETE CASCADE,
                    sequence INTEGER NOT NULL,
                    event_type TEXT NOT NULL,
                    payload TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    PRIMARY KEY (run_id, sequence)
                );
                CREATE TABLE IF NOT EXISTS deleted_api_responses (
                    response_id TEXT PRIMARY KEY,
                    run_id TEXT NOT NULL REFERENCES runs(id) ON DELETE CASCADE,
                    deleted_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS openai_files (
                    id TEXT PRIMARY KEY,
                    filename TEXT NOT NULL,
                    media_type TEXT NOT NULL,
                    purpose TEXT NOT NULL CHECK(purpose = 'user_data'),
                    data BLOB NOT NULL,
                    size_bytes INTEGER NOT NULL CHECK(size_bytes BETWEEN 1 AND 4194304),
                    sha256 TEXT NOT NULL,
                    created_at INTEGER NOT NULL
                );
                CREATE INDEX IF NOT EXISTS openai_files_created_idx
                    ON openai_files(created_at DESC, id DESC);
                CREATE TABLE IF NOT EXISTS sessions (
                    id TEXT PRIMARY KEY,
                    parent_session_id TEXT REFERENCES sessions(id) ON DELETE SET NULL,
                    ended_at TEXT,
                    end_reason TEXT,
                    channel TEXT NOT NULL,
                    account_id TEXT,
                    title TEXT,
                    pinned INTEGER NOT NULL DEFAULT 0 CHECK(pinned IN (0,1)),
                    archived INTEGER NOT NULL DEFAULT 0 CHECK(archived IN (0,1)),
                    hidden INTEGER NOT NULL DEFAULT 0 CHECK(hidden IN (0,1)),
                    unread INTEGER NOT NULL DEFAULT 0 CHECK(unread IN (0,1)),
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    schema_version INTEGER NOT NULL DEFAULT 1
                );
                CREATE TABLE IF NOT EXISTS session_mutation_receipts (
                    request_id TEXT PRIMARY KEY,
                    session_id TEXT NOT NULL,
                    payload_digest TEXT NOT NULL,
                    result_revision INTEGER NOT NULL CHECK(result_revision >= 0),
                    created_at TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS session_mutation_receipts_session_created
                    ON session_mutation_receipts(session_id,created_at);
                CREATE TABLE IF NOT EXISTS messages (
                    id TEXT PRIMARY KEY,
                    session_id TEXT NOT NULL REFERENCES sessions(id) ON DELETE CASCADE,
                    run_id TEXT REFERENCES runs(id) ON DELETE SET NULL,
                    sequence INTEGER NOT NULL,
                    role TEXT NOT NULL,
                    content TEXT NOT NULL,
                    protocol_data TEXT,
                    created_at TEXT NOT NULL,
                    UNIQUE(session_id, sequence)
                );
                CREATE TABLE IF NOT EXISTS session_message_archive (
                    session_id TEXT NOT NULL REFERENCES sessions(id) ON DELETE CASCADE,
                    sequence INTEGER NOT NULL,
                    id TEXT NOT NULL,
                    run_id TEXT REFERENCES runs(id) ON DELETE SET NULL,
                    role TEXT NOT NULL,
                    content TEXT NOT NULL,
                    protocol_data TEXT,
                    created_at TEXT NOT NULL,
                    archived_at TEXT NOT NULL,
                    PRIMARY KEY(session_id, sequence)
                );
                CREATE INDEX IF NOT EXISTS session_message_archive_order
                    ON session_message_archive(session_id, sequence);
                CREATE TABLE IF NOT EXISTS cli_chat_config (
                    session_id TEXT PRIMARY KEY REFERENCES sessions(id) ON DELETE CASCADE,
                    model TEXT NOT NULL,
                    workspace TEXT,
                    git_branch TEXT,
                    mode TEXT NOT NULL CHECK(mode IN ('observe','workspace'))
                );
                CREATE TABLE IF NOT EXISTS tasks (
                    id TEXT PRIMARY KEY,
                    run_id TEXT NOT NULL REFERENCES runs(id) ON DELETE CASCADE,
                    parent_task_id TEXT REFERENCES tasks(id) ON DELETE CASCADE,
                    objective TEXT NOT NULL,
                    acceptance_criteria TEXT NOT NULL,
                    input_artifacts TEXT NOT NULL DEFAULT '[]',
                    expected_outputs TEXT NOT NULL DEFAULT '[]',
                    assigned_role TEXT NOT NULL,
                    identity_name TEXT NOT NULL DEFAULT '',
                    model_route TEXT,
                    identity_instructions TEXT NOT NULL DEFAULT '',
                    procedure_snapshot TEXT,
                    workspace TEXT,
                    permission_scope TEXT NOT NULL,
                    budgets TEXT NOT NULL,
                    status TEXT NOT NULL,
                    checkpoint TEXT,
                    result TEXT,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    schema_version INTEGER NOT NULL DEFAULT 1
                );
                CREATE TABLE IF NOT EXISTS docker_sessions (
                    id TEXT PRIMARY KEY CHECK(length(id)=32),
                    run_id TEXT NOT NULL REFERENCES runs(id) ON DELETE CASCADE,
                    task_scope TEXT NOT NULL,
                    profile_sha256 TEXT NOT NULL CHECK(length(profile_sha256)=64),
                    image_reference TEXT NOT NULL,
                    state TEXT NOT NULL CHECK(state IN ('reserved','creating','ready','busy','stopping','closed','unknown')),
                    container_id TEXT,
                    active_execution_id TEXT,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    UNIQUE(run_id,task_scope)
                );
                CREATE INDEX IF NOT EXISTS docker_sessions_state_updated
                    ON docker_sessions(state,updated_at);
                CREATE TABLE IF NOT EXISTS task_dependencies (
                    task_id TEXT NOT NULL REFERENCES tasks(id) ON DELETE CASCADE,
                    depends_on_task_id TEXT NOT NULL REFERENCES tasks(id) ON DELETE CASCADE,
                    PRIMARY KEY(task_id, depends_on_task_id),
                    CHECK(task_id != depends_on_task_id)
                );
                CREATE TABLE IF NOT EXISTS specialist_profiles (
                    role TEXT PRIMARY KEY,
                    display_name TEXT NOT NULL,
                    model_route TEXT,
                    system_instructions TEXT NOT NULL DEFAULT '',
                    procedure_skill_id TEXT,
                    procedure_python_environment_digest TEXT,
                    procedure_npm_environment_digest TEXT,
                    updated_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS task_leases (
                    task_id TEXT PRIMARY KEY REFERENCES tasks(id) ON DELETE CASCADE,
                    token TEXT NOT NULL UNIQUE,
                    expires_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS tool_calls (
                    id TEXT PRIMARY KEY,
                    task_id TEXT REFERENCES tasks(id) ON DELETE SET NULL,
                    run_id TEXT NOT NULL REFERENCES runs(id) ON DELETE CASCADE,
                    tool_name TEXT NOT NULL,
                    tool_version TEXT NOT NULL,
                    arguments TEXT NOT NULL,
                    idempotency_key TEXT,
                    state TEXT NOT NULL,
                    result TEXT,
                    error TEXT,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    UNIQUE(run_id, idempotency_key)
                );
                CREATE TABLE IF NOT EXISTS artifacts (
                    id TEXT PRIMARY KEY,
                    run_id TEXT NOT NULL REFERENCES runs(id) ON DELETE CASCADE,
                    task_id TEXT REFERENCES tasks(id) ON DELETE SET NULL,
                    media_type TEXT NOT NULL,
                    storage_key TEXT NOT NULL,
                    size_bytes INTEGER NOT NULL CHECK(size_bytes >= 0),
                    sha256 TEXT NOT NULL,
                    provenance TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    original_filename TEXT
                );
                CREATE TABLE IF NOT EXISTS approvals (
                    id TEXT PRIMARY KEY,
                    run_id TEXT NOT NULL REFERENCES runs(id) ON DELETE CASCADE,
                    tool_call_id TEXT REFERENCES tool_calls(id) ON DELETE CASCADE,
                    requested_scope TEXT NOT NULL,
                    action_summary TEXT NOT NULL,
                    decision TEXT,
                    decided_at TEXT,
                    expires_at TEXT,
                    created_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS permission_grants (
                    id TEXT PRIMARY KEY,
                    scope TEXT NOT NULL CHECK(scope IN ('web.search')),
                    session_id TEXT REFERENCES sessions(id) ON DELETE CASCADE,
                    granted_at TEXT NOT NULL,
                    granted_by TEXT NOT NULL CHECK(granted_by='local_user'),
                    source_run_id TEXT NOT NULL,
                    source_request_id TEXT NOT NULL,
                    revoked_at TEXT
                );
                CREATE TABLE IF NOT EXISTS memories (
                    id TEXT PRIMARY KEY,
                    kind TEXT NOT NULL,
                    scope TEXT NOT NULL,
                    content TEXT NOT NULL,
                    provenance TEXT NOT NULL,
                    confidence REAL,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    schema_version INTEGER NOT NULL DEFAULT 1,
                    source_uri TEXT
                );
                CREATE TABLE IF NOT EXISTS skills (
                    id TEXT PRIMARY KEY,
                    name TEXT NOT NULL UNIQUE,
                    scope_path TEXT,
                    lifecycle_state TEXT NOT NULL,
                    active_version INTEGER,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS skill_versions (
                    skill_id TEXT NOT NULL REFERENCES skills(id) ON DELETE CASCADE,
                    version INTEGER NOT NULL,
                    content TEXT NOT NULL,
                    required_tools TEXT NOT NULL,
                    required_permissions TEXT NOT NULL,
                    evaluation_evidence TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    PRIMARY KEY(skill_id, version)
                );
                CREATE TABLE IF NOT EXISTS procedure_search_roots (
                    id TEXT PRIMARY KEY,
                    root_path TEXT NOT NULL UNIQUE,
                    created_at TEXT NOT NULL,
                    root_kind TEXT NOT NULL DEFAULT 'external' CHECK(root_kind IN ('external','creation_directory'))
                );
                CREATE TABLE IF NOT EXISTS skill_python_dependency_locks (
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
                CREATE TABLE IF NOT EXISTS skill_npm_dependency_locks (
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
                CREATE TABLE IF NOT EXISTS skill_npm_dependency_environments (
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
                CREATE TABLE IF NOT EXISTS skill_python_dependency_environments (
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
                CREATE TABLE IF NOT EXISTS skill_version_assets (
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
                CREATE TABLE IF NOT EXISTS skill_version_provenance (
                    skill_id TEXT NOT NULL,
                    version INTEGER NOT NULL,
                    package_name TEXT NOT NULL,
                    snapshot_sha256 TEXT NOT NULL CHECK(length(snapshot_sha256)=64),
                    actor TEXT NOT NULL CHECK(actor IN ('local-user','model','legacy')),
                    operation TEXT NOT NULL CHECK(operation IN ('create','import','revise','model_draft',
                        'model_revision','model_resource_revision','model_resource_removal','legacy')),
                    parent_version INTEGER,
                    parent_sha256 TEXT,
                    source_json TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    PRIMARY KEY(skill_id,version),
                    FOREIGN KEY(skill_id,version) REFERENCES skill_versions(skill_id,version) ON DELETE CASCADE,
                    CHECK((parent_version IS NULL AND parent_sha256 IS NULL) OR
                        (parent_version IS NOT NULL AND parent_sha256 IS NOT NULL AND length(parent_sha256)=64)),
                    CHECK(length(source_json)<=32768)
                );
                CREATE TABLE IF NOT EXISTS skill_lifecycle_events (
                    skill_id TEXT NOT NULL REFERENCES skills(id) ON DELETE CASCADE,
                    sequence INTEGER NOT NULL,
                    payload TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    PRIMARY KEY(skill_id, sequence)
                );
                CREATE TABLE IF NOT EXISTS skill_pins (
                    skill_id TEXT PRIMARY KEY REFERENCES skills(id) ON DELETE CASCADE,
                    actor TEXT NOT NULL CHECK(actor='local-user'),
                    created_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS schedules (
                    id TEXT PRIMARY KEY,
                    name TEXT NOT NULL DEFAULT '',
                    job_id TEXT UNIQUE,
                    objective TEXT NOT NULL,
                    recurrence TEXT NOT NULL,
                    mode TEXT NOT NULL DEFAULT 'observe',
                    timezone TEXT NOT NULL,
                    missed_run_policy TEXT NOT NULL,
                    overlap_policy TEXT NOT NULL,
                    quiet_hours TEXT,
                    delivery_destination TEXT,
                    failure_notification_destination TEXT,
                    enabled INTEGER NOT NULL DEFAULT 1,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS idempotent_schedule_requests (
                    request_id TEXT PRIMARY KEY,
                    payload_digest TEXT NOT NULL,
                    schedule_id TEXT NOT NULL UNIQUE REFERENCES schedules(id) ON DELETE CASCADE
                );
                CREATE TABLE IF NOT EXISTS schedule_executions (
                    id TEXT PRIMARY KEY,
                    schedule_id TEXT NOT NULL REFERENCES schedules(id) ON DELETE CASCADE,
                    occurrence_id TEXT NOT NULL UNIQUE,
                    run_id TEXT REFERENCES runs(id) ON DELETE SET NULL,
                    state TEXT NOT NULL,
                    delivery_evidence TEXT,
                    created_at TEXT NOT NULL,
                    completed_at TEXT
                );
                CREATE TABLE IF NOT EXISTS schedule_deliveries (
                    execution_id TEXT PRIMARY KEY REFERENCES schedule_executions(id) ON DELETE CASCADE,
                    account_id TEXT NOT NULL,
                    external_identity TEXT NOT NULL,
                    chat_id TEXT NOT NULL,
                    result_external_identity TEXT,
                    result_chat_id TEXT,
                    failure_external_identity TEXT,
                    failure_chat_id TEXT,
                    state TEXT NOT NULL,
                    message_id INTEGER,
                    delivery_error TEXT,
                    delivery_verified INTEGER CHECK(delivery_verified IN (0,1)),
                    attempt_count INTEGER NOT NULL DEFAULT 0,
                    next_attempt_at TEXT,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS schedule_deliveries_pending
                    ON schedule_deliveries(account_id,state,created_at);
                CREATE TABLE IF NOT EXISTS schedule_delivery_reconciliations (
                    id TEXT PRIMARY KEY,
                    execution_id TEXT NOT NULL REFERENCES schedule_deliveries(execution_id) ON DELETE CASCADE,
                    resolution TEXT NOT NULL CHECK (resolution IN ('delivered','retry')),
                    resolved_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS channel_bindings (
                    id TEXT PRIMARY KEY,
                    channel TEXT NOT NULL,
                    account_id TEXT NOT NULL,
                    external_identity TEXT NOT NULL,
                    session_id TEXT REFERENCES sessions(id) ON DELETE CASCADE,
                    identity_link_id TEXT,
                    authorized INTEGER NOT NULL DEFAULT 0,
                    created_at TEXT NOT NULL,
                    UNIQUE(channel, account_id, external_identity)
                );
                CREATE TABLE IF NOT EXISTS channel_identity_links (
                    id TEXT PRIMARY KEY,
                    shared_session_id TEXT NOT NULL REFERENCES sessions(id) ON DELETE CASCADE,
                    created_at TEXT NOT NULL,
                    revoked_at TEXT
                );
                CREATE TABLE IF NOT EXISTS channel_identity_link_events (
                    id TEXT PRIMARY KEY,
                    link_id TEXT NOT NULL,
                    action TEXT NOT NULL CHECK(action IN ('created','member_added','members_merged','merged_into','revoked')),
                    details TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS a2a_listener_settings (
                    id INTEGER PRIMARY KEY CHECK(id=1),
                    enabled INTEGER NOT NULL DEFAULT 0 CHECK(enabled IN (0,1)),
                    bind_address TEXT NOT NULL DEFAULT '127.0.0.1',
                    port INTEGER NOT NULL DEFAULT 8766 CHECK(port BETWEEN 1024 AND 65535),
                    allow_network INTEGER NOT NULL DEFAULT 0 CHECK(allow_network IN (0,1)),
                    tls_cert_path TEXT,
                    tls_key_path TEXT
                );
                INSERT OR IGNORE INTO a2a_listener_settings(id) VALUES(1);
                CREATE TABLE IF NOT EXISTS a2a_outbound_peers (
                    id TEXT PRIMARY KEY,
                    name TEXT NOT NULL CHECK(length(name) BETWEEN 1 AND 80),
                    agent_card_url TEXT NOT NULL CHECK(length(agent_card_url) BETWEEN 1 AND 2048),
                    created_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS a2a_outbound_tasks (
                    id TEXT PRIMARY KEY,
                    peer_id TEXT NOT NULL REFERENCES a2a_outbound_peers(id) ON DELETE RESTRICT,
                    idempotency_key TEXT NOT NULL CHECK(length(idempotency_key) BETWEEN 1 AND 64),
                    payload_digest TEXT NOT NULL CHECK(length(payload_digest)=64),
                    message_id TEXT NOT NULL UNIQUE,
                    state TEXT NOT NULL CHECK(state IN ('sending','sent','unknown')),
                    remote_task_id TEXT,
                    remote_context_id TEXT,
                    remote_task_json TEXT,
                    cancel_state TEXT NOT NULL DEFAULT 'not_requested'
                        CHECK(cancel_state IN ('not_requested','sending','sent','unknown')),
                    cancel_error TEXT,
                    last_error TEXT,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    UNIQUE(peer_id,idempotency_key)
                );
                CREATE INDEX IF NOT EXISTS a2a_outbound_tasks_peer_created
                    ON a2a_outbound_tasks(peer_id,created_at DESC);
                CREATE TABLE IF NOT EXISTS a2a_push_configs (
                    id TEXT PRIMARY KEY,
                    run_id TEXT NOT NULL REFERENCES runs(id) ON DELETE CASCADE,
                    url_sha256 TEXT NOT NULL CHECK(length(url_sha256)=64),
                    credential_profile TEXT NOT NULL,
                    last_event_sequence INTEGER NOT NULL DEFAULT 0 CHECK(last_event_sequence>=0),
                    active INTEGER NOT NULL DEFAULT 1 CHECK(active IN (0,1)),
                    created_at TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS a2a_push_configs_run_created
                    ON a2a_push_configs(run_id,created_at,id);
                CREATE TABLE IF NOT EXISTS a2a_push_outbox (
                    id TEXT PRIMARY KEY,
                    config_id TEXT NOT NULL REFERENCES a2a_push_configs(id) ON DELETE CASCADE,
                    event_sequence INTEGER NOT NULL,
                    payload TEXT NOT NULL CHECK(length(payload)<=65536),
                    state TEXT NOT NULL CHECK(state IN ('pending','sending','sent','dead')),
                    attempts INTEGER NOT NULL DEFAULT 0 CHECK(attempts BETWEEN 0 AND 5),
                    next_attempt_at TEXT NOT NULL,
                    last_error TEXT,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    UNIQUE(config_id,event_sequence)
                );
                CREATE INDEX IF NOT EXISTS a2a_push_outbox_ready
                    ON a2a_push_outbox(state,next_attempt_at,created_at);
                CREATE TABLE IF NOT EXISTS telegram_pairing_codes (
                    code_hash TEXT PRIMARY KEY,
                    created_at TEXT NOT NULL,
                    expires_at TEXT NOT NULL,
                    consumed_at TEXT
                );
                CREATE TABLE IF NOT EXISTS telegram_bots (
                    account_id TEXT PRIMARY KEY,
                    username TEXT,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS telegram_allowed_groups (
                    account_id TEXT NOT NULL REFERENCES telegram_bots(account_id) ON DELETE CASCADE,
                    group_id TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    PRIMARY KEY(account_id,group_id)
                );
                CREATE TABLE IF NOT EXISTS telegram_group_sessions (
                    account_id TEXT NOT NULL REFERENCES telegram_bots(account_id) ON DELETE CASCADE,
                    group_id TEXT NOT NULL,
                    topic_id INTEGER NOT NULL DEFAULT 0 CHECK(topic_id>=0),
                    session_id TEXT NOT NULL REFERENCES sessions(id) ON DELETE CASCADE,
                    created_at TEXT NOT NULL,
                    PRIMARY KEY(account_id,group_id,topic_id)
                );
                CREATE TABLE IF NOT EXISTS telegram_updates (
                    account_id TEXT NOT NULL,
                    update_id INTEGER NOT NULL,
                    user_id TEXT,
                    chat_id TEXT,
                    topic_id INTEGER NOT NULL DEFAULT 0 CHECK(topic_id>=0),
                    session_id TEXT REFERENCES sessions(id) ON DELETE SET NULL,
                    run_id TEXT REFERENCES runs(id) ON DELETE SET NULL,
                    state TEXT NOT NULL,
                    delivery_state TEXT,
                    delivery_message_id INTEGER,
                    received_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    PRIMARY KEY(account_id, update_id)
                );
                CREATE INDEX IF NOT EXISTS telegram_updates_delivery
                    ON telegram_updates(delivery_state, updated_at);
                CREATE TABLE IF NOT EXISTS telegram_delivery_reconciliations (
                    id TEXT PRIMARY KEY,
                    account_id TEXT NOT NULL,
                    update_id INTEGER NOT NULL,
                    resolution TEXT NOT NULL CHECK (resolution IN ('delivered','retry')),
                    resolved_at TEXT NOT NULL,
                    FOREIGN KEY(account_id, update_id)
                        REFERENCES telegram_updates(account_id, update_id) ON DELETE CASCADE
                );
                CREATE TABLE IF NOT EXISTS telegram_offsets (
                    account_id TEXT PRIMARY KEY,
                    next_offset INTEGER NOT NULL,
                    last_update_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS email_mailboxes (
                    id TEXT PRIMARY KEY,
                    address TEXT NOT NULL UNIQUE,
                    config_json TEXT NOT NULL,
                    uid_validity TEXT,
                    last_uid INTEGER NOT NULL DEFAULT 0,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS email_messages (
                    mailbox_id TEXT NOT NULL REFERENCES email_mailboxes(id) ON DELETE CASCADE,
                    uid_validity TEXT NOT NULL,
                    uid TEXT NOT NULL,
                    message_id TEXT,
                    sender TEXT,
                    session_id TEXT REFERENCES sessions(id) ON DELETE SET NULL,
                    run_id TEXT REFERENCES runs(id) ON DELETE SET NULL,
                    state TEXT NOT NULL,
                    delivery_state TEXT,
                    delivery_message_id TEXT,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    PRIMARY KEY(mailbox_id,uid_validity,uid)
                );
                CREATE INDEX IF NOT EXISTS email_messages_delivery
                    ON email_messages(mailbox_id,delivery_state,created_at);
                CREATE TABLE IF NOT EXISTS ntfy_messages (
                    account_id TEXT NOT NULL,
                    message_id TEXT NOT NULL,
                    topic TEXT NOT NULL,
                    session_id TEXT REFERENCES sessions(id) ON DELETE SET NULL,
                    run_id TEXT REFERENCES runs(id) ON DELETE SET NULL,
                    state TEXT NOT NULL CHECK(state IN ('processing','ignored','queued')),
                    delivery_state TEXT CHECK(delivery_state IN ('pending','sending','sent','unknown','failed')),
                    delivery_message_id TEXT,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    PRIMARY KEY(account_id,message_id)
                );
                CREATE INDEX IF NOT EXISTS ntfy_messages_delivery
                    ON ntfy_messages(account_id,delivery_state,created_at);
                CREATE TABLE IF NOT EXISTS irc_messages (
                    account_id TEXT NOT NULL,
                    message_id TEXT NOT NULL,
                    session_id TEXT REFERENCES sessions(id) ON DELETE SET NULL,
                    run_id TEXT REFERENCES runs(id) ON DELETE SET NULL,
                    reply_target TEXT,
                    reply_body TEXT,
                    state TEXT NOT NULL CHECK(state IN ('processing','ignored','queued')),
                    delivery_state TEXT CHECK(delivery_state IN ('pending','sending','sent','unknown')),
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    PRIMARY KEY(account_id,message_id)
                );
                CREATE INDEX IF NOT EXISTS irc_messages_delivery
                    ON irc_messages(account_id,delivery_state,created_at);
                CREATE TABLE IF NOT EXISTS line_reply_outbox (
                    event_key TEXT PRIMARY KEY,
                    run_id TEXT NOT NULL REFERENCES runs(id) ON DELETE CASCADE,
                    credential_profile TEXT NOT NULL UNIQUE,
                    expires_at TEXT NOT NULL,
                    state TEXT NOT NULL CHECK(state IN ('pending','sending','sent','failed','unknown','expired')),
                    response_status INTEGER,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS line_reply_outbox_ready
                    ON line_reply_outbox(state,expires_at,created_at);
                CREATE TABLE IF NOT EXISTS ntfy_delivery_reconciliations (
                    id TEXT PRIMARY KEY,
                    account_id TEXT NOT NULL,
                    message_id TEXT NOT NULL,
                    resolution TEXT NOT NULL CHECK(resolution IN ('delivered','retry')),
                    resolved_at TEXT NOT NULL,
                    FOREIGN KEY(account_id,message_id)
                        REFERENCES ntfy_messages(account_id,message_id) ON DELETE CASCADE
                );
                CREATE TABLE IF NOT EXISTS email_delivery_reconciliations (
                    id TEXT PRIMARY KEY,
                    mailbox_id TEXT NOT NULL,
                    uid_validity TEXT NOT NULL,
                    uid TEXT NOT NULL,
                    resolution TEXT NOT NULL CHECK (resolution IN ('delivered','retry')),
                    resolved_at TEXT NOT NULL,
                    FOREIGN KEY(mailbox_id,uid_validity,uid)
                        REFERENCES email_messages(mailbox_id,uid_validity,uid) ON DELETE CASCADE
                );
                CREATE TABLE IF NOT EXISTS provider_profiles (
                    id TEXT PRIMARY KEY,
                    adapter TEXT NOT NULL,
                    endpoint TEXT NOT NULL,
                    selected_model TEXT,
                    secret_reference TEXT,
                    capability_snapshot TEXT,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS mcp_servers (
                    id TEXT PRIMARY KEY,
                    name TEXT NOT NULL UNIQUE,
                    command TEXT NOT NULL,
                    args TEXT NOT NULL,
                    cwd TEXT,
                    secret_env TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    transport TEXT NOT NULL DEFAULT 'stdio' CHECK(transport IN ('stdio','streamable_http')),
                    protocol_mode TEXT NOT NULL DEFAULT 'auto' CHECK(protocol_mode IN ('auto','legacy')),
                    endpoint TEXT,
                    plugin_root TEXT,
                    plugin_data TEXT,
                    plugin_headers TEXT,
                    plugin_sha256 TEXT,
                    trust_environment INTEGER NOT NULL DEFAULT 1 CHECK(trust_environment IN (0,1)),
                    memory_limit_mb INTEGER,
                    cpu_limit_percent INTEGER,
                    network_isolation INTEGER NOT NULL DEFAULT 0 CHECK(network_isolation IN (0,1)),
                    roots TEXT NOT NULL DEFAULT '[]'
                );
                CREATE TABLE IF NOT EXISTS mcp_server_tools (
                    server_id TEXT NOT NULL REFERENCES mcp_servers(id) ON DELETE CASCADE,
                    name TEXT NOT NULL,
                    title TEXT,
                    description TEXT,
                    input_schema TEXT NOT NULL,
                    output_schema TEXT,
                    schema_sha256 TEXT NOT NULL,
                    permission TEXT NOT NULL CHECK(permission IN ('none','read','write')),
                    updated_at TEXT NOT NULL,
                    PRIMARY KEY(server_id,name)
                );
                """
            )
            current_run_columns = {
                row["name"] for row in connection.execute("PRAGMA table_info(runs)").fetchall()
            }
            if current_run_columns and "lease_owner" not in current_run_columns:
                connection.execute("ALTER TABLE runs ADD COLUMN lease_owner TEXT")
                connection.execute("ALTER TABLE runs ADD COLUMN lease_expires_at TEXT")
            channel_binding_columns = {
                row["name"] for row in connection.execute("PRAGMA table_info(channel_bindings)")
            }
            if "identity_link_id" not in channel_binding_columns:
                connection.execute("ALTER TABLE channel_bindings ADD COLUMN identity_link_id TEXT")
            connection.execute(
                "CREATE INDEX IF NOT EXISTS channel_bindings_identity_link_idx "
                "ON channel_bindings(identity_link_id)"
            )
            default_profiles = (
                (
                    "planner",
                    "Planner",
                    "Decompose the objective into bounded tasks with clear dependencies and observable acceptance criteria.",
                ),
                (
                    "researcher",
                    "Researcher",
                    "Gather relevant evidence and distinguish direct observations from assumptions.",
                ),
                (
                    "developer",
                    "Developer",
                    "Make the smallest scoped implementation change that satisfies the assigned acceptance criteria.",
                ),
                (
                    "reviewer",
                    "Reviewer",
                    "Independently inspect the proposed result and report concrete defects or supporting evidence.",
                ),
                (
                    "tester",
                    "Tester",
                    "Select checks that directly exercise the assigned behavior and report their actual outcomes.",
                ),
                (
                    "executor",
                    "Executor",
                    "Carry out the assigned task within its saved permissions and report only observed results.",
                ),
            )
            profile_columns = {
                row["name"] for row in connection.execute("PRAGMA table_info(specialist_profiles)")
            }
            if "procedure_skill_id" not in profile_columns:
                connection.execute(
                    "ALTER TABLE specialist_profiles ADD COLUMN procedure_skill_id TEXT"
                )
            if "procedure_python_environment_digest" not in profile_columns:
                connection.execute(
                    "ALTER TABLE specialist_profiles ADD COLUMN procedure_python_environment_digest TEXT"
                )
            if "procedure_npm_environment_digest" not in profile_columns:
                connection.execute(
                    "ALTER TABLE specialist_profiles ADD COLUMN procedure_npm_environment_digest TEXT"
                )
            if "system_instructions" not in profile_columns:
                connection.execute(
                    "ALTER TABLE specialist_profiles ADD COLUMN system_instructions TEXT NOT NULL DEFAULT ''"
                )
                for role, _display_name, instructions in default_profiles:
                    connection.execute(
                        "UPDATE specialist_profiles SET system_instructions=? WHERE role=?",
                        (instructions, role),
                    )
            for role, display_name, instructions in default_profiles:
                connection.execute(
                    "INSERT OR IGNORE INTO specialist_profiles (role,display_name,model_route,system_instructions,updated_at) VALUES (?,?,NULL,?,?)",
                    (role, display_name, instructions, utc_now()),
                )
            task_columns = {row["name"] for row in connection.execute("PRAGMA table_info(tasks)")}
            if "procedure_snapshot" not in task_columns:
                connection.execute("ALTER TABLE tasks ADD COLUMN procedure_snapshot TEXT")
            if "input_artifacts" not in task_columns:
                connection.execute(
                    "ALTER TABLE tasks ADD COLUMN input_artifacts TEXT NOT NULL DEFAULT '[]'"
                )
            if "expected_outputs" not in task_columns:
                connection.execute(
                    "ALTER TABLE tasks ADD COLUMN expected_outputs TEXT NOT NULL DEFAULT '[]'"
                )
            if "identity_instructions" not in task_columns:
                connection.execute(
                    "ALTER TABLE tasks ADD COLUMN identity_instructions TEXT NOT NULL DEFAULT ''"
                )
            connection.execute(
                "CREATE TABLE IF NOT EXISTS task_identity_memories ("
                "task_id TEXT NOT NULL REFERENCES tasks(id) ON DELETE CASCADE,"
                "memory_id TEXT NOT NULL REFERENCES memories(id) ON DELETE CASCADE,"
                "ordinal INTEGER NOT NULL CHECK(ordinal BETWEEN 0 AND 49),"
                "content TEXT NOT NULL,"
                "PRIMARY KEY(task_id,memory_id),"
                "UNIQUE(task_id,ordinal))"
            )
            if "identity_name" not in task_columns:
                connection.execute(
                    "ALTER TABLE tasks ADD COLUMN identity_name TEXT NOT NULL DEFAULT ''"
                )
                connection.execute(
                    "UPDATE tasks SET identity_name=COALESCE((SELECT display_name FROM specialist_profiles WHERE role=tasks.assigned_role),tasks.assigned_role)"
                )
            email_mailbox_columns = {
                row["name"] for row in connection.execute("PRAGMA table_info(email_mailboxes)")
            }
            if "uid_validity" not in email_mailbox_columns:
                connection.execute("ALTER TABLE email_mailboxes ADD COLUMN uid_validity TEXT")
            if "last_uid" not in email_mailbox_columns:
                connection.execute(
                    "ALTER TABLE email_mailboxes ADD COLUMN last_uid INTEGER NOT NULL DEFAULT 0"
                )
            columns = {row["name"] for row in connection.execute("PRAGMA table_info(tool_calls)")}
            if "provider_call_id" not in columns:
                connection.execute("ALTER TABLE tool_calls ADD COLUMN provider_call_id TEXT")
            # Legacy journal IDs were the provider IDs. Keep their primary keys and FKs intact.
            connection.execute(
                "UPDATE tool_calls SET provider_call_id=id WHERE provider_call_id IS NULL"
            )
            connection.execute(
                "CREATE UNIQUE INDEX IF NOT EXISTS tool_calls_run_provider_idx ON tool_calls(run_id,provider_call_id)"
            )
            delivery_columns = {
                row["name"] for row in connection.execute("PRAGMA table_info(schedule_deliveries)")
            }
            schedule_columns = {
                row["name"] for row in connection.execute("PRAGMA table_info(schedules)")
            }
            if "name" not in schedule_columns:
                connection.execute("ALTER TABLE schedules ADD COLUMN name TEXT NOT NULL DEFAULT ''")
            if "job_id" not in schedule_columns:
                connection.execute("ALTER TABLE schedules ADD COLUMN job_id TEXT")
                connection.execute(
                    "CREATE UNIQUE INDEX IF NOT EXISTS schedules_job_id_idx "
                    "ON schedules(job_id) WHERE job_id IS NOT NULL"
                )
            connection.execute(
                "UPDATE schedules SET name=CASE WHEN objective='' THEN 'Scheduled task' "
                "ELSE substr(objective,1,200) END WHERE name=''"
            )
            if "failure_notification_destination" not in schedule_columns:
                connection.execute(
                    "ALTER TABLE schedules ADD COLUMN failure_notification_destination TEXT"
                )
            if "mode" not in schedule_columns:
                connection.execute(
                    "ALTER TABLE schedules ADD COLUMN mode TEXT NOT NULL DEFAULT 'observe'"
                )
            if "failure_external_identity" not in delivery_columns:
                connection.execute(
                    "ALTER TABLE schedule_deliveries ADD COLUMN failure_external_identity TEXT"
                )
            if "failure_chat_id" not in delivery_columns:
                connection.execute(
                    "ALTER TABLE schedule_deliveries ADD COLUMN failure_chat_id TEXT"
                )
            if "result_external_identity" not in delivery_columns:
                connection.execute(
                    "ALTER TABLE schedule_deliveries ADD COLUMN result_external_identity TEXT"
                )
                connection.execute(
                    "UPDATE schedule_deliveries SET result_external_identity=external_identity"
                )
            if "result_chat_id" not in delivery_columns:
                connection.execute("ALTER TABLE schedule_deliveries ADD COLUMN result_chat_id TEXT")
                connection.execute("UPDATE schedule_deliveries SET result_chat_id=chat_id")
            if "attempt_count" not in delivery_columns:
                connection.execute(
                    "ALTER TABLE schedule_deliveries ADD COLUMN attempt_count INTEGER NOT NULL DEFAULT 0"
                )
            if "next_attempt_at" not in delivery_columns:
                connection.execute(
                    "ALTER TABLE schedule_deliveries ADD COLUMN next_attempt_at TEXT"
                )
            if "delivery_error" not in delivery_columns:
                connection.execute("ALTER TABLE schedule_deliveries ADD COLUMN delivery_error TEXT")
            if "delivery_verified" not in delivery_columns:
                connection.execute(
                    "ALTER TABLE schedule_deliveries ADD COLUMN delivery_verified INTEGER "
                    "CHECK(delivery_verified IN (0,1))"
                )
                connection.execute(
                    "UPDATE schedule_deliveries SET delivery_verified=1 "
                    "WHERE state='sent' AND message_id IS NOT NULL"
                )
            connection.execute(
                "CREATE INDEX IF NOT EXISTS schedule_deliveries_retry ON schedule_deliveries(account_id,state,next_attempt_at,created_at)"
            )
            mcp_columns = {
                row["name"] for row in connection.execute("PRAGMA table_info(mcp_servers)")
            }
            if "transport" not in mcp_columns:
                connection.execute(
                    "ALTER TABLE mcp_servers ADD COLUMN transport TEXT NOT NULL DEFAULT 'stdio'"
                )
            if "protocol_mode" not in mcp_columns:
                connection.execute(
                    "ALTER TABLE mcp_servers ADD COLUMN protocol_mode TEXT NOT NULL DEFAULT 'auto'"
                )
            if "endpoint" not in mcp_columns:
                connection.execute("ALTER TABLE mcp_servers ADD COLUMN endpoint TEXT")
            if "plugin_root" not in mcp_columns:
                connection.execute("ALTER TABLE mcp_servers ADD COLUMN plugin_root TEXT")
            if "plugin_data" not in mcp_columns:
                connection.execute("ALTER TABLE mcp_servers ADD COLUMN plugin_data TEXT")
            if "plugin_headers" not in mcp_columns:
                connection.execute(
                    "ALTER TABLE mcp_servers ADD COLUMN plugin_headers TEXT NOT NULL DEFAULT '{}' "
                )
            if "plugin_sha256" not in mcp_columns:
                connection.execute("ALTER TABLE mcp_servers ADD COLUMN plugin_sha256 TEXT")
            if "trust_environment" not in mcp_columns:
                # Preserve the historical httpx trust_env behavior for existing servers.
                connection.execute(
                    "ALTER TABLE mcp_servers ADD COLUMN trust_environment INTEGER NOT NULL DEFAULT 1 CHECK(trust_environment IN (0,1))"
                )
            if "memory_limit_mb" not in mcp_columns:
                # Existing MCP processes retain their historic, uncapped behavior.
                connection.execute("ALTER TABLE mcp_servers ADD COLUMN memory_limit_mb INTEGER")
            if "cpu_limit_percent" not in mcp_columns:
                connection.execute("ALTER TABLE mcp_servers ADD COLUMN cpu_limit_percent INTEGER")
            if "network_isolation" not in mcp_columns:
                connection.execute(
                    "ALTER TABLE mcp_servers ADD COLUMN network_isolation INTEGER NOT NULL DEFAULT 0 CHECK(network_isolation IN (0,1))"
                )
            if "roots" not in mcp_columns:
                # Existing integrations do not disclose filesystem paths to servers.
                connection.execute(
                    "ALTER TABLE mcp_servers ADD COLUMN roots TEXT NOT NULL DEFAULT '[]'"
                )
            if connection.execute("PRAGMA user_version").fetchone()[0] < 3:
                install_index(connection)
            memory_columns = {
                row["name"] for row in connection.execute("PRAGMA table_info(memories)")
            }
            if "source_uri" not in memory_columns:
                connection.execute("ALTER TABLE memories ADD COLUMN source_uri TEXT")
            artifact_columns = {
                row["name"] for row in connection.execute("PRAGMA table_info(artifacts)")
            }
            if "original_filename" not in artifact_columns:
                connection.execute("ALTER TABLE artifacts ADD COLUMN original_filename TEXT")
            a2a_listener_columns = {
                row["name"]
                for row in connection.execute("PRAGMA table_info(a2a_listener_settings)")
            }
            if "tls_cert_path" not in a2a_listener_columns:
                connection.execute(
                    "ALTER TABLE a2a_listener_settings ADD COLUMN tls_cert_path TEXT"
                )
            if "tls_key_path" not in a2a_listener_columns:
                connection.execute("ALTER TABLE a2a_listener_settings ADD COLUMN tls_key_path TEXT")
            identity_event_schema = connection.execute(
                "SELECT sql FROM sqlite_master WHERE type='table' AND name='channel_identity_link_events'"
            ).fetchone()
            if identity_event_schema is not None and (
                "member_added" not in str(identity_event_schema["sql"])
                or "members_merged" not in str(identity_event_schema["sql"])
                or "merged_into" not in str(identity_event_schema["sql"])
            ):
                connection.execute(
                    "ALTER TABLE channel_identity_link_events RENAME TO channel_identity_link_events_v21"
                )
                connection.execute(
                    """CREATE TABLE channel_identity_link_events (
                           id TEXT PRIMARY KEY,
                           link_id TEXT NOT NULL,
                           action TEXT NOT NULL CHECK(action IN ('created','member_added','members_merged','merged_into','revoked')),
                           details TEXT NOT NULL,
                           created_at TEXT NOT NULL
                       )"""
                )
                connection.execute(
                    "INSERT INTO channel_identity_link_events SELECT * FROM channel_identity_link_events_v21"
                )
                connection.execute("DROP TABLE channel_identity_link_events_v21")
            outbound_task_columns = {
                row["name"] for row in connection.execute("PRAGMA table_info(a2a_outbound_tasks)")
            }
            if "cancel_state" not in outbound_task_columns:
                connection.execute(
                    "ALTER TABLE a2a_outbound_tasks ADD COLUMN cancel_state TEXT NOT NULL "
                    "DEFAULT 'not_requested' CHECK(cancel_state IN "
                    "('not_requested','sending','sent','unknown'))"
                )
            if "cancel_error" not in outbound_task_columns:
                connection.execute("ALTER TABLE a2a_outbound_tasks ADD COLUMN cancel_error TEXT")
            connection.execute(
                """CREATE TABLE IF NOT EXISTS webhook_routes (
                    id TEXT PRIMARY KEY,
                    name TEXT NOT NULL CHECK(length(name) BETWEEN 1 AND 80),
                    callback_url TEXT NOT NULL CHECK(length(callback_url) BETWEEN 1 AND 2048),
                    created_at TEXT NOT NULL
                )"""
            )
            connection.execute(
                """CREATE TABLE IF NOT EXISTS webhook_deliveries (
                    id TEXT PRIMARY KEY,
                    run_id TEXT NOT NULL UNIQUE REFERENCES runs(id) ON DELETE CASCADE,
                    route_id TEXT NOT NULL,
                    event_id TEXT NOT NULL,
                    callback_url TEXT NOT NULL,
                    state TEXT NOT NULL CHECK(state IN
                        ('awaiting_review','pending','sending','sent','unknown','failed','cancelled')),
                    payload TEXT,
                    payload_sha256 TEXT,
                    response_status INTEGER,
                    error TEXT,
                    resolution TEXT CHECK(resolution IN
                        ('confirmed_delivered','confirmed_not_delivered')),
                    resolved_at TEXT,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                )"""
            )
            webhook_delivery_columns = {
                row["name"] for row in connection.execute("PRAGMA table_info(webhook_deliveries)")
            }
            if "resolution" not in webhook_delivery_columns:
                connection.execute(
                    "ALTER TABLE webhook_deliveries ADD COLUMN resolution TEXT "
                    "CHECK(resolution IN ('confirmed_delivered','confirmed_not_delivered'))"
                )
            if "resolved_at" not in webhook_delivery_columns:
                connection.execute("ALTER TABLE webhook_deliveries ADD COLUMN resolved_at TEXT")
            connection.execute(
                "CREATE INDEX IF NOT EXISTS webhook_deliveries_pending "
                "ON webhook_deliveries(state,created_at)"
            )
            connection.execute(
                "UPDATE webhook_deliveries SET state='unknown',error='Process stopped during callback delivery.',updated_at=? "
                "WHERE state='sending'",
                (utc_now(),),
            )
            connection.execute(
                "UPDATE webhook_deliveries SET state='unknown',"
                "error='Owner-confirmed callback retry was interrupted; inspect the receiver before retrying.',"
                "updated_at=? WHERE state='pending'",
                (utc_now(),),
            )
            session_columns = {
                row["name"] for row in connection.execute("PRAGMA table_info(sessions)")
            }
            if "parent_session_id" not in session_columns:
                connection.execute(
                    "ALTER TABLE sessions ADD COLUMN parent_session_id TEXT "
                    "REFERENCES sessions(id) ON DELETE SET NULL"
                )
            if "ended_at" not in session_columns:
                connection.execute("ALTER TABLE sessions ADD COLUMN ended_at TEXT")
            if "end_reason" not in session_columns:
                connection.execute("ALTER TABLE sessions ADD COLUMN end_reason TEXT")
            for column in ("pinned", "archived", "hidden", "unread"):
                if column not in session_columns:
                    connection.execute(
                        f"ALTER TABLE sessions ADD COLUMN {column} INTEGER NOT NULL DEFAULT 0 "
                        f"CHECK({column} IN (0,1))"
                    )
            if "runtime_revision" not in session_columns:
                connection.execute(
                    "ALTER TABLE sessions ADD COLUMN runtime_revision INTEGER NOT NULL DEFAULT 0 "
                    "CHECK(runtime_revision >= 0)"
                )
            message_columns = {
                row["name"] for row in connection.execute("PRAGMA table_info(messages)")
            }
            if "protocol_data" not in message_columns:
                connection.execute("ALTER TABLE messages ADD COLUMN protocol_data TEXT")
            if "runtime_generation" not in session_columns:
                connection.execute(
                    "ALTER TABLE sessions ADD COLUMN runtime_generation TEXT NOT NULL DEFAULT ''"
                )
            cli_chat_columns = {
                row["name"] for row in connection.execute("PRAGMA table_info(cli_chat_config)")
            }
            if "git_branch" not in cli_chat_columns:
                connection.execute("ALTER TABLE cli_chat_config ADD COLUMN git_branch TEXT")
            connection.execute(
                "UPDATE sessions SET runtime_generation=lower(hex(randomblob(16))) "
                "WHERE runtime_generation=''"
            )
            # These triggers make snapshots cover writes from every session API and
            # storage path, including transcript rows written in the same transaction.
            for trigger in (
                """CREATE TRIGGER IF NOT EXISTS sessions_runtime_generation_insert
                AFTER INSERT ON sessions WHEN NEW.runtime_generation=''
                BEGIN
                    UPDATE sessions SET runtime_generation=lower(hex(randomblob(16)))
                    WHERE id=NEW.id;
                END""",
                """CREATE TRIGGER IF NOT EXISTS sessions_runtime_revision_update
                AFTER UPDATE ON sessions
                WHEN NEW.runtime_revision=OLD.runtime_revision AND (
                    NEW.parent_session_id IS NOT OLD.parent_session_id OR
                    NEW.ended_at IS NOT OLD.ended_at OR NEW.end_reason IS NOT OLD.end_reason OR
                    NEW.channel IS NOT OLD.channel OR NEW.account_id IS NOT OLD.account_id OR
                    NEW.title IS NOT OLD.title OR NEW.pinned IS NOT OLD.pinned OR
                    NEW.archived IS NOT OLD.archived OR NEW.hidden IS NOT OLD.hidden OR
                    NEW.unread IS NOT OLD.unread OR NEW.updated_at IS NOT OLD.updated_at OR
                    NEW.schema_version IS NOT OLD.schema_version
                )
                BEGIN
                    UPDATE sessions SET runtime_revision=OLD.runtime_revision+1 WHERE id=NEW.id;
                END""",
                """CREATE TRIGGER IF NOT EXISTS messages_runtime_revision_insert
                AFTER INSERT ON messages
                BEGIN
                    UPDATE sessions SET runtime_revision=runtime_revision+1 WHERE id=NEW.session_id;
                END""",
                """CREATE TRIGGER IF NOT EXISTS messages_runtime_revision_update
                AFTER UPDATE ON messages
                WHEN NEW.session_id IS NOT OLD.session_id OR NEW.sequence IS NOT OLD.sequence OR
                     NEW.role IS NOT OLD.role OR NEW.content IS NOT OLD.content OR
                     NEW.created_at IS NOT OLD.created_at OR NEW.run_id IS NOT OLD.run_id
                BEGIN
                    UPDATE sessions SET runtime_revision=runtime_revision+1 WHERE id=OLD.session_id;
                    UPDATE sessions SET runtime_revision=runtime_revision+1
                    WHERE id=NEW.session_id AND NEW.session_id IS NOT OLD.session_id;
                END""",
                """CREATE TRIGGER IF NOT EXISTS messages_runtime_revision_delete
                AFTER DELETE ON messages
                BEGIN
                    UPDATE sessions SET runtime_revision=runtime_revision+1 WHERE id=OLD.session_id;
                END""",
                """CREATE TRIGGER IF NOT EXISTS session_message_archive_revision_insert
                AFTER INSERT ON session_message_archive
                BEGIN
                    UPDATE sessions SET runtime_revision=runtime_revision+1
                    WHERE id=NEW.session_id;
                END""",
                """CREATE TRIGGER IF NOT EXISTS session_message_archive_revision_update
                AFTER UPDATE ON session_message_archive
                WHEN NEW.session_id IS NOT OLD.session_id OR NEW.sequence IS NOT OLD.sequence OR
                     NEW.id IS NOT OLD.id OR NEW.run_id IS NOT OLD.run_id OR
                     NEW.role IS NOT OLD.role OR NEW.content IS NOT OLD.content OR
                     NEW.protocol_data IS NOT OLD.protocol_data OR NEW.created_at IS NOT OLD.created_at
                BEGIN
                    UPDATE sessions SET runtime_revision=runtime_revision+1
                    WHERE id=OLD.session_id;
                    UPDATE sessions SET runtime_revision=runtime_revision+1
                    WHERE id=NEW.session_id AND NEW.session_id IS NOT OLD.session_id;
                END""",
                """CREATE TRIGGER IF NOT EXISTS session_message_archive_revision_delete
                AFTER DELETE ON session_message_archive
                BEGIN
                    UPDATE sessions SET runtime_revision=runtime_revision+1
                    WHERE id=OLD.session_id;
                END""",
            ):
                connection.execute(trigger)
            if previous_schema_version < 71:
                telegram_update_columns = {
                    str(row[1]) for row in connection.execute("PRAGMA table_info(telegram_updates)")
                }
                if "topic_id" not in telegram_update_columns:
                    connection.execute(
                        "ALTER TABLE telegram_updates ADD COLUMN topic_id INTEGER NOT NULL DEFAULT 0 CHECK(topic_id>=0)"
                    )
            if previous_schema_version < 67:
                permission_grant_columns = {
                    str(row[1])
                    for row in connection.execute("PRAGMA table_info(permission_grants)")
                }
                if "session_id" not in permission_grant_columns:
                    connection.execute(
                        "ALTER TABLE permission_grants ADD COLUMN session_id TEXT "
                        "REFERENCES sessions(id) ON DELETE CASCADE"
                    )
                connection.execute("DROP INDEX IF EXISTS permission_grants_one_active_scope")
                connection.execute(
                    "DROP INDEX IF EXISTS permission_grants_one_active_profile_scope"
                )
                connection.execute(
                    "DROP INDEX IF EXISTS permission_grants_one_active_session_scope"
                )
                connection.execute(
                    "CREATE UNIQUE INDEX permission_grants_one_active_profile_scope "
                    "ON permission_grants(scope) WHERE session_id IS NULL AND revoked_at IS NULL"
                )
                connection.execute(
                    "CREATE UNIQUE INDEX permission_grants_one_active_session_scope "
                    "ON permission_grants(scope,session_id) "
                    "WHERE session_id IS NOT NULL AND revoked_at IS NULL"
                )
            install_cli_session_index(connection)
            if previous_schema_version < DATABASE_SCHEMA_VERSION:
                skill_columns = {
                    str(row[1]) for row in connection.execute("PRAGMA table_info(skills)")
                }
                if "scope_path" not in skill_columns:
                    connection.execute("ALTER TABLE skills ADD COLUMN scope_path TEXT")
                connection.execute(
                    "CREATE INDEX IF NOT EXISTS skills_scope_path_name ON skills(scope_path,name)"
                )
                if previous_schema_version < 73:
                    _migrate_skill_scope_names(connection)
                if previous_schema_version < 74:
                    # Hermes resolves trusted project skills ahead of profile skills.
                    # Keep each scope unique, but allow an active project procedure
                    # to override a same-named profile procedure in that workspace.
                    connection.execute("DROP TRIGGER IF EXISTS skills_scope_name_insert")
                    connection.execute("DROP TRIGGER IF EXISTS skills_scope_name_update")
                if previous_schema_version < 75:
                    connection.execute(
                        "CREATE TABLE IF NOT EXISTS procedure_search_roots ("
                        "id TEXT PRIMARY KEY,root_path TEXT NOT NULL UNIQUE,created_at TEXT NOT NULL)"
                    )
                if previous_schema_version < 76:
                    connection.execute(
                        "CREATE TABLE IF NOT EXISTS procedure_search_root_scans ("
                        "root_id TEXT PRIMARY KEY REFERENCES procedure_search_roots(id) ON DELETE CASCADE,"
                        "scanned_at TEXT NOT NULL,catalog_json TEXT NOT NULL,catalog_sha256 TEXT NOT NULL)"
                    )
                if previous_schema_version < 77:
                    columns = {
                        str(row["name"])
                        for row in connection.execute("PRAGMA table_info(procedure_search_roots)")
                    }
                    if "root_kind" not in columns:
                        connection.execute(
                            "ALTER TABLE procedure_search_roots ADD COLUMN root_kind TEXT NOT NULL "
                            "DEFAULT 'external' CHECK(root_kind IN ('external','creation_directory'))"
                        )
                if previous_schema_version < 78:
                    connection.execute(
                        "CREATE TABLE IF NOT EXISTS disabled_procedure_names ("
                        "name TEXT PRIMARY KEY COLLATE BINARY CHECK(length(name) BETWEEN 1 AND 80),"
                        "updated_at TEXT NOT NULL)"
                    )
                if previous_schema_version < 79:
                    scan_columns = {
                        str(row["name"])
                        for row in connection.execute(
                            "PRAGMA table_info(procedure_search_root_scans)"
                        )
                    }
                    if scan_columns and "source_fingerprints_json" not in scan_columns:
                        connection.execute(
                            "ALTER TABLE procedure_search_root_scans ADD COLUMN "
                            "source_fingerprints_json TEXT NOT NULL DEFAULT '{}'"
                        )
                if previous_schema_version < 80:
                    connection.execute(
                        "CREATE TABLE IF NOT EXISTS trusted_project_skill_roots ("
                        "id TEXT PRIMARY KEY,workspace_root TEXT NOT NULL UNIQUE,created_at TEXT NOT NULL)"
                    )
                    connection.execute(
                        "CREATE TABLE IF NOT EXISTS trusted_project_skill_scan_roots ("
                        "root_id TEXT PRIMARY KEY REFERENCES procedure_search_roots(id) ON DELETE CASCADE,"
                        "project_id TEXT NOT NULL REFERENCES trusted_project_skill_roots(id) ON DELETE CASCADE,"
                        "source_subpath TEXT NOT NULL CHECK(source_subpath IN "
                        "('.hermes/skills','.agents/skills')),UNIQUE(project_id,source_subpath))"
                    )
                if previous_schema_version < 81:
                    connection.execute(
                        "CREATE TABLE IF NOT EXISTS skill_version_provenance ("
                        "skill_id TEXT NOT NULL,version INTEGER NOT NULL,package_name TEXT NOT NULL,"
                        "snapshot_sha256 TEXT NOT NULL CHECK(length(snapshot_sha256)=64),"
                        "actor TEXT NOT NULL CHECK(actor IN ('local-user','model','legacy')),"
                        "operation TEXT NOT NULL CHECK(operation IN ('create','import','revise','model_draft',"
                        "'model_revision','model_resource_revision','model_resource_removal','legacy')),"
                        "parent_version INTEGER,parent_sha256 TEXT,source_json TEXT NOT NULL,created_at TEXT NOT NULL,"
                        "PRIMARY KEY(skill_id,version),"
                        "FOREIGN KEY(skill_id,version) REFERENCES skill_versions(skill_id,version) ON DELETE CASCADE,"
                        "CHECK((parent_version IS NULL AND parent_sha256 IS NULL) OR "
                        "(parent_version IS NOT NULL AND parent_sha256 IS NOT NULL AND length(parent_sha256)=64)),"
                        "CHECK(length(source_json)<=32768))"
                    )
                    prior_digests: dict[tuple[str, int], str] = {}
                    version_rows = connection.execute(
                        "SELECT v.skill_id,v.version,v.content,v.required_tools,v.required_permissions,"
                        "v.evaluation_evidence,v.created_at,s.name FROM skill_versions v "
                        "JOIN skills s ON s.id=v.skill_id ORDER BY v.skill_id,v.version"
                    ).fetchall()
                    for version_row in version_rows:
                        skill_id = str(version_row["skill_id"])
                        version = int(version_row["version"])
                        evidence: Any = json.loads(str(version_row["evaluation_evidence"]))
                        if not isinstance(evidence, dict):
                            raise TypeError("Cannot migrate invalid procedure version metadata.")
                        evidence = cast(dict[str, Any], evidence)
                        assets = connection.execute(
                            "SELECT relative_path,media_type,sha256,content FROM skill_version_assets "
                            "WHERE skill_id=? AND version=? ORDER BY relative_path",
                            (skill_id, version),
                        ).fetchall()
                        asset_manifest: list[dict[str, str]] = []
                        for asset in assets:
                            raw = bytes(asset["content"])
                            digest = hashlib.sha256(raw).hexdigest()
                            if digest != str(asset["sha256"]):
                                connection.execute(
                                    "UPDATE skill_version_assets SET sha256=? WHERE skill_id=? AND version=? "
                                    "AND relative_path=?",
                                    (digest, skill_id, version, str(asset["relative_path"])),
                                )
                            asset_manifest.append(
                                {
                                    "path": str(asset["relative_path"]),
                                    "media_type": str(asset["media_type"]),
                                    "sha256": digest,
                                }
                            )
                        manifest = package_snapshot_manifest(
                            name=str(version_row["name"]),
                            content=str(version_row["content"]),
                            required_tools=json.loads(str(version_row["required_tools"])),
                            required_permissions=json.loads(
                                str(version_row["required_permissions"])
                            ),
                            description=str(evidence.get("description") or ""),
                            category=str(evidence.get("category") or ""),
                            assets=asset_manifest,
                        )
                        digest = package_snapshot_digest(manifest)
                        parent_version = (
                            version - 1 if (skill_id, version - 1) in prior_digests else None
                        )
                        parent_digest = prior_digests.get((skill_id, version - 1))
                        source_value = evidence.get("source")
                        source: dict[str, str] = {}
                        if isinstance(source_value, dict):
                            for key, value in cast(dict[Any, Any], source_value).items():
                                if isinstance(value, str):
                                    source[str(key)] = value
                        source_json = json.dumps(
                            source, sort_keys=True, ensure_ascii=True, separators=(",", ":")
                        )
                        if len(source_json.encode("ascii")) > 16 * 1024:
                            source_json = "{}"
                        connection.execute(
                            "INSERT OR IGNORE INTO skill_version_provenance "
                            "(skill_id,version,package_name,snapshot_sha256,actor,operation,parent_version,"
                            "parent_sha256,source_json,created_at) VALUES(?,?,?,?,?,?,?,?,?,?)",
                            (
                                skill_id,
                                version,
                                str(version_row["name"]),
                                digest,
                                "legacy",
                                "legacy",
                                parent_version,
                                parent_digest,
                                source_json,
                                str(version_row["created_at"]),
                            ),
                        )
                        prior_digests[(skill_id, version)] = digest
                    connection.execute(
                        "CREATE TRIGGER IF NOT EXISTS skill_version_provenance_immutable_update "
                        "BEFORE UPDATE ON skill_version_provenance BEGIN "
                        "SELECT RAISE(ABORT,'procedure version provenance is immutable'); END"
                    )
            connection.execute(f"PRAGMA user_version={DATABASE_SCHEMA_VERSION}")

    @contextmanager
    def _connection(self) -> Generator[sqlite3.Connection]:
        connection = sqlite3.connect(self.path, timeout=10.0)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys=ON")
        # SQLite's synchronous setting is connection-local. Keep every worker,
        # API, and recovery connection on the durable WAL commit boundary.
        connection.execute("PRAGMA synchronous=FULL")
        try:
            with connection:
                yield connection
        finally:
            connection.close()

    @contextmanager
    def connection(self) -> Generator[sqlite3.Connection]:
        """Share the database transaction boundary with cohesive storage modules."""
        ambient_connection = self._ambient_connection.get()
        if ambient_connection is not None:
            yield ambient_connection
            return
        with self._connection() as connection:
            yield connection

    @contextmanager
    def atomic_connection(self) -> Generator[sqlite3.Connection]:
        """Share one immediate transaction across nested storage operations."""
        ambient_connection = self._ambient_connection.get()
        if ambient_connection is not None:
            yield ambient_connection
            return
        with self._connection() as connection:
            connection.execute("BEGIN IMMEDIATE")
            token: Token[sqlite3.Connection | None] = self._ambient_connection.set(connection)
            try:
                yield connection
            finally:
                self._ambient_connection.reset(token)

    def backup(self) -> Path:
        """Create an integrity-checked consistent snapshot using SQLite's online backup API."""
        directory = self.path.parent / "backups"
        directory.mkdir(exist_ok=True)
        destination = directory / f"{uuid.uuid4()}.sqlite3"
        temporary = destination.with_suffix(".partial")
        target = sqlite3.connect(temporary)
        try:
            with self._connection() as source:
                source.backup(target)
            if target.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
                raise RuntimeError("Backup integrity verification failed.")
            if target.execute("PRAGMA foreign_key_check").fetchone() is not None:
                raise RuntimeError("Backup contains invalid foreign-key references.")
        except BaseException:
            target.close()
            temporary.unlink(missing_ok=True)
            raise
        else:
            target.close()
            temporary.replace(destination)
        return destination

    @staticmethod
    def record_event(
        connection: sqlite3.Connection, run_id: str, kind: str, payload: dict[str, Any]
    ) -> None:
        if kind in {"model.message", "task.model.message"} and isinstance(
            payload.get("message"), dict
        ):
            payload = {**payload, "message": public_assistant_message(payload["message"])}
        sequence = connection.execute(
            "SELECT COALESCE(MAX(sequence), 0) + 1 FROM run_events WHERE run_id = ?", (run_id,)
        ).fetchone()[0]
        connection.execute(
            "INSERT INTO run_events VALUES (?, ?, ?, ?, ?)",
            (run_id, sequence, kind, json.dumps(payload), utc_now()),
        )

    @staticmethod
    def _record_api_function_transcript(
        connection: sqlite3.Connection,
        run_id: str,
        transcript_events: list[dict[str, Any]],
    ) -> None:
        if len(transcript_events) > 64:
            raise ValueError("Caller function transcript exceeds 64 durable events.")
        for event in transcript_events:
            kind = event.get("event_type")
            call_id = event.get("call_id")
            if (
                kind not in {"api.function_call.received", "api.function_result.received"}
                or not isinstance(call_id, str)
                or not call_id
            ):
                raise ValueError("Caller function transcript contains an invalid event.")
            RunStore.record_event(connection, run_id, str(kind), event)

    def create_run(
        self,
        *,
        objective: str,
        acceptance_criteria: list[str],
        workspace: str | None,
        mode: str,
        model: str | None,
        max_iterations: int = 8,
        max_seconds: int = 900,
        max_total_tokens: int | None = None,
        max_output_tokens: int | None = None,
        top_k: int | None = None,
        seed: int | None = None,
        logit_bias: dict[str, int | float] | None = None,
        temperature: float | None = None,
        top_p: float | None = None,
        presence_penalty: float | None = None,
        frequency_penalty: float | None = None,
        stop_sequences: list[str] | None = None,
        response_format: dict[str, Any] | None = None,
        api_text_only: bool = False,
        api_stream: bool = False,
        api_function_tools: list[dict[str, Any]] | None = None,
        api_function_transcript: list[dict[str, Any]] | None = None,
        pre_inference_token_reservations: bool = False,
        file_checks: list[dict[str, Any]] | None = None,
        procedure_trial: dict[str, Any] | None = None,
        specialist_credential_grants: list[dict[str, Any]] | None = None,
        procedure_python_environment_digest: str | None = None,
        procedure_npm_environment_digest: str | None = None,
        command_grant: dict[str, Any] | None = None,
        approved_web_hosts: list[str] | None = None,
        approved_web_search: bool = False,
        approved_browser: bool = False,
        approved_browser_submission: bool = False,
        approved_browser_download: bool = False,
        approved_browser_interaction: bool = False,
        approved_mcp_tools: list[str] | None = None,
        approved_mcp_sampling_servers: list[str] | None = None,
        allow_procedure_drafting: bool = False,
        allow_procedure_revision: bool = False,
        allow_procedure_resource_revision: bool = False,
        allow_procedure_resource_removal: bool = False,
        memory_scope: str | None = "local-user",
        owner_interaction_available: bool = False,
        owner_session_id: str | None = None,
        image_bytes: bytes | None = None,
        image_media_type: str | None = None,
        image_source_bytes: bytes | None = None,
        image_source_media_type: str | None = None,
        image_filename: str | None = None,
        document_bytes: bytes | None = None,
        document_media_type: str | None = None,
        document_text: str | None = None,
        document_filename: str | None = None,
        document_page_images: list[tuple[int, bytes]] | None = None,
        document_ocr_usage: list[tuple[str, dict[str, int]]] | None = None,
        client_request_id: str | None = None,
        request_digest: str | None = None,
        idempotency_replayed: list[bool] | None = None,
        hermes_session_id: str | None = None,
        hermes_session_input: str | None = None,
        hermes_session_history: list[dict[str, Any]] | None = None,
    ) -> dict[str, Any]:
        if approved_browser_submission and (not approved_browser or not approved_web_hosts):
            raise ValueError(
                "Browser form submission requires browser access and an approved host list."
            )
        if approved_browser_download and (not approved_browser or not approved_web_hosts):
            raise ValueError("Browser downloads require browser access and an approved host list.")
        if approved_browser_interaction and (not approved_browser or not approved_web_hosts):
            raise ValueError(
                "Browser interactions require browser access and an approved host list."
            )
        if (
            procedure_python_environment_digest is not None
            and re.fullmatch(r"[a-f0-9]{64}", procedure_python_environment_digest) is None
        ):
            raise ValueError("Procedure Python environment identity is invalid.")
        if (
            procedure_npm_environment_digest is not None
            and re.fullmatch(r"[a-f0-9]{64}", procedure_npm_environment_digest) is None
        ):
            raise ValueError("Procedure npm environment identity is invalid.")
        if (client_request_id is None) != (request_digest is None):
            raise ValueError(
                "Idempotent run requests require both a request ID and payload digest."
            )
        if owner_session_id is not None and (
            not owner_interaction_available
            or re.fullmatch(r"[A-Za-z0-9._-]{1,64}", owner_session_id) is None
        ):
            raise ValueError("An owner session requires a valid interactive desktop run.")
        if (hermes_session_id is None) != (hermes_session_input is None):
            raise ValueError("Hermes session runs require both session identity and user input.")
        if hermes_session_id is not None and (
            re.fullmatch(r"[A-Za-z0-9._-]{1,64}", hermes_session_id) is None
            or not hermes_session_input
            or not hermes_session_input.strip()
            or len(hermes_session_input.encode("utf-8")) > 8192
        ):
            raise ValueError("Hermes session identity or input is invalid.")
        if hermes_session_id is None and hermes_session_history is not None:
            raise ValueError("Hermes session history requires a session identity.")
        if hermes_session_history is not None:
            history_bytes = json.dumps(
                hermes_session_history, ensure_ascii=False, separators=(",", ":")
            ).encode("utf-8")
            if len(history_bytes) > 8192 or len(hermes_session_history) > 48:
                raise ValueError("Hermes session history exceeds its bounded context limit.")
        document_ocr_usage = document_ocr_usage or []
        if document_ocr_usage and (model is None or not document_page_images):
            raise ValueError(
                "Measured scanned PDF OCR requires a selected model and page artifacts."
            )
        for inference_id, usage in document_ocr_usage:
            if (
                re.fullmatch(
                    r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}",
                    inference_id,
                )
                is None
                or set(usage) != {"prompt_tokens", "completion_tokens", "total_tokens"}
                or any(type(value) is not int or value < 0 for value in usage.values())
                or usage["total_tokens"] != usage["prompt_tokens"] + usage["completion_tokens"]
            ):
                raise ValueError("Scanned PDF OCR usage is invalid.")
        if client_request_id is not None:
            if re.fullmatch(r"[A-Za-z0-9._:-]{1,128}", client_request_id) is None:
                raise ValueError("Client request ID must contain 1–128 safe characters.")
            if re.fullmatch(r"[0-9a-f]{64}", request_digest or "") is None:
                raise ValueError("Client request payload digest must be a SHA-256 hex value.")
            with self._connection() as connection:
                existing = connection.execute(
                    "SELECT payload_digest,run_id FROM idempotent_run_requests WHERE request_id=?",
                    (client_request_id,),
                ).fetchone()
            if existing is not None:
                if existing["payload_digest"] != request_digest:
                    raise ValueError(
                        "Client request ID was already used for a different run payload."
                    )
                record = self.get_run(existing["run_id"])
                if record is None:
                    raise RuntimeError("Idempotent run request points to a missing run.")
                if idempotency_replayed is not None:
                    idempotency_replayed[:] = [True]
                return record
        if (image_bytes is None) != (image_media_type is None):
            raise ValueError("Image bytes and media type must be supplied together.")
        if image_media_type not in {None, "image/png", "image/jpeg"}:
            raise ValueError("Run images must be PNG or JPEG.")
        if image_bytes is not None and (not image_bytes or len(image_bytes) > 3 * 1024 * 1024):
            raise ValueError("Run images must be between 1 byte and 3 MiB.")
        if (image_source_bytes is None) != (image_source_media_type is None):
            raise ValueError("Original image bytes and media type must be supplied together.")
        if image_source_media_type not in {None, "image/gif", "image/webp"}:
            raise ValueError("Original normalized image sources must be GIF or WebP.")
        if image_source_bytes is not None and (
            not image_source_bytes or len(image_source_bytes) > 3 * 1024 * 1024
        ):
            raise ValueError("Original image sources must be between 1 byte and 3 MiB.")
        if image_source_bytes is not None and image_bytes is None:
            raise ValueError("An original image source requires its normalized model image.")
        if image_filename is not None and image_bytes is None and image_source_bytes is None:
            raise ValueError("An image filename requires an attached image.")
        document_values = (document_bytes, document_media_type, document_text)
        document_page_images = document_page_images or []
        if any(value is not None for value in document_values) and not all(
            value is not None for value in document_values
        ):
            raise ValueError(
                "Document bytes, media type and extracted text must be supplied together."
            )
        if document_bytes is not None:
            if image_bytes is not None:
                raise ValueError("A run can attach one image or one document, not both.")
            if document_media_type not in {
                "application/pdf",
                "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                "text/plain",
                "text/markdown",
                "text/csv",
                "audio/wav",
                "audio/ogg",
                "audio/mpeg",
            }:
                raise ValueError("Unsupported document media type.")
            if not document_bytes or len(document_bytes) > 4 * 1024 * 1024:
                raise ValueError("Documents must be between 1 byte and 4 MiB.")
            if not document_text or len(document_text) > 49_000:
                raise ValueError("Extracted document text is empty or exceeds its storage limit.")
            if document_media_type == "audio/wav" and not document_bytes.startswith(b"RIFF"):
                raise ValueError("Attached WAV audio is invalid.")
        elif document_filename is not None:
            raise ValueError("A document filename requires an attached document.")
        elif document_page_images:
            raise ValueError("Scanned page images require an attached document.")
        if document_page_images and document_media_type != "application/pdf":
            raise ValueError("Scanned page images are supported only for PDFs.")
        if (
            len(document_page_images) > 4
            or any(
                type(page_number) is not int
                or page_number < 1
                or page_number > 50
                or not data
                or len(data) > 2 * 1024 * 1024
                or not data.startswith(b"\x89PNG\r\n\x1a\n")
                for page_number, data in document_page_images
            )
            or sum(len(data) for _, data in document_page_images) > 6 * 1024 * 1024
        ):
            raise ValueError("Scanned page image input exceeds its bounded limits.")
        page_numbers = [page_number for page_number, _ in document_page_images]
        if page_numbers != sorted(set(page_numbers)):
            raise ValueError("Scanned PDF page numbers must be unique and ordered.")
        if max_total_tokens is not None and (
            type(max_total_tokens) is not int or not 1 <= max_total_tokens <= 100_000_000
        ):
            raise ValueError("Token threshold must be an integer from 1 to 100000000.")
        if max_output_tokens is not None and (
            type(max_output_tokens) is not int or not 1 <= max_output_tokens <= 1_000_000
        ):
            raise ValueError("Output token limit must be an integer from 1 to 1000000.")
        if top_k is not None and (type(top_k) is not int or not 1 <= top_k <= 1_000_000):
            raise ValueError("top_k must be an integer from 1 to 1000000.")
        if seed is not None and (type(seed) is not int or not -(2**63) <= seed <= 2**63 - 1):
            raise ValueError("seed must be a signed 64-bit integer.")
        if logit_bias is not None:
            if type(logit_bias) is not dict or len(logit_bias) > 256:
                raise ValueError("logit_bias must contain at most 256 token IDs.")
            for token, bias in logit_bias.items():
                if (
                    type(token) is not str
                    or not token.isascii()
                    or not token.isdecimal()
                    or len(token) > 19
                    or (len(token) > 1 and token.startswith("0"))
                    or int(token) > 2**63 - 1
                ):
                    raise ValueError(
                        "logit_bias keys must be decimal token IDs in signed 64-bit range."
                    )
                if (
                    type(bias) not in {int, float}
                    or (type(bias) is float and not math.isfinite(bias))
                    or not -100 <= bias <= 100
                ):
                    raise ValueError("logit_bias values must be finite numbers from -100 to 100.")
        if temperature is not None and (
            type(temperature) not in {float, int} or not 0 <= temperature <= 2
        ):
            raise ValueError("Temperature must be a finite number from 0 to 2.")
        if temperature is not None:
            temperature = float(temperature)
        if top_p is not None and (type(top_p) not in {float, int} or not 0 <= top_p <= 1):
            raise ValueError("top_p must be a finite number from 0 to 1.")
        if top_p is not None:
            top_p = float(top_p)
        for name, penalty in (
            ("presence_penalty", presence_penalty),
            ("frequency_penalty", frequency_penalty),
        ):
            if penalty is not None and (
                type(penalty) not in {float, int} or not -2 <= penalty <= 2
            ):
                raise ValueError(f"{name} must be a finite number from -2 to 2.")
        if presence_penalty is not None:
            presence_penalty = float(presence_penalty)
        if frequency_penalty is not None:
            frequency_penalty = float(frequency_penalty)
        if stop_sequences is not None and (
            not 1 <= len(stop_sequences) <= 4
            or any(
                type(value) is not str or not value or len(value) > 256 for value in stop_sequences
            )
        ):
            raise ValueError(
                "Stop sequences must contain 1–4 non-empty strings of at most 256 characters."
            )
        if response_format is not None:
            from xaa.channels.api_server import ChatResponseFormat

            if model is None:
                raise ValueError("Structured output requires a selected model.")
            response_format = ChatResponseFormat.model_validate(response_format).model_dump(
                mode="json", exclude_none=True
            )
        if type(pre_inference_token_reservations) is not bool:
            raise ValueError("Pre-inference token reservation setting must be a boolean.")
        if memory_scope is not None and (not memory_scope.strip() or len(memory_scope) > 256):
            raise ValueError(
                "Memory scope must be absent or a non-empty identifier up to 256 characters."
            )
        if pre_inference_token_reservations and max_total_tokens is None:
            raise ValueError("Pre-inference token reservations require a total token threshold.")
        if approved_web_hosts:
            from xaa.runtime.web_fetch import normalize_approved_hosts

            approved_web_hosts = normalize_approved_hosts(approved_web_hosts)
        approved_mcp_tools = sorted(set(approved_mcp_tools or []))
        if len(approved_mcp_tools) > 50 or any(
            re.fullmatch(r"mcp_[a-f0-9]{32}_[A-Za-z0-9_-]{1,24}", name) is None
            for name in approved_mcp_tools
        ):
            raise ValueError("Approve up to 50 valid MCP tool names per run.")
        approved_mcp_sampling_servers = sorted(set(approved_mcp_sampling_servers or []))
        if len(approved_mcp_sampling_servers) > 50 or any(
            re.fullmatch(r"[a-f0-9]{32}", server_id) is None
            for server_id in approved_mcp_sampling_servers
        ):
            raise ValueError("Approve up to 50 valid MCP server IDs for sampling per run.")
        granted_command: dict[str, Any] | None = None
        if command_grant is not None:
            from xaa.runtime.command_contracts import CommandGrant, command_workspace

            grant = CommandGrant.model_validate(command_grant)
            selected = command_workspace(workspace, self.path, mode)
            granted_command = {
                "grant": grant.model_dump(),
                "workspace": str(selected),
                "actor": "local_user",
            }
        run_id = str(uuid.uuid4())
        now = utc_now()
        staged_artifacts: list[tuple[str, str, str, bytes, str, str | None]] = []

        def stage_artifact(
            data: bytes,
            media_type: str,
            provenance: str,
            *,
            display_filename: str | None = None,
        ) -> str:
            extension = {
                "image/png": "png",
                "image/jpeg": "jpg",
                "image/gif": "gif",
                "image/webp": "webp",
                "application/pdf": "pdf",
                "application/vnd.openxmlformats-officedocument.wordprocessingml.document": "docx",
                "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet": "xlsx",
                "text/plain": "txt",
                "text/markdown": "md",
                "text/csv": "csv",
                "audio/wav": "wav",
                "audio/ogg": "ogg",
                "audio/mpeg": "mp3",
            }[media_type]
            filename = f"{uuid.uuid4().hex}.{extension}"
            artifact_directory = self.path.parent / "artifacts"
            artifact_directory.mkdir(parents=True, exist_ok=True)
            with (artifact_directory / filename).open("xb") as artifact_file:
                artifact_file.write(data)
            artifact_id = str(uuid.uuid4())
            staged_artifacts.append(
                (
                    artifact_id,
                    filename,
                    media_type,
                    data,
                    provenance,
                    safe_upload_filename(display_filename, media_type)
                    if display_filename is not None
                    else None,
                )
            )
            return artifact_id

        if image_bytes is not None and image_media_type is not None:
            stage_artifact(
                image_bytes,
                image_media_type,
                "user.input_image",
                display_filename=image_filename if image_source_bytes is None else None,
            )
        if image_source_bytes is not None and image_source_media_type is not None:
            stage_artifact(
                image_source_bytes,
                image_source_media_type,
                "user.input_image_original",
                display_filename=image_filename,
            )
        if (
            document_bytes is not None
            and document_media_type is not None
            and document_text is not None
        ):
            stage_artifact(
                document_bytes,
                document_media_type,
                "user.input_document",
                display_filename=document_filename,
            )
            stage_artifact(document_text.encode("utf-8"), "text/plain", "user.input_document_text")
            for page_number, image in document_page_images:
                stage_artifact(image, "image/png", f"user.input_document_page:{page_number}")
        with self._connection() as connection:
            connection.execute("BEGIN IMMEDIATE")
            trial_snapshot = None
            selected_trial = None
            if procedure_trial is not None:
                from xaa.storage.skills import SkillTrial, resolve_trial

                selected_trial = SkillTrial.model_validate(procedure_trial)
                trial_snapshot = resolve_trial(
                    connection,
                    selected_trial,
                    mode=mode,
                    workspace=workspace,
                )
                assets = cast(list[dict[str, Any]], trial_snapshot.get("assets", []))
                has_python_resource = any(
                    str(asset.get("path", "")).casefold().endswith(".py") for asset in assets
                )
                if granted_command is not None and has_python_resource:
                    command_profile = granted_command["grant"]
                    if command_profile["backend"] == "wsl-bubblewrap-v1":
                        environments = connection.execute(
                            "SELECT environment.environment_digest,environment.distribution,"
                            "environment.tree_sha256 FROM skill_python_dependency_locks AS lock "
                            "JOIN skill_python_dependency_environments AS environment "
                            "ON environment.skill_id=lock.skill_id "
                            "AND environment.skill_version=lock.skill_version "
                            "AND environment.environment_digest=lock.environment_digest "
                            "WHERE lock.skill_id=? AND lock.skill_version=? "
                            "AND lock.decision='approved' AND environment.distribution=? "
                            "ORDER BY environment.environment_digest",
                            (
                                selected_trial.skill_id,
                                selected_trial.version,
                                command_profile["distribution"],
                            ),
                        ).fetchall()
                        selected_environment = None
                        if procedure_python_environment_digest is not None:
                            matches = [
                                environment
                                for environment in environments
                                if environment["environment_digest"]
                                == procedure_python_environment_digest
                            ]
                            if len(matches) != 1:
                                raise ValueError(
                                    "Choose an approved installed Python environment for the selected procedure and WSL distribution."
                                )
                            selected_environment = matches[0]
                        elif len(environments) == 1:
                            selected_environment = environments[0]
                        elif len(environments) > 1:
                            raise ValueError(
                                "Choose an approved installed Python environment for the selected procedure and WSL distribution."
                            )
                        if selected_environment is not None:
                            environment = selected_environment
                            trial_snapshot["python_environment"] = {
                                "environment_digest": environment["environment_digest"],
                                "distribution": environment["distribution"],
                                "tree_sha256": environment["tree_sha256"],
                            }
                has_node_resource = any(
                    str(asset.get("path", "")).casefold().endswith((".js", ".mjs", ".cjs"))
                    for asset in assets
                )
                if granted_command is not None and has_node_resource:
                    command_profile = granted_command["grant"]
                    if command_profile["backend"] == "wsl-bubblewrap-v1":
                        environments = connection.execute(
                            "SELECT environment.environment_digest,environment.distribution,"
                            "environment.tree_sha256,environment.node_version,environment.npm_version "
                            "FROM skill_npm_dependency_locks AS lock "
                            "JOIN skill_npm_dependency_environments AS environment "
                            "ON environment.skill_id=lock.skill_id "
                            "AND environment.skill_version=lock.skill_version "
                            "AND environment.environment_digest=lock.environment_digest "
                            "WHERE lock.skill_id=? AND lock.skill_version=? "
                            "AND lock.decision='approved' AND environment.distribution=? "
                            "ORDER BY environment.environment_digest",
                            (
                                selected_trial.skill_id,
                                selected_trial.version,
                                command_profile["distribution"],
                            ),
                        ).fetchall()
                        selected_environment = None
                        if procedure_npm_environment_digest is not None:
                            matches = [
                                environment
                                for environment in environments
                                if environment["environment_digest"]
                                == procedure_npm_environment_digest
                            ]
                            if len(matches) != 1:
                                raise ValueError(
                                    "Choose an approved installed npm environment for the selected procedure and WSL distribution."
                                )
                            selected_environment = matches[0]
                        elif len(environments) == 1:
                            selected_environment = environments[0]
                        elif len(environments) > 1:
                            raise ValueError(
                                "Choose an approved installed npm environment for the selected procedure and WSL distribution."
                            )
                        if selected_environment is not None:
                            environment = selected_environment
                            trial_snapshot["npm_environment"] = {
                                "environment_digest": environment["environment_digest"],
                                "distribution": environment["distribution"],
                                "tree_sha256": environment["tree_sha256"],
                                "node_version": environment["node_version"],
                                "npm_version": environment["npm_version"],
                            }
            if procedure_python_environment_digest is not None and (
                trial_snapshot is None or "python_environment" not in trial_snapshot
            ):
                raise ValueError(
                    "A Python environment can only be selected for an authorized Python procedure run in WSL."
                )
            if procedure_npm_environment_digest is not None and (
                trial_snapshot is None or "npm_environment" not in trial_snapshot
            ):
                raise ValueError(
                    "An npm environment can only be selected for an authorized Node procedure run in WSL."
                )
            if (
                allow_procedure_revision
                or allow_procedure_resource_revision
                or allow_procedure_resource_removal
            ):
                if selected_trial is None:
                    raise ValueError("Model procedure edits require a selected procedure version.")
                if selected_trial.version >= 128:
                    raise ValueError(
                        "A procedure at its version limit cannot be edited by a model."
                    )
                latest = connection.execute(
                    "SELECT MAX(version) FROM skill_versions WHERE skill_id=?",
                    (selected_trial.skill_id,),
                ).fetchone()[0]
                if latest != selected_trial.version:
                    raise ValueError("Model procedure edit requires the selected latest version.")
            if hermes_session_id is not None:
                session = connection.execute(
                    "SELECT end_reason FROM sessions WHERE id=? AND channel='cli' "
                    "AND account_id='local-user'",
                    (hermes_session_id,),
                ).fetchone()
                if session is not None and session["end_reason"] == "branched":
                    raise ValueError("This Hermes session has ended because it was branched.")
                active_session_run = connection.execute(
                    "SELECT 1 FROM runs AS r JOIN run_events AS e ON e.run_id=r.id "
                    "WHERE e.event_type='run.queued' "
                    "AND json_extract(e.payload,'$.hermes_session_id')=? "
                    "AND r.state NOT IN ('completed','failed','cancelled','blocked','paused') LIMIT 1",
                    (hermes_session_id,),
                ).fetchone()
                if active_session_run is not None:
                    raise ValueError("This Hermes session already has an active run.")
            if owner_session_id is not None:
                owner_session = connection.execute(
                    "SELECT 1 FROM sessions AS s JOIN cli_chat_config AS c ON c.session_id=s.id "
                    "WHERE s.id=? AND s.channel='cli' AND s.account_id='local-user'",
                    (owner_session_id,),
                ).fetchone()
                if owner_session is None:
                    raise ValueError("Owner session must be a saved local conversation.")
            connection.execute(
                "INSERT INTO runs VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 0, NULL, NULL)",
                (
                    run_id,
                    objective,
                    json.dumps(acceptance_criteria),
                    workspace,
                    mode,
                    model,
                    RunState.QUEUED.value,
                    now,
                    now,
                ),
            )
            if client_request_id is not None and request_digest is not None:
                connection.execute(
                    "INSERT INTO idempotent_run_requests(request_id,payload_digest,run_id) VALUES (?,?,?)",
                    (client_request_id, request_digest, run_id),
                )
            self.record_event(
                connection,
                run_id,
                "run.queued",
                {
                    "state": RunState.QUEUED.value,
                    "max_total_tokens": max_total_tokens,
                    "max_output_tokens": max_output_tokens,
                    "top_k": top_k,
                    "seed": seed,
                    "logit_bias": logit_bias,
                    "temperature": temperature,
                    "top_p": top_p,
                    "presence_penalty": presence_penalty,
                    "frequency_penalty": frequency_penalty,
                    "stop_sequences": stop_sequences,
                    "response_format": response_format,
                    "api_text_only": api_text_only,
                    "api_stream": api_stream,
                    "api_function_tools": api_function_tools,
                    "pre_inference_token_reservations": pre_inference_token_reservations,
                    "memory_scope": memory_scope,
                    "owner_interaction_available": owner_interaction_available,
                    **({"owner_session_id": owner_session_id} if owner_session_id else {}),
                    **(
                        {
                            "hermes_session_id": hermes_session_id,
                            "hermes_session_input": hermes_session_input,
                            **(
                                {"hermes_session_history": hermes_session_history}
                                if hermes_session_history is not None
                                else {}
                            ),
                        }
                        if hermes_session_id is not None
                        else {}
                    ),
                },
            )
            if api_function_transcript:
                self._record_api_function_transcript(connection, run_id, api_function_transcript)
            for inference_id, usage in document_ocr_usage:
                self.record_event(
                    connection,
                    run_id,
                    "diagnostic.inference.started",
                    {
                        "inference_id": inference_id,
                        "model": model,
                        "max_output_tokens": 512,
                        "purpose": "scanned_pdf_ocr",
                    },
                )
                self.record_event(
                    connection,
                    run_id,
                    "diagnostic.inference.completed",
                    {
                        "inference_id": inference_id,
                        "model": model,
                        "usage": usage,
                        "purpose": "scanned_pdf_ocr",
                    },
                )
            for (
                artifact_id,
                filename,
                media_type,
                content,
                provenance,
                display_filename,
            ) in staged_artifacts:
                connection.execute(
                    "INSERT INTO artifacts (id,run_id,task_id,media_type,storage_key,size_bytes,sha256,provenance,created_at,original_filename) "
                    "VALUES (?, ?, NULL, ?, ?, ?, ?, ?, ?, ?)",
                    (
                        artifact_id,
                        run_id,
                        media_type,
                        filename,
                        len(content),
                        hashlib.sha256(content).hexdigest(),
                        provenance,
                        now,
                        display_filename,
                    ),
                )
            if image_bytes is not None and staged_artifacts:
                self.record_event(
                    connection,
                    run_id,
                    "run.image_attached",
                    {
                        "artifact_id": staged_artifacts[0][0],
                        "media_type": staged_artifacts[0][2],
                    },
                )
            if document_bytes is not None:
                self.record_event(
                    connection,
                    run_id,
                    "run.document_attached",
                    {
                        "artifact_id": staged_artifacts[0][0],
                        "extracted_text_artifact_id": staged_artifacts[1][0],
                        "media_type": staged_artifacts[0][2],
                    },
                )
            for artifact_id, _, media_type, _, provenance, _ in staged_artifacts:
                if provenance.startswith("user.input_document_page:"):
                    self.record_event(
                        connection,
                        run_id,
                        "run.document_page_attached",
                        {
                            "artifact_id": artifact_id,
                            "media_type": media_type,
                            "page": int(provenance.rsplit(":", 1)[1]),
                        },
                    )
            if trial_snapshot is not None:
                self.record_event(connection, run_id, "procedure.selected", trial_snapshot)
            if specialist_credential_grants:
                self.record_event(
                    connection,
                    run_id,
                    "specialist.procedure_credentials_granted",
                    {"grants": specialist_credential_grants},
                )
            if granted_command is not None:
                self.record_event(connection, run_id, "execution.granted", granted_command)
            if (
                approved_web_hosts
                or approved_web_search
                or approved_browser
                or approved_browser_submission
                or approved_browser_download
                or approved_browser_interaction
            ):
                self.record_event(
                    connection,
                    run_id,
                    "web.access_granted",
                    {
                        "hosts": approved_web_hosts,
                        "search": approved_web_search,
                        "browser": approved_browser,
                        "browser_submission": approved_browser_submission,
                        "browser_download": approved_browser_download,
                        "browser_interaction": approved_browser_interaction,
                        "actor": "local_user",
                    },
                )
            if approved_mcp_tools or approved_mcp_sampling_servers:
                self.record_event(
                    connection,
                    run_id,
                    "mcp.access_granted",
                    {
                        "tools": approved_mcp_tools,
                        "sampling_servers": approved_mcp_sampling_servers,
                        "actor": "local_user",
                    },
                )
            if allow_procedure_drafting:
                self.record_event(
                    connection,
                    run_id,
                    "procedure.drafting_granted",
                    {"actor": "local_user"},
                )
            if allow_procedure_revision and selected_trial is not None:
                self.record_event(
                    connection,
                    run_id,
                    "procedure.revision_granted",
                    {
                        "actor": "local_user",
                        "skill_id": selected_trial.skill_id,
                        "expected_version": selected_trial.version,
                    },
                )
            if allow_procedure_resource_revision and selected_trial is not None:
                self.record_event(
                    connection,
                    run_id,
                    "procedure.resource_revision_granted",
                    {
                        "actor": "local_user",
                        "skill_id": selected_trial.skill_id,
                        "expected_version": selected_trial.version,
                    },
                )
            if allow_procedure_resource_removal and selected_trial is not None:
                self.record_event(
                    connection,
                    run_id,
                    "procedure.resource_removal_granted",
                    {
                        "actor": "local_user",
                        "skill_id": selected_trial.skill_id,
                        "expected_version": selected_trial.version,
                    },
                )
            connection.execute(
                "INSERT INTO run_limits VALUES (?, ?, ?)", (run_id, max_iterations, max_seconds)
            )
            connection.execute(
                "INSERT INTO run_checks VALUES (?, ?)", (run_id, json.dumps(file_checks or []))
            )
        result = self.get_run(run_id)
        assert result is not None
        return result

    def image_data_url(self, run_id: str) -> str | None:
        with self._connection() as connection:
            row = connection.execute(
                "SELECT id, media_type, storage_key, size_bytes, sha256 FROM artifacts "
                "WHERE run_id=? AND provenance='user.input_image' ORDER BY created_at LIMIT 1",
                (run_id,),
            ).fetchone()
        if row is None:
            return None
        root = (self.path.parent / "artifacts").resolve(strict=True)
        target = (root / row["storage_key"]).resolve(strict=True)
        if not target.is_relative_to(root):
            raise PermissionError("Run image escaped managed artifact storage.")
        with target.open("rb") as source:
            if not opened_file_path(source).is_relative_to(root):
                raise PermissionError("Opened run image escaped managed artifact storage.")
            content = source.read(3 * 1024 * 1024 + 1)
        if (
            len(content) != row["size_bytes"]
            or hashlib.sha256(content).hexdigest() != row["sha256"]
        ):
            raise ValueError("Run image failed artifact integrity verification.")
        return f"data:{row['media_type']};base64," + base64.b64encode(content).decode("ascii")

    def insert_document_artifacts(
        self,
        connection: sqlite3.Connection,
        run_id: str,
        content: bytes,
        media_type: str,
        extracted_text: str,
        filename: str | None = None,
    ) -> tuple[str, str]:
        """Persist one validated document or WAV and its text inside a caller's transaction."""
        extensions = {
            "application/pdf": "pdf",
            "application/vnd.openxmlformats-officedocument.wordprocessingml.document": "docx",
            "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet": "xlsx",
            "text/plain": "txt",
            "text/markdown": "md",
            "text/csv": "csv",
            "audio/wav": "wav",
            "audio/ogg": "ogg",
            "audio/mpeg": "mp3",
        }
        if media_type not in extensions or not content or len(content) > 4 * 1024 * 1024:
            raise ValueError("Document attachment is outside the supported size or media limits.")
        if not extracted_text or len(extracted_text) > 49_000:
            raise ValueError("Extracted email document text is empty or exceeds its storage limit.")
        artifacts = self.path.parent / "artifacts"
        artifacts.mkdir(parents=True, exist_ok=True)
        now = utc_now()
        records = [
            (
                content,
                media_type,
                "user.input_document",
                safe_upload_filename(filename, media_type),
            ),
            (extracted_text.encode("utf-8"), "text/plain", "user.input_document_text", None),
        ]
        staged: list[tuple[str, str, bytes, str, str, str | None]] = []
        paths: list[Path] = []
        try:
            for data, artifact_type, provenance, display_name in records:
                extension = extensions.get(artifact_type, "txt")
                storage_key = f"{uuid.uuid4().hex}.{extension}"
                target = artifacts / storage_key
                with target.open("xb") as stream:
                    stream.write(data)
                paths.append(target)
                staged.append(
                    (
                        str(uuid.uuid4()),
                        storage_key,
                        data,
                        artifact_type,
                        provenance,
                        display_name,
                    )
                )
            for artifact_id, storage_key, data, artifact_type, provenance, display_name in staged:
                connection.execute(
                    "INSERT INTO artifacts (id,run_id,task_id,media_type,storage_key,size_bytes,sha256,provenance,created_at,original_filename) "
                    "VALUES (?, ?, NULL, ?, ?, ?, ?, ?, ?, ?)",
                    (
                        artifact_id,
                        run_id,
                        artifact_type,
                        storage_key,
                        len(data),
                        hashlib.sha256(data).hexdigest(),
                        provenance,
                        now,
                        display_name,
                    ),
                )
            self.record_event(
                connection,
                run_id,
                "run.document_attached",
                {
                    "artifact_id": staged[0][0],
                    "extracted_text_artifact_id": staged[1][0],
                    "media_type": media_type,
                },
            )
        except BaseException:
            for path in paths:
                path.unlink(missing_ok=True)
            raise
        return staged[0][0], staged[1][0]

    def insert_image_artifacts(
        self,
        connection: sqlite3.Connection,
        run_id: str,
        content: bytes,
        media_type: str,
        filename: str | None = None,
        *,
        original_content: bytes | None = None,
        original_media_type: str | None = None,
    ) -> str:
        """Persist one validated image input and, when normalized, its original source."""
        extensions = {
            "image/png": "png",
            "image/jpeg": "jpg",
            "image/gif": "gif",
            "image/webp": "webp",
        }
        if media_type not in extensions or not content or len(content) > 3 * 1024 * 1024:
            raise ValueError("Image attachment is outside the supported size or media limits.")
        if (original_content is None) != (original_media_type is None):
            raise ValueError("Original image content and media type must be supplied together.")
        if original_content is not None and (
            original_media_type not in extensions
            or not original_content
            or len(original_content) > 3 * 1024 * 1024
        ):
            raise ValueError("Original image attachment is outside the supported limits.")

        artifacts = self.path.parent / "artifacts"
        artifacts.mkdir(parents=True, exist_ok=True)
        now = utc_now()
        records = [
            (
                content,
                media_type,
                "user.input_image",
                filename if original_content is None else None,
            )
        ]
        if original_content is not None and original_media_type is not None:
            records.append(
                (original_content, original_media_type, "user.input_image_original", filename)
            )
        staged: list[tuple[str, str, bytes, str, str, str | None]] = []
        paths: list[Path] = []
        try:
            for data, artifact_type, provenance, display_name in records:
                storage_key = f"{uuid.uuid4().hex}.{extensions[artifact_type]}"
                target = artifacts / storage_key
                with target.open("xb") as stream:
                    stream.write(data)
                paths.append(target)
                staged.append(
                    (
                        str(uuid.uuid4()),
                        storage_key,
                        data,
                        artifact_type,
                        provenance,
                        safe_upload_filename(display_name, artifact_type)
                        if display_name is not None
                        else None,
                    )
                )
            for artifact_id, storage_key, data, artifact_type, provenance, display_name in staged:
                connection.execute(
                    "INSERT INTO artifacts (id,run_id,task_id,media_type,storage_key,size_bytes,sha256,provenance,created_at,original_filename) "
                    "VALUES (?, ?, NULL, ?, ?, ?, ?, ?, ?, ?)",
                    (
                        artifact_id,
                        run_id,
                        artifact_type,
                        storage_key,
                        len(data),
                        hashlib.sha256(data).hexdigest(),
                        provenance,
                        now,
                        display_name,
                    ),
                )
            self.record_event(
                connection,
                run_id,
                "run.image_attached",
                {"artifact_id": staged[0][0], "media_type": media_type},
            )
        except BaseException:
            for path in paths:
                path.unlink(missing_ok=True)
            raise
        return staged[0][0]

    def document_attachment(self, run_id: str) -> tuple[bytes, str, str | None] | None:
        """Read and integrity-check the single managed document input for a run."""
        with self._connection() as connection:
            row = connection.execute(
                "SELECT media_type, storage_key, size_bytes, sha256, original_filename "
                "FROM artifacts WHERE run_id=? AND provenance='user.input_document' "
                "ORDER BY created_at LIMIT 1",
                (run_id,),
            ).fetchone()
        if row is None:
            return None
        if row["size_bytes"] > 4 * 1024 * 1024:
            raise ValueError("Managed document exceeds the attachment read limit.")
        root = (self.path.parent / "artifacts").resolve(strict=True)
        target = (root / row["storage_key"]).resolve(strict=True)
        if not target.is_relative_to(root):
            raise PermissionError("Run document escaped managed artifact storage.")
        with target.open("rb") as source:
            if not opened_file_path(source).is_relative_to(root):
                raise PermissionError("Opened run document escaped managed artifact storage.")
            content = source.read(4 * 1024 * 1024 + 1)
        if (
            len(content) != row["size_bytes"]
            or hashlib.sha256(content).hexdigest() != row["sha256"]
        ):
            raise ValueError("Run document failed artifact integrity verification.")
        filename = row["original_filename"]
        return content, row["media_type"], filename if isinstance(filename, str) else None

    def assigned_image_data_urls(
        self, run_id: str, artifact_ids: list[str]
    ) -> list[dict[str, str]]:
        """Read and integrity-check explicitly assigned image artifacts for specialist context."""
        if not artifact_ids:
            return []
        if len(artifact_ids) > 8 or len(set(artifact_ids)) != len(artifact_ids):
            raise ValueError("Assigned image artifact IDs must be unique and bounded.")
        placeholders = ",".join("?" for _ in artifact_ids)
        with self._connection() as connection:
            rows = connection.execute(
                f"SELECT id, task_id, media_type, storage_key, size_bytes, sha256 FROM artifacts WHERE run_id=? AND id IN ({placeholders})",
                (run_id, *artifact_ids),
            ).fetchall()
        by_id = {row["id"]: row for row in rows}
        if set(by_id) != set(artifact_ids):
            raise ValueError("Assigned image artifact is no longer available in this run.")
        root = (self.path.parent / "artifacts").resolve(strict=True)
        result: list[dict[str, str]] = []
        total_bytes = 0
        total_normalized_bytes = 0
        for artifact_id in artifact_ids:
            row = by_id[artifact_id]
            if row["task_id"] is not None:
                raise PermissionError("Assigned image is no longer an unowned run artifact.")
            if row["media_type"] not in {
                "image/png",
                "image/jpeg",
                "image/gif",
                "image/webp",
            }:
                raise ValueError("Assigned artifact is not a supported image.")
            if row["size_bytes"] > 3 * 1024 * 1024:
                raise ValueError("Assigned image exceeds the 3 MiB specialist limit.")
            total_bytes += row["size_bytes"]
            if total_bytes > 6 * 1024 * 1024:
                raise ValueError("Assigned images exceed the 6 MiB combined specialist limit.")
            target = (root / row["storage_key"]).resolve(strict=True)
            if not target.is_relative_to(root):
                raise PermissionError("Assigned image escaped managed artifact storage.")
            with target.open("rb") as source:
                if not opened_file_path(source).is_relative_to(root):
                    raise PermissionError("Opened assigned image escaped managed artifact storage.")
                content = source.read(3 * 1024 * 1024 + 1)
            if (
                len(content) != row["size_bytes"]
                or hashlib.sha256(content).hexdigest() != row["sha256"]
            ):
                raise ValueError("Assigned image failed artifact integrity verification.")
            media_type = row["media_type"]
            if media_type in {"image/gif", "image/webp"}:
                from xaa.runtime.image_input import (
                    CONVERTIBLE_IMAGE_FORMATS,
                    convert_animated_image_to_png,
                )

                content = convert_animated_image_to_png(
                    content, CONVERTIBLE_IMAGE_FORMATS[media_type]
                )
                media_type = "image/png"
            total_normalized_bytes += len(content)
            if total_normalized_bytes > 6 * 1024 * 1024:
                raise ValueError("Normalized assigned images exceed the 6 MiB combined limit.")
            result.append(
                {
                    "artifact_id": artifact_id,
                    "data_url": f"data:{media_type};base64,"
                    + base64.b64encode(content).decode("ascii"),
                }
            )
        return result

    def document_text(self, run_id: str) -> str | None:
        with self._connection() as connection:
            row = connection.execute(
                "SELECT storage_key, size_bytes, sha256 FROM artifacts "
                "WHERE run_id=? AND provenance='user.input_document_text' ORDER BY created_at LIMIT 1",
                (run_id,),
            ).fetchone()
        if row is None:
            return None
        root = (self.path.parent / "artifacts").resolve(strict=True)
        target = (root / row["storage_key"]).resolve(strict=True)
        if not target.is_relative_to(root):
            raise PermissionError("Extracted document escaped managed artifact storage.")
        with target.open("rb") as source:
            if not opened_file_path(source).is_relative_to(root):
                raise PermissionError("Opened extracted document escaped managed storage.")
            content = source.read(200_000)
        if (
            len(content) != row["size_bytes"]
            or hashlib.sha256(content).hexdigest() != row["sha256"]
        ):
            raise ValueError("Extracted document failed artifact integrity verification.")
        try:
            return content.decode("utf-8", errors="strict")
        except UnicodeDecodeError:
            raise ValueError("Extracted document artifact is not valid UTF-8.") from None

    def document_page_images(self, run_id: str) -> list[tuple[int, str]]:
        """Return integrity-checked managed PNG previews for scanned PDF pages."""
        with self._connection() as connection:
            rows = connection.execute(
                "SELECT media_type, storage_key, size_bytes, sha256, provenance FROM artifacts "
                "WHERE run_id=? AND provenance LIKE 'user.input_document_page:%' "
                "ORDER BY CAST(substr(provenance, 26) AS INTEGER)",
                (run_id,),
            ).fetchall()
        if not rows:
            return []
        root = (self.path.parent / "artifacts").resolve(strict=True)
        result: list[tuple[int, str]] = []
        for row in rows:
            if row["media_type"] != "image/png":
                raise ValueError("Scanned page artifact has an unexpected media type.")
            try:
                page_number = int(str(row["provenance"]).rsplit(":", 1)[1])
            except (IndexError, ValueError):
                raise ValueError("Scanned page artifact has invalid provenance.") from None
            target = (root / row["storage_key"]).resolve(strict=True)
            if not target.is_relative_to(root):
                raise PermissionError("Scanned PDF page escaped managed artifact storage.")
            with target.open("rb") as source:
                if not opened_file_path(source).is_relative_to(root):
                    raise PermissionError("Opened scanned PDF page escaped managed storage.")
                content = source.read(2 * 1024 * 1024 + 1)
            if (
                len(content) != row["size_bytes"]
                or hashlib.sha256(content).hexdigest() != row["sha256"]
            ):
                raise ValueError("Scanned PDF page failed artifact integrity verification.")
            result.append(
                (page_number, "data:image/png;base64," + base64.b64encode(content).decode("ascii"))
            )
        return result

    def procedure_trial(self, run_id: str) -> dict[str, Any] | None:
        trials = self.procedure_trials(run_id)
        return trials[0] if trials else None

    def procedure_trials(self, run_id: str) -> list[dict[str, Any]]:
        with self.connection() as connection:
            rows = connection.execute(
                "SELECT payload FROM run_events WHERE run_id=? AND event_type='procedure.selected' ORDER BY sequence",
                (run_id,),
            ).fetchall()
        return [json.loads(row[0]) for row in rows]

    def get_run(self, run_id: str) -> dict[str, Any] | None:
        if self.task_scope is not None:
            with self._connection() as connection:
                self.require_lease(connection, run_id, self.task_scope.parent_token)
        with self._connection() as connection:
            row = connection.execute("SELECT * FROM runs WHERE id = ?", (run_id,)).fetchone()
        if row is None:
            return None
        record: dict[str, Any] = dict(row)
        with self._connection() as connection:
            queued = connection.execute(
                "SELECT payload FROM run_events WHERE run_id=? AND event_type='run.queued' "
                "ORDER BY sequence LIMIT 1",
                (run_id,),
            ).fetchone()
        owner_session_id = json.loads(queued[0]).get("owner_session_id") if queued else None
        record["owner_session_id"] = owner_session_id
        with self._connection() as connection:
            started = connection.execute(
                "SELECT created_at FROM run_events WHERE run_id=? AND event_type='run.state_changed' "
                "AND json_extract(payload,'$.to')='planning' ORDER BY sequence LIMIT 1",
                (run_id,),
            ).fetchone()
        record["started_at"] = started["created_at"] if started is not None else None
        with self._connection() as connection:
            grants = connection.execute(
                "SELECT payload FROM run_events WHERE run_id=? AND event_type='execution.granted'",
                (run_id,),
            ).fetchall()
        record["command_grant"] = json.loads(grants[0][0])["grant"] if len(grants) == 1 else None
        with self._connection() as connection:
            web_grants = connection.execute(
                "SELECT payload FROM run_events WHERE run_id=? AND event_type='web.access_granted'",
                (run_id,),
            ).fetchall()
        record["approved_web_hosts"] = (
            json.loads(web_grants[0][0])["hosts"] if len(web_grants) == 1 else []
        )
        record["approved_web_search"] = (
            bool(json.loads(web_grants[0][0]).get("search", False))
            if len(web_grants) == 1
            else False
        )
        with self._connection() as connection:
            permission_grants = connection.execute(
                "SELECT payload FROM run_events WHERE run_id=? AND event_type='run.permission_granted'",
                (run_id,),
            ).fetchall()
        run_scoped_web_search_grant = any(
            (grant := json.loads(row[0])).get("scope") == "web.search"
            and grant.get("actor") == "local_user"
            for row in permission_grants
        )
        persistent_web_search_grant = False
        session_web_search_grant = False
        if self.owner_interaction_available(run_id):
            with self._connection() as connection:
                persistent_web_search_grant = (
                    connection.execute(
                        "SELECT 1 FROM permission_grants WHERE scope='web.search' AND session_id IS NULL "
                        "AND revoked_at IS NULL LIMIT 1"
                    ).fetchone()
                    is not None
                )
                if owner_session_id is not None:
                    session_web_search_grant = (
                        connection.execute(
                            "SELECT 1 FROM permission_grants WHERE scope='web.search' "
                            "AND session_id=? AND revoked_at IS NULL LIMIT 1",
                            (owner_session_id,),
                        ).fetchone()
                        is not None
                    )
        record["approved_web_search_run_scoped"] = run_scoped_web_search_grant
        record["approved_web_search_persisted"] = persistent_web_search_grant
        record["approved_web_search_session"] = session_web_search_grant
        record["approved_web_search"] = (
            record["approved_web_search"]
            or run_scoped_web_search_grant
            or persistent_web_search_grant
            or session_web_search_grant
        )
        record["approved_browser"] = (
            bool(json.loads(web_grants[0][0]).get("browser", False))
            if len(web_grants) == 1
            else False
        )
        record["approved_browser_submission"] = (
            bool(json.loads(web_grants[0][0]).get("browser_submission", False))
            if len(web_grants) == 1
            else False
        )
        record["approved_browser_download"] = (
            bool(json.loads(web_grants[0][0]).get("browser_download", False))
            if len(web_grants) == 1
            else False
        )
        record["approved_browser_interaction"] = (
            bool(json.loads(web_grants[0][0]).get("browser_interaction", False))
            if len(web_grants) == 1
            else False
        )
        with self._connection() as connection:
            mcp_grants = connection.execute(
                "SELECT payload FROM run_events WHERE run_id=? AND event_type='mcp.access_granted'",
                (run_id,),
            ).fetchall()
        record["approved_mcp_tools"] = (
            json.loads(mcp_grants[0][0]).get("tools", []) if len(mcp_grants) == 1 else []
        )
        record["approved_mcp_sampling_servers"] = (
            json.loads(mcp_grants[0][0]).get("sampling_servers", []) if len(mcp_grants) == 1 else []
        )
        with self._connection() as connection:
            drafting_grants = connection.execute(
                "SELECT 1 FROM run_events WHERE run_id=? AND event_type='procedure.drafting_granted'",
                (run_id,),
            ).fetchall()
        record["allow_procedure_drafting"] = len(drafting_grants) == 1
        with self._connection() as connection:
            revision_grants = connection.execute(
                "SELECT payload FROM run_events WHERE run_id=? AND event_type='procedure.revision_granted'",
                (run_id,),
            ).fetchall()
        trial = self.procedure_trial(run_id)
        record["procedure_trial"] = (
            {
                key: trial[key]
                for key in ("skill_id", "version", "name", "snapshot_sha256", "purpose")
            }
            | {"credential_names": trial.get("credential_names", [])}
            | (
                {"python_environment": trial["python_environment"]}
                if "python_environment" in trial
                else {}
            )
            | ({"npm_environment": trial["npm_environment"]} if "npm_environment" in trial else {})
            if trial
            else None
        )
        revision_payload: dict[str, Any] = {}
        if len(revision_grants) == 1:
            parsed_revision_payload: Any = json.loads(revision_grants[0][0])
            if isinstance(parsed_revision_payload, dict):
                revision_payload = cast(dict[str, Any], parsed_revision_payload)
        record["allow_procedure_revision"] = bool(
            len(revision_grants) == 1
            and record["procedure_trial"] is not None
            and revision_payload.get("actor") == "local_user"
            and revision_payload.get("skill_id") == record["procedure_trial"]["skill_id"]
            and revision_payload.get("expected_version") == record["procedure_trial"]["version"]
        )
        with self._connection() as connection:
            resource_revision_grants = connection.execute(
                "SELECT payload FROM run_events WHERE run_id=? AND event_type='procedure.resource_revision_granted'",
                (run_id,),
            ).fetchall()
        resource_revision_payload: dict[str, Any] = {}
        if len(resource_revision_grants) == 1:
            parsed_payload: Any = json.loads(resource_revision_grants[0][0])
            if isinstance(parsed_payload, dict):
                resource_revision_payload = cast(dict[str, Any], parsed_payload)
        record["allow_procedure_resource_revision"] = bool(
            len(resource_revision_grants) == 1
            and record["procedure_trial"] is not None
            and resource_revision_payload.get("actor") == "local_user"
            and resource_revision_payload.get("skill_id") == record["procedure_trial"]["skill_id"]
            and resource_revision_payload.get("expected_version")
            == record["procedure_trial"]["version"]
        )
        with self._connection() as connection:
            resource_removal_grants = connection.execute(
                "SELECT payload FROM run_events WHERE run_id=? AND event_type='procedure.resource_removal_granted'",
                (run_id,),
            ).fetchall()
        removal_payload: dict[str, Any] = {}
        if len(resource_removal_grants) == 1:
            parsed_payload = json.loads(resource_removal_grants[0][0])
            if isinstance(parsed_payload, dict):
                removal_payload = cast(dict[str, Any], parsed_payload)
        record["allow_procedure_resource_removal"] = bool(
            len(resource_removal_grants) == 1
            and record["procedure_trial"] is not None
            and removal_payload.get("actor") == "local_user"
            and removal_payload.get("skill_id") == record["procedure_trial"]["skill_id"]
            and removal_payload.get("expected_version") == record["procedure_trial"]["version"]
        )
        record["acceptance_criteria"] = json.loads(record["acceptance_criteria"])
        with self._connection() as connection:
            limits = connection.execute(
                "SELECT max_iterations, max_seconds FROM run_limits WHERE run_id = ?", (run_id,)
            ).fetchone()
        run_limits: dict[str, Any] = (
            dict(limits) if limits is not None else {"max_iterations": 8, "max_seconds": 900}
        )
        with self._connection() as connection:
            configured = connection.execute(
                "SELECT json_extract(payload,'$.max_total_tokens') FROM run_events WHERE run_id=? AND event_type='run.queued' ORDER BY sequence LIMIT 1",
                (run_id,),
            ).fetchone()
        run_limits["max_total_tokens"] = configured[0] if configured else None
        with self._connection() as connection:
            output = connection.execute(
                "SELECT json_extract(payload,'$.max_output_tokens') FROM run_events WHERE run_id=? AND event_type='run.queued' ORDER BY sequence LIMIT 1",
                (run_id,),
            ).fetchone()
        run_limits["max_output_tokens"] = output[0] if output else None
        with self._connection() as connection:
            top_k = connection.execute(
                "SELECT json_extract(payload,'$.top_k') FROM run_events WHERE run_id=? AND event_type='run.queued' ORDER BY sequence LIMIT 1",
                (run_id,),
            ).fetchone()
        run_limits["top_k"] = top_k[0] if top_k else None
        with self._connection() as connection:
            seed = connection.execute(
                "SELECT json_extract(payload,'$.seed') FROM run_events WHERE run_id=? AND event_type='run.queued' ORDER BY sequence LIMIT 1",
                (run_id,),
            ).fetchone()
        run_limits["seed"] = seed[0] if seed else None
        with self._connection() as connection:
            logit_bias = connection.execute(
                "SELECT json_extract(payload,'$.logit_bias') FROM run_events WHERE run_id=? AND event_type='run.queued' ORDER BY sequence LIMIT 1",
                (run_id,),
            ).fetchone()
        run_limits["logit_bias"] = (
            json.loads(logit_bias[0]) if logit_bias and logit_bias[0] else None
        )
        with self._connection() as connection:
            temperature = connection.execute(
                "SELECT json_extract(payload,'$.temperature') FROM run_events WHERE run_id=? AND event_type='run.queued' ORDER BY sequence LIMIT 1",
                (run_id,),
            ).fetchone()
        run_limits["temperature"] = temperature[0] if temperature else None
        with self._connection() as connection:
            top_p = connection.execute(
                "SELECT json_extract(payload,'$.top_p') FROM run_events WHERE run_id=? AND event_type='run.queued' ORDER BY sequence LIMIT 1",
                (run_id,),
            ).fetchone()
        run_limits["top_p"] = top_p[0] if top_p else None
        for key in ("presence_penalty", "frequency_penalty"):
            with self._connection() as connection:
                value = connection.execute(
                    "SELECT json_extract(payload, ?) FROM run_events WHERE run_id=? AND event_type='run.queued' ORDER BY sequence LIMIT 1",
                    (f"$.{key}", run_id),
                ).fetchone()
            run_limits[key] = value[0] if value else None
        with self._connection() as connection:
            stop_sequences = connection.execute(
                "SELECT json_extract(payload,'$.stop_sequences') FROM run_events WHERE run_id=? AND event_type='run.queued' ORDER BY sequence LIMIT 1",
                (run_id,),
            ).fetchone()
        run_limits["stop_sequences"] = (
            json.loads(stop_sequences[0]) if stop_sequences and stop_sequences[0] else None
        )
        with self._connection() as connection:
            structured_output = connection.execute(
                "SELECT json_extract(payload,'$.response_format') FROM run_events WHERE run_id=? AND event_type='run.queued' ORDER BY sequence LIMIT 1",
                (run_id,),
            ).fetchone()
        run_limits["response_format"] = (
            json.loads(structured_output[0]) if structured_output and structured_output[0] else None
        )
        with self._connection() as connection:
            reservations = connection.execute(
                "SELECT json_extract(payload,'$.pre_inference_token_reservations') FROM run_events WHERE run_id=? AND event_type='run.queued' ORDER BY sequence LIMIT 1",
                (run_id,),
            ).fetchone()
        run_limits["pre_inference_token_reservations"] = (
            bool(reservations[0]) if reservations else False
        )
        record["limits"] = run_limits
        with self._connection() as connection:
            checks = connection.execute(
                "SELECT checks FROM run_checks WHERE run_id = ?", (run_id,)
            ).fetchone()
        record["file_checks"] = json.loads(checks["checks"]) if checks is not None else []
        if self.task_scope is not None:
            record["mode"] = "observe"
            record["command_grant"] = None
        return record

    def completed_hermes_session_runs(self) -> list[str]:
        """Return completed Hermes session runs whose transcript write needs retrying."""
        with self._connection() as connection:
            rows = connection.execute(
                "SELECT r.id FROM runs AS r JOIN run_events AS e ON e.run_id=r.id "
                "WHERE r.state='completed' AND e.event_type='run.queued' "
                "AND json_extract(e.payload,'$.hermes_session_id') IS NOT NULL "
                "AND EXISTS (SELECT 1 FROM sessions AS s "
                "WHERE s.id=json_extract(e.payload,'$.hermes_session_id') "
                "AND s.channel='cli' AND s.account_id='local-user') "
                "AND NOT EXISTS (SELECT 1 FROM run_events AS p WHERE p.run_id=r.id "
                "AND p.event_type='session.turn_persisted' "
                "AND json_extract(p.payload,'$.session_id')=json_extract(e.payload,'$.hermes_session_id')) "
                "ORDER BY r.created_at,r.id"
            ).fetchall()
        return [str(row["id"]) for row in rows]

    def hermes_session_id_for_run(self, run_id: str) -> str | None:
        """Return the external Hermes session ID supplied with a native run, if any."""
        with self._connection() as connection:
            row = connection.execute(
                "SELECT json_extract(payload,'$.hermes_session_id') FROM run_events "
                "WHERE run_id=? AND event_type='run.queued' ORDER BY sequence LIMIT 1",
                (run_id,),
            ).fetchone()
        value = row[0] if row is not None else None
        return value if isinstance(value, str) else None

    def hermes_session_has_active_run(self, session_id: str) -> bool:
        """Prevent two asynchronous runs from reading and extending one session at once."""
        with self._connection() as connection:
            row = connection.execute(
                "SELECT 1 FROM runs AS r JOIN run_events AS e ON e.run_id=r.id "
                "WHERE e.event_type='run.queued' "
                "AND json_extract(e.payload,'$.hermes_session_id')=? "
                "AND r.state NOT IN ('completed','failed','cancelled','blocked','paused') LIMIT 1",
                (session_id,),
            ).fetchone()
        return row is not None

    def get_idempotent_run(
        self, client_request_id: str, request_digest: str
    ) -> dict[str, Any] | None:
        """Return the run for a matching request key, rejecting changed payloads."""
        with self._connection() as connection:
            existing = connection.execute(
                "SELECT payload_digest,run_id FROM idempotent_run_requests WHERE request_id=?",
                (client_request_id,),
            ).fetchone()
        if existing is None:
            return None
        if existing["payload_digest"] != request_digest:
            raise ValueError("Client request ID was already used for a different run payload.")
        record = self.get_run(existing["run_id"])
        if record is None:
            raise RuntimeError("Idempotent run request points to a missing run.")
        return record

    def append_api_function_proposal(
        self, run_id: str, *, call_id: str, function: str, arguments: str
    ) -> bool:
        """Persist a schema-validated caller handoff once; never execute it."""
        if not call_id or not function or len(arguments.encode("utf-8")) > 32_768:
            raise ValueError("Caller function proposal is outside the durable event bounds.")
        payload = {
            "call_id": call_id,
            "function": function,
            "arguments": arguments,
            "execution": "caller_owned",
            "validation": "caller_json_schema",
        }
        with self._connection() as connection:
            connection.execute("BEGIN IMMEDIATE")
            run = connection.execute("SELECT state FROM runs WHERE id=?", (run_id,)).fetchone()
            if run is None or run["state"] != RunState.BLOCKED.value:
                raise ValueError("Caller function proposals require a blocked run.")
            existing = connection.execute(
                "SELECT payload FROM run_events WHERE run_id=? AND event_type='api.function_call.proposed' "
                "AND json_extract(payload,'$.call_id')=?",
                (run_id, call_id),
            ).fetchone()
            if existing is not None:
                if json.loads(existing["payload"]) != payload:
                    raise ValueError(
                        "Caller function proposal ID was reused with different content."
                    )
                return False
            self.record_event(connection, run_id, "api.function_call.proposed", payload)
            return True

    def acquire_lease(self, run_id: str, owner: str, *, seconds: int = 30) -> str | None:
        """Acquire a new ownership period; return its unique fencing token."""
        if not owner or seconds < 1 or seconds > 3600:
            raise ValueError("Lease requires an owner and duration between 1 and 3600 seconds.")
        now = datetime.now(UTC)
        expires = (now + timedelta(seconds=seconds)).isoformat()
        token = str(uuid.uuid4())
        with self._connection() as connection:
            connection.execute("BEGIN IMMEDIATE")
            changed = connection.execute(
                "UPDATE runs SET lease_owner = ?, lease_expires_at = ? "
                "WHERE id = ? AND state IN ('queued', 'planning', 'running', 'verifying') "
                "AND (lease_owner IS NULL OR lease_expires_at <= ?)",
                (token, expires, run_id, now.isoformat()),
            ).rowcount
            if changed:
                self.record_event(
                    connection,
                    run_id,
                    "run.lease_acquired",
                    {"owner": owner, "expires_at": expires},
                )
            return token if changed == 1 else None

    def acquire_blocked_run_recovery(
        self, run_id: str, owner: str, *, seconds: int = 180
    ) -> str | None:
        """Atomically move a blocked run to queued and reserve its explicit recovery decision."""
        if not owner or not 1 <= seconds <= 3600:
            raise ValueError("Lease requires an owner and duration between 1 and 3600 seconds.")
        now = datetime.now(UTC)
        expires = (now + timedelta(seconds=seconds)).isoformat()
        token = str(uuid.uuid4())
        with self._connection() as connection:
            connection.execute("BEGIN IMMEDIATE")
            changed = connection.execute(
                "UPDATE runs SET state='queued',lease_owner=?,lease_expires_at=?,updated_at=?,revision=revision+1 "
                "WHERE id=? AND state='blocked' AND (lease_owner IS NULL OR lease_expires_at<=?)",
                (token, expires, now.isoformat(), run_id, now.isoformat()),
            ).rowcount
            if changed != 1:
                return None
            self.record_event(
                connection,
                run_id,
                "run.state_changed",
                {
                    "from": "blocked",
                    "to": "queued",
                    "reason": "user_started_task_recovery",
                },
            )
            self.record_event(
                connection,
                run_id,
                "run.lease_acquired",
                {
                    "owner": owner,
                    "expires_at": expires,
                },
            )
        return token

    def renew_lease(self, run_id: str, token: str, *, seconds: int = 30) -> None:
        """Extend a live ownership period without changing its fencing token."""
        if not 1 <= seconds <= 3600:
            raise ValueError("Lease duration must be between 1 and 3600 seconds.")
        with self._connection() as connection:
            connection.execute("BEGIN IMMEDIATE")
            self.require_lease(connection, run_id, token)
            connection.execute(
                "UPDATE runs SET lease_expires_at = ? WHERE id = ?",
                ((datetime.now(UTC) + timedelta(seconds=seconds)).isoformat(), run_id),
            )

    def release_lease(self, run_id: str, owner: str) -> bool:
        """Release a lease only if the caller owns it."""
        with self._connection() as connection:
            connection.execute("BEGIN IMMEDIATE")
            changed = connection.execute(
                "UPDATE runs SET lease_owner = NULL, lease_expires_at = NULL "
                "WHERE id = ? AND lease_owner = ?",
                (run_id, owner),
            ).rowcount
            if changed:
                self.record_event(connection, run_id, "run.lease_released", {"owner": owner})
            return changed == 1

    def _stop_specialists(
        self, connection: sqlite3.Connection, run_id: str, reason: str, *, cancel: bool = False
    ) -> int:
        states = ("queued", "running", "verifying") if cancel else ("running",)
        placeholders = ",".join("?" for _ in states)
        rows = connection.execute(
            f"SELECT id FROM tasks WHERE run_id=? AND status IN ({placeholders})",
            (run_id, *states),
        ).fetchall()
        destination = "cancelled" if cancel else "blocked"
        for row in rows:
            identity = row["id"]
            connection.execute(
                "UPDATE tasks SET status=?, updated_at=? WHERE id=?",
                (destination, utc_now(), identity),
            )
            connection.execute("DELETE FROM task_leases WHERE task_id=?", (identity,))
            self.record_event(
                connection,
                run_id,
                f"task.{destination}",
                {
                    "task_id": identity[len(run_id) + 1 :],
                    "reason": reason,
                },
            )
        return len(rows)

    def stop_specialists(self, run_id: str, *, cancel: bool) -> int:
        """Stop active specialists without changing the parent run lease or state."""
        with self._connection() as connection:
            connection.execute("BEGIN IMMEDIATE")
            if connection.execute("SELECT 1 FROM runs WHERE id=?", (run_id,)).fetchone() is None:
                raise KeyError(run_id)
            stopped = self._stop_specialists(
                connection,
                run_id,
                "parent_cancelled" if cancel else "parent_paused",
                cancel=cancel,
            )
            connection.commit()
            return stopped

    def pause_active_runs(self, *, reason: str = "emergency_stop") -> int:
        """Pause every unfinished run after its in-process workers have stopped."""
        active_states = (
            RunState.QUEUED.value,
            RunState.PLANNING.value,
            RunState.RUNNING.value,
            RunState.VERIFYING.value,
            RunState.WAITING_FOR_APPROVAL.value,
        )
        placeholders = ",".join("?" for _ in active_states)
        with self._connection() as connection:
            connection.execute("BEGIN IMMEDIATE")
            rows = connection.execute(
                f"SELECT id,state FROM runs WHERE state IN ({placeholders})",
                active_states,
            ).fetchall()
            now = utc_now()
            for row in rows:
                run_id = str(row["id"])
                source = str(row["state"])
                self._stop_specialists(connection, run_id, "parent_paused")
                connection.execute(
                    "UPDATE runs SET state=?,updated_at=?,revision=revision+1,lease_owner=NULL,lease_expires_at=NULL WHERE id=? AND state=?",
                    (RunState.PAUSED.value, now, run_id, source),
                )
                self.record_event(
                    connection,
                    run_id,
                    "run.state_changed",
                    {"from": source, "to": RunState.PAUSED.value, "reason": reason},
                )
            connection.commit()
            return len(rows)

    def transition(
        self,
        run_id: str,
        destination: RunState,
        *,
        reason: str | None = None,
        owner: str | None = None,
    ) -> dict[str, Any]:
        with self._connection() as connection:
            connection.execute("BEGIN IMMEDIATE")
            if owner is not None:
                self.require_lease(connection, run_id, owner)
            row = connection.execute("SELECT state FROM runs WHERE id = ?", (run_id,)).fetchone()
            if row is None:
                raise KeyError(run_id)
            source = RunState(row["state"])
            if destination not in ALLOWED_TRANSITIONS[source]:
                raise InvalidTransition(
                    f"Cannot transition run from {source.value} to {destination.value}."
                )
            now = utc_now()
            connection.execute(
                "UPDATE runs SET state = ?, updated_at = ?, revision = revision + 1 WHERE id = ? AND state = ?",
                (destination.value, now, run_id, source.value),
            )
            if destination in {
                RunState.PAUSED,
                RunState.BLOCKED,
                RunState.FAILED,
                RunState.CANCELLED,
                RunState.WAITING_FOR_APPROVAL,
            }:
                self._stop_specialists(
                    connection,
                    run_id,
                    f"parent_{destination.value}",
                    cancel=destination == RunState.CANCELLED,
                )
                connection.execute(
                    "UPDATE runs SET lease_owner=NULL,lease_expires_at=NULL WHERE id=?", (run_id,)
                )
            if destination in {
                RunState.PAUSED,
                RunState.BLOCKED,
                RunState.FAILED,
                RunState.CANCELLED,
                RunState.WAITING_FOR_APPROVAL,
            }:
                connection.execute(
                    "UPDATE docker_sessions SET state='stopping',updated_at=? WHERE run_id=? "
                    "AND state NOT IN ('closed','unknown','stopping')",
                    (now, run_id),
                )
            if destination == RunState.QUEUED:
                connection.execute(
                    "UPDATE runs SET lease_owner=NULL,lease_expires_at=NULL WHERE id=?", (run_id,)
                )
            self.record_event(
                connection,
                run_id,
                "run.state_changed",
                {"from": source.value, "to": destination.value, "reason": reason},
            )
        result = self.get_run(run_id)
        assert result is not None
        return result

    def append_run_steer(self, run_id: str, text: str) -> int:
        """Persist user steering only while a live coordinator can consume it."""
        if not text or len(text) > 10_000 or not text.strip():
            raise ValueError("Steer text must contain 1–10,000 characters.")
        now = datetime.now(UTC)
        with self._connection() as connection:
            connection.execute("BEGIN IMMEDIATE")
            row = connection.execute(
                "SELECT r.state,r.lease_expires_at,l.max_iterations "
                "FROM runs AS r JOIN run_limits AS l ON l.run_id=r.id WHERE r.id=?",
                (run_id,),
            ).fetchone()
            if row is None:
                raise KeyError(run_id)
            expiry: datetime | None = None
            try:
                expiry = datetime.fromisoformat(str(row["lease_expires_at"]))
            except (TypeError, ValueError):
                pass
            if (
                row["state"] != RunState.RUNNING.value
                or expiry is None
                or expiry <= now
                or self.count_inference_attempts(connection, run_id) >= int(row["max_iterations"])
            ):
                raise ValueError("Run is not accepting steer input.")
            sequence = int(
                connection.execute(
                    "SELECT COALESCE(MAX(sequence),0)+1 FROM run_events WHERE run_id=?",
                    (run_id,),
                ).fetchone()[0]
            )
            self.record_event(
                connection,
                run_id,
                "run.steer_accepted",
                {"message": {"role": "user", "content": text.strip()}, "accepted": True},
            )
            connection.commit()
            return sequence

    def pending_run_steer_text(self, run_id: str) -> str | None:
        """Return accepted steering that never reached a coordinator turn boundary."""
        with self._connection() as connection:
            rows = connection.execute(
                "SELECT queued.payload FROM run_events AS queued "
                "WHERE queued.run_id=? AND queued.event_type='run.steer_accepted' "
                "AND NOT EXISTS (SELECT 1 FROM run_events AS applied WHERE applied.run_id=queued.run_id "
                "AND applied.event_type='run.steer_applied' "
                "AND json_extract(applied.payload,'$.request_sequence')=queued.sequence) "
                "ORDER BY queued.sequence",
                (run_id,),
            ).fetchall()
        messages: list[str] = []
        for row in rows:
            try:
                payload = cast(dict[str, Any], json.loads(row["payload"]))
            except (TypeError, json.JSONDecodeError):
                continue
            message_value = payload.get("message")
            if not isinstance(message_value, dict):
                continue
            message = cast(dict[str, Any], message_value)
            content = message.get("content")
            if message.get("role") == "user" and isinstance(content, str) and content.strip():
                messages.append(content)
        return "\n".join(messages) if messages else None

    def apply_pending_run_steers(self, run_id: str, owner: str) -> list[dict[str, str]]:
        """Append accepted steering to conversation history at a safe turn boundary."""
        with self._connection() as connection:
            connection.execute("BEGIN IMMEDIATE")
            self.require_lease(connection, run_id, owner)
            state = connection.execute("SELECT state FROM runs WHERE id=?", (run_id,)).fetchone()
            if state is None:
                raise KeyError(run_id)
            if state["state"] != RunState.RUNNING.value:
                raise InvalidTransition("Run is not active for steer delivery.")
            rows = connection.execute(
                "SELECT queued.sequence,queued.payload FROM run_events AS queued "
                "WHERE queued.run_id=? AND queued.event_type='run.steer_accepted' "
                "AND NOT EXISTS (SELECT 1 FROM run_events AS applied WHERE applied.run_id=queued.run_id "
                "AND applied.event_type='run.steer_applied' "
                "AND json_extract(applied.payload,'$.request_sequence')=queued.sequence) "
                "ORDER BY queued.sequence",
                (run_id,),
            ).fetchall()
            messages: list[dict[str, str]] = []
            for row in rows:
                try:
                    payload = cast(dict[str, Any], json.loads(row["payload"]))
                except (TypeError, json.JSONDecodeError):
                    continue
                message_value = payload.get("message")
                if not isinstance(message_value, dict):
                    continue
                message = cast(dict[str, Any], message_value)
                content = message.get("content")
                if message.get("role") != "user" or not isinstance(content, str):
                    continue
                projected = {"role": "user", "content": content}
                self.record_event(
                    connection,
                    run_id,
                    "run.steer_applied",
                    {"request_sequence": int(row["sequence"]), "message": projected},
                )
                messages.append(projected)
            connection.commit()
            return messages

    def transition_to_verifying_or_deliver_steers(
        self, run_id: str, owner: str
    ) -> tuple[bool, list[dict[str, Any]]]:
        """Atomically deliver late steering or seal the run's candidate for review."""
        with self._connection() as connection:
            connection.execute("BEGIN IMMEDIATE")
            self.require_lease(connection, run_id, owner)
            row = connection.execute("SELECT state FROM runs WHERE id=?", (run_id,)).fetchone()
            if row is None:
                raise KeyError(run_id)
            if row["state"] != RunState.RUNNING.value:
                raise InvalidTransition("Run stopped accepting steering before candidate review.")
            pending_rows = connection.execute(
                "SELECT queued.sequence,queued.payload FROM run_events AS queued "
                "WHERE queued.run_id=? AND queued.event_type='run.steer_accepted' "
                "AND NOT EXISTS (SELECT 1 FROM run_events AS applied WHERE applied.run_id=queued.run_id "
                "AND applied.event_type='run.steer_applied' "
                "AND json_extract(applied.payload,'$.request_sequence')=queued.sequence) "
                "ORDER BY queued.sequence",
                (run_id,),
            ).fetchall()
            pending: list[dict[str, Any]] = []
            for pending_row in pending_rows:
                try:
                    payload = cast(dict[str, Any], json.loads(pending_row["payload"]))
                except (TypeError, json.JSONDecodeError):
                    continue
                message_value = payload.get("message")
                if not isinstance(message_value, dict):
                    continue
                message = cast(dict[str, Any], message_value)
                content = message.get("content")
                if message.get("role") == "user" and isinstance(content, str):
                    projected = {"role": "user", "content": content}
                    pending.append(projected)
                    self.record_event(
                        connection,
                        run_id,
                        "run.steer_applied",
                        {
                            "request_sequence": int(pending_row["sequence"]),
                            "message": projected,
                        },
                    )
            if pending:
                connection.commit()
                return False, pending
            now = utc_now()
            changed = connection.execute(
                "UPDATE runs SET state=?,updated_at=?,revision=revision+1 WHERE id=? AND state=?",
                (
                    RunState.VERIFYING.value,
                    now,
                    run_id,
                    RunState.RUNNING.value,
                ),
            ).rowcount
            if changed != 1:
                raise InvalidTransition("Run changed before candidate review.")
            self.record_event(
                connection,
                run_id,
                "run.state_changed",
                {
                    "from": RunState.RUNNING.value,
                    "to": RunState.VERIFYING.value,
                    "reason": "candidate_result_available",
                },
            )
            connection.commit()
        return True, []

    def require_lease(self, connection: sqlite3.Connection, run_id: str, owner: str) -> None:
        row = connection.execute(
            "SELECT lease_owner, lease_expires_at, state FROM runs WHERE id = ?", (run_id,)
        ).fetchone()
        if (
            row is None
            or row["lease_owner"] != owner
            or not row["lease_expires_at"]
            or row["lease_expires_at"] <= utc_now()
            or row["state"] not in {"queued", "planning", "running", "verifying"}
        ):
            raise LeaseLost("Run lease expired, changed owner, or execution was stopped.")
        if self.task_scope is not None:
            scope = self.task_scope
            if run_id != scope.run_id or owner != scope.parent_token:
                raise PermissionError("Task reader cannot use another run or parent lease.")
            self.require_task_read_scope(connection, run_id, scope.task_id, scope.task_token)

    @staticmethod
    def require_task_read_scope(
        connection: sqlite3.Connection, run_id: str, task_id: str, task_token: str
    ) -> None:
        row = connection.execute(
            "SELECT t.permission_scope,t.workspace,r.workspace AS parent_workspace "
            "FROM tasks t JOIN task_leases l ON l.task_id=t.id JOIN runs r ON r.id=t.run_id "
            "WHERE t.id=? AND t.run_id=? AND t.status='running' AND l.token=? AND l.expires_at>?",
            (f"{run_id}:{task_id}", run_id, task_token, utc_now()),
        ).fetchone()
        if (
            row is None
            or "workspace.read" not in json.loads(row["permission_scope"])
            or row["workspace"] != row["parent_workspace"]
        ):
            raise PermissionError("Task reader no longer holds its saved workspace/read authority.")

    def append_worker_event(
        self, run_id: str, owner: str, kind: str, payload: dict[str, Any]
    ) -> None:
        """Fence worker output with the lease check in the same write transaction."""
        with self._connection() as connection:
            connection.execute("BEGIN IMMEDIATE")
            self.require_lease(connection, run_id, owner)
            self.record_event(connection, run_id, kind, payload)

    @staticmethod
    def memory_scope_from_connection(connection: sqlite3.Connection, run_id: str) -> str | None:
        row = connection.execute(
            "SELECT payload FROM run_events WHERE run_id=? "
            "AND event_type IN ('run.queued','run.created') ORDER BY sequence LIMIT 1",
            (run_id,),
        ).fetchone()
        if row is None:
            return None
        try:
            payload = cast(object, json.loads(row["payload"]))
        except (TypeError, json.JSONDecodeError):
            return None
        if not isinstance(payload, dict):
            return None
        payload_object = cast(dict[str, Any], payload)
        if "memory_scope" in payload_object:
            scope = payload_object["memory_scope"]
            return scope if isinstance(scope, str) and scope.strip() else None
        # Older channel-originated runs predate the explicit scope marker. Do not let
        # their missing field fall through to the desktop owner's saved memories.
        if payload_object.get("channel") in {"telegram", "email", "a2a", "webhook"}:
            return None
        if connection.execute(
            "SELECT 1 FROM run_events WHERE run_id=? AND event_type='a2a.task_bound' LIMIT 1",
            (run_id,),
        ).fetchone():
            return None
        if connection.execute(
            "SELECT 1 FROM idempotent_run_requests "
            "WHERE run_id=? AND substr(request_id,1,8)='webhook:' LIMIT 1",
            (run_id,),
        ).fetchone():
            return None
        return "local-user"

    def memory_scope(self, run_id: str) -> str | None:
        """Return a run's saved memory boundary; legacy external runs fail closed."""
        with self._connection() as connection:
            return self.memory_scope_from_connection(connection, run_id)

    def owner_interaction_available(self, run_id: str) -> bool:
        """Return whether the creating client can display and answer owner prompts."""
        with self._connection() as connection:
            row = connection.execute(
                "SELECT payload FROM run_events WHERE run_id=? AND event_type='run.queued' "
                "ORDER BY sequence LIMIT 1",
                (run_id,),
            ).fetchone()
        if row is None:
            return False
        try:
            payload: Any = json.loads(row["payload"])
        except (TypeError, json.JSONDecodeError):
            return False
        return (
            isinstance(payload, dict)
            and cast(dict[str, Any], payload).get("owner_interaction_available") is True
        )

    def list_events(self, run_id: str, after_sequence: int = 0) -> list[dict[str, Any]]:
        with self._connection() as connection:
            rows = connection.execute(
                "SELECT sequence, event_type, payload, created_at FROM run_events "
                "WHERE run_id = ? AND sequence > ? ORDER BY sequence",
                (run_id, after_sequence),
            ).fetchall()
        return [{**dict(row), "payload": json.loads(row["payload"])} for row in rows]

    def active_run_seconds(self, run_id: str) -> float:
        """Count coordinator-owned time only; owner clarification and manual pauses are free."""
        active_states = {
            RunState.PLANNING.value,
            RunState.RUNNING.value,
            RunState.VERIFYING.value,
        }
        elapsed = 0.0
        active_since: datetime | None = None
        for event in self.list_events(run_id):
            if event["event_type"] != "run.state_changed":
                continue
            payload_value: Any = event.get("payload")
            if not isinstance(payload_value, dict):
                continue
            payload = cast(dict[str, Any], payload_value)
            source = payload.get("from")
            destination = payload.get("to")
            if not isinstance(source, str) or not isinstance(destination, str):
                continue
            try:
                changed_at = datetime.fromisoformat(str(event["created_at"]))
            except (KeyError, TypeError, ValueError):
                continue
            if source in active_states and destination not in active_states and active_since:
                elapsed += max(0.0, (changed_at - active_since).total_seconds())
                active_since = None
            elif source not in active_states and destination in active_states:
                active_since = changed_at
        if active_since is not None:
            elapsed += max(0.0, (datetime.now(UTC) - active_since).total_seconds())
        return elapsed

    def public_events(self, run_id: str, after_sequence: int = 0) -> list[dict[str, Any]]:
        return [public_run_event(event) for event in self.list_events(run_id, after_sequence)]

    def workspace_changes(
        self, run_id: str, *, limit: int = 100, offset: int = 0
    ) -> dict[str, Any]:
        """Summarize completed direct and accepted specialist writes without file contents."""
        if not 1 <= limit <= 200:
            raise ValueError("Workspace change limit must be between 1 and 200.")
        if offset < 0:
            raise ValueError("Workspace change offset must not be negative.")
        with self._connection() as connection:
            rows = connection.execute(
                "SELECT calls.provider_call_id,calls.tool_name,calls.result,completed.sequence "
                "FROM tool_calls AS calls JOIN run_events AS completed "
                "ON completed.run_id=calls.run_id AND completed.event_type='tool.completed' "
                "AND json_extract(completed.payload,'$.call_id')=calls.provider_call_id "
                "WHERE calls.run_id=? AND calls.task_id IS NULL AND calls.tool_version='1' "
                "AND calls.state='completed' "
                "AND calls.tool_name IN ('workspace.create_file','workspace.write_file',"
                "'workspace.replace_text','workspace.apply_patch','workspace.delete_file') "
                "AND COALESCE(json_extract(completed.payload,'$.internal'),0)=0 "
                "AND NOT EXISTS (SELECT 1 FROM run_events AS intended "
                "WHERE intended.run_id=calls.run_id AND intended.event_type='tool.intended' "
                "AND json_extract(intended.payload,'$.call_id')=calls.provider_call_id "
                "AND json_extract(intended.payload,'$.internal')=1) "
                "ORDER BY completed.sequence",
                (run_id,),
            ).fetchall()
            reviews = connection.execute(
                "SELECT sequence,payload FROM run_events WHERE run_id=? "
                "AND event_type='task.reviewed' ORDER BY sequence",
                (run_id,),
            ).fetchall()
        changes: list[dict[str, Any]] = []
        for row in rows:
            try:
                result: Any = json.loads(row["result"])
            except (TypeError, json.JSONDecodeError):
                continue
            if not isinstance(result, dict):
                continue
            result = cast(dict[str, Any], result)
            path = result.get("path")
            if not isinstance(path, str) or not _is_normalized_relative_workspace_path(path):
                continue
            tool_name = row["tool_name"]
            if tool_name == "workspace.delete_file":
                if result.get("deleted") is not True:
                    continue
                operation = "deleted"
                digest = result.get("previous_sha256")
            elif tool_name == "workspace.create_file":
                operation = "created"
                digest = result.get("sha256")
            else:
                operation = "edited"
                digest = result.get("sha256")
            if not isinstance(digest, str) or re.fullmatch(r"[a-f0-9]{64}", digest) is None:
                digest = None
            changes.append(
                {
                    "call_id": row["provider_call_id"],
                    "source": "direct",
                    "task_id": None,
                    "event_sequence": row["sequence"],
                    "operation": operation,
                    "path": path,
                    "sha256": digest,
                    "_sequence": row["sequence"],
                }
            )
        for review in reviews:
            try:
                payload = json.loads(review["payload"])
            except (TypeError, json.JSONDecodeError):
                continue
            if not isinstance(payload, dict):
                continue
            payload = cast(dict[str, Any], payload)
            if payload.get("state") != "completed":
                continue
            task_id = payload.get("task_id")
            integrated = payload.get("integrated_changes")
            if not isinstance(task_id, str) or not task_id or len(task_id) > 128:
                continue
            if not isinstance(integrated, list):
                continue
            integrated = cast(list[Any], integrated)
            for item in integrated:
                if not isinstance(item, dict):
                    continue
                item = cast(dict[str, Any], item)
                if item.get("choice") != "proposed":
                    continue
                path = item.get("path")
                current_digest = item.get("current_sha256")
                proposed_digest = item.get("proposed_sha256")
                if not isinstance(path, str) or not _is_normalized_relative_workspace_path(path):
                    continue
                if current_digest is not None and not isinstance(current_digest, str):
                    continue
                if proposed_digest is not None and not isinstance(proposed_digest, str):
                    continue
                if proposed_digest == current_digest:
                    continue
                if proposed_digest is None:
                    operation, digest = "deleted", current_digest
                elif current_digest is None:
                    operation, digest = "created", proposed_digest
                else:
                    operation, digest = "edited", proposed_digest
                if not isinstance(digest, str) or re.fullmatch(r"[a-f0-9]{64}", digest) is None:
                    digest = None
                changes.append(
                    {
                        "call_id": None,
                        "source": "specialist",
                        "task_id": task_id,
                        "event_sequence": review["sequence"],
                        "operation": operation,
                        "path": path,
                        "sha256": digest,
                        "_sequence": review["sequence"],
                    }
                )
        changes.sort(key=lambda item: item.pop("_sequence", 0))
        total = len(changes)
        items = changes[offset : offset + limit]
        return {
            "items": items,
            "total": total,
            "offset": offset,
            "limit": limit,
            "next_offset": offset + len(items) if offset + len(items) < total else None,
        }

    def public_tool_result(
        self, run_id: str, call_id: str, *, max_bytes: int = 16_000
    ) -> str | None:
        """Return a bounded, resolved public tool result without exposing its arguments."""
        if not 1 <= max_bytes <= 16_000:
            raise ValueError("Tool result limit must be between 1 and 16000 bytes.")
        with self._connection() as connection:
            row = connection.execute(
                "SELECT t.result FROM tool_calls t WHERE t.run_id=? AND t.provider_call_id=? "
                "AND t.state IN ('completed','failed') AND NOT EXISTS ("
                "SELECT 1 FROM run_events e WHERE e.run_id=t.run_id "
                "AND e.event_type IN ('tool.intended','tool.completed','tool.failed') "
                "AND json_extract(e.payload,'$.call_id')=t.provider_call_id "
                "AND json_extract(e.payload,'$.internal')=1) "
                "AND EXISTS (SELECT 1 FROM run_events e WHERE e.run_id=t.run_id "
                "AND e.event_type IN ('tool.completed','tool.failed') "
                "AND json_extract(e.payload,'$.call_id')=t.provider_call_id) LIMIT 1",
                (run_id, call_id),
            ).fetchone()
        if row is None or row["result"] is None:
            return None
        encoded = str(row["result"])
        raw = encoded.encode("utf-8")
        if len(raw) > max_bytes:
            marker = "\n[tool result truncated]"
            marker_bytes = marker.encode("utf-8")
            raw = raw[: max(0, max_bytes - len(marker_bytes))]
            while True:
                try:
                    encoded = raw.decode("utf-8")
                    break
                except UnicodeDecodeError:
                    raw = raw[:-1]
            encoded += marker if max_bytes >= len(marker_bytes) else ""
        return encoded

    def require_new_tool_call(self, run_id: str, token: str, call_id: str) -> None:
        """Reject reused provider IDs before dispatch; intent insertion remains atomic."""
        with self.connection() as connection:
            self.require_lease(connection, run_id, token)
            if connection.execute(
                "SELECT 1 FROM tool_calls WHERE run_id=? AND provider_call_id=?", (run_id, call_id)
            ).fetchone():
                raise ValueError("Tool call ID already belongs to another action in this run.")

    def record_tool_intent(
        self,
        run_id: str,
        token: str,
        *,
        call_id: str,
        tool: str,
        version: str,
        arguments: dict[str, Any],
        idempotency_key: str,
        internal: bool = False,
    ) -> bool:
        """Persist before execution. False means reconcile the existing call, never replay it blindly."""
        if not call_id or not idempotency_key:
            raise ValueError("Tool intent requires a call ID and idempotency key.")
        encoded = json.dumps(arguments, sort_keys=True)
        with self._connection() as connection:
            connection.execute("BEGIN IMMEDIATE")
            self.require_lease(connection, run_id, token)
            existing = connection.execute(
                "SELECT * FROM tool_calls WHERE run_id = ? AND idempotency_key = ?",
                (run_id, idempotency_key),
            ).fetchone()
            if existing is not None:
                if (existing["tool_name"], existing["tool_version"], existing["arguments"]) != (
                    tool,
                    version,
                    encoded,
                ):
                    raise ValueError("Idempotency key already belongs to a different action.")
                return False
            now = utc_now()
            if connection.execute(
                "SELECT 1 FROM tool_calls WHERE run_id=? AND provider_call_id=?", (run_id, call_id)
            ).fetchone():
                raise ValueError("Tool call ID already belongs to another action in this run.")
            task_key = (
                f"{run_id}:{self.task_scope.task_id}" if self.task_scope is not None else None
            )
            connection.execute(
                "INSERT INTO tool_calls (id,task_id,run_id,tool_name,tool_version,arguments,idempotency_key,state,result,error,created_at,updated_at,provider_call_id) VALUES (?, ?, ?, ?, ?, ?, ?, 'intended', NULL, NULL, ?, ?, ?)",
                (
                    str(uuid.uuid4()),
                    task_key,
                    run_id,
                    tool,
                    version,
                    encoded,
                    idempotency_key,
                    now,
                    now,
                    call_id,
                ),
            )
            self.record_event(
                connection,
                run_id,
                "tool.intended",
                {"call_id": call_id, "tool": tool, "internal": internal or self.internal_tools},
            )
            return True

    def request_run_clarification(
        self,
        run_id: str,
        token: str,
        *,
        call_id: str,
        question: str,
        choices: list[str],
    ) -> dict[str, Any]:
        """Atomically pause a run at an owner clarification request."""
        if not self.owner_interaction_available(run_id):
            raise PermissionError("This run has no interactive owner available to answer.")
        if not call_id or not question.strip() or len(question) > 4000:
            raise ValueError("Clarification requires a tool call ID and a bounded question.")
        if len(choices) not in {0, 2, 3, 4, 5, 6, 7, 8} or any(
            not choice.strip() or len(choice) > 128 for choice in choices
        ):
            raise ValueError("Clarification choices must be non-empty and bounded.")
        encoded_arguments = json.dumps(
            {"question": question, "choices": choices}, sort_keys=True, ensure_ascii=False
        )
        request_id = str(uuid.uuid4())
        with self._connection() as connection:
            connection.execute("BEGIN IMMEDIATE")
            self.require_lease(connection, run_id, token)
            row = connection.execute(
                "SELECT state,revision FROM runs WHERE id=?", (run_id,)
            ).fetchone()
            if row is None:
                raise KeyError(run_id)
            source = RunState(row["state"])
            if source not in {RunState.PLANNING, RunState.RUNNING, RunState.VERIFYING}:
                raise InvalidTransition("Run is not active for clarification.")
            if connection.execute(
                "SELECT 1 FROM tool_calls WHERE run_id=? AND provider_call_id=?",
                (run_id, call_id),
            ).fetchone():
                raise ValueError("Clarification tool call ID was already used.")
            now = utc_now()
            connection.execute(
                "INSERT INTO tool_calls (id,task_id,run_id,tool_name,tool_version,arguments,idempotency_key,state,result,error,created_at,updated_at,provider_call_id) "
                "VALUES (?,?,?,?,?,?,?,'intended',NULL,NULL,?,?,?)",
                (
                    str(uuid.uuid4()),
                    f"{run_id}:{self.task_scope.task_id}" if self.task_scope else None,
                    run_id,
                    "run.request_clarification",
                    "1",
                    encoded_arguments,
                    call_id,
                    now,
                    now,
                    call_id,
                ),
            )
            self.record_event(
                connection,
                run_id,
                "tool.intended",
                {"call_id": call_id, "tool": "run.request_clarification", "internal": False},
            )
            next_revision = int(row["revision"]) + 1
            connection.execute(
                "UPDATE runs SET state=?,lease_owner=NULL,lease_expires_at=NULL,updated_at=?,revision=? "
                "WHERE id=? AND state=?",
                (
                    RunState.WAITING_FOR_APPROVAL.value,
                    now,
                    next_revision,
                    run_id,
                    source.value,
                ),
            )
            self.record_event(
                connection,
                run_id,
                "run.state_changed",
                {
                    "from": source.value,
                    "to": RunState.WAITING_FOR_APPROVAL.value,
                    "reason": "clarification_requested",
                },
            )
            self.record_event(
                connection,
                run_id,
                "run.clarification_requested",
                {
                    "request_id": request_id,
                    "call_id": call_id,
                    "question": question,
                    "choices": choices,
                    "execution_generation": next_revision,
                },
            )
            self.record_event(connection, run_id, "run.lease_released", {"owner": token})
            self._stop_specialists(connection, run_id, "parent_waiting_for_approval")
            connection.execute(
                "UPDATE docker_sessions SET state='stopping',updated_at=? WHERE run_id=? "
                "AND state NOT IN ('closed','unknown','stopping')",
                (now, run_id),
            )
        return {
            "request_id": request_id,
            "call_id": call_id,
            "question": question,
            "choices": choices,
            "execution_generation": next_revision,
        }

    def pending_run_clarification(self, run_id: str) -> dict[str, Any] | None:
        """Return the newest unanswered clarification request for a run."""
        with self._connection() as connection:
            request = connection.execute(
                "SELECT payload FROM run_events WHERE run_id=? AND event_type='run.clarification_requested' "
                "ORDER BY sequence DESC LIMIT 1",
                (run_id,),
            ).fetchone()
            if request is None:
                return None
            payload = json.loads(request["payload"])
            responded = connection.execute(
                "SELECT 1 FROM run_events WHERE run_id=? AND event_type='run.clarification_responded' "
                "AND json_extract(payload,'$.request_id')=? LIMIT 1",
                (run_id, payload.get("request_id")),
            ).fetchone()
            if responded is not None:
                return None
            run = connection.execute(
                "SELECT state,revision FROM runs WHERE id=?", (run_id,)
            ).fetchone()
        if run is None or run["state"] != RunState.WAITING_FOR_APPROVAL.value:
            return None
        return {
            "request_id": payload["request_id"],
            "kind": "clarification",
            "question": payload["question"],
            "choices": payload.get("choices", []),
            "execution_generation": int(payload["execution_generation"]),
        }

    def request_run_approval(
        self,
        run_id: str,
        token: str,
        *,
        call_id: str,
        scope: str,
        action_summary: str,
    ) -> dict[str, Any]:
        """Persist a narrowly scoped owner approval and pause the run."""
        if self.task_scope is not None or not self.owner_interaction_available(run_id):
            raise PermissionError("This run has no interactive owner available to approve actions.")
        if scope != "web.search":
            raise ValueError("Only web.search approval is supported by this run-control slice.")
        if not call_id or not action_summary.strip() or len(action_summary) > 1000:
            raise ValueError("Approval requires a tool call ID and a bounded action summary.")
        encoded_arguments = json.dumps(
            {"scope": scope, "action_summary": action_summary.strip()},
            sort_keys=True,
            ensure_ascii=False,
        )
        request_id = str(uuid.uuid4())
        tool_call_id = str(uuid.uuid4())
        with self._connection() as connection:
            connection.execute("BEGIN IMMEDIATE")
            self.require_lease(connection, run_id, token)
            row = connection.execute(
                "SELECT state,revision FROM runs WHERE id=?", (run_id,)
            ).fetchone()
            if row is None:
                raise KeyError(run_id)
            source = RunState(row["state"])
            if source not in {RunState.PLANNING, RunState.RUNNING, RunState.VERIFYING}:
                raise InvalidTransition("Run is not active for approval.")
            if connection.execute(
                "SELECT 1 FROM tool_calls WHERE run_id=? AND provider_call_id=?",
                (run_id, call_id),
            ).fetchone():
                raise ValueError("Approval tool call ID was already used.")
            now = utc_now()
            connection.execute(
                "INSERT INTO tool_calls (id,task_id,run_id,tool_name,tool_version,arguments,idempotency_key,state,result,error,created_at,updated_at,provider_call_id) "
                "VALUES (?,?,?,?,?,?,?,'intended',NULL,NULL,?,?,?)",
                (
                    tool_call_id,
                    f"{run_id}:{self.task_scope.task_id}" if self.task_scope else None,
                    run_id,
                    "run.request_approval",
                    "1",
                    encoded_arguments,
                    call_id,
                    now,
                    now,
                    call_id,
                ),
            )
            connection.execute(
                "INSERT INTO approvals (id,run_id,tool_call_id,requested_scope,action_summary,decision,decided_at,expires_at,created_at) "
                "VALUES (?,?,?,?,?,NULL,NULL,NULL,?)",
                (request_id, run_id, tool_call_id, scope, action_summary.strip(), now),
            )
            self.record_event(
                connection,
                run_id,
                "tool.intended",
                {"call_id": call_id, "tool": "run.request_approval", "internal": False},
            )
            next_revision = int(row["revision"]) + 1
            connection.execute(
                "UPDATE runs SET state=?,lease_owner=NULL,lease_expires_at=NULL,updated_at=?,revision=? "
                "WHERE id=? AND state=?",
                (
                    RunState.WAITING_FOR_APPROVAL.value,
                    now,
                    next_revision,
                    run_id,
                    source.value,
                ),
            )
            self.record_event(
                connection,
                run_id,
                "run.state_changed",
                {
                    "from": source.value,
                    "to": RunState.WAITING_FOR_APPROVAL.value,
                    "reason": "approval_requested",
                },
            )
            self.record_event(
                connection,
                run_id,
                "run.approval_requested",
                {
                    "request_id": request_id,
                    "call_id": call_id,
                    "scope": scope,
                    "action_summary": action_summary.strip(),
                    "execution_generation": next_revision,
                },
            )
            self.record_event(connection, run_id, "run.lease_released", {"owner": token})
            self._stop_specialists(connection, run_id, "parent_waiting_for_approval")
            connection.execute(
                "UPDATE docker_sessions SET state='stopping',updated_at=? WHERE run_id=? "
                "AND state NOT IN ('closed','unknown','stopping')",
                (now, run_id),
            )
        return {
            "request_id": request_id,
            "call_id": call_id,
            "kind": "approval",
            "scope": scope,
            "action_summary": action_summary.strip(),
            "execution_generation": next_revision,
        }

    def pending_run_approval(self, run_id: str) -> dict[str, Any] | None:
        """Return the newest unanswered approval request for a run."""
        with self._connection() as connection:
            request = connection.execute(
                "SELECT payload FROM run_events WHERE run_id=? AND event_type='run.approval_requested' "
                "ORDER BY sequence DESC LIMIT 1",
                (run_id,),
            ).fetchone()
            if request is None:
                return None
            payload = json.loads(request["payload"])
            responded = connection.execute(
                "SELECT 1 FROM run_events WHERE run_id=? AND event_type='run.approval_responded' "
                "AND json_extract(payload,'$.request_id')=? LIMIT 1",
                (run_id, payload.get("request_id")),
            ).fetchone()
            run = connection.execute(
                "SELECT state,revision FROM runs WHERE id=?", (run_id,)
            ).fetchone()
        if (
            responded is not None
            or run is None
            or run["state"] != RunState.WAITING_FOR_APPROVAL.value
            or int(run["revision"]) != int(payload.get("execution_generation", -1))
        ):
            return None
        return {
            "request_id": payload["request_id"],
            "kind": "approval",
            "scope": payload["scope"],
            "action_summary": payload["action_summary"],
            "execution_generation": int(payload["execution_generation"]),
        }

    def run_approval_was_denied(self, run_id: str, scope: str) -> bool:
        """Prevent a denied scope from prompting the owner again in the same run."""
        with self._connection() as connection:
            return (
                connection.execute(
                    "SELECT 1 FROM approvals WHERE run_id=? AND requested_scope=? AND decision='deny' LIMIT 1",
                    (run_id, scope),
                ).fetchone()
                is not None
            )

    def permission_grants(self) -> list[dict[str, Any]]:
        """List active owner grants without exposing their originating run details."""
        with self._connection() as connection:
            rows = connection.execute(
                "SELECT scope,granted_at,session_id FROM permission_grants WHERE revoked_at IS NULL "
                "ORDER BY scope,session_id"
            ).fetchall()
        return [dict(row) for row in rows]

    def revoke_permission_grant(self, scope: str, *, session_id: str | None = None) -> bool:
        """Revoke one durable permission and preserve its audit record."""
        if scope != "web.search":
            raise ValueError("Only web.search permission grants can be revoked here.")
        now = utc_now()
        with self._connection() as connection:
            changed = connection.execute(
                "UPDATE permission_grants SET revoked_at=? WHERE scope=? AND session_id IS ? "
                "AND revoked_at IS NULL",
                (now, scope, session_id),
            ).rowcount
        return changed == 1

    def respond_run_approval(
        self,
        run_id: str,
        *,
        request_id: str,
        execution_generation: int,
        decision: str,
    ) -> dict[str, Any]:
        """Atomically apply a one-run, persistent, or denied search permission."""
        if decision not in {"once", "always", "session", "deny"}:
            raise ValueError("Approval decision must be once, always, or deny.")
        if not request_id or len(request_id) > 128:
            raise ValueError("Approval request ID is missing or invalid.")
        with self._connection() as connection:
            connection.execute("BEGIN IMMEDIATE")
            run = connection.execute(
                "SELECT state,revision FROM runs WHERE id=?", (run_id,)
            ).fetchone()
            if run is None:
                raise KeyError(run_id)
            if not self.owner_interaction_available(run_id):
                raise PermissionError(
                    "This run has no interactive owner available to approve actions."
                )
            if run["state"] != RunState.WAITING_FOR_APPROVAL.value:
                raise InvalidTransition("Run is not waiting for approval.")
            if int(run["revision"]) != execution_generation:
                raise InvalidTransition("Approval response belongs to a stale run generation.")
            request_row = connection.execute(
                "SELECT payload FROM run_events WHERE run_id=? AND event_type='run.approval_requested' "
                "ORDER BY sequence DESC LIMIT 1",
                (run_id,),
            ).fetchone()
            if request_row is None:
                raise InvalidTransition("Run has no pending approval request.")
            request = json.loads(request_row["payload"])
            if (
                request.get("request_id") != request_id
                or request.get("execution_generation") != execution_generation
            ):
                raise InvalidTransition("Approval request is no longer pending.")
            approval = connection.execute(
                "SELECT tool_call_id,requested_scope FROM approvals WHERE id=? AND run_id=? "
                "AND decision IS NULL",
                (request_id, run_id),
            ).fetchone()
            if approval is None or approval["requested_scope"] != "web.search":
                raise InvalidTransition("Approval request is missing or already resolved.")
            if connection.execute(
                "SELECT 1 FROM run_events WHERE run_id=? AND event_type='run.approval_responded' "
                "AND json_extract(payload,'$.request_id')=? LIMIT 1",
                (run_id, request_id),
            ).fetchone():
                raise InvalidTransition("Approval request has already been answered.")
            now = utc_now()
            changed = connection.execute(
                "UPDATE approvals SET decision=?,decided_at=? WHERE id=? AND run_id=? AND decision IS NULL",
                (decision, now, request_id, run_id),
            ).rowcount
            result = {
                "status": "approved" if decision in {"once", "always", "session"} else "denied",
                "scope": approval["requested_scope"],
                "duration": decision if decision in {"always", "session"} else "run",
            }
            tool_changed = connection.execute(
                "UPDATE tool_calls SET state='completed',result=?,updated_at=? "
                "WHERE id=? AND run_id=? AND tool_name='run.request_approval' AND state='intended'",
                (json.dumps(result), now, approval["tool_call_id"], run_id),
            ).rowcount
            if changed != 1 or tool_changed != 1:
                raise InvalidTransition("Approval could not be applied atomically.")
            call_id = str(request["call_id"])
            self.record_event(
                connection, run_id, "tool.completed", {"call_id": call_id, "internal": False}
            )
            self.record_event(
                connection,
                run_id,
                "run.approval_responded",
                {"request_id": request_id, "call_id": call_id, "decision": decision},
            )
            if decision in {"once", "always", "session"}:
                if decision in {"always", "session"}:
                    owner_session_id = None
                    if decision == "session":
                        queued = connection.execute(
                            "SELECT payload FROM run_events WHERE run_id=? AND event_type='run.queued' "
                            "ORDER BY sequence LIMIT 1",
                            (run_id,),
                        ).fetchone()
                        owner_session_id = (
                            json.loads(queued[0]).get("owner_session_id") if queued else None
                        )
                        if owner_session_id is None:
                            raise ValueError(
                                "This run has no saved conversation for a session grant."
                            )
                    connection.execute(
                        "UPDATE permission_grants SET revoked_at=? "
                        "WHERE scope=? AND session_id IS ? AND revoked_at IS NULL",
                        (now, approval["requested_scope"], owner_session_id),
                    )
                    connection.execute(
                        "INSERT INTO permission_grants "
                        "(id,scope,session_id,granted_at,granted_by,source_run_id,source_request_id,revoked_at) "
                        "VALUES (?,?,?,?,?,?,?,NULL)",
                        (
                            str(uuid.uuid4()),
                            approval["requested_scope"],
                            owner_session_id,
                            now,
                            "local_user",
                            run_id,
                            request_id,
                        ),
                    )
                self.record_event(
                    connection,
                    run_id,
                    "run.permission_granted",
                    {
                        "request_id": request_id,
                        "scope": "web.search",
                        "actor": "local_user",
                        "duration": decision if decision in {"always", "session"} else "run",
                    },
                )
            changed = connection.execute(
                "UPDATE runs SET state='queued',updated_at=?,revision=revision+1 "
                "WHERE id=? AND state='waiting_for_approval' AND revision=?",
                (now, run_id, execution_generation),
            ).rowcount
            if changed != 1:
                raise InvalidTransition("Run changed while applying approval response.")
            self.record_event(
                connection,
                run_id,
                "run.state_changed",
                {
                    "from": RunState.WAITING_FOR_APPROVAL.value,
                    "to": RunState.QUEUED.value,
                    "reason": f"approval_{decision}",
                },
            )
        record = self.get_run(run_id)
        assert record is not None
        return record

    def respond_run_clarification(
        self,
        run_id: str,
        *,
        request_id: str,
        execution_generation: int,
        answer: str,
    ) -> dict[str, Any]:
        """Persist one owner answer and atomically queue the paused run for recovery."""
        answer = answer.strip()
        if not request_id or len(request_id) > 128 or not answer or len(answer) > 10_000:
            raise ValueError("Clarification response is missing or exceeds its limit.")
        with self._connection() as connection:
            connection.execute("BEGIN IMMEDIATE")
            run = connection.execute(
                "SELECT state,revision FROM runs WHERE id=?", (run_id,)
            ).fetchone()
            if run is None:
                raise KeyError(run_id)
            if run["state"] != RunState.WAITING_FOR_APPROVAL.value:
                raise InvalidTransition("Run is not waiting for clarification.")
            request_row = connection.execute(
                "SELECT payload FROM run_events WHERE run_id=? AND event_type='run.clarification_requested' "
                "ORDER BY sequence DESC LIMIT 1",
                (run_id,),
            ).fetchone()
            if request_row is None:
                raise InvalidTransition("Run has no pending clarification request.")
            request = json.loads(request_row["payload"])
            if request.get("request_id") != request_id:
                raise InvalidTransition("Clarification request is no longer pending.")
            if request.get("execution_generation") != execution_generation:
                raise InvalidTransition("Clarification response belongs to a stale run generation.")
            choices = request.get("choices", [])
            if choices and answer.casefold() not in {str(choice).casefold() for choice in choices}:
                raise ValueError("Answer must match one of the offered clarification choices.")
            if connection.execute(
                "SELECT 1 FROM run_events WHERE run_id=? AND event_type='run.clarification_responded' "
                "AND json_extract(payload,'$.request_id')=? LIMIT 1",
                (run_id, request_id),
            ).fetchone():
                raise InvalidTransition("Clarification request has already been answered.")
            call_id = str(request["call_id"])
            result = {"status": "answered", "answer": answer}
            changed = connection.execute(
                "UPDATE tool_calls SET state='completed',result=?,updated_at=? "
                "WHERE run_id=? AND provider_call_id=? AND tool_name='run.request_clarification' AND state='intended'",
                (json.dumps(result, ensure_ascii=False), utc_now(), run_id, call_id),
            ).rowcount
            if changed != 1:
                raise InvalidTransition("Clarification tool call is missing or already resolved.")
            self.record_event(
                connection, run_id, "tool.completed", {"call_id": call_id, "internal": False}
            )
            self.record_event(
                connection,
                run_id,
                "run.clarification_responded",
                {
                    "request_id": request_id,
                    "call_id": call_id,
                    "execution_generation": int(request["execution_generation"]),
                },
            )
            now = utc_now()
            changed = connection.execute(
                "UPDATE runs SET state='queued',updated_at=?,revision=revision+1 "
                "WHERE id=? AND state='waiting_for_approval' AND revision=?",
                (now, run_id, run["revision"]),
            ).rowcount
            if changed != 1:
                raise InvalidTransition("Run changed while applying clarification response.")
            self.record_event(
                connection,
                run_id,
                "run.state_changed",
                {
                    "from": RunState.WAITING_FOR_APPROVAL.value,
                    "to": RunState.QUEUED.value,
                    "reason": "clarification_answered",
                },
            )
        record = self.get_run(run_id)
        assert record is not None
        return record

    def record_tool_result(
        self,
        run_id: str,
        token: str,
        call_id: str,
        result: dict[str, Any],
        *,
        internal: bool = False,
    ) -> None:
        """Commit result and its event together while the worker still holds its lease."""
        with self._connection() as connection:
            connection.execute("BEGIN IMMEDIATE")
            self.require_lease(connection, run_id, token)
            internal = (
                internal
                or self.internal_tools
                or connection.execute(
                    "SELECT 1 FROM run_events WHERE run_id=? AND event_type='tool.intended' "
                    "AND json_extract(payload,'$.call_id')=? AND json_extract(payload,'$.internal')=1",
                    (run_id, call_id),
                ).fetchone()
                is not None
            )
            changed = connection.execute(
                "UPDATE tool_calls SET state = 'completed', result = ?, updated_at = ? "
                "WHERE provider_call_id = ? AND run_id = ? AND state = 'intended'",
                (json.dumps(result), utc_now(), call_id, run_id),
            ).rowcount
            if changed != 1:
                raise ValueError("Tool call is missing or already resolved.")
            self.record_event(
                connection, run_id, "tool.completed", {"call_id": call_id, "internal": internal}
            )

    def record_tool_failure(
        self, run_id: str, token: str, call_id: str, *, code: str, message: str
    ) -> dict[str, Any]:
        """Resolve a known pre-effect failure; never use for an ambiguous external effect."""
        result: dict[str, Any] = {
            "ok": False,
            "effect": "not_started",
            "error": {"code": code, "message": message},
        }
        with self.connection() as connection:
            connection.execute("BEGIN IMMEDIATE")
            self.require_lease(connection, run_id, token)
            if connection.execute(
                "SELECT 1 FROM run_events WHERE run_id=? AND event_type='tool.executing' AND json_extract(payload,'$.call_id')=? LIMIT 1",
                (run_id, call_id),
            ).fetchone():
                raise ValueError("Effect may have started; destination reconciliation is required.")
            changed = connection.execute(
                "UPDATE tool_calls SET state='failed',result=?,error=?,updated_at=? WHERE run_id=? AND provider_call_id=? AND state='intended'",
                (json.dumps(result), json.dumps(result["error"]), utc_now(), run_id, call_id),
            ).rowcount
            if changed != 1:
                raise ValueError("Tool call is missing or already resolved.")
            self.record_event(
                connection,
                run_id,
                "tool.failed",
                {
                    "call_id": call_id,
                    "internal": self.internal_tools,
                    "effect": "not_started",
                    "code": code,
                },
            )
        return result

    def record_tool_failure_batch(
        self,
        run_id: str,
        token: str,
        calls: list[tuple[str, str, Any]],
        *,
        code: str,
        message: str,
    ) -> list[dict[str, Any]]:
        """Close a bounded rejected tool batch and journal every call atomically."""
        call_ids = [call_id for call_id, _tool, _arguments in calls]
        if (
            not calls
            or len(calls) > 8
            or len(set(call_ids)) != len(call_ids)
            or any(not call_id or len(call_id) > 128 for call_id in call_ids)
        ):
            raise ValueError("Failed tool batch call identities or size are invalid.")
        now = utc_now()
        results: list[dict[str, Any]] = []
        error = {"code": code, "message": message}
        with self.connection() as connection:
            connection.execute("BEGIN IMMEDIATE")
            self.require_lease(connection, run_id, token)
            for call_id, _tool, _arguments in calls:
                existing = connection.execute(
                    "SELECT 1 FROM tool_calls WHERE run_id=? AND (provider_call_id=? OR idempotency_key=?)",
                    (run_id, call_id, call_id),
                ).fetchone()
                if existing is not None:
                    raise ValueError("Failed tool batch contains a previously used call ID.")
                if connection.execute(
                    "SELECT 1 FROM run_events WHERE run_id=? AND event_type='tool.executing' "
                    "AND json_extract(payload,'$.call_id')=? LIMIT 1",
                    (run_id, call_id),
                ).fetchone():
                    raise ValueError(
                        "Effect may have started; destination reconciliation is required."
                    )
            task_key = (
                f"{run_id}:{self.task_scope.task_id}" if self.task_scope is not None else None
            )
            for call_id, tool, arguments in calls:
                result = {
                    "ok": False,
                    "effect": "not_started",
                    "error": error,
                }
                connection.execute(
                    "INSERT INTO tool_calls (id,task_id,run_id,tool_name,tool_version,arguments,idempotency_key,state,result,error,created_at,updated_at,provider_call_id) "
                    "VALUES (?, ?, ?, ?, '1', ?, ?, 'failed', ?, ?, ?, ?, ?)",
                    (
                        str(uuid.uuid4()),
                        task_key,
                        run_id,
                        tool,
                        json.dumps(arguments, sort_keys=True),
                        call_id,
                        json.dumps(result),
                        json.dumps(error),
                        now,
                        now,
                        call_id,
                    ),
                )
                self.record_event(
                    connection,
                    run_id,
                    "tool.intended",
                    {"call_id": call_id, "tool": tool, "internal": self.internal_tools},
                )
                self.record_event(
                    connection,
                    run_id,
                    "tool.failed",
                    {
                        "call_id": call_id,
                        "internal": self.internal_tools,
                        "effect": "not_started",
                        "code": code,
                    },
                )
                results.append(result)
        return results

    def record_tool_reconciled_not_applied(
        self, run_id: str, token: str, call_id: str, *, message: str
    ) -> dict[str, Any]:
        """Resolve an interrupted workspace write after owner review and state verification."""
        result: dict[str, Any] = {
            "ok": False,
            "effect": "not_applied_after_review",
            "error": {"code": "write_reconciled_not_applied", "message": message},
        }
        with self.connection() as connection:
            connection.execute("BEGIN IMMEDIATE")
            self.require_lease(connection, run_id, token)
            intended = connection.execute(
                "SELECT json_extract(payload,'$.internal') AS internal FROM run_events "
                "WHERE run_id=? AND event_type='tool.intended' "
                "AND json_extract(payload,'$.call_id')=? LIMIT 1",
                (run_id, call_id),
            ).fetchone()
            internal = intended is not None and intended["internal"] == 1
            changed = connection.execute(
                "UPDATE tool_calls SET state='failed',result=?,error=?,updated_at=? "
                "WHERE run_id=? AND provider_call_id=? AND state='intended' "
                "AND tool_name IN ('workspace.write_file','workspace.create_file','workspace.delete_file')",
                (json.dumps(result), json.dumps(result["error"]), utc_now(), run_id, call_id),
            ).rowcount
            if changed != 1:
                raise ValueError("Workspace write is missing or already resolved.")
            self.record_event(
                connection,
                run_id,
                "tool.failed",
                {
                    "call_id": call_id,
                    "internal": internal,
                    "effect": "not_applied_after_review",
                    "code": "write_reconciled_not_applied",
                },
            )
            self.record_event(
                connection,
                run_id,
                "tool.reconciled",
                {
                    "call_id": call_id,
                    "resolution": "not_applied_after_workspace_review",
                    "internal": internal,
                },
            )
        return result

    def _discard_interrupted_git_artifact(
        self,
        connection: sqlite3.Connection,
        run_id: str,
        call_id: str,
        tool_name: str,
        arguments: dict[str, Any],
    ) -> bool:
        operation = tool_name.removeprefix("git.")
        if operation not in {"status", "diff", "staged_diff", "branch", "log"}:
            return False
        filename = arguments.get("artifact_filename")
        if not isinstance(filename, str) or not filename.endswith(".git-output.txt"):
            return False
        identity = filename.removesuffix(".git-output.txt")
        try:
            if str(uuid.UUID(identity)) != identity:
                return False
        except ValueError:
            return False

        root = (self.path.parent / "artifacts").resolve()
        artifact_path = root / filename
        artifact = connection.execute(
            "SELECT id,run_id,provenance FROM artifacts WHERE storage_key=?",
            (filename,),
        ).fetchall()
        if len(artifact) > 1 or artifact_path.is_symlink():
            return False
        if artifact and (
            artifact[0]["run_id"] != run_id
            or artifact[0]["provenance"] != f"git.{operation}:{call_id}"
        ):
            return False
        if artifact_path.exists():
            try:
                if not artifact_path.is_file() or not artifact_path.resolve(
                    strict=True
                ).is_relative_to(root):
                    return False
                artifact_path.unlink()
            except OSError:
                return False
        for row in artifact:
            connection.execute("DELETE FROM artifacts WHERE id=? AND run_id=?", (row["id"], run_id))
            self.record_event(
                connection,
                run_id,
                "artifact.discarded",
                {"artifact_id": row["id"], "call_id": call_id, "reason": "interrupted_git_read"},
            )
        return True

    def resolve_interrupted_reads(self, run_id: str, token: str) -> list[str]:
        """Close read-only intents without replaying them or assuming any write failed."""
        resolved: list[str] = []
        with self.connection() as connection:
            connection.execute("BEGIN IMMEDIATE")
            self.require_lease(connection, run_id, token)
            proposals: dict[str, str] = {}
            placeholders = ",".join("?" for _ in SAFE_READ_TOOL_VERSIONS)
            rows = connection.execute(
                f"SELECT provider_call_id,tool_name,tool_version,arguments FROM tool_calls WHERE run_id=? AND state='intended' AND tool_name IN ({placeholders})",
                (run_id, *SAFE_READ_TOOL_VERSIONS),
            ).fetchall()
            if not rows:
                return []
            internal_intents: set[str] = set()
            for event in connection.execute(
                "SELECT event_type,payload FROM run_events WHERE run_id=? AND event_type IN ('model.message','tool.intended') ORDER BY sequence",
                (run_id,),
            ):
                payload = json.loads(event["payload"])
                if event["event_type"] == "model.message":
                    for call in payload.get("message", {}).get("tool_calls", []):
                        proposals[call["id"]] = call["function"]["name"]
                elif payload.get("internal") is True:
                    internal_intents.add(payload["call_id"])
            for row in rows:
                call_id = row["provider_call_id"]
                if not _is_safe_read_intent(
                    row["tool_name"], row["tool_version"], row["arguments"]
                ):
                    continue
                arguments = cast(dict[str, Any], json.loads(row["arguments"]))
                if row["tool_name"].startswith(
                    "git."
                ) and not self._discard_interrupted_git_artifact(
                    connection, run_id, call_id, row["tool_name"], arguments
                ):
                    continue
                if row["tool_name"] == "mcp.call":
                    if arguments.get("tool") != proposals.get(call_id):
                        continue
                    internal = call_id in internal_intents
                else:
                    expected_names = SAFE_READ_PROPOSALS[row["tool_name"]]
                    internal = (
                        call_id in internal_intents or proposals.get(call_id) not in expected_names
                    )
                result = {
                    "ok": False,
                    "effect": "read_only",
                    "error": {
                        "code": "interrupted_read",
                        "message": "This read-only operation has no saved result. Request a fresh read if needed; no previous contents are assumed.",
                    },
                }
                connection.execute(
                    "UPDATE tool_calls SET state='failed',result=?,error=?,updated_at=? WHERE run_id=? AND provider_call_id=? AND state='intended'",
                    (json.dumps(result), json.dumps(result["error"]), utc_now(), run_id, call_id),
                )
                self.record_event(
                    connection,
                    run_id,
                    "tool.failed",
                    {
                        "call_id": call_id,
                        "internal": internal,
                        "effect": "read_only",
                        "code": "interrupted_read",
                    },
                )
                resolved.append(call_id)
        return resolved

    def commit_run_review(
        self, run_id: str, token: str, *, revision: int, accepted: bool, review: dict[str, Any]
    ) -> dict[str, Any]:
        with self.connection() as connection:
            connection.execute("BEGIN IMMEDIATE")
            self.require_lease(connection, run_id, token)
            run = connection.execute(
                "SELECT state,revision FROM runs WHERE id=?", (run_id,)
            ).fetchone()
            if run["state"] != "verifying" or run["revision"] != revision:
                raise ValueError("Run changed; reload the candidate before reviewing.")
            if accepted:
                if connection.execute(
                    "SELECT 1 FROM tasks WHERE run_id=? AND status!='completed' LIMIT 1", (run_id,)
                ).fetchone():
                    raise ValueError(
                        "Every specialist task must be completed before accepting this run."
                    )
                if connection.execute(
                    "SELECT 1 FROM tool_calls WHERE run_id=? AND state='intended' LIMIT 1",
                    (run_id,),
                ).fetchone():
                    raise ValueError(
                        "Uncertain tool actions require reconciliation before acceptance."
                    )
                from xaa.runtime.project_validation import validation_required

                if validation_required(self, run_id):
                    selected = review.get("validation_call_ids", [])
                    validation_hash = review.get("validation_snapshot_sha256")
                    if (
                        not selected
                        or not validation_hash
                        or any(not isinstance(item, str) for item in selected)
                    ):
                        raise ValueError("Current integrated-project validation is required.")
                    validated_ids = {
                        row["provider_call_id"]: json.loads(row["result"])
                        for row in connection.execute(
                            "SELECT tc.provider_call_id,tc.result FROM tool_calls tc JOIN run_events e ON e.run_id=tc.run_id AND e.event_type='execution.reserved' AND json_extract(e.payload,'$.call_id')=tc.provider_call_id WHERE tc.run_id=? AND tc.task_id IS NULL AND tc.state='completed' AND tc.tool_name='workspace.run_command' AND tc.tool_version='1' AND json_extract(e.payload,'$.purpose')='project_validation'",
                            (run_id,),
                        )
                    }
                    if any(
                        item not in validated_ids
                        or not validated_ids[item].get("succeeded")
                        or validated_ids[item].get("snapshot_sha256") != validation_hash
                        for item in selected
                    ):
                        raise ValueError("Selected project validation is unavailable or stale.")
                    from xaa.runtime.task_commands import verify_command_output

                    for item in selected:
                        verify_command_output(self, run_id, validated_ids[item])
            else:
                self._stop_specialists(connection, run_id, "parent_rejected", cancel=True)
            state = "completed" if accepted else "failed"
            self.record_event(
                connection,
                run_id,
                "run.reviewed",
                {"actor": "local-user", **review, "state": state},
            )
            connection.execute(
                "UPDATE runs SET state=?,revision=revision+1,updated_at=? WHERE id=?",
                (state, utc_now(), run_id),
            )
            connection.execute(
                "UPDATE docker_sessions SET state='stopping',updated_at=? WHERE run_id=? "
                "AND state NOT IN ('closed','unknown','stopping')",
                (utc_now(), run_id),
            )
            self.record_event(
                connection,
                run_id,
                "run.state_changed",
                {
                    "from": "verifying",
                    "to": state,
                    "reason": "user_review_accepted" if accepted else "user_review_rejected",
                },
            )
        result = self.get_run(run_id)
        assert result is not None
        return result

    def unresolved_tool_calls(self, run_id: str) -> list[dict[str, Any]]:
        """Return intents requiring destination reconciliation after an interrupted execution."""
        with self._connection() as connection:
            rows = connection.execute(
                "SELECT * FROM tool_calls WHERE run_id = ? AND state = 'intended' ORDER BY created_at",
                (run_id,),
            ).fetchall()
        calls: list[dict[str, Any]] = []
        for row in rows:
            try:
                arguments = json.loads(row["arguments"])
                if not isinstance(arguments, dict):
                    arguments = {}
                    arguments_invalid = True
                else:
                    arguments_invalid = row["tool_name"] in {
                        "workspace.create_file",
                        "workspace.write_file",
                        "workspace.delete_file",
                    } and not _is_reconcilable_workspace_write(
                        row["tool_name"], row["tool_version"], row["arguments"]
                    )
            except (TypeError, json.JSONDecodeError):
                arguments = {}
                arguments_invalid = True
            calls.append(
                {
                    **dict(row),
                    "id": row["provider_call_id"],
                    "arguments": arguments,
                    "arguments_invalid": arguments_invalid,
                }
            )
        return calls

    def mcp_reconciliation_items(self, run_id: str) -> list[dict[str, Any]]:
        """List ambiguous MCP writes without exposing their arguments or returned content."""
        with self.connection() as connection:
            rows = connection.execute(
                "SELECT provider_call_id,arguments,result,updated_at FROM tool_calls "
                "WHERE run_id=? AND tool_name='mcp.call' AND state='completed' "
                "ORDER BY created_at",
                (run_id,),
            ).fetchall()
        items: list[dict[str, Any]] = []
        for row in rows:
            result = json.loads(row["result"] or "{}")
            status = result.get("status")
            if status not in {"unknown_outcome", "cancelled_unknown_outcome"}:
                continue
            arguments = json.loads(row["arguments"])
            items.append(
                {
                    "call_id": row["provider_call_id"],
                    "tool": arguments.get("tool", "MCP tool"),
                    "status": status,
                    "updated_at": row["updated_at"],
                }
            )
        return items

    def reconcile_mcp_outcome(self, run_id: str, call_id: str, resolution: str) -> bool:
        """Record owner inspection of an ambiguous MCP write; never replay the call."""
        if resolution not in {"applied", "not_applied"}:
            raise ValueError("Choose applied or not_applied.")
        with self._connection() as connection:
            connection.execute("BEGIN IMMEDIATE")
            run = connection.execute(
                "SELECT state,lease_expires_at FROM runs WHERE id=?", (run_id,)
            ).fetchone()
            if run is None:
                raise KeyError(run_id)
            if run["state"] in {"planning", "running", "verifying", "waiting_for_approval"} and (
                run["lease_expires_at"] is not None and run["lease_expires_at"] > utc_now()
            ):
                raise ValueError("The run is active; wait for it to stop before reconciling.")
            row = connection.execute(
                "SELECT arguments,result FROM tool_calls WHERE run_id=? AND provider_call_id=? "
                "AND tool_name='mcp.call' AND state='completed'",
                (run_id, call_id),
            ).fetchone()
            if row is None:
                return False
            result = json.loads(row["result"] or "{}")
            if result.get("status") not in {"unknown_outcome", "cancelled_unknown_outcome"}:
                return False
            tool = json.loads(row["arguments"]).get("tool", "MCP tool")
            reviewed = {
                "status": f"owner_confirmed_{resolution}",
                "trust": "owner_reviewed_external_effect",
                "tool": tool,
                "instruction": (
                    "The owner inspected the external system and confirmed whether the effect "
                    "occurred. Do not repeat the original call automatically."
                ),
            }
            connection.execute(
                "UPDATE tool_calls SET result=?,updated_at=? WHERE run_id=? AND provider_call_id=? "
                "AND state='completed'",
                (json.dumps(reviewed), utc_now(), run_id, call_id),
            )
            self.record_event(
                connection,
                run_id,
                "mcp.effect_reconciled",
                {"call_id": call_id, "tool": tool, "resolution": resolution},
            )
            return True

    def conversation_messages(self, run_id: str) -> list[dict[str, Any]]:
        """Replay persisted model messages and confirmed results in event order."""
        messages: list[dict[str, Any]] = []
        with self._connection() as connection:
            events = self.list_events(run_id)
            private_call_ids = {
                event["payload"].get("call_id")
                for event in events
                if event["event_type"] == "tool.intended"
                and event["payload"].get("internal") is True
            }
            for event in events:
                if event["event_type"] == "model.message":
                    message = public_assistant_message(event["payload"]["message"])
                    calls = message.get("tool_calls")
                    if isinstance(calls, list):
                        public_calls: list[dict[str, Any]] = []
                        for raw_call in cast(list[Any], calls):
                            if not isinstance(raw_call, dict):
                                continue
                            call = cast(dict[str, Any], raw_call)
                            if call.get("id") not in private_call_ids:
                                public_calls.append(call)
                        if public_calls:
                            message["tool_calls"] = public_calls
                        else:
                            message.pop("tool_calls", None)
                    if message.get("content") or message.get("tool_calls"):
                        messages.append(message)
                elif event["event_type"] in {
                    "verification.feedback",
                    "execution.resume_feedback",
                    "model.answer_requested",
                    "model.response_requested",
                    "run.steer_applied",
                }:
                    payload = cast(dict[str, Any], event["payload"])
                    message_value = payload.get("message")
                    if not isinstance(message_value, dict):
                        continue
                    message = cast(dict[str, Any], message_value)
                    content = message.get("content")
                    if message.get("role") != "user" or not isinstance(content, str):
                        continue
                    if event["event_type"] == "run.steer_applied":
                        message = {"role": "user", "content": content}
                    messages.append(message)
                elif event["event_type"] in {"tool.completed", "tool.failed"}:
                    call_id = event["payload"]["call_id"]
                    internal = event["payload"].get("internal")
                    if (
                        call_id in private_call_ids
                        or internal is True
                        or (
                            internal is None
                            and (call_id.startswith("verification-") or call_id.endswith(":source"))
                        )
                    ):
                        continue
                    row = connection.execute(
                        "SELECT result FROM tool_calls WHERE run_id = ? AND provider_call_id = ? AND state IN ('completed','failed')",
                        (run_id, call_id),
                    ).fetchone()
                    if row is None:
                        raise ValueError("Confirmed tool event is missing its result record.")
                    messages.append(
                        {"role": "tool", "tool_call_id": call_id, "content": row["result"]}
                    )
        return messages

    def token_usage(self, run_id: str) -> dict[str, int]:
        return self.token_usage_from_events(self.list_events(run_id))

    @staticmethod
    def token_usage_from_events(events: list[dict[str, Any]]) -> dict[str, int]:
        """Aggregate measured and unmeasured inference usage from one event stream."""
        totals = {
            "prompt_tokens": 0,
            "completion_tokens": 0,
            "total_tokens": 0,
            "unmeasured_calls": 0,
        }
        parent_attempts = {
            event["payload"]["inference_id"]
            for event in events
            if event["event_type"] == "model.inference.started"
        }
        parent_answers = {
            event["payload"].get("inference_id")
            for event in events
            if event["event_type"]
            in {
                "model.message",
                "model.incomplete",
                "mcp.sampling.completed",
                "mcp.sampling.failed",
            }
        }
        diagnostic_attempts = {
            event["payload"]["inference_id"]
            for event in events
            if event["event_type"] == "diagnostic.inference.started"
        }
        diagnostic_answers = {
            event["payload"]["inference_id"]
            for event in events
            if event["event_type"] == "diagnostic.inference.completed"
        }
        child_attempts = sum(event["event_type"] == "task.inference.started" for event in events)
        child_answers = sum(
            event["event_type"] in {"task.model.message", "task.model.incomplete"}
            for event in events
        )
        totals["unmeasured_calls"] = (
            len(diagnostic_attempts - diagnostic_answers)
            + len(parent_attempts - parent_answers)
            + max(0, child_attempts - child_answers)
        )
        for event in events:
            if event["event_type"] not in {
                "model.message",
                "model.incomplete",
                "task.model.message",
                "task.model.incomplete",
                "diagnostic.inference.completed",
                "mcp.sampling.completed",
                "mcp.sampling.failed",
            }:
                continue
            usage = event["payload"].get("usage")
            if usage is None:
                totals["unmeasured_calls"] += 1
            else:
                for key in ("prompt_tokens", "completion_tokens", "total_tokens"):
                    totals[key] += usage[key]
        return totals

    def usage_report(self, run_id: str) -> dict[str, int]:
        # One event snapshot keeps measured usage and holds consistent across release.
        events = self.list_events(run_id)
        measured = self.token_usage_from_events(events)
        answered = {
            event["payload"].get("inference_id")
            for event in events
            if event["event_type"]
            in {
                "model.message",
                "model.incomplete",
                "task.model.message",
                "task.model.incomplete",
                "diagnostic.inference.completed",
                "mcp.sampling.completed",
                "mcp.sampling.failed",
            }
            and event["payload"].get("usage") is not None
        }
        pending = [
            event["payload"]
            for event in events
            if event["event_type"] == "tokens.reserved"
            and event["payload"]["inference_id"] not in answered
        ]
        return {
            **measured,
            "inference_attempts": sum(
                event["event_type"] in {"model.inference.started", "task.inference.started"}
                or event["event_type"] in {"model.message", "model.incomplete"}
                and event["payload"].get("inference_id") is None
                for event in events
            ),
            "outstanding_reserved_tokens": sum(hold["reserved_tokens"] for hold in pending),
            "outstanding_reservations": len(pending),
        }

    def reserve_tokens(
        self,
        run_id: str,
        token: str,
        inference_id: str,
        prompt_tokens: int,
        output_tokens: int,
        *,
        task_id: str | None = None,
        task_token: str | None = None,
    ) -> None:
        """Persist a count-plus-output hold; measured durable answers release it implicitly."""
        if (
            type(prompt_tokens) is not int
            or prompt_tokens < 0
            or type(output_tokens) is not int
            or output_tokens < 1
        ):
            raise ValueError("Invalid token reservation.")
        with self.connection() as connection:
            connection.execute("BEGIN IMMEDIATE")
            self.require_lease(connection, run_id, token)
            events = self.list_events(run_id)
            start = next(
                (
                    event
                    for event in events
                    if event["event_type"]
                    in {
                        "model.inference.started",
                        "task.inference.started",
                        "diagnostic.inference.started",
                    }
                    and event["payload"].get("inference_id") == inference_id
                ),
                None,
            )
            if start is None:
                raise ValueError("Reservation requires a durable inference attempt.")
            if task_id is None and start["event_type"] == "task.inference.started":
                raise ValueError("A specialist inference reservation requires its task identity.")
            if task_id is not None and (
                start["event_type"] != "task.inference.started"
                or start["payload"].get("task_id") != task_id
            ):
                raise ValueError("Specialist reservation must match its started task inference.")
            holds = [e["payload"] for e in events if e["event_type"] == "tokens.reserved"]
            if any(h["inference_id"] == inference_id for h in holds):
                raise ValueError("Inference already has a token reservation.")
            answered = {
                e["payload"].get("inference_id")
                for e in events
                if e["event_type"]
                in {
                    "model.message",
                    "model.incomplete",
                    "task.model.message",
                    "task.model.incomplete",
                    "diagnostic.inference.completed",
                    "mcp.sampling.completed",
                    "mcp.sampling.failed",
                }
                and e["payload"].get("usage") is not None
            }
            if inference_id in answered:
                raise ValueError("Inference already answered.")
            pending = [h for h in holds if h["inference_id"] not in answered]
            usage = self.token_usage(run_id)
            run = self.get_run(run_id)
            assert run is not None
            limit = run["limits"]["max_total_tokens"]
            amount = prompt_tokens + output_tokens
            mandatory_reservations = run["limits"].get("pre_inference_token_reservations") is True
            if limit is not None and (
                (usage["unmeasured_calls"] > 1 + len(pending) and not mandatory_reservations)
                or usage["total_tokens"] + sum(h["reserved_tokens"] for h in pending) + amount
                > limit
            ):
                raise TokenBudgetExceeded(
                    "Counted prompt and output allowance exceed remaining token budget."
                )
            if task_id is not None:
                row = connection.execute(
                    "SELECT tasks.budgets FROM tasks JOIN task_leases ON tasks.id=task_leases.task_id "
                    "WHERE tasks.id=? AND tasks.status='running' AND task_leases.token=? AND task_leases.expires_at>?",
                    (f"{run_id}:{task_id}", task_token, utc_now()),
                ).fetchone()
                if row is None:
                    raise LeaseLost("Specialist reservation lost ownership.")
                own_limit = json.loads(row[0]).get("max_total_tokens")
                own_total = sum(
                    e["payload"]["usage"]["total_tokens"]
                    for e in events
                    if e["event_type"] in {"task.model.message", "task.model.incomplete"}
                    and e["payload"].get("task_id") == task_id
                    and e["payload"].get("usage") is not None
                )
                own_pending = sum(
                    h["reserved_tokens"] for h in pending if h.get("task_id") == task_id
                )
                if own_limit is not None and own_total + own_pending + amount > own_limit:
                    raise TokenBudgetExceeded(
                        "Specialist counted request exceeds its remaining token allowance."
                    )
            self.record_event(
                connection,
                run_id,
                "tokens.reserved",
                {
                    "inference_id": inference_id,
                    "task_id": task_id,
                    "prompt_tokens": prompt_tokens,
                    "max_output_tokens": output_tokens,
                    "reserved_tokens": amount,
                },
            )

    def check_token_budget(self, run_id: str, token: str, *, before_inference: bool) -> None:
        """Gate work on measured usage or exact durable holds.

        Without mandatory reservations, in-flight/unknown usage fails closed. With
        mandatory reservations, holds account for concurrent requests before their
        responses are measured. Equality permits an admitted request's tools, but no
        subsequent inference. Never refunds attempts.
        """
        with self.connection() as connection:
            self.require_lease(connection, run_id, token)
        run = self.get_run(run_id)
        assert run is not None
        limit = run["limits"]["max_total_tokens"]
        if limit is None:
            return
        if run["limits"].get("pre_inference_token_reservations") is True:
            usage = self.usage_report(run_id)
            accounted = usage["total_tokens"] + usage["outstanding_reserved_tokens"]
            if (
                usage["unmeasured_calls"]
                or accounted > limit
                or (before_inference and accounted == limit)
            ):
                raise TokenBudgetExceeded(
                    "Token threshold reached or reserved allowance exhausted."
                )
            return
        usage = self.token_usage(run_id)
        if (
            usage["unmeasured_calls"]
            or usage["total_tokens"] > limit
            or (before_inference and usage["total_tokens"] == limit)
        ):
            raise TokenBudgetExceeded("Token threshold reached or usage is unknown.")

    def recover_abandoned_runs(self) -> list[str]:
        """Recover only expired ownership periods and return dispatchable queued IDs."""
        with self._connection() as connection:
            connection.execute("BEGIN IMMEDIATE")
            now = utc_now()
            abandoned = connection.execute(
                "SELECT id,mode,workspace FROM runs WHERE state IN ('planning', 'running') "
                "AND (lease_owner IS NULL OR lease_expires_at <= ?)",
                (now,),
            ).fetchall()
            for row in abandoned:
                run_id = row["id"]
                interrupted = self._stop_specialists(
                    connection, run_id, "parent_worker_lost_reconciliation_required"
                )
                unresolved = connection.execute(
                    "SELECT provider_call_id,tool_name,tool_version,arguments FROM tool_calls "
                    "WHERE run_id = ? AND state = 'intended'",
                    (run_id,),
                ).fetchall()
                workspace_writes_authorized = row["mode"] in {
                    "workspace",
                    "authorized_automation",
                } and bool(row["workspace"])
                recoverable_intents = all(
                    _is_safe_read_intent(item["tool_name"], item["tool_version"], item["arguments"])
                    or (
                        workspace_writes_authorized
                        and _is_reconcilable_workspace_write(
                            item["tool_name"], item["tool_version"], item["arguments"]
                        )
                    )
                    or _has_reconcilable_command_launch(connection, run_id, item)
                    for item in unresolved
                )
                has_unresolved = bool(unresolved)
                must_block = (has_unresolved and not recoverable_intents) or interrupted
                destination = "blocked" if must_block else "queued"
                reason = (
                    "tool_reconciliation_required"
                    if must_block
                    else "filesystem_reconciliation"
                    if has_unresolved
                    else "expired_worker"
                )
                connection.execute(
                    "UPDATE runs SET state = ?, lease_owner = NULL, lease_expires_at = NULL, "
                    "updated_at = ?, revision = revision + 1 WHERE id = ?",
                    (destination, now, run_id),
                )
                self.record_event(
                    connection,
                    run_id,
                    "run.recovered",
                    {
                        "state": destination,
                        "reason": reason,
                    },
                )
            rows = connection.execute(
                "SELECT id FROM runs WHERE state = 'queued' AND (model IS NOT NULL OR EXISTS ("
                "SELECT 1 FROM tool_calls WHERE tool_calls.run_id=runs.id "
                "AND tool_calls.tool_name='workspace.run_command' AND tool_calls.state='intended')) "
                "AND (lease_owner IS NULL OR lease_expires_at <= ?)",
                (now,),
            ).fetchall()
            return [row["id"] for row in rows]
