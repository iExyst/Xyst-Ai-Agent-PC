from pathlib import Path

import pytest
from xaa.storage.openai_files import (
    MAX_OPENAI_FILE_BYTES,
    MAX_OPENAI_FILE_COUNT,
    MAX_OPENAI_FILES_BYTES,
    OpenAIFileLimitError,
    OpenAIFileStore,
)
from xaa.storage.restore import restore_database
from xaa.storage.runs import RunStore


def test_openai_files_are_bounded_paged_and_deleted(workspace_tmp_path: Path) -> None:
    files = OpenAIFileStore(RunStore(workspace_tmp_path / "files.sqlite3"))
    created = [
        files.create(
            filename=f"note-{index}.txt",
            media_type="text/plain",
            content=f"note {index}".encode(),
        )
        for index in range(3)
    ]
    first_page = files.list(limit=2, order="asc")
    expected_ids = [
        item["id"] for item in sorted(created, key=lambda item: (item["created_at"], item["id"]))
    ]
    assert first_page["has_more"] is True
    assert [item["id"] for item in first_page["data"]] == expected_ids[:2]
    second_page = files.list(after=first_page["last_id"], limit=2, order="asc")
    assert second_page["has_more"] is False
    assert [item["id"] for item in second_page["data"]] == expected_ids[2:]

    content = files.content(created[0]["id"])
    assert content is not None
    assert content[0] == created[0]
    assert content[1] == b"note 0"
    assert files.delete(created[0]["id"]) is True
    assert files.get(created[0]["id"]) is None
    assert files.delete(created[0]["id"]) is False


def test_openai_files_survive_database_backup_and_restore(workspace_tmp_path: Path) -> None:
    original = RunStore(workspace_tmp_path / "files-source.sqlite3")
    files = OpenAIFileStore(original)
    created = files.create(
        filename="guide.md",
        media_type="text/markdown",
        content=b"# Guide\nLocal persistent file.",
    )

    backup = original.backup()
    destination = workspace_tmp_path / "restored.sqlite3"
    restore_database(backup, destination)
    restored = OpenAIFileStore(RunStore(destination))

    assert restored.get(created["id"]) == created
    content = restored.content(created["id"])
    assert content is not None and content[1] == b"# Guide\nLocal persistent file."


def test_openai_file_store_rejects_invalid_inputs_and_enforces_count(
    workspace_tmp_path: Path,
) -> None:
    files = OpenAIFileStore(RunStore(workspace_tmp_path / "files-limits.sqlite3"))
    with pytest.raises(ValueError, match="between 1 byte"):
        files.create(filename="empty.txt", media_type="text/plain", content=b"")
    with pytest.raises(ValueError, match="filename"):
        files.create(filename="../escape.txt", media_type="text/plain", content=b"x")

    created = [
        files.create(filename=f"note-{index}.txt", media_type="text/plain", content=b"x")
        for index in range(MAX_OPENAI_FILE_COUNT)
    ]
    with pytest.raises(ValueError, match="32 stored files"):
        files.create(filename="overflow.txt", media_type="text/plain", content=b"x")
    assert files.delete(created[0]["id"])
    assert files.create(filename="after-delete.txt", media_type="text/plain", content=b"x")


def test_openai_file_store_enforces_exact_aggregate_byte_limit(
    workspace_tmp_path: Path,
) -> None:
    files = OpenAIFileStore(RunStore(workspace_tmp_path / "files-total-limit.sqlite3"))
    payload = b"x" * MAX_OPENAI_FILE_BYTES
    file_count_at_limit = MAX_OPENAI_FILES_BYTES // MAX_OPENAI_FILE_BYTES

    created = [
        files.create(
            filename=f"bounded-{index}.txt",
            media_type="text/plain",
            content=payload,
        )
        for index in range(file_count_at_limit)
    ]

    assert len(created) == 16
    assert sum(item["bytes"] for item in created) == MAX_OPENAI_FILES_BYTES
    with pytest.raises(OpenAIFileLimitError, match="64 MiB"):
        files.create(filename="overflow.txt", media_type="text/plain", content=b"x")
    assert len(files.list(limit=MAX_OPENAI_FILE_COUNT)["data"]) == file_count_at_limit
