from __future__ import annotations

import hashlib
import json
import os

import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr
from xaa.api.app import (
    _procedure_search_catalog_snapshot,
    create_app,
)
from xaa.extensions.agent_plugins import (
    PluginDiagnostic,
    PluginDiscovery,
    PluginSkill,
    PluginSummary,
)
from xaa.providers.lm_studio import LMStudioProvider, ModelInfo
from xaa.runtime.procedure_tools import external_procedure_catalog_page
from xaa.storage.procedure_search_roots import (
    MAX_PROCEDURE_SEARCH_ROOTS,
    ProcedureSearchRootConflict,
    ProcedureSearchRootScan,
    ProcedureSearchRootStore,
    TrustedProjectSkillRoot,
)
from xaa.storage.runs import DATABASE_SCHEMA_VERSION, RunStore

TOKEN = "a-test-token-that-is-long-enough-to-pass-validation"


def test_trusted_project_candidates_outrank_profile_but_not_project_procedures():
    catalog = {
        "packages": [
            {
                "name": "package",
                "package_path": ".",
                "source_format": "hermes_skill",
                "skills": [
                    {
                        "name": "shared",
                        "path": "SKILL.md",
                        "description": "Shared procedure",
                        "category": "",
                        "allowed_tools": [],
                        "declared_requirements": {},
                    }
                ],
            }
        ],
        "diagnostics": [],
    }
    scans = [
        ProcedureSearchRootScan(
            root_id="project-root",
            root_path="C:/project/.agents/skills",
            scanned_at="2026-12-12T00:00:00Z",
            catalog=catalog,
            catalog_sha256="a" * 64,
            root_kind="trusted_project",
            workspace_root="C:/project",
        ),
        ProcedureSearchRootScan(
            root_id="external-root",
            root_path="C:/profiles/procedures",
            scanned_at="2026-12-12T00:00:00Z",
            catalog=catalog,
            catalog_sha256="b" * 64,
        ),
    ]

    profile_shadow = external_procedure_catalog_page(
        scans,
        limit=10,
        offset=0,
        category=None,
        available_tools=set(),
        toolsets=set(),
        current_platform="windows",
        higher_precedence_names={"shared"},
    )
    assert {
        item["root_kind"]: item["resolution"] for item in profile_shadow["external_procedures"]
    } == {"trusted_project": "unique", "external": "shadowed"}

    project_shadow = external_procedure_catalog_page(
        scans,
        limit=10,
        offset=0,
        category=None,
        available_tools=set(),
        toolsets=set(),
        current_platform="windows",
        higher_precedence_names={"shared"},
        project_precedence_names={"shared"},
    )
    assert all(item["resolution"] == "shadowed" for item in project_shadow["external_procedures"])


def test_trusted_project_skill_scan_is_workspace_bound_and_removed_with_trust(workspace_tmp_path):
    project = workspace_tmp_path / "trusted-project"
    skill_root = project / ".agents" / "skills"
    skill_root.mkdir(parents=True)
    store = RunStore(workspace_tmp_path / "trusted-project.sqlite3")
    roots = ProcedureSearchRootStore(store)

    trusted = roots.trust_project_root(str(project))
    assert isinstance(trusted, TrustedProjectSkillRoot)
    assert trusted.workspace_root == os.path.normcase(str(project.resolve()))
    assert roots.project_skill_sources(trusted.id) == (
        trusted,
        [(".agents/skills", os.path.normcase(str(skill_root.resolve())))],
    )

    scan = roots.save_project_scan(
        trusted.id,
        trusted.workspace_root,
        ".agents/skills",
        str(skill_root),
        {"packages": []},
        {},
    )
    assert scan.root_kind == "trusted_project"
    assert scan.workspace_root == trusted.workspace_root
    assert roots.list_scans() == []
    assert [item.root_id for item in roots.list_scans(workspace_root=trusted.workspace_root)] == [
        scan.root_id
    ]
    assert roots.get(scan.root_id).root_kind == "trusted_project"
    assert roots.list() == []
    assert roots.remove(scan.root_id) is False

    other_project = workspace_tmp_path / "other-project"
    other_project.mkdir()
    assert roots.list_scans(workspace_root=str(other_project)) == []
    assert roots.remove_trusted_project_root(trusted.id) is True
    assert roots.list_scans(workspace_root=trusted.workspace_root) == []
    assert roots.get(scan.root_id) is None


def test_schema_seventy_nine_upgrade_adds_project_skill_trust_without_losing_external_roots(
    workspace_tmp_path,
):
    database = workspace_tmp_path / "schema-79-project-skills.sqlite3"
    before = RunStore(database)
    external = workspace_tmp_path / "existing-external"
    external.mkdir()
    roots = ProcedureSearchRootStore(before)
    saved_root = roots.add(str(external))
    roots.save_scan(saved_root.id, {"packages": [], "diagnostics": []})
    with before.connection() as connection:
        connection.execute("DROP TABLE trusted_project_skill_scan_roots")
        connection.execute("DROP TABLE trusted_project_skill_roots")
        connection.execute("PRAGMA user_version=79")

    after = RunStore(database)
    upgraded_roots = ProcedureSearchRootStore(after)
    with after.connection() as connection:
        assert connection.execute("PRAGMA user_version").fetchone()[0] == DATABASE_SCHEMA_VERSION
        assert connection.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
        assert connection.execute("PRAGMA foreign_key_check").fetchall() == []
        assert (
            connection.execute(
                "SELECT 1 FROM sqlite_master WHERE type='table' AND name='trusted_project_skill_roots'"
            ).fetchone()
            is not None
        )
    assert upgraded_roots.list() == [saved_root]
    assert len(upgraded_roots.list_scans()) == 1


class FakeProvider(LMStudioProvider):
    async def models(self) -> list[ModelInfo]:
        return []

    async def close(self) -> None:
        return None


def test_hermes_scan_caches_private_copy_group_for_identical_copy_resolution(
    workspace_tmp_path,
):
    root = workspace_tmp_path / "external"
    first_package = root / "one"
    second_package = root / "nested" / "two"
    first_package.mkdir(parents=True)
    second_package.mkdir(parents=True)
    content = b"---\nname: shared\ndescription: A shared skill.\n---\nSame body.\n"
    (first_package / "SKILL.md").write_bytes(content)
    (second_package / "SKILL.md").write_bytes(content)
    packages = [
        PluginSummary(
            name=package.name,
            version=None,
            description=None,
            path=str(package),
            skills=[
                PluginSkill(
                    name="shared",
                    path="SKILL.md",
                    description="A shared skill.",
                    source_sha256=hashlib.sha256(content).hexdigest(),
                )
            ],
            servers=[],
        )
        for package in (first_package, second_package)
    ]
    discovery = PluginDiscovery(root=str(root), packages=packages, diagnostics=[])
    catalog = _procedure_search_catalog_snapshot(str(root), discovery)
    stored_skills = [package["skills"][0] for package in catalog["packages"]]
    expected_hash = hashlib.sha256(content).hexdigest()
    assert [skill["_identical_copy_group"] for skill in stored_skills] == [
        "hermes-copy-001",
        "hermes-copy-001",
    ]
    assert expected_hash not in json.dumps(catalog)
    assert "Same body." not in str(catalog)

    result = external_procedure_catalog_page(
        [
            ProcedureSearchRootScan(
                root_id="one-root",
                root_path=str(root),
                scanned_at="2026-12-11T00:00:00Z",
                catalog=catalog,
                catalog_sha256="0" * 64,
            )
        ],
        limit=20,
        offset=0,
        category=None,
        available_tools=set(),
        toolsets=set(),
        current_platform="windows",
    )
    entries = sorted(result["external_procedures"], key=lambda item: item["package_path"])
    assert {entry["package_path"]: entry["resolution"] for entry in entries} == {
        "nested/two": "shadowed",
        "one": "unique",
    }
    assert expected_hash not in json.dumps(result)
    assert str(root) not in json.dumps(result)


def test_schema_seventy_four_upgrade_creates_external_search_root_registry(workspace_tmp_path):
    database = workspace_tmp_path / "schema-74.sqlite3"
    initial = RunStore(database)
    with initial.connection() as connection:
        connection.execute("DROP TABLE procedure_search_roots")
        connection.execute("PRAGMA user_version=74")

    upgraded = RunStore(database)
    with upgraded.connection() as connection:
        assert connection.execute("PRAGMA user_version").fetchone()[0] == DATABASE_SCHEMA_VERSION
        assert (
            connection.execute(
                "SELECT name FROM sqlite_master WHERE type='table' AND name='procedure_search_roots'"
            ).fetchone()
            is not None
        )
        assert (
            connection.execute(
                "SELECT name FROM sqlite_master WHERE type='table' "
                "AND name='procedure_search_root_scans'"
            ).fetchone()
            is not None
        )
        columns = {
            row["name"] for row in connection.execute("PRAGMA table_info(procedure_search_roots)")
        }
        assert "root_kind" in columns
        assert connection.execute("PRAGMA integrity_check").fetchone()[0] == "ok"


def test_schema_seventy_five_upgrade_adds_external_scan_cache_and_preserves_roots(
    workspace_tmp_path,
):
    database = workspace_tmp_path / "schema-75.sqlite3"
    before = RunStore(database)
    root_path = workspace_tmp_path / "saved-root"
    root_path.mkdir()
    saved_root = ProcedureSearchRootStore(before).add(str(root_path))
    with before.connection() as connection:
        connection.execute("DROP TABLE procedure_search_root_scans")
        connection.execute("PRAGMA user_version=75")

    after = RunStore(database)
    with after.connection() as connection:
        assert connection.execute("PRAGMA user_version").fetchone()[0] == DATABASE_SCHEMA_VERSION
        assert connection.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
    assert ProcedureSearchRootStore(after).get(saved_root.id) == saved_root
    assert ProcedureSearchRootStore(after).list_scans() == []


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


def test_external_root_scan_snapshot_is_persistent_bounded_and_deleted_with_root(
    workspace_tmp_path,
):
    store = ProcedureSearchRootStore(RunStore(workspace_tmp_path / "root-scan.sqlite3"))
    root = workspace_tmp_path / "external"
    root.mkdir()
    saved = store.add(str(root))
    snapshot = {
        "packages": [
            {
                "name": "sample",
                "package_path": "nested/sample",
                "skills": [{"name": "summarize", "description": "Untrusted metadata."}],
            }
        ],
        "diagnostics": [],
    }

    expected_fingerprints = {"nested/sample/SKILL.md": "a" * 64}
    written = store.save_scan(saved.id, snapshot, source_fingerprints=expected_fingerprints)
    reopened = ProcedureSearchRootStore(RunStore(workspace_tmp_path / "root-scan.sqlite3"))
    scans = reopened.list_scans()

    assert written.catalog == snapshot
    assert written.root_path == saved.root_path
    assert len(written.catalog_sha256) == 64
    assert len(scans) == 1
    assert scans[0].catalog == snapshot
    assert scans[0].catalog_sha256 == written.catalog_sha256
    assert scans[0].source_fingerprints == expected_fingerprints
    with reopened.runs.connection() as connection:
        row = connection.execute(
            "SELECT catalog_json,source_fingerprints_json FROM procedure_search_root_scans WHERE root_id=?",
            (saved.id,),
        ).fetchone()
    assert "a" * 64 not in row["catalog_json"]
    assert "a" * 64 in row["source_fingerprints_json"]
    refreshed = {"packages": [], "diagnostics": []}
    second = reopened.save_scan(saved.id, refreshed)
    assert second.catalog == refreshed
    assert second.catalog_sha256 != written.catalog_sha256
    assert len(reopened.list_scans()) == 1
    with reopened.runs.connection() as connection:
        connection.execute(
            "UPDATE procedure_search_root_scans SET catalog_json=? WHERE root_id=?",
            ('{"packages":[],"diagnostics":[{"path":"corrupt"}]}', saved.id),
        )
    assert reopened.list_scans() == []
    with pytest.raises(ValueError, match="512 KiB"):
        reopened.save_scan(saved.id, {"large": "x" * (512 * 1024)})
    assert reopened.remove(saved.id)
    assert reopened.list_scans() == []


def test_schema_seventy_eight_upgrade_adds_private_source_fingerprints(workspace_tmp_path):
    database = workspace_tmp_path / "schema-78-fingerprints.sqlite3"
    store = ProcedureSearchRootStore(RunStore(database))
    root = workspace_tmp_path / "fingerprint-root"
    root.mkdir()
    saved = store.add(str(root))
    store.save_scan(saved.id, {"packages": [], "diagnostics": []})
    with store.runs.connection() as connection:
        connection.execute(
            "ALTER TABLE procedure_search_root_scans DROP COLUMN source_fingerprints_json"
        )
        connection.execute("PRAGMA user_version=78")

    upgraded = RunStore(database)
    with upgraded.connection() as connection:
        columns = {
            row["name"]
            for row in connection.execute("PRAGMA table_info(procedure_search_root_scans)")
        }
        assert connection.execute("PRAGMA user_version").fetchone()[0] == DATABASE_SCHEMA_VERSION
        assert "source_fingerprints_json" in columns
        assert connection.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
    migrated = ProcedureSearchRootStore(upgraded).list_scans()
    assert len(migrated) == 1
    assert migrated[0].source_fingerprints == {}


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


def test_external_root_limit_does_not_count_creation_directory(workspace_tmp_path):
    store = ProcedureSearchRootStore(RunStore(workspace_tmp_path / "root-limits.sqlite3"))
    creation = workspace_tmp_path / "creation"
    creation.mkdir()
    store.set_creation_directory(str(creation))
    for index in range(MAX_PROCEDURE_SEARCH_ROOTS):
        root = workspace_tmp_path / f"external-{index}"
        root.mkdir()
        store.add(str(root))
    assert len(store.list()) == MAX_PROCEDURE_SEARCH_ROOTS


def test_schema_seventy_six_upgrade_and_creation_directory_source(workspace_tmp_path):
    database = workspace_tmp_path / "creation-directory.sqlite3"
    before = RunStore(database)
    external_path = workspace_tmp_path / "external"
    external_path.mkdir()
    external = ProcedureSearchRootStore(before).add(str(external_path))
    with before.connection() as connection:
        connection.execute("ALTER TABLE procedure_search_roots DROP COLUMN root_kind")
        connection.execute("PRAGMA user_version=76")

    upgraded = RunStore(database)
    store = ProcedureSearchRootStore(upgraded)
    assert store.get(external.id) == external
    assert store.get_creation_directory() is None
    target = workspace_tmp_path / "future-skills"
    with pytest.raises(ValueError, match="absolute path"):
        store.set_creation_directory("relative-skills")
    created = store.set_creation_directory(str(target))
    assert created.root_kind == "creation_directory"
    assert created.root_path == os.path.normcase(str(target.resolve()))
    assert not target.exists()
    assert store.list() == [external]

    target.mkdir()
    with pytest.raises(ProcedureSearchRootConflict, match="already configured"):
        store.add(str(target))
    store.save_scan(created.id, {"packages": [], "diagnostics": []})
    replacement = workspace_tmp_path / "replacement-skills"
    replacement.mkdir()
    updated = store.set_creation_directory(str(replacement))
    assert updated.id == created.id
    assert updated.root_path == os.path.normcase(str(replacement.resolve()))
    assert all(scan.root_id != created.id for scan in store.list_scans())
    with pytest.raises(ValueError, match="changed while its scan was running"):
        store.save_scan(
            created.id,
            {"packages": [], "diagnostics": []},
            expected_root_path=created.root_path,
        )
    with upgraded.connection() as connection:
        assert connection.execute("PRAGMA user_version").fetchone()[0] == DATABASE_SCHEMA_VERSION
        assert connection.execute("PRAGMA integrity_check").fetchone()[0] == "ok"


def test_creation_directory_api_is_authenticated_and_persistent(workspace_tmp_path):
    database = workspace_tmp_path / "creation-directory-api.sqlite3"
    target = workspace_tmp_path / "configured-skills"
    skill = target / "summarize"
    skill.mkdir(parents=True)
    (skill / "SKILL.md").write_text(
        "---\nname: summarize\ndescription: Summarize selected material.\n---\n\n"
        "Summarize the selected material.\n",
        encoding="utf-8",
    )
    headers = {"Authorization": f"Bearer {TOKEN}"}
    app = create_app(FakeProvider(), SecretStr(TOKEN), store=RunStore(database))
    with TestClient(app) as client:
        assert client.get("/extensions/skill-create-directory").status_code == 401
        assert (
            client.put(
                "/extensions/skill-create-directory",
                json={"root_path": str(target)},
            ).status_code
            == 401
        )
        saved = client.put(
            "/extensions/skill-create-directory",
            headers=headers,
            json={"root_path": str(target)},
        )
        listing = client.get("/extensions/skill-create-directory", headers=headers)
        scan = client.post(f"/extensions/skill-roots/{saved.json()['id']}/scan", headers=headers)
        removed = client.delete("/extensions/skill-create-directory", headers=headers)
    assert saved.status_code == 200
    assert saved.json()["root_kind"] == "creation_directory"
    assert listing.json() == saved.json()
    assert scan.status_code == 200
    assert scan.json()["packages"][0]["skills"][0]["name"] == "summarize"
    assert removed.status_code == 204
    assert target.is_dir()
    assert ProcedureSearchRootStore(RunStore(database)).get_creation_directory() is None


def test_external_search_root_api_authenticates_persists_and_forgets_without_deleting_files(
    workspace_tmp_path, monkeypatch
):
    database = workspace_tmp_path / "api.sqlite3"
    root = workspace_tmp_path / "external-skills"
    root.mkdir()
    skill = root / "nested" / "summarize"
    skill.mkdir(parents=True)
    (skill / "SKILL.md").write_text(
        "---\nname: summarize\ndescription: Summarize selected material.\n---\n\n"
        "Read the selected input and summarize it.\n",
        encoding="utf-8",
    )
    headers = {"Authorization": f"Bearer {TOKEN}"}
    app = create_app(FakeProvider(), SecretStr(TOKEN), store=RunStore(database))

    with TestClient(app) as client:
        assert client.get("/extensions/skill-roots").status_code == 401
        assert (
            client.post("/extensions/skill-roots", json={"root_path": str(root)}).status_code == 401
        )
        assert client.post("/extensions/skill-roots/missing/scan").status_code == 401
        saved = client.post(
            "/extensions/skill-roots", headers=headers, json={"root_path": str(root)}
        )
        duplicate = client.post(
            "/extensions/skill-roots", headers=headers, json={"root_path": str(root / ".")}
        )
        scan = client.post(f"/extensions/skill-roots/{saved.json()['id']}/scan", headers=headers)
        listing = client.get("/extensions/skill-roots", headers=headers)

    assert saved.status_code == 201
    assert duplicate.status_code == 201
    assert duplicate.json()["id"] == saved.json()["id"]
    assert saved.json()["root_path"] == os.path.normcase(str(root.resolve()))
    assert scan.status_code == 200
    assert scan.json()["packages"][0]["skills"][0]["name"] == "summarize"
    assert listing.json() == [saved.json()]

    saved_scans = ProcedureSearchRootStore(RunStore(database)).list_scans()
    assert len(saved_scans) == 1
    assert saved_scans[0].catalog["packages"][0]["package_path"] == "nested/summarize"
    assert saved_scans[0].catalog["packages"][0]["skills"][0]["path"] == "SKILL.md"
    assert str(root) not in str(saved_scans[0].catalog)

    def diagnostic_with_local_path(directory: str) -> PluginDiscovery:
        return PluginDiscovery(
            root=directory,
            packages=[],
            diagnostics=[PluginDiagnostic(path=str(root / "nested"), message=f"denied: {root}")],
        )

    monkeypatch.setattr("xaa.api.app.discover_agent_plugins", diagnostic_with_local_path)
    with TestClient(app) as client:
        rescanned = client.post(
            f"/extensions/skill-roots/{saved.json()['id']}/scan", headers=headers
        )
    assert rescanned.status_code == 200
    sanitized_scans = ProcedureSearchRootStore(RunStore(database)).list_scans()
    assert len(sanitized_scans) == 1
    assert str(root) not in str(sanitized_scans[0].catalog)
    assert sanitized_scans[0].catalog["diagnostics"][0]["message"] == (
        "Owner scan reported an issue; inspect Integrations for full details."
    )
    assert sanitized_scans[0].catalog["diagnostics"][0]["path"] == "nested"

    reopened = create_app(FakeProvider(), SecretStr(TOKEN), store=RunStore(database))
    with TestClient(reopened) as client:
        assert client.get("/extensions/skill-roots", headers=headers).json() == [saved.json()]
        removed = client.delete(f"/extensions/skill-roots/{saved.json()['id']}", headers=headers)
        missing = client.delete(f"/extensions/skill-roots/{saved.json()['id']}", headers=headers)
    assert removed.status_code == 204
    assert missing.status_code == 404
    assert ProcedureSearchRootStore(RunStore(database)).list_scans() == []
    assert root.is_dir()


def test_trusted_project_skill_root_api_scans_only_explicit_project_sources(workspace_tmp_path):
    database = workspace_tmp_path / "trusted-project-api.sqlite3"
    project = workspace_tmp_path / "trusted-project"
    skill = project / ".agents" / "skills" / "summarize"
    skill.mkdir(parents=True)
    (skill / "SKILL.md").write_text(
        "---\nname: summarize\ndescription: Summarize selected material.\n---\n\n"
        "UNTRUSTED project instructions.\n",
        encoding="utf-8",
    )
    headers = {"Authorization": f"Bearer {TOKEN}"}
    app = create_app(FakeProvider(), SecretStr(TOKEN), store=RunStore(database))
    with TestClient(app) as client:
        assert client.get("/extensions/trusted-project-skill-roots").status_code == 401
        assert (
            client.post(
                "/extensions/trusted-project-skill-roots",
                json={"workspace_root": str(project)},
            ).status_code
            == 401
        )
        saved = client.post(
            "/extensions/trusted-project-skill-roots",
            headers=headers,
            json={"workspace_root": str(project)},
        )
        assert saved.status_code == 201
        project_root = saved.json()
        assert project_root["workspace_root"] == os.path.normcase(str(project.resolve()))
        listed = client.get("/extensions/trusted-project-skill-roots", headers=headers)
        assert listed.json() == [project_root]

        scan = client.post(
            f"/extensions/trusted-project-skill-roots/{project_root['id']}/scan",
            headers=headers,
        )
        assert scan.status_code == 200
        assert scan.json()["packages"][0]["skills"][0]["name"] == "summarize"
        assert "UNTRUSTED project instructions" not in json.dumps(scan.json())
        assert client.get("/extensions/skill-roots", headers=headers).json() == []

        roots = ProcedureSearchRootStore(RunStore(database))
        assert roots.list_scans() == []
        scoped = roots.list_scans(workspace_root=str(project))
        assert len(scoped) == 1
        assert scoped[0].root_kind == "trusted_project"
        assert scoped[0].workspace_root == project_root["workspace_root"]
        assert str(project) not in json.dumps(scoped[0].catalog)
        assert (
            client.post(
                f"/extensions/skill-roots/{scoped[0].root_id}/scan", headers=headers
            ).status_code
            == 404
        )
        assert (
            client.delete(
                f"/extensions/skill-roots/{scoped[0].root_id}", headers=headers
            ).status_code
            == 404
        )

        assert (
            client.delete(
                f"/extensions/trusted-project-skill-roots/{project_root['id']}"
            ).status_code
            == 401
        )
        removed = client.delete(
            f"/extensions/trusted-project-skill-roots/{project_root['id']}", headers=headers
        )
        assert removed.status_code == 204
        assert roots.list_scans(workspace_root=str(project)) == []
