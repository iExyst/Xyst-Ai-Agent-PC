"""Owner-configured external roots used to discover reusable procedures."""

from __future__ import annotations

import hashlib
import json
import os
import sqlite3
from pathlib import Path, PurePosixPath
from typing import Any, Literal, cast
from uuid import uuid4

from pydantic import BaseModel, ConfigDict, Field

from xaa.storage.runs import RunStore, utc_now

MAX_PROCEDURE_SEARCH_ROOTS = 16
MAX_TRUSTED_PROJECT_SKILL_ROOTS = 64
MAX_PROCEDURE_SEARCH_CATALOG_BYTES = 512 * 1024
MAX_PROCEDURE_SOURCE_FINGERPRINTS = 64


def _is_path_within(candidate: Path, root: Path) -> bool:
    try:
        return os.path.commonpath(
            (os.path.normcase(str(candidate)), os.path.normcase(str(root)))
        ) == os.path.normcase(str(root))
    except ValueError:
        return False


class ProcedureSearchRoot(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    id: str
    root_path: str
    created_at: str
    root_kind: Literal["external", "creation_directory", "trusted_project"] = "external"
    workspace_root: str | None = None


class TrustedProjectSkillRoot(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    id: str
    workspace_root: str
    created_at: str


class ProcedureSearchRootScan(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    root_id: str
    root_path: str
    scanned_at: str
    catalog: dict[str, Any]
    catalog_sha256: str
    source_fingerprints: dict[str, str] = Field(default_factory=dict)
    root_kind: Literal["external", "creation_directory", "trusted_project"] = "external"
    workspace_root: str | None = None


class ProcedureSearchRootConflict(ValueError):
    """A requested root conflicts with the bounded saved-root collection."""


class ProcedureSearchRootStore:
    def __init__(self, runs: RunStore) -> None:
        self.runs = runs

    @staticmethod
    def canonical_root(value: str) -> str:
        try:
            root = Path(value).expanduser().resolve(strict=True)
        except (OSError, RuntimeError) as exc:
            raise ValueError("External skill root must be an accessible directory.") from exc
        if not root.is_dir():
            raise ValueError("External skill root must be an accessible directory.")
        return os.path.normcase(str(root))

    @staticmethod
    def _record(row: sqlite3.Row | dict[str, Any]) -> ProcedureSearchRoot:
        try:
            workspace_root = row["workspace_root"]
        except (IndexError, KeyError):
            workspace_root = None
        root_kind = "trusted_project" if workspace_root is not None else str(row["root_kind"])
        return ProcedureSearchRoot(
            id=str(row["id"]),
            root_path=str(row["root_path"]),
            created_at=str(row["created_at"]),
            root_kind=cast(Literal["external", "creation_directory", "trusted_project"], root_kind),
            workspace_root=str(workspace_root) if workspace_root is not None else None,
        )

    def list(self) -> list[ProcedureSearchRoot]:
        with self.runs.connection() as connection:
            rows = connection.execute(
                "SELECT roots.id,roots.root_path,roots.created_at,roots.root_kind,NULL AS workspace_root "
                "FROM procedure_search_roots roots WHERE roots.root_kind='external' "
                "AND NOT EXISTS(SELECT 1 FROM trusted_project_skill_scan_roots project_scans "
                "WHERE project_scans.root_id=roots.id) ORDER BY roots.root_path COLLATE NOCASE,id"
            ).fetchall()
        return [self._record(row) for row in rows]

    def get(self, identity: str) -> ProcedureSearchRoot | None:
        with self.runs.connection() as connection:
            row = connection.execute(
                "SELECT roots.id,roots.root_path,roots.created_at,roots.root_kind,"
                "projects.workspace_root FROM procedure_search_roots roots "
                "LEFT JOIN trusted_project_skill_scan_roots project_scans "
                "ON project_scans.root_id=roots.id LEFT JOIN trusted_project_skill_roots projects "
                "ON projects.id=project_scans.project_id WHERE roots.id=?",
                (identity,),
            ).fetchone()
        return self._record(row) if row is not None else None

    def has_scans(self) -> bool:
        with self.runs.connection() as connection:
            return bool(
                connection.execute(
                    "SELECT EXISTS(SELECT 1 FROM procedure_search_root_scans)"
                ).fetchone()[0]
            )

    def list_scans(self, *, workspace_root: str | None = None) -> list[ProcedureSearchRootScan]:
        workspace_key: str | None = None
        if workspace_root is not None:
            try:
                workspace_key = self.canonical_root(workspace_root)
            except ValueError:
                workspace_key = None
        with self.runs.connection() as connection:
            rows = connection.execute(
                "SELECT roots.id,roots.root_path,roots.created_at,roots.root_kind,"
                "projects.workspace_root,scans.scanned_at,scans.catalog_json,scans.catalog_sha256,"
                "scans.source_fingerprints_json "
                "FROM procedure_search_roots roots "
                "JOIN procedure_search_root_scans scans ON scans.root_id=roots.id "
                "LEFT JOIN trusted_project_skill_scan_roots project_scans "
                "ON project_scans.root_id=roots.id LEFT JOIN trusted_project_skill_roots projects "
                "ON projects.id=project_scans.project_id "
                "ORDER BY roots.root_path COLLATE NOCASE,roots.id"
            ).fetchall()
        result: list[ProcedureSearchRootScan] = []
        for row in rows:
            project_workspace = row["workspace_root"]
            if project_workspace is not None and project_workspace != workspace_key:
                continue
            encoded = row["catalog_json"]
            if not isinstance(encoded, str):
                continue
            try:
                encoded_bytes = encoded.encode("ascii")
            except UnicodeEncodeError:
                continue
            if hashlib.sha256(encoded_bytes).hexdigest() != str(row["catalog_sha256"]):
                continue
            try:
                catalog: Any = json.loads(encoded)
            except (TypeError, json.JSONDecodeError):
                continue
            if not isinstance(catalog, dict):
                continue
            catalog = cast(dict[str, Any], catalog)
            try:
                fingerprints: Any = json.loads(str(row["source_fingerprints_json"]))
            except (TypeError, json.JSONDecodeError):
                continue
            if not isinstance(fingerprints, dict):
                continue
            fingerprints = cast(dict[str, Any], fingerprints)
            if len(fingerprints) > MAX_PROCEDURE_SOURCE_FINGERPRINTS:
                continue
            if any(
                not isinstance(path, str)
                or not isinstance(digest, str)
                or len(digest) != 64
                or any(character not in "0123456789abcdef" for character in digest)
                for path, digest in fingerprints.items()
            ):
                continue
            result.append(
                ProcedureSearchRootScan(
                    root_id=str(row["id"]),
                    root_path=str(row["root_path"]),
                    scanned_at=str(row["scanned_at"]),
                    catalog=catalog,
                    catalog_sha256=str(row["catalog_sha256"]),
                    source_fingerprints=cast(dict[str, str], fingerprints),
                    root_kind=cast(
                        Literal["external", "creation_directory", "trusted_project"],
                        "trusted_project"
                        if project_workspace is not None
                        else str(row["root_kind"]),
                    ),
                    workspace_root=(
                        str(project_workspace) if project_workspace is not None else None
                    ),
                )
            )
        return result

    def save_scan(
        self,
        identity: str,
        catalog: dict[str, Any],
        *,
        expected_root_path: str | None = None,
        source_fingerprints: dict[str, str] | None = None,
    ) -> ProcedureSearchRootScan:
        encoded = json.dumps(catalog, sort_keys=True, ensure_ascii=True, separators=(",", ":"))
        raw = encoded.encode("ascii")
        if len(raw) > MAX_PROCEDURE_SEARCH_CATALOG_BYTES:
            raise ValueError("External procedure scan metadata exceeds the 512 KiB limit.")
        scanned_at = utc_now()
        catalog_sha256 = hashlib.sha256(raw).hexdigest()
        fingerprints = source_fingerprints or {}
        if len(fingerprints) > MAX_PROCEDURE_SOURCE_FINGERPRINTS:
            raise ValueError("External procedure source fingerprints exceed the 64 skill limit.")
        if any(
            not path
            or len(path) > 1024
            or PurePosixPath(path).is_absolute()
            or "\\" in path
            or PurePosixPath(path).as_posix() != path
            or ".." in PurePosixPath(path).parts
            or len(digest) != 64
            or any(character not in "0123456789abcdef" for character in digest)
            for path, digest in fingerprints.items()
        ):
            raise ValueError("External procedure source fingerprint is invalid.")
        fingerprints_json = json.dumps(
            fingerprints, sort_keys=True, ensure_ascii=True, separators=(",", ":")
        )
        with self.runs.connection() as connection:
            connection.execute("BEGIN IMMEDIATE")
            root = connection.execute(
                "SELECT roots.id,roots.root_path,roots.root_kind,projects.workspace_root "
                "FROM procedure_search_roots roots LEFT JOIN trusted_project_skill_scan_roots "
                "project_scans ON project_scans.root_id=roots.id LEFT JOIN "
                "trusted_project_skill_roots projects ON projects.id=project_scans.project_id "
                "WHERE roots.id=?",
                (identity,),
            ).fetchone()
            if root is None:
                raise KeyError(identity)
            if expected_root_path is not None and str(root["root_path"]) != expected_root_path:
                raise ValueError("Saved procedure root changed while its scan was running.")
            connection.execute(
                "INSERT INTO procedure_search_root_scans(root_id,scanned_at,catalog_json,catalog_sha256,"
                "source_fingerprints_json) VALUES(?,?,?,?,?) ON CONFLICT(root_id) DO UPDATE SET "
                "scanned_at=excluded.scanned_at,catalog_json=excluded.catalog_json,"
                "catalog_sha256=excluded.catalog_sha256,"
                "source_fingerprints_json=excluded.source_fingerprints_json",
                (identity, scanned_at, encoded, catalog_sha256, fingerprints_json),
            )
            root_path = str(root["root_path"])
            workspace_root = root["workspace_root"]
            root_kind = "trusted_project" if workspace_root is not None else str(root["root_kind"])
        return ProcedureSearchRootScan(
            root_id=identity,
            root_path=root_path,
            scanned_at=scanned_at,
            catalog=catalog,
            catalog_sha256=catalog_sha256,
            source_fingerprints=fingerprints,
            root_kind=cast(Literal["external", "creation_directory", "trusted_project"], root_kind),
            workspace_root=str(workspace_root) if workspace_root is not None else None,
        )

    def trust_project_root(self, value: str) -> TrustedProjectSkillRoot:
        """Explicitly trust the selected workspace for read-only project skill discovery."""
        workspace_root = self.canonical_root(value)
        identity = str(uuid4())
        created_at = utc_now()
        with self.runs.connection() as connection:
            connection.execute("BEGIN IMMEDIATE")
            existing = connection.execute(
                "SELECT id,workspace_root,created_at FROM trusted_project_skill_roots "
                "WHERE workspace_root=?",
                (workspace_root,),
            ).fetchone()
            if existing is not None:
                return TrustedProjectSkillRoot(
                    id=str(existing["id"]),
                    workspace_root=str(existing["workspace_root"]),
                    created_at=str(existing["created_at"]),
                )
            count = int(
                connection.execute("SELECT COUNT(*) FROM trusted_project_skill_roots").fetchone()[0]
            )
            if count >= MAX_TRUSTED_PROJECT_SKILL_ROOTS:
                raise ProcedureSearchRootConflict(
                    f"At most {MAX_TRUSTED_PROJECT_SKILL_ROOTS} project roots can be trusted."
                )
            connection.execute(
                "INSERT INTO trusted_project_skill_roots(id,workspace_root,created_at) "
                "VALUES(?,?,?)",
                (identity, workspace_root, created_at),
            )
        return TrustedProjectSkillRoot(
            id=identity, workspace_root=workspace_root, created_at=created_at
        )

    def list_trusted_project_roots(self) -> list[TrustedProjectSkillRoot]:
        with self.runs.connection() as connection:
            rows = connection.execute(
                "SELECT id,workspace_root,created_at FROM trusted_project_skill_roots "
                "ORDER BY workspace_root COLLATE NOCASE,id"
            ).fetchall()
        return [
            TrustedProjectSkillRoot(
                id=str(row["id"]),
                workspace_root=str(row["workspace_root"]),
                created_at=str(row["created_at"]),
            )
            for row in rows
        ]

    def remove_trusted_project_root(self, identity: str) -> bool:
        with self.runs.connection() as connection:
            connection.execute("BEGIN IMMEDIATE")
            root_ids = [
                str(row["root_id"])
                for row in connection.execute(
                    "SELECT project_scans.root_id FROM trusted_project_skill_roots projects "
                    "JOIN trusted_project_skill_scan_roots project_scans "
                    "ON project_scans.project_id=projects.id WHERE projects.id=?",
                    (identity,),
                ).fetchall()
            ]
            if not connection.execute(
                "SELECT 1 FROM trusted_project_skill_roots WHERE id=?", (identity,)
            ).fetchone():
                return False
            for root_id in root_ids:
                connection.execute("DELETE FROM procedure_search_roots WHERE id=?", (root_id,))
            connection.execute("DELETE FROM trusted_project_skill_roots WHERE id=?", (identity,))
        return True

    def project_skill_sources(
        self, identity: str
    ) -> tuple[TrustedProjectSkillRoot, list[tuple[str, str]]] | None:
        """Return existing in-project Hermes skill roots after rejecting links and escapes."""
        project = next(
            (item for item in self.list_trusted_project_roots() if item.id == identity), None
        )
        if project is None:
            return None
        if self.canonical_root(project.workspace_root) != project.workspace_root:
            raise ValueError("Trusted project root changed identity.")
        project_path = Path(project.workspace_root)
        sources: list[tuple[str, str]] = []
        for relative in (".hermes/skills", ".agents/skills"):
            candidate = project_path.joinpath(*relative.split("/"))
            if not candidate.exists():
                continue
            current = project_path
            unsafe = False
            for part in relative.split("/"):
                current = current / part
                is_junction = getattr(current, "is_junction", lambda: False)
                if current.is_symlink() or is_junction():
                    unsafe = True
                    break
            try:
                resolved = candidate.resolve(strict=True)
            except (OSError, RuntimeError):
                continue
            if unsafe or not resolved.is_dir() or not _is_path_within(resolved, project_path):
                continue
            sources.append((relative, os.path.normcase(str(resolved))))
        return project, sources

    def prune_missing_project_skill_sources(self, identity: str, active_subpaths: set[str]) -> None:
        with self.runs.connection() as connection:
            connection.execute("BEGIN IMMEDIATE")
            rows = connection.execute(
                "SELECT project_scans.root_id,project_scans.source_subpath "
                "FROM trusted_project_skill_roots projects JOIN trusted_project_skill_scan_roots "
                "project_scans ON project_scans.project_id=projects.id WHERE projects.id=?",
                (identity,),
            ).fetchall()
            if not connection.execute(
                "SELECT 1 FROM trusted_project_skill_roots WHERE id=?", (identity,)
            ).fetchone():
                raise KeyError(identity)
            for row in rows:
                if str(row["source_subpath"]) not in active_subpaths:
                    connection.execute(
                        "DELETE FROM procedure_search_roots WHERE id=?", (row["root_id"],)
                    )

    def save_project_scan(
        self,
        project_id: str,
        workspace_root: str,
        source_subpath: str,
        root_path: str,
        catalog: dict[str, Any],
        source_fingerprints: dict[str, str],
    ) -> ProcedureSearchRootScan:
        """Persist one trusted project-source scan while keeping it workspace-bound."""
        if source_subpath not in {".hermes/skills", ".agents/skills"}:
            raise ValueError("Trusted project skill source is invalid.")
        canonical_workspace = self.canonical_root(workspace_root)
        canonical_root = self.canonical_root(root_path)
        expected_source = os.path.normcase(
            str(Path(canonical_workspace).joinpath(*source_subpath.split("/")))
        )
        if canonical_root != expected_source:
            raise ValueError("Trusted project skill source changed while its scan was running.")
        if not _is_path_within(Path(canonical_root), Path(canonical_workspace)):
            raise ValueError("Trusted project skill source escapes its workspace.")
        encoded = json.dumps(catalog, sort_keys=True, ensure_ascii=True, separators=(",", ":"))
        raw = encoded.encode("ascii")
        if len(raw) > MAX_PROCEDURE_SEARCH_CATALOG_BYTES:
            raise ValueError("Trusted project skill metadata exceeds the 512 KiB limit.")
        fingerprints_json = json.dumps(
            source_fingerprints, sort_keys=True, ensure_ascii=True, separators=(",", ":")
        )
        if len(source_fingerprints) > MAX_PROCEDURE_SOURCE_FINGERPRINTS or any(
            not path
            or len(path) > 1024
            or PurePosixPath(path).is_absolute()
            or "\\" in path
            or PurePosixPath(path).as_posix() != path
            or ".." in PurePosixPath(path).parts
            or len(digest) != 64
            or any(character not in "0123456789abcdef" for character in digest)
            for path, digest in source_fingerprints.items()
        ):
            raise ValueError("Trusted project source fingerprint is invalid.")
        scanned_at = utc_now()
        catalog_sha256 = hashlib.sha256(raw).hexdigest()
        with self.runs.connection() as connection:
            connection.execute("BEGIN IMMEDIATE")
            project = connection.execute(
                "SELECT workspace_root FROM trusted_project_skill_roots WHERE id=?",
                (project_id,),
            ).fetchone()
            if project is None or str(project["workspace_root"]) != canonical_workspace:
                raise KeyError(project_id)
            existing = connection.execute(
                "SELECT id,root_kind FROM procedure_search_roots WHERE root_path=?",
                (canonical_root,),
            ).fetchone()
            if existing is not None:
                assigned = connection.execute(
                    "SELECT project_id,source_subpath FROM trusted_project_skill_scan_roots "
                    "WHERE root_id=?",
                    (existing["id"],),
                ).fetchone()
                if (
                    assigned is None
                    or str(assigned["project_id"]) != project_id
                    or str(assigned["source_subpath"]) != source_subpath
                ):
                    raise ProcedureSearchRootConflict(
                        "That skill directory is already assigned to another source root."
                    )
                root_id = str(existing["id"])
            else:
                root_id = str(uuid4())
                connection.execute(
                    "INSERT INTO procedure_search_roots(id,root_path,created_at,root_kind) "
                    "VALUES(?,?,?,'external')",
                    (root_id, canonical_root, scanned_at),
                )
                connection.execute(
                    "INSERT INTO trusted_project_skill_scan_roots(root_id,project_id,source_subpath) "
                    "VALUES(?,?,?)",
                    (root_id, project_id, source_subpath),
                )
            connection.execute(
                "INSERT INTO procedure_search_root_scans(root_id,scanned_at,catalog_json,"
                "catalog_sha256,source_fingerprints_json) VALUES(?,?,?,?,?) "
                "ON CONFLICT(root_id) DO UPDATE SET scanned_at=excluded.scanned_at,"
                "catalog_json=excluded.catalog_json,catalog_sha256=excluded.catalog_sha256,"
                "source_fingerprints_json=excluded.source_fingerprints_json",
                (root_id, scanned_at, encoded, catalog_sha256, fingerprints_json),
            )
        return ProcedureSearchRootScan(
            root_id=root_id,
            root_path=canonical_root,
            scanned_at=scanned_at,
            catalog=catalog,
            catalog_sha256=catalog_sha256,
            source_fingerprints=source_fingerprints,
            root_kind="trusted_project",
            workspace_root=canonical_workspace,
        )

    def add(self, value: str) -> ProcedureSearchRoot:
        root_path = self.canonical_root(value)
        with self.runs.connection() as connection:
            connection.execute("BEGIN IMMEDIATE")
            existing = connection.execute(
                "SELECT id,root_path,created_at,root_kind FROM procedure_search_roots WHERE root_path=?",
                (root_path,),
            ).fetchone()
            if existing is not None:
                if (
                    existing["root_kind"] != "external"
                    or connection.execute(
                        "SELECT 1 FROM trusted_project_skill_scan_roots WHERE root_id=?",
                        (existing["id"],),
                    ).fetchone()
                ):
                    raise ProcedureSearchRootConflict(
                        "That path is already configured as another procedure source."
                    )
                return self._record(existing)
            count = int(
                connection.execute(
                    "SELECT COUNT(*) FROM procedure_search_roots roots WHERE roots.root_kind='external' "
                    "AND NOT EXISTS(SELECT 1 FROM trusted_project_skill_scan_roots project_scans "
                    "WHERE project_scans.root_id=roots.id)"
                ).fetchone()[0]
            )
            if count >= MAX_PROCEDURE_SEARCH_ROOTS:
                raise ProcedureSearchRootConflict(
                    f"At most {MAX_PROCEDURE_SEARCH_ROOTS} external skill roots can be saved."
                )
            row = {
                "id": str(uuid4()),
                "root_path": root_path,
                "created_at": utc_now(),
                "root_kind": "external",
            }
            connection.execute(
                "INSERT INTO procedure_search_roots(id,root_path,created_at) VALUES(?,?,?)",
                (row["id"], row["root_path"], row["created_at"]),
            )
        return self._record(row)

    def get_creation_directory(self) -> ProcedureSearchRoot | None:
        with self.runs.connection() as connection:
            row = connection.execute(
                "SELECT id,root_path,created_at,root_kind FROM procedure_search_roots "
                "WHERE root_kind='creation_directory'"
            ).fetchone()
        return self._record(row) if row is not None else None

    def set_creation_directory(self, value: str) -> ProcedureSearchRoot:
        """Persist one configured procedure-creation/search directory without creating it."""
        candidate = Path(value).expanduser()
        if not candidate.is_absolute():
            raise ValueError("Procedure creation directory must be an absolute path.")
        try:
            canonical = os.path.normcase(str(candidate.resolve(strict=False)))
        except (OSError, RuntimeError) as exc:
            raise ValueError("Procedure creation directory could not be resolved safely.") from exc
        if candidate.exists() and not candidate.is_dir():
            raise ValueError("Procedure creation directory must be a directory.")
        identity = "creation-directory"
        created_at = utc_now()
        with self.runs.connection() as connection:
            connection.execute("BEGIN IMMEDIATE")
            collision = connection.execute(
                "SELECT root_kind FROM procedure_search_roots WHERE root_path=? AND id<>?",
                (canonical, identity),
            ).fetchone()
            if collision is not None:
                raise ProcedureSearchRootConflict(
                    "That path is already saved as another procedure source."
                )
            existing = connection.execute(
                "SELECT id,root_path,created_at,root_kind FROM procedure_search_roots WHERE id=?",
                (identity,),
            ).fetchone()
            if existing is None:
                connection.execute(
                    "INSERT INTO procedure_search_roots(id,root_path,created_at,root_kind) "
                    "VALUES(?,?,?,'creation_directory')",
                    (identity, canonical, created_at),
                )
            elif str(existing["root_path"]) != canonical:
                connection.execute(
                    "UPDATE procedure_search_roots SET root_path=?,created_at=? WHERE id=?",
                    (canonical, created_at, identity),
                )
                connection.execute(
                    "DELETE FROM procedure_search_root_scans WHERE root_id=?", (identity,)
                )
            row = connection.execute(
                "SELECT id,root_path,created_at,root_kind FROM procedure_search_roots WHERE id=?",
                (identity,),
            ).fetchone()
        if row is None:
            raise RuntimeError("Procedure creation directory could not be saved.")
        return self._record(row)

    def remove(self, identity: str) -> bool:
        with self.runs.connection() as connection:
            connection.execute("BEGIN IMMEDIATE")
            if connection.execute(
                "SELECT 1 FROM trusted_project_skill_scan_roots WHERE root_id=?", (identity,)
            ).fetchone():
                return False
            cursor = connection.execute(
                "DELETE FROM procedure_search_roots WHERE id=?", (identity,)
            )
            return cursor.rowcount == 1
