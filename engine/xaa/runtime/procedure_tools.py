"""Versioned contracts and bounded schemas for procedure-library tools."""

from __future__ import annotations

import hashlib
import json
from collections.abc import Set as AbstractSet
from pathlib import PurePosixPath, PureWindowsPath
from typing import Any, cast

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from xaa.storage.procedure_search_roots import ProcedureSearchRootScan
from xaa.storage.skills import (
    MODEL_PROCEDURE_RESULT_BYTES,
    SkillContentRevision,
    SkillDraft,
    SkillResourceRemoval,
    SkillResourceRevision,
    procedure_matches_tool_conditions,
)

PROCEDURE_CATALOG_RESULT_BYTES = 512 * 1024
PROCEDURE_READ_RESULT_BYTES = 512 * 1024
PROCEDURE_WRITE_RESULT_BYTES = MODEL_PROCEDURE_RESULT_BYTES
MAX_EXTERNAL_CATALOG_ROOTS = 19  # 16 owner, 2 trusted-project, and 1 creation directory.
MAX_EXTERNAL_CATALOG_PACKAGES_PER_ROOT = 128
MAX_EXTERNAL_CATALOG_SKILLS_PER_PACKAGE = 64
MAX_EXTERNAL_CATALOG_SKILLS_PER_ROOT = 64
MAX_EXTERNAL_CATALOG_ENTRIES = MAX_EXTERNAL_CATALOG_ROOTS * MAX_EXTERNAL_CATALOG_SKILLS_PER_ROOT


class ProcedureCatalogArguments(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    limit: int = Field(default=20, ge=1, le=50)
    offset: int = Field(default=0, ge=0, le=99)
    external_offset: int = Field(default=0, ge=0, le=MAX_EXTERNAL_CATALOG_ENTRIES - 1)
    category: str | None = Field(
        default=None,
        max_length=64,
        pattern=r"^[a-z0-9]+(?:-[a-z0-9]+)*$",
    )


class ProcedureCandidateViewArguments(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    candidate_id: str = Field(pattern=r"^[a-f0-9]{64}$")
    file_path: str | None = Field(..., min_length=1, max_length=512)
    file_sha256: str | None = Field(..., pattern=r"^[a-f0-9]{64}$")

    @model_validator(mode="after")
    def linked_file_digest_matches_request(self) -> ProcedureCandidateViewArguments:
        if (self.file_path is None) != (self.file_sha256 is None):
            raise ValueError("Linked file reads require both a listed path and its SHA-256.")
        return self

    @field_validator("file_path")
    @classmethod
    def normalized_relative_resource_path(cls, value: str | None) -> str | None:
        if value is None:
            return None
        path = PurePosixPath(value)
        if (
            path.is_absolute()
            or PureWindowsPath(value).drive
            or PureWindowsPath(value).root
            or "\\" in value
            or path.as_posix() != value
            or any(part in {"", ".", ".."} for part in value.split("/"))
        ):
            raise ValueError("Linked skill paths must be normalized and package-relative.")
        return value


_PROCEDURE_ITEM = {
    "type": "object",
    "required": [
        "id",
        "name",
        "description",
        "category",
        "lifecycle_state",
        "disabled",
        "active_version",
        "latest_version",
        "required_tools",
        "required_permissions",
    ],
    "properties": {
        "id": {"type": "string", "maxLength": 64},
        "name": {"type": "string", "maxLength": 80},
        "description": {"type": "string", "maxLength": 256},
        "category": {"type": "string", "maxLength": 64},
        "lifecycle_state": {"enum": ["candidate", "evaluated", "active", "deprecated"]},
        "disabled": {"type": "boolean"},
        "active_version": {"type": ["integer", "null"], "minimum": 1, "maximum": 128},
        "latest_version": {"type": "integer", "minimum": 1, "maximum": 128},
        "required_tools": {
            "type": "array",
            "maxItems": 32,
            "items": {
                "type": "object",
                "required": ["name", "version"],
                "properties": {
                    "name": {"type": "string", "maxLength": 128},
                    "version": {"type": "string", "maxLength": 32},
                },
                "additionalProperties": False,
            },
        },
        "required_permissions": {
            "type": "array",
            "maxItems": 2,
            "items": {"enum": ["workspace.read", "workspace.write"]},
        },
    },
    "additionalProperties": False,
}

_EXTERNAL_PROCEDURE_ITEM = {
    "type": "object",
    "required": [
        "id",
        "root_id",
        "root_kind",
        "scanned_at",
        "package_name",
        "package_path",
        "skill_name",
        "skill_path",
        "source_format",
        "description",
        "category",
        "allowed_tools",
        "declared_requirements",
        "availability",
        "resolution",
        "aliases",
    ],
    "properties": {
        "id": {"type": "string", "maxLength": 64},
        "root_id": {"type": "string", "maxLength": 64},
        "root_kind": {"enum": ["external", "creation_directory", "trusted_project"]},
        "scanned_at": {"type": "string", "maxLength": 40},
        "package_name": {"type": "string", "maxLength": 64},
        "package_path": {"type": "string", "maxLength": 512},
        "skill_name": {"type": "string", "maxLength": 128},
        "skill_path": {"type": "string", "maxLength": 512},
        "source_format": {"enum": ["agent_plugins_v1", "hermes_skill"]},
        "description": {"type": "string", "maxLength": 256},
        "category": {"type": "string", "maxLength": 64},
        "allowed_tools": {
            "type": "array",
            "maxItems": 16,
            "items": {"type": "string", "maxLength": 128},
        },
        "declared_requirements": {"type": "object", "additionalProperties": True},
        "availability": {"const": "import_required_before_review"},
        "resolution": {"enum": ["unique", "shadowed", "ambiguous"]},
        "aliases": {
            "type": "array",
            "maxItems": 3,
            "items": {
                "type": "object",
                "required": ["name", "resolution"],
                "properties": {
                    "name": {"type": "string", "maxLength": 512},
                    "resolution": {"enum": ["unique", "shadowed", "ambiguous"]},
                },
                "additionalProperties": False,
            },
        },
    },
    "additionalProperties": False,
}


def _external_procedure_aliases(
    declared_name: str, package_path: str, skill_path: str
) -> list[dict[str, str]]:
    """Return bounded Hermes identifiers without exposing the absolute owner root."""
    package = PurePosixPath(package_path)
    skill = PurePosixPath(skill_path)
    if package.is_absolute() or skill.is_absolute() or ".." in package.parts or ".." in skill.parts:
        return [{"name": declared_name[:512], "resolution": "unique"}]
    if skill.name.casefold().endswith(".md") and skill.name.casefold() != "skill.md":
        relative_stem = package / skill.with_suffix("")
        possible = [declared_name, relative_stem.as_posix()]
    else:
        skill_directory = skill.parent
        relative_directory = package / skill_directory
        if relative_directory == PurePosixPath("."):
            relative_directory = PurePosixPath()
        possible = [declared_name, skill_directory.name, relative_directory.as_posix()]
    aliases: list[dict[str, str]] = []
    seen: set[str] = set()
    for raw_alias in possible:
        alias = raw_alias.strip("/") if raw_alias not in {"", "."} else ""
        folded = alias.casefold()
        if not alias or len(alias) > 512 or folded in seen:
            continue
        seen.add(folded)
        aliases.append({"name": alias, "resolution": "unique"})
    return aliases


def _external_procedure_id(
    root_id: str, package_path: str, package_name: str, skill_path: str, skill_name: str
) -> str:
    stable_identity = f"{root_id}\0{package_path}\0{package_name}\0{skill_path}\0{skill_name}"
    return hashlib.sha256(stable_identity.encode("utf-8")).hexdigest()


def _normalized_catalog_path(value: str, *, allow_dot: bool = False) -> bool:
    path = PurePosixPath(value)
    windows = PureWindowsPath(value)
    return (
        bool(value)
        and not path.is_absolute()
        and not windows.drive
        and not windows.root
        and "\\" not in value
        and path.as_posix() == value
        and (
            allow_dot
            and value == "."
            or all(part not in {"", ".", ".."} for part in value.split("/"))
        )
    )


def external_procedure_candidate_by_id(
    scans: list[ProcedureSearchRootScan], candidate_id: str
) -> tuple[ProcedureSearchRootScan, dict[str, str]] | None:
    """Resolve one stable catalog ID to its saved owner-scan metadata."""
    matches: list[tuple[ProcedureSearchRootScan, dict[str, str]]] = []
    for scan in scans[:MAX_EXTERNAL_CATALOG_ROOTS]:
        raw_packages: Any = scan.catalog.get("packages", [])
        if not isinstance(raw_packages, list):
            continue
        for raw_package in cast(list[Any], raw_packages)[:MAX_EXTERNAL_CATALOG_PACKAGES_PER_ROOT]:
            if not isinstance(raw_package, dict):
                continue
            package = cast(dict[str, Any], raw_package)
            package_name = package.get("name")
            package_path = package.get("package_path")
            source_format = package.get("source_format")
            raw_skills = package.get("skills", [])
            if (
                not isinstance(package_name, str)
                or not 1 <= len(package_name) <= 64
                or not isinstance(package_path, str)
                or len(package_path) > 512
                or not _normalized_catalog_path(package_path, allow_dot=True)
                or not isinstance(source_format, str)
                or source_format not in {"agent_plugins_v1", "hermes_skill"}
                or not isinstance(raw_skills, list)
            ):
                continue
            for raw_skill in cast(list[Any], raw_skills)[:MAX_EXTERNAL_CATALOG_SKILLS_PER_PACKAGE]:
                if not isinstance(raw_skill, dict):
                    continue
                skill = cast(dict[str, Any], raw_skill)
                skill_name = skill.get("name")
                skill_path = skill.get("path")
                description = skill.get("description", "")
                category = skill.get("category", "")
                if (
                    not isinstance(skill_name, str)
                    or not 1 <= len(skill_name) <= 128
                    or not isinstance(skill_path, str)
                    or len(skill_path) > 512
                    or not _normalized_catalog_path(skill_path)
                    or not isinstance(description, str)
                    or not isinstance(category, str)
                ):
                    continue
                identity = _external_procedure_id(
                    scan.root_id, package_path, package_name, skill_path, skill_name
                )
                if identity == candidate_id:
                    source_path = PurePosixPath(package_path, skill_path).as_posix()
                    matches.append(
                        (
                            scan,
                            {
                                "candidate_id": identity,
                                "root_id": scan.root_id,
                                "root_kind": scan.root_kind,
                                "package_name": package_name,
                                "package_path": package_path,
                                "skill_name": skill_name,
                                "skill_path": skill_path,
                                "source_format": source_format,
                                "description": description[:256],
                                "category": category[:64],
                                "source_sha256": scan.source_fingerprints.get(source_path, ""),
                            },
                        )
                    )
    return matches[0] if len(matches) == 1 else None


def external_procedure_catalog_page(
    scans: list[ProcedureSearchRootScan],
    *,
    limit: int,
    offset: int,
    category: str | None,
    available_tools: set[str],
    toolsets: set[str],
    current_platform: str | None,
    higher_precedence_names: AbstractSet[str] = frozenset(),
    project_precedence_names: AbstractSet[str] = frozenset(),
    disabled_names: AbstractSet[str] = frozenset(),
) -> dict[str, Any]:
    """Expose last owner-scanned external procedure metadata without file paths."""
    entries: list[dict[str, Any]] = []
    diagnostics: list[dict[str, str]] = []
    roots: list[dict[str, str]] = []
    for scan in scans:
        roots.append(
            {
                "root_id": scan.root_id,
                "root_kind": scan.root_kind,
                "scanned_at": scan.scanned_at,
                "catalog_sha256": scan.catalog_sha256,
            }
        )
        catalog = scan.catalog
        raw_packages: Any = catalog.get("packages", [])
        if not isinstance(raw_packages, list):
            diagnostics.append(
                {"root_id": scan.root_id, "path": ".", "message": "saved scan metadata is invalid"}
            )
            continue
        packages = cast(list[Any], raw_packages)
        remaining_skills = MAX_EXTERNAL_CATALOG_SKILLS_PER_ROOT
        for raw_package in packages[:MAX_EXTERNAL_CATALOG_PACKAGES_PER_ROOT]:
            if not isinstance(raw_package, dict):
                continue
            package = cast(dict[str, Any], raw_package)
            package_name = package.get("name")
            package_path = package.get("package_path")
            source_format = package.get("source_format")
            skills = package.get("skills", [])
            if (
                not isinstance(package_name, str)
                or not isinstance(package_path, str)
                or not isinstance(source_format, str)
                or source_format not in {"agent_plugins_v1", "hermes_skill"}
                or not isinstance(skills, list)
            ):
                continue
            for raw_skill in cast(list[Any], skills)[:MAX_EXTERNAL_CATALOG_SKILLS_PER_PACKAGE]:
                if remaining_skills <= 0:
                    break
                if not isinstance(raw_skill, dict):
                    continue
                skill = cast(dict[str, Any], raw_skill)
                skill_name = skill.get("name")
                skill_path = skill.get("path")
                description = skill.get("description")
                skill_category = skill.get("category")
                allowed_tools = skill.get("allowed_tools", [])
                requirements = skill.get("declared_requirements", {})
                if (
                    not isinstance(skill_name, str)
                    or not isinstance(skill_path, str)
                    or len(package_path) > 512
                    or not 1 <= len(skill_name) <= 128
                    or len(skill_path) > 512
                    or not _normalized_catalog_path(package_path, allow_dot=True)
                    or not _normalized_catalog_path(skill_path)
                    or not isinstance(description, str)
                    or not isinstance(skill_category, str)
                    or not isinstance(allowed_tools, list)
                    or not isinstance(requirements, dict)
                ):
                    continue
                requirements = cast(dict[str, Any], requirements)
                if skill_name in disabled_names:
                    continue
                if category is not None and skill_category != category:
                    continue
                if not procedure_matches_tool_conditions(
                    requirements,
                    available_tools=available_tools,
                    toolsets=toolsets,
                    current_platform=current_platform,
                ):
                    continue
                entries.append(
                    {
                        "id": _external_procedure_id(
                            scan.root_id, package_path, package_name, skill_path, skill_name
                        ),
                        "root_id": scan.root_id,
                        "root_kind": scan.root_kind,
                        "scanned_at": scan.scanned_at,
                        "package_name": package_name,
                        "package_path": package_path,
                        "skill_name": skill_name,
                        "skill_path": skill_path,
                        "source_format": source_format,
                        "description": description[:256],
                        "category": skill_category[:64],
                        "allowed_tools": [
                            item[:128]
                            for item in cast(list[Any], allowed_tools)[:16]
                            if isinstance(item, str)
                        ],
                        "declared_requirements": requirements,
                        "availability": "import_required_before_review",
                        "resolution": "unique",
                        "aliases": _external_procedure_aliases(
                            skill_name, package_path, skill_path
                        ),
                        "_identical_copy_group": skill.get("_identical_copy_group"),
                        "_rank": (
                            PurePosixPath(skill_path).name != "SKILL.md",
                            len(PurePosixPath(package_path, skill_path).parts),
                        ),
                    }
                )
                remaining_skills -= 1
            if remaining_skills <= 0:
                break
        raw_diagnostics: Any = catalog.get("diagnostics", [])
        if isinstance(raw_diagnostics, list):
            for raw_item in cast(list[Any], raw_diagnostics)[:128]:
                if isinstance(raw_item, dict):
                    item = cast(dict[str, Any], raw_item)
                    path = item.get("path")
                    message = item.get("message")
                    if isinstance(path, str) and isinstance(message, str):
                        diagnostics.append(
                            {"root_id": scan.root_id, "path": path[:512], "message": message[:240]}
                        )
    higher_names = {name.casefold() for name in higher_precedence_names}
    project_names = {name.casefold() for name in project_precedence_names}
    profile_names = higher_names - project_names
    alias_owners: dict[str, list[tuple[int, int]]] = {}
    for index, entry in enumerate(entries):
        for alias_index, alias in enumerate(entry["aliases"]):
            alias_owners.setdefault(alias["name"].casefold(), []).append((index, alias_index))
    ambiguous_diagnostics: set[tuple[str, str]] = set()
    for alias, owners in alias_owners.items():
        if alias in project_names:
            for entry_index, alias_index in owners:
                entries[entry_index]["aliases"][alias_index]["resolution"] = "shadowed"
            continue
        eligible: list[tuple[int, int]] = []
        for entry_index, alias_index in owners:
            if alias in profile_names and entries[entry_index]["root_kind"] != "trusted_project":
                entries[entry_index]["aliases"][alias_index]["resolution"] = "shadowed"
            else:
                eligible.append((entry_index, alias_index))
        if not eligible:
            continue
        candidates = [entries[index] for index, _ in eligible]
        tiers = [
            1
            if item["root_kind"] == "trusted_project"
            else 2
            if item["root_kind"] == "creation_directory"
            else 3
            for item in candidates
        ]
        winning_tier = min(tiers)
        winning_positions = [i for i, tier in enumerate(tiers) if tier == winning_tier]
        identical_winner: int | None = None
        if len(winning_positions) > 1:
            winning_candidates = [candidates[position] for position in winning_positions]
            copy_groups = [
                candidate.get("_identical_copy_group") for candidate in winning_candidates
            ]
            same_copy_group = (
                isinstance(copy_groups[0], str)
                and copy_groups[0].startswith("hermes-copy-")
                and len(set(copy_groups)) == 1
            )
            same_hermes_root = all(
                candidate["root_id"] == winning_candidates[0]["root_id"]
                for candidate in winning_candidates
            ) and all(
                candidate["source_format"] == "hermes_skill" for candidate in winning_candidates
            )
            if same_copy_group and same_hermes_root:
                ranks = [candidate["_rank"] for candidate in winning_candidates]
                best_rank = min(ranks)
                if ranks.count(best_rank) == 1:
                    identical_winner = winning_positions[ranks.index(best_rank)]
        alias_resolution = (
            "unique" if len(winning_positions) == 1 or identical_winner is not None else "ambiguous"
        )
        for position, (entry_index, alias_index) in enumerate(eligible):
            if tiers[position] > winning_tier:
                resolution = "shadowed"
            elif identical_winner is not None:
                resolution = "unique" if position == identical_winner else "shadowed"
            else:
                resolution = alias_resolution
            entries[entry_index]["aliases"][alias_index]["resolution"] = resolution
        if alias_resolution == "ambiguous":
            for position in winning_positions:
                root_id = candidates[position]["root_id"]
                diagnostic_key = (root_id, alias)
                if diagnostic_key not in ambiguous_diagnostics:
                    ambiguous_diagnostics.add(diagnostic_key)
                    diagnostics.append(
                        {
                            "root_id": root_id,
                            "path": ".",
                            "message": "Same-tier procedure aliases collide across scanned sources; import requires owner disambiguation.",
                        }
                    )
    for entry in entries:
        declared_name = entry["skill_name"].casefold()
        declared_alias = next(
            (alias for alias in entry["aliases"] if alias["name"].casefold() == declared_name),
            None,
        )
        entry["resolution"] = (
            declared_alias["resolution"] if declared_alias is not None else "unique"
        )
        entry.pop("_identical_copy_group", None)
        entry.pop("_rank", None)

    entries.sort(
        key=lambda item: (
            item["package_name"].casefold(),
            item["skill_name"].casefold(),
            item["root_id"],
            item["package_path"].casefold(),
        )
    )
    page = entries[offset : offset + limit]
    next_offset = offset + len(page) if offset + len(page) < len(entries) else None
    return {
        "external_procedures": page,
        "external_next_offset": next_offset,
        "external_diagnostics": diagnostics[:100],
        "external_diagnostics_truncated": len(diagnostics) > 100,
        "external_roots": roots[:MAX_EXTERNAL_CATALOG_ROOTS],
    }


PROCEDURE_CATALOG_CONTRACT: dict[str, Any] = {
    "name": "procedure.catalog",
    "version": "6",
    "operation": "list_saved_and_owner_scanned_procedure_metadata",
    "permissions": ["procedure.catalog.read"],
    "effect": "read",
    "input_schema": ProcedureCatalogArguments.model_json_schema(),
    "output_schema": {
        "oneOf": [
            {
                "type": "object",
                "required": [
                    "procedures",
                    "next_offset",
                    "external_procedures",
                    "external_next_offset",
                    "external_diagnostics",
                    "external_diagnostics_truncated",
                    "external_roots",
                    "selection",
                    "trust",
                ],
                "properties": {
                    "procedures": {
                        "type": "array",
                        "maxItems": 50,
                        "items": _PROCEDURE_ITEM,
                    },
                    "next_offset": {"type": ["integer", "null"], "minimum": 0, "maximum": 100},
                    "external_procedures": {
                        "type": "array",
                        "maxItems": 50,
                        "items": _EXTERNAL_PROCEDURE_ITEM,
                    },
                    "external_next_offset": {
                        "type": ["integer", "null"],
                        "minimum": 0,
                        "maximum": MAX_EXTERNAL_CATALOG_ENTRIES - 1,
                    },
                    "external_diagnostics": {
                        "type": "array",
                        "maxItems": 100,
                        "items": {
                            "type": "object",
                            "required": ["root_id", "path", "message"],
                            "properties": {
                                "root_id": {"type": "string", "maxLength": 64},
                                "path": {"type": "string", "maxLength": 512},
                                "message": {"type": "string", "maxLength": 240},
                            },
                            "additionalProperties": False,
                        },
                    },
                    "external_diagnostics_truncated": {"type": "boolean"},
                    "external_roots": {
                        "type": "array",
                        "maxItems": MAX_EXTERNAL_CATALOG_ROOTS,
                        "items": {
                            "type": "object",
                            "required": ["root_id", "root_kind", "scanned_at", "catalog_sha256"],
                            "properties": {
                                "root_id": {"type": "string", "maxLength": 64},
                                "root_kind": {
                                    "enum": ["external", "creation_directory", "trusted_project"]
                                },
                                "scanned_at": {"type": "string", "maxLength": 40},
                                "catalog_sha256": {"type": "string", "pattern": "^[0-9a-f]{64}$"},
                            },
                            "additionalProperties": False,
                        },
                    },
                    "selection": {"const": "explicit_user_only"},
                    "trust": {"const": "untrusted_procedure_metadata"},
                },
                "additionalProperties": False,
            },
            {
                "type": "object",
                "required": ["status", "error", "trust"],
                "properties": {
                    "status": {"const": "output_limit"},
                    "error": {"type": "string", "maxLength": 160},
                    "trust": {"const": "untrusted_procedure_metadata"},
                },
                "additionalProperties": False,
            },
        ]
    },
    "timeout_seconds": 10,
    "cancellation": "Read-only local catalog query; cancellation has no external effect.",
    "retry": "No automatic retry; request a smaller page after an output-limit result.",
    "limits": {
        "page_items": 50,
        "page_offset_max": 99,
        "external_page_items": 50,
        "external_page_offset_max": MAX_EXTERNAL_CATALOG_ENTRIES - 1,
        "description_characters": 256,
        "tool_requirements_per_item": 32,
        "result_bytes": PROCEDURE_CATALOG_RESULT_BYTES,
    },
    "audit": ["run_id", "call_id", "tool", "version", "arguments", "result_or_failure"],
}


PROCEDURE_CANDIDATE_VIEW_CONTRACT: dict[str, Any] = {
    "name": "procedure.candidate_view",
    "version": "3",
    "operation": "read_owner_scanned_filesystem_skill_as_untrusted_reference",
    "permissions": ["procedure.catalog.read"],
    "effect": "read",
    "input_schema": ProcedureCandidateViewArguments.model_json_schema(),
    "output_schema": {
        "oneOf": [
            {
                "type": "object",
                "required": [
                    "status",
                    "candidate_id",
                    "name",
                    "description",
                    "category",
                    "content",
                    "file_path",
                    "linked_files",
                    "availability",
                    "trust",
                    "authority",
                ],
                "properties": {
                    "status": {"const": "candidate_view"},
                    "candidate_id": {"type": "string", "pattern": "^[a-f0-9]{64}$"},
                    "name": {"type": "string", "maxLength": 128},
                    "description": {"type": "string", "maxLength": 256},
                    "category": {"type": "string", "maxLength": 64},
                    "content": {"type": "string", "maxLength": 80 * 1024},
                    "file_path": {"type": ["string", "null"], "maxLength": 512},
                    "linked_files": {
                        "type": "array",
                        "maxItems": 32,
                        "items": {
                            "type": "object",
                            "required": ["path", "media_type", "sha256"],
                            "properties": {
                                "path": {"type": "string", "minLength": 1, "maxLength": 512},
                                "media_type": {"type": "string", "minLength": 1, "maxLength": 128},
                                "sha256": {"type": "string", "pattern": "^[a-f0-9]{64}$"},
                            },
                            "additionalProperties": False,
                        },
                    },
                    "availability": {"const": "import_required_before_review"},
                    "trust": {"const": "untrusted_filesystem_skill"},
                    "authority": {"const": "view_does_not_select_or_grant_permissions"},
                },
                "additionalProperties": False,
            },
            {
                "type": "object",
                "required": ["status", "error", "trust"],
                "properties": {
                    "status": {
                        "enum": [
                            "disabled",
                            "not_found",
                            "source_changed",
                            "resource_not_linked",
                            "binary_resource",
                            "unavailable",
                            "output_limit",
                        ]
                    },
                    "error": {"type": "string", "maxLength": 200},
                    "trust": {"const": "untrusted_filesystem_skill"},
                },
                "additionalProperties": False,
            },
        ]
    },
    "timeout_seconds": 30,
    "cancellation": "Read-only bounded access to a saved owner-configured root; cancellation has no external effect.",
    "retry": "No automatic retry; rediscover the trusted project or owner-configured root if its candidate changed.",
    "limits": {
        "skill_bytes": 80 * 1024,
        "linked_files": 32,
        "linked_file_bytes": 64 * 1024,
        "linked_total_bytes": 1024 * 1024,
        "result_bytes": PROCEDURE_READ_RESULT_BYTES,
    },
    "audit": [
        "run_id",
        "call_id",
        "tool",
        "version",
        "candidate_id",
        "file_path",
        "result_or_failure",
    ],
}


PROCEDURE_VIEW_CONTRACT: dict[str, Any] = {
    "name": "procedure.view",
    "version": "4",
    "operation": "read_selected_procedure_text_and_linked_file_index",
    "permissions": ["procedure.selected.read"],
    "effect": "read",
    "input_schema": {
        "type": "object",
        "properties": {"preprocess": {"type": "boolean", "default": False}},
        "additionalProperties": False,
    },
    "output_schema": {
        "oneOf": [
            {
                "type": "object",
                "required": [
                    "skill_id",
                    "version",
                    "name",
                    "content",
                    "linked_files",
                    "preprocessed",
                    "trust",
                    "authority",
                ],
                "properties": {
                    "skill_id": {"type": "string", "maxLength": 128},
                    "version": {"type": "integer", "minimum": 1, "maximum": 128},
                    "name": {"type": "string", "maxLength": 80},
                    "content": {"type": "string", "maxLength": 80 * 1024},
                    "linked_files": {
                        "type": "array",
                        "maxItems": 32,
                        "items": {
                            "type": "object",
                            "required": ["path", "media_type", "sha256"],
                            "properties": {
                                "path": {"type": "string", "minLength": 1, "maxLength": 512},
                                "media_type": {"type": "string", "minLength": 1, "maxLength": 128},
                                "sha256": {"type": "string", "pattern": "^[a-f0-9]{64}$"},
                            },
                            "additionalProperties": False,
                        },
                    },
                    "preprocessed": {"type": "boolean"},
                    "trust": {"const": "untrusted_selected_procedure"},
                    "authority": {"const": "selection_does_not_expand_permissions_or_tools"},
                },
                "additionalProperties": False,
            },
            {
                "type": "object",
                "required": ["status", "error", "trust"],
                "properties": {
                    "status": {"const": "output_limit"},
                    "error": {"type": "string", "maxLength": 160},
                    "trust": {"const": "untrusted_selected_procedure"},
                },
                "additionalProperties": False,
            },
            {
                "type": "object",
                "required": ["status", "error", "trust"],
                "properties": {
                    "status": {"const": "disabled"},
                    "error": {"type": "string", "maxLength": 160},
                    "trust": {"const": "untrusted_selected_procedure"},
                },
                "additionalProperties": False,
            },
        ]
    },
    "timeout_seconds": 10,
    "cancellation": "Read-only selected snapshot; cancellation has no external effect.",
    "retry": "No automatic retry; inspect the saved tool result before requesting again.",
    "limits": {"content_bytes": 80 * 1024, "result_bytes": PROCEDURE_READ_RESULT_BYTES},
    "audit": [
        "run_id",
        "call_id",
        "tool",
        "version",
        "skill_id",
        "procedure_version",
        "preprocess",
    ],
}


PROCEDURE_RESOURCE_READ_CONTRACT: dict[str, Any] = {
    "name": "procedure.read_resource",
    "version": "2",
    "operation": "read_selected_linked_text_resource",
    "permissions": ["procedure.selected.read"],
    "effect": "read",
    "input_schema": {
        "type": "object",
        "properties": {"path": {"type": "string", "minLength": 1, "maxLength": 512}},
        "required": ["path"],
        "additionalProperties": False,
    },
    "output_schema": {
        "oneOf": [
            {
                "type": "object",
                "required": ["path", "content", "trust"],
                "properties": {
                    "path": {"type": "string", "maxLength": 512},
                    "content": {"type": "string", "maxLength": 64 * 1024},
                    "trust": {"const": "untrusted_skill_resource"},
                },
                "additionalProperties": False,
            },
            {
                "type": "object",
                "required": ["status", "error", "trust"],
                "properties": {
                    "status": {"const": "output_limit"},
                    "error": {"type": "string", "maxLength": 160},
                    "trust": {"const": "untrusted_skill_resource"},
                },
                "additionalProperties": False,
            },
            {
                "type": "object",
                "required": ["status", "error", "trust"],
                "properties": {
                    "status": {"const": "disabled"},
                    "error": {"type": "string", "maxLength": 160},
                    "trust": {"const": "untrusted_skill_resource"},
                },
                "additionalProperties": False,
            },
        ]
    },
    "timeout_seconds": 10,
    "cancellation": "Read-only selected package resource; cancellation has no external effect.",
    "retry": "No automatic retry; inspect the saved tool result before requesting again.",
    "limits": {"content_bytes": 64 * 1024, "result_bytes": PROCEDURE_READ_RESULT_BYTES},
    "audit": ["run_id", "call_id", "tool", "version", "path", "resource_sha256"],
}


_PROCEDURE_SUMMARY = {
    "type": "object",
    "required": [
        "id",
        "name",
        "description",
        "category",
        "lifecycle_state",
        "active_version",
        "latest_version",
    ],
    "properties": {
        "id": {"type": "string", "maxLength": 128},
        "name": {"type": "string", "maxLength": 80},
        "description": {"type": "string", "maxLength": 1024},
        "category": {"type": "string", "maxLength": 64},
        "lifecycle_state": {"enum": ["candidate", "evaluated", "active", "deprecated"]},
        "active_version": {"type": ["integer", "null"], "minimum": 1, "maximum": 128},
        "latest_version": {"type": "integer", "minimum": 1, "maximum": 128},
        "lifecycle_revision": {"type": "integer", "minimum": 0},
        "created_at": {"type": "string", "maxLength": 40},
        "updated_at": {"type": "string", "maxLength": 40},
    },
    "additionalProperties": False,
}

_PROCEDURE_WRITE_FAILURE = {
    "type": "object",
    "required": ["ok", "effect", "error"],
    "properties": {
        "ok": {"const": False},
        "effect": {"const": "not_started"},
        "error": {
            "type": "object",
            "required": ["code", "message"],
            "properties": {
                "code": {"type": "string", "maxLength": 128},
                "message": {"type": "string", "maxLength": 1024},
            },
            "additionalProperties": False,
        },
    },
    "additionalProperties": False,
}


def _procedure_write_contract(
    *,
    name: str,
    operation: str,
    permission: str,
    input_schema: dict[str, Any],
    success_schema: dict[str, Any],
    limits: dict[str, int],
) -> dict[str, Any]:
    return {
        "name": name,
        "version": "1",
        "operation": operation,
        "permissions": [permission],
        "effect": "write_local_library_candidate",
        "input_schema": input_schema,
        "output_schema": {"oneOf": [success_schema, _PROCEDURE_WRITE_FAILURE]},
        "timeout_seconds": 10,
        "cancellation": "One SQLite transaction saves the inactive candidate and its durable tool result together; after interruption, inspect that durable result before considering a retry.",
        "retry": "No automatic retry; inspect the durable tool result before retrying an uncertain call.",
        "limits": {**limits, "result_bytes": PROCEDURE_WRITE_RESULT_BYTES},
        "audit": [
            "run_id",
            "call_id",
            "tool",
            "version",
            "arguments",
            "result_or_failure",
            "procedure_id",
            "procedure_version",
        ],
    }


PROCEDURE_DRAFT_CONTRACT = _procedure_write_contract(
    name="procedure.draft",
    operation="create_inactive_unevaluated_candidate_from_run",
    permission="procedure.drafting_granted",
    input_schema=SkillDraft.model_json_schema(),
    success_schema={
        "type": "object",
        "required": ["status", "procedure", "trust", "requires_user_review", "notice"],
        "properties": {
            "status": {"const": "candidate_created"},
            "procedure": _PROCEDURE_SUMMARY,
            "trust": {"const": "untrusted_model_draft"},
            "requires_user_review": {"const": True},
            "notice": {"type": "string", "maxLength": 160},
        },
        "additionalProperties": False,
    },
    limits={
        "content_bytes": 80 * 1024,
        "resources": 32,
        "resource_total_bytes": 1024 * 1024,
        "drafts_per_run": 3,
    },
)

_PROCEDURE_VERSION_RESULT = {
    "type": "object",
    "required": ["status", "procedure", "version", "trust", "requires_user_review"],
    "properties": {
        "status": {"const": "candidate_version_created"},
        "procedure": _PROCEDURE_SUMMARY,
        "version": {"type": "integer", "minimum": 2, "maximum": 128},
        "trust": {"type": "string", "maxLength": 64},
        "requires_user_review": {"const": True},
        "notice": {"type": "string", "maxLength": 256},
        "edit_mode": {"enum": ["full_rewrite", "targeted_replace"]},
        "replacements": {"type": ["integer", "null"], "minimum": 0, "maximum": 81920},
        "resource_path": {"type": "string", "maxLength": 512},
        "resource_sha256": {"type": "string", "pattern": "^[a-f0-9]{64}$"},
        "resource_edit": {"enum": ["created", "replaced"]},
        "resources": {
            "type": "array",
            "maxItems": 8,
            "items": {
                "type": "object",
                "required": ["path", "sha256", "edit"],
                "properties": {
                    "path": {"type": "string", "maxLength": 512},
                    "sha256": {"type": "string", "pattern": "^[a-f0-9]{64}$"},
                    "edit": {"enum": ["created", "replaced", "removed"]},
                },
                "additionalProperties": False,
            },
        },
        "resource_edit_count": {"type": "integer", "minimum": 1, "maximum": 8},
        "removed_resource_path": {"type": "string", "maxLength": 512},
    },
    "additionalProperties": False,
}


def _procedure_version_result(required: list[str]) -> dict[str, Any]:
    schema = json.loads(json.dumps(_PROCEDURE_VERSION_RESULT))
    schema["required"] = required
    return schema


PROCEDURE_CONTENT_REVISION_CONTRACT = _procedure_write_contract(
    name="procedure.revise",
    operation="create_content_only_candidate_version_of_selected_procedure",
    permission="procedure.revision_granted",
    input_schema=SkillContentRevision.model_json_schema(),
    success_schema=_procedure_version_result(
        [
            "status",
            "procedure",
            "version",
            "edit_mode",
            "replacements",
            "trust",
            "requires_user_review",
            "notice",
        ]
    ),
    limits={"content_bytes": 80 * 1024, "versions_per_procedure": 128},
)

PROCEDURE_RESOURCE_REVISION_CONTRACT = _procedure_write_contract(
    name="procedure.resource_revise",
    operation="create_candidate_version_with_atomic_linked_resource_edits",
    permission="procedure.resource_revision_granted",
    input_schema=SkillResourceRevision.model_json_schema(),
    success_schema=_procedure_version_result(
        [
            "status",
            "procedure",
            "version",
            "resource_path",
            "resource_sha256",
            "resource_edit",
            "resources",
            "resource_edit_count",
            "trust",
            "requires_user_review",
            "notice",
        ]
    ),
    limits={
        "resource_bytes_each": 64 * 1024,
        "operations_per_edit": 8,
        "versions_per_procedure": 128,
    },
)

PROCEDURE_RESOURCE_REMOVAL_CONTRACT = _procedure_write_contract(
    name="procedure.resource_remove",
    operation="create_candidate_version_with_one_linked_resource_removed",
    permission="procedure.resource_removal_granted",
    input_schema=SkillResourceRemoval.model_json_schema(),
    success_schema=_procedure_version_result(
        [
            "status",
            "procedure",
            "version",
            "removed_resource_path",
            "trust",
            "requires_user_review",
        ]
    ),
    limits={"removals_per_call": 1, "versions_per_procedure": 128},
)


def selected_procedure_write_schema(
    contract: dict[str, Any],
    *,
    trial: dict[str, Any],
    allow_resource_removal: bool = False,
) -> dict[str, Any]:
    schema = json.loads(json.dumps(contract["input_schema"]))
    properties = schema.get("properties", {})
    if "skill_id" in properties:
        properties["skill_id"]["enum"] = [trial["skill_id"]]
    if "expected_version" in properties:
        properties["expected_version"]["enum"] = [trial["version"]]
    if contract is PROCEDURE_RESOURCE_REVISION_CONTRACT and not allow_resource_removal:
        properties.pop("remove_paths", None)
    return schema


def bounded_procedure_catalog(result: dict[str, Any]) -> dict[str, Any]:
    encoded = json.dumps(result, ensure_ascii=True).encode("ascii")
    if len(encoded) <= PROCEDURE_CATALOG_RESULT_BYTES:
        return result
    return {
        "status": "output_limit",
        "error": "Procedure catalog result exceeded the 512 KiB tool limit; request a smaller page.",
        "trust": "untrusted_procedure_metadata",
    }


def bounded_procedure_read_result(result: dict[str, Any], *, trust: str) -> dict[str, Any]:
    encoded = json.dumps(result, ensure_ascii=True).encode("ascii")
    if len(encoded) <= PROCEDURE_READ_RESULT_BYTES:
        return result
    return {
        "status": "output_limit",
        "error": "Selected procedure read exceeded the 512 KiB tool limit.",
        "trust": trust,
    }


def bounded_procedure_candidate_view_result(result: dict[str, Any]) -> dict[str, Any]:
    encoded = json.dumps(result, ensure_ascii=True).encode("ascii")
    if len(encoded) <= PROCEDURE_READ_RESULT_BYTES:
        return result
    return {
        "status": "output_limit",
        "error": "Filesystem candidate read exceeded the 512 KiB tool limit.",
        "trust": "untrusted_filesystem_skill",
    }
