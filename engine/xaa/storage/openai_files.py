"""Bounded local storage for the OpenAI-compatible Files API."""

from __future__ import annotations

import hashlib
import re
import sqlite3
import time
from typing import Any
from uuid import uuid4

from xaa.storage.runs import RunStore

MAX_OPENAI_FILE_BYTES = 4 * 1024 * 1024
MAX_OPENAI_FILE_COUNT = 32
MAX_OPENAI_FILES_BYTES = 64 * 1024 * 1024
_FILE_ID = re.compile(r"file-[0-9a-f]{32}\Z")


class OpenAIFileLimitError(ValueError):
    """The local Files API has reached one of its explicit storage bounds."""


def _metadata(row: sqlite3.Row) -> dict[str, Any]:
    return {
        "id": row["id"],
        "object": "file",
        "bytes": row["size_bytes"],
        "created_at": row["created_at"],
        "expires_at": None,
        "filename": row["filename"],
        "purpose": row["purpose"],
        "status": "processed",
    }


class OpenAIFileStore:
    """Persist user_data files in the application database and its backups."""

    def __init__(self, store: RunStore) -> None:
        self.store = store

    def create(self, *, filename: str, media_type: str, content: bytes) -> dict[str, Any]:
        if not 1 <= len(content) <= MAX_OPENAI_FILE_BYTES:
            raise OpenAIFileLimitError("Files must contain between 1 byte and 4 MiB.")
        if (
            not filename
            or len(filename) > 255
            or filename in {".", ".."}
            or any(ord(char) < 32 or ord(char) == 127 for char in filename)
            or "/" in filename
            or "\\" in filename
        ):
            raise ValueError("filename is invalid.")
        identity = "file-" + uuid4().hex
        created_at = int(time.time())
        digest = hashlib.sha256(content).hexdigest()
        with self.store.connection() as connection:
            connection.execute("BEGIN IMMEDIATE")
            totals = connection.execute(
                "SELECT COUNT(*) AS file_count, COALESCE(SUM(size_bytes),0) AS total_bytes "
                "FROM openai_files"
            ).fetchone()
            if totals["file_count"] >= MAX_OPENAI_FILE_COUNT:
                raise OpenAIFileLimitError("The local Files API limit is 32 stored files.")
            if totals["total_bytes"] + len(content) > MAX_OPENAI_FILES_BYTES:
                raise OpenAIFileLimitError("The local Files API storage limit is 64 MiB.")
            connection.execute(
                "INSERT INTO openai_files "
                "(id,filename,media_type,purpose,data,size_bytes,sha256,created_at) "
                "VALUES (?,?,?,'user_data',?,?,?,?)",
                (
                    identity,
                    filename,
                    media_type,
                    sqlite3.Binary(content),
                    len(content),
                    digest,
                    created_at,
                ),
            )
            row = connection.execute(
                "SELECT * FROM openai_files WHERE id=?", (identity,)
            ).fetchone()
        if row is None:
            raise RuntimeError("Stored file could not be retrieved after creation.")
        return _metadata(row)

    def get(self, file_id: str) -> dict[str, Any] | None:
        if not _FILE_ID.fullmatch(file_id):
            return None
        with self.store.connection() as connection:
            row = connection.execute("SELECT * FROM openai_files WHERE id=?", (file_id,)).fetchone()
        return _metadata(row) if row is not None else None

    def content(self, file_id: str) -> tuple[dict[str, Any], bytes] | None:
        if not _FILE_ID.fullmatch(file_id):
            return None
        with self.store.connection() as connection:
            row = connection.execute("SELECT * FROM openai_files WHERE id=?", (file_id,)).fetchone()
        if row is None:
            return None
        data = bytes(row["data"])
        if len(data) != row["size_bytes"] or hashlib.sha256(data).hexdigest() != row["sha256"]:
            raise RuntimeError("Stored file integrity check failed.")
        return _metadata(row), data

    def delete(self, file_id: str) -> bool:
        if not _FILE_ID.fullmatch(file_id):
            return False
        with self.store.connection() as connection:
            connection.execute("BEGIN IMMEDIATE")
            return (
                connection.execute("DELETE FROM openai_files WHERE id=?", (file_id,)).rowcount == 1
            )

    def list(
        self,
        *,
        after: str | None = None,
        limit: int = 10_000,
        order: str = "desc",
        purpose: str | None = None,
    ) -> dict[str, Any]:
        if not 1 <= limit <= 10_000 or order not in {"asc", "desc"}:
            raise ValueError("File list pagination is invalid.")
        if purpose not in {None, "user_data"}:
            raise ValueError("The local Files API supports only purpose 'user_data'.")
        direction = "ASC" if order == "asc" else "DESC"
        clauses: list[str] = []
        parameters: list[object] = []
        if purpose is not None:
            clauses.append("purpose=?")
            parameters.append(purpose)
        if after is not None:
            if not _FILE_ID.fullmatch(after):
                raise ValueError("after must be a file ID from this local Files API.")
            with self.store.connection() as connection:
                cursor = connection.execute(
                    "SELECT created_at FROM openai_files WHERE id=?", (after,)
                ).fetchone()
                if cursor is None:
                    raise ValueError("after does not identify a stored file.")
                clauses.append(f"(created_at,id) {'>' if order == 'asc' else '<'} (?,?)")
                parameters.extend((cursor["created_at"], after))
                where = " WHERE " + " AND ".join(clauses) if clauses else ""
                rows = connection.execute(
                    f"SELECT * FROM openai_files{where} "
                    f"ORDER BY created_at {direction}, id {direction} LIMIT ?",
                    (*parameters, limit + 1),
                ).fetchall()
        else:
            where = " WHERE " + " AND ".join(clauses) if clauses else ""
            with self.store.connection() as connection:
                rows = connection.execute(
                    f"SELECT * FROM openai_files{where} "
                    f"ORDER BY created_at {direction}, id {direction} LIMIT ?",
                    (*parameters, limit + 1),
                ).fetchall()
        has_more = len(rows) > limit
        page = [_metadata(row) for row in rows[:limit]]
        return {
            "object": "list",
            "data": page,
            "first_id": page[0]["id"] if page else None,
            "last_id": page[-1]["id"] if page else None,
            "has_more": has_more,
        }
