"""Immutable user-authored procedure candidates; text never grants execution authority."""

import base64
import binascii
import builtins
import hashlib
import json
import os
import re
import sqlite3
import sys
from datetime import datetime
from pathlib import Path
from typing import Any, Literal, cast
from uuid import uuid4

from packaging.requirements import InvalidRequirement, Requirement
from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator, model_validator

from xaa.extensions.npm_dependencies import (
    NpmVerifiedTarball,
    ProcedureNpmDependencyLock,
    verify_npm_tarball,
)
from xaa.extensions.npm_tarball_storage import (
    NpmTarballStorageError,
    ProcedureNpmTarballStore,
)
from xaa.extensions.procedure_dependencies import ProcedurePythonDependencyLock
from xaa.extensions.wheelhouse_storage import ProcedureWheelhouseStore, WheelhouseStorageError
from xaa.storage.runs import RunStore, utc_now
from xaa.storage.skill_snapshots import package_snapshot_digest, package_snapshot_manifest

MAX_PROCEDURE_TEXT_BYTES = 80 * 1024
MAX_PROCEDURE_SELECTION_CONTEXT_BYTES = 256 * 1024
MAX_PROCEDURE_SELECTION_SNAPSHOT_BYTES = 8 * 1024 * 1024
_PROCEDURE_TEXT_MEDIA_TYPES = frozenset(
    {
        "application/json",
        "application/javascript",
        "application/yaml",
        "application/toml",
        "image/svg+xml",
    }
)
SUPPORTED_PROCEDURE_BINARY_MEDIA_TYPES = frozenset(
    {"application/pdf", "image/gif", "image/jpeg", "image/png", "image/webp"}
)


def is_text_asset_media_type(media_type: str) -> bool:
    """Whether a versioned package asset is safe to offer through text reads."""
    return media_type.startswith("text/") or media_type in _PROCEDURE_TEXT_MEDIA_TYPES


def normalize_procedure_scope_path(value: str | None) -> str | None:
    """Canonicalize an owner-selected project root; None denotes profile scope."""
    if value is None:
        return None
    candidate = Path(value)
    if not candidate.is_absolute():
        raise ValueError("Project-scoped procedures require an absolute project directory.")
    try:
        resolved = candidate.resolve(strict=True)
    except (OSError, RuntimeError) as exc:
        raise ValueError(
            "Project-scoped procedures require an existing project directory."
        ) from exc
    if not resolved.is_dir():
        raise ValueError("Project-scoped procedures require an existing project directory.")
    return os.path.normcase(str(resolved))


_HERMES_TOOL_ALIASES = {
    "read_file": "workspace_read_file",
    "workspace.read_file": "workspace_read_file",
    "list_directory": "workspace_list_directory",
    "workspace.list_directory": "workspace_list_directory",
    "write_file": "workspace_write_file",
    "workspace.write_file": "workspace_write_file",
    "create_file": "workspace_create_file",
    "workspace.create_file": "workspace_create_file",
    "replace_text": "workspace_replace_text",
    "workspace.replace_text": "workspace_replace_text",
    "apply_patch": "workspace_apply_patch",
    "workspace.apply_patch": "workspace_apply_patch",
    "search_files": "workspace_search",
    "web_search": "web_search",
    "web_fetch": "web_fetch",
    "browser_run": "browser_run",
    "terminal": "workspace_run_command",
}


def available_toolsets(tool_names: set[str]) -> set[str]:
    """Return capability groups backed by tools exposed in this run."""
    file_tools = {
        "workspace_read_file",
        "workspace_list_directory",
        "workspace_create_file",
        "workspace_write_file",
        "workspace_replace_text",
        "workspace_apply_patch",
        "workspace_search",
    }
    result: set[str] = set()
    if tool_names & file_tools:
        result.update({"file", "files", "workspace"})
    if "workspace_run_command" in tool_names:
        result.update({"terminal", "workspace"})
    if tool_names & {"web_search", "web_fetch"}:
        result.add("web")
    if "browser_run" in tool_names:
        result.add("browser")
    if tool_names & {"workspace_search", "web_search"}:
        result.add("search")
    if any(name.startswith("mcp_") for name in tool_names):
        result.add("mcp")
    if tool_names & {
        "procedure_view",
        "procedure_read_resource",
        "procedure_catalog",
        "procedure_candidate_view",
    }:
        result.add("skills")
    return result


def host_platform_name() -> str:
    """Return the normalized operating-system name used by skill metadata."""
    return (
        "windows"
        if sys.platform == "win32"
        else "macos"
        if sys.platform == "darwin"
        else "linux"
        if sys.platform.startswith("linux")
        else "other"
    )


def procedure_matches_tool_conditions(
    requirements: dict[str, Any],
    *,
    available_tools: set[str],
    toolsets: set[str],
    current_platform: str | None = None,
) -> bool:
    """Apply Hermes requires/fallback visibility rules without granting authority."""

    def values(key: str) -> list[str]:
        raw_value: Any = requirements.get(key, [])
        if not isinstance(raw_value, list):
            return []
        raw = cast(list[Any], raw_value)
        return [item.strip().lower() for item in raw[:64] if isinstance(item, str) and item.strip()]

    available = set(available_tools)
    available.update(
        declared for declared, actual in _HERMES_TOOL_ALIASES.items() if actual in available_tools
    )
    required_tools = values("hermes_required_tools")
    fallback_tools = values("hermes_fallback_tools")
    required_toolsets = values("hermes_toolsets")
    fallback_toolsets = values("hermes_fallback_toolsets")
    declared_platforms = values("platforms")
    host_platform = current_platform or host_platform_name()
    known_platforms = {"windows", "macos", "linux"}
    supported_platforms = set(declared_platforms) & known_platforms
    if declared_platforms and (not supported_platforms or host_platform not in supported_platforms):
        return False
    known_tools = available | set(_HERMES_TOOL_ALIASES)
    # Unknown required capabilities cannot be satisfied. Unknown fallback names
    # are absent, so they do not hide an otherwise usable fallback.
    if any(name not in known_tools or name not in available for name in required_tools):
        return False
    if any(name not in toolsets for name in required_toolsets):
        return False
    if any(name in available for name in fallback_tools):
        return False
    return not any(name in toolsets for name in fallback_toolsets)


class SkillTool(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    name: str = Field(pattern=r"^[a-zA-Z][a-zA-Z0-9_.-]{0,127}$")
    version: str = Field(pattern=r"^[a-zA-Z0-9][a-zA-Z0-9_.-]{0,31}$")


class SkillAsset(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, frozen=True)
    path: str = Field(min_length=1, max_length=512)
    content_base64: str = Field(max_length=90_000)
    media_type: str = Field(min_length=1, max_length=128)
    sha256: str = Field(pattern=r"^[a-f0-9]{64}$")

    @model_validator(mode="after")
    def bounded_asset(self) -> "SkillAsset":
        from pathlib import PurePosixPath

        normalized = PurePosixPath(self.path)
        if (
            normalized.is_absolute()
            or normalized.as_posix() != self.path
            or any(part in {"", ".", ".."} for part in normalized.parts)
            or "\\" in self.path
        ):
            raise ValueError("Procedure resource paths must be normalized relative POSIX paths.")
        try:
            raw = base64.b64decode(self.content_base64, validate=True)
        except ValueError as exc:
            raise ValueError("Procedure resource is not valid base64.") from exc
        if len(raw) > 64 * 1024 or hashlib.sha256(raw).hexdigest() != self.sha256:
            raise ValueError("Procedure resource exceeds 64 KiB or failed its digest check.")
        if is_text_asset_media_type(self.media_type):
            try:
                raw.decode("utf-8-sig")
            except UnicodeDecodeError as exc:
                raise ValueError("Text procedure resources must contain UTF-8 text.") from exc
        else:
            signatures = {
                "application/pdf": b"%PDF-" in raw[:1024],
                "image/gif": raw.startswith((b"GIF87a", b"GIF89a")),
                "image/jpeg": raw.startswith(b"\xff\xd8\xff"),
                "image/png": raw.startswith(b"\x89PNG\r\n\x1a\n"),
                "image/webp": len(raw) >= 12 and raw.startswith(b"RIFF") and raw[8:12] == b"WEBP",
            }
            if self.media_type not in SUPPORTED_PROCEDURE_BINARY_MEDIA_TYPES or not signatures.get(
                self.media_type, False
            ):
                raise ValueError(
                    "Procedure resource media type or file signature is not supported."
                )
        return self


class SkillDraft(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    name: str = Field(min_length=1, max_length=80)
    content: str = Field(min_length=1, max_length=MAX_PROCEDURE_TEXT_BYTES)
    description: str = Field(default="", max_length=1024)
    category: str = Field(default="", max_length=64, pattern=r"^(?:[a-z0-9]+(?:-[a-z0-9]+)*)?$")
    required_tools: list[SkillTool] = Field(max_length=32)
    required_permissions: list[Literal["workspace.read", "workspace.write"]] = Field(max_length=2)
    assets: list[SkillAsset] = Field(default_factory=list[SkillAsset], max_length=32)
    replace_assets: bool = False

    @model_validator(mode="after")
    def valid_manifest(self) -> "SkillDraft":
        if (
            not self.name.strip()
            or not self.content.strip()
            or len(self.content.encode("utf-8")) > MAX_PROCEDURE_TEXT_BYTES
        ):
            raise ValueError(
                f"Procedure needs a name and 1-{MAX_PROCEDURE_TEXT_BYTES} UTF-8 bytes of text."
            )
        if len({tool.name for tool in self.required_tools}) != len(self.required_tools):
            raise ValueError("Tool dependencies must have unique names.")
        if self.description and not self.description.strip():
            raise ValueError("Procedure descriptions must contain visible text.")
        if len(set(self.required_permissions)) != len(self.required_permissions):
            raise ValueError("Permissions must be unique.")
        if len({asset.path for asset in self.assets}) != len(self.assets):
            raise ValueError("Procedure resource paths must be unique.")
        if (
            sum(len(base64.b64decode(asset.content_base64, validate=True)) for asset in self.assets)
            > 1024 * 1024
        ):
            raise ValueError("Procedure resources exceed the 1 MiB combined content limit.")
        return self


class SkillContentRevision(BaseModel):
    """Content-only full rewrite or exact targeted replacement of the selected version."""

    model_config = ConfigDict(extra="forbid", strict=True)
    skill_id: str = Field(min_length=1, max_length=128)
    expected_version: int = Field(ge=1, le=127)
    content: str | None = Field(default=None, max_length=MAX_PROCEDURE_TEXT_BYTES)
    old_string: str | None = Field(default=None, max_length=MAX_PROCEDURE_TEXT_BYTES)
    new_string: str | None = Field(default=None, max_length=MAX_PROCEDURE_TEXT_BYTES)
    replace_all: bool = False

    @model_validator(mode="after")
    def bounded_content(self) -> "SkillContentRevision":
        if self.content is not None:
            if self.old_string is not None or self.new_string is not None or self.replace_all:
                raise ValueError("Use either full content or one targeted replacement, not both.")
            if (
                not self.content.strip()
                or len(self.content.encode("utf-8")) > MAX_PROCEDURE_TEXT_BYTES
            ):
                raise ValueError(
                    "Procedure content must contain visible text within the byte limit."
                )
            return self
        if self.old_string is None or self.new_string is None:
            raise ValueError("Provide full content or both old_string and new_string.")
        if not self.old_string.strip():
            raise ValueError("Targeted replacement needs visible old_string text.")
        if any(
            len(value.encode("utf-8")) > MAX_PROCEDURE_TEXT_BYTES
            for value in (self.old_string, self.new_string)
        ):
            raise ValueError("Targeted replacement strings exceed the procedure byte limit.")
        return self


class SkillResourceText(BaseModel):
    """One normalized text file in a model-authored procedure package edit."""

    model_config = ConfigDict(extra="forbid", strict=True)
    path: str = Field(min_length=1, max_length=512)
    content: str = Field(max_length=64 * 1024)

    @model_validator(mode="after")
    def bounded_resource(self) -> "SkillResourceText":
        try:
            raw = self.content.encode("utf-8")
        except UnicodeEncodeError as exc:
            raise ValueError("Procedure resources must be valid UTF-8 text.") from exc
        if len(raw) > 64 * 1024:
            raise ValueError("Procedure resources are limited to 64 KiB.")
        SkillAsset(
            path=self.path,
            content_base64=base64.b64encode(raw).decode("ascii"),
            media_type="text/plain",
            sha256=hashlib.sha256(raw).hexdigest(),
        )
        return self


class SkillResourcePatch(BaseModel):
    """One exact text replacement in an existing linked text resource."""

    model_config = ConfigDict(extra="forbid", strict=True)
    path: str = Field(min_length=1, max_length=512)
    old_string: str = Field(min_length=1, max_length=64 * 1024)
    new_string: str = Field(max_length=64 * 1024)
    replace_all: bool = False

    @model_validator(mode="after")
    def bounded_patch(self) -> "SkillResourcePatch":
        SkillAsset(
            path=self.path,
            content_base64="",
            media_type="text/plain",
            sha256=hashlib.sha256(b"").hexdigest(),
        )
        if not self.old_string.strip():
            raise ValueError("A linked-resource patch needs visible old_string text.")
        if any(
            len(value.encode("utf-8")) > 64 * 1024 for value in (self.old_string, self.new_string)
        ):
            raise ValueError("Linked-resource patch strings exceed 64 KiB.")
        return self


class SkillResourceRevision(BaseModel):
    """Edit up to eight linked resources in one candidate version."""

    model_config = ConfigDict(extra="forbid", strict=True)
    skill_id: str = Field(min_length=1, max_length=128)
    expected_version: int = Field(ge=1, le=127)
    path: str = Field(min_length=1, max_length=512)
    content: str | None = Field(default=None, max_length=64 * 1024)
    old_string: str | None = Field(default=None, max_length=64 * 1024)
    new_string: str | None = Field(default=None, max_length=64 * 1024)
    replace_all: bool = False
    additional_resources: list[SkillResourceText] = Field(
        default_factory=list[SkillResourceText], max_length=7
    )
    additional_patches: list[SkillResourcePatch] = Field(
        default_factory=list[SkillResourcePatch], max_length=7
    )
    remove_paths: list[str] = Field(default_factory=list[str], max_length=1)

    @model_validator(mode="after")
    def bounded_resource(self) -> "SkillResourceRevision":
        has_patch = self.old_string is not None or self.new_string is not None
        if (self.content is not None) == has_patch:
            raise ValueError(
                "Provide either resource content or an exact old_string/new_string patch."
            )
        if has_patch:
            if self.old_string is None or self.new_string is None:
                raise ValueError("A linked-resource patch needs both old_string and new_string.")
            SkillResourcePatch(
                path=self.path,
                old_string=self.old_string,
                new_string=self.new_string,
                replace_all=self.replace_all,
            )
        else:
            if self.replace_all:
                raise ValueError("replace_all applies only to a targeted resource patch.")
            assert self.content is not None
            SkillResourceText(path=self.path, content=self.content)
        resources = list(self.additional_resources)
        patches = list(self.additional_patches)
        for path in self.remove_paths:
            SkillAsset(
                path=path,
                content_base64="",
                media_type="text/plain",
                sha256=hashlib.sha256(b"").hexdigest(),
            )
        resource_paths = [resource.path for resource in resources]
        patch_paths = [patch.path for patch in patches]
        if has_patch:
            patch_paths.insert(0, self.path)
        else:
            resource_paths.insert(0, self.path)
        fixed_paths = [*resource_paths, *self.remove_paths]
        if len(set(fixed_paths)) != len(fixed_paths):
            raise ValueError("Each linked resource write/removal path may appear only once.")
        if set(fixed_paths).intersection(patch_paths):
            raise ValueError(
                "A linked resource path cannot be patched and written or removed together."
            )
        operation_count = len(resource_paths) + len(patch_paths) + len(self.remove_paths)
        if operation_count > 8:
            raise ValueError("A linked resource edit can contain at most eight operations.")
        return self


class SkillResourceRemoval(BaseModel):
    """Remove one normalized linked resource from a new candidate package version."""

    model_config = ConfigDict(extra="forbid", strict=True)
    skill_id: str = Field(min_length=1, max_length=128)
    expected_version: int = Field(ge=1, le=127)
    path: str = Field(min_length=1, max_length=512)

    @model_validator(mode="after")
    def normalized_path(self) -> "SkillResourceRemoval":
        SkillAsset(
            path=self.path,
            content_base64="",
            media_type="text/plain",
            sha256=hashlib.sha256(b"").hexdigest(),
        )
        return self


class SkillTrial(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    skill_id: str = Field(min_length=1, max_length=128)
    version: int = Field(ge=1, le=128)
    purpose: Literal["evaluation_trial", "active_use"] = "evaluation_trial"
    credential_names: list[str] = Field(default_factory=list, max_length=32)

    @field_validator("credential_names")
    @classmethod
    def valid_credential_names(cls, value: list[str]) -> list[str]:
        if len(value) != len(set(value)) or any(
            re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]{0,127}", item) is None for item in value
        ):
            raise ValueError("Procedure credential grants need unique valid environment names.")
        return value


class SkillTrialRecord(SkillTrial):
    name: str
    snapshot_sha256: str
    python_environment: dict[str, str] | None = None
    npm_environment: dict[str, str] | None = None


TRIAL_TOOLS = {
    "workspace.read_file": {"workspace.read"},
    "workspace.list_directory": {"workspace.read"},
    "workspace.search": {"workspace.read"},
    "workspace.write_file": {"workspace.write"},
    "workspace.create_file": {"workspace.write"},
    "workspace.replace_text": {"workspace.read", "workspace.write"},
    "workspace.apply_patch": {"workspace.read", "workspace.write"},
}


def snapshot_digest(snapshot: dict[str, Any]) -> str:
    manifest = {key: snapshot[key] for key in ("content", "required_tools", "required_permissions")}
    for key in ("description", "category"):
        if snapshot.get(key):
            manifest[key] = snapshot[key]
    if snapshot.get("credential_names"):
        manifest["credential_names"] = snapshot["credential_names"]
    if snapshot.get("assets"):
        manifest["assets"] = [
            {key: asset[key] for key in ("path", "media_type", "sha256")}
            for asset in snapshot["assets"]
        ]
    return hashlib.sha256(
        json.dumps(manifest, sort_keys=True, ensure_ascii=False).encode("utf-8")
    ).hexdigest()


def skill_package_digest(
    *,
    name: str,
    content: str,
    required_tools: list[dict[str, Any]],
    required_permissions: list[str],
    description: str,
    category: str,
    assets: list[dict[str, str]],
) -> str:
    manifest = package_snapshot_manifest(
        name=name,
        content=content,
        required_tools=required_tools,
        required_permissions=required_permissions,
        description=description,
        category=category,
        assets=assets,
    )
    return package_snapshot_digest(manifest)


def resolve_trial(
    connection: sqlite3.Connection, selection: SkillTrial, *, mode: str, workspace: str | None
) -> dict[str, Any]:
    if mode not in {"observe", "workspace", "authorized_automation"}:
        raise ValueError("Invalid procedure trial operating mode.")
    row = connection.execute(
        "SELECT skill_versions.*,skills.name,skills.scope_path,skills.lifecycle_state,skills.active_version,"
        "EXISTS(SELECT 1 FROM disabled_procedure_names d WHERE d.name=skills.name) AS disabled "
        "FROM skill_versions JOIN skills ON skills.id=skill_versions.skill_id "
        "WHERE skill_id=? AND version=?",
        (selection.skill_id, selection.version),
    ).fetchone()
    if row is None:
        raise ValueError("Selected procedure version no longer exists.")
    if row["disabled"]:
        raise ValueError("This procedure name is disabled in the current profile.")
    scoped_path = normalize_procedure_scope_path(row["scope_path"])
    if scoped_path is not None and scoped_path != normalize_procedure_scope_path(workspace):
        raise ValueError("Project-scoped procedures are available only in their exact workspace.")
    if row["lifecycle_state"] == "deprecated":
        raise ValueError("Deprecated procedures cannot be selected for new runs.")
    if selection.purpose == "active_use" and (
        row["lifecycle_state"] != "active" or row["active_version"] != selection.version
    ):
        raise ValueError("Normal procedure use requires the currently active version.")
    tools = json.loads(row["required_tools"])
    permissions = set(json.loads(row["required_permissions"]))
    granted: set[str] = (
        {"workspace.read"} if mode == "observe" else {"workspace.read", "workspace.write"}
    )
    if not workspace:
        granted = set()
    if not permissions <= granted:
        raise ValueError("Procedure requirements exceed this run's workspace permission scope.")
    for tool in tools:
        if tool["version"] != "1" or tool["name"] not in TRIAL_TOOLS:
            raise ValueError("A required procedure tool/version is unavailable for trials.")
        if not TRIAL_TOOLS[tool["name"]] <= permissions:
            raise ValueError("Procedure manifest omits a required tool permission.")
    snapshot: dict[str, Any] = {
        "skill_id": selection.skill_id,
        "version": selection.version,
        "name": row["name"],
        "content": row["content"],
        "required_tools": tools,
        "required_permissions": sorted(permissions),
        "purpose": selection.purpose,
        "credential_names": selection.credential_names,
    }
    evidence = json.loads(row["evaluation_evidence"])
    if evidence.get("description"):
        snapshot["description"] = evidence["description"]
    if evidence.get("category"):
        snapshot["category"] = evidence["category"]
    assets: list[sqlite3.Row] = connection.execute(
        "SELECT relative_path,media_type,sha256,content FROM skill_version_assets "
        "WHERE skill_id=? AND version=? ORDER BY relative_path",
        (selection.skill_id, selection.version),
    ).fetchall()
    if assets:
        snapshot["assets"] = [
            {
                "path": asset["relative_path"],
                "media_type": asset["media_type"],
                "sha256": asset["sha256"],
                "content_base64": base64.b64encode(asset["content"]).decode("ascii"),
            }
            for asset in assets
        ]
    snapshot["snapshot_sha256"] = snapshot_digest(snapshot)
    return snapshot


class SkillRevision(SkillDraft):
    expected_version: int = Field(ge=1, le=127)


class SkillSummary(BaseModel):
    id: str
    name: str
    scope_path: str | None = None
    description: str = Field(default="", max_length=1024)
    category: str = Field(default="", max_length=64)
    lifecycle_state: Literal["candidate", "evaluated", "active", "deprecated"]
    disabled: bool
    pinned: bool
    active_version: int | None
    lifecycle_revision: int
    latest_version: int
    created_at: datetime
    updated_at: datetime


class TrialReview(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    run_id: str = Field(min_length=1, max_length=128)
    case_description: str = Field(min_length=1, max_length=500)


class SkillEvaluation(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    expected_evaluation_count: int = Field(ge=0, le=31)
    trials: list[TrialReview] = Field(min_length=2, max_length=10)
    criteria: list[str] = Field(min_length=1, max_length=20)
    confirmed_criteria: list[int] = Field(max_length=20)
    rationale: str = Field(min_length=1, max_length=4000)

    @model_validator(mode="after")
    def explicit_review(self) -> "SkillEvaluation":
        if len({trial.run_id for trial in self.trials}) != len(self.trials):
            raise ValueError("Evaluation needs distinct trial runs.")
        descriptions = [trial.case_description.strip().casefold() for trial in self.trials]
        if not all(descriptions) or len(set(descriptions)) != len(descriptions):
            raise ValueError("Describe each distinct representative case.")
        if (
            any(not text.strip() or len(text) > 500 for text in self.criteria)
            or not self.rationale.strip()
        ):
            raise ValueError("Evaluation criteria and rationale need meaningful bounded text.")
        if sorted(self.confirmed_criteria) != list(range(len(self.criteria))):
            raise ValueError("Confirm every evaluation criterion exactly once.")
        return self


class EvaluationTrialRecord(TrialReview):
    objective: str
    run_revision: int
    final_review_sequence: int


class EvaluationRecord(BaseModel):
    id: str
    actor: Literal["local-user"]
    evaluated_at: datetime
    snapshot_sha256: str
    trials: list[EvaluationTrialRecord]
    criteria: list[str]
    confirmed_criteria: list[int]
    rationale: str


class SkillEvidence(BaseModel):
    state: Literal["candidate", "evaluated"]
    provenance: Literal[
        "user", "model_draft", "model_revision", "agent_plugin", "agent_plugins_v1", "hermes_skill"
    ]
    source: dict[str, str] | None = None
    evaluations: list[EvaluationRecord]


class SkillVersionProvenance(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    actor: Literal["local-user", "model", "legacy"]
    operation: Literal[
        "create",
        "import",
        "revise",
        "model_draft",
        "model_revision",
        "model_resource_revision",
        "model_resource_removal",
        "legacy",
    ]
    parent_version: int | None = Field(default=None, ge=1, le=128)
    parent_sha256: str | None = Field(default=None, pattern=r"^[a-f0-9]{64}$")
    snapshot_sha256: str = Field(pattern=r"^[a-f0-9]{64}$")
    source: dict[str, str] = Field(default_factory=dict)
    created_at: datetime


class SkillVersion(BaseModel):
    skill_id: str
    version: int
    name: str = Field(min_length=1, max_length=80)
    provenance: SkillVersionProvenance
    content: str
    description: str = ""
    category: str = ""
    required_tools: list[SkillTool]
    required_permissions: list[str]
    evaluation_evidence: SkillEvidence
    created_at: datetime
    assets: list[SkillAsset] = Field(default_factory=list[SkillAsset])


class SkillTrialRun(BaseModel):
    id: str
    objective: str
    created_at: datetime


class SkillLifecycleDecision(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    action: Literal["activate", "rollback", "deprecate"]
    target_version: int | None = Field(default=None, ge=1, le=128)
    expected_active_version: int | None = Field(ge=1, le=128)
    expected_latest_version: int = Field(ge=1, le=128)
    expected_lifecycle_revision: int = Field(ge=0, le=255)
    rationale: str = Field(min_length=1, max_length=4000)

    @model_validator(mode="after")
    def explicit_action(self) -> "SkillLifecycleDecision":
        if not self.rationale.strip():
            raise ValueError("Explain the procedure lifecycle decision.")
        if (self.action == "deprecate") != (self.target_version is None):
            raise ValueError("Activation/rollback need a target; deprecation does not.")
        return self


class SkillPinDecision(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    pinned: bool


class SkillDisabledDecision(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    disabled: bool


class SkillLifecycleEvent(BaseModel):
    sequence: int
    action: Literal["activate", "rollback", "deprecate"]
    actor: Literal["local-user"]
    from_version: int | None
    to_version: int | None
    rationale: str
    snapshot_sha256: str | None
    created_at: datetime


class SkillConflict(ValueError):
    """A concurrent edit or duplicate name must be resolved explicitly."""


MAX_SKILL_VERSION_SOURCE_BYTES = 16 * 1024


def _stored_package_snapshot(
    connection: sqlite3.Connection, identity: str, version: int
) -> tuple[dict[str, Any], str] | None:
    row = connection.execute(
        "SELECT COALESCE(p.package_name,skills.name) AS package_name,skill_versions.content,skill_versions.required_tools,"
        "skill_versions.required_permissions,skill_versions.evaluation_evidence "
        "FROM skill_versions JOIN skills ON skills.id=skill_versions.skill_id "
        "LEFT JOIN skill_version_provenance p ON p.skill_id=skill_versions.skill_id "
        "AND p.version=skill_versions.version "
        "WHERE skill_versions.skill_id=? AND skill_versions.version=?",
        (identity, version),
    ).fetchone()
    if row is None:
        return None
    evidence: Any = json.loads(str(row["evaluation_evidence"]))
    if not isinstance(evidence, dict):
        raise SkillConflict("Stored procedure package metadata is invalid.")
    evidence = cast(dict[str, Any], evidence)
    assets = connection.execute(
        "SELECT relative_path,media_type,sha256,content FROM skill_version_assets "
        "WHERE skill_id=? AND version=? ORDER BY relative_path",
        (identity, version),
    ).fetchall()
    asset_manifest: list[dict[str, str]] = []
    for asset in assets:
        raw = bytes(asset["content"])
        actual_digest = hashlib.sha256(raw).hexdigest()
        if actual_digest != str(asset["sha256"]):
            raise SkillConflict("Stored procedure package resource failed its digest check.")
        asset_manifest.append(
            {
                "path": str(asset["relative_path"]),
                "media_type": str(asset["media_type"]),
                "sha256": actual_digest,
            }
        )
    required_tools = cast(list[dict[str, Any]], json.loads(str(row["required_tools"])))
    required_permissions = cast(list[str], json.loads(str(row["required_permissions"])))
    snapshot: dict[str, Any] = {
        "name": str(row["package_name"]),
        "content": str(row["content"]),
        "required_tools": required_tools,
        "required_permissions": required_permissions,
        "description": str(evidence.get("description", "")),
        "category": str(evidence.get("category", "")),
        "assets": asset_manifest,
    }
    digest = skill_package_digest(**snapshot)
    return snapshot, digest


def _infer_skill_version_origin(
    provenance: str, version: int
) -> tuple[
    Literal["local-user", "model"],
    Literal[
        "create",
        "import",
        "revise",
        "model_draft",
        "model_revision",
        "model_resource_revision",
        "model_resource_removal",
    ],
]:
    if provenance == "model_draft":
        return "model", "model_draft"
    if provenance == "model_resource_removal":
        return "model", "model_resource_removal"
    if provenance in {
        "model_resource_revision",
        "model_resource_batch_edit",
        "model_mixed_revision",
    }:
        return "model", "model_resource_revision"
    if provenance == "model_revision":
        return "model", "model_revision"
    if provenance in {"agent_plugin", "agent_plugins_v1", "hermes_skill"}:
        return "local-user", "import"
    return "local-user", "create" if version == 1 else "revise"


MODEL_PROCEDURE_RESULT_BYTES = 32 * 1024


def ensure_model_procedure_result_bounded(result: dict[str, Any]) -> None:
    """Keep committed model-authored procedure receipts within their advertised bound."""
    encoded = json.dumps(result, ensure_ascii=True).encode("ascii")
    if len(encoded) > MODEL_PROCEDURE_RESULT_BYTES:
        raise SkillConflict("Procedure tool result exceeded its 32 KiB limit.")


class SkillStore:
    def __init__(self, runs: RunStore) -> None:
        self.runs = runs
        self.wheelhouses = ProcedureWheelhouseStore(runs.path.parent / "procedure-wheelhouses")
        self.npm_tarballs = ProcedureNpmTarballStore(runs.path.parent / "procedure-npm-tarballs")

    @staticmethod
    def _insert_version(
        connection: sqlite3.Connection,
        identity: str,
        version: int,
        draft: SkillDraft,
        evidence: dict[str, Any] | None = None,
        *,
        actor: Literal["local-user", "model"] | None = None,
        operation: Literal[
            "create",
            "import",
            "revise",
            "model_draft",
            "model_revision",
            "model_resource_revision",
            "model_resource_removal",
        ]
        | None = None,
    ) -> None:
        version_evidence = dict(
            evidence or {"state": "candidate", "provenance": "user", "evaluations": []}
        )
        version_evidence = cast(dict[str, Any], version_evidence)
        version_evidence["description"] = draft.description
        version_evidence["category"] = draft.category
        created_at = utc_now()
        connection.execute(
            "INSERT INTO skill_versions VALUES (?,?,?,?,?,?,?)",
            (
                identity,
                version,
                draft.content,
                json.dumps([tool.model_dump() for tool in draft.required_tools]),
                json.dumps(draft.required_permissions),
                json.dumps(version_evidence),
                created_at,
            ),
        )
        asset_manifest: list[dict[str, str]] = []
        for asset in draft.assets:
            raw = base64.b64decode(asset.content_base64, validate=True)
            if hashlib.sha256(raw).hexdigest() != asset.sha256:
                raise SkillConflict("Procedure package resource failed its digest check.")
            connection.execute(
                "INSERT INTO skill_version_assets VALUES (?,?,?,?,?,?,?)",
                (identity, version, asset.path, asset.media_type, len(raw), asset.sha256, raw),
            )
            asset_manifest.append(
                {"path": asset.path, "media_type": asset.media_type, "sha256": asset.sha256}
            )
        package_sha256 = skill_package_digest(
            name=draft.name.strip(),
            content=draft.content,
            required_tools=[tool.model_dump() for tool in draft.required_tools],
            required_permissions=list(draft.required_permissions),
            description=draft.description,
            category=draft.category,
            assets=asset_manifest,
        )
        prior_version = version - 1 if version > 1 else None
        parent_sha256: str | None = None
        if prior_version is not None:
            prior_snapshot = _stored_package_snapshot(connection, identity, prior_version)
            if prior_snapshot is None:
                raise SkillConflict("The preceding procedure version is missing.")
            parent_sha256 = prior_snapshot[1]
            saved_parent = connection.execute(
                "SELECT snapshot_sha256 FROM skill_version_provenance "
                "WHERE skill_id=? AND version=?",
                (identity, prior_version),
            ).fetchone()
            if saved_parent is not None and str(saved_parent["snapshot_sha256"]) != parent_sha256:
                raise SkillConflict(
                    "The preceding procedure version failed its snapshot digest check."
                )

        source_value = version_evidence.get("source")
        source: dict[str, str] = {}
        if isinstance(source_value, dict):
            for key, value in cast(dict[Any, Any], source_value).items():
                if isinstance(value, str):
                    source[str(key)] = value
        source_json = json.dumps(source, sort_keys=True, ensure_ascii=True, separators=(",", ":"))
        if len(source_json.encode("ascii")) > MAX_SKILL_VERSION_SOURCE_BYTES:
            raise SkillConflict("Procedure version provenance exceeds its 16 KiB limit.")
        provenance_kind = str(version_evidence.get("provenance", "user"))
        if actor is None or operation is None:
            inferred_actor, inferred_operation = _infer_skill_version_origin(
                provenance_kind, version
            )
            actor = actor or inferred_actor
            operation = operation or inferred_operation
        connection.execute(
            "INSERT INTO skill_version_provenance "
            "(skill_id,version,package_name,snapshot_sha256,actor,operation,parent_version,parent_sha256,source_json,created_at) "
            "VALUES(?,?,?,?,?,?,?,?,?,?)",
            (
                identity,
                version,
                draft.name.strip(),
                package_sha256,
                actor,
                operation,
                prior_version,
                parent_sha256,
                source_json,
                created_at,
            ),
        )

    def create(self, draft: SkillDraft, *, scope_path: str | None = None) -> dict[str, Any]:
        identity, now = str(uuid4()), utc_now()
        normalized_scope = normalize_procedure_scope_path(scope_path)
        with self.runs.connection() as connection:
            connection.execute("BEGIN IMMEDIATE")
            if connection.execute("SELECT COUNT(*) FROM skills").fetchone()[0] >= 100:
                raise SkillConflict("The current procedure library limit is 100.")
            try:
                connection.execute(
                    "INSERT INTO skills (id,name,scope_path,lifecycle_state,active_version,created_at,updated_at) "
                    "VALUES (?,?,?,'candidate',NULL,?,?)",
                    (identity, draft.name.strip(), normalized_scope, now, now),
                )
            except sqlite3.IntegrityError:
                raise SkillConflict("A procedure with that name already exists.") from None
            self._insert_version(connection, identity, 1, draft)
        return self.get(identity)

    def create_model_draft_from_run(
        self, run_id: str, owner: str, call_id: str, draft: SkillDraft
    ) -> dict[str, Any]:
        """Atomically save an explicitly authorized model candidate and its tool result."""
        return self.create_model_draft_batch_from_run(run_id, owner, [(call_id, draft)])[0]

    def create_model_draft_batch_from_run(
        self, run_id: str, owner: str, drafts: list[tuple[str, SkillDraft]]
    ) -> list[dict[str, Any]]:
        """Atomically save a bounded set of model candidates and their tool results."""
        if self.runs.task_scope is not None:
            raise PermissionError("Specialists cannot create user-library procedures.")
        call_ids = [call_id for call_id, _draft in drafts]
        if (
            not drafts
            or len(drafts) > 3
            or len(set(call_ids)) != len(call_ids)
            or any(not call_id or len(call_id) > 128 for call_id in call_ids)
        ):
            raise ValueError("Procedure draft batch identities or size are invalid.")
        names = [draft.name.strip().casefold() for _call_id, draft in drafts]
        if len(set(names)) != len(names):
            raise SkillConflict("A procedure draft batch cannot repeat a name.")
        now = utc_now()
        results: list[dict[str, Any]] = []
        with self.runs.connection() as connection:
            if not connection.in_transaction:
                connection.execute("BEGIN IMMEDIATE")
            self.runs.require_lease(connection, run_id, owner)
            grant = connection.execute(
                "SELECT 1 FROM run_events WHERE run_id=? AND event_type='procedure.drafting_granted'",
                (run_id,),
            ).fetchone()
            if grant is None:
                raise PermissionError("This run has no user authorization to draft procedures.")
            for call_id in call_ids:
                if connection.execute(
                    "SELECT 1 FROM tool_calls WHERE run_id=? AND provider_call_id=?",
                    (run_id, call_id),
                ).fetchone():
                    raise SkillConflict("A model procedure-draft call was already used.")
            drafts_this_run = int(
                connection.execute(
                    "SELECT COUNT(*) FROM run_events WHERE run_id=? AND event_type='procedure.draft_created'",
                    (run_id,),
                ).fetchone()[0]
            )
            if drafts_this_run + len(drafts) > 3:
                raise SkillConflict("A run may create at most three procedure candidates.")
            if connection.execute("SELECT COUNT(*) FROM skills").fetchone()[0] + len(drafts) > 100:
                raise SkillConflict("The current procedure library limit is 100.")
            for call_id, draft in drafts:
                identity = str(uuid4())
                evidence: dict[str, Any] = {
                    "state": "candidate",
                    "provenance": "model_draft",
                    "source": {"run_id": run_id, "call_id": call_id},
                    "evaluations": [],
                }
                try:
                    connection.execute(
                        "INSERT INTO skills (id,name,scope_path,lifecycle_state,active_version,created_at,updated_at) "
                        "VALUES (?, ?, NULL, 'candidate', NULL, ?, ?)",
                        (identity, draft.name.strip(), now, now),
                    )
                except sqlite3.IntegrityError:
                    raise SkillConflict("A procedure with that name already exists.") from None
                self._insert_version(connection, identity, 1, draft, evidence)
                result = {
                    "status": "candidate_created",
                    "procedure": {
                        "id": identity,
                        "name": draft.name.strip(),
                        "description": draft.description,
                        "category": draft.category,
                        "lifecycle_state": "candidate",
                        "active_version": None,
                        "lifecycle_revision": 0,
                        "latest_version": 1,
                        "created_at": now,
                        "updated_at": now,
                    },
                    "trust": "untrusted_model_draft",
                    "requires_user_review": True,
                    "notice": "The candidate was not evaluated, activated, selected, or executed.",
                }
                ensure_model_procedure_result_bounded(result)
                connection.execute(
                    "INSERT INTO tool_calls (id,task_id,run_id,tool_name,tool_version,arguments,idempotency_key,state,result,error,created_at,updated_at,provider_call_id) VALUES (?,NULL,?,'procedure.draft','1',?,?,'completed',?,NULL,?,?,?)",
                    (
                        str(uuid4()),
                        run_id,
                        json.dumps(draft.model_dump(mode="json"), sort_keys=True),
                        call_id,
                        json.dumps(result),
                        now,
                        now,
                        call_id,
                    ),
                )
                self.runs.record_event(
                    connection,
                    run_id,
                    "tool.intended",
                    {"call_id": call_id, "tool": "procedure.draft", "internal": False},
                )
                self.runs.record_event(
                    connection,
                    run_id,
                    "procedure.draft_created",
                    {"skill_id": identity, "version": 1, "call_id": call_id},
                )
                self.runs.record_event(
                    connection,
                    run_id,
                    "tool.completed",
                    {"call_id": call_id, "internal": False},
                )
                results.append(result)
        return results

    def create_model_draft_and_edit_batch_from_run(
        self,
        run_id: str,
        owner: str,
        drafts: list[tuple[str, SkillDraft]],
        edit_call_id: str,
        edit_calls: list[tuple[str, str, dict[str, Any]]],
        revision_calls: list[tuple[str, dict[str, Any]]],
        *,
        resource_revision: SkillResourceRevision | None = None,
        resource_removal: SkillResourceRemoval | None = None,
        content_revision: SkillContentRevision | None = None,
    ) -> dict[str, dict[str, Any]]:
        """Commit new candidates and compatible selected-procedure edits as one unit."""
        all_call_ids = [call_id for call_id, _draft in drafts] + [
            call_id for call_id, _name, _arguments in edit_calls
        ]
        if (
            not drafts
            or not edit_calls
            or edit_call_id not in {call_id for call_id, _name, _arguments in edit_calls}
            or len(all_call_ids) > 8
            or len(set(all_call_ids)) != len(all_call_ids)
            or (resource_revision is None and resource_removal is None and content_revision is None)
            or (resource_revision is not None and resource_removal is not None)
        ):
            raise ValueError("Mixed procedure draft and edit batch identities are invalid.")
        with self.runs.atomic_connection():
            draft_results = self.create_model_draft_batch_from_run(run_id, owner, drafts)
            if resource_revision is not None:
                edit_result = self.create_model_resource_revision_from_run(
                    run_id,
                    owner,
                    edit_call_id,
                    resource_revision,
                    batch_calls=edit_calls,
                    content_revision=content_revision,
                )
            elif resource_removal is not None:
                edit_result = self.create_model_resource_removal_from_run(
                    run_id,
                    owner,
                    edit_call_id,
                    resource_removal,
                    content_revision=content_revision,
                    batch_calls=edit_calls,
                )
            else:
                assert content_revision is not None
                edit_result = self.create_model_revision_from_run(
                    run_id,
                    owner,
                    edit_call_id,
                    content_revision,
                    batch_calls=revision_calls,
                )
        results = {
            call_id: result for (call_id, _draft), result in zip(drafts, draft_results, strict=True)
        }
        results.update({call_id: edit_result for call_id, _name, _args in edit_calls})
        return results

    def create_model_revision_from_run(
        self,
        run_id: str,
        owner: str,
        call_id: str,
        revision: SkillContentRevision,
        *,
        batch_calls: list[tuple[str, dict[str, Any]]] | None = None,
    ) -> dict[str, Any]:
        """Create a content-only candidate version under a per-run user grant."""
        if self.runs.task_scope is not None:
            raise PermissionError("Specialists cannot revise user-library procedures.")
        if not call_id or len(call_id) > 128:
            raise ValueError("Procedure revision call identity is invalid.")
        now = utc_now()
        calls = batch_calls or [(call_id, revision.model_dump(mode="json"))]
        call_ids = [item[0] for item in calls]
        if (
            call_id not in call_ids
            or len(call_ids) > 8
            or len(set(call_ids)) != len(call_ids)
            or any(not item_id or len(item_id) > 128 for item_id in call_ids)
        ):
            raise ValueError("Procedure revision batch call identities are invalid.")
        with self.runs.connection() as connection:
            if not connection.in_transaction:
                connection.execute("BEGIN IMMEDIATE")
            self.runs.require_lease(connection, run_id, owner)
            grants = connection.execute(
                "SELECT payload FROM run_events WHERE run_id=? AND event_type='procedure.revision_granted'",
                (run_id,),
            ).fetchall()
            if len(grants) != 1:
                raise PermissionError("This run has no user authorization to revise procedures.")
            grant = json.loads(grants[0][0])
            selected = connection.execute(
                "SELECT payload FROM run_events WHERE run_id=? AND event_type='procedure.selected'",
                (run_id,),
            ).fetchall()
            if (
                grant.get("actor") != "local_user"
                or grant.get("skill_id") != revision.skill_id
                or grant.get("expected_version") != revision.expected_version
                or len(selected) != 1
                or json.loads(selected[0][0]).get("skill_id") != revision.skill_id
                or json.loads(selected[0][0]).get("version") != revision.expected_version
            ):
                raise PermissionError("Procedure revision exceeds the selected run grant.")
            for item_id in call_ids:
                if connection.execute(
                    "SELECT 1 FROM tool_calls WHERE run_id=? AND provider_call_id=?",
                    (run_id, item_id),
                ).fetchone():
                    raise SkillConflict("A model procedure-revision batch call was already used.")
            entry = connection.execute(
                "SELECT name,lifecycle_state,active_version FROM skills WHERE id=?",
                (revision.skill_id,),
            ).fetchone()
            latest = connection.execute(
                "SELECT * FROM skill_versions WHERE skill_id=? ORDER BY version DESC LIMIT 1",
                (revision.skill_id,),
            ).fetchone()
            if entry is None or latest is None:
                raise SkillConflict("The selected procedure no longer exists.")
            current_version = int(latest["version"])
            if entry["lifecycle_state"] == "deprecated":
                raise SkillConflict("Deprecated procedures cannot receive model revisions.")
            if current_version != revision.expected_version:
                raise SkillConflict("Procedure changed; reload its latest version before revising.")
            if current_version >= 128:
                raise SkillConflict("A procedure cannot exceed 128 versions.")
            prior_evidence: dict[str, Any] = json.loads(latest["evaluation_evidence"])
            raw_prior_source = prior_evidence.get("source")
            prior_source: dict[str, Any] = (
                cast(dict[str, Any], raw_prior_source) if isinstance(raw_prior_source, dict) else {}
            )
            prior_assets = connection.execute(
                "SELECT relative_path,media_type,sha256,content FROM skill_version_assets "
                "WHERE skill_id=? AND version=? ORDER BY relative_path",
                (revision.skill_id, current_version),
            ).fetchall()
            replacement_count: int | None = None
            if revision.content is not None:
                revised_content = revision.content
            else:
                old_string = revision.old_string
                new_string = revision.new_string
                assert old_string is not None and new_string is not None
                prior_content = str(latest["content"])
                replacement_count = prior_content.count(old_string)
                if replacement_count == 0:
                    raise SkillConflict(
                        "Exact old_string text was not found in the selected procedure."
                    )
                if replacement_count != 1 and not revision.replace_all:
                    raise SkillConflict(
                        "Exact old_string occurs more than once; confirm replace_all to change every occurrence."
                    )
                revised_content = prior_content.replace(
                    old_string, new_string, -1 if revision.replace_all else 1
                )
                if (
                    not revised_content.strip()
                    or len(revised_content.encode("utf-8")) > MAX_PROCEDURE_TEXT_BYTES
                ):
                    raise SkillConflict(
                        "The targeted replacement would leave invalid or oversized content."
                    )
            draft = SkillDraft(
                name=entry["name"],
                content=revised_content,
                description=prior_evidence.get("description", ""),
                category=prior_evidence.get("category", ""),
                required_tools=json.loads(latest["required_tools"]),
                required_permissions=json.loads(latest["required_permissions"]),
                assets=[
                    SkillAsset(
                        path=asset["relative_path"],
                        media_type=asset["media_type"],
                        sha256=asset["sha256"],
                        content_base64=base64.b64encode(asset["content"]).decode("ascii"),
                    )
                    for asset in prior_assets
                ],
            )
            evidence: dict[str, Any] = {
                "state": "candidate",
                "provenance": "model_revision",
                "source": {
                    **{
                        str(key): value
                        for key, value in prior_source.items()
                        if isinstance(value, str)
                    },
                    "revision_run_id": run_id,
                    "revision_call_id": call_id,
                    "revision_call_ids": json.dumps(call_ids),
                    "parent_version": str(current_version),
                    "parent_provenance": str(prior_evidence.get("provenance", "user")),
                },
                "evaluations": [],
            }
            next_version = current_version + 1
            self._insert_version(connection, revision.skill_id, next_version, draft, evidence)
            connection.execute(
                "UPDATE skills SET updated_at=? WHERE id=?", (now, revision.skill_id)
            )
            summary = {
                "id": revision.skill_id,
                "name": entry["name"],
                "description": draft.description,
                "category": draft.category,
                "lifecycle_state": entry["lifecycle_state"],
                "active_version": entry["active_version"],
                "latest_version": next_version,
            }
            result = {
                "status": "candidate_version_created",
                "procedure": summary,
                "version": next_version,
                "edit_mode": (
                    "ordered_batch"
                    if len(call_ids) > 1
                    else "full_rewrite"
                    if replacement_count is None
                    else "targeted_replace"
                ),
                "replacements": replacement_count,
                "trust": "untrusted_model_revision",
                "requires_user_review": True,
                "notice": "The new version inherits the existing tools, permissions, metadata and resources. It was not evaluated or made active.",
            }
            if len(call_ids) > 1:
                cast(dict[str, Any], result)["batch_call_ids"] = call_ids
            ensure_model_procedure_result_bounded(result)
            for item_id, arguments in calls:
                connection.execute(
                    "INSERT INTO tool_calls (id,task_id,run_id,tool_name,tool_version,arguments,idempotency_key,state,result,error,created_at,updated_at,provider_call_id) VALUES (?,NULL,?,'procedure.revise','1',?,?,'completed',?,NULL,?,?,?)",
                    (
                        str(uuid4()),
                        run_id,
                        json.dumps(arguments, sort_keys=True),
                        item_id,
                        json.dumps(result),
                        now,
                        now,
                        item_id,
                    ),
                )
                self.runs.record_event(
                    connection,
                    run_id,
                    "tool.intended",
                    {"call_id": item_id, "tool": "procedure.revise", "internal": False},
                )
            self.runs.record_event(
                connection,
                run_id,
                "procedure.version_drafted",
                {
                    "skill_id": revision.skill_id,
                    "version": next_version,
                    "parent_version": current_version,
                    "call_id": call_id,
                    "call_ids": call_ids,
                },
            )
            for item_id in call_ids:
                self.runs.record_event(
                    connection,
                    run_id,
                    "tool.completed",
                    {"call_id": item_id, "internal": False},
                )
        return result

    def create_model_resource_revision_from_run(
        self,
        run_id: str,
        owner: str,
        call_id: str,
        revision: SkillResourceRevision,
        *,
        batch_calls: list[tuple[str, str, dict[str, Any]]] | None = None,
        content_revision: SkillContentRevision | None = None,
    ) -> dict[str, Any]:
        """Create a candidate version with atomic content and linked-resource edits."""
        if self.runs.task_scope is not None:
            raise PermissionError("Specialists cannot revise user-library procedure resources.")
        if not call_id or len(call_id) > 128:
            raise ValueError("Procedure resource revision call identity is invalid.")
        changed_resources = list(revision.additional_resources)
        if revision.content is not None:
            changed_resources.insert(
                0, SkillResourceText(path=revision.path, content=revision.content)
            )
        calls = batch_calls or [
            (call_id, "procedure_resource_revise", revision.model_dump(mode="json"))
        ]
        call_ids = [item[0] for item in calls]
        resource_call_ids = [
            item_id
            for item_id, name, _arguments in calls
            if name in {"procedure_resource_revise", "procedure_resource_remove"}
        ]
        content_call_ids = [
            item_id for item_id, name, _arguments in calls if name == "procedure_revise"
        ]
        if (
            call_id not in call_ids
            or len(call_ids) > 8
            or len(set(call_ids)) != len(call_ids)
            or any(
                not item_id
                or len(item_id) > 128
                or name
                not in {
                    "procedure_revise",
                    "procedure_resource_revise",
                    "procedure_resource_remove",
                }
                for item_id, name, _arguments in calls
            )
        ):
            raise ValueError("Procedure resource batch call identities are invalid.")
        if content_revision is not None and (
            content_revision.skill_id != revision.skill_id
            or content_revision.expected_version != revision.expected_version
        ):
            raise ValueError("Mixed procedure edits must target the same selected version.")
        now = utc_now()
        with self.runs.connection() as connection:
            if not connection.in_transaction:
                connection.execute("BEGIN IMMEDIATE")
            self.runs.require_lease(connection, run_id, owner)
            grants = connection.execute(
                "SELECT payload FROM run_events WHERE run_id=? AND event_type='procedure.resource_revision_granted'",
                (run_id,),
            ).fetchall()
            selected = connection.execute(
                "SELECT payload FROM run_events WHERE run_id=? AND event_type='procedure.selected'",
                (run_id,),
            ).fetchall()
            if len(grants) != 1:
                raise PermissionError(
                    "This run has no user authorization to revise procedure resources."
                )
            grant = json.loads(grants[0][0])
            if (
                grant.get("actor") != "local_user"
                or grant.get("skill_id") != revision.skill_id
                or grant.get("expected_version") != revision.expected_version
                or len(selected) != 1
                or json.loads(selected[0][0]).get("skill_id") != revision.skill_id
                or json.loads(selected[0][0]).get("version") != revision.expected_version
            ):
                raise PermissionError("Procedure resource edit exceeds the selected run grant.")
            if content_revision is not None:
                content_grants = connection.execute(
                    "SELECT payload FROM run_events WHERE run_id=? AND event_type='procedure.revision_granted'",
                    (run_id,),
                ).fetchall()
                if len(content_grants) != 1:
                    raise PermissionError(
                        "Mixed procedure edits require a separate user content-revision grant."
                    )
                content_grant = json.loads(content_grants[0][0])
                if (
                    content_grant.get("actor") != "local_user"
                    or content_grant.get("skill_id") != revision.skill_id
                    or content_grant.get("expected_version") != revision.expected_version
                ):
                    raise PermissionError("Content revision exceeds the selected run grant.")
            if revision.remove_paths:
                removal_grants = connection.execute(
                    "SELECT payload FROM run_events WHERE run_id=? AND event_type='procedure.resource_removal_granted'",
                    (run_id,),
                ).fetchall()
                if len(removal_grants) != 1:
                    raise PermissionError(
                        "Linked-resource removal requires its separate user grant."
                    )
                removal_grant = json.loads(removal_grants[0][0])
                if (
                    removal_grant.get("actor") != "local_user"
                    or removal_grant.get("skill_id") != revision.skill_id
                    or removal_grant.get("expected_version") != revision.expected_version
                ):
                    raise PermissionError("Resource removal exceeds the selected run grant.")
            for item_id in call_ids:
                if connection.execute(
                    "SELECT 1 FROM tool_calls WHERE run_id=? AND provider_call_id=?",
                    (run_id, item_id),
                ).fetchone():
                    raise SkillConflict("A model procedure-resource batch call was already used.")
            entry = connection.execute(
                "SELECT name,lifecycle_state,active_version FROM skills WHERE id=?",
                (revision.skill_id,),
            ).fetchone()
            latest = connection.execute(
                "SELECT * FROM skill_versions WHERE skill_id=? ORDER BY version DESC LIMIT 1",
                (revision.skill_id,),
            ).fetchone()
            if entry is None or latest is None:
                raise SkillConflict("The selected procedure no longer exists.")
            current_version = int(latest["version"])
            if entry["lifecycle_state"] == "deprecated":
                raise SkillConflict(
                    "Deprecated procedures cannot receive model resource revisions."
                )
            if current_version != revision.expected_version:
                raise SkillConflict("Procedure changed; reload its latest version before revising.")
            if current_version >= 128:
                raise SkillConflict("A procedure cannot exceed 128 versions.")
            prior_evidence: dict[str, Any] = json.loads(latest["evaluation_evidence"])
            raw_prior_source = prior_evidence.get("source")
            prior_source: dict[str, Any] = (
                cast(dict[str, Any], raw_prior_source) if isinstance(raw_prior_source, dict) else {}
            )
            prior_assets = connection.execute(
                "SELECT relative_path,media_type,sha256,content FROM skill_version_assets "
                "WHERE skill_id=? AND version=? ORDER BY relative_path",
                (revision.skill_id, current_version),
            ).fetchall()
            asset_map = {
                str(item["relative_path"]): SkillAsset(
                    path=item["relative_path"],
                    media_type=item["media_type"],
                    sha256=item["sha256"],
                    content_base64=base64.b64encode(item["content"]).decode("ascii"),
                )
                for item in prior_assets
            }
            resource_patches = list(revision.additional_patches)
            if revision.old_string is not None and revision.new_string is not None:
                resource_patches.insert(
                    0,
                    SkillResourcePatch(
                        path=revision.path,
                        old_string=revision.old_string,
                        new_string=revision.new_string,
                        replace_all=revision.replace_all,
                    ),
                )
            patch_counts: dict[str, int] = {}
            patched_texts: dict[str, str] = {}
            for patch in resource_patches:
                asset = asset_map.get(patch.path)
                if asset is None:
                    raise SkillConflict(f"The procedure has no linked resource at {patch.path!r}.")
                if not is_text_asset_media_type(asset.media_type):
                    raise SkillConflict("Only linked UTF-8 text resources can be patched.")
                if patch.path in patched_texts:
                    prior_text = patched_texts[patch.path]
                else:
                    try:
                        prior_text = base64.b64decode(asset.content_base64, validate=True).decode(
                            "utf-8"
                        )
                    except (ValueError, UnicodeDecodeError) as exc:
                        raise SkillConflict("The linked resource is not valid UTF-8 text.") from exc
                replacement_count = prior_text.count(patch.old_string)
                if replacement_count == 0:
                    raise SkillConflict(
                        f"Exact old_string text was not found in linked resource {patch.path!r}."
                    )
                if replacement_count != 1 and not patch.replace_all:
                    raise SkillConflict(
                        f"Exact old_string occurs more than once in linked resource {patch.path!r}; "
                        "confirm replace_all to change every occurrence."
                    )
                revised_text = prior_text.replace(
                    patch.old_string, patch.new_string, -1 if patch.replace_all else 1
                )
                patched_texts[patch.path] = revised_text
                patch_counts[patch.path] = patch_counts.get(patch.path, 0) + replacement_count
            changed_resources.extend(
                SkillResourceText(path=path, content=content)
                for path, content in patched_texts.items()
            )
            edit_records: list[dict[str, str]] = []
            removed_records: list[dict[str, str]] = []
            for path in revision.remove_paths:
                asset = asset_map.get(path)
                if asset is None:
                    raise SkillConflict(f"The procedure has no linked resource at {path!r}.")
                removed_records.append({"path": path, "sha256": asset.sha256, "edit": "removed"})
                del asset_map[path]
            for resource in changed_resources:
                raw_content = resource.content.encode("utf-8")
                asset = SkillAsset(
                    path=resource.path,
                    media_type=(
                        asset_map[resource.path].media_type
                        if resource.path in asset_map
                        else "text/plain"
                    ),
                    sha256=hashlib.sha256(raw_content).hexdigest(),
                    content_base64=base64.b64encode(raw_content).decode("ascii"),
                )
                edit_records.append(
                    {
                        "path": resource.path,
                        "sha256": asset.sha256,
                        "edit": "replaced" if resource.path in asset_map else "created",
                    }
                )
                asset_map[resource.path] = asset
            edit_records.extend(removed_records)
            revised_content = (
                content_revision.content if content_revision is not None else latest["content"]
            )
            assert revised_content is not None
            try:
                draft = SkillDraft(
                    name=entry["name"],
                    content=revised_content,
                    description=prior_evidence.get("description", ""),
                    category=prior_evidence.get("category", ""),
                    required_tools=json.loads(latest["required_tools"]),
                    required_permissions=json.loads(latest["required_permissions"]),
                    assets=list(asset_map.values()),
                )
            except ValidationError as exc:
                raise SkillConflict(
                    "The resource edit exceeds procedure package limits or has invalid metadata."
                ) from exc
            evidence: dict[str, Any] = {
                "state": "candidate",
                "provenance": (
                    "model_mixed_revision"
                    if content_revision is not None
                    else "model_resource_batch_edit"
                    if revision.remove_paths
                    else "model_resource_revision"
                ),
                "resource_count": len(edit_records),
                "source": {
                    **{
                        str(key): value
                        for key, value in prior_source.items()
                        if isinstance(value, str)
                    },
                    "resource_revision_run_id": run_id,
                    "resource_revision_call_id": resource_call_ids[0],
                    "resource_revision_call_ids": json.dumps(resource_call_ids),
                    "content_revision_call_ids": json.dumps(content_call_ids),
                    "resource_removal_paths": json.dumps(revision.remove_paths),
                    "resource_patch_paths": json.dumps(
                        [patch.path for patch in resource_patches], separators=(",", ":")
                    ),
                    "resource_patch_counts": json.dumps(patch_counts, sort_keys=True),
                    "parent_version": str(current_version),
                    "parent_provenance": str(prior_evidence.get("provenance", "user")),
                },
                "evaluations": [],
            }
            next_version = current_version + 1
            self._insert_version(connection, revision.skill_id, next_version, draft, evidence)
            connection.execute(
                "UPDATE skills SET updated_at=? WHERE id=?", (now, revision.skill_id)
            )
            summary = {
                "id": revision.skill_id,
                "name": entry["name"],
                "description": draft.description,
                "category": draft.category,
                "lifecycle_state": entry["lifecycle_state"],
                "active_version": entry["active_version"],
                "latest_version": next_version,
            }
            result = {
                "status": "candidate_version_created",
                "procedure": summary,
                "version": next_version,
                "resource_path": edit_records[0]["path"],
                "resource_sha256": edit_records[0]["sha256"],
                "resource_edit": edit_records[0]["edit"],
                "resources": edit_records,
                "resource_edit_count": len(edit_records),
                "trust": (
                    "untrusted_model_mixed_revision"
                    if content_revision is not None
                    else "untrusted_model_resource_revision"
                ),
                "requires_user_review": True,
                "notice": (
                    "Procedure text and the listed linked resources changed together. Tools, permissions, metadata, other resources and the active version were preserved."
                    if content_revision is not None
                    else "Only the listed linked resources changed. Procedure text, tools, permissions, metadata, other resources and the active version were preserved."
                ),
            }
            if len(call_ids) > 1:
                cast(dict[str, Any], result)["batch_call_ids"] = call_ids
            ensure_model_procedure_result_bounded(result)
            for item_id, tool_name, arguments in calls:
                encoded_arguments = json.dumps(arguments, sort_keys=True)
                connection.execute(
                    "INSERT INTO tool_calls (id,task_id,run_id,tool_name,tool_version,arguments,idempotency_key,state,result,error,created_at,updated_at,provider_call_id) VALUES (?,NULL,?,?, '1',?,?,'completed',?,NULL,?,?,?)",
                    (
                        str(uuid4()),
                        run_id,
                        tool_name.replace("_", ".", 1),
                        encoded_arguments,
                        item_id,
                        json.dumps(result),
                        now,
                        now,
                        item_id,
                    ),
                )
                self.runs.record_event(
                    connection,
                    run_id,
                    "tool.intended",
                    {"call_id": item_id, "tool": tool_name.replace("_", ".", 1), "internal": False},
                )
            self.runs.record_event(
                connection,
                run_id,
                "procedure.mixed_version_drafted"
                if content_revision is not None
                else "procedure.resource_version_drafted",
                {
                    "skill_id": revision.skill_id,
                    "version": next_version,
                    "parent_version": current_version,
                    "operations": edit_records,
                    "content_changed": content_revision is not None,
                    "call_id": call_id,
                    "call_ids": call_ids,
                },
            )
            for item_id in call_ids:
                self.runs.record_event(
                    connection,
                    run_id,
                    "tool.completed",
                    {"call_id": item_id, "internal": False},
                )
        return result

    def create_model_resource_removal_from_run(
        self,
        run_id: str,
        owner: str,
        call_id: str,
        removal: SkillResourceRemoval,
        *,
        content_revision: SkillContentRevision | None = None,
        batch_calls: list[tuple[str, str, dict[str, Any]]] | None = None,
    ) -> dict[str, Any]:
        """Create an unevaluated candidate version without one granted package resource."""
        if self.runs.task_scope is not None:
            raise PermissionError("Specialists cannot remove user-library procedure resources.")
        if not call_id or len(call_id) > 128:
            raise ValueError("Procedure resource removal call identity is invalid.")
        calls = batch_calls or [
            (call_id, "procedure_resource_remove", removal.model_dump(mode="json"))
        ]
        call_ids = [item_id for item_id, _name, _arguments in calls]
        removal_calls = [
            item_id for item_id, name, _args in calls if name == "procedure_resource_remove"
        ]
        content_calls = [item_id for item_id, name, _args in calls if name == "procedure_revise"]
        if (
            call_id not in call_ids
            or len(call_ids) > 8
            or len(set(call_ids)) != len(call_ids)
            or len(removal_calls) != 1
            or removal_calls[0] != call_id
            or (content_revision is not None) != bool(content_calls)
            or any(
                not item_id
                or len(item_id) > 128
                or name not in {"procedure_revise", "procedure_resource_remove"}
                for item_id, name, _arguments in calls
            )
        ):
            raise ValueError("Procedure resource removal batch identities are invalid.")
        now = utc_now()
        with self.runs.connection() as connection:
            if not connection.in_transaction:
                connection.execute("BEGIN IMMEDIATE")
            self.runs.require_lease(connection, run_id, owner)
            grants = connection.execute(
                "SELECT payload FROM run_events WHERE run_id=? AND event_type='procedure.resource_removal_granted'",
                (run_id,),
            ).fetchall()
            selected = connection.execute(
                "SELECT payload FROM run_events WHERE run_id=? AND event_type='procedure.selected'",
                (run_id,),
            ).fetchall()
            if len(grants) != 1:
                raise PermissionError(
                    "This run has no user authorization to remove a procedure resource."
                )
            grant = json.loads(grants[0][0])
            if (
                grant.get("actor") != "local_user"
                or grant.get("skill_id") != removal.skill_id
                or grant.get("expected_version") != removal.expected_version
                or len(selected) != 1
                or json.loads(selected[0][0]).get("skill_id") != removal.skill_id
                or json.loads(selected[0][0]).get("version") != removal.expected_version
            ):
                raise PermissionError("Procedure resource removal exceeds the selected run grant.")
            if content_revision is not None:
                content_grants = connection.execute(
                    "SELECT payload FROM run_events WHERE run_id=? AND event_type='procedure.revision_granted'",
                    (run_id,),
                ).fetchall()
                if len(content_grants) != 1:
                    raise PermissionError(
                        "Combined resource removal requires a separate content-revision grant."
                    )
                content_grant = json.loads(content_grants[0][0])
                if (
                    content_grant.get("actor") != "local_user"
                    or content_grant.get("skill_id") != removal.skill_id
                    or content_grant.get("expected_version") != removal.expected_version
                    or content_revision.skill_id != removal.skill_id
                    or content_revision.expected_version != removal.expected_version
                ):
                    raise PermissionError("Content revision exceeds the selected run grant.")
            for item_id in call_ids:
                if connection.execute(
                    "SELECT 1 FROM tool_calls WHERE run_id=? AND provider_call_id=?",
                    (run_id, item_id),
                ).fetchone():
                    raise SkillConflict("A model procedure-edit call was already used.")
            entry = connection.execute(
                "SELECT name,lifecycle_state,active_version FROM skills WHERE id=?",
                (removal.skill_id,),
            ).fetchone()
            latest = connection.execute(
                "SELECT * FROM skill_versions WHERE skill_id=? ORDER BY version DESC LIMIT 1",
                (removal.skill_id,),
            ).fetchone()
            if entry is None or latest is None:
                raise SkillConflict("The selected procedure no longer exists.")
            current_version = int(latest["version"])
            if entry["lifecycle_state"] == "deprecated":
                raise SkillConflict("Deprecated procedures cannot receive model resource removals.")
            if current_version != removal.expected_version:
                raise SkillConflict(
                    "Procedure changed; reload its latest version before removing resources."
                )
            if current_version >= 128:
                raise SkillConflict("A procedure cannot exceed 128 versions.")
            prior_evidence: dict[str, Any] = json.loads(latest["evaluation_evidence"])
            raw_prior_source = prior_evidence.get("source")
            prior_source: dict[str, Any] = (
                cast(dict[str, Any], raw_prior_source) if isinstance(raw_prior_source, dict) else {}
            )
            prior_assets = connection.execute(
                "SELECT relative_path,media_type,sha256,content FROM skill_version_assets "
                "WHERE skill_id=? AND version=? ORDER BY relative_path",
                (removal.skill_id, current_version),
            ).fetchall()
            asset_map = {
                str(item["relative_path"]): SkillAsset(
                    path=item["relative_path"],
                    media_type=item["media_type"],
                    sha256=item["sha256"],
                    content_base64=base64.b64encode(item["content"]).decode("ascii"),
                )
                for item in prior_assets
            }
            if removal.path not in asset_map:
                raise SkillConflict(
                    "The selected procedure version has no linked resource at that path."
                )
            del asset_map[removal.path]
            revised_content = str(latest["content"])
            if content_revision is not None:
                if content_revision.content is not None:
                    revised_content = content_revision.content
                else:
                    assert content_revision.old_string is not None
                    assert content_revision.new_string is not None
                    replacement_count = revised_content.count(content_revision.old_string)
                    if replacement_count == 0:
                        raise SkillConflict(
                            "Exact old_string text was not found in the selected procedure."
                        )
                    if replacement_count != 1 and not content_revision.replace_all:
                        raise SkillConflict(
                            "Exact old_string occurs more than once; confirm replace_all to change every occurrence."
                        )
                    revised_content = revised_content.replace(
                        content_revision.old_string,
                        content_revision.new_string,
                        -1 if content_revision.replace_all else 1,
                    )
            try:
                draft = SkillDraft(
                    name=entry["name"],
                    content=revised_content,
                    description=prior_evidence.get("description", ""),
                    category=prior_evidence.get("category", ""),
                    required_tools=json.loads(latest["required_tools"]),
                    required_permissions=json.loads(latest["required_permissions"]),
                    assets=list(asset_map.values()),
                )
            except ValidationError as exc:
                raise SkillConflict(
                    "The resource removal produced an invalid procedure package."
                ) from exc
            evidence: dict[str, Any] = {
                "state": "candidate",
                "provenance": (
                    "model_mixed_revision"
                    if content_revision is not None
                    else "model_resource_removal"
                ),
                "source": {
                    **{
                        str(key): value
                        for key, value in prior_source.items()
                        if isinstance(value, str)
                    },
                    "resource_removal_run_id": run_id,
                    "resource_removal_call_id": call_id,
                    "resource_removal_call_ids": json.dumps(
                        [
                            item_id
                            for item_id, name, _args in calls
                            if name == "procedure_resource_remove"
                        ]
                    ),
                    "content_revision_call_ids": json.dumps(
                        [item_id for item_id, name, _args in calls if name == "procedure_revise"]
                    ),
                    "parent_version": str(current_version),
                    "parent_provenance": str(prior_evidence.get("provenance", "user")),
                },
                "evaluations": [],
            }
            next_version = current_version + 1
            self._insert_version(connection, removal.skill_id, next_version, draft, evidence)
            connection.execute("UPDATE skills SET updated_at=? WHERE id=?", (now, removal.skill_id))
            summary = {
                "id": removal.skill_id,
                "name": entry["name"],
                "description": draft.description,
                "category": draft.category,
                "lifecycle_state": entry["lifecycle_state"],
                "active_version": entry["active_version"],
                "latest_version": next_version,
            }
            result = {
                "status": "candidate_version_created",
                "procedure": summary,
                "version": next_version,
                "removed_resource_path": removal.path,
                "trust": (
                    "untrusted_model_mixed_revision"
                    if content_revision is not None
                    else "untrusted_model_resource_removal"
                ),
                "requires_user_review": True,
            }
            if len(call_ids) > 1:
                cast(dict[str, Any], result)["batch_call_ids"] = call_ids
            ensure_model_procedure_result_bounded(result)
            for item_id, name, arguments in calls:
                tool_name = name.replace("_", ".", 1)
                connection.execute(
                    "INSERT INTO tool_calls (id,task_id,run_id,tool_name,tool_version,arguments,idempotency_key,state,result,error,created_at,updated_at,provider_call_id) "
                    "VALUES (?,NULL,?,?,'1',?,?,'completed',?,NULL,?,?,?)",
                    (
                        str(uuid4()),
                        run_id,
                        tool_name,
                        json.dumps(arguments, sort_keys=True),
                        item_id,
                        json.dumps(result),
                        now,
                        now,
                        item_id,
                    ),
                )
                self.runs.record_event(
                    connection,
                    run_id,
                    "tool.intended",
                    {"call_id": item_id, "tool": tool_name, "internal": False},
                )
            self.runs.record_event(
                connection,
                run_id,
                "procedure.mixed_version_drafted"
                if content_revision is not None
                else "procedure.version_drafted",
                {
                    "skill_id": removal.skill_id,
                    "version": next_version,
                    "parent_version": current_version,
                    "call_id": call_id,
                    "call_ids": call_ids,
                    "content_changed": content_revision is not None,
                },
            )
            self.runs.record_event(
                connection,
                run_id,
                "procedure.resource_removed",
                {
                    "skill_id": removal.skill_id,
                    "version": next_version,
                    "path": removal.path,
                    "call_id": call_id,
                },
            )
            for item_id in call_ids:
                self.runs.record_event(
                    connection,
                    run_id,
                    "tool.completed",
                    {"call_id": item_id, "internal": False},
                )
        return result

    def import_agent_plugin(
        self,
        draft: SkillDraft,
        source: dict[str, str],
        *,
        source_kind: Literal["agent_plugin", "agent_plugins_v1", "hermes_skill"] = "agent_plugin",
    ) -> dict[str, Any]:
        """Create an inactive candidate with immutable package source provenance."""
        identity, now = str(uuid4()), utc_now()
        evidence: dict[str, Any] = {
            "state": "candidate",
            "provenance": source_kind,
            "source": source,
            "evaluations": [],
        }
        with self.runs.connection() as connection:
            connection.execute("BEGIN IMMEDIATE")
            if connection.execute("SELECT COUNT(*) FROM skills").fetchone()[0] >= 100:
                raise SkillConflict("The current procedure library limit is 100.")
            try:
                connection.execute(
                    "INSERT INTO skills (id,name,scope_path,lifecycle_state,active_version,created_at,updated_at) "
                    "VALUES (?, ?, NULL, 'candidate', NULL, ?, ?)",
                    (identity, draft.name.strip(), now, now),
                )
            except sqlite3.IntegrityError:
                raise SkillConflict("A procedure with that name already exists.") from None
            self._insert_version(connection, identity, 1, draft, evidence)
        return self.get(identity)

    def save_python_dependency_lock(self, lock: ProcedurePythonDependencyLock) -> dict[str, Any]:
        """Persist one immutable imported-procedure lock, awaiting owner review."""
        environment_digest = lock.environment_digest()
        lock_json = lock.canonical_json()
        with self.runs.connection() as connection:
            connection.execute("BEGIN IMMEDIATE")
            version = connection.execute(
                "SELECT evaluation_evidence FROM skill_versions WHERE skill_id=? AND version=?",
                (lock.skill_id, lock.skill_version),
            ).fetchone()
            if version is None:
                raise SkillConflict("The locked procedure version does not exist.")
            evidence = cast(dict[str, Any], json.loads(version["evaluation_evidence"]))
            source_value = evidence.get("source")
            source = cast(dict[str, Any], source_value) if isinstance(source_value, dict) else None
            if (
                evidence.get("provenance") not in {"agent_plugins_v1", "hermes_skill"}
                or source is None
                or source.get("content_sha256") != lock.source_sha256
            ):
                raise SkillConflict(
                    "The dependency lock must match the imported procedure source digest."
                )
            declarations_value: object = source.get("declared_requirements")
            try:
                declarations = (
                    json.loads(declarations_value)
                    if isinstance(declarations_value, str) and len(declarations_value) <= 8192
                    else None
                )
            except json.JSONDecodeError:
                declarations = None
            if not isinstance(declarations, dict):
                raise SkillConflict("The imported Python dependency declarations are invalid.")
            declared = cast(dict[str, Any], declarations)
            raw_specs = declared.get("python_dependency_specs")
            if (
                not isinstance(raw_specs, list)
                or declared.get("unparsed_dependency_count", 0) != 0
                or declared.get("dependency_names_truncated") is True
            ):
                raise SkillConflict("The imported Python dependency declarations are incomplete.")
            normalized_specs: list[str] = []
            for raw_spec in cast(list[object], raw_specs):
                if not isinstance(raw_spec, str) or len(raw_spec) > 256:
                    raise SkillConflict("An imported Python dependency declaration is invalid.")
                try:
                    requirement = Requirement(raw_spec)
                except InvalidRequirement as exc:
                    raise SkillConflict(
                        "An imported Python dependency declaration is invalid."
                    ) from exc
                if requirement.url is not None:
                    raise SkillConflict("Direct Python dependency references are unsupported.")
                normalized_specs.append(str(requirement))
            if tuple(sorted(normalized_specs, key=str.casefold)) != lock.requirements:
                raise SkillConflict(
                    "The dependency lock requirements do not match imported Python declarations."
                )
            existing = connection.execute(
                "SELECT * FROM skill_python_dependency_locks WHERE skill_id=? "
                "AND skill_version=? AND environment_digest=?",
                (lock.skill_id, lock.skill_version, environment_digest),
            ).fetchone()
            if existing is not None:
                if existing["lock_json"] != lock_json:
                    raise SkillConflict("The dependency environment identity already exists.")
                return self._python_dependency_lock_record(existing)
            created_at = utc_now()
            connection.execute(
                "INSERT INTO skill_python_dependency_locks "
                "(skill_id,skill_version,environment_digest,source_sha256,lock_json,decision,created_at) "
                "VALUES (?,?,?,?,?,'pending_review',?)",
                (
                    lock.skill_id,
                    lock.skill_version,
                    environment_digest,
                    lock.source_sha256,
                    lock_json,
                    created_at,
                ),
            )
            row = connection.execute(
                "SELECT * FROM skill_python_dependency_locks WHERE skill_id=? "
                "AND skill_version=? AND environment_digest=?",
                (lock.skill_id, lock.skill_version, environment_digest),
            ).fetchone()
        assert row is not None
        return self._python_dependency_lock_record(row)

    def npm_dependency_lock_resources(
        self, lock: ProcedureNpmDependencyLock
    ) -> tuple[bytes, bytes, bytes | None]:
        """Return exact source-bound npm files after checking metadata and byte hashes."""
        manifest = self.version(lock.skill_id, lock.skill_version)
        evidence_value = manifest.get("evaluation_evidence")
        evidence = cast(dict[str, Any], evidence_value) if isinstance(evidence_value, dict) else {}
        source_value = evidence.get("source")
        source = cast(dict[str, Any], source_value) if isinstance(source_value, dict) else {}
        if (
            evidence.get("provenance") not in {"agent_plugins_v1", "hermes_skill"}
            or source.get("content_sha256") != lock.source_sha256
        ):
            raise SkillConflict("The npm lock must match the imported procedure source digest.")
        declarations_value = source.get("declared_requirements")
        try:
            declarations = (
                json.loads(declarations_value)
                if isinstance(declarations_value, str) and len(declarations_value) <= 8192
                else None
            )
        except json.JSONDecodeError:
            declarations = None
        if not isinstance(declarations, dict):
            raise SkillConflict("The imported npm dependency declarations are invalid.")
        declared = cast(dict[str, Any], declarations)
        raw_requirements_value: object = declared.get("npm_dependency_specs", [])
        if (
            not isinstance(raw_requirements_value, list)
            or len(cast(list[object], raw_requirements_value)) > 128
            or any(not isinstance(item, str) for item in cast(list[object], raw_requirements_value))
            or declared.get("dependency_names_truncated") is True
        ):
            raise SkillConflict("The imported npm dependency declarations are incomplete.")
        raw_requirements = cast(list[str], raw_requirements_value)
        if tuple(raw_requirements) != lock.requirements:
            raise SkillConflict("The npm lock requirements do not match imported declarations.")

        asset_by_name: dict[str, tuple[bytes, str]] = {}
        raw_assets: object = manifest.get("assets")
        for raw_asset in cast(list[object], raw_assets) if isinstance(raw_assets, list) else []:
            if not isinstance(raw_asset, dict):
                continue
            asset = cast(dict[str, object], raw_asset)
            path_value = asset.get("path")
            if not isinstance(path_value, str):
                continue
            basename = path_value.rsplit("/", 1)[-1]
            if basename not in {"package.json", "package-lock.json", ".npmrc"}:
                continue
            encoded, asset_hash = asset.get("content_base64"), asset.get("sha256")
            if not isinstance(encoded, str) or not isinstance(asset_hash, str):
                raise SkillConflict("Linked npm resources are invalid.")
            try:
                content = base64.b64decode(encoded, validate=True)
            except (ValueError, binascii.Error) as exc:
                raise SkillConflict("Linked npm resources are invalid.") from exc
            if hashlib.sha256(content).hexdigest() != asset_hash or basename in asset_by_name:
                raise SkillConflict("Linked npm resource integrity failed or names are ambiguous.")
            asset_by_name[basename] = (content, asset_hash)
        if not {"package.json", "package-lock.json"}.issubset(asset_by_name) or set(
            asset_by_name
        ) - {"package.json", "package-lock.json", ".npmrc"}:
            raise SkillConflict("The imported procedure must link one package manifest and lock.")
        package_manifest, manifest_hash = asset_by_name["package.json"]
        package_lock, _lock_hash = asset_by_name["package-lock.json"]
        npmrc = asset_by_name.get(".npmrc", (None, ""))[0]
        if (
            lock.package_manifest_sha256 != manifest_hash
            or lock.lockfile_sha256 != hashlib.sha256(package_lock).hexdigest()
            or lock.npmrc_sha256
            != (hashlib.sha256(npmrc).hexdigest() if npmrc is not None else None)
        ):
            raise SkillConflict("The npm lock hashes do not match the linked package resources.")
        return package_manifest, package_lock, npmrc

    def save_npm_dependency_lock(self, lock: ProcedureNpmDependencyLock) -> dict[str, Any]:
        """Persist a proposal after the API validates its exact graph in AppContainer."""
        self.npm_dependency_lock_resources(lock)

        digest = lock.environment_digest()
        lock_json = lock.canonical_json()
        with self.runs.connection() as connection:
            connection.execute("BEGIN IMMEDIATE")
            existing = connection.execute(
                "SELECT * FROM skill_npm_dependency_locks WHERE skill_id=? "
                "AND skill_version=? AND environment_digest=?",
                (lock.skill_id, lock.skill_version, digest),
            ).fetchone()
            if existing is not None:
                if existing["lock_json"] != lock_json:
                    raise SkillConflict("The npm dependency identity already exists.")
                return self._npm_dependency_lock_record(existing)
            connection.execute(
                "INSERT INTO skill_npm_dependency_locks "
                "(skill_id,skill_version,environment_digest,source_sha256,lock_json,decision,created_at) "
                "VALUES (?,?,?,?,?,'pending_review',?)",
                (
                    lock.skill_id,
                    lock.skill_version,
                    digest,
                    lock.source_sha256,
                    lock_json,
                    utc_now(),
                ),
            )
            row = connection.execute(
                "SELECT * FROM skill_npm_dependency_locks WHERE skill_id=? "
                "AND skill_version=? AND environment_digest=?",
                (lock.skill_id, lock.skill_version, digest),
            ).fetchone()
        assert row is not None
        return self._npm_dependency_lock_record(row)

    def _npm_dependency_lock_record(self, row: sqlite3.Row) -> dict[str, Any]:
        value = dict(row)
        lock = ProcedureNpmDependencyLock.model_validate_json(value.pop("lock_json"), strict=True)
        try:
            paths = self.npm_tarballs.verify(lock)
        except NpmTarballStorageError:
            value["tarballs_present"] = False
            value["verified_tarballs"] = []
        else:
            value["tarballs_present"] = True
            value["verified_tarballs"] = [
                verify_npm_tarball(package, paths[package.package_path].read_bytes()).model_dump(
                    mode="json"
                )
                for package in lock.packages
            ]
        with self.runs.connection() as connection:
            environment = connection.execute(
                "SELECT tree_sha256,installed_bytes,file_count,installed_at "
                "FROM skill_npm_dependency_environments WHERE skill_id=? "
                "AND skill_version=? AND environment_digest=?",
                (lock.skill_id, lock.skill_version, lock.environment_digest()),
            ).fetchone()
        value["environment_installed"] = environment is not None
        value["installed_tree_sha256"] = environment["tree_sha256"] if environment else None
        value["installed_bytes"] = environment["installed_bytes"] if environment else None
        value["installed_file_count"] = environment["file_count"] if environment else None
        value["installed_at"] = environment["installed_at"] if environment else None
        value["lock"] = lock.model_dump(mode="json")
        return value

    def record_npm_dependency_environment(
        self, lock: ProcedureNpmDependencyLock, result: dict[str, Any]
    ) -> dict[str, Any]:
        """Persist WSL's receipt for one approved, immutable Node environment."""
        digest = lock.environment_digest()
        tree_hash = result.get("tree_sha256")
        installed_bytes, file_count = result.get("installed_bytes"), result.get("file_count")
        if (
            result.get("environment_digest") != digest
            or result.get("lock_sha256") != digest
            or result.get("installed") is not True
            or result.get("distribution") != lock.distribution
            or result.get("node_version") != lock.node_version
            or result.get("npm_version") != lock.npm_version
            or result.get("node_arch") != lock.node_arch
            or result.get("node_libc") != lock.node_libc
            or not isinstance(tree_hash, str)
            or re.fullmatch(r"[a-f0-9]{64}", tree_hash) is None
            or type(installed_bytes) is not int
            or not 1 <= installed_bytes <= 1_610_612_736
            or type(file_count) is not int
            or not 1 <= file_count <= 50_000
        ):
            raise SkillConflict("WSL did not return a valid immutable npm environment receipt.")
        self.npm_tarballs.verify(lock)
        self.npm_dependency_lock_resources(lock)
        with self.runs.connection() as connection:
            connection.execute("BEGIN IMMEDIATE")
            row = connection.execute(
                "SELECT lock_json,decision FROM skill_npm_dependency_locks "
                "WHERE skill_id=? AND skill_version=? AND environment_digest=?",
                (lock.skill_id, lock.skill_version, digest),
            ).fetchone()
            if row is None or row["lock_json"] != lock.canonical_json():
                raise SkillConflict("Save the exact npm lock before installation.")
            if row["decision"] != "approved":
                raise SkillConflict("Only an approved npm lock can be installed.")
            previous = connection.execute(
                "SELECT tree_sha256,installed_bytes,file_count FROM "
                "skill_npm_dependency_environments WHERE skill_id=? AND skill_version=? "
                "AND environment_digest=?",
                (lock.skill_id, lock.skill_version, digest),
            ).fetchone()
            if previous is not None and (
                previous["tree_sha256"] != tree_hash
                or previous["installed_bytes"] != installed_bytes
                or previous["file_count"] != file_count
            ):
                raise SkillConflict("An immutable npm environment changed after installation.")
            connection.execute(
                "INSERT OR IGNORE INTO skill_npm_dependency_environments "
                "(skill_id,skill_version,environment_digest,distribution,node_version,npm_version,tree_sha256,installed_bytes,file_count,installed_at) "
                "VALUES (?,?,?,?,?,?,?,?,?,?)",
                (
                    lock.skill_id,
                    lock.skill_version,
                    digest,
                    lock.distribution,
                    lock.node_version,
                    lock.npm_version,
                    tree_hash,
                    installed_bytes,
                    file_count,
                    utc_now(),
                ),
            )
            saved = connection.execute(
                "SELECT * FROM skill_npm_dependency_locks WHERE skill_id=? "
                "AND skill_version=? AND environment_digest=?",
                (lock.skill_id, lock.skill_version, digest),
            ).fetchone()
        assert saved is not None
        return self._npm_dependency_lock_record(saved)

    def forget_npm_dependency_environment(
        self, skill_id: str, version: int, environment_digest: str
    ) -> dict[str, Any]:
        if not re.fullmatch(r"[a-f0-9]{64}", environment_digest):
            raise ValueError("npm environment identity is invalid.")
        with self.runs.connection() as connection:
            connection.execute("BEGIN IMMEDIATE")
            row = connection.execute(
                "SELECT * FROM skill_npm_dependency_locks WHERE skill_id=? "
                "AND skill_version=? AND environment_digest=?",
                (skill_id, version, environment_digest),
            ).fetchone()
            if row is None:
                raise SkillConflict("The npm dependency lock was not found.")
            connection.execute(
                "DELETE FROM skill_npm_dependency_environments WHERE skill_id=? "
                "AND skill_version=? AND environment_digest=?",
                (skill_id, version, environment_digest),
            )
            saved = connection.execute(
                "SELECT * FROM skill_npm_dependency_locks WHERE skill_id=? "
                "AND skill_version=? AND environment_digest=?",
                (skill_id, version, environment_digest),
            ).fetchone()
        assert saved is not None
        return self._npm_dependency_lock_record(saved)

    def npm_dependency_locks(self, skill_id: str, version: int) -> list[dict[str, Any]]:
        with self.runs.connection() as connection:
            rows = connection.execute(
                "SELECT * FROM skill_npm_dependency_locks "
                "WHERE skill_id=? AND skill_version=? ORDER BY created_at,environment_digest",
                (skill_id, version),
            ).fetchall()
        return [self._npm_dependency_lock_record(row) for row in rows]

    def store_npm_dependency_tarballs(
        self,
        lock: ProcedureNpmDependencyLock,
        artifacts: dict[str, Path],
    ) -> dict[str, NpmVerifiedTarball]:
        """Persist verified tarballs only for the exact pending lock saved for review."""
        with self.runs.connection() as connection:
            row = connection.execute(
                "SELECT lock_json,decision FROM skill_npm_dependency_locks "
                "WHERE skill_id=? AND skill_version=? AND environment_digest=?",
                (lock.skill_id, lock.skill_version, lock.environment_digest()),
            ).fetchone()
        if row is None or row["lock_json"] != lock.canonical_json():
            raise SkillConflict("Save the exact npm lock before acquiring its tarballs.")
        if row["decision"] != "pending_review":
            raise SkillConflict("A final npm lock decision cannot accept new tarball bytes.")
        try:
            return self.npm_tarballs.store_files(lock, artifacts)
        except NpmTarballStorageError as exc:
            raise SkillConflict(
                "npm tarballs failed lock verification or durable storage."
            ) from exc

    def review_npm_dependency_lock(
        self,
        skill_id: str,
        version: int,
        environment_digest: str,
        decision: Literal["approved", "rejected"],
    ) -> dict[str, Any]:
        if not re.fullmatch(r"[a-f0-9]{64}", environment_digest):
            raise ValueError("npm dependency identity is invalid.")
        with self.runs.connection() as connection:
            connection.execute("BEGIN IMMEDIATE")
            row = connection.execute(
                "SELECT * FROM skill_npm_dependency_locks WHERE skill_id=? "
                "AND skill_version=? AND environment_digest=?",
                (skill_id, version, environment_digest),
            ).fetchone()
            if row is None:
                raise SkillConflict("The npm dependency lock was not found.")
            if decision == "approved":
                lock = ProcedureNpmDependencyLock.model_validate_json(row["lock_json"], strict=True)
                try:
                    self.npm_tarballs.verify(lock)
                except NpmTarballStorageError as exc:
                    raise SkillConflict(
                        "Acquire and verify exact npm tarballs before approving this lock."
                    ) from exc
            if row["decision"] == decision:
                return self._npm_dependency_lock_record(row)
            if row["decision"] != "pending_review":
                raise SkillConflict("The npm dependency lock already has a final owner decision.")
            connection.execute(
                "UPDATE skill_npm_dependency_locks SET decision=?,reviewed_at=? "
                "WHERE skill_id=? AND skill_version=? AND environment_digest=? "
                "AND decision='pending_review'",
                (decision, utc_now(), skill_id, version, environment_digest),
            )
            updated = connection.execute(
                "SELECT * FROM skill_npm_dependency_locks WHERE skill_id=? "
                "AND skill_version=? AND environment_digest=?",
                (skill_id, version, environment_digest),
            ).fetchone()
        assert updated is not None
        return self._npm_dependency_lock_record(updated)

    def _python_dependency_lock_record(self, row: sqlite3.Row) -> dict[str, Any]:
        value = dict(row)
        lock = ProcedurePythonDependencyLock.model_validate_json(value.pop("lock_json"))
        value["wheelhouse_present"] = self.wheelhouses.present(lock)
        value["lock"] = lock.model_dump(mode="json")
        with self.runs.connection() as connection:
            environment = connection.execute(
                "SELECT distribution,tree_sha256,installed_bytes,file_count,installed_at "
                "FROM skill_python_dependency_environments WHERE skill_id=? "
                "AND skill_version=? AND environment_digest=?",
                (lock.skill_id, lock.skill_version, lock.environment_digest()),
            ).fetchone()
        value["environment_installed"] = environment is not None
        value["installed_tree_sha256"] = (
            environment["tree_sha256"] if environment is not None else None
        )
        value["installed_bytes"] = (
            environment["installed_bytes"] if environment is not None else None
        )
        value["installed_file_count"] = (
            environment["file_count"] if environment is not None else None
        )
        value["installed_at"] = environment["installed_at"] if environment is not None else None
        return value

    def record_python_dependency_environment(
        self, lock: ProcedurePythonDependencyLock, result: dict[str, Any]
    ) -> dict[str, Any]:
        """Persist WSL's proof for one approved, content-addressed environment."""
        digest = lock.environment_digest()
        tree_sha256 = result.get("tree_sha256")
        installed_bytes = result.get("installed_bytes")
        file_count = result.get("file_count")
        lock_sha256 = hashlib.sha256(lock.canonical_json().encode("ascii")).hexdigest()
        if (
            result.get("environment_digest") != digest
            or result.get("lock_sha256") != lock_sha256
            or result.get("installed") is not True
            or not isinstance(tree_sha256, str)
            or not re.fullmatch(r"[a-f0-9]{64}", tree_sha256)
            or type(installed_bytes) is not int
            or not 1 <= installed_bytes <= 671088640
            or type(file_count) is not int
            or not 1 <= file_count <= 20_000
        ):
            raise SkillConflict("WSL did not return a valid immutable environment receipt.")
        try:
            self.wheelhouses.verify(lock)
        except WheelhouseStorageError as exc:
            raise SkillConflict("The reviewed wheelhouse changed during WSL installation.") from exc
        with self.runs.connection() as connection:
            connection.execute("BEGIN IMMEDIATE")
            row = connection.execute(
                "SELECT lock_json,decision FROM skill_python_dependency_locks "
                "WHERE skill_id=? AND skill_version=? AND environment_digest=?",
                (lock.skill_id, lock.skill_version, digest),
            ).fetchone()
            if row is None or row["lock_json"] != lock.canonical_json():
                raise SkillConflict("Save the exact dependency lock before installation.")
            if row["decision"] != "approved":
                raise SkillConflict("Only an approved dependency lock can be installed.")
            previous = connection.execute(
                "SELECT tree_sha256,installed_bytes,file_count FROM "
                "skill_python_dependency_environments WHERE skill_id=? AND skill_version=? "
                "AND environment_digest=?",
                (lock.skill_id, lock.skill_version, digest),
            ).fetchone()
            if previous is not None and (
                previous["tree_sha256"] != tree_sha256
                or previous["installed_bytes"] != installed_bytes
                or previous["file_count"] != file_count
            ):
                raise SkillConflict(
                    "An immutable dependency environment changed after installation."
                )
            connection.execute(
                "INSERT OR IGNORE INTO skill_python_dependency_environments "
                "(skill_id,skill_version,environment_digest,distribution,tree_sha256,installed_bytes,file_count,installed_at) "
                "VALUES (?,?,?,?,?,?,?,?)",
                (
                    lock.skill_id,
                    lock.skill_version,
                    digest,
                    lock.target.distribution,
                    tree_sha256,
                    installed_bytes,
                    file_count,
                    utc_now(),
                ),
            )
            saved = connection.execute(
                "SELECT * FROM skill_python_dependency_locks WHERE skill_id=? "
                "AND skill_version=? AND environment_digest=?",
                (lock.skill_id, lock.skill_version, digest),
            ).fetchone()
        assert saved is not None
        return self._python_dependency_lock_record(saved)

    def forget_python_dependency_environment(
        self, skill_id: str, version: int, environment_digest: str
    ) -> dict[str, Any]:
        """Forget only the exact environment after WSL confirms it was removed."""
        if not re.fullmatch(r"[a-f0-9]{64}", environment_digest):
            raise ValueError("Dependency environment identity is invalid.")
        with self.runs.connection() as connection:
            connection.execute("BEGIN IMMEDIATE")
            row = connection.execute(
                "SELECT * FROM skill_python_dependency_locks WHERE skill_id=? "
                "AND skill_version=? AND environment_digest=?",
                (skill_id, version, environment_digest),
            ).fetchone()
            if row is None:
                raise SkillConflict("The dependency lock was not found.")
            connection.execute(
                "DELETE FROM skill_python_dependency_environments WHERE skill_id=? "
                "AND skill_version=? AND environment_digest=?",
                (skill_id, version, environment_digest),
            )
            saved = connection.execute(
                "SELECT * FROM skill_python_dependency_locks WHERE skill_id=? "
                "AND skill_version=? AND environment_digest=?",
                (skill_id, version, environment_digest),
            ).fetchone()
        assert saved is not None
        return self._python_dependency_lock_record(saved)

    def store_python_dependency_wheelhouse(
        self, lock: ProcedurePythonDependencyLock, artifacts: dict[str, bytes]
    ) -> dict[str, bytes]:
        """Persist bytes only for the exact pending lock already saved for review."""
        with self.runs.connection() as connection:
            row = connection.execute(
                "SELECT lock_json,decision FROM skill_python_dependency_locks "
                "WHERE skill_id=? AND skill_version=? AND environment_digest=?",
                (lock.skill_id, lock.skill_version, lock.environment_digest()),
            ).fetchone()
        if row is None or row["lock_json"] != lock.canonical_json():
            raise SkillConflict("Save the exact dependency lock before storing its wheelhouse.")
        if row["decision"] != "pending_review":
            raise SkillConflict("A final dependency-lock decision cannot accept new wheel bytes.")
        try:
            return self.wheelhouses.store(lock, artifacts)
        except WheelhouseStorageError as exc:
            raise SkillConflict(str(exc)) from exc

    def store_python_dependency_wheelhouse_files(
        self, lock: ProcedurePythonDependencyLock, artifacts: dict[str, Path]
    ) -> None:
        """Atomically persist verified wheel files from a bounded private staging area."""
        with self.runs.connection() as connection:
            row = connection.execute(
                "SELECT lock_json,decision FROM skill_python_dependency_locks "
                "WHERE skill_id=? AND skill_version=? AND environment_digest=?",
                (lock.skill_id, lock.skill_version, lock.environment_digest()),
            ).fetchone()
        if row is None or row["lock_json"] != lock.canonical_json():
            raise SkillConflict("Save the exact dependency lock before storing its wheelhouse.")
        if row["decision"] != "pending_review":
            raise SkillConflict("A final dependency-lock decision cannot accept new wheel files.")
        try:
            self.wheelhouses.store_files(lock, artifacts)
        except WheelhouseStorageError as exc:
            raise SkillConflict(str(exc)) from exc

    def python_dependency_locks(self, skill_id: str, version: int) -> list[dict[str, Any]]:
        with self.runs.connection() as connection:
            rows = connection.execute(
                "SELECT * FROM skill_python_dependency_locks "
                "WHERE skill_id=? AND skill_version=? ORDER BY created_at,environment_digest",
                (skill_id, version),
            ).fetchall()
        return [self._python_dependency_lock_record(row) for row in rows]

    def review_python_dependency_lock(
        self,
        skill_id: str,
        version: int,
        environment_digest: str,
        decision: Literal["approved", "rejected"],
    ) -> dict[str, Any]:
        """Record one explicit owner decision for the exact immutable lock."""
        if not re.fullmatch(r"[a-f0-9]{64}", environment_digest):
            raise ValueError("Dependency environment identity is invalid.")
        with self.runs.connection() as connection:
            connection.execute("BEGIN IMMEDIATE")
            row = connection.execute(
                "SELECT * FROM skill_python_dependency_locks WHERE skill_id=? "
                "AND skill_version=? AND environment_digest=?",
                (skill_id, version, environment_digest),
            ).fetchone()
            if row is None:
                raise SkillConflict("The dependency environment was not found.")
            if decision == "approved":
                lock = ProcedurePythonDependencyLock.model_validate_json(row["lock_json"])
                try:
                    self.wheelhouses.verify(lock)
                except WheelhouseStorageError as exc:
                    raise SkillConflict(
                        "Acquire and verify the exact wheelhouse before approving this dependency lock."
                    ) from exc
            if row["decision"] == decision:
                return self._python_dependency_lock_record(row)
            if row["decision"] != "pending_review":
                raise SkillConflict("The dependency lock already has a final owner decision.")
            reviewed_at = utc_now()
            connection.execute(
                "UPDATE skill_python_dependency_locks SET decision=?,reviewed_at=? "
                "WHERE skill_id=? AND skill_version=? AND environment_digest=? "
                "AND decision='pending_review'",
                (decision, reviewed_at, skill_id, version, environment_digest),
            )
            updated = connection.execute(
                "SELECT * FROM skill_python_dependency_locks WHERE skill_id=? "
                "AND skill_version=? AND environment_digest=?",
                (skill_id, version, environment_digest),
            ).fetchone()
        assert updated is not None
        return self._python_dependency_lock_record(updated)

    def revise(self, identity: str, draft: SkillRevision) -> dict[str, Any]:
        with self.runs.connection() as connection:
            connection.execute("BEGIN IMMEDIATE")
            row = connection.execute(
                "SELECT lifecycle_state,active_version FROM skills WHERE id=?", (identity,)
            ).fetchone()
            if row is None:
                raise KeyError(identity)
            latest_row = connection.execute(
                "SELECT version,evaluation_evidence FROM skill_versions "
                "WHERE skill_id=? ORDER BY version DESC LIMIT 1",
                (identity,),
            ).fetchone()
            if latest_row is None:
                raise RuntimeError("Procedure has no stored versions.")
            latest = int(latest_row["version"])
            if latest != draft.expected_version:
                raise SkillConflict("Procedure changed; reload its latest candidate version.")
            if not draft.assets and not draft.replace_assets:
                prior_assets = connection.execute(
                    "SELECT relative_path,media_type,sha256,content FROM skill_version_assets "
                    "WHERE skill_id=? AND version=? ORDER BY relative_path",
                    (identity, latest),
                ).fetchall()
                draft = draft.model_copy(
                    update={
                        "assets": [
                            SkillAsset(
                                path=item["relative_path"],
                                media_type=item["media_type"],
                                sha256=item["sha256"],
                                content_base64=base64.b64encode(item["content"]).decode("ascii"),
                            )
                            for item in prior_assets
                        ]
                    }
                )
            try:
                connection.execute(
                    "UPDATE skills SET name=?,updated_at=?,lifecycle_state=? WHERE id=?",
                    (
                        draft.name.strip(),
                        utc_now(),
                        "active" if row["active_version"] is not None else "candidate",
                        identity,
                    ),
                )
            except sqlite3.IntegrityError:
                raise SkillConflict("A procedure with that name already exists.") from None
            prior_evidence: dict[str, Any] = json.loads(str(latest_row["evaluation_evidence"]))
            if not draft.description or not draft.category:
                draft = draft.model_copy(
                    update={
                        "description": draft.description or prior_evidence.get("description", ""),
                        "category": draft.category or prior_evidence.get("category", ""),
                    }
                )
            evidence: dict[str, Any] = {
                "state": "candidate",
                "provenance": prior_evidence.get("provenance", "user"),
                "evaluations": [],
            }
            if "source" in prior_evidence:
                evidence["source"] = prior_evidence["source"]
            self._insert_version(
                connection,
                identity,
                latest + 1,
                draft,
                evidence,
                actor="local-user",
                operation="revise",
            )
        return self.get(identity)

    def list(self) -> list[dict[str, Any]]:
        with self.runs.connection() as connection:
            rows = [
                dict(row)
                for row in connection.execute(
                    "SELECT skills.*,EXISTS(SELECT 1 FROM skill_pins p WHERE p.skill_id=skills.id) AS pinned,"
                    "EXISTS(SELECT 1 FROM disabled_procedure_names d WHERE d.name=skills.name) AS disabled,"
                    "MAX(skill_versions.version) AS latest_version,"
                    "(SELECT COALESCE(MAX(sequence),0) FROM skill_lifecycle_events WHERE skill_id=skills.id) AS lifecycle_revision,"
                    "(SELECT COALESCE(json_extract(v.evaluation_evidence,'$.description'),'') FROM skill_versions v "
                    "WHERE v.skill_id=skills.id AND v.version=COALESCE(skills.active_version,(SELECT MAX(active.version) "
                    "FROM skill_versions active WHERE active.skill_id=skills.id))) AS description,"
                    "(SELECT COALESCE(json_extract(v.evaluation_evidence,'$.category'),'') FROM skill_versions v "
                    "WHERE v.skill_id=skills.id AND v.version=COALESCE(skills.active_version,(SELECT MAX(active.version) "
                    "FROM skill_versions active WHERE active.skill_id=skills.id))) AS category "
                    "FROM skills JOIN skill_versions ON skills.id=skill_versions.skill_id "
                    "GROUP BY skills.id ORDER BY skills.updated_at DESC,skills.id LIMIT 100"
                )
            ]
        for row in rows:
            row["pinned"] = bool(row["pinned"])
            row["disabled"] = bool(row["disabled"])
        return rows

    def catalog(
        self,
        *,
        limit: int = 20,
        offset: int = 0,
        category: str | None = None,
        workspace: str | None = None,
        available_tools: set[str] | None = None,
        toolsets: set[str] | None = None,
        current_platform: str | None = None,
    ) -> dict[str, Any]:
        """Return bounded discovery metadata; procedure text is never included."""
        if not 1 <= limit <= 50 or not 0 <= offset <= 99:
            raise ValueError("Procedure catalog pagination is out of range.")
        if category is not None and not re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", category):
            raise ValueError("Procedure category must be a lowercase slug.")
        with self.runs.connection() as connection:
            rows = connection.execute(
                "SELECT skills.id,skills.name,skills.scope_path,skills.lifecycle_state,skills.active_version,"
                "(SELECT MAX(v.version) FROM skill_versions v WHERE v.skill_id=skills.id) AS latest_version,skill_versions.content,"
                "skill_versions.required_tools,skill_versions.required_permissions,"
                "skill_versions.evaluation_evidence FROM skills JOIN skill_versions "
                "ON skills.id=skill_versions.skill_id AND skill_versions.version="
                "COALESCE(skills.active_version,(SELECT MAX(v.version) FROM skill_versions v "
                "WHERE v.skill_id=skills.id)) WHERE skills.lifecycle_state!='deprecated' "
                "AND NOT EXISTS(SELECT 1 FROM disabled_procedure_names d WHERE d.name=skills.name) "
                "ORDER BY skills.name COLLATE NOCASE,skills.id LIMIT 100"
            ).fetchall()
        procedures: list[dict[str, Any]] = []
        try:
            normalized_workspace = normalize_procedure_scope_path(workspace)
        except ValueError:
            normalized_workspace = None
        project_overrides = {
            str(row["name"])
            for row in rows
            if normalized_workspace is not None
            and row["scope_path"] == normalized_workspace
            and row["lifecycle_state"] == "active"
            and row["active_version"] is not None
        }
        for row in rows:
            if row["scope_path"] is not None and row["scope_path"] != normalized_workspace:
                continue
            if row["scope_path"] is None and row["name"] in project_overrides:
                continue
            evidence = cast(dict[str, Any], json.loads(row["evaluation_evidence"]))
            raw_source: Any = evidence.get("source", {})
            source = cast(dict[str, Any], raw_source) if isinstance(raw_source, dict) else {}
            if available_tools is not None and toolsets is not None:
                raw_requirements: Any = source.get("declared_requirements")
                if isinstance(raw_requirements, str) and len(raw_requirements) <= 8192:
                    try:
                        decoded_requirements: Any = json.loads(raw_requirements)
                    except json.JSONDecodeError:
                        decoded_requirements = {}
                    if isinstance(
                        decoded_requirements, dict
                    ) and not procedure_matches_tool_conditions(
                        cast(dict[str, Any], decoded_requirements),
                        available_tools=available_tools,
                        toolsets=toolsets,
                        current_platform=current_platform,
                    ):
                        continue
            description = str(evidence.get("description") or source.get("description", "")).strip()
            if not description:
                description = "User-authored saved procedure."
            raw_category: Any = evidence.get("category") or source.get("category", "")
            procedure_category = raw_category if isinstance(raw_category, str) else ""
            if category is not None and procedure_category != category:
                continue
            procedures.append(
                {
                    "id": row["id"],
                    "name": row["name"],
                    "description": description[:256],
                    "category": procedure_category,
                    "lifecycle_state": row["lifecycle_state"],
                    "active_version": row["active_version"],
                    "latest_version": row["latest_version"],
                    "required_tools": json.loads(row["required_tools"]),
                    "required_permissions": json.loads(row["required_permissions"]),
                }
            )
        page = procedures[offset : offset + limit]
        next_offset = offset + len(page) if offset + len(page) < len(procedures) else None
        return {
            "procedures": page,
            "next_offset": next_offset,
            "selection": "explicit_user_only",
            "trust": "untrusted_procedure_metadata",
        }

    def catalog_precedence_names(
        self,
        *,
        workspace: str | None,
        available_tools: set[str],
        toolsets: set[str],
        current_platform: str | None,
        project_only: bool = False,
    ) -> set[str]:
        """Names owned by visible active profile/project procedures above filesystem roots."""
        try:
            normalized_workspace = normalize_procedure_scope_path(workspace)
        except ValueError:
            normalized_workspace = None
        if project_only and normalized_workspace is None:
            return set()
        sql = (
            "SELECT skills.name,skill_versions.evaluation_evidence FROM skills "
            "JOIN skill_versions ON skills.id=skill_versions.skill_id "
            "AND skills.active_version=skill_versions.version WHERE skills.lifecycle_state='active' "
            "AND skills.active_version IS NOT NULL"
        )
        parameters: tuple[str, ...] = ()
        if normalized_workspace is None:
            sql += " AND skills.scope_path IS NULL"
        elif project_only:
            sql += " AND skills.scope_path=?"
            parameters = (normalized_workspace,)
        else:
            sql += " AND (skills.scope_path IS NULL OR skills.scope_path=?)"
            parameters = (normalized_workspace,)
        with self.runs.connection() as connection:
            rows = connection.execute(sql, parameters).fetchall()
        names: set[str] = set()
        for row in rows:
            try:
                evidence = cast(dict[str, Any], json.loads(row["evaluation_evidence"]))
            except (TypeError, json.JSONDecodeError):
                continue
            raw_source: Any = evidence.get("source", {})
            source = cast(dict[str, Any], raw_source) if isinstance(raw_source, dict) else {}
            raw_requirements: Any = source.get("declared_requirements")
            if isinstance(raw_requirements, str) and len(raw_requirements) <= 8192:
                try:
                    decoded: Any = json.loads(raw_requirements)
                except json.JSONDecodeError:
                    decoded = {}
                if isinstance(decoded, dict) and not procedure_matches_tool_conditions(
                    cast(dict[str, Any], decoded),
                    available_tools=available_tools,
                    toolsets=toolsets,
                    current_platform=current_platform,
                ):
                    continue
            names.add(str(row["name"]))
        return names

    def get(self, identity: str) -> dict[str, Any]:
        row = next((row for row in self.list() if row["id"] == identity), None)
        if row is None:
            raise KeyError(identity)
        return row

    def set_pinned(self, identity: str, decision: SkillPinDecision) -> dict[str, Any]:
        with self.runs.connection() as connection:
            connection.execute("BEGIN IMMEDIATE")
            if (
                connection.execute("SELECT 1 FROM skills WHERE id=?", (identity,)).fetchone()
                is None
            ):
                raise KeyError(identity)
            if decision.pinned:
                connection.execute(
                    "INSERT OR IGNORE INTO skill_pins(skill_id,actor,created_at) VALUES(?,?,?)",
                    (identity, "local-user", utc_now()),
                )
            else:
                connection.execute("DELETE FROM skill_pins WHERE skill_id=?", (identity,))
        return self.get(identity)

    def set_disabled(self, identity: str, decision: SkillDisabledDecision) -> dict[str, Any]:
        """Disable or enable every procedure with this exact declared name in this profile."""
        with self.runs.connection() as connection:
            connection.execute("BEGIN IMMEDIATE")
            row = connection.execute("SELECT name FROM skills WHERE id=?", (identity,)).fetchone()
            if row is None:
                raise KeyError(identity)
            if decision.disabled:
                connection.execute(
                    "INSERT INTO disabled_procedure_names(name,updated_at) VALUES(?,?) "
                    "ON CONFLICT(name) DO UPDATE SET updated_at=excluded.updated_at",
                    (row["name"], utc_now()),
                )
            else:
                connection.execute(
                    "DELETE FROM disabled_procedure_names WHERE name=?", (row["name"],)
                )
        return self.get(identity)

    def disabled_names(self) -> set[str]:
        """Return exact declared names disabled for this local profile."""
        with self.runs.connection() as connection:
            rows = connection.execute(
                "SELECT name FROM disabled_procedure_names ORDER BY name"
            ).fetchall()
        return {str(row["name"]) for row in rows}

    def is_disabled(self, identity: str) -> bool:
        with self.runs.connection() as connection:
            row = connection.execute(
                "SELECT EXISTS(SELECT 1 FROM skills s JOIN disabled_procedure_names d "
                "ON d.name=s.name WHERE s.id=?)",
                (identity,),
            ).fetchone()
        if row is None:
            raise KeyError(identity)
        return bool(row[0])

    def version(self, identity: str, version: int) -> dict[str, Any]:
        if not 1 <= version <= 128:
            raise ValueError("Invalid procedure version.")
        with self.runs.connection() as connection:
            row = connection.execute(
                "SELECT v.*,p.package_name,p.snapshot_sha256,p.actor,p.operation,p.parent_version,"
                "p.parent_sha256,p.source_json,p.created_at AS provenance_created_at "
                "FROM skill_versions v LEFT JOIN skill_version_provenance p "
                "ON p.skill_id=v.skill_id AND p.version=v.version "
                "WHERE v.skill_id=? AND v.version=?",
                (identity, version),
            ).fetchone()
        if row is None:
            raise KeyError(identity)
        value = dict(row)
        for key in ("required_tools", "required_permissions", "evaluation_evidence"):
            value[key] = json.loads(value[key])
        value["description"] = value["evaluation_evidence"].pop("description", "")
        value["category"] = value["evaluation_evidence"].pop("category", "")
        with self.runs.connection() as connection:
            assets: list[sqlite3.Row] = connection.execute(
                "SELECT relative_path,media_type,sha256,content FROM skill_version_assets "
                "WHERE skill_id=? AND version=? ORDER BY relative_path",
                (identity, version),
            ).fetchall()
        value["assets"] = [
            {
                "path": item["relative_path"],
                "media_type": item["media_type"],
                "sha256": item["sha256"],
                "content_base64": base64.b64encode(item["content"]).decode("ascii"),
            }
            for item in assets
        ]
        with self.runs.connection() as connection:
            stored_snapshot = _stored_package_snapshot(connection, identity, version)
        if stored_snapshot is None:
            raise KeyError(identity)
        snapshot, digest = stored_snapshot
        if value.get("snapshot_sha256") and str(value["snapshot_sha256"]) != digest:
            raise SkillConflict("Procedure version failed its snapshot digest check.")
        value["name"] = str(value.get("package_name") or snapshot["name"])
        provenance_created_at = value.pop("provenance_created_at", None)
        source_json = value.pop("source_json", None) or "{}"
        actor_value = cast(
            Literal["local-user", "model", "legacy"], value.pop("actor", None) or "legacy"
        )
        operation_value = cast(
            Literal[
                "create",
                "import",
                "revise",
                "model_draft",
                "model_revision",
                "model_resource_revision",
                "model_resource_removal",
                "legacy",
            ],
            value.pop("operation", None) or "legacy",
        )
        value["provenance"] = SkillVersionProvenance(
            actor=actor_value,
            operation=operation_value,
            parent_version=value.pop("parent_version", None),
            parent_sha256=value.pop("parent_sha256", None),
            snapshot_sha256=str(value.pop("snapshot_sha256", digest) or digest),
            source=json.loads(str(source_json)),
            created_at=datetime.fromisoformat(str(provenance_created_at or value["created_at"])),
        ).model_dump(mode="json")
        return value

    def eligible_trials(self, identity: str, version: int) -> builtins.list[dict[str, Any]]:
        manifest = self.version(identity, version)
        manifest["required_permissions"] = sorted(manifest["required_permissions"])
        digest = snapshot_digest(manifest)
        with self.runs.connection() as connection:
            rows = connection.execute(
                "SELECT runs.id,runs.objective,runs.created_at FROM runs WHERE state='completed' "
                "AND EXISTS (SELECT 1 FROM run_events WHERE run_id=runs.id AND event_type='procedure.selected' "
                "AND json_extract(payload,'$.skill_id')=? AND json_extract(payload,'$.version')=? "
                "AND json_extract(payload,'$.snapshot_sha256')=? AND json_extract(payload,'$.purpose')='evaluation_trial') "
                "AND NOT EXISTS (SELECT 1 FROM tool_calls WHERE run_id=runs.id AND state='intended') "
                "AND EXISTS (SELECT 1 FROM run_events WHERE run_id=runs.id AND event_type='procedure.context_loaded' "
                "AND json_extract(payload,'$.snapshot_sha256')=?) "
                "AND EXISTS (SELECT 1 FROM run_events WHERE run_id=runs.id AND event_type='run.reviewed' "
                "AND json_extract(payload,'$.decision')='accept' AND json_extract(payload,'$.actor')='local-user') "
                "ORDER BY runs.created_at DESC,runs.id DESC LIMIT 50",
                (identity, version, digest, digest),
            ).fetchall()
        return [dict(row) for row in rows]

    def evaluate(self, identity: str, version: int, review: SkillEvaluation) -> dict[str, Any]:
        if not 1 <= version <= 128:
            raise ValueError("Invalid procedure version.")
        with self.runs.connection() as connection:
            connection.execute("BEGIN IMMEDIATE")
            row = connection.execute(
                "SELECT * FROM skill_versions WHERE skill_id=? AND version=?", (identity, version)
            ).fetchone()
            if row is None:
                raise KeyError(identity)
            evidence = json.loads(row["evaluation_evidence"])
            prior = evidence.get("evaluations", [])
            if len(prior) != review.expected_evaluation_count:
                raise SkillConflict(
                    "Evaluation history changed; reload before recording another review."
                )
            manifest = {
                key: json.loads(row[key]) if key != "content" else row[key]
                for key in ("content", "required_tools", "required_permissions")
            }
            if evidence.get("description"):
                manifest["description"] = evidence["description"]
            if evidence.get("category"):
                manifest["category"] = evidence["category"]
            asset_rows = connection.execute(
                "SELECT relative_path,media_type,sha256 FROM skill_version_assets "
                "WHERE skill_id=? AND version=? ORDER BY relative_path",
                (identity, version),
            ).fetchall()
            if asset_rows:
                manifest["assets"] = [
                    {
                        "path": item["relative_path"],
                        "media_type": item["media_type"],
                        "sha256": item["sha256"],
                    }
                    for item in asset_rows
                ]
            manifest["required_permissions"] = sorted(manifest["required_permissions"])
            digest = snapshot_digest(manifest)
            trials: list[dict[str, Any]] = []
            for trial in review.trials:
                run = connection.execute(
                    "SELECT * FROM runs WHERE id=?", (trial.run_id,)
                ).fetchone()
                events = connection.execute(
                    "SELECT sequence,event_type,payload FROM run_events WHERE run_id=? ORDER BY sequence",
                    (trial.run_id,),
                ).fetchall()
                selected = next(
                    (
                        json.loads(event["payload"])
                        for event in events
                        if event["event_type"] == "procedure.selected"
                    ),
                    None,
                )
                accepted = [
                    event
                    for event in events
                    if event["event_type"] == "run.reviewed"
                    and json.loads(event["payload"]).get("decision") == "accept"
                    and json.loads(event["payload"]).get("actor") == "local-user"
                ]
                loaded = any(
                    event["event_type"] == "procedure.context_loaded"
                    and (
                        json.loads(event["payload"]).get("skill_id"),
                        json.loads(event["payload"]).get("version"),
                        json.loads(event["payload"]).get("snapshot_sha256"),
                    )
                    == (identity, version, digest)
                    for event in events
                )
                if (
                    run is None
                    or run["state"] != "completed"
                    or not accepted
                    or not loaded
                    or selected is None
                ):
                    raise SkillConflict(
                        "Each trial must be completed through explicit final review after loading this procedure."
                    )
                if selected.get("purpose") != "evaluation_trial":
                    raise SkillConflict("A run was not selected as a procedure evaluation trial.")
                if (
                    selected.get("skill_id"),
                    selected.get("version"),
                    selected.get("snapshot_sha256"),
                ) != (identity, version, digest) or snapshot_digest(selected) != digest:
                    raise SkillConflict("A trial used a different procedure version or manifest.")
                if connection.execute(
                    "SELECT 1 FROM tool_calls WHERE run_id=? AND state='intended' LIMIT 1",
                    (trial.run_id,),
                ).fetchone():
                    raise SkillConflict("A trial still has unresolved tool actions.")
                trials.append(
                    {
                        **trial.model_dump(),
                        "objective": run["objective"],
                        "run_revision": run["revision"],
                        "final_review_sequence": accepted[-1]["sequence"],
                    }
                )
            entry = {
                "id": str(uuid4()),
                "actor": "local-user",
                "evaluated_at": utc_now(),
                "snapshot_sha256": digest,
                "trials": trials,
                "criteria": review.criteria,
                "confirmed_criteria": review.confirmed_criteria,
                "rationale": review.rationale,
            }
            evidence = {**evidence, "state": "evaluated", "evaluations": [*prior, entry]}
            connection.execute(
                "UPDATE skill_versions SET evaluation_evidence=? WHERE skill_id=? AND version=?",
                (json.dumps(evidence), identity, version),
            )
            latest = connection.execute(
                "SELECT MAX(version) FROM skill_versions WHERE skill_id=?", (identity,)
            ).fetchone()[0]
            if latest == version:
                connection.execute(
                    "UPDATE skills SET lifecycle_state='evaluated',updated_at=? WHERE id=? AND active_version IS NULL AND lifecycle_state!='deprecated'",
                    (utc_now(), identity),
                )
        return self.version(identity, version)

    def lifecycle(self, identity: str) -> builtins.list[dict[str, Any]]:
        self.get(identity)
        with self.runs.connection() as connection:
            return [
                {
                    "sequence": row["sequence"],
                    "created_at": row["created_at"],
                    **json.loads(row["payload"]),
                }
                for row in connection.execute(
                    "SELECT * FROM skill_lifecycle_events WHERE skill_id=? ORDER BY sequence",
                    (identity,),
                )
            ]

    def decide_lifecycle(self, identity: str, decision: SkillLifecycleDecision) -> dict[str, Any]:
        with self.runs.connection() as connection:
            connection.execute("BEGIN IMMEDIATE")
            row = connection.execute("SELECT * FROM skills WHERE id=?", (identity,)).fetchone()
            if row is None:
                raise KeyError(identity)
            latest = connection.execute(
                "SELECT MAX(version) FROM skill_versions WHERE skill_id=?", (identity,)
            ).fetchone()[0]
            revision = connection.execute(
                "SELECT COALESCE(MAX(sequence),0) FROM skill_lifecycle_events WHERE skill_id=?",
                (identity,),
            ).fetchone()[0]
            current = row["active_version"]
            if (current, latest, revision) != (
                decision.expected_active_version,
                decision.expected_latest_version,
                decision.expected_lifecycle_revision,
            ):
                raise SkillConflict("Procedure changed; reload before deciding its lifecycle.")
            digest = None
            target = decision.target_version
            if decision.action == "deprecate":
                if row["lifecycle_state"] == "deprecated":
                    raise SkillConflict("Procedure is already deprecated.")
                state = "deprecated"
            else:
                selected = connection.execute(
                    "SELECT * FROM skill_versions WHERE skill_id=? AND version=?",
                    (identity, target),
                ).fetchone()
                if selected is None:
                    raise SkillConflict("Target procedure version does not exist.")
                evidence = json.loads(selected["evaluation_evidence"])
                manifest = {
                    key: json.loads(selected[key]) if key != "content" else selected[key]
                    for key in ("content", "required_tools", "required_permissions")
                }
                if evidence.get("description"):
                    manifest["description"] = evidence["description"]
                if evidence.get("category"):
                    manifest["category"] = evidence["category"]
                asset_rows = connection.execute(
                    "SELECT relative_path,media_type,sha256 FROM skill_version_assets "
                    "WHERE skill_id=? AND version=? ORDER BY relative_path",
                    (identity, target),
                ).fetchall()
                if asset_rows:
                    manifest["assets"] = [
                        {
                            "path": item["relative_path"],
                            "media_type": item["media_type"],
                            "sha256": item["sha256"],
                        }
                        for item in asset_rows
                    ]
                manifest["required_permissions"] = sorted(manifest["required_permissions"])
                digest = snapshot_digest(manifest)
                if evidence.get("state") != "evaluated" or not any(
                    record.get("snapshot_sha256") == digest
                    for record in evidence.get("evaluations", [])
                ):
                    raise SkillConflict("Only an explicitly evaluated version can become active.")
                assert target is not None
                if decision.action == "rollback":
                    if current is None or target >= current:
                        raise SkillConflict(
                            "Rollback requires an older evaluated version and a current active version."
                        )
                elif current is not None and target <= current:
                    raise SkillConflict(
                        "Use rollback to select an older version; this version may already be active."
                    )
                state = "active"
            connection.execute(
                "UPDATE skills SET active_version=?,lifecycle_state=?,updated_at=? WHERE id=?",
                (target, state, utc_now(), identity),
            )
            payload = {
                "action": decision.action,
                "actor": "local-user",
                "from_version": current,
                "to_version": target,
                "rationale": decision.rationale,
                "snapshot_sha256": digest,
            }
            connection.execute(
                "INSERT INTO skill_lifecycle_events VALUES (?,?,?,?)",
                (identity, revision + 1, json.dumps(payload), utc_now()),
            )
        return self.get(identity)

    def delete(self, identity: str) -> None:
        with self.runs.connection() as connection:
            connection.execute("BEGIN IMMEDIATE")
            active = connection.execute(
                "SELECT active_version,name FROM skills WHERE id=?", (identity,)
            ).fetchone()
            if active is None:
                raise KeyError(identity)
            if (
                connection.execute(
                    "SELECT 1 FROM skill_pins WHERE skill_id=?", (identity,)
                ).fetchone()
                is not None
            ):
                raise SkillConflict("Unpin the procedure before deleting it.")
            if active[0] is not None:
                raise SkillConflict("Deprecate the procedure before deleting its active version.")
            if (
                connection.execute(
                    "DELETE FROM skills WHERE id=? AND active_version IS NULL",
                    (identity,),
                ).rowcount
                != 1
            ):
                raise KeyError(identity)
            connection.execute(
                "DELETE FROM disabled_procedure_names WHERE name=? "
                "AND NOT EXISTS(SELECT 1 FROM skills WHERE name=?)",
                (active["name"], active["name"]),
            )
