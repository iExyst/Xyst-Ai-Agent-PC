from __future__ import annotations

import os

import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr
from xaa.api.app import create_app
from xaa.providers.lm_studio import LMStudioProvider, ModelInfo
from xaa.storage.procedure_search_roots import (
    MAX_PROCEDURE_SEARCH_ROOTS,
    ProcedureSearchRootConflict,
    ProcedureSearchRootStore,
)
from xaa.storage.runs import DATABASE_SCHEMA_VERSION, RunStore

TOKEN = "a-test-token-that-is-long-enough-to-pass-validation"


class FakeProvider(LMStudioProvider):
    async def models(self) -> list[ModelInfo]:
        return []

    async def close(self) -> None:
        return None


def test_schema_seventy_four_upgrade_creates_external_search_root_registry(workspace_tmp_path):
    database = workspace_tmp_path / "schema-74.sqlite3"
    initial = RunStore(database)
    with initial.connection() as connection:
        connection.execute("DROP TABLE procedure_search_roots")
        connection.execute("PRAGMA user_version=74")

    upgraded = RunStore(database)
    with upgraded.connection() as connection:
        assert (
            connection.execute("PRAGMA user_version").fetchone()[0] == DATABASE_SCHEMA_VERSION == 75
        )
        assert (
            connection.execute(
                "SELECT name FROM sqlite_master WHERE type='table' AND name='procedure_search_roots'"
            ).fetchone()
            is not None
        )
        assert connection.execute("PRAGMA integrity_check").fetchone()[0] == "ok"


def test_external_search_roots_are_canonical_persistent_and_removable(workspace_tmp_path):
    database = workspace_tmp_path / "roots.sqlite3"
    root = workspace_tmp_path / "shared skills"
    root.mkdir()
    store = ProcedureSearchRootStore(RunStore(database))

    saved = store.add(str(root))
    duplicate = store.add(str(root / "."))

    assert duplicate == saved
    assert saved.root_path == os.path.normcase(str(root.resolve()))
    assert ProcedureSearchRootStore(RunStore(database)).list() == [saved]
    assert store.remove(saved.id)
    assert store.list() == []
    assert root.is_dir()


def test_external_search_roots_require_existing_directories_and_are_bounded(workspace_tmp_path):
    store = ProcedureSearchRootStore(RunStore(workspace_tmp_path / "roots.sqlite3"))
    file_path = workspace_tmp_path / "not-a-directory.txt"
    file_path.write_text("fixture", encoding="utf-8")

    with pytest.raises(ValueError, match="accessible directory"):
        store.add(str(workspace_tmp_path / "missing"))
    with pytest.raises(ValueError, match="accessible directory"):
        store.add(str(file_path))

    roots = []
    for index in range(MAX_PROCEDURE_SEARCH_ROOTS):
        root = workspace_tmp_path / f"root-{index}"
        root.mkdir()
        roots.append(store.add(str(root)))
    overflow = workspace_tmp_path / "overflow"
    overflow.mkdir()
    with pytest.raises(ProcedureSearchRootConflict, match="At most 16"):
        store.add(str(overflow))
    assert len(store.list()) == MAX_PROCEDURE_SEARCH_ROOTS
    assert store.remove(roots[0].id)
    assert store.add(str(overflow)).root_path == os.path.normcase(str(overflow.resolve()))


def test_external_search_root_api_authenticates_persists_and_forgets_without_deleting_files(
    workspace_tmp_path,
):
    database = workspace_tmp_path / "api.sqlite3"
    root = workspace_tmp_path / "external-skills"
    root.mkdir()
    headers = {"Authorization": f"Bearer {TOKEN}"}
    app = create_app(FakeProvider(), SecretStr(TOKEN), store=RunStore(database))

    with TestClient(app) as client:
        assert client.get("/extensions/skill-roots").status_code == 401
        assert (
            client.post("/extensions/skill-roots", json={"root_path": str(root)}).status_code == 401
        )
        saved = client.post(
            "/extensions/skill-roots", headers=headers, json={"root_path": str(root)}
        )
        duplicate = client.post(
            "/extensions/skill-roots", headers=headers, json={"root_path": str(root / ".")}
        )
        listing = client.get("/extensions/skill-roots", headers=headers)

    assert saved.status_code == 201
    assert duplicate.status_code == 201
    assert duplicate.json()["id"] == saved.json()["id"]
    assert saved.json()["root_path"] == os.path.normcase(str(root.resolve()))
    assert listing.json() == [saved.json()]

    reopened = create_app(FakeProvider(), SecretStr(TOKEN), store=RunStore(database))
    with TestClient(reopened) as client:
        assert client.get("/extensions/skill-roots", headers=headers).json() == [saved.json()]
        removed = client.delete(f"/extensions/skill-roots/{saved.json()['id']}", headers=headers)
        missing = client.delete(f"/extensions/skill-roots/{saved.json()['id']}", headers=headers)
    assert removed.status_code == 204
    assert missing.status_code == 404
    assert root.is_dir()
