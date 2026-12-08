import json

import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr
from xaa.api.app import create_app
from xaa.providers.lm_studio import LMStudioProvider
from xaa.storage.cli_chat import CLIChatStore
from xaa.storage.runs import RunStore

TOKEN = "a-cli-chat-test-token-long-enough-to-authenticate"
HEADERS = {"Authorization": f"Bearer {TOKEN}"}


class QuietProvider(LMStudioProvider):
    async def close(self) -> None:
        return None


def test_acp_session_listing_filters_scope_and_cursor(workspace_tmp_path):
    store = RunStore(workspace_tmp_path / "acp-list.sqlite3")
    chat = CLIChatStore(store)
    run_id = store.create_run(
        objective="List fixture",
        acceptance_criteria=[],
        workspace=str(workspace_tmp_path),
        mode="observe",
        model="local/model",
    )["id"]
    other_run_id = store.create_run(
        objective="Other model fixture",
        acceptance_criteria=[],
        workspace=str(workspace_tmp_path),
        mode="observe",
        model="other/model",
    )["id"]
    for session_id, model in (
        ("a" * 32, "local/model"),
        ("b" * 32, "other/model"),
        ("terminal", "local/model"),
        ("c" * 32, "local/model"),
    ):
        chat.append_turn(
            session_id,
            run_id=other_run_id if model == "other/model" else run_id,
            model=model,
            workspace=str(workspace_tmp_path),
            mode="observe",
            user_message="Hello",
            assistant_message="World",
        )
    first = chat.list_acp(workspace=str(workspace_tmp_path), mode="observe", limit=1)
    second = chat.list_acp(workspace=str(workspace_tmp_path), mode="observe", after=first[0]["id"])
    assert [item["id"] for item in first + second] == ["a" * 32, "b" * 32, "c" * 32]


def test_acp_session_delete_is_idempotent_and_bound_to_session_settings(workspace_tmp_path):
    store = RunStore(workspace_tmp_path / "acp-delete.sqlite3")
    chat = CLIChatStore(store)
    run_id = store.create_run(
        objective="Create scoped sessions",
        acceptance_criteria=[],
        workspace=str(workspace_tmp_path),
        mode="observe",
        model="local/model",
    )["id"]
    session_id = "a" * 32
    chat.append_turn(
        session_id,
        run_id=run_id,
        model="local/model",
        workspace=str(workspace_tmp_path),
        mode="observe",
        user_message="Keep this session scoped.",
        assistant_message="Saved.",
    )

    assert not chat.delete_acp(
        session_id,
        model="other/model",
        workspace=str(workspace_tmp_path),
        mode="observe",
    )
    assert chat.get(session_id) is not None
    assert chat.delete_acp(
        session_id,
        model="local/model",
        workspace=str(workspace_tmp_path),
        mode="observe",
    )
    assert not chat.delete_acp(
        session_id,
        model="local/model",
        workspace=str(workspace_tmp_path),
        mode="observe",
    )
    assert chat.get(session_id) is None


def test_cli_chat_session_persists_bounded_turns_and_rejects_config_change(workspace_tmp_path):
    database = workspace_tmp_path / "cli-chat.sqlite3"
    store = RunStore(database)
    chat = CLIChatStore(store)
    run_id = store.create_run(
        objective="First turn",
        acceptance_criteria=[],
        workspace=None,
        mode="observe",
        model="local/model",
    )["id"]
    saved = chat.append_turn(
        "terminal",
        run_id=run_id,
        model="local/model",
        workspace=None,
        mode="observe",
        user_message="What is this project?",
        assistant_message="It is a local agent.",
    )
    assert saved["messages"] == [
        {"role": "user", "content": "What is this project?", "run_id": run_id, "attachments": []},
        {
            "role": "assistant",
            "content": "It is a local agent.",
            "run_id": run_id,
            "attachments": [],
        },
    ]
    reopened = CLIChatStore(RunStore(database))
    assert reopened.get("terminal") == saved
    assert reopened.get_protocol_history("terminal") == [
        {"role": "user", "content": "What is this project?"},
        {"role": "assistant", "content": "It is a local agent."},
    ]
    next_run = store.create_run(
        objective="Large reply",
        acceptance_criteria=[],
        workspace=None,
        mode="observe",
        model="local/model",
    )["id"]
    bounded = reopened.append_turn(
        "terminal",
        run_id=next_run,
        model="local/model",
        workspace=None,
        mode="observe",
        user_message="Give a long reply",
        assistant_message="😀" * 4000,
    )
    assert bounded["messages"][-1]["content"].endswith(
        "[Prior answer shortened in saved chat context; full candidate remains in run history.]"
    )
    assert sum(len(item["content"].encode("utf-8")) for item in bounded["messages"]) <= 8192
    try:
        reopened.append_turn(
            "terminal",
            run_id=run_id,
            model="different/model",
            workspace=None,
            mode="observe",
            user_message="Continue elsewhere?",
            assistant_message="No.",
        )
    except ValueError as exc:
        assert "settings changed" in str(exc)
    else:
        raise AssertionError("Session accepted a changed model without reset")
    assert reopened.delete("terminal")
    assert reopened.get("terminal") is None


def test_pruned_session_messages_remain_available_as_compacted_history(workspace_tmp_path):
    store = RunStore(workspace_tmp_path / "cli-chat-compacted-history.sqlite3")
    chat = CLIChatStore(store)
    for turn in range(7):
        run_id = store.create_run(
            objective=f"Archive turn {turn}",
            acceptance_criteria=[],
            workspace=None,
            mode="observe",
            model="local/model",
        )["id"]
        chat.append_turn(
            "archive-session",
            run_id=run_id,
            model="local/model",
            workspace=None,
            mode="observe",
            user_message=f"archived user {turn}",
            assistant_message=f"archived answer {turn}",
        )

    active = chat.get_session_messages("archive-session", limit=500, offset=0, order="oldest")
    assert active is not None and len(active) == 12
    assert active[0]["content"] == "archived user 1"
    full = chat.get_session_messages(
        "archive-session", limit=500, offset=0, order="oldest", include_compacted=True
    )
    assert full is not None and len(full) == 14
    assert full[0]["content"] == "archived user 0"
    assert full[0]["compacted"] is True
    assert "compacted" not in full[-1]

    active_conversation = chat.get("archive-session")
    assert active_conversation is not None
    assert len(active_conversation["messages"]) == 12
    assert all(not message.get("compacted") for message in active_conversation["messages"])
    visible_conversation = chat.get("archive-session", include_compacted=True)
    assert visible_conversation is not None
    assert len(visible_conversation["messages"]) == 14
    assert visible_conversation["has_older_compacted_messages"] is False
    assert visible_conversation["messages"][0]["content"] == "archived user 0"
    assert visible_conversation["messages"][0]["compacted"] is True
    assert visible_conversation["messages"][-1]["content"] == "archived answer 6"
    replay_context = chat.get_protocol_history("archive-session")
    assert "archived user 0" not in repr(replay_context)

    with TestClient(create_app(QuietProvider(), SecretStr(TOKEN), store=store)) as client:
        default_response = client.get("/chat/sessions/archive-session", headers=HEADERS)
        expanded_response = client.get(
            "/chat/sessions/archive-session?include_compacted=true", headers=HEADERS
        )
    assert default_response.status_code == 200
    assert len(default_response.json()["messages"]) == 12
    assert not any(message["compacted"] for message in default_response.json()["messages"])
    assert expanded_response.status_code == 200
    assert len(expanded_response.json()["messages"]) == 14
    assert expanded_response.json()["messages"][0]["compacted"] is True
    assert expanded_response.json()["messages"][-1]["compacted"] is False

    timeline = chat.get_session_timeline("archive-session", limit=1, after_row_id=0)
    assert timeline is not None
    assert timeline["entries"][0]["row_id"] == 1
    assert timeline["entries"][0]["preview"] == "archived user 0"
    around = chat.get_session_messages_around("archive-session", row_id=1, limit=2)
    assert around is not None
    assert around["messages"][0]["compacted"] is True
    assert [item["content"] for item in around["messages"]] == [
        "archived user 0",
        "archived answer 0",
    ]
    exported = list(chat.iter_session_export_messages("archive-session"))
    assert len(exported) == 14
    assert exported[0]["compacted"] is True
    assert chat.get_session_stats()["messages"] == 14
    assert chat.search_session_summaries("archived user 0", limit=10)[0]["session_id"] == (
        "archive-session"
    )

    child = chat.fork_session("archive-session", "archive-child")
    assert child is not None
    forked = chat.get_session_messages(
        "archive-child", limit=500, offset=0, order="oldest", include_compacted=True
    )
    assert forked is not None and [item["content"] for item in forked] == [
        item["content"] for item in full
    ]

    next_run = store.create_run(
        objective="Continue the archived session",
        acceptance_criteria=[],
        workspace=None,
        mode="observe",
        model="local/model",
    )
    with TestClient(create_app(QuietProvider(), SecretStr(TOKEN), store=store)) as client:
        appended = client.post(
            "/chat/sessions/archive-session/turn",
            headers=HEADERS,
            json={
                "run_id": next_run["id"],
                "model": "local/model",
                "workspace": None,
                "mode": "observe",
                "user_message": "Next question",
                "assistant_message": "Next answer",
            },
        )
    assert appended.status_code == 200
    assert appended.json()["messages"][0]["compacted"] is True
    assert appended.json()["messages"][-1]["content"] == "Next answer"


def test_old_compacted_session_turns_can_be_paged_for_desktop_history(workspace_tmp_path):
    store = RunStore(workspace_tmp_path / "cli-chat-compacted-pages.sqlite3")
    chat = CLIChatStore(store)
    for turn in range(16):
        run_id = store.create_run(
            objective=f"Paged turn {turn}",
            acceptance_criteria=[],
            workspace=None,
            mode="observe",
            model="local/model",
        )["id"]
        chat.append_turn(
            "paged-session",
            run_id=run_id,
            model="local/model",
            workspace=None,
            mode="observe",
            user_message=f"paged user {turn}",
            assistant_message=f"paged answer {turn}",
        )

    expanded = chat.get("paged-session", include_compacted=True)
    assert expanded is not None
    assert len(expanded["messages"]) == 24
    assert expanded["messages"][0]["content"] == "paged user 4"
    assert expanded["has_older_compacted_messages"] is True

    with TestClient(create_app(QuietProvider(), SecretStr(TOKEN), store=store)) as client:
        session_response = client.get(
            "/chat/sessions/paged-session?include_compacted=true", headers=HEADERS
        )
        page_response = client.get(
            "/api/sessions/paged-session/messages"
            "?limit=13&offset=24&order=latest&include_compacted=true"
            "&include_client_metadata=true",
            headers=HEADERS,
        )
        unauthorized_page = client.get(
            "/api/sessions/paged-session/messages"
            "?limit=13&offset=24&order=latest&include_compacted=true"
            "&include_client_metadata=true"
        )
    assert session_response.status_code == 200
    assert session_response.json()["has_older_compacted_messages"] is True
    assert unauthorized_page.status_code == 401
    assert page_response.status_code == 200
    page = page_response.json()
    assert page["pagination"]["returned"] == 8
    assert [item["content"] for item in page["data"]] == [
        "paged user 0",
        "paged answer 0",
        "paged user 1",
        "paged answer 1",
        "paged user 2",
        "paged answer 2",
        "paged user 3",
        "paged answer 3",
    ]
    assert all(item["compacted"] is True for item in page["data"])
    assert all(item["run_id"] for item in page["data"])
    assert page["data"][0]["attachments"] == []


def test_session_messages_include_only_ended_compression_ancestors(workspace_tmp_path):
    store = RunStore(workspace_tmp_path / "cli-chat-compression-ancestors.sqlite3")
    chat = CLIChatStore(store)
    for session_id, text in (
        ("compression-grandparent", "Before first compression"),
        ("compressed-parent", "Before compression"),
        ("compression-child", "After compression"),
        ("ordinary-parent", "Fork source"),
        ("ordinary-child", "Independent fork"),
    ):
        run = store.create_run(
            objective=f"Append {session_id}",
            acceptance_criteria=[],
            workspace=None,
            mode="observe",
            model="local/model",
        )
        chat.append_turn(
            session_id,
            run_id=run["id"],
            model="local/model",
            workspace=None,
            mode="observe",
            user_message=text,
            assistant_message=f"Saved: {text}",
        )
    with store.connection() as connection:
        connection.execute(
            "UPDATE sessions SET ended_at=?,end_reason='compression' WHERE id=?",
            ("2026-01-01T00:00:00+00:00", "compression-grandparent"),
        )
        connection.execute(
            "UPDATE sessions SET parent_session_id=?,created_at=?,updated_at=? WHERE id=?",
            (
                "compression-grandparent",
                "2026-01-01T00:00:01+00:00",
                "2026-01-01T00:00:01+00:00",
                "compressed-parent",
            ),
        )
        connection.execute(
            "UPDATE sessions SET ended_at=?,end_reason='compression' WHERE id=?",
            ("2026-01-01T00:00:02+00:00", "compressed-parent"),
        )
        connection.execute(
            "UPDATE sessions SET parent_session_id=?,created_at=?,updated_at=? WHERE id=?",
            (
                "compressed-parent",
                "2026-01-01T00:00:03+00:00",
                "2026-01-01T00:00:03+00:00",
                "compression-child",
            ),
        )
        connection.execute(
            "UPDATE sessions SET ended_at=?,end_reason='branched' WHERE id=?",
            ("2026-01-01T00:00:00+00:00", "ordinary-parent"),
        )
        connection.execute(
            "UPDATE sessions SET parent_session_id=?,created_at=?,updated_at=? WHERE id=?",
            (
                "ordinary-parent",
                "2026-01-01T00:00:01+00:00",
                "2026-01-01T00:00:01+00:00",
                "ordinary-child",
            ),
        )

    default = chat.get_session_messages(
        "compression-child", limit=20, offset=0, order="oldest", include_ancestors=False
    )
    native = chat.get_session_messages("compression-child", limit=20, offset=0, order="oldest")
    latest_page = chat.get_session_messages("compression-child", limit=2, offset=2, order="latest")
    expanded = chat.get_session_messages(
        "compression-child", limit=20, offset=0, order="oldest", include_ancestors=True
    )
    ordinary = chat.get_session_messages(
        "ordinary-child", limit=20, offset=0, order="oldest", include_ancestors=True
    )
    assert default is not None and [row["content"] for row in default] == [
        "After compression",
        "Saved: After compression",
    ]
    assert expanded is not None and [row["content"] for row in expanded] == [
        "Before first compression",
        "Saved: Before first compression",
        "Before compression",
        "Saved: Before compression",
        "After compression",
        "Saved: After compression",
    ]
    assert latest_page is not None and [row["content"] for row in latest_page] == [
        "Before compression",
        "Saved: Before compression",
    ]
    assert native == expanded
    assert ordinary is not None and [row["content"] for row in ordinary] == [
        "Independent fork",
        "Saved: Independent fork",
    ]

    with TestClient(create_app(QuietProvider(), SecretStr(TOKEN), store=store)) as client:
        response = client.get(
            "/api/sessions/compression-child/messages?limit=20",
            headers=HEADERS,
        )
    assert response.status_code == 200
    assert [item["content"] for item in response.json()["data"]] == [
        "Before first compression",
        "Saved: Before first compression",
        "Before compression",
        "Saved: Before compression",
        "After compression",
        "Saved: After compression",
    ]


def test_session_search_indexes_public_tool_names_but_not_arguments_or_results(
    workspace_tmp_path,
):
    database = workspace_tmp_path / "cli-chat-tool-search.sqlite3"
    store = RunStore(database)
    chat = CLIChatStore(store)
    for turn in range(7):
        run_id = store.create_run(
            objective=f"Search archive turn {turn}",
            acceptance_criteria=[],
            workspace=None,
            mode="observe",
            model="local/model",
        )["id"]
        protocol_messages = None
        if turn == 0:
            protocol_messages = [
                {
                    "role": "assistant",
                    "tool_calls": [
                        {
                            "id": "call-search-1",
                            "type": "function",
                            "function": {
                                "name": "archivedlookup",
                                "arguments": '{"query":"ARGUMENT_ONLY_93X"}',
                            },
                        }
                    ],
                },
                {
                    "role": "tool",
                    "tool_call_id": "call-search-1",
                    "content": "TOOL_RESULT_ONLY_93X",
                },
            ]
        chat.append_turn(
            "tool-search-session",
            run_id=run_id,
            model="local/model",
            workspace=None,
            mode="observe",
            user_message=f"Archive lookup question {turn}",
            assistant_message=f"Ordinary answer {turn}",
            protocol_messages=protocol_messages,
        )

    assert chat.search_session_summaries("archivedlookup", limit=10)[0]["session_id"] == (
        "tool-search-session"
    )
    assert chat.search_session_summaries("ARGUMENT_ONLY_93X", limit=10) == []
    assert chat.search_session_summaries("TOOL_RESULT_ONLY_93X", limit=10) == []

    # Rebuild from a version-2 index to verify existing profiles upgrade their FTS projection.
    with store.connection() as connection:
        connection.execute("UPDATE cli_session_search_meta SET version=2 WHERE id=1")
        connection.execute(
            "DELETE FROM cli_session_fts WHERE message_id=("
            "SELECT id FROM session_message_archive WHERE session_id=? AND role='assistant' "
            "ORDER BY sequence LIMIT 1)",
            ("tool-search-session",),
        )
    reopened = CLIChatStore(RunStore(database))
    assert reopened.search_session_summaries("archivedlookup", limit=10)[0]["session_id"] == (
        "tool-search-session"
    )
    assert reopened.search_session_summaries("ARGUMENT_ONLY_93X", limit=10) == []
    assert reopened.search_session_summaries("TOOL_RESULT_ONLY_93X", limit=10) == []


@pytest.mark.parametrize(
    ("media_type", "source_media_type"),
    [("image/png", None), ("image/png", "image/gif"), ("image/png", "image/webp")],
)
def test_shared_chat_turn_exposes_its_retained_image_artifact(
    workspace_tmp_path, media_type, source_media_type
):
    store = RunStore(workspace_tmp_path / f"shared-chat-image-{source_media_type or 'png'}.sqlite3")
    normalized = b"\x89PNG\r\n\x1a\nnormalized image fixture"
    original = b"original animated image fixture" if source_media_type else None
    run = store.create_run(
        objective="Describe the attached image",
        acceptance_criteria=[],
        workspace=None,
        mode="observe",
        model="local/model",
        image_bytes=normalized,
        image_media_type=media_type,
        image_source_bytes=original,
        image_source_media_type=source_media_type,
        image_filename="my-photo.gif"
        if source_media_type == "image/gif"
        else "my-photo.webp"
        if source_media_type
        else "my-photo.png",
    )
    with store.connection() as connection:
        source = connection.execute(
            "SELECT id,media_type,size_bytes FROM artifacts WHERE run_id=? AND provenance=?",
            (run["id"], "user.input_image_original" if source_media_type else "user.input_image"),
        ).fetchone()
    assert source is not None

    chat = CLIChatStore(store)
    saved = chat.append_turn(
        "image-conversation",
        run_id=run["id"],
        model="local/model",
        workspace=None,
        mode="observe",
        user_message="What is in this picture?",
        assistant_message="I inspected the attached picture.",
    )
    assert saved["messages"][0]["attachments"] == [
        {
            "artifact_id": source["id"],
            "filename": "my-photo.gif"
            if source_media_type == "image/gif"
            else "my-photo.webp"
            if source_media_type
            else "my-photo.png",
            "media_type": source_media_type or media_type,
            "size_bytes": source["size_bytes"],
        }
    ]
    assert saved["messages"][1]["attachments"] == []
    assert chat.get("image-conversation") == saved
    with TestClient(create_app(QuietProvider(), SecretStr(TOKEN), store=store)) as client:
        response = client.get("/chat/sessions/image-conversation", headers=HEADERS)
        assert response.status_code == 200
        assert response.json()["messages"][0]["attachments"] == saved["messages"][0]["attachments"]


@pytest.mark.parametrize(
    "media_type",
    [
        "application/pdf",
        "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        "text/plain",
        "text/markdown",
        "text/csv",
        "audio/wav",
    ],
)
def test_shared_chat_turn_exposes_its_retained_document_or_audio_artifact(
    workspace_tmp_path, media_type
):
    store = RunStore(
        workspace_tmp_path / f"shared-chat-attachment-{media_type.rsplit('/', 1)[-1]}.sqlite3"
    )
    data = b"RIFF\x00\x00\x00\x00WAVE" if media_type == "audio/wav" else b"retained source file"
    run = store.create_run(
        objective="Read the attached file",
        acceptance_criteria=[],
        workspace=None,
        mode="observe",
        model="local/model",
        document_bytes=data,
        document_media_type=media_type,
        document_text="Extracted untrusted reference text.",
        document_filename="native-note.wav" if media_type == "audio/wav" else "source-file",
    )
    with store.connection() as connection:
        source = connection.execute(
            "SELECT id,media_type,size_bytes FROM artifacts WHERE run_id=? AND provenance=?",
            (run["id"], "user.input_document"),
        ).fetchone()
    assert source is not None

    saved = CLIChatStore(store).append_turn(
        "document-conversation",
        run_id=run["id"],
        model="local/model",
        workspace=None,
        mode="observe",
        user_message="Please review this attachment.",
        assistant_message="I reviewed the attachment.",
    )
    assert saved["messages"][0]["attachments"] == [
        {
            "artifact_id": source["id"],
            "filename": "native-note.wav"
            if media_type == "audio/wav"
            else "source-file."
            + {
                "application/pdf": "pdf",
                "application/vnd.openxmlformats-officedocument.wordprocessingml.document": "docx",
                "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet": "xlsx",
                "text/plain": "txt",
                "text/markdown": "md",
                "text/csv": "csv",
            }[media_type],
            "media_type": media_type,
            "size_bytes": source["size_bytes"],
        }
    ]
    with TestClient(create_app(QuietProvider(), SecretStr(TOKEN), store=store)) as client:
        response = client.get("/chat/sessions/document-conversation", headers=HEADERS)
        assert response.status_code == 200
        assert response.json()["messages"][0]["attachments"] == saved["messages"][0]["attachments"]


def test_shared_chat_accepts_8192_utf8_bytes_and_rejects_larger_messages(workspace_tmp_path):
    store = RunStore(workspace_tmp_path / "shared-chat-message-limit.sqlite3")
    chat = CLIChatStore(store)
    run_id = store.create_run(
        objective="Save a large shared turn",
        acceptance_criteria=[],
        workspace=None,
        mode="observe",
        model="local/model",
    )["id"]
    message = "\0" * 8192
    saved = chat.append_turn(
        "large-turn",
        run_id=run_id,
        model="local/model",
        workspace=None,
        mode="observe",
        user_message=message,
        assistant_message="Saved.",
    )
    assert saved["messages"][0]["content"] == message
    assert len(message.encode("utf-8")) == 8192
    try:
        chat.append_turn(
            "too-large",
            run_id=run_id,
            model="local/model",
            workspace=None,
            mode="observe",
            user_message="x" * 8193,
            assistant_message="Rejected.",
        )
    except ValueError as exc:
        assert "8,192 UTF-8 bytes" in str(exc)
    else:
        raise AssertionError("Shared chat accepted a message larger than 8,192 bytes")


def test_session_protocol_history_round_trips_tool_call_sequence(workspace_tmp_path):
    store = RunStore(workspace_tmp_path / "cli-chat-protocol-history.sqlite3")
    chat = CLIChatStore(store)
    run_id = store.create_run(
        objective="Save a tool-assisted session turn",
        acceptance_criteria=[],
        workspace=None,
        mode="observe",
        model="local/model",
    )["id"]
    protocol = [
        {
            "role": "assistant",
            "content": None,
            "tool_calls": [
                {
                    "id": "call-public-1",
                    "type": "function",
                    "function": {"name": "workspace.list_files", "arguments": "{}"},
                }
            ],
        },
        {"role": "tool", "tool_call_id": "call-public-1", "content": '{"items":[]} '},
        {"role": "assistant", "content": "The folder is empty."},
    ]
    chat.append_turn(
        "protocol-session",
        run_id=run_id,
        model="local/model",
        workspace=None,
        mode="observe",
        user_message="List the folder.",
        assistant_message="The folder is empty.",
        protocol_messages=protocol,
    )

    assert chat.get_protocol_history("protocol-session") == [
        {"role": "user", "content": "List the folder."},
        *protocol,
    ]


def test_oversized_session_protocol_saves_bounded_text_fallback(workspace_tmp_path):
    store = RunStore(workspace_tmp_path / "cli-chat-protocol-overflow.sqlite3")
    chat = CLIChatStore(store)
    run_id = store.create_run(
        objective="Save a bounded protocol fallback",
        acceptance_criteria=[],
        workspace=None,
        mode="observe",
        model="local/model",
    )["id"]
    chat.append_turn(
        "protocol-overflow",
        run_id=run_id,
        model="local/model",
        workspace=None,
        mode="observe",
        user_message="Run the large tool.",
        assistant_message="The operation completed.",
        protocol_messages=[
            {
                "role": "assistant",
                "tool_calls": [
                    {
                        "id": "large-call",
                        "type": "function",
                        "function": {"name": "workspace.read_file", "arguments": "x" * 50_000},
                    }
                ],
            },
            {"role": "tool", "tool_call_id": "large-call", "content": "x" * 5000},
            {"role": "assistant", "content": "The operation completed."},
        ],
    )

    history = chat.get_protocol_history("protocol-overflow")
    assert history[0] == {"role": "user", "content": "Run the large tool."}
    assert history[1] == {"role": "assistant", "content": "The operation completed."}
    assert history[2]["role"] == "assistant"
    assert "omitted" in history[2]["content"]
    assert len(json.dumps(history, ensure_ascii=False).encode("utf-8")) <= 8192


def test_chat_sessions_can_be_opened_for_desktop_and_listed_across_clients(workspace_tmp_path):
    store = RunStore(workspace_tmp_path / "shared-chat-session.sqlite3")
    chat = CLIChatStore(store)
    opened = chat.ensure_session(
        "desktop-thread",
        model="local/model",
        workspace=None,
        mode="observe",
    )
    assert opened == {
        "session_id": "desktop-thread",
        "title": "desktop-thread",
        "model": "local/model",
        "workspace": None,
        "mode": "observe",
        "messages": [],
    }
    listed = chat.list_sessions()
    assert len(listed) == 1
    assert listed[0]["session_id"] == "desktop-thread"
    assert listed[0]["title"] == "desktop-thread"
    assert listed[0]["model"] == "local/model"
    assert listed[0]["workspace"] is None
    assert listed[0]["mode"] == "observe"
    assert isinstance(listed[0]["updated_at"], str)
    try:
        chat.ensure_session(
            "desktop-thread",
            model="different/model",
            workspace=None,
            mode="observe",
        )
    except ValueError as exc:
        assert "settings changed" in str(exc)
    else:
        raise AssertionError("Shared session accepted incompatible runtime settings")


def test_chat_session_persists_a_bounded_git_branch_snapshot(workspace_tmp_path, monkeypatch):
    store = RunStore(workspace_tmp_path / "chat-git-branch.sqlite3")
    chat = CLIChatStore(store)
    monkeypatch.setattr(
        "xaa.runtime.git_tools.current_git_branch", lambda _workspace: "feature/test"
    )

    chat.ensure_session(
        "git-branch-thread",
        model="local/model",
        workspace=str(workspace_tmp_path),
        mode="observe",
    )

    with store.connection() as connection:
        branch = connection.execute(
            "SELECT git_branch FROM cli_chat_config WHERE session_id='git-branch-thread'"
        ).fetchone()[0]
    assert branch == "feature/test"

    run = store.create_run(
        objective="Persist a branch through direct turn creation",
        acceptance_criteria=[],
        workspace=str(workspace_tmp_path),
        mode="observe",
        model="local/model",
    )
    chat.append_turn(
        "git-branch-direct-thread",
        run_id=run["id"],
        model="local/model",
        workspace=str(workspace_tmp_path),
        mode="observe",
        user_message="hello",
        assistant_message="hi",
    )
    with store.connection() as connection:
        direct_branch = connection.execute(
            "SELECT git_branch FROM cli_chat_config WHERE session_id='git-branch-direct-thread'"
        ).fetchone()[0]
    assert direct_branch == "feature/test"


def test_chat_session_title_can_be_renamed_without_changing_its_id_or_history(workspace_tmp_path):
    store = RunStore(workspace_tmp_path / "shared-chat-rename.sqlite3")
    chat = CLIChatStore(store)
    run_id = store.create_run(
        objective="Keep this chat",
        acceptance_criteria=[],
        workspace=None,
        mode="observe",
        model="local/model",
    )["id"]
    chat.append_turn(
        "desktop-thread",
        run_id=run_id,
        model="local/model",
        workspace=None,
        mode="observe",
        user_message="Remember this question",
        assistant_message="Remembered.",
    )
    before = chat.get("desktop-thread")
    assert before is not None
    assert chat.rename("desktop-thread", "  Project notes  ")
    after = chat.get("desktop-thread")
    assert after == {**before, "title": "Project notes"}
    listed = chat.list_sessions()
    assert listed[0]["session_id"] == "desktop-thread"
    assert listed[0]["title"] == "Project notes"
    assert not chat.rename("missing-session", "Project notes")


def test_chat_session_title_rejects_blank_long_and_control_values(workspace_tmp_path):
    chat = CLIChatStore(RunStore(workspace_tmp_path / "shared-chat-rename-invalid.sqlite3"))
    chat.ensure_session("desktop-thread", model="local/model", workspace=None, mode="observe")
    for title in ("   ", "x" * 81, "line\nbreak", "invalid-" + chr(0xD800)):
        try:
            chat.rename("desktop-thread", title)
        except ValueError:
            pass
        else:
            raise AssertionError("Invalid conversation title was accepted")


def test_chat_session_listing_api_is_authenticated_and_returns_shared_sessions(workspace_tmp_path):
    store = RunStore(workspace_tmp_path / "shared-chat-session-api.sqlite3")
    with TestClient(create_app(QuietProvider(), SecretStr(TOKEN), store=store)) as client:
        assert client.get("/chat/sessions").status_code == 401
        assert client.get("/chat/sessions", headers=HEADERS).json() == []
        opened = client.post(
            "/chat/sessions/desktop-thread",
            headers=HEADERS,
            json={"model": "local/model", "workspace": None, "mode": "observe"},
        )
        assert opened.status_code == 200
        assert opened.json()["title"] == "desktop-thread"
        assert opened.json()["messages"] == []
        listed = client.get("/chat/sessions", headers=HEADERS)
        assert listed.status_code == 200
        assert len(listed.json()) == 1
        assert listed.json()[0]["session_id"] == "desktop-thread"
        assert listed.json()[0]["title"] == "desktop-thread"
        conflict = client.post(
            "/chat/sessions/desktop-thread",
            headers=HEADERS,
            json={"model": "other/model", "workspace": None, "mode": "observe"},
        )
        assert conflict.status_code == 409


def test_chat_session_rename_api_is_authenticated_and_preserves_session(workspace_tmp_path):
    store = RunStore(workspace_tmp_path / "shared-chat-rename-api.sqlite3")
    with TestClient(create_app(QuietProvider(), SecretStr(TOKEN), store=store)) as client:
        path = "/chat/sessions/desktop-thread"
        preflight = client.options(
            path,
            headers={
                "Origin": "http://tauri.localhost",
                "Access-Control-Request-Method": "PATCH",
                "Access-Control-Request-Headers": "authorization,content-type",
            },
        )
        assert preflight.status_code == 200
        assert preflight.headers["access-control-allow-origin"] == "http://tauri.localhost"
        assert "PATCH" in preflight.headers["access-control-allow-methods"]
        assert client.patch(path, json={"title": "Project notes"}).status_code == 401
        assert (
            client.post(
                path,
                headers=HEADERS,
                json={"model": "local/model", "workspace": None, "mode": "observe"},
            ).status_code
            == 200
        )
        renamed = client.patch(path, headers=HEADERS, json={"title": "  Project notes  "})
        assert renamed.status_code == 200
        assert renamed.json()["session_id"] == "desktop-thread"
        assert renamed.json()["title"] == "Project notes"
        assert client.get("/chat/sessions", headers=HEADERS).json()[0]["title"] == "Project notes"
        assert client.patch(path, headers=HEADERS, json={"title": "bad\ntitle"}).status_code == 422
        assert (
            client.patch(
                "/chat/sessions/missing", headers=HEADERS, json={"title": "Missing"}
            ).status_code
            == 404
        )


def test_desktop_api_continues_terminal_session_in_the_same_sqlite_history(workspace_tmp_path):
    store = RunStore(workspace_tmp_path / "terminal-desktop-shared.sqlite3")
    chat = CLIChatStore(store)
    first_run = store.create_run(
        objective="Terminal first turn",
        acceptance_criteria=[],
        workspace=str(workspace_tmp_path),
        mode="observe",
        model="local/model",
    )["id"]
    chat.append_turn(
        "terminal-thread",
        run_id=first_run,
        model="local/model",
        workspace=str(workspace_tmp_path),
        mode="observe",
        user_message="What is here?",
        assistant_message="A fixture project.",
    )
    second_run = store.create_run(
        objective="Desktop follow-up",
        acceptance_criteria=[],
        workspace=str(workspace_tmp_path),
        mode="observe",
        model="local/model",
    )["id"]
    with TestClient(create_app(QuietProvider(), SecretStr(TOKEN), store=store)) as client:
        listed = client.get("/chat/sessions", headers=HEADERS)
        assert listed.status_code == 200
        assert listed.json()[0]["session_id"] == "terminal-thread"
        loaded = client.get("/chat/sessions/terminal-thread", headers=HEADERS)
        assert [item["content"] for item in loaded.json()["messages"]] == [
            "What is here?",
            "A fixture project.",
        ]
        continued = client.post(
            "/chat/sessions/terminal-thread/turn",
            headers=HEADERS,
            json={
                "run_id": second_run,
                "model": "local/model",
                "workspace": str(workspace_tmp_path),
                "mode": "observe",
                "user_message": "Add details.",
                "assistant_message": "It contains a sample file.",
            },
        )
        assert continued.status_code == 200
        assert [item["content"] for item in continued.json()["messages"]] == [
            "What is here?",
            "A fixture project.",
            "Add details.",
            "It contains a sample file.",
        ]
        assert {item["run_id"] for item in continued.json()["messages"]} == {
            first_run,
            second_run,
        }
        renamed = client.patch(
            "/chat/sessions/terminal-thread",
            headers=HEADERS,
            json={"title": "Project notes"},
        )
        assert renamed.status_code == 200
        assert renamed.json()["title"] == "Project notes"
        renamed_by_cli = chat.get("terminal-thread")
        assert renamed_by_cli is not None
        assert renamed_by_cli["title"] == "Project notes"
        deleted = client.delete("/chat/sessions/terminal-thread", headers=HEADERS)
        assert deleted.status_code == 204
        assert chat.get("terminal-thread") is None


def test_cli_chat_api_authenticates_and_keeps_messages_in_session_scope(workspace_tmp_path):
    store = RunStore(workspace_tmp_path / "cli-chat-api.sqlite3")
    user_message = "\0" * 8192
    run_id = store.create_run(
        objective="A saved run",
        acceptance_criteria=[],
        workspace=None,
        mode="observe",
        model="local/model",
    )["id"]
    with TestClient(create_app(QuietProvider(), SecretStr(TOKEN), store=store)) as client:
        assert client.get("/chat/sessions/default").status_code == 401
        assert client.get("/chat/sessions/default", headers=HEADERS).status_code == 404
        missing_run = client.post(
            "/chat/sessions/default/turn",
            headers=HEADERS,
            json={
                "run_id": "missing",
                "model": "local/model",
                "workspace": None,
                "mode": "observe",
                "user_message": "Hello",
                "assistant_message": "Hi",
            },
        )
        assert missing_run.status_code == 404
        saved = client.post(
            "/chat/sessions/default/turn",
            headers=HEADERS,
            json={
                "run_id": run_id,
                "model": "local/model",
                "workspace": None,
                "mode": "observe",
                "user_message": user_message,
                "assistant_message": "Hi",
            },
        )
        assert saved.status_code == 200
        assert [item["content"] for item in saved.json()["messages"]] == [user_message, "Hi"]
        too_large = client.post(
            "/chat/sessions/too-large/turn",
            headers=HEADERS,
            json={
                "run_id": run_id,
                "model": "local/model",
                "workspace": None,
                "mode": "observe",
                "user_message": user_message + "x",
                "assistant_message": "Rejected.",
            },
        )
        assert too_large.status_code == 422
        assert (
            client.get("/chat/sessions/default", headers=HEADERS).json()["messages"]
            == saved.json()["messages"]
        )
        assert client.get("/chat/sessions/other", headers=HEADERS).status_code == 404
        assert client.delete("/chat/sessions/default", headers=HEADERS).status_code == 204
        assert client.get("/chat/sessions/default", headers=HEADERS).status_code == 404


def test_acp_delete_api_is_scoped_and_idempotent(workspace_tmp_path):
    store = RunStore(workspace_tmp_path / "acp-delete-api.sqlite3")
    chat = CLIChatStore(store)
    run_id = store.create_run(
        objective="Create a durable ACP session",
        acceptance_criteria=[],
        workspace=str(workspace_tmp_path),
        mode="observe",
        model="local/model",
    )["id"]
    session_id = "b" * 32
    chat.append_turn(
        session_id,
        run_id=run_id,
        model="local/model",
        workspace=str(workspace_tmp_path),
        mode="observe",
        user_message="Hello",
        assistant_message="Hi",
    )
    path = f"/chat/acp-sessions/{session_id}"
    with TestClient(create_app(QuietProvider(), SecretStr(TOKEN), store=store)) as client:
        assert client.delete(path, params={"model": "local/model"}).status_code == 401
        mismatch = client.delete(
            path,
            headers=HEADERS,
            params={
                "model": "other/model",
                "workspace": str(workspace_tmp_path),
                "mode": "observe",
            },
        )
        assert mismatch.status_code == 204
        assert chat.get(session_id) is not None
        params = {
            "model": "local/model",
            "workspace": str(workspace_tmp_path),
            "mode": "observe",
        }
        assert client.delete(path, headers=HEADERS, params=params).status_code == 204
        assert client.delete(path, headers=HEADERS, params=params).status_code == 204
        assert chat.get(session_id) is None
        assert (
            client.delete(
                "/chat/acp-sessions/not-a-uuid",
                headers=HEADERS,
                params=params,
            ).status_code
            == 422
        )


def test_acp_configuration_change_is_authenticated_and_compare_and_set_scoped(workspace_tmp_path):
    store = RunStore(workspace_tmp_path / "acp-model.sqlite3")
    chat = CLIChatStore(store)
    run_id = store.create_run(
        objective="Create model-selectable ACP history",
        acceptance_criteria=[],
        workspace=str(workspace_tmp_path),
        mode="observe",
        model="local/model",
    )["id"]
    session_id = "d" * 32
    chat.append_turn(
        session_id,
        run_id=run_id,
        model="local/model",
        workspace=str(workspace_tmp_path),
        mode="observe",
        user_message="Keep this history.",
        assistant_message="Saved.",
    )
    path = f"/chat/acp-sessions/{session_id}/config"
    params = {
        "expected_model": "local/model",
        "model": "other/model",
        "expected_mode": "observe",
        "workspace": str(workspace_tmp_path),
        "mode": "workspace",
    }
    with TestClient(create_app(QuietProvider(), SecretStr(TOKEN), store=store)) as client:
        assert client.put(path, params=params).status_code == 401
        assert (
            client.put(path, headers=HEADERS, params={**params, "workspace": "/other"}).status_code
            == 404
        )
        assert (
            client.put(
                path, headers=HEADERS, params={**params, "expected_model": "stale/model"}
            ).status_code
            == 404
        )
        assert (
            client.put(
                path, headers=HEADERS, params={**params, "expected_mode": "workspace"}
            ).status_code
            == 404
        )
        assert client.put(path, headers=HEADERS, params=params).status_code == 204
    record = chat.get(session_id)
    assert record is not None
    assert record["model"] == "other/model"
    assert record["workspace"] == str(workspace_tmp_path)
    assert record["mode"] == "workspace"
    assert [item["content"] for item in record["messages"]] == ["Keep this history.", "Saved."]


def test_acp_fork_copies_transcript_and_keeps_runtime_scope(workspace_tmp_path):
    store = RunStore(workspace_tmp_path / "acp-fork.sqlite3")
    chat = CLIChatStore(store)
    run_id = store.create_run(
        objective="Create a forkable ACP session",
        acceptance_criteria=[],
        workspace=str(workspace_tmp_path),
        mode="observe",
        model="local/model",
    )["id"]
    session_id = "c" * 32
    chat.append_turn(
        session_id,
        run_id=run_id,
        model="local/model",
        workspace=str(workspace_tmp_path),
        mode="observe",
        user_message="First prompt",
        assistant_message="First answer",
    )
    params = {
        "model": "local/model",
        "workspace": str(workspace_tmp_path),
        "mode": "observe",
    }
    with TestClient(create_app(QuietProvider(), SecretStr(TOKEN), store=store)) as client:
        assert (
            client.post(f"/chat/acp-sessions/{session_id}/fork", params=params).status_code == 401
        )
        mismatch = client.post(
            f"/chat/acp-sessions/{session_id}/fork",
            headers=HEADERS,
            params={**params, "model": "other/model"},
        )
        assert mismatch.status_code == 404
        fork_response = client.post(
            f"/chat/acp-sessions/{session_id}/fork", headers=HEADERS, params=params
        )
        assert fork_response.status_code == 200
    fork_id = fork_response.json()["session_id"]
    assert fork_id != session_id
    forked = chat.get(fork_id)
    original = chat.get(session_id)
    assert forked is not None and original is not None
    assert forked["model"] == original["model"] == "local/model"
    assert forked["workspace"] == original["workspace"] == str(workspace_tmp_path)
    assert forked["mode"] == original["mode"] == "observe"
    assert [item["content"] for item in forked["messages"]] == [
        item["content"] for item in original["messages"]
    ]
    chat.append_turn(
        fork_id,
        run_id=run_id,
        model="local/model",
        workspace=str(workspace_tmp_path),
        mode="observe",
        user_message="Fork only",
        assistant_message="Independent answer",
    )
    assert len(chat.get(fork_id)["messages"]) == 4
    assert len(chat.get(session_id)["messages"]) == 2
