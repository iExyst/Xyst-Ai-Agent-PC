"""Owner-configured external roots used to discover reusable procedures."""

from __future__ import annotations

import os
import sqlite3
from pathlib import Path
from typing import Any
from uuid import uuid4

from pydantic import BaseModel, ConfigDict

from xaa.storage.runs import RunStore, utc_now

MAX_PROCEDURE_SEARCH_ROOTS = 16


class ProcedureSearchRoot(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    id: str
    root_path: str
    created_at: str


class ProcedureSearchRootConflict(ValueError):
    """A requested root conflicts with the bounded saved-root collection."""


class ProcedureSearchRootStore:
    def __init__(self, runs: RunStore) -> None:
        self.runs = runs

    @staticmethod
    def _canonical_root(value: str) -> str:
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
            id=str(row["id"]), root_path=str(row["root_path"]), created_at=str(row["created_at"])
        )

    def list(self) -> list[ProcedureSearchRoot]:
        with self.runs.connection() as connection:
            rows = connection.execute(
                "SELECT id,root_path,created_at FROM procedure_search_roots "
                "ORDER BY root_path COLLATE NOCASE,id"
            ).fetchall()
        return [self._record(row) for row in rows]

    def add(self, value: str) -> ProcedureSearchRoot:
        root_path = self._canonical_root(value)
        with self.runs.connection() as connection:
            connection.execute("BEGIN IMMEDIATE")
            existing = connection.execute(
                "SELECT id,root_path,created_at FROM procedure_search_roots WHERE root_path=?",
                (root_path,),
            ).fetchone()
            if existing is not None:
                return self._record(existing)
            count = int(
                connection.execute("SELECT COUNT(*) FROM procedure_search_roots").fetchone()[0]
            )
            if count >= MAX_PROCEDURE_SEARCH_ROOTS:
                raise ProcedureSearchRootConflict(
                    f"At most {MAX_PROCEDURE_SEARCH_ROOTS} external skill roots can be saved."
                )
            row = {
                "id": str(uuid4()),
                "root_path": root_path,
                "created_at": utc_now(),
            }
            connection.execute(
                "INSERT INTO procedure_search_roots(id,root_path,created_at) VALUES(?,?,?)",
                (row["id"], row["root_path"], row["created_at"]),
            )
        return self._record(row)

    def remove(self, identity: str) -> bool:
        with self.runs.connection() as connection:
            connection.execute("BEGIN IMMEDIATE")
            cursor = connection.execute(
                "DELETE FROM procedure_search_roots WHERE id=?", (identity,)
            )
            return cursor.rowcount == 1
