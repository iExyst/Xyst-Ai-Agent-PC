"""Durable, bounded terminal chat sessions backed by shared conversation tables."""

from __future__ import annotations

import hashlib
import json
import os
import re
import sqlite3
import unicodedata
from collections import deque
from collections.abc import Iterator
from datetime import UTC, datetime
from decimal import Decimal, InvalidOperation
from typing import Any, Literal, cast
from uuid import NAMESPACE_URL, uuid4, uuid5

from xaa.storage.artifact_names import safe_upload_filename
from xaa.storage.runs import RunStore, utc_now

ChatMode = Literal["observe", "workspace"]
_SESSION_ID = re.compile(r"^[A-Za-z0-9._-]{1,64}$")
_MAX_MESSAGES = 12
MAX_SHARED_CHAT_MESSAGE_BYTES = 8192
_MAX_CONTEXT_BYTES = 96 * 1024
_MAX_PROTOCOL_TURN_BYTES = 48 * 1024
_MAX_PROTOCOL_HISTORY_BYTES = 8 * 1024
_MAX_SESSION_PRUNE_MATCHES = 5_000
_MAX_SESSION_PRUNE_RUNS = 20_000


def _git_branch_snapshot(workspace: str | None) -> str | None:
    """Capture the selected workspace branch with the bounded read-only Git helper."""
    from xaa.runtime.git_tools import current_git_branch

    return current_git_branch(workspace)


class ChatSessionActiveError(ValueError):
    """Raised when an API session still has an unfinished native run."""


class ChatSessionBranchedError(ValueError):
    """Raised when an ended local session is used as a fork source again."""


class ChatSessionEndedError(ValueError):
    """Raised when a caller attempts to change an already persisted end reason."""


class ChatSessionMutationConflictError(ValueError):
    """Raised when a metadata update has a stale fence or reuses a request ID."""


def _clip_utf8(value: str, max_bytes: int) -> str:
    raw = value.encode("utf-8")
    if len(raw) <= max_bytes:
        return value
    suffix = (
        "\n[Prior answer shortened in saved chat context; full candidate remains in run history.]"
    )
    prefix = raw[: max(0, max_bytes - len(suffix.encode("utf-8")))].decode("utf-8", "ignore")
    return prefix + suffix


def _clip_tool_result(value: str, max_bytes: int) -> str:
    raw = value.encode("utf-8")
    if len(raw) <= max_bytes:
        return value
    suffix = (
        "\n[Tool result shortened in saved session context; full result remains in run history.]"
    )
    prefix = raw[: max(0, max_bytes - len(suffix.encode("utf-8")))].decode("utf-8", "ignore")
    return prefix + suffix


def _compression_edge_precedes_parent_end(parent_ended_at: str, child_created_at: str) -> bool:
    """Return whether a stored parent compression ended before its child began."""
    try:
        parent_ended = datetime.fromisoformat(parent_ended_at)
        child_created = datetime.fromisoformat(child_created_at)
    except ValueError:
        return False
    if parent_ended.tzinfo is None:
        parent_ended = parent_ended.replace(tzinfo=UTC)
    if child_created.tzinfo is None:
        child_created = child_created.replace(tzinfo=UTC)
    return parent_ended.astimezone(UTC) <= child_created.astimezone(UTC)


class CLIChatStore:
    def __init__(self, runs: RunStore) -> None:
        self.runs = runs

    @staticmethod
    def validate_id(session_id: str) -> None:
        if not _SESSION_ID.fullmatch(session_id):
            raise ValueError(
                "Chat session IDs may contain only letters, numbers, '.', '_' and '-'."
            )

    def get(self, session_id: str, *, include_compacted: bool = False) -> dict[str, Any] | None:
        self.validate_id(session_id)
        with self.runs.connection() as connection:
            row = connection.execute(
                "SELECT s.id,s.title,s.channel,s.account_id,c.model,c.workspace,c.mode "
                "FROM sessions AS s JOIN cli_chat_config AS c ON c.session_id=s.id "
                "WHERE s.id=? AND s.channel='cli' AND s.account_id='local-user'",
                (session_id,),
            ).fetchone()
            if row is None:
                return None
            if include_compacted:
                messages = connection.execute(
                    "SELECT role,content,run_id,compacted FROM ("
                    "SELECT role,content,run_id,sequence,1 AS compacted FROM ("
                    "SELECT role,content,run_id,sequence FROM session_message_archive "
                    "WHERE session_id=? ORDER BY sequence DESC LIMIT ?"
                    ") UNION ALL SELECT role,content,run_id,sequence,0 AS compacted "
                    "FROM messages WHERE session_id=?"
                    ") ORDER BY sequence DESC",
                    (session_id, _MAX_MESSAGES, session_id),
                ).fetchall()
                has_older_compacted_messages = (
                    connection.execute(
                        "SELECT 1 FROM session_message_archive WHERE session_id=? "
                        "ORDER BY sequence DESC LIMIT 1 OFFSET ?",
                        (session_id, _MAX_MESSAGES),
                    ).fetchone()
                    is not None
                )
            else:
                messages = connection.execute(
                    "SELECT role,content,run_id,0 AS compacted FROM messages WHERE session_id=? "
                    "ORDER BY sequence DESC LIMIT ?",
                    (session_id, _MAX_MESSAGES),
                ).fetchall()
                has_older_compacted_messages = False
            user_run_ids = list({item["run_id"] for item in messages if item["role"] == "user"})
            attachments_by_run: dict[str, list[dict[str, Any]]] = {}
            if user_run_ids:
                placeholders = ",".join("?" for _ in user_run_ids)
                artifacts = connection.execute(
                    "SELECT id,run_id,media_type,size_bytes,provenance,original_filename FROM artifacts "
                    f"WHERE run_id IN ({placeholders}) AND provenance IN "
                    "('user.input_image','user.input_image_original','user.input_document') "
                    "ORDER BY CASE provenance WHEN 'user.input_image_original' THEN 0 ELSE 1 END",
                    user_run_ids,
                ).fetchall()
                for artifact in artifacts:
                    attachments_by_run.setdefault(artifact["run_id"], []).append(
                        {
                            "artifact_id": artifact["id"],
                            "media_type": artifact["media_type"],
                            "size_bytes": artifact["size_bytes"],
                            "filename": safe_upload_filename(
                                artifact["original_filename"], artifact["media_type"]
                            ),
                        }
                    )
        ordered_messages: list[dict[str, Any]] = []
        for item in reversed(messages):
            message = dict(item)
            if message.pop("compacted", 0):
                message["compacted"] = True
            attachments = (
                attachments_by_run.get(message["run_id"], []) if message["role"] == "user" else []
            )
            # Animated inputs retain both original and normalized images; expose the
            # original file as the single conversation attachment.
            message["attachments"] = attachments[:1]
            ordered_messages.append(message)
        return {
            "session_id": session_id,
            "title": row["title"],
            "model": row["model"],
            "workspace": row["workspace"],
            "mode": row["mode"],
            "messages": ordered_messages,
            **(
                {"has_older_compacted_messages": has_older_compacted_messages}
                if include_compacted
                else {}
            ),
        }

    def get_protocol_history(self, session_id: str) -> list[dict[str, Any]]:
        """Return bounded ordered provider messages from the saved local session."""
        self.validate_id(session_id)
        with self.runs.connection() as connection:
            owned = connection.execute(
                "SELECT 1 FROM sessions AS s JOIN cli_chat_config AS c ON c.session_id=s.id "
                "WHERE s.id=? AND s.channel='cli' AND s.account_id='local-user'",
                (session_id,),
            ).fetchone()
            if owned is None:
                raise KeyError(session_id)
            rows = connection.execute(
                "SELECT role,content,protocol_data FROM messages WHERE session_id=? "
                "ORDER BY sequence DESC LIMIT ?",
                (session_id, _MAX_MESSAGES),
            ).fetchall()
        turns: list[list[dict[str, Any]]] = []
        pending: list[dict[str, Any]] | None = None
        for row in reversed(rows):
            if row["role"] == "user":
                if pending:
                    turns.append(pending)
                pending = [{"role": "user", "content": row["content"]}]
            elif row["role"] == "assistant":
                if pending is None:
                    pending = []
                try:
                    saved: Any = json.loads(row["protocol_data"]) if row["protocol_data"] else None
                except (TypeError, json.JSONDecodeError):
                    saved = None
                protocol: Any = (
                    cast(dict[str, Any], saved).get("messages") if isinstance(saved, dict) else None
                )
                if isinstance(protocol, list) and protocol:
                    pending.extend(cast(list[dict[str, Any]], protocol))
                else:
                    pending.append({"role": "assistant", "content": row["content"]})
                turns.append(pending)
                pending = None
        if pending:
            turns.append(pending)
        selected: list[dict[str, Any]] = []
        for turn in reversed(turns):
            candidate = [*turn, *selected]
            size = len(
                json.dumps(candidate, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
            )
            if size > _MAX_PROTOCOL_HISTORY_BYTES or len(candidate) > 48:
                if not selected and turn:
                    user = turn[0] if turn[0].get("role") == "user" else None
                    final_answer = next(
                        (
                            item
                            for item in reversed(turn)
                            if item.get("role") == "assistant"
                            and isinstance(item.get("content"), str)
                        ),
                        None,
                    )
                    if user is not None and final_answer is not None:
                        selected = [
                            {"role": "user", "content": _clip_utf8(user["content"], 3500)},
                            {
                                "role": "assistant",
                                "content": _clip_utf8(final_answer["content"], 3500),
                            },
                        ]
                break
            selected = candidate
        return selected

    def list_sessions(self, *, limit: int = 50) -> list[dict[str, Any]]:
        """List the most recently used local coordinator-backed chat sessions."""
        if not 1 <= limit <= 100:
            raise ValueError("Chat session page size must be 1–100.")
        with self.runs.connection() as connection:
            rows = connection.execute(
                "SELECT s.id AS session_id,s.title,c.model,c.workspace,c.mode,s.updated_at "
                "FROM sessions AS s JOIN cli_chat_config AS c ON c.session_id=s.id "
                "WHERE s.channel='cli' AND s.account_id='local-user' "
                "ORDER BY s.updated_at DESC,s.id LIMIT ?",
                (limit,),
            ).fetchall()
        return [dict(row) for row in rows]

    def list_session_summaries(
        self,
        *,
        limit: int = 50,
        offset: int = 0,
        title: str | None = None,
        source: str | None = None,
        sources: list[str] | None = None,
        exclude_sources: list[str] | None = None,
        cwd_prefix: str | None = None,
        full: bool = False,
        include_hidden: bool = False,
        archived: str = "exclude",
        min_messages: int = 0,
        order: str = "created",
    ) -> list[dict[str, Any]]:
        """List bounded Hermes-facing summaries without changing the CLI record contract."""
        if not 1 <= limit <= 101 or not 0 <= offset <= 1_000_000:
            raise ValueError("Session page size must be 1–100 and offset 0–1,000,000.")
        if archived not in {"exclude", "only", "include"}:
            raise ValueError("archived must be one of: exclude, only, include")
        if min_messages < 0:
            raise ValueError("min_messages must be non-negative")
        if order not in {"created", "recent"}:
            raise ValueError("order must be one of: created, recent")
        filters = [
            "s.channel='cli'",
            "s.account_id='local-user'",
        ]
        if archived == "exclude":
            filters.append("s.archived=0")
        elif archived == "only":
            filters.append("s.archived=1")
        parameters: list[Any] = []
        included_sources = [source] if source is not None else (sources or [])
        if included_sources and "xaa" not in included_sources:
            filters.append("0")
        if "xaa" in (exclude_sources or []):
            filters.append("0")
        if cwd_prefix:
            prefix = cwd_prefix.strip()
            if prefix not in {"/", "\\"}:
                prefix = prefix.rstrip("/\\") or cwd_prefix
            if prefix in {"/", "\\"}:
                filters.append("substr(c.workspace,1,1) IN ('/',char(92))")
            else:
                comparison = " COLLATE NOCASE" if os.name == "nt" else ""
                filters.append(
                    "(c.workspace=?"
                    + comparison
                    + " OR (substr(c.workspace,1,?)=?"
                    + comparison
                    + " AND substr(c.workspace,?,1) IN ('/',char(92))))"
                )
                parameters.extend((prefix, len(prefix), prefix, len(prefix) + 1))
        if title is not None:
            filters.append("s.title=?")
            parameters.append(title)
        if min_messages:
            filters.append(
                "((SELECT COUNT(*) FROM messages AS counted WHERE counted.session_id=s.id) + "
                "(SELECT COUNT(*) FROM session_message_archive AS archived "
                "WHERE archived.session_id=s.id))>=?"
            )
            parameters.append(min_messages)
        if title is None or not include_hidden:
            filters.append("s.hidden=0")
        parameters.extend((limit, offset))
        order_column = "s.created_at" if order == "created" else "s.updated_at"
        full_columns = "c.workspace,c.mode," if full else ""
        with self.runs.connection() as connection:
            rows = connection.execute(
                "SELECT s.id AS session_id,s.parent_session_id,s.ended_at,s.end_reason,"
                "s.pinned,s.archived,s.hidden,s.unread,"
                "s.title,c.model," + full_columns + "s.updated_at, "
                "((SELECT COUNT(*) FROM messages AS m WHERE m.session_id=s.id) + "
                "(SELECT COUNT(*) FROM session_message_archive AS a WHERE a.session_id=s.id)) "
                "AS message_count, "
                "(SELECT content FROM (SELECT sequence,content FROM messages AS m "
                "WHERE m.session_id=s.id UNION ALL SELECT sequence,content "
                "FROM session_message_archive AS a WHERE a.session_id=s.id) "
                "ORDER BY sequence DESC LIMIT 1) AS preview "
                "FROM sessions AS s JOIN cli_chat_config AS c ON c.session_id=s.id "
                "WHERE "
                + " AND ".join(filters)
                + f" ORDER BY {order_column} DESC,s.id LIMIT ? OFFSET ?",
                parameters,
            ).fetchall()
        return [dict(row) for row in rows]

    def get_session_summary(self, session_id: str) -> dict[str, Any] | None:
        """Return Hermes-facing metadata for one local chat without altering ``get``."""
        self.validate_id(session_id)
        with self.runs.connection() as connection:
            return self._get_session_summary(connection, session_id)

    @staticmethod
    def _get_session_summary(
        connection: sqlite3.Connection, session_id: str
    ) -> dict[str, Any] | None:
        row = connection.execute(
            "SELECT s.id AS session_id,s.parent_session_id,s.ended_at,s.end_reason,"
            "s.pinned,s.archived,s.hidden,s.unread,"
            "s.title,c.model,s.updated_at, "
            "((SELECT COUNT(*) FROM messages AS m WHERE m.session_id=s.id) + "
            "(SELECT COUNT(*) FROM session_message_archive AS a WHERE a.session_id=s.id)) "
            "AS message_count, "
            "(SELECT content FROM (SELECT sequence,content FROM messages AS m "
            "WHERE m.session_id=s.id UNION ALL SELECT sequence,content "
            "FROM session_message_archive AS a WHERE a.session_id=s.id) "
            "ORDER BY sequence DESC LIMIT 1) AS preview "
            "FROM sessions AS s JOIN cli_chat_config AS c ON c.session_id=s.id "
            "WHERE s.id=? AND s.channel='cli' AND s.account_id='local-user'",
            (session_id,),
        ).fetchone()
        return dict(row) if row is not None else None

    def get_latest_compression_descendant(self, session_id: str) -> list[str] | None:
        """Return an owned session's validated compression continuation path."""
        self.validate_id(session_id)
        with self.runs.connection() as connection:
            current = connection.execute(
                "SELECT s.id,s.ended_at,s.end_reason FROM sessions AS s "
                "JOIN cli_chat_config AS c ON c.session_id=s.id "
                "WHERE s.id=? AND s.channel='cli' AND s.account_id='local-user'",
                (session_id,),
            ).fetchone()
            if current is None:
                return None
            path = [session_id]
            visited = {session_id}
            while len(path) < 64 and current["end_reason"] == "compression":
                ended_at = current["ended_at"]
                if not isinstance(ended_at, str):
                    break
                candidates = connection.execute(
                    "SELECT s.id,s.created_at,s.ended_at,s.end_reason FROM sessions AS s "
                    "JOIN cli_chat_config AS c ON c.session_id=s.id "
                    "WHERE s.parent_session_id=? AND s.channel='cli' "
                    "AND s.account_id='local-user' ORDER BY s.created_at DESC,s.id DESC LIMIT 64",
                    (current["id"],),
                ).fetchall()
                child = next(
                    (
                        candidate
                        for candidate in candidates
                        if isinstance(candidate["created_at"], str)
                        and _compression_edge_precedes_parent_end(ended_at, candidate["created_at"])
                        and candidate["id"] not in visited
                    ),
                    None,
                )
                if child is None:
                    break
                path.append(str(child["id"]))
                visited.add(str(child["id"]))
                current = child
        return path

    def get_mutation_snapshot(self, session_id: str) -> dict[str, Any]:
        """Return the durable revision identity for an owned local session."""
        self.validate_id(session_id)
        with self.runs.connection() as connection:
            row = connection.execute(
                "SELECT s.runtime_revision,s.runtime_generation FROM sessions AS s "
                "JOIN cli_chat_config AS c ON c.session_id=s.id "
                "WHERE s.id=? AND s.channel='cli' AND s.account_id='local-user'",
                (session_id,),
            ).fetchone()
        return {
            "session_id": session_id,
            "exists": row is not None,
            "runtime_revision": int(row["runtime_revision"]) if row is not None else 0,
            "runtime_generation": str(row["runtime_generation"]) if row is not None else None,
        }

    def backfill_legacy_owners(self) -> int:
        """Assign the local owner only to legacy CLI sessions with no owner."""
        with self.runs.connection() as connection:
            connection.execute("BEGIN IMMEDIATE")
            result = connection.execute(
                "UPDATE sessions SET account_id='local-user' "
                "WHERE channel='cli' AND account_id IS NULL "
                "AND EXISTS (SELECT 1 FROM cli_chat_config AS c WHERE c.session_id=sessions.id)"
            )
            return int(result.rowcount)

    def get_session_stats(self) -> dict[str, Any]:
        """Count locally stored CLI sessions and their saved text messages."""
        with self.runs.connection() as connection:
            row = connection.execute(
                "SELECT COUNT(*) AS total, "
                "SUM(CASE WHEN s.archived=0 THEN 1 ELSE 0 END) AS active_store, "
                "SUM(CASE WHEN s.archived=1 THEN 1 ELSE 0 END) AS archived, "
                "((SELECT COUNT(*) FROM messages AS m JOIN sessions AS owned ON owned.id=m.session_id "
                "WHERE owned.channel='cli' AND owned.account_id='local-user') + "
                "(SELECT COUNT(*) FROM session_message_archive AS a "
                "JOIN sessions AS owned ON owned.id=a.session_id "
                "WHERE owned.channel='cli' AND owned.account_id='local-user')) AS messages "
                "FROM sessions AS s JOIN cli_chat_config AS c ON c.session_id=s.id "
                "WHERE s.channel='cli' AND s.account_id='local-user'"
            ).fetchone()
        return {
            "total": int(row["total"] or 0),
            "active_store": int(row["active_store"] or 0),
            "archived": int(row["archived"] or 0),
            "messages": int(row["messages"] or 0),
            "by_source": {"xaa": int(row["total"] or 0)},
        }

    def count_empty_ended_sessions(self) -> int:
        """Count ended, unarchived local sessions with no transcript rows."""
        with self.runs.connection() as connection:
            row = connection.execute(
                "SELECT COUNT(*) FROM sessions AS s "
                "JOIN cli_chat_config AS c ON c.session_id=s.id "
                "WHERE s.channel='cli' AND s.account_id='local-user' "
                "AND s.ended_at IS NOT NULL AND s.archived=0 "
                "AND NOT EXISTS (SELECT 1 FROM messages AS m WHERE m.session_id=s.id) "
                "AND NOT EXISTS (SELECT 1 FROM session_message_archive AS a WHERE a.session_id=s.id) "
                "AND NOT EXISTS (SELECT 1 FROM runs AS r "
                "JOIN run_events AS e ON e.run_id=r.id "
                "WHERE e.event_type='run.queued' "
                "AND json_extract(e.payload,'$.hermes_session_id')=s.id "
                "AND r.state NOT IN ('completed','failed','cancelled','blocked','paused'))"
            ).fetchone()
        return int(row[0])

    def delete_empty_ended_sessions(self) -> int:
        """Delete only ended, unarchived, transcript-free local sessions atomically."""
        with self.runs.connection() as connection:
            connection.execute("BEGIN IMMEDIATE")
            result = connection.execute(
                "DELETE FROM sessions AS s "
                "WHERE s.channel='cli' AND s.account_id='local-user' "
                "AND s.ended_at IS NOT NULL AND s.archived=0 "
                "AND EXISTS (SELECT 1 FROM cli_chat_config AS c WHERE c.session_id=s.id) "
                "AND NOT EXISTS (SELECT 1 FROM messages AS m WHERE m.session_id=s.id) "
                "AND NOT EXISTS (SELECT 1 FROM session_message_archive AS a WHERE a.session_id=s.id) "
                "AND NOT EXISTS (SELECT 1 FROM runs AS r "
                "JOIN run_events AS e ON e.run_id=r.id "
                "WHERE e.event_type='run.queued' "
                "AND json_extract(e.payload,'$.hermes_session_id')=s.id "
                "AND r.state NOT IN ('completed','failed','cancelled','blocked','paused'))"
            )
            return result.rowcount

    def search_session_summaries(
        self,
        query: str,
        *,
        limit: int = 20,
        source: str | None = None,
        sources: list[str] | None = None,
        exclude_sources: list[str] | None = None,
    ) -> list[dict[str, Any]]:
        """Search local session IDs, titles, and saved text with bounded results."""
        query = query.strip()
        if not query:
            return []
        if not 1 <= limit <= 100:
            raise ValueError("Session search limit must be 1–100.")
        search_tokens = re.findall(r"[^\W_]+", query, flags=re.UNICODE)
        fts_query = " ".join(f'"{token}"*' for token in search_tokens)
        included_sources = [source] if source is not None else (sources or [])
        if included_sources and "xaa" not in included_sources:
            return []
        if "xaa" in (exclude_sources or []):
            return []

        results: list[dict[str, Any]] = []
        seen_lineages: set[str] = set()
        summary_columns = (
            "s.id AS session_id,s.parent_session_id,s.created_at,s.updated_at,"
            "s.ended_at,s.end_reason,s.archived,s.pinned,s.hidden,s.unread,s.title,c.model,"
            "((SELECT COUNT(*) FROM messages AS count_m WHERE count_m.session_id=s.id) + "
            "(SELECT COUNT(*) FROM session_message_archive AS count_a WHERE count_a.session_id=s.id)) "
            "AS message_count,(SELECT content FROM (SELECT sequence,content FROM messages AS preview_m "
            "WHERE preview_m.session_id=s.id UNION ALL SELECT sequence,content "
            "FROM session_message_archive AS preview_a WHERE preview_a.session_id=s.id) "
            "ORDER BY sequence DESC LIMIT 1) AS preview "
        )
        with self.runs.connection() as connection:
            lineage_rows = {
                str(row["id"]): row
                for row in connection.execute(
                    "SELECT id,parent_session_id,created_at,ended_at,end_reason "
                    "FROM sessions WHERE channel='cli' AND account_id='local-user'"
                )
            }
            compression_parents: dict[str, str] = {}
            compression_children: dict[str, list[str]] = {}
            for session_id, child in lineage_rows.items():
                parent_id = child["parent_session_id"]
                if not isinstance(parent_id, str):
                    continue
                parent = lineage_rows.get(parent_id)
                if (
                    parent is None
                    or parent["end_reason"] != "compression"
                    or not isinstance(parent["ended_at"], str)
                    or not isinstance(child["created_at"], str)
                    or not _compression_edge_precedes_parent_end(
                        str(parent["ended_at"]), str(child["created_at"])
                    )
                ):
                    continue
                compression_parents[session_id] = parent_id
                compression_children.setdefault(parent_id, []).append(session_id)

            for child_ids in compression_children.values():
                child_ids.sort(
                    key=lambda child_id: (
                        str(lineage_rows[child_id]["created_at"]),
                        child_id,
                    )
                )
            lineage_cache: dict[str, tuple[str, str]] = {}

            def compression_lineage(session_id: str) -> tuple[str, str]:
                cached = lineage_cache.get(session_id)
                if cached is not None:
                    return cached
                root_id = session_id
                visited = {session_id}
                current_id = session_id
                while current_id in compression_parents and len(visited) < 64:
                    parent_id = compression_parents[current_id]
                    if parent_id in visited:
                        break
                    visited.add(parent_id)
                    root_id = current_id = parent_id
                tip_id = session_id
                visited = {session_id}
                current_id = session_id
                while current_id in compression_children and len(visited) < 64:
                    candidates = [
                        child_id
                        for child_id in compression_children[current_id]
                        if child_id not in visited
                    ]
                    if not candidates:
                        break
                    current_id = candidates[-1]
                    visited.add(current_id)
                    tip_id = current_id
                lineage_cache[session_id] = (root_id, tip_id)
                return root_id, tip_id

            def append_lineage_result(raw_item: dict[str, Any]) -> None:
                raw_session_id = str(raw_item["session_id"])
                root_id, tip_id = compression_lineage(raw_session_id)
                if root_id in seen_lineages or len(results) >= limit:
                    return
                snippet = raw_item.get("search_snippet")
                role = raw_item.get("search_role")
                if tip_id != raw_session_id:
                    tip_row = connection.execute(
                        "SELECT "
                        + summary_columns
                        + "FROM sessions AS s JOIN cli_chat_config AS c ON c.session_id=s.id "
                        "WHERE s.id=? AND s.channel='cli' AND s.account_id='local-user'",
                        (tip_id,),
                    ).fetchone()
                    if tip_row is not None:
                        raw_item = dict(tip_row)
                raw_item["session_id"] = tip_id
                raw_item["lineage_root"] = root_id
                raw_item["search_snippet"] = snippet
                raw_item["search_role"] = role
                results.append(raw_item)
                seen_lineages.add(root_id)

            metadata = connection.execute(
                "SELECT "
                + summary_columns
                + "FROM sessions AS s JOIN cli_chat_config AS c ON c.session_id=s.id "
                "WHERE s.channel='cli' AND s.account_id='local-user' AND "
                "instr(lower(s.id),lower(?))>0 "
                "ORDER BY s.updated_at DESC,s.id LIMIT ?",
                (query, max(limit * 5, 50)),
            ).fetchall()
            for row in metadata:
                item = dict(row)
                item["search_snippet"] = item.get("preview") or f"Session ID: {item['session_id']}"
                item["search_role"] = None
                append_lineage_result(item)
                if len(results) >= limit:
                    break

            if len(results) < limit and fts_query:
                matches = connection.execute(
                    "WITH all_messages AS ("
                    "SELECT id,session_id,sequence FROM messages UNION ALL "
                    "SELECT id,session_id,sequence FROM session_message_archive), "
                    "hit AS (SELECT m.session_id,MAX(m.sequence) AS sequence "
                    "FROM cli_session_fts AS f JOIN all_messages AS m ON m.id=f.message_id "
                    "WHERE cli_session_fts MATCH ? GROUP BY m.session_id) "
                    "SELECT s.id AS session_id,s.parent_session_id,s.created_at,s.updated_at,"
                    "s.ended_at,s.end_reason,s.archived,s.pinned,s.hidden,s.unread,s.title,c.model,"
                    "((SELECT COUNT(*) FROM messages AS count_m WHERE count_m.session_id=s.id) + "
                    "(SELECT COUNT(*) FROM session_message_archive AS count_a "
                    "WHERE count_a.session_id=s.id)) AS message_count,"
                    "matched.content AS search_snippet,matched.role AS search_role "
                    "FROM hit JOIN all_messages AS m ON m.session_id=hit.session_id "
                    "AND m.sequence=hit.sequence JOIN sessions AS s ON s.id=m.session_id "
                    "JOIN cli_chat_config AS c ON c.session_id=s.id "
                    "JOIN cli_session_fts AS matched ON matched.message_id=m.id "
                    "WHERE s.channel='cli' AND s.account_id='local-user' "
                    "ORDER BY s.updated_at DESC,m.sequence DESC LIMIT ?",
                    (fts_query, max(limit * 5, 50)),
                ).fetchall()
                for row in matches:
                    append_lineage_result(dict(row))
                    if len(results) >= limit:
                        break

            if len(results) < limit:
                title_rows = connection.execute(
                    "SELECT "
                    + summary_columns
                    + "FROM sessions AS s JOIN cli_chat_config AS c ON c.session_id=s.id "
                    "WHERE s.channel='cli' AND s.account_id='local-user' "
                    "AND instr(lower(coalesce(s.title,'')),lower(?))>0 "
                    "ORDER BY s.updated_at DESC,s.id LIMIT ?",
                    (query, max(limit * 5, 50)),
                ).fetchall()
                for row in title_rows:
                    item = dict(row)
                    item["search_snippet"] = (
                        item.get("preview") or f"Session title matched: {query}"
                    )
                    item["search_role"] = None
                    append_lineage_result(item)
                    if len(results) >= limit:
                        break
        return results

    def get_session_messages(
        self,
        session_id: str,
        *,
        limit: int,
        offset: int,
        order: Literal["oldest", "latest"],
        include_compacted: bool = False,
        include_protocol: bool = False,
        include_client_metadata: bool = False,
        include_ancestors: bool = True,
    ) -> list[dict[str, Any]] | None:
        """Return one chronologically ordered page of messages from an owned CLI session."""
        self.validate_id(session_id)
        if not 0 <= limit <= 500 or offset < 0:
            raise ValueError("Message page limit must be 0–500 and offset non-negative.")
        if order not in ("oldest", "latest"):
            raise ValueError("Message order must be 'oldest' or 'latest'.")
        direction = "ASC" if order == "oldest" else "DESC"
        with self.runs.connection() as connection:
            owned = connection.execute(
                "SELECT 1 FROM sessions AS s JOIN cli_chat_config AS c ON c.session_id=s.id "
                "WHERE s.id=? AND s.channel='cli' AND s.account_id='local-user'",
                (session_id,),
            ).fetchone()
            if owned is None:
                return None
            lineage = [session_id]
            if include_ancestors:
                child = connection.execute(
                    "SELECT parent_session_id,created_at FROM sessions WHERE id=?",
                    (session_id,),
                ).fetchone()
                visited = {session_id}
                while child is not None and child["parent_session_id"] is not None:
                    parent_id = str(child["parent_session_id"])
                    if parent_id in visited or len(lineage) >= 64:
                        break
                    parent = connection.execute(
                        "SELECT s.id,s.parent_session_id,s.created_at,s.ended_at,s.end_reason "
                        "FROM sessions AS s JOIN cli_chat_config AS c ON c.session_id=s.id "
                        "WHERE s.id=? AND s.channel='cli' AND s.account_id='local-user'",
                        (parent_id,),
                    ).fetchone()
                    # A parent_session_id alone denotes a fork. Only an ended
                    # compression session that precedes its child is transcript ancestry.
                    if (
                        parent is None
                        or parent["end_reason"] != "compression"
                        or parent["ended_at"] is None
                        or not _compression_edge_precedes_parent_end(
                            str(parent["ended_at"]), str(child["created_at"])
                        )
                    ):
                        break
                    visited.add(parent_id)
                    lineage.append(parent_id)
                    child = parent

            placeholders = ",".join("?" for _ in lineage)
            archive_query = (
                "SELECT id,session_id,role,content,created_at,sequence,protocol_data,run_id,1 AS compacted "
                "FROM session_message_archive WHERE session_id IN (" + placeholders + ") UNION ALL "
                if include_compacted
                else ""
            )
            current_query = (
                "SELECT id,session_id,role,content,created_at,sequence,protocol_data,run_id,0 AS compacted "
                "FROM messages WHERE session_id IN (" + placeholders + ")"
            )
            chronological_lineage = list(reversed(lineage))
            lineage_order = (
                "CASE session_id "
                + " ".join(f"WHEN ? THEN {index}" for index, _ in enumerate(chronological_lineage))
                + " END"
            )
            order_sql = f"{lineage_order} {direction},sequence {direction}"
            transcript_query = "SELECT * FROM (" + archive_query + current_query + ") AS transcript"
            rows = connection.execute(
                transcript_query + f" ORDER BY {order_sql} LIMIT ? OFFSET ?",
                (*lineage, *lineage, *chronological_lineage, limit, offset)
                if include_compacted
                else (*lineage, *chronological_lineage, limit, offset),
            ).fetchall()
        records = [dict(row) for row in rows]
        if order == "latest":
            records.reverse()
        user_run_ids = list({item["run_id"] for item in records if item["role"] == "user"})
        attachments_by_run: dict[str, list[dict[str, Any]]] = {}
        if user_run_ids:
            placeholders = ",".join("?" for _ in user_run_ids)
            with self.runs.connection() as connection:
                artifacts = connection.execute(
                    "SELECT id,run_id,media_type,size_bytes,provenance,original_filename "
                    "FROM artifacts WHERE run_id IN ("
                    f"{placeholders}) AND provenance IN "
                    "('user.input_image','user.input_image_original','user.input_document') "
                    "ORDER BY CASE provenance WHEN 'user.input_image_original' THEN 0 ELSE 1 END",
                    user_run_ids,
                ).fetchall()
            for artifact in artifacts:
                attachments_by_run.setdefault(artifact["run_id"], []).append(
                    {
                        "artifact_id": artifact["id"],
                        "media_type": artifact["media_type"],
                        "size_bytes": artifact["size_bytes"],
                        "filename": safe_upload_filename(
                            artifact["original_filename"], artifact["media_type"]
                        ),
                    }
                )
        result: list[dict[str, Any]] = []
        for record in records:
            item: dict[str, Any] = {
                "id": record["id"],
                "session_id": record["session_id"],
                "role": record["role"],
                "content": record["content"],
                "timestamp": record["created_at"],
                **({"compacted": True} if record["compacted"] else {}),
            }
            if include_client_metadata:
                item["run_id"] = record["run_id"]
                item["attachments"] = (
                    attachments_by_run.get(record["run_id"], [])[:1]
                    if record["role"] == "user"
                    else []
                )
            if include_protocol and record["role"] in {"assistant", "tool"}:
                item.update(self._public_protocol_projection(record["protocol_data"]))
            result.append(item)
        return result

    def get_session_tool_calls(
        self, session_id: str, *, limit: int, offset: int
    ) -> dict[str, Any] | None:
        """Return bounded completed public tool-call details for an owned CLI session."""
        self.validate_id(session_id)
        if not 0 <= limit <= 100 or offset < 0:
            raise ValueError("Tool-call page limit must be 0–100 and offset non-negative.")
        with self.runs.connection() as connection:
            owned = connection.execute(
                "SELECT 1 FROM sessions AS s JOIN cli_chat_config AS c ON c.session_id=s.id "
                "WHERE s.id=? AND s.channel='cli' AND s.account_id='local-user'",
                (session_id,),
            ).fetchone()
            if owned is None:
                return None
            eligible = (
                "FROM tool_calls AS t WHERE t.provider_call_id IS NOT NULL "
                "AND t.state IN ('completed','failed') "
                "AND EXISTS (SELECT 1 FROM (SELECT session_id,run_id,role FROM messages UNION ALL "
                "SELECT session_id,run_id,role FROM session_message_archive) AS m "
                "WHERE m.session_id=? "
                "AND m.run_id=t.run_id AND m.role='assistant') "
                "AND EXISTS (SELECT 1 FROM run_events AS e WHERE e.run_id=t.run_id "
                "AND e.event_type='tool.intended' "
                "AND json_extract(e.payload,'$.call_id')=t.provider_call_id "
                "AND json_extract(e.payload,'$.internal')=0)"
            )
            parameters = (session_id,)
            stored_total = int(
                connection.execute("SELECT COUNT(*) " + eligible, parameters).fetchone()[0]
            )
            imported_rows = connection.execute(
                "SELECT sequence,role,content,created_at,protocol_data,compacted FROM ("
                "SELECT sequence,role,content,created_at,protocol_data,0 AS compacted "
                "FROM messages WHERE session_id=? AND run_id IS NULL "
                "UNION ALL SELECT sequence,role,content,created_at,protocol_data,1 AS compacted "
                "FROM session_message_archive WHERE session_id=? AND run_id IS NULL) "
                "WHERE role IN ('assistant','tool') "
                "ORDER BY sequence",
                (session_id, session_id),
            ).fetchall()

        imported_calls: list[dict[str, Any]] = []
        imported_results: dict[str, deque[dict[str, Any]]] = {}
        for record in imported_rows:
            try:
                saved = json.loads(record["protocol_data"] or "{}")
            except (TypeError, ValueError):
                continue
            if not isinstance(saved, dict):
                continue
            saved_dict = cast(dict[str, Any], saved)
            saved_messages = saved_dict.get("messages")
            if not isinstance(saved_messages, list):
                continue
            for raw_message in cast(list[Any], saved_messages):
                if not isinstance(raw_message, dict):
                    continue
                message = cast(dict[str, Any], raw_message)
                if record["role"] == "tool" and message.get("role") == "tool":
                    call_id = message.get("tool_call_id")
                    if isinstance(call_id, str) and call_id:
                        imported_results.setdefault(call_id, deque()).append(
                            {
                                "sequence": int(record["sequence"]),
                                "content": message.get("content", record["content"]),
                            }
                        )
                if record["role"] != "assistant" or message.get("role") != "assistant":
                    continue
                raw_calls = message.get("tool_calls")
                if not isinstance(raw_calls, list):
                    continue
                for call_index, raw_call in enumerate(cast(list[Any], raw_calls)):
                    if not isinstance(raw_call, dict):
                        continue
                    call = cast(dict[str, Any], raw_call)
                    function = call.get("function")
                    if not isinstance(function, dict):
                        continue
                    function_fields = cast(dict[str, Any], function)
                    call_id, name = call.get("id"), function_fields.get("name")
                    if not isinstance(call_id, str) or not call_id or not isinstance(name, str):
                        continue
                    arguments = function_fields.get("arguments")
                    if isinstance(arguments, str):
                        encoded_arguments = arguments
                    else:
                        try:
                            encoded_arguments = json.dumps(arguments, ensure_ascii=False)
                        except (TypeError, ValueError):
                            encoded_arguments = None
                    if encoded_arguments is None:
                        continue
                    imported_calls.append(
                        {
                            "id": call_id,
                            "name": name,
                            "arguments": encoded_arguments,
                            "sequence": int(record["sequence"]),
                            "call_index": call_index,
                            "timestamp": record["created_at"],
                            "compacted": bool(record["compacted"]),
                        }
                    )

        actual_start = min(max(0, offset - len(imported_calls)), stored_total)
        actual_limit = max(0, offset + limit - actual_start)
        if actual_limit and limit:
            with self.runs.connection() as connection:
                rows = connection.execute(
                    "SELECT t.provider_call_id,t.run_id,t.tool_name,t.tool_version,t.arguments,"
                    "t.state,t.result,t.updated_at,t.created_at,EXISTS("
                    "SELECT 1 FROM session_message_archive AS a WHERE a.session_id=? "
                    "AND a.run_id=t.run_id AND a.role='assistant') AS compacted "
                    + eligible
                    + " ORDER BY t.created_at,t.id LIMIT ? OFFSET ?",
                    (session_id, *parameters, actual_limit, actual_start),
                ).fetchall()
        else:
            rows = []

        def bounded_json(value: str | None, max_bytes: int) -> Any:
            if value is None:
                return None
            if len(value.encode("utf-8")) > max_bytes:
                preview = value.encode("utf-8")[:max_bytes].decode("utf-8", errors="ignore")
                return {"truncated": True, "preview": preview}
            try:
                return json.loads(value)
            except (TypeError, ValueError):
                preview = value.encode("utf-8")[:max_bytes].decode("utf-8", errors="ignore")
                return {"unparsed": True, "preview": preview}

        combined: list[dict[str, Any]] = [
            {
                "id": row["provider_call_id"],
                "run_id": row["run_id"],
                "name": row["tool_name"],
                "version": row["tool_version"],
                "arguments": bounded_json(row["arguments"], 16 * 1024),
                "state": row["state"],
                "result": bounded_json(row["result"], 32 * 1024),
                "timestamp": row["updated_at"],
                **({"compacted": True} if row["compacted"] else {}),
                "_sort": (str(row["created_at"]), 0, str(row["provider_call_id"])),
            }
            for row in rows
        ]
        for call in imported_calls:
            imported_result = None
            results_for_call = imported_results.get(call["id"])
            while results_for_call and results_for_call[0]["sequence"] <= call["sequence"]:
                results_for_call.popleft()
            if results_for_call:
                imported_result = results_for_call.popleft()["content"]
            combined.append(
                {
                    "id": call["id"],
                    "run_id": None,
                    "name": call["name"],
                    "version": None,
                    "arguments": bounded_json(call["arguments"], 16 * 1024),
                    "state": "imported",
                    "result": bounded_json(imported_result, 32 * 1024),
                    "timestamp": call["timestamp"],
                    "source": "imported_transcript",
                    **({"compacted": True} if call["compacted"] else {}),
                    "_sort": (
                        str(call["timestamp"]),
                        1,
                        f"{call['sequence']:012d}:{call['call_index']:04d}",
                    ),
                }
            )
        combined.sort(key=lambda item: item["_sort"])
        total = stored_total + len(imported_calls)
        if actual_start == 0:
            page_start = offset
        elif rows:
            first_actual_key = (
                str(rows[0]["created_at"]),
                0,
                str(rows[0]["provider_call_id"]),
            )
            skipped_imports = sum(
                call["_sort"] < first_actual_key
                for call in combined
                if call.get("source") == "imported_transcript"
            )
            page_start = offset - actual_start - skipped_imports
        else:
            page_start = len(combined)
        page = combined[page_start : page_start + limit]
        for item in page:
            item.pop("_sort", None)

        return {
            "data": page,
            "pagination": {"limit": limit, "offset": offset, "total": total},
        }

    def _compression_lineage_ids(self, connection: Any, session_id: str) -> list[str] | None:
        """Resolve a local session's chronological compression lineage."""
        current = connection.execute(
            "SELECT s.id,s.parent_session_id,s.created_at FROM sessions AS s "
            "JOIN cli_chat_config AS c ON c.session_id=s.id "
            "WHERE s.id=? AND s.channel='cli' AND s.account_id='local-user'",
            (session_id,),
        ).fetchone()
        if current is None:
            return None
        lineage = [session_id]
        visited = {session_id}
        while current["parent_session_id"] is not None and len(lineage) < 64:
            parent_id = str(current["parent_session_id"])
            if parent_id in visited:
                break
            parent = connection.execute(
                "SELECT s.id,s.ended_at,s.end_reason FROM sessions AS s "
                "JOIN cli_chat_config AS c ON c.session_id=s.id "
                "WHERE s.id=? AND s.channel='cli' AND s.account_id='local-user'",
                (parent_id,),
            ).fetchone()
            if (
                parent is None
                or parent["end_reason"] != "compression"
                or not isinstance(parent["ended_at"], str)
                or not isinstance(current["created_at"], str)
                or not _compression_edge_precedes_parent_end(
                    parent["ended_at"], current["created_at"]
                )
            ):
                break
            visited.add(parent_id)
            lineage.append(parent_id)
            current = connection.execute(
                "SELECT s.id,s.parent_session_id,s.created_at FROM sessions AS s "
                "JOIN cli_chat_config AS c ON c.session_id=s.id "
                "WHERE s.id=? AND s.channel='cli' AND s.account_id='local-user'",
                (parent_id,),
            ).fetchone()
            if current is None:
                break
        return list(reversed(lineage))

    def get_session_timeline(
        self,
        session_id: str,
        *,
        limit: int,
        after_row_id: int,
        include_ancestors: bool = False,
        after_session_id: str | None = None,
    ) -> dict[str, Any] | None:
        """Return bounded user-message previews for a locally owned chat session.

        ``sequence`` is the stable cursor across retained and compacted local
        messages; each non-empty user message is one timeline entry.
        """
        self.validate_id(session_id)
        if after_session_id is not None:
            self.validate_id(after_session_id)
        if not 1 <= limit <= 500 or after_row_id < 0:
            raise ValueError("Timeline limit must be 1–500 and cursor non-negative.")
        with self.runs.connection() as connection:
            owned = connection.execute(
                "SELECT 1 FROM sessions AS s JOIN cli_chat_config AS c ON c.session_id=s.id "
                "WHERE s.id=? AND s.channel='cli' AND s.account_id='local-user'",
                (session_id,),
            ).fetchone()
            if owned is None:
                return None
            if include_ancestors:
                lineage = self._compression_lineage_ids(connection, session_id)
                if lineage is None:
                    return None
                cursor_session_id = after_session_id or lineage[0]
                if cursor_session_id not in lineage:
                    raise ValueError("Timeline cursor session is outside the compression lineage.")
                lineage_slots = " ".join(f"WHEN ? THEN {index}" for index, _ in enumerate(lineage))
                placeholders = ",".join("?" for _ in lineage)
                ranked = (
                    "WITH prompts AS ("
                    "SELECT session_id,sequence,substr(content,1,500) AS preview,created_at "
                    "FROM session_message_archive WHERE session_id IN ("
                    + placeholders
                    + ") AND role='user' AND trim(content)<>'' UNION ALL "
                    "SELECT session_id,sequence,substr(content,1,500) AS preview,created_at "
                    "FROM messages WHERE session_id IN ("
                    + placeholders
                    + ") AND role='user' AND trim(content)<>''), ranked AS ("
                    "SELECT *,CASE session_id "
                    + lineage_slots
                    + " END AS lineage_order FROM prompts) "
                )
                lineage_parameters = (*lineage, *lineage, *lineage)
                total = int(
                    connection.execute(
                        ranked + "SELECT COUNT(*) FROM ranked", lineage_parameters
                    ).fetchone()[0]
                )
                cursor_index = lineage.index(cursor_session_id)
                rows = connection.execute(
                    ranked + "SELECT session_id,sequence,preview,created_at FROM ranked "
                    "WHERE lineage_order>? OR (lineage_order=? AND sequence>?) "
                    "ORDER BY lineage_order,sequence LIMIT ?",
                    (*lineage_parameters, cursor_index, cursor_index, after_row_id, limit + 1),
                ).fetchall()
                has_more = len(rows) > limit
                page = rows[:limit]
                return {
                    "entries": [
                        {
                            "row_id": int(row["sequence"]),
                            "preview": str(row["preview"] or ""),
                            "timestamp": row["created_at"],
                            "source_session_id": str(row["session_id"]),
                        }
                        for row in page
                    ],
                    "pagination": {
                        "limit": limit,
                        "after_row_id": after_row_id,
                        "after_session_id": cursor_session_id,
                        "returned": len(page),
                        "total": total,
                        "has_more": has_more,
                        "next_cursor": int(page[-1]["sequence"]) if has_more and page else None,
                        "next_cursor_session_id": (
                            str(page[-1]["session_id"]) if has_more and page else None
                        ),
                        "include_ancestors": True,
                    },
                }
            total = int(
                connection.execute(
                    "SELECT COUNT(*) FROM ("
                    "SELECT sequence FROM session_message_archive WHERE session_id=? "
                    "AND role='user' AND trim(content)<>'' UNION ALL "
                    "SELECT sequence FROM messages WHERE session_id=? AND role='user' "
                    "AND trim(content)<>'' )",
                    (session_id, session_id),
                ).fetchone()[0]
            )
            rows = connection.execute(
                "SELECT sequence,preview,created_at FROM ("
                "SELECT sequence,substr(content,1,500) AS preview,created_at "
                "FROM session_message_archive WHERE session_id=? AND role='user' "
                "AND trim(content)<>'' UNION ALL "
                "SELECT sequence,substr(content,1,500) AS preview,created_at "
                "FROM messages WHERE session_id=? AND role='user' AND trim(content)<>'' ) "
                "WHERE sequence>? ORDER BY sequence LIMIT ?",
                (session_id, session_id, after_row_id, limit + 1),
            ).fetchall()
        has_more = len(rows) > limit
        page = rows[:limit]
        return {
            "entries": [
                {
                    "row_id": int(row["sequence"]),
                    "preview": str(row["preview"] or ""),
                    "timestamp": row["created_at"],
                }
                for row in page
            ],
            "pagination": {
                "limit": limit,
                "after_row_id": after_row_id,
                "returned": len(page),
                "total": total,
                "has_more": has_more,
                "next_cursor": int(page[-1]["sequence"]) if has_more and page else None,
            },
        }

    def get_session_messages_around(
        self,
        session_id: str,
        *,
        row_id: int,
        limit: int,
        include_protocol: bool = False,
        source_session_id: str | None = None,
    ) -> dict[str, Any] | None:
        """Read a bounded transcript page starting at a saved user-message cursor."""
        self.validate_id(session_id)
        if source_session_id is not None:
            self.validate_id(source_session_id)
        if row_id < 1 or not 1 <= limit <= 120:
            raise ValueError("Timeline jump row_id must be positive and limit must be 1–120.")
        anchor_session_id = source_session_id or session_id
        with self.runs.connection() as connection:
            owned = connection.execute(
                "SELECT 1 FROM sessions AS s JOIN cli_chat_config AS c ON c.session_id=s.id "
                "WHERE s.id=? AND s.channel='cli' AND s.account_id='local-user'",
                (session_id,),
            ).fetchone()
            if owned is None:
                return None
            lineage = self._compression_lineage_ids(connection, session_id)
            if lineage is None or anchor_session_id not in lineage:
                return None
            anchor = connection.execute(
                "SELECT 1 FROM ("
                "SELECT sequence,role FROM session_message_archive WHERE session_id=? UNION ALL "
                "SELECT sequence,role FROM messages WHERE session_id=? ) "
                "WHERE sequence=? AND role='user'",
                (anchor_session_id, anchor_session_id, row_id),
            ).fetchone()
            if anchor is None:
                return None
            total = int(
                connection.execute(
                    "SELECT SUM(n) FROM ("
                    "SELECT COUNT(*) AS n FROM session_message_archive WHERE session_id=? UNION ALL "
                    "SELECT COUNT(*) AS n FROM messages WHERE session_id=? )",
                    (anchor_session_id, anchor_session_id),
                ).fetchone()[0]
            )
            offset = int(
                connection.execute(
                    "SELECT COUNT(*) FROM ("
                    "SELECT sequence FROM session_message_archive WHERE session_id=? UNION ALL "
                    "SELECT sequence FROM messages WHERE session_id=? ) WHERE sequence<?",
                    (anchor_session_id, anchor_session_id, row_id),
                ).fetchone()[0]
            )
            rows = connection.execute(
                "SELECT id,session_id,role,content,created_at,sequence,protocol_data,compacted FROM ("
                "SELECT id,session_id,role,content,created_at,sequence,protocol_data,1 AS compacted "
                "FROM session_message_archive WHERE session_id=? UNION ALL "
                "SELECT id,session_id,role,content,created_at,sequence,protocol_data,0 AS compacted "
                "FROM messages WHERE session_id=? ) WHERE sequence>=? ORDER BY sequence LIMIT ?",
                (anchor_session_id, anchor_session_id, row_id, limit),
            ).fetchall()
        messages = [
            {
                "id": row["id"],
                "session_id": row["session_id"],
                "role": row["role"],
                "content": row["content"],
                "timestamp": row["created_at"],
                **({"compacted": True} if row["compacted"] else {}),
                **(
                    self._public_protocol_projection(row["protocol_data"])
                    if include_protocol and row["role"] in {"assistant", "tool"}
                    else {}
                ),
            }
            for row in rows
        ]
        return {
            "messages": messages,
            "pagination": {
                "row_id": row_id,
                "limit": limit,
                "returned": len(messages),
                "order": "oldest",
                "offset": offset,
                "total": total,
                "has_older": offset > 0,
                "has_newer": offset + len(messages) < total,
            },
        }

    @staticmethod
    def _public_protocol_projection(raw: str | None) -> dict[str, Any]:
        if not raw:
            return {}
        try:
            saved: Any = json.loads(raw)
        except (TypeError, json.JSONDecodeError):
            return {}
        if not isinstance(saved, dict):
            return {}
        saved_dict = cast(dict[str, Any], saved)
        projection: dict[str, Any] = {}
        messages = saved_dict.get("messages")
        if isinstance(messages, list):
            bounded: list[dict[str, Any]] = []
            tool_calls: list[dict[str, Any]] = []
            for raw_message in cast(list[Any], messages):
                if isinstance(raw_message, dict):
                    item = cast(dict[str, Any], raw_message)
                    if item.get("role") in {"assistant", "tool"}:
                        bounded.append(item)
                        calls = item.get("tool_calls")
                        if item.get("role") == "assistant" and isinstance(calls, list):
                            for raw_call in cast(list[Any], calls):
                                if isinstance(raw_call, dict):
                                    tool_calls.append(cast(dict[str, Any], raw_call))
            if bounded:
                projection["protocol_messages"] = bounded
            if tool_calls:
                projection["tool_calls"] = tool_calls
        if saved_dict.get("truncated") is True:
            projection["protocol_truncated"] = True
        return projection

    def iter_session_export_messages(
        self, session_id: str, *, include_ancestors: bool = False
    ) -> Iterator[dict[str, Any]]:
        """Yield an owned text transcript in bounded batches for JSON export."""
        self.validate_id(session_id)
        with self.runs.connection() as connection:
            exists = connection.execute(
                "SELECT 1 FROM sessions AS s JOIN cli_chat_config AS c ON c.session_id=s.id "
                "WHERE s.id=? AND s.channel='cli' AND s.account_id='local-user'",
                (session_id,),
            ).fetchone()
            if exists is None:
                return
            if include_ancestors:
                lineage = self._compression_lineage_ids(connection, session_id)
                if lineage is None:
                    return
                placeholders = ",".join("?" for _ in lineage)
                lineage_order = (
                    "CASE session_id "
                    + " ".join(f"WHEN ? THEN {index}" for index, _ in enumerate(lineage))
                    + " END"
                )
                cursor = connection.execute(
                    "SELECT id,session_id,role,content,created_at,protocol_data,compacted FROM ("
                    "SELECT id,session_id,role,content,created_at,protocol_data,sequence,"
                    "1 AS compacted FROM session_message_archive WHERE session_id IN ("
                    + placeholders
                    + ") UNION ALL SELECT id,session_id,role,content,created_at,protocol_data,"
                    "sequence,0 AS compacted FROM messages WHERE session_id IN ("
                    + placeholders
                    + ")) ORDER BY "
                    + lineage_order
                    + ",sequence",
                    (*lineage, *lineage, *lineage),
                )
            else:
                cursor = connection.execute(
                    "SELECT id,session_id,role,content,created_at,protocol_data,compacted FROM ("
                    "SELECT id,session_id,role,content,created_at,protocol_data,sequence,"
                    "1 AS compacted FROM session_message_archive WHERE session_id=? UNION ALL "
                    "SELECT id,session_id,role,content,created_at,protocol_data,sequence,"
                    "0 AS compacted FROM messages WHERE session_id=? ) ORDER BY sequence",
                    (session_id, session_id),
                )
            while rows := cursor.fetchmany(500):
                for row in rows:
                    protocol: Any = None
                    if row["protocol_data"]:
                        try:
                            saved: Any = json.loads(row["protocol_data"])
                        except (TypeError, json.JSONDecodeError):
                            saved = None
                        protocol = (
                            cast(dict[str, Any], saved).get("messages")
                            if isinstance(saved, dict)
                            else None
                        )
                    if (
                        row["role"] in {"assistant", "tool"}
                        and isinstance(protocol, list)
                        and protocol
                    ):
                        for index, raw_message in enumerate(cast(list[Any], protocol), start=1):
                            if not isinstance(raw_message, dict):
                                continue
                            protocol_message = cast(dict[str, Any], raw_message)
                            if protocol_message.get("role") not in {"assistant", "tool"}:
                                continue
                            yield {
                                **protocol_message,
                                "id": f"{row['id']}:protocol-{index}",
                                "session_id": row["session_id"],
                                "timestamp": row["created_at"],
                                **({"compacted": True} if row["compacted"] else {}),
                            }
                        continue
                    yield {
                        "id": row["id"],
                        "session_id": row["session_id"],
                        "role": row["role"],
                        "content": row["content"],
                        "timestamp": row["created_at"],
                        **({"compacted": True} if row["compacted"] else {}),
                    }

    def ensure_session(
        self,
        session_id: str,
        *,
        model: str,
        workspace: str | None,
        mode: ChatMode,
    ) -> dict[str, Any]:
        """Create an empty named session or validate its immutable runtime settings."""
        self.validate_id(session_id)
        self._validate_settings(model, workspace, mode)
        with self.runs.connection() as connection:
            exists = connection.execute(
                "SELECT 1 FROM cli_chat_config WHERE session_id=?", (session_id,)
            ).fetchone()
        branch_snapshot = _git_branch_snapshot(workspace) if exists is None else None
        now = utc_now()
        with self.runs.connection() as connection:
            connection.execute("BEGIN IMMEDIATE")
            existing = connection.execute(
                "SELECT channel,account_id FROM sessions WHERE id=?", (session_id,)
            ).fetchone()
            if existing is not None and (
                existing["channel"] != "cli" or existing["account_id"] != "local-user"
            ):
                raise ValueError("Chat session name is already used by another session.")
            saved = connection.execute(
                "SELECT model,workspace,mode FROM cli_chat_config WHERE session_id=?",
                (session_id,),
            ).fetchone()
            if saved is not None and (
                saved["model"] != model or saved["workspace"] != workspace or saved["mode"] != mode
            ):
                raise ValueError(
                    "Chat session settings changed. Reset the session or choose a new session ID."
                )
            if saved is None:
                connection.execute(
                    "INSERT INTO sessions(id,channel,account_id,title,created_at,updated_at) "
                    "VALUES(?,'cli','local-user',?,?,?)",
                    (session_id, session_id, now, now),
                )
                connection.execute(
                    "INSERT INTO cli_chat_config(session_id,model,workspace,git_branch,mode) "
                    "VALUES(?,?,?,?,?)",
                    (session_id, model, workspace, branch_snapshot, mode),
                )
        result = self.get(session_id)
        if result is None:
            raise RuntimeError("Chat session disappeared after it was opened.")
        return result

    def create_session(
        self, session_id: str, *, model: str, title: str | None = None
    ) -> dict[str, Any]:
        """Atomically create an empty Observe-mode local API session."""
        self.validate_id(session_id)
        self._validate_settings(model, None, "observe")
        normalized_title = (title if title is not None else session_id).strip()
        if (
            not normalized_title
            or len(normalized_title) > 80
            or any(
                unicodedata.category(character) in {"Cc", "Cs"} for character in normalized_title
            )
        ):
            raise ValueError("Chat title must contain 1–80 characters and no control characters.")
        now = utc_now()
        with self.runs.connection() as connection:
            connection.execute("BEGIN IMMEDIATE")
            existing = connection.execute(
                "SELECT 1 FROM sessions WHERE id=?", (session_id,)
            ).fetchone()
            if existing is not None:
                raise ValueError("Session already exists.")
            connection.execute(
                "INSERT INTO sessions(id,channel,account_id,title,created_at,updated_at) "
                "VALUES(?,'cli','local-user',?,?,?)",
                (session_id, normalized_title, now, now),
            )
            connection.execute(
                "INSERT INTO cli_chat_config(session_id,model,workspace,mode) "
                "VALUES(?,?,NULL,'observe')",
                (session_id, model),
            )
        record = self.get_session_summary(session_id)
        if record is None:
            raise RuntimeError("New chat session disappeared after it was created.")
        return record

    def import_sessions(self, sessions: list[dict[str, Any]]) -> list[dict[str, Any]]:
        """Import bounded text transcripts as new, unprivileged local sessions."""
        if not 1 <= len(sessions) <= 50:
            raise ValueError("Import must contain 1–50 sessions.")
        prepared: list[dict[str, Any]] = []
        total_bytes = 0
        seen_ids: set[str] = set()
        for session in sessions:
            session_id = session["id"]
            model = session["model"]
            title = session.get("title") or session_id
            messages = session.get("messages", [])
            self.validate_id(session_id)
            if session_id in seen_ids:
                raise ValueError("Import contains duplicate session IDs.")
            seen_ids.add(session_id)
            self._validate_settings(model, None, "observe")
            title = title.strip()
            if (
                not title
                or len(title) > 80
                or any(unicodedata.category(character) in {"Cc", "Cs"} for character in title)
            ):
                raise ValueError("Imported chat title must contain 1–80 printable characters.")
            if len(messages) > 500:
                raise ValueError("Each imported session may contain at most 500 messages.")
            normalized_messages: list[tuple[int, str, str, str, str | None]] = []
            for sequence, message in enumerate(messages, start=1):
                role, content = message["role"], message.get("content")
                content = content or ""
                protocol_message: dict[str, Any] | None = None
                if role == "assistant" and message.get("tool_calls") is not None:
                    protocol_message = {"role": "assistant", "tool_calls": message["tool_calls"]}
                    if "content" in message:
                        protocol_message["content"] = message["content"]
                elif role == "tool":
                    protocol_message = {
                        "role": "tool",
                        "tool_call_id": message["tool_call_id"],
                        "content": content,
                    }
                protocol_data = (
                    json.dumps(
                        {"messages": [protocol_message]}, ensure_ascii=False, separators=(",", ":")
                    )
                    if protocol_message is not None
                    else None
                )
                total_bytes += len(content.encode("utf-8")) + (
                    len(protocol_data.encode("utf-8")) if protocol_data is not None else 0
                )
                if total_bytes > 2 * 1024 * 1024:
                    raise ValueError("Imported transcripts exceed the 2 MiB total limit.")
                timestamp = message.get("timestamp")
                if timestamp is None:
                    created_at = utc_now()
                else:
                    try:
                        parsed = datetime.fromisoformat(timestamp)
                    except ValueError as exc:
                        raise ValueError("Imported message timestamps must be ISO 8601.") from exc
                    if parsed.tzinfo is None:
                        raise ValueError("Imported message timestamps must include a timezone.")
                    created_at = parsed.astimezone(UTC).isoformat(timespec="microseconds")
                normalized_messages.append((sequence, role, content, created_at, protocol_data))
            prepared.append(
                {"id": session_id, "model": model, "title": title, "messages": normalized_messages}
            )

        now = utc_now()
        with self.runs.connection() as connection:
            connection.execute("BEGIN IMMEDIATE")
            placeholders = ",".join("?" for _ in seen_ids)
            existing = connection.execute(
                f"SELECT id FROM sessions WHERE id IN ({placeholders})", tuple(seen_ids)
            ).fetchall()
            if existing:
                raise ValueError("An imported session ID already exists.")
            for session in prepared:
                session_id = session["id"]
                connection.execute(
                    "INSERT INTO sessions(id,channel,account_id,title,created_at,updated_at) "
                    "VALUES(?,'cli','local-user',?,?,?)",
                    (session_id, session["title"], now, now),
                )
                connection.execute(
                    "INSERT INTO cli_chat_config(session_id,model,workspace,mode) "
                    "VALUES(?,?,NULL,'observe')",
                    (session_id, session["model"]),
                )
                connection.executemany(
                    "INSERT INTO messages(id,session_id,run_id,sequence,role,content,created_at,protocol_data) "
                    "VALUES(?,?,NULL,?,?,?,?,?)",
                    [
                        (
                            f"{session_id}:{sequence}",
                            session_id,
                            sequence,
                            role,
                            content,
                            created_at,
                            protocol_data,
                        )
                        for sequence, role, content, created_at, protocol_data in session[
                            "messages"
                        ]
                    ],
                )
        records = [self.get_session_summary(session["id"]) for session in prepared]
        if any(record is None for record in records):
            raise RuntimeError("An imported chat session disappeared after it was created.")
        return [record for record in records if record is not None]

    def fork_session(
        self, session_id: str, fork_id: str, *, title: str | None = None
    ) -> dict[str, Any] | None:
        """Create an independent local session with a copy of an owned transcript."""
        result = self._fork_session(session_id, fork_id, title=title)
        return result[0] if result is not None else None

    def fork_session_fenced(
        self,
        session_id: str,
        *,
        fork_id: str | None,
        title: str | None,
        request_id: str,
        expected_revision: int,
        expected_generation: str | None = None,
    ) -> tuple[dict[str, Any], bool] | None:
        """Fork a local conversation with a revision fence and durable retry receipt."""
        return self._fork_session(
            session_id,
            fork_id,
            title=title,
            request_id=request_id,
            expected_revision=expected_revision,
            expected_generation=expected_generation,
        )

    def _fork_session(
        self,
        session_id: str,
        fork_id: str | None,
        *,
        title: str | None,
        request_id: str | None = None,
        expected_revision: int | None = None,
        expected_generation: str | None = None,
    ) -> tuple[dict[str, Any], bool] | None:
        self.validate_id(session_id)
        if request_id is not None:
            if not request_id or len(request_id) > 128:
                raise ValueError("Session mutation request_id must contain 1–128 characters.")
            if (
                expected_revision is None
                or type(expected_revision) is not int
                or expected_revision < 0
            ):
                raise ValueError(
                    "Session mutation expected_revision must be a non-negative integer."
                )
            if expected_generation is not None and (
                not expected_generation or len(expected_generation) > 64
            ):
                raise ValueError(
                    "Session mutation expected_generation must contain 1–64 characters."
                )
            if fork_id is None:
                fork_id = f"fork_{uuid5(NAMESPACE_URL, f'xaa-session-fork:{session_id}:{request_id}').hex[:24]}"
        elif expected_revision is not None or expected_generation is not None:
            raise ValueError("A session mutation request_id is required with revision fences.")
        elif fork_id is None:
            fork_id = f"api_{uuid4().hex[:24]}"
        self.validate_id(fork_id)
        payload_digest = None
        if request_id is not None:
            payload_digest = hashlib.sha256(
                json.dumps(
                    {
                        "operation": "branch",
                        "session_id": session_id,
                        "fork_id": fork_id,
                        "title": title,
                        "expected_revision": expected_revision,
                        "expected_generation": expected_generation,
                    },
                    ensure_ascii=False,
                    sort_keys=True,
                    separators=(",", ":"),
                ).encode("utf-8")
            ).hexdigest()
        now = utc_now()
        replayed = False
        with self.runs.connection() as connection:
            connection.execute("BEGIN IMMEDIATE")
            if request_id is not None:
                receipt = connection.execute(
                    "SELECT session_id,payload_digest FROM session_mutation_receipts "
                    "WHERE request_id=?",
                    (request_id,),
                ).fetchone()
                if receipt is not None:
                    if (
                        receipt["session_id"] != session_id
                        or receipt["payload_digest"] != payload_digest
                    ):
                        raise ChatSessionMutationConflictError("mutation_idempotency_conflict")
                    child = connection.execute(
                        "SELECT 1 FROM sessions AS s JOIN cli_chat_config AS c ON c.session_id=s.id "
                        "WHERE s.id=? AND s.parent_session_id=? AND s.channel='cli' "
                        "AND s.account_id='local-user'",
                        (fork_id, session_id),
                    ).fetchone()
                    if child is None:
                        return None
                    replayed = True
            if not replayed:
                active = connection.execute(
                    "SELECT 1 FROM runs AS r JOIN run_events AS e ON e.run_id=r.id "
                    "WHERE e.event_type='run.queued' "
                    "AND (json_extract(e.payload,'$.hermes_session_id')=? "
                    "OR json_extract(e.payload,'$.owner_session_id')=?) "
                    "AND r.state NOT IN ('completed','failed','cancelled','blocked','paused') "
                    "LIMIT 1",
                    (session_id, session_id),
                ).fetchone()
                if active is not None:
                    raise ChatSessionActiveError("Cannot fork a session while its run is active.")
                source = connection.execute(
                    "SELECT s.title,s.end_reason,s.runtime_revision,s.runtime_generation,"
                    "c.model,c.workspace,c.git_branch,c.mode FROM sessions AS s "
                    "JOIN cli_chat_config AS c ON c.session_id=s.id "
                    "WHERE s.id=? AND s.channel='cli' AND s.account_id='local-user'",
                    (session_id,),
                ).fetchone()
                if source is None:
                    return None
                if (
                    expected_revision is not None
                    and int(source["runtime_revision"]) != expected_revision
                ):
                    raise ChatSessionMutationConflictError("session_revision_conflict")
                if (
                    expected_generation is not None
                    and str(source["runtime_generation"]) != expected_generation
                ):
                    raise ChatSessionMutationConflictError("session_generation_conflict")
                if source["end_reason"] is not None:
                    raise ChatSessionBranchedError("This session has already ended.")
                if connection.execute("SELECT 1 FROM sessions WHERE id=?", (fork_id,)).fetchone():
                    raise ValueError("Session already exists.")
                normalized_title = title
                if normalized_title is None:
                    normalized_title = f"{source['title'] or 'Session'} fork"
                    if len(normalized_title) > 80:
                        normalized_title = f"{normalized_title[:75].rstrip()} fork"
                normalized_title = normalized_title.strip()
                if (
                    not normalized_title
                    or len(normalized_title) > 80
                    or any(
                        unicodedata.category(character) in {"Cc", "Cs"}
                        for character in normalized_title
                    )
                ):
                    raise ValueError(
                        "Chat title must contain 1–80 characters and no control characters."
                    )
                connection.execute(
                    "INSERT INTO sessions(id,parent_session_id,channel,account_id,title,created_at,updated_at) "
                    "VALUES(?,?,'cli','local-user',?,?,?)",
                    (fork_id, session_id, normalized_title, now, now),
                )
                connection.execute(
                    "INSERT INTO cli_chat_config(session_id,model,workspace,git_branch,mode) "
                    "VALUES(?,?,?,?,?)",
                    (
                        fork_id,
                        source["model"],
                        source["workspace"],
                        source["git_branch"],
                        source["mode"],
                    ),
                )
                connection.execute(
                    "INSERT INTO messages(id,session_id,run_id,sequence,role,content,created_at,protocol_data) "
                    "SELECT lower(hex(randomblob(16))),?,NULL,sequence,role,content,created_at,protocol_data "
                    "FROM messages WHERE session_id=? ORDER BY sequence",
                    (fork_id, session_id),
                )
                connection.execute(
                    "INSERT INTO session_message_archive "
                    "(session_id,sequence,id,run_id,role,content,protocol_data,created_at,archived_at) "
                    "SELECT ?,sequence,lower(hex(randomblob(16))),NULL,role,content,protocol_data,"
                    "created_at,? FROM session_message_archive WHERE session_id=?",
                    (fork_id, now, session_id),
                )
                connection.execute(
                    "UPDATE sessions SET ended_at=?,end_reason='branched',updated_at=? WHERE id=?",
                    (now, now, session_id),
                )
                if request_id is not None:
                    revision = connection.execute(
                        "SELECT runtime_revision FROM sessions WHERE id=?", (session_id,)
                    ).fetchone()
                    if revision is None or payload_digest is None or expected_revision is None:
                        raise RuntimeError("Fork source disappeared before its mutation receipt.")
                    connection.execute(
                        "INSERT INTO session_mutation_receipts "
                        "(request_id,session_id,payload_digest,result_revision,created_at) "
                        "VALUES(?,?,?,?,?)",
                        (
                            request_id,
                            session_id,
                            payload_digest,
                            int(revision["runtime_revision"]),
                            now,
                        ),
                    )
        record = self.get_session_summary(fork_id)
        if record is None:
            if replayed:
                return None
            raise RuntimeError("Forked chat session disappeared after it was created.")
        return record, replayed

    def reset_session_fenced(
        self,
        session_id: str,
        *,
        request_id: str,
        expected_revision: int,
        expected_generation: str | None = None,
    ) -> tuple[dict[str, Any], bool] | None:
        """Start a fresh local child session with revision fencing and a durable retry receipt."""
        self.validate_id(session_id)
        if not request_id or len(request_id) > 128:
            raise ValueError("Session mutation request_id must contain 1–128 characters.")
        if type(expected_revision) is not int or expected_revision < 0:
            raise ValueError("Session mutation expected_revision must be a non-negative integer.")
        if expected_generation is not None and (
            not expected_generation or len(expected_generation) > 64
        ):
            raise ValueError("Session mutation expected_generation must contain 1–64 characters.")
        reset_id = (
            f"reset_{uuid5(NAMESPACE_URL, f'xaa-session-reset:{session_id}:{request_id}').hex[:24]}"
        )
        payload_digest = hashlib.sha256(
            json.dumps(
                {
                    "operation": "reset",
                    "session_id": session_id,
                    "reset_id": reset_id,
                    "expected_revision": expected_revision,
                    "expected_generation": expected_generation,
                },
                ensure_ascii=False,
                sort_keys=True,
                separators=(",", ":"),
            ).encode("utf-8")
        ).hexdigest()
        now = utc_now()
        replayed = False
        with self.runs.connection() as connection:
            connection.execute("BEGIN IMMEDIATE")
            receipt = connection.execute(
                "SELECT session_id,payload_digest FROM session_mutation_receipts "
                "WHERE request_id=?",
                (request_id,),
            ).fetchone()
            if receipt is not None:
                if (
                    receipt["session_id"] != session_id
                    or receipt["payload_digest"] != payload_digest
                ):
                    raise ChatSessionMutationConflictError("mutation_idempotency_conflict")
                child = connection.execute(
                    "SELECT 1 FROM sessions AS s JOIN cli_chat_config AS c ON c.session_id=s.id "
                    "WHERE s.id=? AND s.parent_session_id=? AND s.channel='cli' "
                    "AND s.account_id='local-user'",
                    (reset_id, session_id),
                ).fetchone()
                if child is None:
                    return None
                replayed = True
            if not replayed:
                active = connection.execute(
                    "SELECT 1 FROM runs AS r JOIN run_events AS e ON e.run_id=r.id "
                    "WHERE e.event_type='run.queued' "
                    "AND (json_extract(e.payload,'$.hermes_session_id')=? "
                    "OR json_extract(e.payload,'$.owner_session_id')=?) "
                    "AND r.state NOT IN ('completed','failed','cancelled','blocked','paused') "
                    "LIMIT 1",
                    (session_id, session_id),
                ).fetchone()
                if active is not None:
                    raise ChatSessionActiveError("Cannot reset a session while its run is active.")
                source = connection.execute(
                    "SELECT s.title,s.end_reason,s.runtime_revision,s.runtime_generation,"
                    "c.model,c.workspace,c.git_branch,c.mode FROM sessions AS s "
                    "JOIN cli_chat_config AS c ON c.session_id=s.id "
                    "WHERE s.id=? AND s.channel='cli' AND s.account_id='local-user'",
                    (session_id,),
                ).fetchone()
                if source is None:
                    return None
                if int(source["runtime_revision"]) != expected_revision:
                    raise ChatSessionMutationConflictError("session_revision_conflict")
                if (
                    expected_generation is not None
                    and str(source["runtime_generation"]) != expected_generation
                ):
                    raise ChatSessionMutationConflictError("session_generation_conflict")
                if source["end_reason"] is not None:
                    raise ChatSessionBranchedError("Cannot reset an ended session.")
                if connection.execute("SELECT 1 FROM sessions WHERE id=?", (reset_id,)).fetchone():
                    raise ValueError("Reset session already exists.")
                connection.execute(
                    "INSERT INTO sessions(id,parent_session_id,channel,account_id,title,created_at,updated_at) "
                    "VALUES(?,?,'cli','local-user',?,?,?)",
                    (reset_id, session_id, source["title"], now, now),
                )
                connection.execute(
                    "INSERT INTO cli_chat_config(session_id,model,workspace,git_branch,mode) "
                    "VALUES(?,?,?,?,?)",
                    (
                        reset_id,
                        source["model"],
                        source["workspace"],
                        source["git_branch"],
                        source["mode"],
                    ),
                )
                connection.execute(
                    "UPDATE sessions SET ended_at=?,end_reason='session_reset',updated_at=? "
                    "WHERE id=?",
                    (now, now, session_id),
                )
                revision = connection.execute(
                    "SELECT runtime_revision FROM sessions WHERE id=?", (session_id,)
                ).fetchone()
                if revision is None:
                    raise RuntimeError("Reset source disappeared before its mutation receipt.")
                connection.execute(
                    "INSERT INTO session_mutation_receipts "
                    "(request_id,session_id,payload_digest,result_revision,created_at) "
                    "VALUES(?,?,?,?,?)",
                    (
                        request_id,
                        session_id,
                        payload_digest,
                        int(revision["runtime_revision"]),
                        now,
                    ),
                )
        record = self.get_session_summary(reset_id)
        if record is None:
            if replayed:
                return None
            raise RuntimeError("Reset chat session disappeared after it was created.")
        return record, replayed

    def rename(self, session_id: str, title: str) -> bool:
        """Change only the display title of an owned local chat session."""
        self.validate_id(session_id)
        normalized = title.strip()
        if (
            not normalized
            or len(normalized) > 80
            or any(unicodedata.category(character) in {"Cc", "Cs"} for character in normalized)
        ):
            raise ValueError("Chat title must contain 1–80 characters and no control characters.")
        with self.runs.connection() as connection:
            result = connection.execute(
                "UPDATE sessions SET title=? WHERE id=? AND channel='cli' "
                "AND account_id='local-user' AND EXISTS ("
                "SELECT 1 FROM cli_chat_config AS c WHERE c.session_id=sessions.id)",
                (normalized, session_id),
            )
            return result.rowcount == 1

    def update_hermes_metadata(
        self,
        session_id: str,
        *,
        title: str | None,
        end_reason: str | None,
        pinned: bool | None = None,
        archived: bool | None = None,
        hidden: bool | None = None,
        unread: bool | None = None,
        request_id: str,
        expected_revision: int,
        expected_generation: str | None = None,
    ) -> tuple[int, bool] | None:
        """Apply fenced, replay-safe local Hermes metadata updates."""
        self.validate_id(session_id)
        if not request_id or len(request_id) > 128:
            raise ValueError("Session mutation request_id must contain 1–128 characters.")
        if type(expected_revision) is not int or expected_revision < 0:
            raise ValueError("Session mutation expected_revision must be a non-negative integer.")
        normalized_title: str | None = None
        if title is not None:
            normalized_title = title.strip()
            if (
                not normalized_title
                or len(normalized_title) > 80
                or any(
                    unicodedata.category(character) in {"Cc", "Cs"}
                    for character in normalized_title
                )
            ):
                raise ValueError(
                    "Chat title must contain 1–80 characters and no control characters."
                )
        normalized_reason: str | None = None
        if end_reason is not None:
            normalized_reason = end_reason.strip()
            if (
                not normalized_reason
                or len(normalized_reason) > 160
                or any(
                    unicodedata.category(character) in {"Cc", "Cs"}
                    for character in normalized_reason
                )
            ):
                raise ValueError("Session end reason must contain 1–160 printable characters.")
        now = utc_now()
        mutation_payload = {
            "title": normalized_title,
            "end_reason": normalized_reason,
            "pinned": pinned,
            "archived": archived,
            "hidden": hidden,
            "unread": unread,
        }
        payload_digest = hashlib.sha256(
            json.dumps(
                {
                    "operation": "sidebar",
                    "payload": mutation_payload,
                    "expected_revision": expected_revision,
                    "expected_generation": expected_generation,
                },
                ensure_ascii=False,
                sort_keys=True,
                separators=(",", ":"),
            ).encode("utf-8")
        ).hexdigest()
        with self.runs.connection() as connection:
            connection.execute("BEGIN IMMEDIATE")
            receipt = connection.execute(
                "SELECT session_id,payload_digest,result_revision "
                "FROM session_mutation_receipts WHERE request_id=?",
                (request_id,),
            ).fetchone()
            if receipt is not None:
                if (
                    receipt["session_id"] != session_id
                    or receipt["payload_digest"] != payload_digest
                ):
                    raise ChatSessionMutationConflictError("mutation_idempotency_conflict")
                return int(receipt["result_revision"]), True
            session = connection.execute(
                "SELECT end_reason,pinned,archived,hidden,unread,runtime_revision,runtime_generation "
                "FROM sessions WHERE id=? AND channel='cli' "
                "AND account_id='local-user' AND EXISTS ("
                "SELECT 1 FROM cli_chat_config WHERE session_id=sessions.id)",
                (session_id,),
            ).fetchone()
            if session is None:
                return None
            if int(session["runtime_revision"]) != expected_revision:
                raise ChatSessionMutationConflictError("session_revision_conflict")
            if (
                expected_generation is not None
                and str(session["runtime_generation"]) != expected_generation
            ):
                raise ChatSessionMutationConflictError("session_generation_conflict")
            if normalized_reason is not None:
                if session["end_reason"] is not None:
                    if session["end_reason"] != normalized_reason:
                        raise ChatSessionEndedError(
                            "Session has already ended with a different reason."
                        )
                else:
                    active = connection.execute(
                        "SELECT 1 FROM runs AS r JOIN run_events AS e ON e.run_id=r.id "
                        "WHERE e.event_type='run.queued' "
                        "AND json_extract(e.payload,'$.hermes_session_id')=? "
                        "AND r.state NOT IN ('completed','failed','cancelled','blocked','paused') "
                        "LIMIT 1",
                        (session_id,),
                    ).fetchone()
                    if active is not None:
                        raise ChatSessionActiveError(
                            "Cannot end a session while its run is active."
                        )
            pinned_value = int(session["pinned"]) if pinned is None else int(pinned)
            archived_value = int(session["archived"]) if archived is None else int(archived)
            hidden_value = int(session["hidden"]) if hidden is None else int(hidden)
            unread_value = int(session["unread"]) if unread is None else int(unread)
            if pinned is True:
                hidden_value = 0
            connection.execute(
                "UPDATE sessions SET title=COALESCE(?,title),pinned=?,archived=?,hidden=?,unread=?,"
                "ended_at=CASE WHEN ? IS NULL THEN ended_at ELSE COALESCE(ended_at,?) END,"
                "end_reason=COALESCE(end_reason,?),updated_at=? WHERE id=?",
                (
                    normalized_title,
                    pinned_value,
                    archived_value,
                    hidden_value,
                    unread_value,
                    normalized_reason,
                    now,
                    normalized_reason,
                    now,
                    session_id,
                ),
            )
            revision_row = connection.execute(
                "SELECT runtime_revision FROM sessions WHERE id=?", (session_id,)
            ).fetchone()
            if revision_row is None:
                raise RuntimeError("Updated chat session disappeared before its mutation receipt.")
            result_revision = int(revision_row["runtime_revision"])
            connection.execute(
                "INSERT INTO session_mutation_receipts "
                "(request_id,session_id,payload_digest,result_revision,created_at) "
                "VALUES(?,?,?,?,?)",
                (
                    request_id,
                    session_id,
                    payload_digest,
                    result_revision,
                    now,
                ),
            )
        return result_revision, False

    def lock_model(self, session_id: str, model: str) -> dict[str, Any] | None:
        """Persist the confirmed model for an idle, active local API session."""
        self.validate_id(session_id)
        if not model.strip() or len(model) > 512:
            raise ValueError("Model ID must contain 1–512 characters.")
        now = utc_now()
        with self.runs.connection() as connection:
            connection.execute("BEGIN IMMEDIATE")
            active = connection.execute(
                "SELECT 1 FROM runs AS r JOIN run_events AS e ON e.run_id=r.id "
                "WHERE e.event_type='run.queued' "
                "AND json_extract(e.payload,'$.hermes_session_id')=? "
                "AND r.state NOT IN ('completed','failed','cancelled','blocked','paused') "
                "LIMIT 1",
                (session_id,),
            ).fetchone()
            if active is not None:
                raise ChatSessionActiveError(
                    "Cannot change the model while the session has an active run."
                )
            session = connection.execute(
                "SELECT end_reason FROM sessions WHERE id=? AND channel='cli' "
                "AND account_id='local-user'",
                (session_id,),
            ).fetchone()
            if session is None:
                return None
            if session["end_reason"] is not None:
                raise ChatSessionBranchedError("This session has already ended.")
            updated = connection.execute(
                "UPDATE cli_chat_config SET model=? WHERE session_id=?",
                (model, session_id),
            )
            if updated.rowcount != 1:
                return None
            connection.execute("UPDATE sessions SET updated_at=? WHERE id=?", (now, session_id))
        return self.get_session_summary(session_id)

    def list_acp(
        self, *, workspace: str, mode: ChatMode | None = None, after: str = "", limit: int = 50
    ) -> list[dict[str, str]]:
        """List ACP sessions in this workspace and optional permission mode."""
        if after and re.fullmatch(r"[0-9a-f]{32}", after) is None:
            raise ValueError("Invalid ACP session cursor.")
        if not 1 <= limit <= 50:
            raise ValueError("ACP session page size must be 1–50.")
        mode_filter = "AND c.mode=? " if mode is not None else ""
        params: tuple[Any, ...] = (
            (workspace, mode, after, limit) if mode is not None else (workspace, after, limit)
        )
        with self.runs.connection() as connection:
            rows = connection.execute(
                "SELECT s.id,s.title,s.updated_at FROM sessions AS s "
                "JOIN cli_chat_config AS c ON c.session_id=s.id "
                "WHERE s.channel='cli' AND s.account_id='local-user' "
                "AND c.workspace=? " + mode_filter + "AND s.id>? "
                "AND length(s.id)=32 AND s.id NOT GLOB '*[^0-9a-f]*' "
                "ORDER BY s.id LIMIT ?",
                params,
            ).fetchall()
        return [dict(row) for row in rows]

    def set_acp_configuration(
        self,
        session_id: str,
        *,
        expected_model: str,
        model: str,
        expected_mode: ChatMode,
        mode: ChatMode,
        workspace: str,
    ) -> bool:
        """Change session model/mode only when its currently scoped settings still match."""
        if re.fullmatch(r"[0-9a-f]{32}", session_id) is None:
            raise ValueError("ACP session ID must be a lowercase UUID hex string.")
        self._validate_settings(expected_model, workspace, expected_mode)
        self._validate_settings(model, workspace, mode)
        with self.runs.connection() as connection:
            connection.execute("BEGIN IMMEDIATE")
            result = connection.execute(
                "UPDATE cli_chat_config SET model=?,mode=? WHERE session_id=? AND model=? "
                "AND workspace=? AND mode=? "
                "AND EXISTS (SELECT 1 FROM sessions AS s WHERE s.id=cli_chat_config.session_id "
                "AND s.channel='cli' AND s.account_id='local-user')",
                (model, mode, session_id, expected_model, workspace, expected_mode),
            )
            return result.rowcount == 1

    def append_turn(
        self,
        session_id: str,
        *,
        run_id: str,
        model: str,
        workspace: str | None,
        mode: ChatMode,
        user_message: str,
        assistant_message: str,
        protocol_messages: list[dict[str, Any]] | None = None,
        require_existing_session: bool = False,
    ) -> dict[str, Any]:
        self.validate_id(session_id)
        self._validate_settings(model, workspace, mode)
        if (
            not user_message.strip()
            or len(user_message.encode("utf-8")) > MAX_SHARED_CHAT_MESSAGE_BYTES
        ):
            raise ValueError("User chat message must contain 1–8,192 UTF-8 bytes.")
        if not assistant_message.strip() or len(assistant_message) > 16000:
            raise ValueError("Assistant chat message must contain 1–16,000 characters.")
        stored_assistant = _clip_utf8(assistant_message, 6000)
        protocol_data: str | None = None
        if protocol_messages is not None:
            normalized: list[dict[str, Any]] = []
            for item in protocol_messages:
                role = item.get("role")
                if role == "assistant":
                    message: dict[str, Any] = {"role": "assistant"}
                    content = item.get("content")
                    if isinstance(content, str):
                        message["content"] = _clip_utf8(content, 6000)
                    elif content is None and "content" in item:
                        message["content"] = None
                    calls = item.get("tool_calls")
                    if isinstance(calls, list):
                        message["tool_calls"] = calls
                    if message.get("content") or message.get("tool_calls"):
                        normalized.append(message)
                elif role == "tool":
                    call_id = item.get("tool_call_id")
                    content = item.get("content")
                    if isinstance(call_id, str) and isinstance(content, str):
                        normalized.append(
                            {
                                "role": "tool",
                                "tool_call_id": call_id[:256],
                                "content": _clip_tool_result(content, 4096),
                            }
                        )
            encoded_protocol = json.dumps(
                {"messages": normalized}, ensure_ascii=False, separators=(",", ":")
            )
            if len(encoded_protocol.encode("utf-8")) <= _MAX_PROTOCOL_TURN_BYTES:
                protocol_data = encoded_protocol
            else:
                # Keep the final answer usable while explicitly recording that an
                # unusually large tool trace was omitted from the bounded session.
                protocol_data = json.dumps(
                    {
                        "messages": [
                            {"role": "assistant", "content": stored_assistant},
                            {
                                "role": "assistant",
                                "content": "[Earlier tool transcript omitted: it exceeded the saved session context limit.]",
                            },
                        ],
                        "truncated": True,
                    },
                    ensure_ascii=False,
                    separators=(",", ":"),
                )
        with self.runs.connection() as connection:
            existing_config = connection.execute(
                "SELECT 1 FROM cli_chat_config WHERE session_id=?", (session_id,)
            ).fetchone()
        branch_snapshot = _git_branch_snapshot(workspace) if existing_config is None else None
        now = utc_now()
        with self.runs.connection() as connection:
            connection.execute("BEGIN IMMEDIATE")
            saved = connection.execute(
                "SELECT model,workspace,mode FROM cli_chat_config WHERE session_id=?",
                (session_id,),
            ).fetchone()
            existing = connection.execute(
                "SELECT channel,account_id FROM sessions WHERE id=?", (session_id,)
            ).fetchone()
            if existing is not None and (
                existing["channel"] != "cli" or existing["account_id"] != "local-user"
            ):
                raise ValueError("Chat session name is already used by another session.")
            if require_existing_session and saved is None:
                raise KeyError(session_id)
            if saved is not None and (
                saved["model"] != model or saved["workspace"] != workspace or saved["mode"] != mode
            ):
                raise ValueError(
                    "Chat session settings changed. Reset the session or choose a new session ID."
                )
            if saved is None:
                connection.execute(
                    "INSERT INTO sessions(id,channel,account_id,title,created_at,updated_at) "
                    "VALUES(?,'cli','local-user',?,?,?)",
                    (session_id, f"CLI chat {session_id}", now, now),
                )
                connection.execute(
                    "INSERT INTO cli_chat_config(session_id,model,workspace,git_branch,mode) "
                    "VALUES(?,?,?,?,?)",
                    (session_id, model, workspace, branch_snapshot, mode),
                )
            run = connection.execute(
                "SELECT model,workspace,mode FROM runs WHERE id=?", (run_id,)
            ).fetchone()
            if run is None:
                raise KeyError(run_id)
            if run["model"] != model or run["workspace"] != workspace or run["mode"] != mode:
                raise ValueError("Chat turn settings must match its coordinator run.")
            if require_existing_session:
                persisted = connection.execute(
                    "SELECT 1 FROM run_events WHERE run_id=? AND event_type='session.turn_persisted' "
                    "AND json_extract(payload,'$.session_id')=? LIMIT 1",
                    (run_id, session_id),
                ).fetchone()
                if persisted is not None:
                    result = self.get(session_id)
                    if result is None:
                        raise RuntimeError("Chat session disappeared after a committed turn.")
                    return result
                prior_turn = connection.execute(
                    "SELECT role,content,protocol_data FROM messages WHERE session_id=? AND run_id=? ORDER BY sequence",
                    (session_id, run_id),
                ).fetchall()
                if prior_turn:
                    if (
                        len(prior_turn) == 2
                        and [item["role"] for item in prior_turn]
                        == [
                            "user",
                            "assistant",
                        ]
                        and prior_turn[0]["content"] == user_message
                        and prior_turn[1]["content"] == stored_assistant
                    ):
                        self.runs.record_event(
                            connection,
                            run_id,
                            "session.turn_persisted",
                            {"session_id": session_id},
                        )
                        connection.commit()
                        result = self.get(session_id)
                        if result is None:
                            raise RuntimeError("Chat session disappeared after a committed turn.")
                        return result
                    raise ValueError("This run already has an incomplete saved chat turn.")
            sequence = connection.execute(
                "SELECT COALESCE(MAX(sequence),0)+1 FROM messages WHERE session_id=?",
                (session_id,),
            ).fetchone()[0]
            connection.executemany(
                "INSERT INTO messages(id,session_id,run_id,sequence,role,content,created_at,protocol_data) "
                "VALUES(?,?,?,?,?,?,?,?)",
                (
                    (
                        f"{session_id}:{sequence}",
                        session_id,
                        run_id,
                        sequence,
                        "user",
                        user_message,
                        now,
                        None,
                    ),
                    (
                        f"{session_id}:{sequence + 1}",
                        session_id,
                        run_id,
                        sequence + 1,
                        "assistant",
                        stored_assistant,
                        now,
                        protocol_data,
                    ),
                ),
            )
            prune_through = sequence + 1 - _MAX_MESSAGES
            if prune_through > 0:
                connection.execute(
                    "INSERT OR IGNORE INTO session_message_archive "
                    "(session_id,sequence,id,run_id,role,content,protocol_data,created_at,archived_at) "
                    "SELECT session_id,sequence,id,run_id,role,content,protocol_data,created_at,? "
                    "FROM messages WHERE session_id=? AND sequence<=?",
                    (now, session_id, prune_through),
                )
            connection.execute(
                "DELETE FROM messages WHERE session_id=? AND sequence<=?",
                (session_id, prune_through),
            )
            ordered = connection.execute(
                "SELECT sequence,content,protocol_data FROM messages WHERE session_id=? ORDER BY sequence",
                (session_id,),
            ).fetchall()
            while (
                ordered
                and len(
                    json.dumps(
                        [(item["content"], item["protocol_data"]) for item in ordered],
                        ensure_ascii=False,
                    ).encode("utf-8")
                )
                > _MAX_CONTEXT_BYTES
            ):
                oldest_pair = [item["sequence"] for item in ordered[:2]]
                if not oldest_pair:
                    break
                for archived_sequence in oldest_pair:
                    connection.execute(
                        "INSERT OR IGNORE INTO session_message_archive "
                        "(session_id,sequence,id,run_id,role,content,protocol_data,created_at,archived_at) "
                        "SELECT session_id,sequence,id,run_id,role,content,protocol_data,created_at,? "
                        "FROM messages WHERE session_id=? AND sequence=?",
                        (now, session_id, archived_sequence),
                    )
                    connection.execute(
                        "DELETE FROM messages WHERE session_id=? AND sequence=?",
                        (session_id, archived_sequence),
                    )
                ordered = connection.execute(
                    "SELECT sequence,content,protocol_data FROM messages WHERE session_id=? ORDER BY sequence",
                    (session_id,),
                ).fetchall()
            connection.execute("UPDATE sessions SET updated_at=? WHERE id=?", (now, session_id))
            if require_existing_session:
                self.runs.record_event(
                    connection,
                    run_id,
                    "session.turn_persisted",
                    {"session_id": session_id},
                )
        result = self.get(session_id)
        if result is None:
            raise RuntimeError("Chat session disappeared after a committed turn.")
        return result

    @staticmethod
    def _validate_settings(model: str, workspace: str | None, mode: ChatMode) -> None:
        if not model.strip() or len(model) > 256:
            raise ValueError("Chat model identifier must contain 1–256 characters.")
        if workspace is not None and len(workspace) > 4096:
            raise ValueError("Chat workspace path exceeds 4,096 characters.")
        if mode not in {"observe", "workspace"}:
            raise ValueError("Unsupported chat mode.")

    def delete(self, session_id: str) -> bool:
        self.validate_id(session_id)
        with self.runs.connection() as connection:
            connection.execute("BEGIN IMMEDIATE")
            active = connection.execute(
                "SELECT 1 FROM runs AS r JOIN run_events AS e ON e.run_id=r.id "
                "WHERE e.event_type='run.queued' "
                "AND (json_extract(e.payload,'$.hermes_session_id')=? "
                "OR json_extract(e.payload,'$.owner_session_id')=?) "
                "AND r.state NOT IN ('completed','failed','cancelled','blocked','paused') "
                "LIMIT 1",
                (session_id, session_id),
            ).fetchone()
            if active is not None:
                raise ChatSessionActiveError("Cannot delete a session while its run is active.")
            return (
                connection.execute(
                    "DELETE FROM sessions WHERE id=? AND channel='cli' AND account_id='local-user'",
                    (session_id,),
                ).rowcount
                == 1
            )

    def delete_hermes_session_fenced(
        self,
        session_id: str,
        *,
        request_id: str,
        expected_revision: int,
        expected_generation: str | None = None,
    ) -> tuple[int, bool] | None:
        """Delete an idle local Hermes session with a durable replay receipt."""
        self.validate_id(session_id)
        if not request_id or len(request_id) > 128:
            raise ValueError("Session mutation request_id must contain 1–128 characters.")
        if type(expected_revision) is not int or expected_revision < 0:
            raise ValueError("Session mutation expected_revision must be a non-negative integer.")
        if expected_generation is not None and (
            not expected_generation or len(expected_generation) > 64
        ):
            raise ValueError("Session mutation expected_generation must contain 1–64 characters.")
        payload_digest = hashlib.sha256(
            json.dumps(
                {
                    "operation": "delete",
                    "session_id": session_id,
                    "expected_revision": expected_revision,
                    "expected_generation": expected_generation,
                },
                sort_keys=True,
                separators=(",", ":"),
            ).encode("utf-8")
        ).hexdigest()
        now = utc_now()
        with self.runs.connection() as connection:
            connection.execute("BEGIN IMMEDIATE")
            receipt = connection.execute(
                "SELECT session_id,payload_digest,result_revision "
                "FROM session_mutation_receipts WHERE request_id=?",
                (request_id,),
            ).fetchone()
            if receipt is not None:
                if (
                    receipt["session_id"] != session_id
                    or receipt["payload_digest"] != payload_digest
                ):
                    raise ChatSessionMutationConflictError("mutation_idempotency_conflict")
                return int(receipt["result_revision"]), True
            session = connection.execute(
                "SELECT runtime_revision,runtime_generation FROM sessions AS s "
                "WHERE s.id=? AND s.channel='cli' AND s.account_id='local-user' "
                "AND EXISTS (SELECT 1 FROM cli_chat_config AS c WHERE c.session_id=s.id)",
                (session_id,),
            ).fetchone()
            if session is None:
                return None
            if int(session["runtime_revision"]) != expected_revision:
                raise ChatSessionMutationConflictError("session_revision_conflict")
            if (
                expected_generation is not None
                and str(session["runtime_generation"]) != expected_generation
            ):
                raise ChatSessionMutationConflictError("session_generation_conflict")
            active = connection.execute(
                "SELECT 1 FROM runs AS r JOIN run_events AS e ON e.run_id=r.id "
                "WHERE e.event_type='run.queued' "
                "AND (json_extract(e.payload,'$.hermes_session_id')=? "
                "OR json_extract(e.payload,'$.owner_session_id')=?) "
                "AND r.state NOT IN ('completed','failed','cancelled','blocked','paused') "
                "LIMIT 1",
                (session_id, session_id),
            ).fetchone()
            if active is not None:
                raise ChatSessionActiveError("Cannot delete a session while its run is active.")
            deleted = connection.execute(
                "DELETE FROM sessions WHERE id=? AND channel='cli' AND account_id='local-user' "
                "AND EXISTS (SELECT 1 FROM cli_chat_config AS c WHERE c.session_id=sessions.id)",
                (session_id,),
            ).rowcount
            if deleted != 1:
                return None
            connection.execute(
                "INSERT INTO session_mutation_receipts "
                "(request_id,session_id,payload_digest,result_revision,created_at) "
                "VALUES(?,?,?,?,?)",
                (request_id, session_id, payload_digest, expected_revision, now),
            )
            return expected_revision, False

    def delete_many(self, session_ids: list[str]) -> tuple[int, list[str]]:
        """Delete selected owned local sessions in one transaction, skipping active runs."""
        if len(session_ids) > 500:
            raise ValueError("At most 500 sessions may be deleted at once.")
        normalized = list(dict.fromkeys(session_ids))
        for session_id in normalized:
            self.validate_id(session_id)
        if not normalized:
            return 0, []

        placeholders = ",".join("?" for _ in normalized)
        with self.runs.connection() as connection:
            connection.execute("BEGIN IMMEDIATE")
            active_rows = connection.execute(
                "SELECT DISTINCT s.id AS session_id "
                "FROM sessions AS s JOIN cli_chat_config AS c ON c.session_id=s.id "
                "JOIN run_events AS e ON e.event_type='run.queued' "
                "AND (json_extract(e.payload,'$.hermes_session_id')=s.id "
                "OR json_extract(e.payload,'$.owner_session_id')=s.id) "
                "JOIN runs AS r ON r.id=e.run_id "
                "AND r.state NOT IN ('completed','failed','cancelled','blocked','paused') "
                "WHERE s.channel='cli' AND s.account_id='local-user' "
                "AND s.id IN (" + placeholders + ")",
                normalized,
            ).fetchall()
            active = {str(row["session_id"]) for row in active_rows}
            skipped_active = [session_id for session_id in normalized if session_id in active]
            deletable = [session_id for session_id in normalized if session_id not in active]
            if not deletable:
                return 0, skipped_active
            delete_placeholders = ",".join("?" for _ in deletable)
            result = connection.execute(
                "DELETE FROM sessions WHERE id IN ("
                + delete_placeholders
                + ") AND channel='cli' AND account_id='local-user' "
                "AND EXISTS (SELECT 1 FROM cli_chat_config AS c WHERE c.session_id=sessions.id)",
                deletable,
            )
            return result.rowcount, skipped_active

    def prune_sessions(
        self,
        *,
        older_than_days: float | None,
        last_active_before: str | None,
        last_active_after: str | None,
        started_before: str | None,
        started_after: str | None,
        cwd_prefix: str | None,
        branch_like: str | None,
        provider: str | None,
        user_id: str | None,
        chat_id: str | None,
        chat_type: str | None,
        model_like: str | None,
        title_like: str | None,
        end_reason: str | None,
        min_messages: int | None,
        max_messages: int | None,
        min_tokens: int | None,
        max_tokens: int | None,
        min_tool_calls: int | None,
        max_tool_calls: int | None,
        include_pinned: bool,
        include_archived: bool,
        dry_run: bool,
        min_cost: Decimal | None = None,
        max_cost: Decimal | None = None,
    ) -> dict[str, Any]:
        """Preview or remove at most 200 stale, ended, unpinned local sessions."""
        now = datetime.now(UTC).timestamp()
        cutoff = now - older_than_days * 86400 if older_than_days is not None else None

        def parse_time_bound(value: str | None) -> float | None:
            if value is None:
                return None
            parsed = datetime.fromisoformat(value)
            if parsed.tzinfo is None:
                parsed = parsed.replace(tzinfo=UTC)
            return parsed.timestamp()

        last_active_before_timestamp = parse_time_bound(last_active_before)
        last_active_after_timestamp = parse_time_bound(last_active_after)
        started_before_timestamp = parse_time_bound(started_before)
        started_after_timestamp = parse_time_bound(started_after)
        normalized_cwd_prefix: str | None = None
        if cwd_prefix is not None:
            normalized_cwd_prefix = cwd_prefix.strip()
            if not normalized_cwd_prefix:
                raise ValueError("Workspace path prefix cannot be empty.")
            is_drive_root = (
                len(normalized_cwd_prefix) == 3
                and normalized_cwd_prefix[1] == ":"
                and normalized_cwd_prefix[2] in "/\\"
            )
            if normalized_cwd_prefix not in {"/", "\\"} and not is_drive_root:
                normalized_cwd_prefix = normalized_cwd_prefix.rstrip("/\\") or cwd_prefix
        normalized_branch_like = branch_like.strip() if branch_like is not None else None
        if branch_like is not None and not normalized_branch_like:
            raise ValueError("Git branch filter cannot be empty.")
        with self.runs.connection() as connection:
            if not dry_run:
                connection.execute("BEGIN IMMEDIATE")
            token_counts: dict[str, int] = {}
            actual_cost_totals: dict[str, Decimal] = {}
            estimated_cost_totals: dict[str, Decimal] = {}
            sessions_with_actual_cost: set[str] = set()
            sessions_with_estimated_cost: set[str] = set()
            unknown_token_usage_sessions: set[str] = set()
            unknown_cost_sessions: set[str] = set()
            filter_tokens = min_tokens is not None or max_tokens is not None
            filter_cost = min_cost is not None or max_cost is not None
            if filter_tokens or filter_cost:
                local_session_ids = {
                    str(item["id"])
                    for item in connection.execute(
                        "SELECT id FROM sessions WHERE channel='cli' AND account_id='local-user'"
                    )
                }
                message_run_sessions: dict[str, set[str]] = {}
                linked_message_rows = connection.execute(
                    "SELECT m.session_id,m.run_id FROM messages AS m "
                    "JOIN sessions AS s ON s.id=m.session_id "
                    "WHERE s.channel='cli' AND s.account_id='local-user' "
                    "UNION ALL "
                    "SELECT a.session_id,a.run_id FROM session_message_archive AS a "
                    "JOIN sessions AS s ON s.id=a.session_id "
                    "WHERE s.channel='cli' AND s.account_id='local-user'"
                )
                for linked_row in linked_message_rows:
                    session_id = str(linked_row["session_id"])
                    run_id_value = linked_row["run_id"]
                    if not isinstance(run_id_value, str):
                        unknown_token_usage_sessions.add(session_id)
                        continue
                    message_run_sessions.setdefault(run_id_value, set()).add(session_id)
                token_run_sessions: dict[str, set[str]] = {}
                queued_rows = connection.execute(
                    "SELECT run_id,payload FROM run_events WHERE event_type='run.queued'"
                )
                for queued_row in queued_rows:
                    run_id = str(queued_row["run_id"])
                    try:
                        queued_payload: Any = json.loads(str(queued_row["payload"]))
                    except (TypeError, ValueError):
                        unknown_token_usage_sessions.update(message_run_sessions.get(run_id, set()))
                        unknown_cost_sessions.update(message_run_sessions.get(run_id, set()))
                        continue
                    if not isinstance(queued_payload, dict):
                        unknown_token_usage_sessions.update(message_run_sessions.get(run_id, set()))
                        unknown_cost_sessions.update(message_run_sessions.get(run_id, set()))
                        continue
                    session_id = cast(dict[str, Any], queued_payload).get("hermes_session_id")
                    if isinstance(session_id, str) and session_id in local_session_ids:
                        token_run_sessions.setdefault(run_id, set()).add(session_id)
                for run_id, session_ids in message_run_sessions.items():
                    unresolved = session_ids - token_run_sessions.get(run_id, set())
                    unknown_token_usage_sessions.update(unresolved)
                    unknown_cost_sessions.update(unresolved)
                token_run_ids = sorted(token_run_sessions)
                if len(token_run_ids) > _MAX_SESSION_PRUNE_RUNS:
                    raise ValueError("Usage-filter scan exceeds the 20,000-run safety limit.")
                events_by_run: dict[str, list[dict[str, Any]]] = {}
                malformed_runs: set[str] = set()
                for start in range(0, len(token_run_ids), 400):
                    batch = token_run_ids[start : start + 400]
                    placeholders = ",".join("?" for _ in batch)
                    event_rows = connection.execute(
                        "SELECT run_id,sequence,event_type,payload,created_at FROM run_events "
                        f"WHERE run_id IN ({placeholders}) ORDER BY run_id,sequence",
                        batch,
                    )
                    for event_row in event_rows:
                        run_id = str(event_row["run_id"])
                        try:
                            payload: Any = json.loads(str(event_row["payload"]))
                        except (TypeError, ValueError):
                            malformed_runs.add(run_id)
                            continue
                        if not isinstance(payload, dict):
                            malformed_runs.add(run_id)
                            continue
                        events_by_run.setdefault(run_id, []).append(
                            {
                                "sequence": int(event_row["sequence"]),
                                "event_type": str(event_row["event_type"]),
                                "payload": cast(dict[str, Any], payload),
                                "created_at": str(event_row["created_at"]),
                            }
                        )
                for run_id, session_ids in token_run_sessions.items():
                    events = events_by_run.get(run_id)
                    if not events or run_id in malformed_runs:
                        unknown_token_usage_sessions.update(session_ids)
                        unknown_cost_sessions.update(session_ids)
                        continue
                    try:
                        usage = self.runs.token_usage_from_events(events)
                    except (KeyError, TypeError, ValueError):
                        unknown_token_usage_sessions.update(session_ids)
                        usage = None
                    if usage is not None and usage["unmeasured_calls"]:
                        unknown_token_usage_sessions.update(session_ids)
                    elif usage is not None and filter_tokens:
                        for session_id in session_ids:
                            token_counts[session_id] = (
                                token_counts.get(session_id, 0) + usage["total_tokens"]
                            )
                    if filter_cost:
                        try:
                            actual_cost_total = Decimal(0)
                            estimated_cost_total = Decimal(0)
                            has_actual_cost = False
                            has_estimated_cost = False
                            inference_events = [
                                event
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
                            ]
                            for event in inference_events:
                                usage_payload = event["payload"].get("usage")
                                if usage_payload is None:
                                    continue
                                if not isinstance(usage_payload, dict):
                                    raise TypeError("Cost usage is invalid.")
                                usage_data = cast(dict[str, Any], usage_payload)
                                for field, is_actual in (
                                    ("actual_cost_usd", True),
                                    ("estimated_cost_usd", False),
                                ):
                                    raw_cost = usage_data.get(field)
                                    if raw_cost is None:
                                        continue
                                    if isinstance(raw_cost, bool):
                                        raise TypeError("Cost usage is invalid.")
                                    parsed_cost = Decimal(str(raw_cost))
                                    if not parsed_cost.is_finite() or parsed_cost < 0:
                                        raise ValueError("Cost usage is invalid.")
                                    if is_actual:
                                        actual_cost_total += parsed_cost
                                        has_actual_cost = True
                                    else:
                                        estimated_cost_total += parsed_cost
                                        has_estimated_cost = True
                        except (InvalidOperation, ValueError, TypeError):
                            unknown_cost_sessions.update(session_ids)
                        else:
                            for session_id in session_ids:
                                if has_actual_cost:
                                    sessions_with_actual_cost.add(session_id)
                                    actual_cost_totals[session_id] = (
                                        actual_cost_totals.get(session_id, Decimal(0))
                                        + actual_cost_total
                                    )
                                if has_estimated_cost:
                                    sessions_with_estimated_cost.add(session_id)
                                    estimated_cost_totals[session_id] = (
                                        estimated_cost_totals.get(session_id, Decimal(0))
                                        + estimated_cost_total
                                    )
            tool_call_counts: dict[str, int] = {}
            unknown_tool_call_counts: set[str] = set()
            if min_tool_calls is not None or max_tool_calls is not None:
                transcript_rows = connection.execute(
                    "SELECT m.session_id,m.protocol_data FROM messages AS m "
                    "JOIN sessions AS s ON s.id=m.session_id "
                    "WHERE s.channel='cli' AND s.account_id='local-user' "
                    "AND m.protocol_data IS NOT NULL "
                    "UNION ALL "
                    "SELECT a.session_id,a.protocol_data FROM session_message_archive AS a "
                    "JOIN sessions AS s ON s.id=a.session_id "
                    "WHERE s.channel='cli' AND s.account_id='local-user' "
                    "AND a.protocol_data IS NOT NULL"
                )
                for transcript_row in transcript_rows:
                    session_id = str(transcript_row["session_id"])
                    try:
                        protocol: Any = json.loads(str(transcript_row["protocol_data"]))
                    except (TypeError, ValueError):
                        unknown_tool_call_counts.add(session_id)
                        continue
                    if not isinstance(protocol, dict):
                        unknown_tool_call_counts.add(session_id)
                        continue
                    protocol_messages = cast(dict[str, Any], protocol).get("messages")
                    if not isinstance(protocol_messages, list):
                        unknown_tool_call_counts.add(session_id)
                        continue
                    call_count = 0
                    for raw_message in cast(list[Any], protocol_messages):
                        if not isinstance(raw_message, dict):
                            unknown_tool_call_counts.add(session_id)
                            continue
                        message = cast(dict[str, Any], raw_message)
                        if "tool_calls" not in message:
                            continue
                        calls = message["tool_calls"]
                        if isinstance(calls, list):
                            call_count += len(cast(list[Any], calls))
                        else:
                            unknown_tool_call_counts.add(session_id)
                    if call_count:
                        tool_call_counts[session_id] = (
                            tool_call_counts.get(session_id, 0) + call_count
                        )
            rows = connection.execute(
                "SELECT s.id,s.channel,s.account_id,s.title,s.created_at,s.updated_at,s.ended_at,s.end_reason,"
                "s.archived,s.pinned,c.model,"
                "c.workspace,c.git_branch,"
                "((SELECT COUNT(*) FROM messages AS m WHERE m.session_id=s.id) + "
                "(SELECT COUNT(*) FROM session_message_archive AS a WHERE a.session_id=s.id)) "
                "AS message_count,"
                "(SELECT MAX(created_at) FROM ("
                "SELECT created_at FROM messages WHERE session_id=s.id UNION ALL "
                "SELECT created_at FROM session_message_archive WHERE session_id=s.id)) "
                "AS latest_message_at "
                "FROM sessions AS s JOIN cli_chat_config AS c ON c.session_id=s.id "
                "WHERE s.channel='cli' AND s.account_id='local-user' ORDER BY s.id"
            )
            matches: list[dict[str, Any]] = []
            for row in rows:
                if (row["pinned"] and not include_pinned) or (
                    row["archived"] and not include_archived
                ):
                    continue
                title = str(row["title"] or row["id"])
                model = str(row["model"])
                if provider is not None:
                    if model.startswith("openai-compatible-profile::"):
                        profile_and_model = model.removeprefix("openai-compatible-profile::")
                        model_provider, separator, raw_model = profile_and_model.partition("::")
                        if not separator or not model_provider or not raw_model:
                            continue
                    elif model.startswith("openai-compatible::"):
                        if not model.removeprefix("openai-compatible::"):
                            continue
                        model_provider = "openai-compatible"
                    elif "::" in model:
                        continue
                    else:
                        model_provider = "lm-studio"
                    if model_provider.casefold() != provider.casefold():
                        continue
                workspace = row["workspace"]
                reason = row["end_reason"]
                message_count = int(row["message_count"])
                if title_like is not None and title_like.casefold() not in title.casefold():
                    continue
                if model_like is not None and model_like.casefold() not in model.casefold():
                    continue
                if normalized_cwd_prefix is not None:
                    if not isinstance(workspace, str):
                        continue
                    prefix = normalized_cwd_prefix
                    if prefix in {"/", "\\"}:
                        if not workspace.startswith(("/", "\\")):
                            continue
                    else:
                        candidate = workspace.replace("\\", "/")
                        compare_prefix = prefix.replace("\\", "/").rstrip("/")
                        if os.name == "nt":
                            candidate = candidate.casefold()
                            compare_prefix = compare_prefix.casefold()
                        if candidate != compare_prefix and not candidate.startswith(
                            compare_prefix + "/"
                        ):
                            continue
                if normalized_branch_like is not None:
                    git_branch = row["git_branch"]
                    if (
                        not isinstance(git_branch, str)
                        or normalized_branch_like.casefold() not in git_branch.casefold()
                    ):
                        continue
                if end_reason is not None and reason != end_reason:
                    continue
                if min_messages is not None and message_count < min_messages:
                    continue
                if max_messages is not None and message_count > max_messages:
                    continue
                session_id = str(row["id"])
                if min_tokens is not None or max_tokens is not None:
                    if session_id in unknown_token_usage_sessions:
                        continue
                    token_count = token_counts.get(session_id, 0)
                    if min_tokens is not None and token_count < min_tokens:
                        continue
                    if max_tokens is not None and token_count > max_tokens:
                        continue
                if min_cost is not None or max_cost is not None:
                    if session_id in unknown_cost_sessions:
                        continue
                    # Hermes stores actual and estimated totals separately and prunes
                    # on COALESCE(actual, estimated, 0). Apply precedence after
                    # aggregating every run linked to this session.
                    if session_id in sessions_with_actual_cost:
                        cost_total = actual_cost_totals[session_id]
                    elif session_id in sessions_with_estimated_cost:
                        cost_total = estimated_cost_totals[session_id]
                    else:
                        cost_total = Decimal(0)
                    if min_cost is not None and cost_total < min_cost:
                        continue
                    if max_cost is not None and cost_total > max_cost:
                        continue
                if user_id is not None and str(row["account_id"]) != user_id:
                    continue
                if chat_id is not None and session_id != chat_id:
                    continue
                if chat_type is not None and str(row["channel"]) != chat_type:
                    continue
                if (
                    min_tool_calls is not None or max_tool_calls is not None
                ) and session_id in unknown_tool_call_counts:
                    continue
                tool_call_count = tool_call_counts.get(session_id, 0)
                if min_tool_calls is not None and tool_call_count < min_tool_calls:
                    continue
                if max_tool_calls is not None and tool_call_count > max_tool_calls:
                    continue
                timestamps: list[float] = []
                invalid_timestamp = False
                started_at: float | None = None
                for value in (row["created_at"], row["updated_at"], row["latest_message_at"]):
                    if value is None:
                        continue
                    try:
                        parsed = datetime.fromisoformat(str(value))
                    except ValueError:
                        invalid_timestamp = True
                        break
                    if parsed.tzinfo is None:
                        parsed = parsed.replace(tzinfo=UTC)
                    value_timestamp = parsed.timestamp()
                    timestamps.append(value_timestamp)
                    if value == row["created_at"]:
                        started_at = value_timestamp
                if invalid_timestamp or not timestamps or started_at is None:
                    continue
                last_active = max(timestamps)
                if (
                    last_active_before_timestamp is not None
                    and last_active >= last_active_before_timestamp
                ):
                    continue
                if (
                    last_active_after_timestamp is not None
                    and last_active < last_active_after_timestamp
                ):
                    continue
                if started_before_timestamp is not None and started_at >= started_before_timestamp:
                    continue
                if started_after_timestamp is not None and started_at < started_after_timestamp:
                    continue
                if cutoff is not None and last_active > cutoff:
                    continue
                matches.append(
                    {
                        "id": str(row["id"]),
                        "source": "xaa",
                        "title": title,
                        "model": model,
                        "started_at": started_at,
                        "last_active": last_active,
                        "message_count": message_count,
                        "ended": row["ended_at"] is not None,
                    }
                )
                if len(matches) > _MAX_SESSION_PRUNE_MATCHES:
                    raise ValueError(
                        "Prune matches exceed the 5,000-session safety limit; add filters."
                    )
            matches.sort(key=lambda item: (item["last_active"], item["started_at"], item["id"]))
            open_matches = [item for item in matches if not item["ended"]]
            ended_matches = [item for item in matches if item["ended"]]
            ended_ids = [item["id"] for item in ended_matches]
            active_ids: set[str] = set()
            for start in range(0, len(ended_ids), 400):
                batch = ended_ids[start : start + 400]
                if not batch:
                    continue
                placeholders = ",".join("?" for _ in batch)
                active_rows = connection.execute(
                    "SELECT DISTINCT json_extract(e.payload,'$.hermes_session_id') AS session_id "
                    "FROM run_events AS e JOIN runs AS r ON r.id=e.run_id "
                    "WHERE e.event_type='run.queued' "
                    "AND json_extract(e.payload,'$.hermes_session_id') IN (" + placeholders + ") "
                    "AND r.state NOT IN ('completed','failed','cancelled','blocked','paused')",
                    batch,
                ).fetchall()
                active_ids.update(str(item["session_id"]) for item in active_rows)
            eligible = [item for item in ended_matches if item["id"] not in active_ids]

            # A compression-ended segment is part of the same conversation as
            # its chronological continuation. Keep an ancestor whenever a
            # later segment would survive this prune, and carry pinned status
            # forward through compression edges. Forks (end_reason=branched)
            # remain independent conversations.
            lineage_rows = {
                str(item["id"]): item
                for item in connection.execute(
                    "SELECT id,parent_session_id,created_at,ended_at,end_reason,pinned "
                    "FROM sessions WHERE channel='cli' AND account_id='local-user'"
                )
            }

            def compression_parent(session_id: str) -> str | None:
                child = lineage_rows.get(session_id)
                if child is None or not isinstance(child["parent_session_id"], str):
                    return None
                parent_id = str(child["parent_session_id"])
                parent = lineage_rows.get(parent_id)
                if (
                    parent is None
                    or parent["end_reason"] != "compression"
                    or not isinstance(parent["ended_at"], str)
                    or not isinstance(child["created_at"], str)
                    or not _compression_edge_precedes_parent_end(
                        str(parent["ended_at"]), str(child["created_at"])
                    )
                ):
                    return None
                return parent_id

            compression_parents = {
                session_id: compression_parent(session_id) for session_id in lineage_rows
            }
            compression_children: dict[str, list[str]] = {}
            for child_id, parent_id in compression_parents.items():
                if parent_id is not None:
                    compression_children.setdefault(parent_id, []).append(child_id)
            eligible_ids = {item["id"] for item in eligible}
            kept_ancestors: set[str] = set()
            for session_id in lineage_rows.keys() - eligible_ids:
                parent_id = compression_parents[session_id]
                visited: set[str] = set()
                while parent_id is not None and parent_id not in visited:
                    visited.add(parent_id)
                    kept_ancestors.add(parent_id)
                    parent_id = compression_parents[parent_id]

            pinned_tail: set[str] = set()
            pending_pinned = (
                []
                if include_pinned
                else [session_id for session_id, row in lineage_rows.items() if bool(row["pinned"])]
            )
            while pending_pinned:
                pinned_id = pending_pinned.pop()
                for session_id in compression_children.get(pinned_id, []):
                    if session_id not in pinned_tail:
                        pinned_tail.add(session_id)
                        pending_pinned.append(session_id)

            protected_lineage_ids = kept_ancestors | pinned_tail
            lineage_skipped = {item["id"] for item in ended_matches} & protected_lineage_ids
            preview_matches = [
                item for item in ended_matches if item["id"] not in protected_lineage_ids
            ]
            eligible = [item for item in eligible if item["id"] not in protected_lineage_ids]

            # The API deletes at most 200 sessions per request. Prefer the
            # newest 200 segments of an oversized compression chain, leaving
            # its earlier history for a later prune. For mixed batches, never
            # delete a selected ancestor whose continuation falls outside the
            # request's deletion limit.
            eligible_ids = {item["id"] for item in eligible}
            lineage_groups: dict[str, list[str]] = {}
            for item in eligible:
                session_id = item["id"]
                root_id = session_id
                visited = {session_id}
                parent_id = compression_parents[session_id]
                while (
                    parent_id is not None and parent_id in eligible_ids and parent_id not in visited
                ):
                    visited.add(parent_id)
                    root_id = parent_id
                    parent_id = compression_parents[parent_id]
                lineage_groups.setdefault(root_id, []).append(session_id)
            oversized_group = next(
                (group for group in lineage_groups.values() if len(group) > 200), None
            )
            batch_ids = (
                set(oversized_group[-200:])
                if oversized_group is not None
                else {item["id"] for item in eligible[:200]}
            )
            cap_kept_ancestors: set[str] = set()
            for session_id in lineage_rows.keys() - batch_ids:
                parent_id = compression_parents[session_id]
                visited: set[str] = set()
                while parent_id is not None and parent_id not in visited:
                    visited.add(parent_id)
                    cap_kept_ancestors.add(parent_id)
                    parent_id = compression_parents[parent_id]
            cap_protected = batch_ids & cap_kept_ancestors
            lineage_skipped.update(cap_protected)
            preview_matches = [item for item in preview_matches if item["id"] not in cap_protected]
            eligible_to_remove = [
                item
                for item in eligible
                if item["id"] in batch_ids and item["id"] not in cap_protected
            ]
            if dry_run:
                visible_preview = (
                    eligible_to_remove if oversized_group is not None else preview_matches[:200]
                )
                preview = [
                    {
                        key: item[key]
                        for key in (
                            "id",
                            "source",
                            "title",
                            "model",
                            "started_at",
                            "last_active",
                            "message_count",
                        )
                    }
                    for item in visible_preview
                ]
                return {
                    "ok": True,
                    "removed": 0,
                    "matched": len(preview_matches),
                    "skipped_open": len(open_matches),
                    "skipped_active": len(active_ids),
                    "skipped_lineage": len(lineage_skipped),
                    "oldest_last_active": preview_matches[0]["last_active"]
                    if preview_matches
                    else None,
                    "newest_last_active": preview_matches[-1]["last_active"]
                    if preview_matches
                    else None,
                    "oldest_started_at": min(
                        (item["started_at"] for item in preview_matches), default=None
                    ),
                    "newest_started_at": max(
                        (item["started_at"] for item in preview_matches), default=None
                    ),
                    "sessions": preview,
                    "preview_truncated": len(preview_matches) > len(preview),
                }
            remove_ids = [item["id"] for item in eligible_to_remove]
            for session_id in remove_ids:
                connection.execute("DELETE FROM messages WHERE session_id=?", (session_id,))
                connection.execute(
                    "DELETE FROM sessions WHERE id=? AND channel='cli' AND account_id='local-user'",
                    (session_id,),
                )
            return {
                "ok": True,
                "removed": len(remove_ids),
                "skipped_open": len(open_matches),
                "skipped_active": len(active_ids),
                "skipped_lineage": len(lineage_skipped),
                "remaining": max(0, len(eligible) - len(remove_ids)),
            }

    def delete_acp(self, session_id: str, *, model: str, workspace: str, mode: ChatMode) -> bool:
        """Delete only an ACP-shaped session matching its bound runtime settings."""
        if re.fullmatch(r"[0-9a-f]{32}", session_id) is None:
            raise ValueError("ACP session ID must be a lowercase UUID hex string.")
        if not model.strip() or len(model) > 256 or len(workspace) > 4096:
            raise ValueError("ACP session settings are invalid.")
        if mode not in {"observe", "workspace"}:
            raise ValueError("Unsupported ACP chat mode.")
        with self.runs.connection() as connection:
            connection.execute("BEGIN IMMEDIATE")
            result = connection.execute(
                "DELETE FROM sessions WHERE id=? AND channel='cli' AND account_id='local-user' "
                "AND EXISTS (SELECT 1 FROM cli_chat_config AS c WHERE c.session_id=sessions.id "
                "AND c.model=? AND c.workspace=? AND c.mode=?)",
                (session_id, model, workspace, mode),
            )
            return result.rowcount == 1

    def fork_acp(self, session_id: str, *, model: str, workspace: str, mode: ChatMode) -> str:
        """Copy an ACP transcript into an independent session with identical settings."""
        if re.fullmatch(r"[0-9a-f]{32}", session_id) is None:
            raise ValueError("ACP session ID must be a lowercase UUID hex string.")
        self._validate_settings(model, workspace, mode)
        fork_id = uuid4().hex
        now = utc_now()
        with self.runs.connection() as connection:
            connection.execute("BEGIN IMMEDIATE")
            source = connection.execute(
                "SELECT s.title,c.model,c.workspace,c.mode FROM sessions AS s "
                "JOIN cli_chat_config AS c ON c.session_id=s.id "
                "WHERE s.id=? AND s.channel='cli' AND s.account_id='local-user'",
                (session_id,),
            ).fetchone()
            if source is None or (
                source["model"] != model
                or source["workspace"] != workspace
                or source["mode"] != mode
            ):
                raise ValueError("ACP session was not found for the selected runtime settings.")
            title = f"Fork of {source['title']}"[:80]
            connection.execute(
                "INSERT INTO sessions(id,channel,account_id,title,created_at,updated_at) "
                "VALUES(?,'cli','local-user',?,?,?)",
                (fork_id, title, now, now),
            )
            connection.execute(
                "INSERT INTO cli_chat_config(session_id,model,workspace,mode) VALUES(?,?,?,?)",
                (fork_id, model, workspace, mode),
            )
            connection.execute(
                "INSERT INTO messages(id,session_id,run_id,sequence,role,content,created_at,protocol_data) "
                "SELECT lower(hex(randomblob(16))),?,run_id,sequence,role,content,created_at,protocol_data "
                "FROM messages WHERE session_id=? ORDER BY sequence",
                (fork_id, session_id),
            )
            connection.execute(
                "INSERT INTO session_message_archive "
                "(session_id,sequence,id,run_id,role,content,protocol_data,created_at,archived_at) "
                "SELECT ?,sequence,lower(hex(randomblob(16))),NULL,role,content,protocol_data,"
                "created_at,? FROM session_message_archive WHERE session_id=?",
                (fork_id, now, session_id),
            )
        return fork_id
