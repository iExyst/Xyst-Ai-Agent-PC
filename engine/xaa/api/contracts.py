"""Public API records, excluding internal worker authority."""

import re
from datetime import datetime
from typing import Any, Literal, cast

from pydantic import BaseModel, ConfigDict, Field, SecretStr, field_validator, model_validator

from xaa.runtime.command_contracts import CommandGrant
from xaa.runtime.states import RunState
from xaa.runtime.task_graph import TaskStatus
from xaa.runtime.verification import FileContentCheck
from xaa.storage.skills import SkillTrialRecord


class TaskBudgets(BaseModel):
    max_iterations: int = Field(ge=1, le=100)
    max_seconds: int = Field(ge=1, le=86400)
    max_total_tokens: int | None = Field(default=None, ge=1, le=100_000_000)
    max_output_tokens: int | None = Field(default=None, ge=1, le=1_000_000)
    top_k: int | None = Field(default=None, ge=1, le=1_000_000)
    seed: int | None = Field(default=None, ge=-(2**63), le=2**63 - 1)
    logit_bias: dict[str, int | float] | None = Field(default=None, max_length=256)
    temperature: float | None = Field(default=None, ge=0, le=2)
    top_p: float | None = Field(default=None, ge=0, le=1)
    presence_penalty: float | None = Field(default=None, ge=-2, le=2)
    frequency_penalty: float | None = Field(default=None, ge=-2, le=2)
    stop_sequences: list[str] | None = Field(default=None, max_length=4)


class ApiCapabilityEndpoint(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    method: Literal["GET", "POST", "PATCH", "DELETE"]
    path: str = Field(min_length=1, max_length=256)


class ApiCapabilitiesAuth(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    type: Literal["bearer"] = "bearer"
    required: Literal[True] = True


class ApiCapabilitiesRuntime(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    mode: Literal["local_first"] = "local_first"
    tool_execution: Literal["coordinator"] = "coordinator"
    split_runtime: Literal[False] = False


class ApiCapabilities(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    object: Literal["xaa.api_server.capabilities"] = "xaa.api_server.capabilities"
    platform: Literal["xaa"] = "xaa"
    auth: ApiCapabilitiesAuth
    runtime: ApiCapabilitiesRuntime
    features: dict[str, bool]
    endpoints: dict[str, ApiCapabilityEndpoint]


class RunLimits(TaskBudgets):
    pre_inference_token_reservations: bool = False


def _empty_clarification_choices() -> list[str]:
    return []


class PendingRunClarification(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    request_id: str = Field(min_length=1, max_length=128)
    kind: Literal["clarification"]
    question: str = Field(min_length=1, max_length=4000)
    choices: list[str] = Field(default_factory=_empty_clarification_choices, max_length=8)
    execution_generation: int = Field(ge=1)


class PendingRunApproval(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    request_id: str = Field(min_length=1, max_length=128)
    kind: Literal["approval"]
    scope: Literal["web.search"]
    action_summary: str = Field(min_length=1, max_length=1000)
    execution_generation: int = Field(ge=1)


class PermissionGrant(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    scope: Literal["web.search"]
    granted_at: datetime
    session_id: str | None = None

    @field_validator("granted_at", mode="before")
    @classmethod
    def parse_granted_at(cls, value: Any) -> datetime:
        if isinstance(value, str):
            return datetime.fromisoformat(value)
        if not isinstance(value, datetime):
            raise TypeError("Grant timestamp must be an ISO datetime.")
        return value


PendingRunControl = PendingRunClarification | PendingRunApproval


def _empty_pending_controls() -> list[PendingRunControl]:
    return []


class RunRecord(BaseModel):
    id: str
    objective: str
    acceptance_criteria: list[str]
    workspace: str | None
    mode: Literal["observe", "workspace", "authorized_automation"]
    model: str | None
    owner_session_id: str | None = None
    state: RunState
    created_at: datetime
    updated_at: datetime
    started_at: datetime | None = None
    revision: int = Field(ge=0)
    limits: RunLimits
    file_checks: list[FileContentCheck]
    approved_web_hosts: list[str] = Field(default_factory=list)
    approved_web_search: bool = False
    approved_web_search_persisted: bool = False
    approved_web_search_session: bool = False
    approved_browser: bool = False
    approved_browser_submission: bool = False
    approved_browser_download: bool = False
    approved_browser_interaction: bool = False
    allow_procedure_drafting: bool = False
    allow_procedure_revision: bool = False
    allow_procedure_resource_revision: bool = False
    allow_procedure_resource_removal: bool = False
    approved_mcp_tools: list[str] = Field(default_factory=list)
    approved_mcp_sampling_servers: list[str] = Field(default_factory=list)
    pending_controls: list[PendingRunControl] = Field(default_factory=_empty_pending_controls)
    procedure_trial: SkillTrialRecord | None = None
    command_grant: CommandGrant | None = None


class RunEvent(BaseModel):
    sequence: int = Field(ge=1)
    event_type: str
    payload: dict[str, Any]
    created_at: datetime


class RunWorkspaceChange(BaseModel):
    call_id: str | None = Field(default=None, min_length=1, max_length=128)
    source: Literal["direct", "specialist"] = "direct"
    task_id: str | None = Field(default=None, min_length=1, max_length=128)
    event_sequence: int = Field(ge=1)
    operation: Literal["created", "edited", "deleted"]
    path: str = Field(min_length=1, max_length=2048)
    sha256: str | None = Field(default=None, pattern=r"^[a-f0-9]{64}$")


class RunWorkspaceChangesPage(BaseModel):
    items: list[RunWorkspaceChange]
    total: int = Field(ge=0)
    offset: int = Field(ge=0)
    limit: int = Field(ge=1, le=200)
    next_offset: int | None = Field(default=None, ge=0)


class MCPReconciliationItem(BaseModel):
    call_id: str
    tool: str
    status: Literal["unknown_outcome", "cancelled_unknown_outcome"]
    updated_at: datetime


class MCPReconciliationDecision(BaseModel):
    model_config = ConfigDict(extra="forbid")

    resolution: Literal["applied", "not_applied"]
    confirmed_external_effect_reviewed: bool


class WorkspaceWriteReconciliationItem(BaseModel):
    call_id: str
    operation: Literal["create", "edit", "delete"]
    path: str
    expected_sha256: str | None
    desired_sha256: str


class WorkspaceWriteReconciliationDecision(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    confirmed_workspace_inspected: bool


class WebhookChannelStatus(BaseModel):
    configured: bool


class LineUnknownReply(BaseModel):
    event_key: str = Field(min_length=64, max_length=64)
    run_id: str
    updated_at: str


class LineReplyReconciliationDecision(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    confirmed_delivered: bool


class LineChannelStatus(BaseModel):
    configured: bool
    image_ingress_configured: bool = False
    media_ingress_configured: bool = False
    allowed_user_count: int = Field(ge=0, le=100)
    allowed_group_count: int = Field(default=0, ge=0, le=100)
    allowed_room_count: int = Field(default=0, ge=0, le=100)
    reply_enabled: bool = False
    push_fallback_enabled: bool = False
    reply_delivery_counts: dict[str, int] = Field(default_factory=dict)
    unknown_replies: list[LineUnknownReply] = Field(
        default_factory=lambda: cast(list[LineUnknownReply], [])
    )
    webhook_path: str = "/webhooks/line"


class LineChannelConfig(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    channel_secret: SecretStr = Field(min_length=32, max_length=256)
    channel_access_token: SecretStr | None = Field(default=None, min_length=16, max_length=4096)
    allowed_user_ids: list[str] = Field(min_length=1, max_length=100)
    allowed_group_ids: list[str] = Field(default_factory=list, max_length=100)
    allowed_room_ids: list[str] = Field(default_factory=list, max_length=100)
    reply_enabled: bool = False
    push_fallback_enabled: bool = False

    @model_validator(mode="after")
    def require_access_token_for_replies(self) -> "LineChannelConfig":
        if self.reply_enabled and self.channel_access_token is None:
            raise ValueError("Enter a LINE channel access token before enabling replies.")
        if self.push_fallback_enabled and not self.reply_enabled:
            raise ValueError("Enable LINE replies before enabling push fallback.")
        return self

    @field_validator("allowed_user_ids")
    @classmethod
    def validate_line_users(cls, values: list[str]) -> list[str]:
        if any(re.fullmatch(r"U[0-9a-f]{32}", value) is None for value in values):
            raise ValueError(
                "LINE allowlist entries must be 33-character user IDs beginning with U."
            )
        if len(set(values)) != len(values):
            raise ValueError("LINE allowlist cannot contain duplicate user IDs.")
        return values

    @field_validator("allowed_group_ids")
    @classmethod
    def validate_line_groups(cls, values: list[str]) -> list[str]:
        if any(re.fullmatch(r"C[0-9a-f]{32}", value) is None for value in values):
            raise ValueError(
                "LINE allowlist entries must be 33-character group IDs beginning with C."
            )
        if len(set(values)) != len(values):
            raise ValueError("LINE group allowlist cannot contain duplicate group IDs.")
        return values

    @field_validator("allowed_room_ids")
    @classmethod
    def validate_line_rooms(cls, values: list[str]) -> list[str]:
        if any(re.fullmatch(r"R[0-9a-f]{32}", value) is None for value in values):
            raise ValueError(
                "LINE allowlist entries must be 33-character room IDs beginning with R."
            )
        if len(set(values)) != len(values):
            raise ValueError("LINE room allowlist cannot contain duplicate room IDs.")
        return values


class WebhookCredentialRecord(BaseModel):
    configured: bool
    secret: str = Field(min_length=32, max_length=128)


class WebhookRouteCreate(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    id: str = Field(pattern=r"^[a-z][a-z0-9_-]{0,31}$")
    name: str = Field(min_length=1, max_length=80)
    callback_url: str = Field(min_length=1, max_length=2048)

    @field_validator("id")
    @classmethod
    def reserved_id(cls, value: str) -> str:
        if value == "inbound":
            raise ValueError("The route id 'inbound' is reserved for legacy webhook ingress.")
        return value

    @field_validator("name")
    @classmethod
    def non_blank_name(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("Route name cannot be blank.")
        return value.strip()

    @field_validator("callback_url")
    @classmethod
    def secure_callback(cls, value: str) -> str:
        from urllib.parse import urlsplit

        parsed = urlsplit(value)
        try:
            port = parsed.port
        except ValueError as exc:
            raise ValueError("Webhook callback URL contains an invalid port.") from exc
        if (
            parsed.scheme != "https"
            or not parsed.hostname
            or parsed.username is not None
            or parsed.password is not None
            or parsed.fragment
            or parsed.query
            or port is not None
            and not 1 <= port <= 65535
        ):
            raise ValueError(
                "Webhook callback URL must be HTTPS and omit user info, query, or fragment."
            )
        return value.rstrip("/")


class WebhookRouteRecord(BaseModel):
    id: str
    name: str
    callback_url: str
    configured: bool
    created_at: datetime


class WebhookRouteCredentialRecord(WebhookRouteRecord):
    secret: str = Field(min_length=32, max_length=128)


class WebhookDeliveryRecord(BaseModel):
    run_id: str
    route_id: str
    state: Literal[
        "awaiting_review", "pending", "sending", "sent", "unknown", "failed", "cancelled"
    ]
    response_status: int | None
    error: str | None
    resolution: Literal["confirmed_delivered", "confirmed_not_delivered"] | None
    resolved_at: datetime | None
    created_at: datetime
    updated_at: datetime


class WebhookDeliveryReconciliation(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    resolution: Literal["confirmed_delivered", "confirmed_not_delivered"]


class A2ACredentialRecord(BaseModel):
    configured: bool
    secret: str = Field(min_length=32, max_length=128)


class A2AOutboundPeerCreate(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    name: str = Field(min_length=1, max_length=80)
    agent_card_url: str = Field(min_length=1, max_length=2048)
    bearer_token: SecretStr = Field(min_length=32, max_length=512)


class A2AOutboundPeerCredential(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    bearer_token: SecretStr = Field(min_length=32, max_length=512)


class A2AOutboundPeerRecord(BaseModel):
    id: str
    name: str
    agent_card_url: str
    configured: bool
    created_at: datetime


class A2AOutboundTaskCreate(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    text: str = Field(min_length=1, max_length=10_000)
    image_data_url: str | None = Field(default=None, max_length=4_300_000)
    document_data_url: str | None = Field(default=None, max_length=5_600_000)
    document_filename: str | None = Field(default=None, min_length=1, max_length=255)
    audio_data_url: str | None = Field(default=None, max_length=5_600_000)
    audio_filename: str | None = Field(default=None, min_length=1, max_length=255)
    idempotency_key: str = Field(pattern=r"^[A-Za-z0-9_-]{1,64}$")

    @model_validator(mode="after")
    def validate_attachment_choice(self) -> "A2AOutboundTaskCreate":
        attachments = sum(
            value is not None
            for value in (self.image_data_url, self.document_data_url, self.audio_data_url)
        )
        if attachments > 1:
            raise ValueError("Attach only one image, document or audio file to an A2A task.")
        if self.document_filename is not None and self.document_data_url is None:
            raise ValueError("A document filename requires a document attachment.")
        if self.audio_filename is not None and self.audio_data_url is None:
            raise ValueError("An audio filename requires an audio attachment.")
        return self

    @field_validator("text")
    @classmethod
    def non_blank_text(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("A2A task text cannot be blank.")
        return value


class A2AOutboundTaskRecord(BaseModel):
    id: str
    peer_id: str
    idempotency_key: str
    state: Literal["sending", "sent", "unknown"]
    remote_task_id: str | None
    remote_context_id: str | None
    remote_task: dict[str, Any] | None
    cancel_state: Literal["not_requested", "sending", "sent", "unknown"]
    cancel_error: str | None
    error: str | None
    created_at: datetime
    updated_at: datetime


class WebhookReceipt(BaseModel):
    run_id: str
    state: RunState


class LineWebhookReceipt(BaseModel):
    accepted_events: int = Field(ge=0, le=100)
    ignored_events: int = Field(ge=0, le=100)
    runs: list[WebhookReceipt] = Field(max_length=100)


class A2AListenerSettings(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    enabled: bool
    bind_address: Literal["127.0.0.1", "0.0.0.0"] = "127.0.0.1"
    port: int = Field(default=8766, ge=1024, le=65535)
    allow_network: bool = False
    tls_cert_path: str | None = Field(default=None, min_length=1, max_length=1024)
    tls_key_path: str | None = Field(default=None, min_length=1, max_length=1024)

    @model_validator(mode="after")
    def valid_tls_pair(self) -> "A2AListenerSettings":
        if (self.tls_cert_path is None) != (self.tls_key_path is None):
            raise ValueError("A2A TLS requires both a certificate and private key.")
        if self.enabled and self.allow_network and self.tls_cert_path is None:
            raise ValueError("Network A2A access requires a TLS certificate and private key.")
        return self


class A2AListenerStatus(BaseModel):
    enabled: bool
    bind_address: Literal["127.0.0.1", "0.0.0.0"]
    port: int = Field(ge=1024, le=65535)
    allow_network: bool
    tls_cert_path: str | None = None
    tls_key_path: str | None = None
    listening: bool


class RunSummary(BaseModel):
    id: str
    objective: str
    state: RunState
    model: str | None
    workspace: str | None
    created_at: datetime
    updated_at: datetime


class RunHistory(BaseModel):
    items: list[RunSummary]
    next_cursor: str | None


class EmergencyStopResult(BaseModel):
    status: Literal["stopping"]


class CLIChatAttachmentRecord(BaseModel):
    artifact_id: str
    filename: str = Field(min_length=1, max_length=180)
    media_type: Literal[
        "image/png",
        "image/jpeg",
        "image/gif",
        "image/webp",
        "application/pdf",
        "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        "text/plain",
        "text/markdown",
        "text/csv",
        "audio/wav",
    ]
    size_bytes: int = Field(ge=1, le=4 * 1024 * 1024)


class CLIChatMessageRecord(BaseModel):
    role: Literal["system", "developer", "user", "assistant", "tool"]
    content: str
    run_id: str | None
    attachments: list[CLIChatAttachmentRecord] = Field(max_length=1)
    compacted: bool = False


class HermesSessionProtocolFunction(BaseModel):
    model_config = ConfigDict(extra="allow")

    name: str | None = None
    arguments: str | None = None


class HermesSessionProtocolToolCall(BaseModel):
    model_config = ConfigDict(extra="allow")

    id: str | None = None
    type: str | None = None
    function: HermesSessionProtocolFunction | None = None


class HermesSessionProtocolMessage(BaseModel):
    model_config = ConfigDict(extra="allow")

    role: str
    content: Any = None
    tool_call_id: str | None = None
    tool_calls: list[HermesSessionProtocolToolCall] | None = None


class HermesSessionAttachmentRecord(BaseModel):
    model_config = ConfigDict(extra="allow")

    artifact_id: str
    filename: str
    media_type: str
    size_bytes: int


class HermesSessionMessageRecord(BaseModel):
    model_config = ConfigDict(extra="allow")

    id: int | str
    session_id: str
    role: str
    content: str
    timestamp: str
    run_id: str | None = None
    attachments: list[HermesSessionAttachmentRecord] | None = None
    tool_calls: list[HermesSessionProtocolToolCall] | None = None
    compacted: bool | None = None
    protocol_messages: list[HermesSessionProtocolMessage] | None = None
    protocol_truncated: bool | None = None


class HermesSessionMessagePagination(BaseModel):
    model_config = ConfigDict(extra="allow")

    limit: int
    offset: int
    order: Literal["oldest", "latest"]
    returned: int
    include_compacted: bool | None = None
    include_protocol: bool | None = None


class HermesSessionMessagePage(BaseModel):
    object: Literal["list"]
    session_id: str
    messages: list[HermesSessionMessageRecord]
    data: list[HermesSessionMessageRecord]
    pagination: HermesSessionMessagePagination


class HermesSessionMessagesAroundPagination(BaseModel):
    model_config = ConfigDict(extra="allow")

    row_id: int
    limit: int
    returned: int
    order: Literal["oldest"]
    offset: int
    total: int
    has_older: bool
    has_newer: bool


class HermesSessionMessagesAroundPage(BaseModel):
    session_id: str
    messages: list[HermesSessionMessageRecord]
    pagination: HermesSessionMessagesAroundPagination


class CLIChatSessionRecord(BaseModel):
    session_id: str
    title: str
    model: str
    workspace: str | None
    mode: Literal["observe", "workspace"]
    messages: list[CLIChatMessageRecord]
    has_older_compacted_messages: bool = False


class CLIChatSessionSummary(BaseModel):
    session_id: str
    title: str
    model: str
    workspace: str | None
    mode: Literal["observe", "workspace"]
    updated_at: datetime


class HermesSessionSearchResult(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str
    source: Literal["xaa"]
    model: str
    title: str
    pinned: bool
    archived: bool
    hidden: bool
    unread: bool
    last_active: float | str
    message_count: int = Field(ge=0)
    preview: str
    parent_session_id: str | None = None
    ended_at: str | None = None
    end_reason: str | None = None
    workspace: str | None = None
    mode: Literal["observe", "workspace"] | None = None
    session_id: str
    lineage_root: str
    snippet: str = Field(max_length=500)
    role: str | None = None
    session_started: str | None = None


class HermesSessionSearchResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    results: list[HermesSessionSearchResult]


class CLIChatSessionSettings(BaseModel):
    model_config = ConfigDict(extra="forbid")

    model: str = Field(min_length=1, max_length=256)
    workspace: str | None = Field(default=None, max_length=4096)
    mode: Literal["observe", "workspace"]


class CLIChatSessionTitle(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    title: str = Field(min_length=1, max_length=80)


class UsageReport(BaseModel):
    inference_attempts: int = Field(ge=0)
    prompt_tokens: int = Field(ge=0)
    completion_tokens: int = Field(ge=0)
    total_tokens: int = Field(ge=0)
    unmeasured_calls: int = Field(ge=0)
    outstanding_reserved_tokens: int = Field(ge=0)
    outstanding_reservations: int = Field(ge=0)


class ArtifactRecord(BaseModel):
    id: str
    run_id: str
    media_type: str
    size_bytes: int = Field(ge=0)
    sha256: str
    provenance: str
    created_at: datetime
    original_filename: str | None = Field(default=None, max_length=180)


class MemoryRecord(BaseModel):
    id: str
    kind: str
    scope: str
    content: str
    provenance: str
    confidence: float | None
    created_at: datetime
    updated_at: datetime
    schema_version: int
    source_uri: str | None = None


class TaskResourceUsage(BaseModel):
    inference_attempts: int = Field(ge=0)
    iterations_remaining: int = Field(ge=0)
    elapsed_seconds: float = Field(ge=0)
    seconds_remaining: float = Field(ge=0)
    measured_tokens: int = Field(ge=0)
    tokens_remaining: int | None = Field(default=None, ge=0)
    usage_measured: bool


class PlanTaskRecord(BaseModel):
    id: str
    local_id: str
    parent_id: str | None = None
    objective: str
    acceptance_criteria: list[str]
    input_artifacts: list[str]
    expected_outputs: list[str]
    dependencies: list[str]
    assigned_role: str
    identity_name: str
    model_route: str | None
    workspace: str | None
    permission_scope: list[str]
    budgets: TaskBudgets
    resource_usage: TaskResourceUsage
    status: TaskStatus
    blocked_reason: (
        Literal[
            "token_budget_exhausted_or_unmeasured",
            "dependency_failed",
            "execution_blocked",
            "worker_lost_reconciliation_required",
            "prompt_count_mismatch",
            "review_evidence_missing",
            "task_time_budget_exhausted",
            "run_time_budget_exhausted",
        ]
        | None
    ) = None


class PlanRecord(BaseModel):
    tasks: list[PlanTaskRecord]
    ready: list[str]
    blocked: list[str]


class TaskRecoverableCommand(BaseModel):
    model_call_id: str
    journal_call_id: str
    argv: list[str]
    state: Literal["intended", "completed", "failed"]


class TaskRecoverableAction(BaseModel):
    model_call_id: str
    journal_call_id: str
    state: Literal["intended", "completed", "failed"]
    mcp_tool: str | None = None
    tool_name: Literal[
        "workspace.read_file",
        "workspace.list_directory",
        "workspace.write_file",
        "workspace.create_file",
        "workspace.delete_file",
        "review_dependency_file",
        "review_dependency_output",
        "web.fetch",
        "web.search",
        "browser.run",
        "mcp.call",
    ]


class TaskRecoverySummary(BaseModel):
    task_id: str
    status: Literal["blocked"]
    candidate: str | None
    candidate_reviewable: bool
    saved_tool_results: int
    pending_model_tool_calls: list[dict[str, str | None]]
    unresolved_tool_calls: int
    recoverable_commands: list[TaskRecoverableCommand]
    recoverable_task_actions: list[TaskRecoverableAction]
    safe_to_resume: bool
    resume_from_start: bool
    consumed_iterations: int
    run_measured_tokens: int
    reserved_tokens: int


class TaskRecoveryDecision(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    decision: Literal["resume", "review_candidate", "fail"]


class TaskEvidence(BaseModel):
    call_id: str
    path: str
    sha256: str
    excerpt: str
    excerpt_truncated: bool


class TaskWorkspaceChange(BaseModel):
    path: str
    base_sha256: str | None
    proposed_sha256: str | None
    diff: str
    diff_truncated: bool


class TaskValidationEvidence(BaseModel):
    call_id: str
    argv: list[str]
    snapshot_sha256: str
    matches_current_private_tree: bool
    succeeded: bool
    exit_code: int | None
    termination_reason: str
    stdout_excerpt: str
    stderr_excerpt: str
    stdout_artifact_id: str
    stderr_artifact_id: str


class ProjectValidationEvidence(BaseModel):
    call_id: str
    argv: list[str]
    snapshot_sha256: str
    matches_current_project: bool
    succeeded: bool
    exit_code: int | None
    termination_reason: str
    stdout_excerpt: str
    stderr_excerpt: str
    stdout_artifact_id: str
    stderr_artifact_id: str


class ProjectValidationSuggestion(BaseModel):
    label: str
    rationale: str
    argv: list[str]


class ProjectValidationSummary(BaseModel):
    available: bool
    required: bool
    current_snapshot_sha256: str | None
    evidence: list[ProjectValidationEvidence]
    suggestions: list[ProjectValidationSuggestion] = Field(
        default_factory=lambda: list[ProjectValidationSuggestion]()
    )
    unresolved_call_ids: list[str] = Field(default_factory=list)


class TaskCandidate(BaseModel):
    task_id: str
    status: TaskStatus
    candidate: str | None
    expected_outputs: list[str] = Field(default_factory=list)
    acceptance_criteria: list[str]
    evidence: list[TaskEvidence]
    validation_required: bool = False
    validation_evidence: list[TaskValidationEvidence] = Field(
        default_factory=lambda: list[TaskValidationEvidence]()
    )
    workspace_changes: list[TaskWorkspaceChange] = Field(
        default_factory=lambda: list[TaskWorkspaceChange]()
    )
