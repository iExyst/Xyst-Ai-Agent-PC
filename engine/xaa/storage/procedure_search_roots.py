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
MAX_PROCEDURE_SEARCH_CATALOG_BYTES = 512 * 1024
MAX_PROCEDURE_SOURCE_FINGERPRINTS = 64


class ProcedureSearchRoot(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    id: str
    root_path: str
    created_at: str
    root_kind: Literal["external", "creation_directory"] = "external"


class ProcedureSearchRootScan(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    root_id: str
    root_path: str
    scanned_at: str
    catalog: dict[str, Any]
    catalog_sha256: str
    source_fingerprints: dict[str, str] = Field(default_factory=dict)
    root_kind: Literal["external", "creation_directory"] = "external"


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
        return ProcedureSearchRoot(
            id=str(row["id"]),
            root_path=str(row["root_path"]),
            created_at=str(row["created_at"]),
            root_kind=cast(Literal["external", "creation_directory"], str(row["root_kind"])),
        )

    def list(self) -> list[ProcedureSearchRoot]:
        with self.runs.connection() as connection:
            rows = connection.execute(
                "SELECT id,root_path,created_at,root_kind FROM procedure_search_roots "
                "WHERE root_kind='external' ORDER BY root_path COLLATE NOCASE,id"
            ).fetchall()
        return [self._record(row) for row in rows]

    def get(self, identity: str) -> ProcedureSearchRoot | None:
        with self.runs.connection() as connection:
            row = connection.execute(
                "SELECT id,root_path,created_at,root_kind FROM procedure_search_roots WHERE id=?",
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

    def list_scans(self) -> list[ProcedureSearchRootScan]:
        with self.runs.connection() as connection:
            rows = connection.execute(
                "SELECT roots.id,roots.root_path,roots.created_at,roots.root_kind,scans.scanned_at,"
                "scans.catalog_json,scans.catalog_sha256,scans.source_fingerprints_json "
                "FROM procedure_search_roots roots "
                "JOIN procedure_search_root_scans scans ON scans.root_id=roots.id "
                "ORDER BY roots.root_path COLLATE NOCASE,roots.id"
            ).fetchall()
        result: list[ProcedureSearchRootScan] = []
        for row in rows:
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
                        Literal["external", "creation_directory"], str(row["root_kind"])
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
                "SELECT id,root_path,root_kind FROM procedure_search_roots WHERE id=?",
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
        return ProcedureSearchRootScan(
            root_id=identity,
            root_path=root_path,
            scanned_at=scanned_at,
            catalog=catalog,
            catalog_sha256=catalog_sha256,
            source_fingerprints=fingerprints,
            root_kind=cast(Literal["external", "creation_directory"], str(root["root_kind"])),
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
                if existing["root_kind"] != "external":
                    raise ProcedureSearchRootConflict(
                        "That path is already configured as the procedure creation directory."
                    )
                return self._record(existing)
            count = int(
                connection.execute(
                    "SELECT COUNT(*) FROM procedure_search_roots WHERE root_kind='external'"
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
                    "That path is already saved as an external procedure root."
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
            cursor = connection.execute(
                "DELETE FROM procedure_search_roots WHERE id=?", (identity,)
            )
            return cursor.rowcount == 1
