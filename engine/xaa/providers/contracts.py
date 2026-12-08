"""Validated OpenAI-compatible completion boundary."""

from decimal import Decimal, InvalidOperation
from typing import Any, Literal, cast

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


class FunctionCall(BaseModel):
    name: str = Field(min_length=1)
    arguments: str


class ToolCall(BaseModel):
    id: str = Field(min_length=1)
    type: Literal["function"]
    function: FunctionCall


class AssistantMessage(BaseModel):
    model_config = ConfigDict(extra="ignore")
    role: Literal["assistant"]
    content: str | None = None
    tool_calls: list[ToolCall] | None = None

    @model_validator(mode="after")
    def unique_calls(self) -> "AssistantMessage":
        calls = self.tool_calls or []
        if len({call.id for call in calls}) != len(calls):
            raise ValueError("Duplicate tool-call IDs in one response.")
        return self


class CompletionChoice(BaseModel):
    message: AssistantMessage
    finish_reason: str | None = None


class Completion(BaseModel):
    choices: list[CompletionChoice] = Field(min_length=1, max_length=1)


class TokenUsage(BaseModel):
    model_config = ConfigDict(strict=True, extra="ignore")
    prompt_tokens: int = Field(ge=0)
    completion_tokens: int = Field(ge=0)
    total_tokens: int = Field(ge=0)
    actual_cost_usd: Decimal | None = Field(default=None, ge=0, max_digits=24, decimal_places=12)
    estimated_cost_usd: Decimal | None = Field(default=None, ge=0, max_digits=24, decimal_places=12)

    @field_validator("actual_cost_usd", "estimated_cost_usd", mode="before")
    @classmethod
    def parse_reported_cost(cls, value: Any) -> Decimal | None:
        if value is None:
            return None
        if isinstance(value, bool) or not isinstance(value, (str, int, float, Decimal)):
            raise TypeError("Provider cost must be a decimal USD amount.")
        try:
            cost = Decimal(str(value))
        except (InvalidOperation, ValueError) as exc:
            raise ValueError("Provider cost must be a decimal USD amount.") from exc
        if not cost.is_finite() or cost < 0:
            raise ValueError("Provider cost must be finite and non-negative.")
        return cost

    @model_validator(mode="after")
    def consistent_total(self) -> "TokenUsage":
        if self.total_tokens != self.prompt_tokens + self.completion_tokens:
            raise ValueError("Provider token totals are inconsistent.")
        return self

    def event_payload(self) -> dict[str, Any]:
        """Return JSON-safe measured usage while preserving explicitly reported cost."""
        return self.model_dump(mode="json", exclude_none=True)


def public_assistant_message(message: dict[str, Any]) -> dict[str, Any]:
    """Project public protocol fields without rewriting or decoding tool arguments.

    Legacy partial proposals keep their IDs/known fields for reconciliation. This
    is projection, not a substitute for completion or execution validation.
    """
    public = {key: message[key] for key in ("role", "content", "tool_calls") if key in message}
    calls = public.get("tool_calls")
    if isinstance(calls, list):
        projected: list[dict[str, Any]] = []
        for value in cast(list[Any], calls):
            if not isinstance(value, dict):
                raise TypeError("Stored tool call is not a structured object.")
            call = cast(dict[str, Any], value)
            item = {key: call[key] for key in ("id", "type", "function") if key in call}
            function = item.get("function")
            if isinstance(function, dict):
                function_data = cast(dict[str, Any], function)
                item["function"] = {
                    key: function_data[key] for key in ("name", "arguments") if key in function_data
                }
            projected.append(item)
        public["tool_calls"] = projected
    return public


def public_run_event(event: dict[str, Any]) -> dict[str, Any]:
    raw_payload = event["payload"]
    if isinstance(raw_payload, dict):
        payload = cast(dict[str, Any], raw_payload)
    else:
        payload = {}
    if "memory_scope" in payload:
        event = {
            **event,
            "payload": {key: value for key, value in payload.items() if key != "memory_scope"},
        }
        payload = cast(dict[str, Any], event["payload"])
    if event["event_type"] not in {"model.message", "task.model.message"}:
        return event
    message = payload.get("message")
    if not isinstance(message, dict):
        return event
    return {
        **event,
        "payload": {**payload, "message": public_assistant_message(cast(dict[str, Any], message))},
    }


def validate_completion(response: dict[str, Any]) -> CompletionChoice:
    return Completion.model_validate(response).choices[0]
