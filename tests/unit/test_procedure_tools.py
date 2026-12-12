from __future__ import annotations

import hashlib
import json

import pytest
from xaa.api.app import _procedure_search_catalog_snapshot, _procedure_search_source_fingerprints
from xaa.extensions.agent_plugins import (
    PluginSkillSourceChanged,
    discover_agent_plugins,
    read_plugin_skill,
)
from xaa.providers.lm_studio import LMStudioProvider
from xaa.runtime.coordinator import Coordinator
from xaa.runtime.procedure_tools import (
    PROCEDURE_CANDIDATE_VIEW_CONTRACT,
    PROCEDURE_CATALOG_CONTRACT,
    PROCEDURE_CATALOG_RESULT_BYTES,
    PROCEDURE_CONTENT_REVISION_CONTRACT,
    PROCEDURE_DRAFT_CONTRACT,
    PROCEDURE_READ_RESULT_BYTES,
    PROCEDURE_RESOURCE_READ_CONTRACT,
    PROCEDURE_RESOURCE_REMOVAL_CONTRACT,
    PROCEDURE_RESOURCE_REVISION_CONTRACT,
    PROCEDURE_VIEW_CONTRACT,
    ProcedureCandidateViewArguments,
    ProcedureCatalogArguments,
    bounded_procedure_catalog,
    bounded_procedure_read_result,
    external_procedure_candidate_by_id,
    external_procedure_catalog_page,
    selected_procedure_write_schema,
)
from xaa.storage.procedure_search_roots import ProcedureSearchRootScan, ProcedureSearchRootStore
from xaa.storage.runs import RunStore
from xaa.storage.skills import (
    MODEL_PROCEDURE_RESULT_BYTES,
    SkillContentRevision,
    SkillDraft,
    SkillResourceRemoval,
    SkillResourceRevision,
    ensure_model_procedure_result_bounded,
)


def test_procedure_catalog_contract_declares_bounded_read() -> None:
    contract = PROCEDURE_CATALOG_CONTRACT
    assert contract["name"] == "procedure.catalog"
    assert contract["version"] == "6"
    assert contract["permissions"] == ["procedure.catalog.read"]
    assert contract["effect"] == "read"
    assert contract["input_schema"] == ProcedureCatalogArguments.model_json_schema()
    assert contract["output_schema"]["oneOf"][0]["properties"]["procedures"]["maxItems"] == 50
    assert "external_procedures" in contract["output_schema"]["oneOf"][0]["properties"]
    assert contract["limits"]["result_bytes"] == PROCEDURE_CATALOG_RESULT_BYTES
    assert contract["timeout_seconds"] == 10
    assert "No automatic retry" in contract["retry"]
    assert {"run_id", "call_id", "tool", "version"} <= set(contract["audit"])


def test_external_candidate_view_is_read_only_and_requires_exact_catalog_identity():
    contract = PROCEDURE_CANDIDATE_VIEW_CONTRACT
    assert contract["permissions"] == ["procedure.catalog.read"]
    assert contract["effect"] == "read"
    assert contract["version"] == "3"
    assert contract["output_schema"]["oneOf"][0]["properties"]["availability"]["const"] == (
        "import_required_before_review"
    )
    assert contract["output_schema"]["oneOf"][0]["properties"]["trust"]["const"] == (
        "untrusted_filesystem_skill"
    )
    assert contract["output_schema"]["oneOf"][0]["properties"]["authority"]["const"] == (
        "view_does_not_select_or_grant_permissions"
    )
    assert {"file_path", "file_sha256"} <= set(contract["input_schema"]["required"])
    with pytest.raises(ValueError, match="normalized and package-relative"):
        ProcedureCandidateViewArguments.model_validate(
            {"candidate_id": "a" * 64, "file_path": "../outside.txt", "file_sha256": "b" * 64}
        )
    with pytest.raises(ValueError, match="normalized and package-relative"):
        ProcedureCandidateViewArguments.model_validate(
            {"candidate_id": "a" * 64, "file_path": "C:/outside.txt", "file_sha256": "b" * 64}
        )
    with pytest.raises(ValueError, match="both a listed path and its SHA-256"):
        ProcedureCandidateViewArguments.model_validate(
            {"candidate_id": "a" * 64, "file_path": "references/guide.md", "file_sha256": None}
        )
    with pytest.raises(ValueError, match="both a listed path and its SHA-256"):
        ProcedureCandidateViewArguments.model_validate(
            {"candidate_id": "a" * 64, "file_path": None, "file_sha256": "b" * 64}
        )
    assert (
        ProcedureCandidateViewArguments.model_validate(
            {"candidate_id": "a" * 64, "file_path": None, "file_sha256": None}
        ).file_path
        is None
    )
    assert (
        ProcedureCandidateViewArguments.model_validate(
            {"candidate_id": "a" * 64, "file_path": "references/guide.md", "file_sha256": "b" * 64}
        ).file_sha256
        == "b" * 64
    )


def test_external_candidate_view_resolves_only_saved_catalog_identity():
    scan = ProcedureSearchRootScan(
        root_id="root-id",
        root_path="C:/private/root",
        scanned_at="2026-12-12T00:00:00Z",
        catalog={
            "packages": [
                {
                    "name": "package",
                    "package_path": "team/package",
                    "source_format": "hermes_skill",
                    "skills": [
                        {
                            "name": "summarize",
                            "path": "SKILL.md",
                            "description": "Untrusted summary.",
                            "category": "writing",
                        }
                    ],
                }
            ]
        },
        catalog_sha256="0" * 64,
        source_fingerprints={"team/package/SKILL.md": "a" * 64},
    )
    page = external_procedure_catalog_page(
        [scan],
        limit=20,
        offset=0,
        category=None,
        available_tools=set(),
        toolsets=set(),
        current_platform="windows",
    )
    candidate_id = page["external_procedures"][0]["id"]

    selected = external_procedure_candidate_by_id([scan], candidate_id)

    assert selected is not None
    selected_scan, candidate = selected
    assert selected_scan.root_id == scan.root_id
    assert candidate["package_path"] == "team/package"
    assert candidate["skill_path"] == "SKILL.md"
    assert candidate["source_sha256"] == "a" * 64
    assert "a" * 64 not in json.dumps(page)
    legacy_scan = scan.model_copy(update={"source_fingerprints": {}})
    legacy_candidate = external_procedure_candidate_by_id([legacy_scan], candidate_id)
    assert legacy_candidate is not None
    assert legacy_candidate[1]["source_sha256"] == ""
    assert external_procedure_candidate_by_id([scan], "f" * 64) is None


def test_owner_scan_fingerprint_rejects_changed_skill_before_view(workspace_tmp_path):
    root = workspace_tmp_path / "skills"
    package = root / "team" / "writing"
    skill_dir = package / "summarize"
    skill_dir.mkdir(parents=True)
    skill_path = skill_dir / "SKILL.md"
    original = "---\nname: summarize\ndescription: Summary.\n---\nOriginal.\n"
    skill_path.write_text(original, encoding="utf-8")
    store = ProcedureSearchRootStore(RunStore(workspace_tmp_path / "scans.sqlite3"))
    saved = store.add(str(root))
    discovery = discover_agent_plugins(str(root))
    snapshot = _procedure_search_catalog_snapshot(str(root), discovery)
    fingerprints = _procedure_search_source_fingerprints(str(root), discovery)
    store.save_scan(saved.id, snapshot, source_fingerprints=fingerprints)
    scan = store.list_scans()[0]
    result = external_procedure_catalog_page(
        [scan],
        limit=10,
        offset=0,
        category=None,
        available_tools=set(),
        toolsets=set(),
        current_platform="windows",
    )
    candidate_id = result["external_procedures"][0]["id"]
    resolved = external_procedure_candidate_by_id([scan], candidate_id)
    assert resolved is not None
    _, candidate = resolved
    assert candidate["source_sha256"] == hashlib.sha256(skill_path.read_bytes()).hexdigest()
    assert candidate["source_sha256"] not in json.dumps(result)

    skill_path.write_text(original.replace("Original", "Changed"), encoding="utf-8")
    with pytest.raises(PluginSkillSourceChanged):
        read_plugin_skill(
            saved.root_path,
            candidate["package_name"],
            candidate["skill_name"],
            expected_source_sha256=candidate["source_sha256"],
            expected_source_path=candidate["skill_path"],
            expected_package_path=candidate["package_path"],
        )


def test_procedure_view_contract_lists_selected_linked_files_without_content() -> None:
    contract = PROCEDURE_VIEW_CONTRACT
    assert contract["version"] == "4"
    response = contract["output_schema"]["oneOf"][0]
    assert "linked_files" in response["required"]
    linked_files = response["properties"]["linked_files"]
    assert linked_files["maxItems"] == 32
    assert linked_files["items"]["required"] == ["path", "media_type", "sha256"]
    assert "content_base64" not in linked_files["items"]["properties"]
    assert any(
        response["properties"].get("status", {}).get("const") == "disabled"
        for response in contract["output_schema"]["oneOf"]
    )


def test_procedure_catalog_keeps_external_pagination_independent_and_bounded() -> None:
    assert ProcedureCatalogArguments.model_validate({"offset": 99}).external_offset == 0
    assert ProcedureCatalogArguments.model_validate({"external_offset": 1215}).offset == 0
    with pytest.raises(ValueError):
        ProcedureCatalogArguments.model_validate({"offset": 100})
    assert (
        ProcedureCatalogArguments.model_validate({"external_offset": 1215}).external_offset == 1215
    )
    with pytest.raises(ValueError):
        ProcedureCatalogArguments.model_validate({"external_offset": 1216})

    scan = ProcedureSearchRootScan(
        root_id="root-id",
        root_path="C:/private/root",
        scanned_at="2026-12-11T00:00:00Z",
        catalog={
            "packages": [
                {
                    "name": "package",
                    "package_path": ".",
                    "source_format": "hermes_skill",
                    "skills": [
                        {
                            "name": f"skill-{index:02d}",
                            "path": f"{index:02d}/SKILL.md",
                            "description": "untrusted",
                            "category": "",
                            "allowed_tools": [],
                            "declared_requirements": {},
                        }
                        for index in range(64)
                    ],
                },
                {
                    "name": "second-package",
                    "package_path": "second",
                    "source_format": "hermes_skill",
                    "skills": [
                        {
                            "name": "beyond-root-cap",
                            "path": "SKILL.md",
                            "description": "must not exceed the saved 64-skill root cap",
                            "category": "",
                            "allowed_tools": [],
                            "declared_requirements": {},
                        }
                    ],
                },
            ]
        },
        catalog_sha256="0" * 64,
    )
    first = external_procedure_catalog_page(
        [scan],
        limit=50,
        offset=0,
        category=None,
        available_tools=set(),
        toolsets=set(),
        current_platform="windows",
    )
    second = external_procedure_catalog_page(
        [scan],
        limit=50,
        offset=50,
        category=None,
        available_tools=set(),
        toolsets=set(),
        current_platform="windows",
    )
    assert len(first["external_procedures"]) == 50
    assert first["external_procedures"][0]["root_kind"] == "external"
    assert first["external_next_offset"] == 50
    assert len(second["external_procedures"]) == 14
    assert second["external_next_offset"] is None


def test_creation_directory_source_is_distinguished_in_catalog():
    scan = ProcedureSearchRootScan(
        root_id="creation-directory",
        root_path="C:/private/create-dir",
        root_kind="creation_directory",
        scanned_at="2026-12-11T00:00:00Z",
        catalog={
            "packages": [
                {
                    "name": "package",
                    "package_path": ".",
                    "source_format": "hermes_skill",
                    "skills": [
                        {
                            "name": "sample",
                            "path": "sample/SKILL.md",
                            "description": "sample description",
                            "category": "",
                            "allowed_tools": [],
                            "declared_requirements": {},
                        }
                    ],
                }
            ]
        },
        catalog_sha256="0" * 64,
    )
    page = external_procedure_catalog_page(
        [scan],
        limit=20,
        offset=0,
        category=None,
        available_tools=set(),
        toolsets=set(),
        current_platform="windows",
    )
    assert page["external_procedures"][0]["root_kind"] == "creation_directory"
    assert page["external_procedures"][0]["resolution"] == "unique"
    assert page["external_roots"][0]["root_kind"] == "creation_directory"
    schema = PROCEDURE_CATALOG_CONTRACT["output_schema"]["oneOf"][0]["properties"]
    assert "root_kind" in schema["external_procedures"]["items"]["properties"]
    assert "resolution" in schema["external_procedures"]["items"]["properties"]


def test_external_catalog_omits_exact_disabled_declared_names():
    scan = ProcedureSearchRootScan(
        root_id="disabled-filter-root",
        root_path="C:/private/disabled-root",
        scanned_at="2026-12-11T00:00:00Z",
        catalog={
            "packages": [
                {
                    "name": "package",
                    "package_path": ".",
                    "source_format": "hermes_skill",
                    "skills": [
                        {
                            "name": "Blocked Procedure",
                            "path": "blocked/SKILL.md",
                            "description": "hidden by the saved profile setting",
                            "category": "",
                            "allowed_tools": [],
                            "declared_requirements": {},
                        },
                        {
                            "name": "blocked procedure",
                            "path": "lowercase/SKILL.md",
                            "description": "different exact name",
                            "category": "",
                            "allowed_tools": [],
                            "declared_requirements": {},
                        },
                    ],
                }
            ]
        },
        catalog_sha256="0" * 64,
    )

    result = external_procedure_catalog_page(
        [scan],
        limit=20,
        offset=0,
        category=None,
        available_tools=set(),
        toolsets=set(),
        current_platform="windows",
        disabled_names={"Blocked Procedure"},
    )

    assert [item["skill_name"] for item in result["external_procedures"]] == ["blocked procedure"]


def test_procedure_catalog_applies_source_precedence_and_reports_same_tier_collisions():
    def scan(root_id: str, root_kind: str, *names: str) -> ProcedureSearchRootScan:
        return ProcedureSearchRootScan(
            root_id=root_id,
            root_path=f"C:/private/{root_id}",
            root_kind=root_kind,
            scanned_at="2026-12-11T00:00:00Z",
            catalog={
                "packages": [
                    {
                        "name": "package",
                        "package_path": ".",
                        "source_format": "hermes_skill",
                        "skills": [
                            {
                                "name": name,
                                "path": f"{index}-{name}/SKILL.md",
                                "description": "untrusted metadata",
                                "category": "",
                                "allowed_tools": [],
                                "declared_requirements": {},
                            }
                            for index, name in enumerate(names)
                        ],
                    }
                ]
            },
            catalog_sha256="0" * 64,
        )

    result = external_procedure_catalog_page(
        [
            scan("create", "creation_directory", "same", "local-only"),
            scan("external-a", "external", "same", "collision", "collision", "saved"),
            scan("external-b", "external", "collision"),
        ],
        limit=20,
        offset=0,
        category=None,
        available_tools=set(),
        toolsets=set(),
        current_platform="windows",
        higher_precedence_names={"saved"},
    )
    entries = result["external_procedures"]
    same = [entry for entry in entries if entry["skill_name"] == "same"]
    collision = [entry for entry in entries if entry["skill_name"] == "collision"]
    assert [(entry["root_kind"], entry["resolution"]) for entry in same] == [
        ("creation_directory", "unique"),
        ("external", "shadowed"),
    ]
    assert len(collision) == 3
    assert all(entry["resolution"] == "ambiguous" for entry in collision)
    assert next(entry for entry in entries if entry["skill_name"] == "saved")["resolution"] == (
        "shadowed"
    )
    assert (
        next(entry for entry in entries if entry["skill_name"] == "local-only")["resolution"]
        == "unique"
    )
    assert result["external_diagnostics"]
    assert all("C:/private" not in str(item) for item in result["external_diagnostics"])
    assert (
        PROCEDURE_CATALOG_CONTRACT["output_schema"]["oneOf"][0]["properties"]["external_roots"][
            "maxItems"
        ]
        == 19
    )


def test_procedure_catalog_resolves_declared_directory_and_relative_path_aliases():
    def scan(root_id: str, package_path: str, skill_name: str, skill_path: str):
        return ProcedureSearchRootScan(
            root_id=root_id,
            root_path=f"C:/private/{root_id}",
            root_kind="creation_directory" if root_id == "create" else "external",
            scanned_at="2026-12-11T00:00:00Z",
            catalog={
                "packages": [
                    {
                        "name": "package",
                        "package_path": package_path,
                        "source_format": "hermes_skill",
                        "skills": [
                            {
                                "name": skill_name,
                                "path": skill_path,
                                "description": "metadata only",
                                "category": "",
                                "allowed_tools": [],
                                "declared_requirements": {},
                            }
                        ],
                    }
                ]
            },
            catalog_sha256="0" * 64,
        )

    result = external_procedure_catalog_page(
        [
            scan("create", "group/plugin", "declared-a", "skills/shared/SKILL.md"),
            scan("external-a", "other/plugin", "declared-b", "skills/shared/SKILL.md"),
            scan("external-b", "third/plugin", "declared-c", "skills/shared/SKILL.md"),
            scan("external-c", "fourth/plugin", "declared-d", "skills/collision/SKILL.md"),
            scan("external-d", "fifth/plugin", "declared-e", "skills/collision/SKILL.md"),
        ],
        limit=20,
        offset=0,
        category=None,
        available_tools=set(),
        toolsets=set(),
        current_platform="windows",
    )
    entries = {item["skill_name"]: item for item in result["external_procedures"]}
    assert entries["declared-a"]["resolution"] == "unique"
    assert entries["declared-b"]["resolution"] == "unique"
    assert entries["declared-c"]["resolution"] == "unique"
    aliases_a = {item["name"]: item["resolution"] for item in entries["declared-a"]["aliases"]}
    aliases_b = {item["name"]: item["resolution"] for item in entries["declared-b"]["aliases"]}
    assert aliases_a == {
        "declared-a": "unique",
        "shared": "unique",
        "group/plugin/skills/shared": "unique",
    }
    assert aliases_b["shared"] == "shadowed"
    aliases_c = {item["name"]: item["resolution"] for item in entries["declared-c"]["aliases"]}
    assert aliases_c["shared"] == "shadowed"
    aliases_d = {item["name"]: item["resolution"] for item in entries["declared-d"]["aliases"]}
    aliases_e = {item["name"]: item["resolution"] for item in entries["declared-e"]["aliases"]}
    assert aliases_d["collision"] == "ambiguous"
    assert aliases_e["collision"] == "ambiguous"
    assert all("C:/private" not in str(item) for item in entries.values())
    alias_schema = PROCEDURE_CATALOG_CONTRACT["output_schema"]["oneOf"][0]["properties"]
    assert alias_schema["external_procedures"]["items"]["properties"]["aliases"]["maxItems"] == 3


def test_procedure_catalog_ranks_only_identical_hermes_copies_within_one_root():
    scan = ProcedureSearchRootScan(
        root_id="one-root",
        root_path="C:/private/root",
        scanned_at="2026-12-11T00:00:00Z",
        catalog={
            "packages": [
                {
                    "name": "package",
                    "package_path": ".",
                    "source_format": "hermes_skill",
                    "skills": [
                        {
                            "name": "shared",
                            "path": "one/SKILL.md",
                            "description": "untrusted",
                            "category": "",
                            "allowed_tools": [],
                            "declared_requirements": {},
                            "_identical_copy_group": "hermes-copy-001",
                        },
                        {
                            "name": "shared",
                            "path": "deep/two/SKILL.md",
                            "description": "untrusted",
                            "category": "",
                            "allowed_tools": [],
                            "declared_requirements": {},
                            "_identical_copy_group": "hermes-copy-001",
                        },
                    ],
                }
            ]
        },
        catalog_sha256="0" * 64,
    )
    result = external_procedure_catalog_page(
        [scan],
        limit=20,
        offset=0,
        category=None,
        available_tools=set(),
        toolsets=set(),
        current_platform="windows",
    )
    entries = sorted(result["external_procedures"], key=lambda item: item["skill_path"])
    assert [entry["resolution"] for entry in entries] == ["shadowed", "unique"]
    assert "hermes-copy-001" not in json.dumps(result)


def test_procedure_catalog_prefers_identical_skill_md_over_legacy_flat_markdown():
    def skill(name: str, path: str) -> dict[str, object]:
        return {
            "name": name,
            "path": path,
            "description": "untrusted",
            "category": "",
            "allowed_tools": [],
            "declared_requirements": {},
            "_identical_copy_group": "hermes-copy-001",
        }

    scan = ProcedureSearchRootScan(
        root_id="one-root",
        root_path="C:/private/root",
        scanned_at="2026-12-11T00:00:00Z",
        catalog={
            "packages": [
                {
                    "name": "legacy-flat-package",
                    "package_path": "legacy",
                    "source_format": "hermes_skill",
                    "skills": [skill("shared", "shared.md")],
                },
                {
                    "name": "directory-package",
                    "package_path": "shared",
                    "source_format": "hermes_skill",
                    "skills": [skill("shared", "SKILL.md")],
                },
            ]
        },
        catalog_sha256="0" * 64,
    )

    result = external_procedure_catalog_page(
        [scan],
        limit=20,
        offset=0,
        category=None,
        available_tools=set(),
        toolsets=set(),
        current_platform="windows",
    )
    entries = {
        (item["package_path"], item["skill_path"]): item for item in result["external_procedures"]
    }

    assert entries[("shared", "SKILL.md")]["resolution"] == "unique"
    assert entries[("legacy", "shared.md")]["resolution"] == "shadowed"
    assert {
        alias["name"]: alias["resolution"] for alias in entries[("legacy", "shared.md")]["aliases"]
    } == {"shared": "shadowed", "legacy/shared": "unique"}


def test_procedure_catalog_keeps_same_depth_identical_copies_ambiguous():
    def skill(path: str) -> dict[str, str]:
        return {
            "name": "shared",
            "path": path,
            "description": "untrusted",
            "category": "",
            "_identical_copy_group": "hermes-copy-001",
        }

    scan = ProcedureSearchRootScan(
        root_id="one-root",
        root_path="C:/private/root",
        scanned_at="2026-12-11T00:00:00Z",
        catalog={
            "packages": [
                {
                    "name": "package",
                    "package_path": ".",
                    "source_format": "hermes_skill",
                    "skills": [skill("one/SKILL.md"), skill("two/SKILL.md")],
                }
            ]
        },
        catalog_sha256="0" * 64,
    )
    result = external_procedure_catalog_page(
        [scan],
        limit=20,
        offset=0,
        category=None,
        available_tools=set(),
        toolsets=set(),
        current_platform="windows",
    )
    assert all(item["resolution"] == "ambiguous" for item in result["external_procedures"])


def test_procedure_catalog_schema_is_used_by_coordinator(workspace_tmp_path) -> None:
    store = RunStore(workspace_tmp_path / "procedure-tools.sqlite3")
    run = store.create_run(
        objective="Inspect procedure metadata",
        acceptance_criteria=[],
        workspace=str(workspace_tmp_path),
        mode="observe",
        model="fixture",
    )
    current = store.get_run(run["id"])
    assert current is not None
    exposed = {
        tool["function"]["name"]: tool["function"]["parameters"]
        for tool in Coordinator(store, LMStudioProvider())._tools(run["id"], current)
    }
    assert exposed["procedure_catalog"] == PROCEDURE_CATALOG_CONTRACT["input_schema"]


def test_procedure_catalog_result_falls_back_when_serialized_limit_is_exceeded() -> None:
    bounded = {"procedures": [], "next_offset": None, "selection": "explicit_user_only"}
    bounded["trust"] = "untrusted_procedure_metadata"
    assert bounded_procedure_catalog(bounded) is bounded

    oversized = {
        "procedures": [],
        "next_offset": None,
        "selection": "explicit_user_only",
        "trust": "untrusted_procedure_metadata",
        "description": "é" * PROCEDURE_CATALOG_RESULT_BYTES,
    }
    result = bounded_procedure_catalog(oversized)
    assert result["status"] == "output_limit"
    assert result["trust"] == "untrusted_procedure_metadata"


def test_selected_procedure_reads_enforce_final_serialized_output_limit() -> None:
    assert PROCEDURE_VIEW_CONTRACT["limits"]["result_bytes"] == PROCEDURE_READ_RESULT_BYTES
    assert PROCEDURE_RESOURCE_READ_CONTRACT["limits"]["result_bytes"] == (
        PROCEDURE_READ_RESULT_BYTES
    )
    assert PROCEDURE_RESOURCE_READ_CONTRACT["version"] == "2"
    assert any(
        response["properties"].get("status", {}).get("const") == "disabled"
        for response in PROCEDURE_RESOURCE_READ_CONTRACT["output_schema"]["oneOf"]
    )
    oversized = {
        "content": "é" * PROCEDURE_READ_RESULT_BYTES,
        "trust": "untrusted_selected_procedure",
    }
    result = bounded_procedure_read_result(
        oversized,
        trust="untrusted_selected_procedure",
    )
    assert result["status"] == "output_limit"
    assert result["trust"] == "untrusted_selected_procedure"


def test_model_procedure_write_contracts_share_strict_schemas_and_bounds() -> None:
    expected = {
        PROCEDURE_DRAFT_CONTRACT["name"]: SkillDraft.model_json_schema(),
        PROCEDURE_CONTENT_REVISION_CONTRACT["name"]: SkillContentRevision.model_json_schema(),
        PROCEDURE_RESOURCE_REVISION_CONTRACT["name"]: SkillResourceRevision.model_json_schema(),
        PROCEDURE_RESOURCE_REMOVAL_CONTRACT["name"]: SkillResourceRemoval.model_json_schema(),
    }
    contracts = (
        PROCEDURE_DRAFT_CONTRACT,
        PROCEDURE_CONTENT_REVISION_CONTRACT,
        PROCEDURE_RESOURCE_REVISION_CONTRACT,
        PROCEDURE_RESOURCE_REMOVAL_CONTRACT,
    )
    for contract in contracts:
        assert contract["version"] == "1"
        assert contract["effect"] == "write_local_library_candidate"
        assert contract["input_schema"] == expected[contract["name"]]
        assert contract["limits"]["result_bytes"] == MODEL_PROCEDURE_RESULT_BYTES
        assert "No automatic retry" in contract["retry"]
        assert {"run_id", "call_id", "procedure_id", "procedure_version"} <= set(contract["audit"])
        assert (
            contract["output_schema"]["oneOf"][0]["properties"]["procedure"]
            == (
                PROCEDURE_CONTENT_REVISION_CONTRACT["output_schema"]["oneOf"][0]["properties"][
                    "procedure"
                ]
            )
        )


def test_selected_write_schema_is_scoped_to_procedure_version_and_grant() -> None:
    trial = {"skill_id": "proc-123", "version": 4}
    revision = selected_procedure_write_schema(PROCEDURE_CONTENT_REVISION_CONTRACT, trial=trial)
    assert revision["properties"]["skill_id"]["enum"] == ["proc-123"]
    assert revision["properties"]["expected_version"]["enum"] == [4]

    without_remove = selected_procedure_write_schema(
        PROCEDURE_RESOURCE_REVISION_CONTRACT,
        trial=trial,
        allow_resource_removal=False,
    )
    with_remove = selected_procedure_write_schema(
        PROCEDURE_RESOURCE_REVISION_CONTRACT,
        trial=trial,
        allow_resource_removal=True,
    )
    assert "remove_paths" not in without_remove["properties"]
    assert (
        with_remove["properties"]["remove_paths"]
        == (PROCEDURE_RESOURCE_REVISION_CONTRACT["input_schema"]["properties"]["remove_paths"])
    )
    assert (
        "enum" not in PROCEDURE_CONTENT_REVISION_CONTRACT["input_schema"]["properties"]["skill_id"]
    )


def test_model_procedure_write_receipts_enforce_serialized_bound() -> None:
    ensure_model_procedure_result_bounded({"status": "candidate_created"})
    try:
        ensure_model_procedure_result_bounded({"large": "é" * MODEL_PROCEDURE_RESULT_BYTES})
    except ValueError as exc:
        assert "32 KiB" in str(exc)
    else:
        raise AssertionError("oversized procedure receipt was not rejected")
