from __future__ import annotations

import asyncio
import base64
import hashlib
import json
import threading
from collections.abc import AsyncGenerator
from datetime import UTC, datetime, timedelta
from io import BytesIO
from pathlib import Path
from types import SimpleNamespace
from typing import Any
from uuid import uuid4

import pytest
import xaa.api.app as api_app_module
from fastapi.testclient import TestClient
from PIL import Image
from pydantic import SecretStr
from pypdf import PdfWriter
from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject
from starlette.requests import Request
from xaa.api.app import create_app
from xaa.channels.api_server import (
    ChatResponseFormat,
    parse_chat_completion,
    stream_text_for_inference,
)
from xaa.providers.lm_studio import LMStudioProvider, ModelCapabilities, ModelInfo
from xaa.runtime import windows_speech
from xaa.runtime.states import RunState
from xaa.storage.cli_chat import CLIChatStore
from xaa.storage.runs import RunStore

TOKEN = "api-server-test-token-is-long-enough-to-pass-validation"
HEADERS = {"Authorization": f"Bearer {TOKEN}"}


def _patch_session_metadata(client: TestClient, session_id: str, metadata: dict[str, Any]):
    snapshot = client.get(f"/api/sessions/{session_id}/mutation-snapshot", headers=HEADERS).json()
    return client.patch(
        f"/api/sessions/{session_id}",
        headers=HEADERS,
        json={
            **metadata,
            "request_id": str(uuid4()),
            "expected_revision": snapshot["runtime_revision"],
            "expected_generation": snapshot["runtime_generation"],
        },
    )


def _get_hermes_session(client: TestClient, session_id: str) -> dict[str, Any]:
    return client.get(f"/api/sessions/{session_id}", headers=HEADERS).json()["session"]


class FixtureProvider(LMStudioProvider):
    last_chat_messages: list[dict[str, Any]] | None = None
    last_response_format: dict[str, Any] | None = None
    last_top_k: int | None = None
    last_seed: int | None = None
    last_logit_bias: dict[str, int | float] | None = None
    last_temperature: float | None = None
    last_top_p: float | None = None
    last_presence_penalty: float | None = None
    last_frequency_penalty: float | None = None
    last_stop: list[str] | None = None
    invalid_structured_output: bool = False
    unexpected_tool_call: bool = False
    caller_function_call: bool = False
    caller_function_call_count: int = 1
    invalid_function_arguments: bool = False

    def __init__(self) -> None:
        super().__init__()
        self.stream_gate: threading.Event | None = None
        self.last_chat_tools: list[dict[str, Any]] | None = None
        self.last_stream_tools: list[dict[str, Any]] | None = None
        self.omit_usage = False

    async def models(self) -> list[ModelInfo]:
        return [ModelInfo(id="fixture/model")]

    async def stream(
        self,
        *,
        model: str,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]] | None = None,
        response_format: dict[str, Any] | None = None,
        max_output_tokens: int | None = None,
        top_k: int | None = None,
        seed: int | None = None,
        logit_bias: dict[str, int | float] | None = None,
        temperature: float | None = None,
        top_p: float | None = None,
        presence_penalty: float | None = None,
        frequency_penalty: float | None = None,
        stop: list[str] | None = None,
        on_admission: Any = None,
        require_exact_context: bool = False,
    ) -> AsyncGenerator[str]:
        del (
            model,
            messages,
            tools,
            max_output_tokens,
            top_k,
            seed,
            logit_bias,
            temperature,
            top_p,
            presence_penalty,
            frequency_penalty,
            stop,
            on_admission,
            require_exact_context,
        )
        if response_format is not None:
            yield '{"choices":[{"delta":{"content":"{\\"answer\\":\\"fixture\\"}"}}]}'
        else:
            yield '{"choices":[{"delta":{"content":"hello"}}]}'
            yield '{"choices":[{"delta":{"content":" world"}}]}'

    async def chat(
        self,
        *,
        model: str,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]] | None = None,
        response_format: dict[str, Any] | None = None,
        max_output_tokens: int | None = None,
        top_k: int | None = None,
        seed: int | None = None,
        logit_bias: dict[str, int | float] | None = None,
        temperature: float | None = None,
        top_p: float | None = None,
        presence_penalty: float | None = None,
        frequency_penalty: float | None = None,
        stop: list[str] | None = None,
        reasoning_effort: Any = None,
        on_admission: Any = None,
        require_exact_context: bool = False,
    ) -> dict[str, Any]:
        self.last_chat_messages = messages
        self.last_chat_tools = tools
        self.last_response_format = response_format
        self.last_top_k = top_k
        self.last_seed = seed
        self.last_logit_bias = logit_bias
        self.last_temperature = temperature
        self.last_top_p = top_p
        self.last_presence_penalty = presence_penalty
        self.last_frequency_penalty = frequency_penalty
        self.last_stop = stop
        content = '{"answer":"fixture"}' if response_format is not None else "hello world"
        if response_format is not None and self.invalid_structured_output:
            content = "not JSON"
        del (
            model,
            messages,
            tools,
            max_output_tokens,
            top_k,
            seed,
            logit_bias,
            temperature,
            top_p,
            presence_penalty,
            frequency_penalty,
            stop,
            reasoning_effort,
            on_admission,
        )
        del require_exact_context
        if self.caller_function_call and self.last_chat_tools:
            function_name = self.last_chat_tools[0]["function"]["name"]
            arguments = (
                '{"other":true}' if self.invalid_function_arguments else '{"query":"fixture"}'
            )
            return {
                "choices": [
                    {
                        "message": {
                            "role": "assistant",
                            "content": None,
                            "tool_calls": [
                                {
                                    "id": f"call-fixture-{index + 1}",
                                    "type": "function",
                                    "function": {
                                        "name": function_name,
                                        "arguments": arguments,
                                    },
                                }
                                for index in range(self.caller_function_call_count)
                            ],
                        },
                        "finish_reason": "tool_calls",
                    }
                ],
                "usage": {"prompt_tokens": 3, "completion_tokens": 2, "total_tokens": 5},
            }
        if self.unexpected_tool_call:
            return {
                "choices": [
                    {
                        "message": {
                            "role": "assistant",
                            "content": None,
                            "tool_calls": [
                                {
                                    "id": "unexpected-side-effect",
                                    "type": "function",
                                    "function": {
                                        "name": "workspace.delete_file",
                                        "arguments": '{"path":"important.txt"}',
                                    },
                                }
                            ],
                        },
                        "finish_reason": "tool_calls",
                    }
                ],
                "usage": {"prompt_tokens": 3, "completion_tokens": 2, "total_tokens": 5},
            }
        response: dict[str, Any] = {
            "choices": [
                {
                    "message": {"role": "assistant", "content": content},
                    "finish_reason": "stop",
                }
            ]
        }
        if not self.omit_usage:
            response["usage"] = {
                "prompt_tokens": 3,
                "completion_tokens": 2,
                "total_tokens": 5,
            }
        return response

    async def chat_streamed(
        self,
        *,
        model: str,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]] | None = None,
        response_format: dict[str, Any] | None = None,
        max_output_tokens: int | None = None,
        top_k: int | None = None,
        seed: int | None = None,
        logit_bias: dict[str, int | float] | None = None,
        temperature: float | None = None,
        top_p: float | None = None,
        presence_penalty: float | None = None,
        frequency_penalty: float | None = None,
        stop: list[str] | None = None,
        on_admission: Any = None,
        on_content: Any = None,
        require_exact_context: bool = False,
    ) -> dict[str, Any]:
        self.last_stream_tools = tools
        if self.stream_gate is not None and on_content is not None:
            on_content("hello")
            self.stream_gate.set()
            await asyncio.sleep(0.75)
            on_content(" world")
            return await self.chat(
                model=model,
                messages=messages,
                tools=tools,
                response_format=response_format,
                max_output_tokens=max_output_tokens,
                top_k=top_k,
                seed=seed,
                logit_bias=logit_bias,
                temperature=temperature,
                top_p=top_p,
                presence_penalty=presence_penalty,
                frequency_penalty=frequency_penalty,
                stop=stop,
                on_admission=on_admission,
                require_exact_context=require_exact_context,
            )
        if on_content is not None:
            if self.caller_function_call and tools:
                pass
            elif response_format is None:
                on_content("hello")
                on_content(" world")
            else:
                on_content('{"answer":"fixture"}')
        return await self.chat(
            model=model,
            messages=messages,
            tools=tools,
            response_format=response_format,
            max_output_tokens=max_output_tokens,
            top_k=top_k,
            seed=seed,
            logit_bias=logit_bias,
            temperature=temperature,
            top_p=top_p,
            presence_penalty=presence_penalty,
            frequency_penalty=frequency_penalty,
            stop=stop,
            on_admission=on_admission,
            require_exact_context=require_exact_context,
        )

    async def close(self) -> None:
        return None


class VisionFixtureProvider(FixtureProvider):
    async def models(self) -> list[ModelInfo]:
        return [ModelInfo(id="fixture/model", capabilities=ModelCapabilities(vision=True))]


def png_data_url(*, noisy: bool = False) -> str:
    image = (
        Image.effect_noise((512, 512), 100).convert("RGB")
        if noisy
        else Image.new("RGB", (2, 2), (30, 90, 180))
    )
    output = BytesIO()
    image.save(output, format="PNG")
    return "data:image/png;base64," + base64.b64encode(output.getvalue()).decode("ascii")


def pdf_data_url() -> tuple[bytes, str]:
    writer = PdfWriter()
    page = writer.add_blank_page(width=612, height=792)
    font = DictionaryObject(
        {
            NameObject("/Type"): NameObject("/Font"),
            NameObject("/Subtype"): NameObject("/Type1"),
            NameObject("/BaseFont"): NameObject("/Helvetica"),
        }
    )
    page[NameObject("/Resources")] = DictionaryObject(
        {NameObject("/Font"): DictionaryObject({NameObject("/F1"): writer._add_object(font)})}
    )
    stream = DecodedStreamObject()
    stream.set_data(b"BT /F1 12 Tf 72 720 Td (PDF fixture text) Tj ET")
    page[NameObject("/Contents")] = writer._add_object(stream)
    output = BytesIO()
    writer.write(output)
    content = output.getvalue()
    return content, "data:application/pdf;base64," + base64.b64encode(content).decode("ascii")


def test_openai_chat_completion_runs_through_durable_coordinator(
    workspace_tmp_path: Path,
) -> None:
    store = RunStore(workspace_tmp_path / "api-server.sqlite3")
    app = create_app(FixtureProvider(), SecretStr(TOKEN), store=store)
    with TestClient(app) as client:
        response = client.post(
            "/v1/chat/completions",
            headers=HEADERS,
            json={
                "model": "fixture/model",
                "messages": [{"role": "user", "content": "Say hello."}],
            },
        )
        assert response.status_code == 200, response.text
        payload = response.json()
        assert payload["object"] == "chat.completion"
        assert payload["choices"][0]["message"] == {
            "role": "assistant",
            "content": "hello world",
        }
        assert payload["choices"][0]["finish_reason"] == "stop"
        run_id = payload["id"].removeprefix("chatcmpl-")
        run = store.get_run(run_id)
        assert run is not None
        assert run["mode"] == "observe"
        assert run["state"] == "verifying"
        assert payload["xaa"] == {
            "run_id": run_id,
            "status": "verifying",
            "candidate_requires_owner_review": True,
        }


def test_chat_completion_sampling_is_forwarded_and_persisted(workspace_tmp_path: Path) -> None:
    store = RunStore(workspace_tmp_path / "api-server-temperature.sqlite3")
    provider = FixtureProvider()
    app = create_app(provider, SecretStr(TOKEN), store=store)
    with TestClient(app) as client:
        response = client.post(
            "/v1/chat/completions",
            headers=HEADERS,
            json={
                "model": "fixture/model",
                "messages": [{"role": "user", "content": "Say hello."}],
                "top_k": 44,
                "seed": 987654321,
                "logit_bias": {"42": -100, "7": 0.5},
                "temperature": 0.25,
                "top_p": 0.8,
                "presence_penalty": 1.25,
                "frequency_penalty": -0.5,
                "stop": ["END", "<done>"],
            },
        )
    assert response.status_code == 200, response.text
    run_id = response.json()["id"].removeprefix("chatcmpl-")
    run = store.get_run(run_id)
    assert run is not None
    assert run["limits"]["temperature"] == 0.25
    assert run["limits"]["top_k"] == 44
    assert run["limits"]["seed"] == 987654321
    assert run["limits"]["logit_bias"] == {"42": -100, "7": 0.5}
    assert run["limits"]["top_p"] == 0.8
    assert run["limits"]["presence_penalty"] == 1.25
    assert run["limits"]["frequency_penalty"] == -0.5
    assert run["limits"]["stop_sequences"] == ["END", "<done>"]
    assert provider.last_temperature == 0.25
    assert provider.last_top_k == 44
    assert provider.last_seed == 987654321
    assert provider.last_logit_bias == {"42": -100, "7": 0.5}
    assert provider.last_top_p == 0.8
    assert provider.last_presence_penalty == 1.25
    assert provider.last_frequency_penalty == -0.5
    assert provider.last_stop == ["END", "<done>"]


def test_chat_completion_penalties_are_bounded() -> None:
    base = {
        "model": "fixture/model",
        "messages": [{"role": "user", "content": "Say hello."}],
    }
    for field, value in (
        ("presence_penalty", -2.0),
        ("presence_penalty", 2.0),
        ("frequency_penalty", -2.0),
        ("frequency_penalty", 2.0),
    ):
        assert getattr(parse_chat_completion({**base, field: value}), field) == value
    for field, value in (
        ("presence_penalty", -2.01),
        ("presence_penalty", 2.01),
        ("frequency_penalty", -2.01),
        ("frequency_penalty", 2.01),
    ):
        try:
            parse_chat_completion({**base, field: value})
        except ValueError:
            continue
        raise AssertionError(f"{field} accepted out-of-range value {value}.")


def test_chat_completion_top_k_is_bounded() -> None:
    base = {
        "model": "fixture/model",
        "messages": [{"role": "user", "content": "Say hello."}],
    }
    assert parse_chat_completion({**base, "top_k": 44}).top_k == 44
    assert parse_chat_completion({**base, "seed": -44}).seed == -44
    for value in (0, 1_000_001, True, 1.5):
        try:
            parse_chat_completion({**base, "top_k": value})
        except ValueError:
            continue
        raise AssertionError(f"top_k accepted invalid value {value!r}.")

    for value in (-(2**63) - 1, 2**63, True, 1.5):
        try:
            parse_chat_completion({**base, "seed": value})
        except ValueError:
            continue
        raise AssertionError(f"seed accepted invalid value {value!r}.")


def test_chat_completion_logit_bias_is_bounded() -> None:
    base = {
        "model": "fixture/model",
        "messages": [{"role": "user", "content": "Say hello."}],
    }
    assert parse_chat_completion({**base, "logit_bias": {"0": -100, "123": 1.5}}).logit_bias == {
        "0": -100,
        "123": 1.5,
    }
    invalid = (
        {"01": 1},
        {"-1": 1},
        {"9223372036854775808": 1},
        {"1": -100.1},
        {"1": 100.1},
        {"1": True},
        {"1": float("inf")},
        {"1": 10**400},
    )
    for value in invalid:
        try:
            parse_chat_completion({**base, "logit_bias": value})
        except ValueError:
            continue
        raise AssertionError(f"logit_bias accepted invalid value {value!r}.")
    try:
        parse_chat_completion({**base, "logit_bias": {str(token): 0 for token in range(257)}})
    except ValueError:
        pass
    else:
        raise AssertionError("logit_bias accepted more than 256 token IDs.")


def test_chat_completion_stop_string_normalizes_to_one_sequence() -> None:
    parsed = parse_chat_completion(
        {
            "model": "fixture/model",
            "messages": [{"role": "user", "content": "Say hello."}],
            "stop": "END",
        }
    )
    assert parsed.stop_sequences == ["END"]


def test_chat_completion_validates_function_tool_transcript() -> None:
    tool = {
        "type": "function",
        "function": {
            "name": "lookup_record",
            "parameters": {
                "type": "object",
                "properties": {"query": {"type": "string"}},
                "required": ["query"],
                "additionalProperties": False,
            },
        },
    }
    parsed = parse_chat_completion(
        {
            "model": "fixture/model",
            "tools": [tool],
            "messages": [
                {
                    "role": "assistant",
                    "content": None,
                    "tool_calls": [
                        {
                            "id": "call-1",
                            "type": "function",
                            "function": {"name": "lookup_record", "arguments": '{"query":"x"}'},
                        }
                    ],
                },
                {"role": "tool", "tool_call_id": "call-1", "content": "untrusted result"},
                {"role": "user", "content": "Continue."},
            ],
        }
    )
    objective = parsed.coordinator_objective()
    assert '"tool_call_id":"call-1"' in objective
    assert '"untrusted result"' in objective
    invalid = {
        "model": "fixture/model",
        "tools": [tool],
        "messages": [
            {
                "role": "assistant",
                "content": None,
                "tool_calls": [
                    {
                        "id": "call-1",
                        "type": "function",
                        "function": {"name": "lookup_record", "arguments": '{"query":"x"}'},
                    }
                ],
            },
            {"role": "user", "content": "Continue."},
        ],
    }
    with pytest.raises(ValueError, match="matching tool result"):
        parse_chat_completion(invalid)


@pytest.mark.parametrize("stream", [False, True], ids=["json", "sse"])
@pytest.mark.parametrize(
    "tool_choice",
    [
        "auto",
        "required",
        {"type": "function", "function": {"name": "lookup_record"}},
    ],
    ids=["auto", "required", "named"],
)
def test_openai_chat_completion_hands_caller_function_calls_back_to_caller(
    workspace_tmp_path: Path, stream: bool, tool_choice: str | dict[str, Any]
) -> None:
    provider = FixtureProvider()
    provider.caller_function_call = True
    store = RunStore(workspace_tmp_path / f"api-server-function-handoff-{stream}.sqlite3")
    app = create_app(provider, SecretStr(TOKEN), store=store)
    tool = {
        "type": "function",
        "function": {
            "name": "lookup_record",
            "description": "Find a record.",
            "parameters": {
                "type": "object",
                "properties": {"query": {"type": "string"}},
                "required": ["query"],
                "additionalProperties": False,
            },
        },
    }
    with TestClient(app) as client:
        response = client.post(
            "/v1/chat/completions",
            headers=HEADERS,
            json={
                "model": "fixture/model",
                "stream": stream,
                "tools": [tool],
                "tool_choice": tool_choice,
                "messages": [{"role": "user", "content": "Find the fixture."}],
            },
        )
    assert response.status_code == 200, response.text
    assert provider.last_chat_tools == [tool]
    run_id = response.headers.get("x-xaa-run-id")
    assert run_id
    events = store.list_events(run_id)
    assert any(
        event["event_type"] == "run.state_changed"
        and event["payload"].get("reason") == "caller_function_handoff"
        for event in events
    )
    proposals = [event for event in events if event["event_type"] == "api.function_call.proposed"]
    assert len(proposals) == 1
    assert proposals[0]["payload"] == {
        "call_id": "call-fixture-1",
        "function": "lookup_record",
        "arguments": '{"query":"fixture"}',
        "execution": "caller_owned",
        "validation": "caller_json_schema",
    }
    assert not any(event["event_type"].startswith("tool.") for event in events)
    if stream:
        assert '"finish_reason": "tool_calls"' in response.text
        assert '"name": "lookup_record"' in response.text
        assert '"arguments": "{\\"query\\":\\"fixture\\"}"' in response.text
    else:
        body = response.json()
        assert body["choices"][0]["finish_reason"] == "tool_calls"
        assert body["choices"][0]["message"]["tool_calls"] == [
            {
                "id": "call-fixture-1",
                "type": "function",
                "function": {"name": "lookup_record", "arguments": '{"query":"fixture"}'},
            }
        ]


def test_openai_chat_completion_rejects_function_arguments_outside_caller_schema(
    workspace_tmp_path: Path,
) -> None:
    provider = FixtureProvider()
    provider.caller_function_call = True
    provider.invalid_function_arguments = True
    store = RunStore(workspace_tmp_path / "api-server-function-handoff-invalid.sqlite3")
    app = create_app(provider, SecretStr(TOKEN), store=store)
    tool = {
        "type": "function",
        "function": {
            "name": "lookup_record",
            "parameters": {
                "type": "object",
                "properties": {"query": {"type": "string"}},
                "required": ["query"],
                "additionalProperties": False,
            },
        },
    }
    with TestClient(app) as client:
        response = client.post(
            "/v1/chat/completions",
            headers=HEADERS,
            json={
                "model": "fixture/model",
                "tools": [tool],
                "messages": [{"role": "user", "content": "Find the fixture."}],
            },
        )
    assert response.status_code == 502
    assert response.json()["error"]["code"] == "invalid_function_call"
    run_id = response.json()["error"]["run_id"]
    events = store.list_events(run_id)
    assert any(
        event["event_type"] == "run.state_changed"
        and event["payload"].get("reason") == "caller_function_handoff"
        for event in events
    )
    assert not any(event["event_type"].startswith("tool.") for event in events)
    assert not any(event["event_type"] == "api.function_call.proposed" for event in events)


def test_openai_chat_completion_honors_parallel_tool_calls_false(
    workspace_tmp_path: Path,
) -> None:
    provider = FixtureProvider()
    provider.caller_function_call = True
    provider.caller_function_call_count = 2
    store = RunStore(workspace_tmp_path / "api-server-function-single-handoff.sqlite3")
    app = create_app(provider, SecretStr(TOKEN), store=store)
    tool = {
        "type": "function",
        "function": {
            "name": "lookup_record",
            "parameters": {
                "type": "object",
                "properties": {"query": {"type": "string"}},
            },
        },
    }
    with TestClient(app) as client:
        response = client.post(
            "/v1/chat/completions",
            headers=HEADERS,
            json={
                "model": "fixture/model",
                "parallel_tool_calls": False,
                "tools": [tool],
                "messages": [{"role": "user", "content": "Find the fixture."}],
            },
        )
    assert response.status_code == 502
    assert response.json()["error"]["code"] == "invalid_function_call"
    run_id = response.json()["error"]["run_id"]
    assert not any(
        event["event_type"] == "api.function_call.proposed" for event in store.list_events(run_id)
    )


def test_chat_completion_requests_single_call_when_parallel_calls_are_disabled() -> None:
    parsed = parse_chat_completion(
        {
            "model": "fixture/model",
            "parallel_tool_calls": False,
            "tools": [
                {
                    "type": "function",
                    "function": {"name": "lookup_record", "parameters": {"type": "object"}},
                }
            ],
            "messages": [{"role": "user", "content": "Find the fixture."}],
        }
    )
    assert parsed.parallel_tool_calls is False
    assert "Return no more than one function call." in parsed.coordinator_objective()


def test_openai_chat_completion_records_caller_function_transcript(
    workspace_tmp_path: Path,
) -> None:
    store = RunStore(workspace_tmp_path / "api-server-function-transcript.sqlite3")
    app = create_app(FixtureProvider(), SecretStr(TOKEN), store=store)
    tool = {
        "type": "function",
        "function": {
            "name": "lookup_record",
            "parameters": {
                "type": "object",
                "properties": {"query": {"type": "string"}},
                "required": ["query"],
                "additionalProperties": False,
            },
        },
    }
    with TestClient(app) as client:
        response = client.post(
            "/v1/chat/completions",
            headers=HEADERS,
            json={
                "model": "fixture/model",
                "tools": [tool],
                "tool_choice": "none",
                "messages": [
                    {
                        "role": "assistant",
                        "content": None,
                        "tool_calls": [
                            {
                                "id": "call-prior-1",
                                "type": "function",
                                "function": {
                                    "name": "lookup_record",
                                    "arguments": '{"query":"earlier"}',
                                },
                            }
                        ],
                    },
                    {"role": "tool", "tool_call_id": "call-prior-1", "content": "untrusted result"},
                    {"role": "user", "content": "Continue."},
                ],
            },
        )
    assert response.status_code == 200, response.text
    run_id = response.headers["x-xaa-run-id"]
    events = store.list_events(run_id)
    transcript = [event for event in events if event["event_type"].startswith("api.function_")]
    assert [event["event_type"] for event in transcript] == [
        "api.function_call.received",
        "api.function_result.received",
    ]
    assert transcript[0]["payload"]["call_id"] == "call-prior-1"
    assert transcript[0]["payload"]["trust"] == "untrusted_caller_transcript"
    assert transcript[1]["payload"]["content"] == "untrusted result"
    assert transcript[1]["payload"]["trust"] == "untrusted_caller_transcript"


@pytest.mark.parametrize("stream", [False, True], ids=["json", "sse"])
def test_openai_chat_completion_rejects_missing_required_function_call(
    workspace_tmp_path: Path, stream: bool
) -> None:
    store = RunStore(workspace_tmp_path / f"api-server-required-function-missing-{stream}.sqlite3")
    app = create_app(FixtureProvider(), SecretStr(TOKEN), store=store)
    tool = {
        "type": "function",
        "function": {"name": "lookup_record", "parameters": {"type": "object"}},
    }
    with TestClient(app) as client:
        response = client.post(
            "/v1/chat/completions",
            headers=HEADERS,
            json={
                "model": "fixture/model",
                "stream": stream,
                "tools": [tool],
                "tool_choice": "required",
                "messages": [{"role": "user", "content": "Answer without using a tool."}],
            },
        )
    if stream:
        assert response.status_code == 200
        assert "required_function_call_missing" in response.text
        assert "fixture answer" not in response.text
    else:
        assert response.status_code == 502
        assert response.json()["error"]["code"] == "required_function_call_missing"


def test_chat_completion_rejects_invalid_named_or_empty_required_tool_choice() -> None:
    with pytest.raises(ValueError, match="at least one function tool"):
        parse_chat_completion(
            {
                "model": "fixture/model",
                "tool_choice": "required",
                "messages": [{"role": "user", "content": "Go"}],
            }
        )
    with pytest.raises(ValueError, match="match a supplied function tool"):
        parse_chat_completion(
            {
                "model": "fixture/model",
                "tool_choice": {"type": "function", "function": {"name": "missing"}},
                "tools": [
                    {
                        "type": "function",
                        "function": {"name": "lookup_record", "parameters": {"type": "object"}},
                    }
                ],
                "messages": [{"role": "user", "content": "Go"}],
            }
        )


def test_openai_chat_completion_limits_named_choice_to_selected_function(
    workspace_tmp_path: Path,
) -> None:
    provider = FixtureProvider()
    provider.caller_function_call = True
    store = RunStore(workspace_tmp_path / "api-server-named-function.sqlite3")
    app = create_app(provider, SecretStr(TOKEN), store=store)
    tools = [
        {
            "type": "function",
            "function": {
                "name": name,
                "parameters": {"type": "object", "properties": {"query": {"type": "string"}}},
            },
        }
        for name in ("first_function", "selected_function")
    ]
    with TestClient(app) as client:
        response = client.post(
            "/v1/chat/completions",
            headers=HEADERS,
            json={
                "model": "fixture/model",
                "tools": tools,
                "tool_choice": {"type": "function", "function": {"name": "selected_function"}},
                "messages": [{"role": "user", "content": "Use the selected function."}],
            },
        )
    assert response.status_code == 200, response.text
    assert [item["function"]["name"] for item in provider.last_chat_tools or []] == [
        "selected_function"
    ]
    assert (
        response.json()["choices"][0]["message"]["tool_calls"][0]["function"]["name"]
        == "selected_function"
    )


def test_openai_audio_transcription_accepts_local_ogg_opus(
    workspace_tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    received: list[bytes] = []
    voice = b"OggS-bounded-voice-fixture"

    async def transcribe(audio: bytes) -> str:
        received.append(audio)
        return "local voice transcript"

    monkeypatch.setattr(api_app_module, "os", SimpleNamespace(name="nt"))
    monkeypatch.setattr(windows_speech, "transcribe_windows_ogg_opus", transcribe)
    app = create_app(
        FixtureProvider(),
        SecretStr(TOKEN),
        store=RunStore(workspace_tmp_path / "api-server-ogg-transcription.sqlite3"),
    )
    with TestClient(app) as client:
        response = client.post(
            "/v1/audio/transcriptions",
            headers=HEADERS,
            data={"model": "whisper-1", "response_format": "text"},
            files={"file": ("voice.ogg", voice, "audio/ogg")},
        )
    assert response.status_code == 200
    assert response.text == "local voice transcript"
    assert response.headers["content-type"].startswith("text/plain")
    assert received == [voice]


@pytest.mark.parametrize(
    ("filename", "media_type", "encoding"),
    [
        ("voice.mp3", "audio/mpeg", "mp3"),
        ("voice.flac", "audio/flac", "flac"),
    ],
)
def test_openai_audio_transcription_accepts_local_mp3_and_flac(
    workspace_tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    filename: str,
    media_type: str,
    encoding: str,
) -> None:
    decoded: list[tuple[bytes, str]] = []
    transcribed: list[bytes] = []
    pcm_wav = b"decoded PCM WAV fixture"

    def decode(audio: bytes, *, encoding: str) -> bytes:
        decoded.append((audio, encoding))
        return pcm_wav

    async def transcribe(audio: bytes) -> str:
        transcribed.append(audio)
        return "local voice transcript"

    monkeypatch.setattr(api_app_module, "os", SimpleNamespace(name="nt"))
    monkeypatch.setattr(windows_speech, "decode_openai_audio_to_wav", decode)
    monkeypatch.setattr(windows_speech, "transcribe_windows_wav", transcribe)
    app = create_app(
        FixtureProvider(),
        SecretStr(TOKEN),
        store=RunStore(workspace_tmp_path / f"api-server-{encoding}-transcription.sqlite3"),
    )
    source = f"{encoding} bounded file fixture".encode()
    with TestClient(app) as client:
        response = client.post(
            "/v1/audio/transcriptions",
            headers=HEADERS,
            data={"model": "whisper-1"},
            files={"file": (filename, source, media_type)},
        )
        mismatch = client.post(
            "/v1/audio/transcriptions",
            headers=HEADERS,
            data={"model": "whisper-1"},
            files={"file": (filename, source, "audio/wav")},
        )
    assert response.status_code == 200, response.text
    assert response.json() == {"text": "local voice transcript"}
    assert decoded == [(source, encoding)]
    assert transcribed == [pcm_wav]
    assert mismatch.status_code == 422
    assert mismatch.json()["error"]["code"] == "invalid_audio"


def test_openai_chat_completion_passes_and_persists_structured_output_format(
    workspace_tmp_path: Path,
) -> None:
    store = RunStore(workspace_tmp_path / "api-server-structured.sqlite3")
    provider = FixtureProvider()
    app = create_app(provider, SecretStr(TOKEN), store=store)
    response_format = {
        "type": "json_schema",
        "json_schema": {
            "name": "answer",
            "strict": True,
            "schema": {
                "type": "object",
                "properties": {"answer": {"type": "string"}},
                "required": ["answer"],
                "additionalProperties": False,
            },
        },
    }
    with TestClient(app) as client:
        response = client.post(
            "/v1/chat/completions",
            headers=HEADERS,
            json={
                "model": "fixture/model",
                "messages": [{"role": "user", "content": "Return an answer."}],
                "response_format": response_format,
            },
        )
    assert response.status_code == 200, response.text
    assert response.json()["choices"][0]["message"]["content"] == '{"answer":"fixture"}'
    assert provider.last_response_format == response_format
    run_id = response.json()["id"].removeprefix("chatcmpl-")
    run = store.get_run(run_id)
    assert run is not None
    assert run["limits"]["response_format"] == response_format


def test_chat_response_format_rejects_bad_output_and_remote_schema_refs() -> None:
    fmt = ChatResponseFormat.model_validate(
        {
            "type": "json_schema",
            "json_schema": {
                "name": "answer",
                "schema": {"type": "string"},
            },
        }
    )
    try:
        fmt.validate_content("not JSON")
    except ValueError as exc:
        assert "valid JSON" in str(exc)
    else:
        raise AssertionError("invalid JSON output was accepted")
    try:
        ChatResponseFormat.model_validate(
            {
                "type": "json_schema",
                "json_schema": {
                    "name": "answer",
                    "schema": {"$ref": "https://example.invalid/schema.json"},
                },
            }
        )
    except ValueError as exc:
        assert "local references only" in str(exc)
    else:
        raise AssertionError("remote JSON Schema reference was accepted")


def test_openai_chat_completion_accepts_one_bounded_inline_image(
    workspace_tmp_path: Path,
) -> None:
    store = RunStore(workspace_tmp_path / "api-server-image.sqlite3")
    app = create_app(VisionFixtureProvider(), SecretStr(TOKEN), store=store)
    image = png_data_url(noisy=True)
    assert len(image) > 128 * 1024
    with TestClient(app) as client:
        response = client.post(
            "/v1/chat/completions",
            headers={**HEADERS, "X-Hermes-Session-Id": "image-session"},
            json={
                "model": "fixture/model",
                "messages": [
                    {
                        "role": "user",
                        "content": [
                            {"type": "text", "text": "Describe this picture."},
                            {"type": "image_url", "image_url": {"url": image}},
                        ],
                    }
                ],
            },
        )
        assert response.status_code == 200, response.text
        run_id = response.json()["id"].removeprefix("chatcmpl-")
        run = store.get_run(run_id)
        assert run is not None
        assert store.image_data_url(run_id) == image
        assert "Describe this picture." in run["objective"]
        assert "attached separately for visual analysis" in run["objective"]
        assert image not in run["objective"]
        session_id = "api-" + hashlib.sha256(b"image-session").hexdigest()[:60]
        session = CLIChatStore(store).get(session_id)
        assert session is not None
        assert session["messages"][0]["content"] == (
            "Describe this picture.\n[One image was attached and is not retained in session text.]"
        )
        assert image not in session["messages"][0]["content"]


def test_openai_chat_completion_accepts_one_inline_pdf_without_persisting_base64(
    workspace_tmp_path: Path,
) -> None:
    store = RunStore(workspace_tmp_path / "api-server-pdf.sqlite3")
    app = create_app(VisionFixtureProvider(), SecretStr(TOKEN), store=store)
    content, data_url = pdf_data_url()
    with TestClient(app) as client:
        response = client.post(
            "/v1/chat/completions",
            headers={**HEADERS, "X-Hermes-Session-Id": "pdf-session"},
            json={
                "model": "fixture/model",
                "messages": [
                    {
                        "role": "user",
                        "content": [
                            {"type": "text", "text": "Summarize this PDF."},
                            {
                                "type": "file",
                                "file": {"filename": "report.pdf", "file_data": data_url},
                            },
                        ],
                    }
                ],
            },
        )
        assert response.status_code == 200, response.text
        run_id = response.json()["id"].removeprefix("chatcmpl-")
        run = store.get_run(run_id)
        assert run is not None
        assert store.document_attachment(run_id) == (content, "application/pdf", "report.pdf")
        assert data_url not in run["objective"]
        assert "PDF is attached separately for untrusted reference" in run["objective"]
        session_id = "api-" + hashlib.sha256(b"pdf-session").hexdigest()[:60]
        session = CLIChatStore(store).get(session_id)
        assert session is not None
        assert session["messages"][0]["content"] == (
            "Summarize this PDF.\n[One PDF was attached and is not retained in session text.]"
        )
        assert data_url not in session["messages"][0]["content"]


def test_openai_files_api_lifecycle_and_uploaded_file_id_inputs(
    workspace_tmp_path: Path,
) -> None:
    store = RunStore(workspace_tmp_path / "api-server-files.sqlite3")
    app = create_app(FixtureProvider(), SecretStr(TOKEN), store=store)
    text_content = b"Quarterly status: all services are operational."
    pdf_content, _pdf_url = pdf_data_url()
    with TestClient(app) as client:
        assert client.get("/v1/files", headers=HEADERS).status_code == 200
        assert client.post("/v1/files").status_code == 401
        invalid_purpose = client.post(
            "/v1/files",
            headers=HEADERS,
            data={"purpose": "fine-tune"},
            files={"file": ("quarterly.txt", text_content, "text/plain")},
        )
        unsupported_type = client.post(
            "/v1/files",
            headers=HEADERS,
            data={"purpose": "user_data"},
            files={"file": ("archive.zip", b"not supported", "application/zip")},
        )
        assert invalid_purpose.status_code == 400
        assert unsupported_type.status_code == 400

        uploaded_text = client.post(
            "/v1/files",
            headers=HEADERS,
            data={"purpose": "user_data"},
            files={"file": ("quarterly.txt", text_content, "text/plain")},
        )
        assert uploaded_text.status_code == 200, uploaded_text.text
        text_file = uploaded_text.json()
        assert text_file["object"] == "file"
        assert text_file["purpose"] == "user_data"
        assert text_file["filename"] == "quarterly.txt"
        assert text_file["bytes"] == len(text_content)
        assert client.get(f"/v1/files/{text_file['id']}/content", headers=HEADERS).content == (
            text_content
        )
        listed = client.get("/v1/files?purpose=user_data&order=asc", headers=HEADERS)
        assert listed.status_code == 200
        assert [item["id"] for item in listed.json()["data"]] == [text_file["id"]]

        response = client.post(
            "/v1/responses",
            headers=HEADERS,
            json={
                "model": "fixture/model",
                "input": [
                    {
                        "role": "user",
                        "content": [
                            {"type": "input_text", "text": "Summarize the report."},
                            {"type": "input_file", "file_id": text_file["id"]},
                        ],
                    }
                ],
            },
        )
        assert response.status_code == 200, response.text
        responses_run_id = response.json()["id"].removeprefix("resp-")
        assert store.document_attachment(responses_run_id) == (
            text_content,
            "text/plain",
            "quarterly.txt",
        )
        uploaded_pdf = client.post(
            "/v1/files",
            headers=HEADERS,
            data={"purpose": "user_data"},
            files={"file": ("report.pdf", pdf_content, "application/pdf")},
        )
        assert uploaded_pdf.status_code == 200, uploaded_pdf.text
        pdf_file = uploaded_pdf.json()
        completion = client.post(
            "/v1/chat/completions",
            headers=HEADERS,
            json={
                "model": "fixture/model",
                "messages": [
                    {
                        "role": "user",
                        "content": [
                            {"type": "text", "text": "Summarize this PDF."},
                            {"type": "file", "file": {"file_id": pdf_file["id"]}},
                        ],
                    }
                ],
            },
        )
        assert completion.status_code == 200, completion.text
        chat_run_id = completion.json()["id"].removeprefix("chatcmpl-")
        assert store.document_attachment(chat_run_id) == (
            pdf_content,
            "application/pdf",
            "report.pdf",
        )

        deleted = client.delete(f"/v1/files/{text_file['id']}", headers=HEADERS)
        assert deleted.json() == {
            "id": text_file["id"],
            "object": "file.deleted",
            "deleted": True,
        }
        assert client.get(f"/v1/files/{text_file['id']}", headers=HEADERS).status_code == 404
        # Each admitted run owns a managed copy of its attachment; deleting a reusable
        # upload does not erase input evidence that the run already captured.
        assert store.document_attachment(responses_run_id) == (
            text_content,
            "text/plain",
            "quarterly.txt",
        )


def test_openai_files_api_rejects_oversized_upload_without_persisting_it(
    workspace_tmp_path: Path,
) -> None:
    from xaa.storage.openai_files import MAX_OPENAI_FILE_BYTES, OpenAIFileStore

    store = RunStore(workspace_tmp_path / "api-server-files-size-limit.sqlite3")
    app = create_app(FixtureProvider(), SecretStr(TOKEN), store=store)
    oversized_content = b"x" * (MAX_OPENAI_FILE_BYTES + 1)
    with TestClient(app) as client:
        response = client.post(
            "/v1/files",
            headers=HEADERS,
            data={"purpose": "user_data"},
            files={"file": ("too-large.txt", oversized_content, "text/plain")},
        )

    assert response.status_code == 413
    assert response.json()["error"]["code"] == "file_too_large"
    assert OpenAIFileStore(store).list()["data"] == []


def test_openai_chat_completion_rejects_non_pdf_and_remote_file_inputs(
    workspace_tmp_path: Path,
) -> None:
    store = RunStore(workspace_tmp_path / "api-server-pdf-reject.sqlite3")
    app = create_app(FixtureProvider(), SecretStr(TOKEN), store=store)
    _, pdf = pdf_data_url()
    non_pdf = "data:text/plain;base64," + base64.b64encode(b"not a PDF").decode("ascii")
    with TestClient(app) as client:
        responses = [
            client.post(
                "/v1/chat/completions",
                headers=HEADERS,
                json={
                    "model": "fixture/model",
                    "messages": [
                        {
                            "role": "user",
                            "content": [
                                {
                                    "type": "file",
                                    "file": {"filename": "report.txt", "file_data": non_pdf},
                                }
                            ],
                        }
                    ],
                },
            ),
            client.post(
                "/v1/chat/completions",
                headers=HEADERS,
                json={
                    "model": "fixture/model",
                    "messages": [
                        {
                            "role": "user",
                            "content": [
                                {
                                    "type": "file",
                                    "file": {
                                        "filename": "report.pdf",
                                        "file_data": "https://example.com/report.pdf",
                                    },
                                }
                            ],
                        }
                    ],
                },
            ),
            client.post(
                "/v1/chat/completions",
                headers=HEADERS,
                json={
                    "model": "fixture/model",
                    "messages": [
                        {
                            "role": "user",
                            "content": [
                                {
                                    "type": "file",
                                    "file": {"filename": "report.pdf", "file_data": pdf},
                                }
                            ],
                        },
                        {"role": "user", "content": "Follow up."},
                    ],
                },
            ),
        ]
        assert all(response.status_code == 400 for response in responses)
        with store.connection() as connection:
            assert connection.execute("SELECT count(*) FROM runs").fetchone()[0] == 0


def test_openai_chat_completion_rejects_remote_and_unscoped_images(
    workspace_tmp_path: Path,
) -> None:
    store = RunStore(workspace_tmp_path / "api-server-image-reject.sqlite3")
    app = create_app(VisionFixtureProvider(), SecretStr(TOKEN), store=store)
    with TestClient(app) as client:
        remote = client.post(
            "/v1/chat/completions",
            headers=HEADERS,
            json={
                "model": "fixture/model",
                "messages": [
                    {
                        "role": "user",
                        "content": [
                            {
                                "type": "image_url",
                                "image_url": {"url": "https://example.com/image.png"},
                            }
                        ],
                    }
                ],
            },
        )
        historical = client.post(
            "/v1/chat/completions",
            headers=HEADERS,
            json={
                "model": "fixture/model",
                "messages": [
                    {
                        "role": "user",
                        "content": [{"type": "image_url", "image_url": {"url": png_data_url()}}],
                    },
                    {"role": "user", "content": "Follow up."},
                ],
            },
        )
        duplicate = client.post(
            "/v1/chat/completions",
            headers=HEADERS,
            json={
                "model": "fixture/model",
                "messages": [
                    {
                        "role": "user",
                        "content": [
                            {"type": "image_url", "image_url": {"url": png_data_url()}},
                            {"type": "image_url", "image_url": {"url": png_data_url()}},
                        ],
                    }
                ],
            },
        )
        assert remote.status_code == 400
        assert historical.status_code == 400
        assert duplicate.status_code == 400
        with store.connection() as connection:
            assert connection.execute("SELECT count(*) FROM runs").fetchone()[0] == 0


def test_openai_chat_completion_requires_vision_capability(
    workspace_tmp_path: Path,
) -> None:
    store = RunStore(workspace_tmp_path / "api-server-image-capability.sqlite3")
    app = create_app(FixtureProvider(), SecretStr(TOKEN), store=store)
    with TestClient(app) as client:
        response = client.post(
            "/v1/chat/completions",
            headers=HEADERS,
            json={
                "model": "fixture/model",
                "messages": [
                    {
                        "role": "user",
                        "content": [{"type": "image_url", "image_url": {"url": png_data_url()}}],
                    }
                ],
            },
        )
        assert response.status_code == 409
        assert "vision support" in response.json()["error"]["message"]
        with store.connection() as connection:
            assert connection.execute("SELECT count(*) FROM runs").fetchone()[0] == 0


def test_openai_chat_completion_stream_is_valid_sse(workspace_tmp_path: Path) -> None:
    app = create_app(
        FixtureProvider(),
        SecretStr(TOKEN),
        store=RunStore(workspace_tmp_path / "api-server-stream.sqlite3"),
        stream_responses=True,
    )
    with TestClient(app) as client:
        response = client.post(
            "/v1/chat/completions",
            headers=HEADERS,
            json={
                "model": "fixture/model",
                "stream": True,
                "messages": [{"role": "user", "content": "Say hello."}],
            },
        )
        assert response.status_code == 200, response.text
        assert response.headers["content-type"].startswith("text/event-stream")
        assert response.headers["x-xaa-run-id"]
        assert '"content": "hello"' in response.text
        assert '"content": " world"' in response.text
        assert '"finish_reason": "stop"' in response.text
        assert '"candidate_requires_owner_review": true' in response.text
        assert "data: [DONE]" in response.text


def test_openai_chat_completion_blocks_unrequested_tool_call(
    workspace_tmp_path: Path,
) -> None:
    provider = FixtureProvider()
    provider.unexpected_tool_call = True
    store = RunStore(workspace_tmp_path / "api-server-unrequested-tool.sqlite3")
    app = create_app(provider, SecretStr(TOKEN), store=store)

    with TestClient(app) as client:
        response = client.post(
            "/v1/chat/completions",
            headers=HEADERS,
            json={
                "model": "fixture/model",
                "messages": [{"role": "user", "content": "Say hello."}],
            },
        )

    assert response.status_code == 502
    assert response.json()["error"]["code"] == "blocked"
    run_id = response.json()["error"]["run_id"]
    run = store.get_run(run_id)
    assert run is not None
    assert run["state"] == "blocked"
    events = store.list_events(run_id)
    assert any(
        event["event_type"] == "run.state_changed"
        and event["payload"].get("reason") == "tool_call_not_allowed_for_text_api"
        for event in events
    )
    assert provider.last_chat_tools == []
    assert not any(event["event_type"].startswith("tool.") for event in events)


@pytest.mark.parametrize(
    ("endpoint_path", "request_body", "first_delta", "second_delta", "terminal_marker"),
    [
        (
            "/v1/chat/completions",
            {
                "model": "fixture/model",
                "stream": True,
                "stream_options": {"include_usage": True},
                "messages": [{"role": "user", "content": "Say hello."}],
            },
            '"content": "hello"',
            '"content": " world"',
            '"finish_reason": "stop"',
        ),
        (
            "/v1/responses",
            {"model": "fixture/model", "stream": True, "input": "Say hello."},
            '"delta": "hello"',
            '"delta": " world"',
            "event: response.completed",
        ),
    ],
    ids=["chat-completions", "responses"],
)
def test_openai_text_stream_delivers_before_run_finishes(
    workspace_tmp_path: Path,
    endpoint_path: str,
    request_body: dict[str, Any],
    first_delta: str,
    second_delta: str,
    terminal_marker: str,
) -> None:
    provider = FixtureProvider()
    delta_emitted = threading.Event()
    provider.stream_gate = delta_emitted
    store = RunStore(workspace_tmp_path / "api-server-live-stream.sqlite3")
    app = create_app(
        provider,
        SecretStr(TOKEN),
        store=store,
    )
    observed_run_ids: list[str] = []
    with TestClient(app) as client:
        del client

        async def read_live_response() -> list[str]:
            body = json.dumps(request_body).encode()

            async def receive() -> dict[str, Any]:
                return {"type": "http.request", "body": body, "more_body": False}

            request = Request(
                {
                    "type": "http",
                    "asgi": {"version": "3.0"},
                    "http_version": "1.1",
                    "method": "POST",
                    "scheme": "http",
                    "path": endpoint_path,
                    "raw_path": endpoint_path.encode(),
                    "query_string": b"",
                    "headers": [
                        (b"authorization", f"Bearer {TOKEN}".encode()),
                        (b"content-type", b"application/json"),
                    ],
                    "server": ("testserver", 80),
                    "client": ("testclient", 123),
                },
                receive,
            )
            route = next(
                route for route in app.routes if getattr(route, "path", None) == endpoint_path
            )
            response = await route.endpoint(request, None)
            run_id = response.headers["X-XAA-Run-Id"]
            observed_run_ids.append(run_id)
            frames: list[str] = [await anext(response.body_iterator)]
            assert await asyncio.to_thread(delta_emitted.wait, 5), (
                f"Provider emitted no content; events={store.public_events(run_id)}"
            )
            while not any(first_delta in frame for frame in frames):
                try:
                    frames.append(await asyncio.wait_for(anext(response.body_iterator), timeout=5))
                except TimeoutError as exc:
                    raise AssertionError(
                        f"No live delta; persisted events: {store.public_events(run_id)}"
                    ) from exc
            assert provider.last_stream_tools == []
            run_before_finish = store.get_run(run_id)
            assert run_before_finish is not None
            assert run_before_finish["state"] not in {
                "completed",
                "verifying",
                "failed",
                "cancelled",
                "blocked",
            }
            async for frame in response.body_iterator:
                frames.append(frame)
            return frames

        frames = asyncio.run(read_live_response())
        assert any(second_delta in frame for frame in frames)
        assert any(terminal_marker in frame for frame in frames)
        if endpoint_path == "/v1/chat/completions":
            assert frames[-1] == "data: [DONE]\n\n"
            chat_chunks = [
                json.loads(frame.removeprefix("data: ").strip())
                for frame in frames
                if frame.startswith("data: {")
            ]
            usage_frame = next(frame for frame in frames if '"choices": []' in frame)
            assert frames[-2] == usage_frame
            usage_payload = json.loads(usage_frame.removeprefix("data: ").strip())
            assert all("usage" in chunk and chunk["usage"] is None for chunk in chat_chunks[:-1])
            assert usage_payload["usage"] == {
                "prompt_tokens": 3,
                "completion_tokens": 2,
                "total_tokens": 5,
            }


def test_openai_stream_reports_when_usage_is_unmeasured(workspace_tmp_path: Path) -> None:
    provider = FixtureProvider()
    provider.omit_usage = True
    app = create_app(
        provider,
        SecretStr(TOKEN),
        store=RunStore(workspace_tmp_path / "api-server-unmeasured-stream-usage.sqlite3"),
    )
    with TestClient(app) as client:
        response = client.post(
            "/v1/chat/completions",
            headers=HEADERS,
            json={
                "model": "fixture/model",
                "stream": True,
                "stream_options": {"include_usage": True},
                "messages": [{"role": "user", "content": "Say hello."}],
            },
        )
    assert response.status_code == 200
    chunks = [
        json.loads(frame.removeprefix("data: ").strip())
        for frame in response.text.split("\n\n")
        if frame.startswith("data: {")
    ]
    usage_chunk = next(chunk for chunk in chunks if chunk["choices"] == [])
    assert usage_chunk["usage"] is None
    assert usage_chunk["xaa"] == {"usage_complete": False, "unmeasured_calls": 1}


def test_openai_chat_completion_restores_hashed_hermes_session_history(
    workspace_tmp_path: Path,
) -> None:
    store = RunStore(workspace_tmp_path / "api-server-session.sqlite3")
    app = create_app(FixtureProvider(), SecretStr(TOKEN), store=store)
    with TestClient(app) as client:
        headers = {
            **HEADERS,
            "X-Hermes-Session-Id": "external-session-123",
            "Idempotency-Key": "session-first-turn",
        }
        first_body = {
            "model": "fixture/model",
            "messages": [{"role": "user", "content": "Remember this first question."}],
        }
        first = client.post(
            "/v1/chat/completions",
            headers=headers,
            json=first_body,
        )
        assert first.status_code == 200, first.text
        assert first.headers["x-hermes-session-id"] == "external-session-123"
        retry = client.post("/v1/chat/completions", headers=headers, json=first_body)
        assert retry.status_code == 200, retry.text
        assert retry.json()["id"] == first.json()["id"]
        second = client.post(
            "/v1/chat/completions",
            headers={key: value for key, value in headers.items() if key != "Idempotency-Key"},
            json={
                "model": "fixture/model",
                "messages": [{"role": "user", "content": "Now answer a follow-up."}],
            },
        )
        assert second.status_code == 200, second.text
        second_run_id = second.json()["id"].removeprefix("chatcmpl-")
        with store.connection() as connection:
            history = connection.execute(
                "SELECT role,content FROM messages ORDER BY sequence"
            ).fetchall()
            objective = connection.execute(
                "SELECT objective FROM runs WHERE id=?", (second_run_id,)
            ).fetchone()["objective"]
            session_rows = connection.execute("SELECT id FROM sessions").fetchall()
        assert [row["role"] for row in history] == ["user", "assistant", "user", "assistant"]
        assert "Remember this first question." in objective
        assert "hello world" in objective
        assert "external-session-123" not in session_rows[0]["id"]


def test_openai_chat_completion_rejects_invalid_hermes_session_id(
    workspace_tmp_path: Path,
) -> None:
    app = create_app(
        FixtureProvider(),
        SecretStr(TOKEN),
        store=RunStore(workspace_tmp_path / "api-server-session-validation.sqlite3"),
    )
    with TestClient(app) as client:
        response = client.post(
            "/v1/chat/completions",
            headers={**HEADERS, "X-Hermes-Session-Id": "bad identifier"},
            json={
                "model": "fixture/model",
                "messages": [{"role": "user", "content": "Hi."}],
            },
        )
        assert response.status_code == 400
        assert response.json()["error"]["code"] == "invalid_request"


def test_openai_responses_runs_through_coordinator_and_requires_review(
    workspace_tmp_path: Path,
) -> None:
    store = RunStore(workspace_tmp_path / "api-server-responses.sqlite3")
    app = create_app(FixtureProvider(), SecretStr(TOKEN), store=store)
    with TestClient(app) as client:
        headers = {**HEADERS, "Idempotency-Key": "response-text-request"}
        body = {
            "model": "fixture/model",
            "instructions": "Keep the answer short.",
            "input": "Say hello.",
        }
        response = client.post(
            "/v1/responses",
            headers=headers,
            json=body,
        )
        assert response.status_code == 200, response.text
        payload = response.json()
        assert payload["object"] == "response"
        assert payload["status"] == "completed"
        assert payload["output"][0]["content"][0]["text"] == "hello world"
        assert payload["xaa"]["candidate_requires_owner_review"] is True
        retry = client.post("/v1/responses", headers=headers, json=body)
        assert retry.status_code == 200, retry.text
        assert retry.json()["id"] == payload["id"]
        retrieved = client.get(f"/v1/responses/{payload['id']}", headers=HEADERS)
        assert retrieved.status_code == 200, retrieved.text
        assert retrieved.json()["id"] == payload["id"]
        assert retrieved.json()["status"] == "completed"
        assert retrieved.json()["model"] == "fixture/model"
        assert retrieved.json()["output"][0]["content"][0]["text"] == "hello world"
        assert retrieved.json()["xaa"]["candidate_requires_owner_review"] is True
        run_id = payload["xaa"]["run_id"]
        run = store.get_run(run_id)
        assert run is not None
        assert run["mode"] == "observe"
        with store.connection() as connection:
            objective = connection.execute(
                "SELECT objective FROM runs WHERE id=?", (run_id,)
            ).fetchone()["objective"]
        assert "Keep the answer short." in objective


def test_responses_temperature_is_forwarded_and_persisted(workspace_tmp_path: Path) -> None:
    provider = FixtureProvider()
    store = RunStore(workspace_tmp_path / "api-server-responses-temperature.sqlite3")
    app = create_app(provider, SecretStr(TOKEN), store=store)
    with TestClient(app) as client:
        response = client.post(
            "/v1/responses",
            headers=HEADERS,
            json={
                "model": "fixture/model",
                "input": "Say hello.",
                "temperature": 0.75,
                "top_p": 0.6,
            },
        )
    assert response.status_code == 200, response.text
    run = store.get_run(response.json()["xaa"]["run_id"])
    assert run is not None
    assert run["limits"]["temperature"] == 0.75
    assert run["limits"]["top_p"] == 0.6
    assert provider.last_temperature == 0.75
    assert provider.last_top_p == 0.6


def test_openai_responses_chains_retained_text_turns(
    workspace_tmp_path: Path,
) -> None:
    store = RunStore(workspace_tmp_path / "api-server-responses-chain.sqlite3")
    app = create_app(FixtureProvider(), SecretStr(TOKEN), store=store)
    with TestClient(app) as client:
        first = client.post(
            "/v1/responses",
            headers=HEADERS,
            json={"model": "fixture/model", "input": "Remember the code word: amber."},
        )
        assert first.status_code == 200, first.text
        first_payload = first.json()
        assert len(first_payload["id"].split("-")) >= 3

        second = client.post(
            "/v1/responses",
            headers=HEADERS,
            json={
                "model": "fixture/model",
                "previous_response_id": first_payload["id"],
                "input": "What was the code word?",
            },
        )
        assert second.status_code == 200, second.text
        second_run_id = second.json()["xaa"]["run_id"]
        with store.connection() as connection:
            objective = connection.execute(
                "SELECT objective FROM runs WHERE id=?", (second_run_id,)
            ).fetchone()["objective"]
            messages = connection.execute(
                "SELECT role,content FROM messages ORDER BY sequence"
            ).fetchall()
        assert "Remember the code word: amber." in objective
        assert "hello world" in objective
        assert "What was the code word?" in objective
        assert [item["role"] for item in messages] == [
            "user",
            "assistant",
            "user",
            "assistant",
        ]


def test_openai_responses_rejects_expired_or_wrong_scope_chain(
    workspace_tmp_path: Path,
) -> None:
    app = create_app(
        FixtureProvider(),
        SecretStr(TOKEN),
        store=RunStore(workspace_tmp_path / "api-server-responses-chain-validation.sqlite3"),
    )
    with TestClient(app) as client:
        missing = client.post(
            "/v1/responses",
            headers=HEADERS,
            json={
                "model": "fixture/model",
                "previous_response_id": "resp-00000000000000000000000000000000-00000000-0000-0000-0000-000000000000",
                "input": "Continue.",
            },
        )
        assert missing.status_code == 400
        assert missing.json()["error"]["code"] == "invalid_request"


def test_openai_responses_retrieval_requires_auth_and_a_response_id(
    workspace_tmp_path: Path,
) -> None:
    app = create_app(
        FixtureProvider(),
        SecretStr(TOKEN),
        store=RunStore(workspace_tmp_path / "api-server-responses-retrieval-validation.sqlite3"),
    )
    with TestClient(app) as client:
        assert (
            client.get("/v1/responses/resp-00000000-0000-0000-0000-000000000000").status_code == 401
        )
        missing = client.get(
            "/v1/responses/resp-00000000-0000-0000-0000-000000000000", headers=HEADERS
        )
        assert missing.status_code == 404
        assert missing.json()["error"]["code"] == "response_not_found"


def test_openai_responses_deletion_revokes_retrieval_and_chaining(
    workspace_tmp_path: Path,
) -> None:
    store = RunStore(workspace_tmp_path / "api-server-responses-delete.sqlite3")
    app = create_app(FixtureProvider(), SecretStr(TOKEN), store=store)
    with TestClient(app) as client:
        created = client.post(
            "/v1/responses",
            headers=HEADERS,
            json={"model": "fixture/model", "input": "Keep this response."},
        )
        assert created.status_code == 200, created.text
        response_id = created.json()["id"]

        unauthorized = client.delete(f"/v1/responses/{response_id}")
        assert unauthorized.status_code == 401
        deleted = client.delete(f"/v1/responses/{response_id}", headers=HEADERS)
        assert deleted.status_code == 200, deleted.text
        assert deleted.json() == {
            "id": response_id,
            "object": "response.deleted",
            "deleted": True,
        }
        assert client.get(f"/v1/responses/{response_id}", headers=HEADERS).status_code == 404
        chained = client.post(
            "/v1/responses",
            headers=HEADERS,
            json={
                "model": "fixture/model",
                "previous_response_id": response_id,
                "input": "Continue.",
            },
        )
        assert chained.status_code == 400
        unknown = client.delete(
            "/v1/responses/resp-00000000-0000-0000-0000-000000000000", headers=HEADERS
        )
        assert unknown.status_code == 404


def test_openai_responses_stream_uses_response_event_framing(
    workspace_tmp_path: Path,
) -> None:
    app = create_app(
        FixtureProvider(),
        SecretStr(TOKEN),
        store=RunStore(workspace_tmp_path / "api-server-responses-stream.sqlite3"),
        stream_responses=True,
    )
    with TestClient(app) as client:
        response = client.post(
            "/v1/responses",
            headers=HEADERS,
            json={
                "model": "fixture/model",
                "input": [{"role": "user", "content": "Say hello."}],
                "stream": True,
            },
        )
        assert response.status_code == 200, response.text
        assert response.headers["content-type"].startswith("text/event-stream")
        assert "event: response.created" in response.text
        assert '"type": "response.output_text.delta"' in response.text
        assert '"delta": "hello"' in response.text
        assert '"delta": " world"' in response.text
        assert "event: response.completed" in response.text
        assert '"candidate_requires_owner_review": true' in response.text


def test_openai_responses_applies_bounded_structured_output(
    workspace_tmp_path: Path,
) -> None:
    provider = FixtureProvider()
    store = RunStore(workspace_tmp_path / "api-server-responses-structured.sqlite3")
    app = create_app(provider, SecretStr(TOKEN), store=store)
    schema = {
        "type": "object",
        "properties": {"answer": {"type": "string"}},
        "required": ["answer"],
        "additionalProperties": False,
    }
    body = {
        "model": "fixture/model",
        "input": "Return a short JSON answer.",
        "text": {
            "format": {
                "type": "json_schema",
                "name": "answer",
                "strict": True,
                "schema": schema,
            }
        },
    }
    with TestClient(app) as client:
        response = client.post("/v1/responses", headers=HEADERS, json=body)
        assert response.status_code == 200, response.text
        payload = response.json()
        assert payload["output"][0]["content"][0]["text"] == '{"answer":"fixture"}'
        assert provider.last_response_format == {
            "type": "json_schema",
            "json_schema": {"name": "answer", "strict": True, "schema": schema},
        }
        retrieved = client.get(f"/v1/responses/{payload['id']}", headers=HEADERS)
        assert retrieved.status_code == 200, retrieved.text
        assert retrieved.json()["output"][0]["content"][0]["text"] == '{"answer":"fixture"}'


def test_openai_responses_streams_and_rejects_structured_output_failures(
    workspace_tmp_path: Path,
) -> None:
    schema = {"type": "object", "properties": {"answer": {"type": "string"}}}
    valid_provider = FixtureProvider()
    valid_app = create_app(
        valid_provider,
        SecretStr(TOKEN),
        store=RunStore(workspace_tmp_path / "api-server-responses-structured-stream.sqlite3"),
        stream_responses=True,
    )
    with TestClient(valid_app) as client:
        response = client.post(
            "/v1/responses",
            headers=HEADERS,
            json={
                "model": "fixture/model",
                "input": "Return JSON.",
                "text": {"format": {"type": "json_object"}},
                "stream": True,
            },
        )
        assert response.status_code == 200, response.text
        assert '"delta": "{\\"answer\\":\\"fixture\\"}"' in response.text
        assert "event: response.completed" in response.text

    invalid_provider = FixtureProvider()
    invalid_provider.invalid_structured_output = True
    invalid_app = create_app(
        invalid_provider,
        SecretStr(TOKEN),
        store=RunStore(workspace_tmp_path / "api-server-responses-invalid-structured.sqlite3"),
        stream_responses=True,
    )
    with TestClient(invalid_app) as client:
        response = client.post(
            "/v1/responses",
            headers=HEADERS,
            json={
                "model": "fixture/model",
                "input": "Return JSON.",
                "text": {
                    "format": {
                        "type": "json_schema",
                        "name": "answer",
                        "schema": schema,
                    }
                },
                "stream": True,
            },
        )
        assert response.status_code == 200, response.text
        assert "event: response.failed" in response.text
        assert '"code": "invalid_response_format"' in response.text
        assert "event: response.output_text.delta" not in response.text


def test_openai_responses_rejects_remote_structured_output_schema(
    workspace_tmp_path: Path,
) -> None:
    app = create_app(
        FixtureProvider(),
        SecretStr(TOKEN),
        store=RunStore(workspace_tmp_path / "api-server-responses-structured-reject.sqlite3"),
    )
    with TestClient(app) as client:
        response = client.post(
            "/v1/responses",
            headers=HEADERS,
            json={
                "model": "fixture/model",
                "input": "Return JSON.",
                "text": {
                    "format": {
                        "type": "json_schema",
                        "name": "answer",
                        "schema": {"$ref": "https://example.invalid/schema.json"},
                    }
                },
            },
        )
        assert response.status_code == 400
        assert "local references only" in response.json()["error"]["message"]


def test_openai_responses_accepts_one_inline_input_image(
    workspace_tmp_path: Path,
) -> None:
    store = RunStore(workspace_tmp_path / "api-server-responses-image.sqlite3")
    app = create_app(VisionFixtureProvider(), SecretStr(TOKEN), store=store)
    image = png_data_url(noisy=True)
    assert len(image) > 128 * 1024
    with TestClient(app) as client:
        response = client.post(
            "/v1/responses",
            headers=HEADERS,
            json={
                "model": "fixture/model",
                "input": [
                    {
                        "role": "user",
                        "content": [
                            {"type": "input_text", "text": "Describe this picture."},
                            {"type": "input_image", "image_url": image, "detail": "auto"},
                        ],
                    }
                ],
            },
        )
        assert response.status_code == 200, response.text
        response_id = response.json()["id"]
        run_id = response_id.removeprefix("resp-")
        retrieved = client.get(f"/v1/responses/{response_id}", headers=HEADERS)
        assert retrieved.status_code == 200, retrieved.text
        assert retrieved.json()["id"] == response_id
        run = store.get_run(run_id)
        assert run is not None
        assert store.image_data_url(run_id) == image
        assert "Describe this picture." in run["objective"]
        assert "attached separately for visual analysis" in run["objective"]
        assert image not in run["objective"]
        with store.connection() as connection:
            assert connection.execute("SELECT count(*) FROM sessions").fetchone()[0] == 0


def test_openai_responses_accepts_one_inline_document_as_untrusted_input(
    workspace_tmp_path: Path,
) -> None:
    store = RunStore(workspace_tmp_path / "api-server-responses-document.sqlite3")
    provider = FixtureProvider()
    app = create_app(provider, SecretStr(TOKEN), store=store)
    content = b"Quarterly status: all services are operational."
    data_url = "data:text/plain;base64," + base64.b64encode(content).decode("ascii")
    with TestClient(app) as client:
        response = client.post(
            "/v1/responses",
            headers=HEADERS,
            json={
                "model": "fixture/model",
                "input": [
                    {
                        "role": "user",
                        "content": [
                            {"type": "input_text", "text": "Summarize this report."},
                            {
                                "type": "input_file",
                                "filename": "quarterly.txt",
                                "file_data": data_url,
                            },
                        ],
                    }
                ],
            },
        )
        assert response.status_code == 200, response.text
        run_id = response.json()["id"].removeprefix("resp-")
        run = store.get_run(run_id)
        assert run is not None
        assert store.document_attachment(run_id) == (content, "text/plain", "quarterly.txt")
        assert store.document_text(run_id) == content.decode()
        assert data_url not in run["objective"]
        assert "document is attached separately" in run["objective"]
        assert provider.last_chat_messages is not None
        provider_context = "\n".join(
            str(message.get("content", "")) for message in provider.last_chat_messages
        )
        assert "BEGIN UNTRUSTED DOCUMENT" in provider_context
        assert content.decode() in provider_context
        with store.connection() as connection:
            assert connection.execute("SELECT count(*) FROM sessions").fetchone()[0] == 0


def test_openai_responses_rejects_remote_unscoped_and_multiple_inline_files(
    workspace_tmp_path: Path,
) -> None:
    store = RunStore(workspace_tmp_path / "api-server-responses-file-reject.sqlite3")
    app = create_app(FixtureProvider(), SecretStr(TOKEN), store=store)
    data_url = "data:text/plain;base64," + base64.b64encode(b"safe file").decode("ascii")
    file_part = {"type": "input_file", "filename": "report.txt", "file_data": data_url}
    with TestClient(app) as client:
        remote = client.post(
            "/v1/responses",
            headers=HEADERS,
            json={
                "model": "fixture/model",
                "input": [
                    {
                        "role": "user",
                        "content": [
                            {
                                "type": "input_file",
                                "filename": "report.txt",
                                "file_data": "https://example.com/report.txt",
                            }
                        ],
                    }
                ],
            },
        )
        malformed = client.post(
            "/v1/responses",
            headers=HEADERS,
            json={
                "model": "fixture/model",
                "input": [
                    {
                        "role": "user",
                        "content": [
                            {
                                "type": "input_file",
                                "filename": "report.txt",
                                "file_data": "data:text/plain;base64,%%%",
                            }
                        ],
                    }
                ],
            },
        )
        oversized_data_url = "data:text/plain;base64," + base64.b64encode(
            b"x" * (4 * 1024 * 1024 + 1)
        ).decode("ascii")
        oversized = client.post(
            "/v1/responses",
            headers=HEADERS,
            json={
                "model": "fixture/model",
                "input": [
                    {
                        "role": "user",
                        "content": [
                            {
                                "type": "input_file",
                                "filename": "oversized.txt",
                                "file_data": oversized_data_url,
                            }
                        ],
                    }
                ],
            },
        )
        historical = client.post(
            "/v1/responses",
            headers=HEADERS,
            json={
                "model": "fixture/model",
                "input": [
                    {"role": "user", "content": [file_part]},
                    {"role": "user", "content": "Follow up."},
                ],
            },
        )
        duplicate = client.post(
            "/v1/responses",
            headers=HEADERS,
            json={
                "model": "fixture/model",
                "input": [
                    {"role": "user", "content": [file_part, file_part]},
                ],
            },
        )
        mixed = client.post(
            "/v1/responses",
            headers=HEADERS,
            json={
                "model": "fixture/model",
                "input": [
                    {
                        "role": "user",
                        "content": [
                            file_part,
                            {"type": "input_image", "image_url": png_data_url()},
                        ],
                    }
                ],
            },
        )
        assert remote.status_code == 400
        assert malformed.status_code == 400
        assert oversized.status_code == 400
        assert historical.status_code == 400
        assert duplicate.status_code == 400
        assert mixed.status_code == 400
        with store.connection() as connection:
            assert connection.execute("SELECT count(*) FROM runs").fetchone()[0] == 0


def test_openai_responses_rejects_remote_historical_and_chained_images(
    workspace_tmp_path: Path,
) -> None:
    store = RunStore(workspace_tmp_path / "api-server-responses-image-reject.sqlite3")
    app = create_app(VisionFixtureProvider(), SecretStr(TOKEN), store=store)
    with TestClient(app) as client:
        remote = client.post(
            "/v1/responses",
            headers=HEADERS,
            json={
                "model": "fixture/model",
                "input": [
                    {
                        "role": "user",
                        "content": [
                            {"type": "input_image", "image_url": "https://example.com/x.png"}
                        ],
                    }
                ],
            },
        )
        historical = client.post(
            "/v1/responses",
            headers=HEADERS,
            json={
                "model": "fixture/model",
                "input": [
                    {
                        "role": "user",
                        "content": [{"type": "input_image", "image_url": png_data_url()}],
                    },
                    {"role": "user", "content": "Follow up."},
                ],
            },
        )
        duplicate = client.post(
            "/v1/responses",
            headers=HEADERS,
            json={
                "model": "fixture/model",
                "input": [
                    {
                        "role": "user",
                        "content": [
                            {"type": "input_image", "image_url": png_data_url()},
                            {"type": "input_image", "image_url": png_data_url()},
                        ],
                    }
                ],
            },
        )
        unsupported_detail = client.post(
            "/v1/responses",
            headers=HEADERS,
            json={
                "model": "fixture/model",
                "input": [
                    {
                        "role": "user",
                        "content": [
                            {
                                "type": "input_image",
                                "image_url": png_data_url(),
                                "detail": "high",
                            }
                        ],
                    }
                ],
            },
        )
        chained = client.post(
            "/v1/responses",
            headers=HEADERS,
            json={
                "model": "fixture/model",
                "previous_response_id": "resp-00000000000000000000000000000000-00000000-0000-0000-0000-000000000000",
                "input": [
                    {
                        "role": "user",
                        "content": [{"type": "input_image", "image_url": png_data_url()}],
                    }
                ],
            },
        )
        assert remote.status_code == 400
        assert historical.status_code == 400
        assert duplicate.status_code == 400
        assert unsupported_detail.status_code == 400
        assert chained.status_code == 400
        with store.connection() as connection:
            assert connection.execute("SELECT count(*) FROM runs").fetchone()[0] == 0


def test_openai_responses_requires_vision_capability_for_images(
    workspace_tmp_path: Path,
) -> None:
    store = RunStore(workspace_tmp_path / "api-server-responses-image-capability.sqlite3")
    app = create_app(FixtureProvider(), SecretStr(TOKEN), store=store)
    with TestClient(app) as client:
        response = client.post(
            "/v1/responses",
            headers=HEADERS,
            json={
                "model": "fixture/model",
                "input": [
                    {
                        "role": "user",
                        "content": [{"type": "input_image", "image_url": png_data_url()}],
                    }
                ],
            },
        )
        assert response.status_code == 409
        assert "vision support" in response.json()["error"]["message"]
        with store.connection() as connection:
            assert connection.execute("SELECT count(*) FROM runs").fetchone()[0] == 0


def test_api_sse_selects_only_final_inference_deltas() -> None:
    events = [
        {
            "event_type": "model.delta",
            "payload": {"inference_id": "draft", "text": "provisional "},
        },
        {
            "event_type": "model.delta",
            "payload": {"inference_id": "final", "text": "verified "},
        },
        {
            "event_type": "model.delta",
            "payload": {"inference_id": "final", "text": "candidate"},
        },
    ]
    assert stream_text_for_inference(events, "final", "verified candidate") == [
        "verified ",
        "candidate",
    ]


def test_openai_responses_rejects_invalid_tools_and_input_types(
    workspace_tmp_path: Path,
) -> None:
    app = create_app(
        FixtureProvider(),
        SecretStr(TOKEN),
        store=RunStore(workspace_tmp_path / "api-server-responses-validation.sqlite3"),
    )
    with TestClient(app) as client:
        base = {"model": "fixture/model", "input": "Hi."}
        tools = client.post(
            "/v1/responses",
            headers=HEADERS,
            json={**base, "tools": [{"type": "shell", "name": "run"}]},
        )
        media = client.post(
            "/v1/responses",
            headers=HEADERS,
            json={
                "model": "fixture/model",
                "input": [{"role": "user", "content": [{"type": "input_image"}]}],
            },
        )
        session = client.post(
            "/v1/responses",
            headers={**HEADERS, "X-Hermes-Session-Id": "not-supported-here"},
            json=base,
        )
        assert tools.status_code == 400
        assert media.status_code == 400
        assert session.status_code == 400


@pytest.mark.parametrize("stream", [False, True], ids=["json", "sse"])
@pytest.mark.parametrize(
    "tool_choice",
    ["auto", "required", {"type": "function", "name": "lookup_record"}],
    ids=["auto", "required", "named"],
)
def test_openai_responses_hands_function_calls_back_to_caller(
    workspace_tmp_path: Path,
    stream: bool,
    tool_choice: str | dict[str, Any],
) -> None:
    provider = FixtureProvider()
    provider.caller_function_call = True
    choice_id = tool_choice if isinstance(tool_choice, str) else "named"
    store = RunStore(
        workspace_tmp_path / f"api-server-responses-function-{stream}-{choice_id}.sqlite3"
    )
    app = create_app(provider, SecretStr(TOKEN), store=store)
    tool = {
        "type": "function",
        "name": "lookup_record",
        "description": "Look up one fixture record.",
        "parameters": {
            "type": "object",
            "properties": {"query": {"type": "string"}},
            "required": ["query"],
            "additionalProperties": False,
        },
    }
    with TestClient(app) as client:
        response = client.post(
            "/v1/responses",
            headers=HEADERS,
            json={
                "model": "fixture/model",
                "input": "Find the fixture.",
                "tools": [tool],
                "tool_choice": tool_choice,
                "stream": stream,
            },
        )
        retrieved = (
            client.get(f"/v1/responses/{response.json()['id']}", headers=HEADERS)
            if not stream and response.status_code == 200
            else None
        )
    assert response.status_code == 200, response.text
    run_id = response.headers.get("x-xaa-run-id")
    assert run_id
    events = store.list_events(run_id)
    assert any(
        event["event_type"] == "run.state_changed"
        and event["payload"].get("reason") == "caller_function_handoff"
        for event in events
    )
    proposals = [event for event in events if event["event_type"] == "api.function_call.proposed"]
    assert len(proposals) == 1
    assert proposals[0]["payload"] == {
        "call_id": "call-fixture-1",
        "function": "lookup_record",
        "arguments": '{"query":"fixture"}',
        "execution": "caller_owned",
        "validation": "caller_json_schema",
    }
    assert not any(event["event_type"].startswith("tool.") for event in events)
    if stream:
        assert response.headers["content-type"].startswith("text/event-stream")
        assert '"type": "response.function_call_arguments.delta"' in response.text
        assert '"type": "response.function_call_arguments.done"' in response.text
        assert '"caller_function_handoff": true' in response.text
        assert '"type": "function_call"' in response.text
    else:
        payload = response.json()
        assert payload["status"] == "completed"
        assert payload["output"] == [
            {
                "id": "fc-call-fixture-1",
                "type": "function_call",
                "status": "completed",
                "call_id": "call-fixture-1",
                "name": "lookup_record",
                "arguments": '{"query":"fixture"}',
            }
        ]
        assert payload["xaa"]["caller_function_handoff"] is True
        assert retrieved is not None
        assert retrieved.status_code == 200
        assert retrieved.json()["output"] == payload["output"]


def test_openai_responses_records_untrusted_function_call_transcript(
    workspace_tmp_path: Path,
) -> None:
    provider = FixtureProvider()
    store = RunStore(workspace_tmp_path / "api-server-responses-function-transcript.sqlite3")
    app = create_app(provider, SecretStr(TOKEN), store=store)
    tool = {
        "type": "function",
        "name": "lookup_record",
        "parameters": {
            "type": "object",
            "properties": {"query": {"type": "string"}},
            "required": ["query"],
            "additionalProperties": False,
        },
    }
    with TestClient(app) as client:
        response = client.post(
            "/v1/responses",
            headers=HEADERS,
            json={
                "model": "fixture/model",
                "input": [
                    {
                        "type": "function_call",
                        "call_id": "previous-call",
                        "name": "lookup_record",
                        "arguments": '{"query":"previous"}',
                    },
                    {
                        "type": "function_call_output",
                        "call_id": "previous-call",
                        "output": "untrusted result",
                    },
                    {"role": "user", "content": "Now summarize it."},
                ],
                "tools": [tool],
                "tool_choice": "none",
            },
        )
    assert response.status_code == 200, response.text
    payload = response.json()
    run_id = payload["xaa"]["run_id"]
    events = store.list_events(run_id)
    transcript_events = [
        event
        for event in events
        if event["event_type"] in {"api.function_call.received", "api.function_result.received"}
    ]
    assert [event["event_type"] for event in transcript_events] == [
        "api.function_call.received",
        "api.function_result.received",
    ]
    assert all(
        event["payload"]["trust"] == "untrusted_caller_transcript" for event in transcript_events
    )
    assert not provider.last_chat_tools


def test_openai_responses_continues_saved_function_handoff(
    workspace_tmp_path: Path,
) -> None:
    provider = FixtureProvider()
    provider.caller_function_call = True
    provider.caller_function_call_count = 2
    store = RunStore(workspace_tmp_path / "api-server-responses-function-chain.sqlite3")
    app = create_app(provider, SecretStr(TOKEN), store=store)
    tool = {
        "type": "function",
        "name": "lookup_record",
        "parameters": {
            "type": "object",
            "properties": {"query": {"type": "string"}},
            "required": ["query"],
            "additionalProperties": False,
        },
    }
    with TestClient(app) as client:
        handoff = client.post(
            "/v1/responses",
            headers=HEADERS,
            json={
                "model": "fixture/model",
                "input": "Look up the fixture record.",
                "tools": [tool],
            },
        )
        assert handoff.status_code == 200, handoff.text
        handoff_payload = handoff.json()
        continued = client.post(
            "/v1/responses",
            headers=HEADERS,
            json={
                "model": "fixture/model",
                "previous_response_id": handoff_payload["id"],
                "tools": [tool],
                "input": [
                    {
                        "type": "function_call_output",
                        "call_id": "call-fixture-2",
                        "output": "amber-second",
                    },
                    {
                        "type": "function_call_output",
                        "call_id": "call-fixture-1",
                        "output": "amber-first",
                    },
                    {"role": "user", "content": "Summarize the lookup result."},
                ],
            },
        )
        assert continued.status_code == 200, continued.text
        continued_handoff_payload = continued.json()
        assert continued_handoff_payload["xaa"]["caller_function_handoff"] is True
        provider.caller_function_call = False
        second_continuation = client.post(
            "/v1/responses",
            headers=HEADERS,
            json={
                "model": "fixture/model",
                "previous_response_id": continued_handoff_payload["id"],
                "input": [
                    {
                        "type": "function_call_output",
                        "call_id": "call-fixture-2",
                        "output": "violet-second",
                    },
                    {
                        "type": "function_call_output",
                        "call_id": "call-fixture-1",
                        "output": "violet-first",
                    },
                    {"role": "user", "content": "Summarize both lookups."},
                ],
            },
        )
        assert second_continuation.status_code == 200, second_continuation.text
        continued_payload = second_continuation.json()
        retrieved = client.get(f"/v1/responses/{continued_payload['id']}", headers=HEADERS)

    assert retrieved.status_code == 200, retrieved.text
    continued_run_id = continued_payload["xaa"]["run_id"]
    assert continued_payload["id"] == f"resp-{continued_run_id}"
    continued_run = store.get_run(continued_run_id)
    assert continued_run is not None
    assert "Look up the fixture record." in continued_run["objective"]
    assert "call-fixture-1" in continued_run["objective"]
    assert continued_run["objective"].index("amber-first") < continued_run["objective"].index(
        "amber-second"
    )
    assert continued_run["objective"].index("amber-second") < continued_run["objective"].index(
        "violet-first"
    )
    assert continued_run["objective"].index("violet-first") < continued_run["objective"].index(
        "violet-second"
    )
    function_results = [
        event
        for event in store.list_events(continued_run_id)
        if event["event_type"] == "api.function_result.received"
    ]
    assert [item["payload"]["call_id"] for item in function_results] == [
        "call-fixture-2",
        "call-fixture-1",
    ]
    assert all(
        item["payload"]["trust"] == "untrusted_caller_transcript" for item in function_results
    )
    assert not provider.last_chat_tools


def test_openai_responses_rejects_function_result_not_in_saved_handoff(
    workspace_tmp_path: Path,
) -> None:
    provider = FixtureProvider()
    provider.caller_function_call = True
    store = RunStore(workspace_tmp_path / "api-server-responses-function-chain-invalid.sqlite3")
    app = create_app(provider, SecretStr(TOKEN), store=store)
    with TestClient(app) as client:
        handoff = client.post(
            "/v1/responses",
            headers=HEADERS,
            json={
                "model": "fixture/model",
                "input": "Look up the fixture record.",
                "tools": [
                    {
                        "type": "function",
                        "name": "lookup_record",
                        "parameters": {"type": "object", "properties": {}},
                    }
                ],
            },
        )
        assert handoff.status_code == 200, handoff.text
        invalid = client.post(
            "/v1/responses",
            headers=HEADERS,
            json={
                "model": "fixture/model",
                "previous_response_id": handoff.json()["id"],
                "input": [
                    {"type": "function_call_output", "call_id": "other-call", "output": "ok"},
                    {"role": "user", "content": "Continue."},
                ],
            },
        )

    assert invalid.status_code == 400
    assert "do not match the saved handoff" in invalid.json()["error"]["message"]
    with store.connection() as connection:
        assert connection.execute("SELECT count(*) FROM runs").fetchone()[0] == 1


def test_openai_responses_rejects_unmatched_function_transcript(
    workspace_tmp_path: Path,
) -> None:
    store = RunStore(workspace_tmp_path / "api-server-responses-function-invalid.sqlite3")
    app = create_app(FixtureProvider(), SecretStr(TOKEN), store=store)
    tool = {
        "type": "function",
        "name": "lookup_record",
        "parameters": {"type": "object", "properties": {}},
    }
    with TestClient(app) as client:
        response = client.post(
            "/v1/responses",
            headers=HEADERS,
            json={
                "model": "fixture/model",
                "input": [
                    {
                        "type": "function_call",
                        "call_id": "missing-result",
                        "name": "lookup_record",
                        "arguments": "{}",
                    },
                    {"role": "user", "content": "Continue."},
                ],
                "tools": [tool],
            },
        )
    assert response.status_code == 400
    assert "matching function result" in response.json()["error"]["message"]
    with store.connection() as connection:
        assert connection.execute("SELECT count(*) FROM runs").fetchone()[0] == 0


def test_openai_responses_rejects_function_result_before_call(workspace_tmp_path: Path) -> None:
    store = RunStore(workspace_tmp_path / "api-server-responses-function-order.sqlite3")
    app = create_app(FixtureProvider(), SecretStr(TOKEN), store=store)
    with TestClient(app) as client:
        response = client.post(
            "/v1/responses",
            headers=HEADERS,
            json={
                "model": "fixture/model",
                "input": [
                    {"type": "function_call_output", "call_id": "ordered-call", "output": "ok"},
                    {
                        "type": "function_call",
                        "call_id": "ordered-call",
                        "name": "lookup_record",
                        "arguments": "{}",
                    },
                    {"role": "user", "content": "Continue."},
                ],
                "tools": [
                    {
                        "type": "function",
                        "name": "lookup_record",
                        "parameters": {"type": "object", "properties": {}},
                    }
                ],
            },
        )
    assert response.status_code == 400
    assert "must follow" in response.json()["error"]["message"]
    with store.connection() as connection:
        assert connection.execute("SELECT count(*) FROM runs").fetchone()[0] == 0


def test_openai_models_and_chat_routes_require_authentication(workspace_tmp_path: Path) -> None:
    app = create_app(
        FixtureProvider(),
        SecretStr(TOKEN),
        store=RunStore(workspace_tmp_path / "api-server-auth.sqlite3"),
    )
    with TestClient(app) as client:
        assert client.get("/v1/models").status_code == 401
        assert client.post("/v1/chat/completions", json={}).status_code == 401
        assert client.post("/v1/responses", json={}).status_code == 401
        response = client.get("/v1/models", headers=HEADERS)
        assert response.json()["data"][0]["id"] == "fixture/model"


def test_openai_request_rejects_unsupported_tools_and_wrong_model(
    workspace_tmp_path: Path,
) -> None:
    store = RunStore(workspace_tmp_path / "api-server-validation.sqlite3")
    app = create_app(FixtureProvider(), SecretStr(TOKEN), store=store)
    with TestClient(app) as client:
        base = {"model": "fixture/model", "messages": [{"role": "user", "content": "Hi"}]}
        unsupported = client.post(
            "/v1/chat/completions",
            headers=HEADERS,
            json={**base, "tools": [{"type": "function"}]},
        )
        assert unsupported.status_code == 400
        stream_options_without_stream = client.post(
            "/v1/chat/completions",
            headers=HEADERS,
            json={**base, "stream_options": {"include_usage": True}},
        )
        assert stream_options_without_stream.status_code == 400
        wrong_model = client.post(
            "/v1/chat/completions",
            headers={**HEADERS, "X-Hermes-Session-Id": "unknown-model-session"},
            json={**base, "model": "missing/model"},
        )
        assert wrong_model.status_code == 404
        with store.connection() as connection:
            assert connection.execute("SELECT count(*) FROM sessions").fetchone()[0] == 0


def test_openai_request_rejects_conversation_larger_than_run_contract(
    workspace_tmp_path: Path,
) -> None:
    app = create_app(
        FixtureProvider(),
        SecretStr(TOKEN),
        store=RunStore(workspace_tmp_path / "api-server-objective-limit.sqlite3"),
    )
    with TestClient(app) as client:
        response = client.post(
            "/v1/chat/completions",
            headers=HEADERS,
            json={
                "model": "fixture/model",
                "messages": [{"role": "user", "content": "x" * 9_800}],
            },
        )
        assert response.status_code == 400
        assert response.json()["error"]["code"] == "invalid_request"


def test_openai_idempotency_key_reuses_the_same_coordinator_run(
    workspace_tmp_path: Path,
) -> None:
    store = RunStore(workspace_tmp_path / "api-server-idempotency.sqlite3")
    app = create_app(FixtureProvider(), SecretStr(TOKEN), store=store)
    with TestClient(app) as client:
        headers = {**HEADERS, "Idempotency-Key": "same-request-01"}
        body = {
            "model": "fixture/model",
            "messages": [{"role": "user", "content": "Say hello."}],
        }
        first = client.post("/v1/chat/completions", headers=headers, json=body)
        retry = client.post("/v1/chat/completions", headers=headers, json=body)
        assert first.status_code == retry.status_code == 200
        assert first.json()["id"] == retry.json()["id"]
        with store.connection() as connection:
            count = connection.execute("SELECT COUNT(*) FROM runs").fetchone()[0]
        assert count == 1


def test_openai_idempotency_key_rejects_changed_request(workspace_tmp_path: Path) -> None:
    app = create_app(
        FixtureProvider(),
        SecretStr(TOKEN),
        store=RunStore(workspace_tmp_path / "api-server-idempotency-conflict.sqlite3"),
    )
    with TestClient(app) as client:
        headers = {**HEADERS, "Idempotency-Key": "same-key-different-body"}
        first = client.post(
            "/v1/chat/completions",
            headers=headers,
            json={"model": "fixture/model", "messages": [{"role": "user", "content": "first"}]},
        )
        second = client.post(
            "/v1/chat/completions",
            headers=headers,
            json={"model": "fixture/model", "messages": [{"role": "user", "content": "second"}]},
        )
        assert first.status_code == 200
        assert second.status_code == 409


def test_v1_run_status_and_delete_cancellation_are_authenticated(workspace_tmp_path: Path) -> None:
    store = RunStore(workspace_tmp_path / "api-server-run-control.sqlite3")
    app = create_app(FixtureProvider(), SecretStr(TOKEN), store=store)
    run = store.create_run(
        objective="Keep queued for API cancellation",
        acceptance_criteria=[],
        workspace=None,
        mode="observe",
        model=None,
    )
    run_id = str(run["id"])
    with TestClient(app) as client:
        assert client.get(f"/v1/runs/{run_id}").status_code == 401
        status = client.get(f"/v1/runs/{run_id}", headers=HEADERS)
        assert status.json()["status"] == "queued"
        cancelled = client.delete(f"/v1/runs/{run_id}", headers=HEADERS)
        assert cancelled.status_code == 200
        assert cancelled.json()["status"] == "cancelled"


def test_v1_run_steering_is_authenticated_bounded_and_active_only(workspace_tmp_path: Path) -> None:
    store = RunStore(workspace_tmp_path / "api-server-run-steering.sqlite3")
    app = create_app(FixtureProvider(), SecretStr(TOKEN), store=store)
    run = store.create_run(
        objective="Keep active for steering",
        acceptance_criteria=[],
        workspace=None,
        mode="observe",
        model="fixture/model",
    )
    run_id = str(run["id"])
    with store.connection() as connection:
        connection.execute("UPDATE runs SET state='running' WHERE id=?", (run_id,))
    lease = store.acquire_lease(run_id, "steering-test", seconds=180)
    assert lease is not None

    with TestClient(app) as client:
        assert client.post(f"/v1/runs/{run_id}/steer", json={"input": "go"}).status_code == 401
        blank = client.post(f"/v1/runs/{run_id}/steer", headers=HEADERS, json={"input": "  "})
        assert blank.status_code == 422
        accepted = client.post(
            f"/v1/runs/{run_id}/steer",
            headers=HEADERS,
            json={"message": "Please inspect the second option."},
        )
        assert accepted.status_code == 200, accepted.text
        assert accepted.json() == {
            "object": "hermes.run.steer",
            "run_id": run_id,
            "accepted": True,
        }
        steering_message = {
            "role": "user",
            "content": "Please inspect the second option.",
        }
        assert store.conversation_messages(run_id) == []
        assert store.apply_pending_run_steers(run_id, lease) == [steering_message]
        store.transition(run_id, RunState.VERIFYING, owner=lease)
        refused = client.post(
            f"/v1/runs/{run_id}/steer", headers=HEADERS, json={"text": "too late"}
        )
        assert refused.status_code == 409
        assert refused.json()["error"]["code"] == "run_not_accepting_steer"

    events = [
        event for event in store.list_events(run_id) if event["event_type"] == "run.steer_accepted"
    ]
    assert len(events) == 1
    assert events[0]["payload"]["message"] == {
        "role": "user",
        "content": "Please inspect the second option.",
    }
    assert store.conversation_messages(run_id) == [steering_message]


def test_native_run_creation_records_owner_interaction_capability(
    workspace_tmp_path: Path,
) -> None:
    store = RunStore(workspace_tmp_path / "api-server-owner-interaction.sqlite3")
    app = create_app(FixtureProvider(), SecretStr(TOKEN), store=store)
    with TestClient(app) as client:
        desktop = client.post(
            "/runs",
            headers=HEADERS,
            json={"objective": "A desktop owner can answer", "owner_interaction_available": True},
        )
        external = client.post(
            "/runs",
            headers=HEADERS,
            json={"objective": "An external caller cannot answer"},
        )
    assert desktop.status_code == 201, desktop.text
    assert external.status_code == 201, external.text
    assert store.owner_interaction_available(desktop.json()["id"])
    assert not store.owner_interaction_available(external.json()["id"])


def test_v1_run_clarification_exposes_pending_control_and_queues_owner_answer(
    workspace_tmp_path: Path,
) -> None:
    store = RunStore(workspace_tmp_path / "api-server-run-clarification.sqlite3")
    app = create_app(FixtureProvider(), SecretStr(TOKEN), store=store)
    run = store.create_run(
        objective="Wait for owner clarification",
        acceptance_criteria=[],
        workspace=None,
        mode="observe",
        model=None,
        owner_interaction_available=True,
    )
    run_id = str(run["id"])
    lease = store.acquire_lease(run_id, "clarification-test", seconds=180)
    assert lease is not None
    store.transition(run_id, RunState.PLANNING, owner=lease)
    store.transition(run_id, RunState.RUNNING, owner=lease)
    request = store.request_run_clarification(
        run_id,
        lease,
        call_id="clarification-call-1",
        question="Choose an output format.",
        choices=["Markdown", "Plain text"],
    )

    with TestClient(app) as client:
        assert (
            client.post(
                f"/v1/runs/{run_id}/clarify",
                json={
                    "request_id": request["request_id"],
                    "execution_generation": request["execution_generation"],
                    "answer": "Markdown",
                },
            ).status_code
            == 401
        )
        status_response = client.get(f"/runs/{run_id}", headers=HEADERS)
        assert status_response.status_code == 200
        pending_control = {
            "request_id": request["request_id"],
            "kind": "clarification",
            "question": "Choose an output format.",
            "choices": ["Markdown", "Plain text"],
            "execution_generation": request["execution_generation"],
        }
        assert status_response.json()["pending_controls"] == [pending_control]
        hermes_status = client.get(f"/v1/runs/{run_id}", headers=HEADERS)
        assert hermes_status.status_code == 200
        assert hermes_status.json()["status"] == "running"
        hermes_control = {
            "kind": "clarify",
            "prompt_id": request["request_id"],
            "execution_generation": request["execution_generation"],
            "question": "Choose an output format.",
            "choices": ["Markdown", "Plain text"],
            "multi_select": False,
        }
        assert hermes_status.json()["pending_controls"] == [hermes_control]
        clarification_status = hermes_status.json()["clarification"]
        assert clarification_status["event"] == "clarify.request"
        assert clarification_status["run_id"] == run_id
        assert clarification_status["prompt_id"] == request["request_id"]
        assert clarification_status["execution_generation"] == request["execution_generation"]
        assert clarification_status["question"] == "Choose an output format."
        assert clarification_status["choices"] == ["Markdown", "Plain text"]
        assert clarification_status["multi_select"] is False
        assert isinstance(clarification_status["timestamp"], (int, float))
        native_status = client.get(f"/runs/{run_id}", headers=HEADERS)
        assert native_status.status_code == 200
        assert native_status.json()["pending_controls"] == [pending_control]
        with client.stream("GET", f"/v1/runs/{run_id}/events", headers=HEADERS) as stream:
            event_name: str | None = None
            event_data: dict[str, Any] | None = None
            for line in stream.iter_lines():
                if line.startswith("event: "):
                    event_name = line.removeprefix("event: ")
                elif line.startswith("data: "):
                    candidate = json.loads(line.removeprefix("data: "))
                    if event_name == "clarify.request":
                        event_data = candidate
                        break
            assert event_data is not None
            assert event_data["prompt_id"] == request["request_id"]
            assert event_data["execution_generation"] == request["execution_generation"]
        assert client.get(f"/runs/{run_id}").status_code == 401
        stale = client.post(
            f"/v1/runs/{run_id}/clarify",
            headers=HEADERS,
            json={
                "request_id": request["request_id"],
                "execution_generation": request["execution_generation"] + 1,
                "answer": "Markdown",
            },
        )
        assert stale.status_code == 409
        refused = client.post(
            f"/v1/runs/{run_id}/clarify",
            headers=HEADERS,
            json={
                "request_id": request["request_id"],
                "execution_generation": request["execution_generation"],
                "answer": "HTML",
            },
        )
        assert refused.status_code == 409
        response = client.post(
            f"/v1/runs/{run_id}/clarify",
            headers=HEADERS,
            json={
                "request_id": request["request_id"],
                "execution_generation": request["execution_generation"],
                "answer": "Markdown",
            },
        )
        assert response.status_code == 200, response.text
        assert response.json() == {
            "object": "hermes.run.clarification_response",
            "run_id": run_id,
            "request_id": request["request_id"],
            "accepted": True,
            "status": "queued",
        }
        assert store.get_run(run_id)["state"] == RunState.QUEUED.value
        assert store.pending_run_clarification(run_id) is None
        with client.stream("GET", f"/v1/runs/{run_id}/events", headers=HEADERS) as stream:
            event_name = None
            settled_event: dict[str, Any] | None = None
            for line in stream.iter_lines():
                if line.startswith("event: "):
                    event_name = line.removeprefix("event: ")
                elif line.startswith("data: "):
                    candidate = json.loads(line.removeprefix("data: "))
                    if event_name == "clarify.settled":
                        settled_event = candidate
                        break
            assert settled_event is not None
            assert settled_event["prompt_id"] == request["request_id"]
            assert settled_event["execution_generation"] == request["execution_generation"]
        assert (
            client.get("/v1/capabilities", headers=HEADERS).json()["features"][
                "clarification_events"
            ]
            is True
        )


def test_v1_run_approval_is_scoped_to_the_interactive_run_and_decision(
    workspace_tmp_path: Path,
) -> None:
    store = RunStore(workspace_tmp_path / "api-server-run-approval.sqlite3")
    app = create_app(FixtureProvider(), SecretStr(TOKEN), store=store)
    timestamp = "2026-01-01T00:00:00+00:00"
    with store.connection() as connection:
        connection.execute(
            "INSERT INTO sessions(id,channel,account_id,title,created_at,updated_at) "
            "VALUES('approval-session','cli','local-user','Approval session',?,?)",
            (timestamp, timestamp),
        )
        connection.execute(
            "INSERT INTO cli_chat_config(session_id,model,workspace,mode) "
            "VALUES('approval-session','local/model',NULL,'observe')"
        )
    runs: dict[str, dict[str, Any]] = {}
    for label, owner_available in (
        ("allow", True),
        ("deny", True),
        ("always", True),
        ("session", True),
        ("external", False),
    ):
        run = store.create_run(
            objective=f"Approval {label}",
            acceptance_criteria=[],
            workspace=None,
            mode="observe",
            model=None,
            owner_interaction_available=owner_available,
            owner_session_id="approval-session" if label == "session" else None,
        )
        runs[label] = run
    requests: dict[str, dict[str, Any]] = {}
    for label in ("allow", "deny", "always", "session"):
        run_id = str(runs[label]["id"])
        lease = store.acquire_lease(run_id, f"approval-{label}", seconds=180)
        assert lease is not None
        store.transition(run_id, RunState.PLANNING, owner=lease)
        store.transition(run_id, RunState.RUNNING, owner=lease)
        requests[label] = store.request_run_approval(
            run_id,
            lease,
            call_id=f"approval-{label}-call",
            scope="web.search",
            action_summary="Find current product documentation.",
        )
    external_id = str(runs["external"]["id"])
    assert not store.owner_interaction_available(external_id)
    with pytest.raises(PermissionError):
        store.request_run_approval(
            external_id,
            "no-lease",
            call_id="approval-external-call",
            scope="web.search",
            action_summary="Should not be available.",
        )

    with TestClient(app) as client:
        linked_run = client.post(
            "/runs",
            headers=HEADERS,
            json={
                "objective": "Bind this desktop run to the selected saved conversation",
                "workspace": None,
                "mode": "observe",
                "model": None,
                "owner_interaction_available": True,
                "owner_session_id": "approval-session",
            },
        )
        assert linked_run.status_code == 201, linked_run.text
        assert linked_run.json()["owner_session_id"] == "approval-session"
        run_id = str(runs["allow"]["id"])
        pending = requests["allow"]
        status_response = client.get(f"/runs/{run_id}", headers=HEADERS)
        assert status_response.status_code == 200
        expected_control = {
            "request_id": pending["request_id"],
            "kind": "approval",
            "scope": "web.search",
            "action_summary": "Find current product documentation.",
            "execution_generation": pending["execution_generation"],
        }
        assert status_response.json()["pending_controls"] == [expected_control]
        hermes_status = client.get(f"/v1/runs/{run_id}", headers=HEADERS)
        assert hermes_status.status_code == 200
        hermes_control = {
            "kind": "approval",
            "prompt_id": pending["request_id"],
            "execution_generation": pending["execution_generation"],
            "command": "web.search",
            "description": "Find current product documentation.",
            "choices": ["once", "deny", "always"],
        }
        assert hermes_status.json()["pending_controls"] == [hermes_control]
        approval_status = hermes_status.json()["approval"]
        assert approval_status["event"] == "approval.request"
        assert approval_status["run_id"] == run_id
        assert approval_status["scope"] == "web.search"
        assert approval_status["choices"] == ["once", "always", "deny"]
        assert approval_status["request_id"] == pending["request_id"]
        assert approval_status["execution_generation"] == pending["execution_generation"]
        assert isinstance(approval_status["timestamp"], (int, float))
        session_status = client.get(f"/v1/runs/{runs['session']['id']}", headers=HEADERS).json()
        assert session_status["approval"]["choices"] == ["once", "session", "always", "deny"]
        assert session_status["pending_controls"][0]["choices"] == [
            "once",
            "deny",
            "session",
            "always",
        ]
        with client.stream("GET", f"/v1/runs/{run_id}/events", headers=HEADERS) as stream:
            event_name: str | None = None
            event_data: dict[str, Any] | None = None
            for line in stream.iter_lines():
                if line.startswith("event: "):
                    event_name = line.removeprefix("event: ")
                elif line.startswith("data: "):
                    candidate = json.loads(line.removeprefix("data: "))
                    if event_name == "approval.request":
                        event_data = candidate
                        break
            assert event_data is not None
            assert event_name == "approval.request"
            assert event_data["request_id"] == pending["request_id"]
            assert event_data["execution_generation"] == pending["execution_generation"]
        capabilities = client.get("/v1/capabilities", headers=HEADERS)
        assert capabilities.status_code == 200
        assert capabilities.json()["features"]["native_run_approval_web_search"] is True
        assert capabilities.json()["features"]["approval_events"] is True
        assert capabilities.json()["features"]["run_approval_response"] is True
        assert "/v1/runs/{run_id}/approval" in {
            endpoint["path"] for endpoint in capabilities.json()["endpoints"].values()
        }
        stale = client.post(
            f"/v1/runs/{run_id}/approval",
            headers=HEADERS,
            json={
                "request_id": pending["request_id"],
                "execution_generation": pending["execution_generation"] + 1,
                "choice": "once",
            },
        )
        assert stale.status_code == 409
        allowed = client.post(
            f"/v1/runs/{run_id}/approval",
            headers=HEADERS,
            json={
                "request_id": pending["request_id"],
                "execution_generation": pending["execution_generation"],
                "decision": "once",
            },
        )
        assert allowed.status_code == 200, allowed.text
        assert allowed.json()["choice"] == "once"
        assert allowed.json()["decision"] == "once"
        assert store.get_run(run_id)["approved_web_search"] is True
        assert store.pending_run_approval(run_id) is None
        with client.stream("GET", f"/v1/runs/{run_id}/events", headers=HEADERS) as stream:
            response_event: dict[str, Any] | None = None
            event_name = None
            for line in stream.iter_lines():
                if line.startswith("event: "):
                    event_name = line.removeprefix("event: ")
                elif line.startswith("data: "):
                    candidate = json.loads(line.removeprefix("data: "))
                    if event_name == "approval.responded":
                        response_event = candidate
                        break
            assert response_event is not None
            assert response_event["event"] == "approval.responded"
            assert response_event["run_id"] == run_id
            assert response_event["request_id"] == pending["request_id"]
            assert response_event["choice"] == "once"

        denied_id = str(runs["deny"]["id"])
        denied_request = requests["deny"]
        denied = client.post(
            f"/v1/runs/{denied_id}/approval",
            headers=HEADERS,
            json={
                "request_id": denied_request["request_id"],
                "execution_generation": denied_request["execution_generation"],
                "decision": "deny",
            },
        )
        assert denied.status_code == 200, denied.text
        assert store.get_run(denied_id)["approved_web_search"] is False
        assert store.unresolved_tool_calls(denied_id) == []

        always_id = str(runs["always"]["id"])
        always_request = requests["always"]
        saved = client.post(
            f"/v1/runs/{always_id}/approval",
            headers=HEADERS,
            json={
                "request_id": always_request["request_id"],
                "execution_generation": always_request["execution_generation"],
                "decision": "always",
            },
        )
        assert saved.status_code == 200, saved.text
        assert saved.json()["decision"] == "always"
        grant_response = client.get("/permissions/grants", headers=HEADERS)
        assert grant_response.status_code == 200
        assert len(grant_response.json()) == 1
        assert grant_response.json()[0]["scope"] == "web.search"
        assert datetime.fromisoformat(grant_response.json()[0]["granted_at"])
        session_id = str(runs["session"]["id"])
        session_request = requests["session"]
        session_saved = client.post(
            f"/v1/runs/{session_id}/approval",
            headers=HEADERS,
            json={
                "request_id": session_request["request_id"],
                "execution_generation": session_request["execution_generation"],
                "decision": "session",
            },
        )
        assert session_saved.status_code == 200, session_saved.text
        assert session_saved.json()["decision"] == "session"
        grants = client.get("/permissions/grants", headers=HEADERS).json()
        assert len(grants) == 2
        assert {grant["session_id"] for grant in grants} == {None, "approval-session"}
        inherited = store.create_run(
            objective="Future desktop run inherits saved search grant",
            acceptance_criteria=[],
            workspace=None,
            mode="observe",
            model=None,
            owner_interaction_available=True,
        )
        assert store.get_run(inherited["id"])["approved_web_search_persisted"] is True
        scoped = store.create_run(
            objective="A run in the approved conversation inherits scoped search permission",
            acceptance_criteria=[],
            workspace=None,
            mode="observe",
            model=None,
            owner_interaction_available=True,
            owner_session_id="approval-session",
        )
        other = store.create_run(
            objective="Another conversation does not inherit it",
            acceptance_criteria=[],
            workspace=None,
            mode="observe",
            model=None,
            owner_interaction_available=True,
        )
        assert store.get_run(scoped["id"])["approved_web_search_session"] is True
        assert (
            store.get_run(other["id"])["approved_web_search"] is True
        )  # Profile grant remains independent.
        assert store.get_run(external_id)["approved_web_search"] is False
        revoked_session = client.delete(
            "/permissions/grants/web.search/sessions/approval-session", headers=HEADERS
        )
        assert revoked_session.status_code == 204
        assert store.get_run(scoped["id"])["approved_web_search_session"] is False
        assert store.get_run(other["id"])["approved_web_search"] is True
        revoked = client.delete("/permissions/grants/web.search", headers=HEADERS)
        assert revoked.status_code == 204
        assert client.get("/permissions/grants", headers=HEADERS).json() == []
        assert store.get_run(inherited["id"])["approved_web_search"] is False


def test_v1_terminal_run_status_returns_unconsumed_steering(workspace_tmp_path: Path) -> None:
    store = RunStore(workspace_tmp_path / "api-server-pending-steering.sqlite3")
    app = create_app(FixtureProvider(), SecretStr(TOKEN), store=store)
    run = store.create_run(
        objective="Preserve steering if stopped",
        acceptance_criteria=[],
        workspace=None,
        mode="observe",
        model="fixture/model",
    )
    run_id = str(run["id"])
    with store.connection() as connection:
        connection.execute("UPDATE runs SET state='running' WHERE id=?", (run_id,))
    assert store.acquire_lease(run_id, "pending-steering-test", seconds=180) is not None

    with TestClient(app) as client:
        accepted = client.post(
            f"/v1/runs/{run_id}/steer",
            headers=HEADERS,
            json={"input": "Finish the report with the latest figures."},
        )
        assert accepted.status_code == 200, accepted.text
        store.transition(run_id, RunState.CANCELLED, reason="user_cancelled")
        status = client.get(f"/v1/runs/{run_id}", headers=HEADERS)
        event_stream = client.get(f"/v1/runs/{run_id}/events", headers=HEADERS)

    assert status.status_code == 200, status.text
    assert status.json()["status"] == "cancelled"
    assert status.json()["pending_steer"] == "Finish the report with the latest figures."
    assert event_stream.status_code == 200, event_stream.text
    event_frames = [
        frame
        for frame in event_stream.text.replace("\r\n", "\n").split("\n\n")
        if any(line.startswith("event: ") for line in frame.splitlines())
    ]
    assert event_frames, event_stream.text
    parsed_frames = [
        (
            next(
                line.removeprefix("event: ")
                for line in frame.splitlines()
                if line.startswith("event: ")
            ),
            json.loads(
                next(
                    line.removeprefix("data: ")
                    for line in frame.splitlines()
                    if line.startswith("data: ")
                )
            ),
        )
        for frame in event_frames
    ]
    run_event = next(
        (
            payload
            for name, payload in parsed_frames
            if name == "run_event"
            and isinstance(payload.get("payload"), dict)
            and payload.get("event_type") == "run.state_changed"
            and payload["payload"].get("to") == "cancelled"
        ),
        None,
    )
    assert run_event is not None, event_stream.text
    assert run_event["payload"]["pending_steer"] == "Finish the report with the latest figures."
    terminal = next(payload for name, payload in parsed_frames if name == "done")
    assert terminal["pending_steer"] == "Finish the report with the latest figures."


def test_v1_run_status_exposes_hermes_token_usage_names_without_breaking_aliases(
    workspace_tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    store = RunStore(workspace_tmp_path / "api-server-run-usage.sqlite3")
    run = store.create_run(
        objective="Read run usage",
        acceptance_criteria=[],
        workspace=None,
        mode="observe",
        model="fixture/model",
    )
    run_id = str(run["id"])
    with store.connection() as connection:
        connection.execute(
            "UPDATE runs SET state='completed' WHERE id=?",
            (run_id,),
        )

    def measured_usage(_run_id: str) -> dict[str, int]:
        return {
            "prompt_tokens": 17,
            "completion_tokens": 9,
            "total_tokens": 26,
            "unmeasured_calls": 0,
        }

    monkeypatch.setattr(store, "token_usage", measured_usage)
    app = create_app(FixtureProvider(), SecretStr(TOKEN), store=store)
    with TestClient(app) as client:
        response = client.get(f"/v1/runs/{run_id}", headers=HEADERS)
    assert response.status_code == 200, response.text
    usage = response.json()["usage"]
    assert usage == {
        "prompt_tokens": 17,
        "completion_tokens": 9,
        "total_tokens": 26,
        "unmeasured_calls": 0,
        "input_tokens": 17,
        "output_tokens": 9,
    }


def test_hermes_session_list_get_and_delete_are_authenticated(workspace_tmp_path: Path) -> None:
    store = RunStore(workspace_tmp_path / "api-server-hermes-sessions.sqlite3")
    app = create_app(FixtureProvider(), SecretStr(TOKEN), store=store)
    with TestClient(app) as client:
        assert client.get("/api/sessions").status_code == 401
        assert client.get("/api/sessions/stats").status_code == 401
        assert client.get("/api/sessions/source-session/latest-descendant").status_code == 401
        assert client.get("/api/sessions/parity-session").status_code == 401
        assert client.delete("/api/sessions/parity-session").status_code == 401
        assert (
            client.patch("/api/sessions/parity-session", json={"title": "renamed"}).status_code
            == 401
        )
        capabilities = client.get("/v1/capabilities", headers=HEADERS).json()
        assert capabilities["features"]["native_session_list"] is True
        assert capabilities["features"]["native_session_search"] is True
        assert capabilities["features"]["session_protocol_search_local_subset"] is True
        assert capabilities["features"]["native_session_stats"] is True
        assert capabilities["features"]["native_session_create"] is True
        assert capabilities["features"]["native_session_title_update"] is True
        assert capabilities["features"]["native_session_update"] is True
        assert capabilities["features"]["native_session_update_idempotency"] is True
        assert capabilities["features"]["native_session_delete_idempotency"] is True
        assert capabilities["endpoints"]["session_update"] == {
            "method": "PATCH",
            "path": "/api/sessions/{session_id}",
        }
        assert capabilities["endpoints"]["session_delete"] == {
            "method": "DELETE",
            "path": "/api/sessions/{session_id}",
        }
        created = client.post(
            "/chat/sessions/parity-session",
            headers=HEADERS,
            json={"model": "fixture/model", "workspace": None, "mode": "observe"},
        )
        assert created.status_code == 200
        older = client.post(
            "/chat/sessions/parity-session-older",
            headers=HEADERS,
            json={"model": "fixture/model", "workspace": None, "mode": "observe"},
        )
        assert older.status_code == 200

        with store.connection() as connection:
            connection.execute(
                "INSERT INTO messages(id,session_id,run_id,sequence,role,content,created_at) "
                "VALUES('search-message','parity-session',NULL,0,'user',?,?)",
                ("Find the cobalt lantern in the transcript", "2026-12-06T00:00:00+00:00"),
            )

        assert client.get("/api/sessions/search?q=cobalt").status_code == 401
        content_search = client.get("/api/sessions/search?q=coba", headers=HEADERS)
        assert content_search.status_code == 200
        content_result = content_search.json()["results"][0]
        assert content_result["session_id"] == "parity-session"
        assert content_result["id"] == "parity-session"
        assert content_result["source"] == "xaa"
        assert content_result["lineage_root"] == "parity-session"
        assert content_result["snippet"] == "Find the cobalt lantern in the transcript"
        assert content_result["role"] == "user"
        assert content_result["message_count"] == 1
        assert isinstance(content_result["last_active"], (int, float))
        assert "workspace" not in content_result
        assert (
            client.get("/api/sessions/search?q=cobalt+lantern", headers=HEADERS).json()["results"][
                0
            ]["session_id"]
            == "parity-session"
        )
        assert (
            client.get("/api/sessions/search?q=cobalt+missing", headers=HEADERS).json()["results"]
            == []
        )
        assert (
            client.get("/api/sessions/search?q=cobalt&source=telegram", headers=HEADERS).json()[
                "results"
            ]
            == []
        )
        assert (
            client.get("/api/sessions/search?q=cobalt&exclude_sources=xaa", headers=HEADERS).json()[
                "results"
            ]
            == []
        )
        id_result = client.get("/api/sessions/search?q=parity-session", headers=HEADERS).json()[
            "results"
        ]
        assert {item["session_id"] for item in id_result} == {
            "parity-session",
            "parity-session-older",
        }
        assert (
            client.get("/api/sessions/search?q=cobalt&limit=101", headers=HEADERS).status_code
            == 422
        )
        stats = client.get("/api/sessions/stats", headers=HEADERS)
        assert stats.status_code == 200
        assert stats.json() == {
            "total": 2,
            "active_store": 2,
            "archived": 0,
            "messages": 1,
            "by_source": {"xaa": 2},
        }
        with store.connection() as connection:
            connection.execute(
                "UPDATE messages SET content=? WHERE id='search-message'",
                ("Find the violet canoe in the transcript",),
            )
        assert client.get("/api/sessions/search?q=coba", headers=HEADERS).json()["results"] == []
        assert (
            client.get("/api/sessions/search?q=cano", headers=HEADERS).json()["results"][0]["role"]
            == "user"
        )
        with store.connection() as connection:
            connection.execute("DELETE FROM messages WHERE id='search-message'")
        assert client.get("/api/sessions/search?q=cano", headers=HEADERS).json()["results"] == []

        listed = client.get("/api/sessions?limit=1&offset=0", headers=HEADERS)
        assert listed.status_code == 200
        payload = listed.json()
        assert payload["object"] == "list"
        assert payload["data"][0]["id"] in {"parity-session", "parity-session-older"}
        assert payload["data"][0]["source"] == "xaa"
        assert payload["data"][0]["model"] == "fixture/model"
        assert payload["data"][0]["message_count"] == 0
        assert "workspace" not in payload["data"][0]
        assert "mode" not in payload["data"][0]
        assert payload["has_more"] is True
        next_page = client.get("/api/sessions?limit=1&offset=1", headers=HEADERS).json()
        assert next_page["data"][0]["id"] in {"parity-session", "parity-session-older"}
        assert next_page["data"][0]["id"] != payload["data"][0]["id"]
        assert next_page["has_more"] is False
        assert len(client.get("/api/sessions?source=xaa", headers=HEADERS).json()["data"]) == 2
        assert (
            len(client.get("/api/sessions?sources=xaa,telegram", headers=HEADERS).json()["data"])
            == 2
        )
        assert client.get("/api/sessions?source=telegram", headers=HEADERS).json()["data"] == []
        assert client.get("/api/sessions?exclude_sources=xaa", headers=HEADERS).json()["data"] == []
        full = client.get("/api/sessions?title=parity-session&full=true", headers=HEADERS).json()[
            "data"
        ][0]
        assert full["workspace"] is None
        assert full["mode"] == "observe"

        detail = client.get("/api/sessions/parity-session", headers=HEADERS)
        assert detail.status_code == 200
        assert detail.json()["object"] == "hermes.session"
        assert detail.json()["session"]["title"] == "parity-session"

        renamed = _patch_session_metadata(client, "parity-session", {"title": "A better title"})
        assert renamed.status_code == 200
        assert renamed.json()["session_id"] == "parity-session"
        assert _get_hermes_session(client, "parity-session")["title"] == "A better title"
        sidebar_update = _patch_session_metadata(
            client,
            "parity-session",
            {"pinned": True, "hidden": True, "archived": True},
        )
        assert sidebar_update.status_code == 200
        updated_sidebar = _get_hermes_session(client, "parity-session")
        assert updated_sidebar["pinned"] is True
        assert updated_sidebar["archived"] is True
        assert updated_sidebar["hidden"] is False

        active_run = store.create_run(
            objective="Protect active session from deletion",
            acceptance_criteria=[],
            workspace=None,
            mode="observe",
            model="fixture/model",
        )
        with store.connection() as connection:
            RunStore.record_event(
                connection,
                str(active_run["id"]),
                "run.queued",
                {"hermes_session_id": "parity-session"},
            )
        blocked_delete = client.delete("/api/sessions/parity-session", headers=HEADERS)
        assert blocked_delete.status_code == 409

        with store.connection() as connection:
            connection.execute(
                "UPDATE runs SET state='completed' WHERE id=?", (str(active_run["id"]),)
            )

        deleted = client.delete("/api/sessions/parity-session", headers=HEADERS)
        assert deleted.status_code == 200
        assert deleted.json() == {
            "id": "parity-session",
            "object": "hermes.session",
            "deleted": True,
        }
        assert client.get("/api/sessions/parity-session", headers=HEADERS).status_code == 404


def test_hermes_session_search_collapses_compression_but_keeps_forks(
    workspace_tmp_path: Path,
) -> None:
    store = RunStore(workspace_tmp_path / "api-session-search-lineage.sqlite3")
    app = create_app(FixtureProvider(), SecretStr(TOKEN), store=store)
    root_created = "2026-09-01T00:00:00+00:00"
    root_ended = "2026-09-01T00:30:00+00:00"
    tip_created = "2026-09-01T00:31:00+00:00"
    branch_created = "2026-09-02T00:00:00+00:00"
    branch_child_created = "2026-09-02T00:01:00+00:00"
    now = datetime.now(UTC).isoformat()
    records = (
        ("lineage-search-root", None, root_created, root_ended, "compression", "Old title"),
        ("lineage-search-tip", "lineage-search-root", tip_created, None, None, "Current title"),
        ("lineage-fork-root", None, branch_created, branch_created, "branched", "Fork root"),
        (
            "lineage-fork-child",
            "lineage-fork-root",
            branch_child_created,
            None,
            None,
            "Fork child",
        ),
    )
    with store.connection() as connection:
        for session_id, parent_id, created_at, ended_at, end_reason, title in records:
            connection.execute(
                "INSERT INTO sessions(id,parent_session_id,channel,account_id,title,created_at,"
                "updated_at,ended_at,end_reason) VALUES(?,?,'cli','local-user',?,?,?,?,?)",
                (session_id, parent_id, title, created_at, now, ended_at, end_reason),
            )
            connection.execute(
                "INSERT INTO cli_chat_config(session_id,model,workspace,mode) "
                "VALUES(?, 'qwen/qwen3.5-9b', NULL, 'observe')",
                (session_id,),
            )
        for message_id, session_id, content, created_at in (
            (
                "lineage-search-root-message",
                "lineage-search-root",
                "Ancient blue lantern phrase",
                root_created,
            ),
            (
                "lineage-search-tip-message",
                "lineage-search-tip",
                "Current blue lantern phrase",
                tip_created,
            ),
        ):
            connection.execute(
                "INSERT INTO messages(id,session_id,sequence,role,content,created_at) "
                "VALUES(?,?,1,'user',?,?)",
                (message_id, session_id, content, created_at),
            )

    with TestClient(app) as client:
        content_results = client.get("/api/sessions/search?q=lantern", headers=HEADERS).json()[
            "results"
        ]
        assert len(content_results) == 1
        assert content_results[0]["session_id"] == "lineage-search-tip"
        assert content_results[0]["lineage_root"] == "lineage-search-root"
        assert content_results[0]["title"] == "Current title"
        assert content_results[0]["snippet"] == "Ancient blue lantern phrase"

        old_title = client.get("/api/sessions/search?q=Old+title", headers=HEADERS).json()[
            "results"
        ]
        assert len(old_title) == 1
        assert old_title[0]["session_id"] == "lineage-search-tip"
        assert old_title[0]["lineage_root"] == "lineage-search-root"

        fork_results = client.get("/api/sessions/search?q=lineage-fork", headers=HEADERS).json()[
            "results"
        ]
        assert {item["session_id"] for item in fork_results} == {
            "lineage-fork-root",
            "lineage-fork-child",
        }


def test_hermes_session_list_cwd_prefix_matches_workspace_directories(
    workspace_tmp_path: Path,
) -> None:
    store = RunStore(workspace_tmp_path / "api-server-hermes-session-workspaces.sqlite3")
    app = create_app(FixtureProvider(), SecretStr(TOKEN), store=store)
    workspace = workspace_tmp_path / "project"
    nested_workspace = workspace / "nested"
    similarly_named_workspace = workspace_tmp_path / "project-other"
    for path in (workspace, nested_workspace, similarly_named_workspace):
        path.mkdir()
    with TestClient(app) as client:
        for session_id, session_workspace in (
            ("workspace-root", str(workspace)),
            ("workspace-nested", str(nested_workspace)),
            ("workspace-sibling", str(similarly_named_workspace)),
            ("workspace-none", None),
        ):
            created = client.post(
                f"/chat/sessions/{session_id}",
                headers=HEADERS,
                json={
                    "model": "fixture/model",
                    "workspace": session_workspace,
                    "mode": "observe",
                },
            )
            assert created.status_code == 200

        listed = client.get(
            "/api/sessions",
            params={"cwd_prefix": str(workspace)},
            headers=HEADERS,
        )
        assert listed.status_code == 200
        assert {row["id"] for row in listed.json()["data"]} == {
            "workspace-root",
            "workspace-nested",
        }
        root = client.get(
            "/api/sessions",
            params={"cwd_prefix": str(workspace_tmp_path)},
            headers=HEADERS,
        )
        assert {row["id"] for row in root.json()["data"]} == {
            "workspace-root",
            "workspace-nested",
            "workspace-sibling",
        }


def test_hermes_session_create_is_authenticated_and_model_scoped(workspace_tmp_path: Path) -> None:
    store = RunStore(workspace_tmp_path / "api-server-hermes-session-create.sqlite3")
    app = create_app(FixtureProvider(), SecretStr(TOKEN), store=store)
    with TestClient(app) as client:
        assert client.post("/api/sessions", json={"id": "created"}).status_code == 401
        capabilities = client.get("/v1/capabilities", headers=HEADERS).json()
        assert capabilities["features"]["native_session_create"] is True
        assert capabilities["endpoints"]["sessions_create"] == {
            "method": "POST",
            "path": "/api/sessions",
        }
        missing_default = client.post("/api/sessions", headers=HEADERS, json={"id": "created"})
        assert missing_default.status_code == 409
        created = client.post(
            "/api/sessions",
            headers=HEADERS,
            json={"id": "created", "model": "fixture/model", "title": "A saved chat"},
        )
        assert created.status_code == 201
        assert created.json() == {
            "object": "hermes.session",
            "session": {
                "id": "created",
                "source": "xaa",
                "model": "fixture/model",
                "title": "A saved chat",
                "last_active": created.json()["session"]["last_active"],
                "pinned": False,
                "archived": False,
                "hidden": False,
                "unread": False,
                "message_count": 0,
                "preview": "",
            },
        }
        assert (
            client.post(
                "/api/sessions",
                headers=HEADERS,
                json={"session_id": "created", "model": "fixture/model"},
            ).status_code
            == 409
        )
        assert (
            client.post(
                "/api/sessions", headers=HEADERS, json={"model": "missing/model"}
            ).status_code
            == 409
        )
        generated = client.post("/api/sessions", headers=HEADERS, json={"model": "fixture/model"})
        assert generated.status_code == 201
        assert generated.json()["session"]["id"].startswith("api_")
        assert generated.json()["session"]["title"] == generated.json()["session"]["id"]


def test_hermes_session_message_history_is_bounded_and_paginated(workspace_tmp_path: Path) -> None:
    store = RunStore(workspace_tmp_path / "api-server-hermes-session-messages.sqlite3")
    app = create_app(FixtureProvider(), SecretStr(TOKEN), store=store)
    with TestClient(app) as client:
        path = "/api/sessions/history-session/messages"
        assert client.get(path).status_code == 401
        capabilities = client.get("/v1/capabilities", headers=HEADERS).json()
        assert capabilities["features"]["native_session_messages"] is True
        assert capabilities["features"]["native_session_compacted_history"] is False
        assert capabilities["features"]["session_compacted_history_local_subset"] is True
        assert capabilities["features"]["session_protocol_history_local_subset"] is True
        assert capabilities["features"]["native_session_timeline"] is True
        assert capabilities["features"]["native_session_messages_around"] is True
        assert capabilities["endpoints"]["session_messages"] == {
            "method": "GET",
            "path": "/api/sessions/{session_id}/messages",
        }
        timeline_path = "/api/sessions/history-session/timeline"
        assert capabilities["endpoints"]["session_timeline"] == {
            "method": "GET",
            "path": "/api/sessions/{session_id}/timeline",
        }
        around_path = "/api/sessions/history-session/messages/around"
        assert capabilities["endpoints"]["session_messages_around"] == {
            "method": "GET",
            "path": "/api/sessions/{session_id}/messages/around",
        }
        assert client.get(timeline_path).status_code == 401
        assert client.get(f"{around_path}?row_id=1").status_code == 401
        assert client.get(timeline_path, headers=HEADERS).status_code == 404
        assert capabilities["features"]["native_session_export"] is True
        assert capabilities["endpoints"]["session_export"] == {
            "method": "GET",
            "path": "/api/sessions/{session_id}/export",
        }
        assert client.get(path, headers=HEADERS).status_code == 404
        assert (
            client.get("/api/sessions/history-session/export", headers=HEADERS).status_code == 404
        )
        created = client.post(
            "/chat/sessions/history-session",
            headers=HEADERS,
            json={"model": "fixture/model", "workspace": None, "mode": "observe"},
        )
        assert created.status_code == 200
        with store.connection() as connection:
            for sequence, role, content in (
                (1, "user", "first request"),
                (2, "assistant", "first answer"),
                (3, "user", "second request"),
                (4, "assistant", "second answer"),
            ):
                connection.execute(
                    "INSERT INTO messages(id,session_id,run_id,sequence,role,content,created_at) "
                    "VALUES(?,?,NULL,?,?,?,?)",
                    (
                        f"history-{sequence}",
                        "history-session",
                        sequence,
                        role,
                        content,
                        f"2026-12-06T12:00:0{sequence}+00:00",
                    ),
                )

        default_page = client.get(path, headers=HEADERS)
        assert default_page.status_code == 200
        assert default_page.json()["messages"] == default_page.json()["data"]
        assert [item["content"] for item in default_page.json()["data"]] == [
            "first request",
            "first answer",
            "second request",
            "second answer",
        ]
        assert default_page.json()["pagination"] == {
            "limit": 500,
            "offset": 0,
            "order": "latest",
            "returned": 4,
        }
        oldest_page = client.get(f"{path}?limit=1&offset=1", headers=HEADERS).json()
        assert oldest_page["data"][0]["content"] == "first answer"
        newest_page = client.get(f"{path}?limit=1&order=latest", headers=HEADERS).json()
        assert newest_page["data"][0]["content"] == "second answer"
        protocol_messages = [
            {
                "role": "assistant",
                "tool_calls": [
                    {
                        "id": "call-1",
                        "type": "function",
                        "function": {"name": "read_file", "arguments": "{}"},
                    }
                ],
            },
            {"role": "tool", "tool_call_id": "call-1", "content": "ok"},
            {"role": "assistant", "content": "second answer"},
        ]
        with store.connection() as connection:
            connection.execute(
                "UPDATE messages SET protocol_data=? WHERE id='history-4'",
                (json.dumps({"messages": protocol_messages}),),
            )
        protocol_page = client.get(
            f"{path}?limit=4&order=oldest&include_protocol=true", headers=HEADERS
        )
        assert protocol_page.status_code == 200
        assert "protocol_messages" not in protocol_page.json()["data"][0]
        assert protocol_page.json()["data"][3]["protocol_messages"] == protocol_messages
        assert protocol_page.json()["data"][3]["tool_calls"] == protocol_messages[0]["tool_calls"]
        assert protocol_page.json()["pagination"]["include_protocol"] is True
        default_protocol_page = client.get(f"{path}?limit=4&order=oldest", headers=HEADERS).json()
        assert "tool_calls" not in default_protocol_page["data"][3]
        around_protocol = client.get(
            f"{around_path}?row_id=3&limit=2&include_protocol=true", headers=HEADERS
        )
        assert around_protocol.status_code == 200
        assert around_protocol.json()["messages"][1]["protocol_messages"] == protocol_messages
        assert (
            around_protocol.json()["messages"][1]["tool_calls"]
            == protocol_messages[0]["tool_calls"]
        )
        assert client.get(f"{path}?include_protocol=1", headers=HEADERS).status_code == 400
        assert (
            client.get(f"{path}?limit=101&include_protocol=true", headers=HEADERS).status_code
            == 400
        )
        assert (
            client.get(
                f"{around_path}?row_id=3&limit=101&include_protocol=true", headers=HEADERS
            ).status_code
            == 400
        )
        assert (
            client.get(f"{around_path}?row_id=3&include_protocol=yes", headers=HEADERS).status_code
            == 400
        )
        first_timeline_page = client.get(f"{timeline_path}?limit=1", headers=HEADERS)
        assert first_timeline_page.status_code == 200
        assert first_timeline_page.json() == {
            "session_id": "history-session",
            "entries": [
                {
                    "row_id": 1,
                    "preview": "first request",
                    "timestamp": "2026-12-06T12:00:01+00:00",
                }
            ],
            "pagination": {
                "limit": 1,
                "after_row_id": 0,
                "returned": 1,
                "total": 2,
                "has_more": True,
                "next_cursor": 1,
            },
        }
        next_timeline_page = client.get(
            f"{timeline_path}?limit=1&after_row_id=1", headers=HEADERS
        ).json()
        assert [entry["preview"] for entry in next_timeline_page["entries"]] == ["second request"]
        assert next_timeline_page["pagination"]["has_more"] is False
        assert next_timeline_page["pagination"]["next_cursor"] is None
        around_page = client.get(f"{around_path}?row_id=3&limit=2", headers=HEADERS)
        assert around_page.status_code == 200
        assert around_page.json() == {
            "session_id": "history-session",
            "messages": [
                {
                    "id": "history-3",
                    "session_id": "history-session",
                    "role": "user",
                    "content": "second request",
                    "timestamp": "2026-12-06T12:00:03+00:00",
                },
                {
                    "id": "history-4",
                    "session_id": "history-session",
                    "role": "assistant",
                    "content": "second answer",
                    "timestamp": "2026-12-06T12:00:04+00:00",
                },
            ],
            "pagination": {
                "row_id": 3,
                "limit": 2,
                "returned": 2,
                "order": "oldest",
                "offset": 2,
                "total": 4,
                "has_older": True,
                "has_newer": False,
            },
        }
        assert client.get(f"{around_path}?row_id=2", headers=HEADERS).status_code == 404
        assert client.get(f"{around_path}?row_id=99", headers=HEADERS).status_code == 404
        assert client.get(f"{path}?limit=-1", headers=HEADERS).status_code == 400
        assert client.get(f"{path}?order=random", headers=HEADERS).status_code == 400
        assert client.get(f"{timeline_path}?limit=501", headers=HEADERS).status_code == 422
        assert client.get(f"{around_path}?row_id=1&limit=121", headers=HEADERS).status_code == 422
        export_path = "/api/sessions/history-session/export"
        assert client.get(export_path).status_code == 401
        exported = client.get(export_path, headers=HEADERS)
        assert exported.status_code == 200
        assert exported.headers["content-type"].startswith("application/json")
        assert exported.json()["id"] == "history-session"
        exported_messages = exported.json()["messages"]
        assert [message["role"] for message in exported_messages] == [
            "user",
            "assistant",
            "user",
            "assistant",
            "tool",
            "assistant",
        ]
        assert exported_messages[3]["tool_calls"] == protocol_messages[0]["tool_calls"]
        assert exported_messages[4]["tool_call_id"] == "call-1"
        assert exported_messages[4]["content"] == "ok"
        assert exported_messages[5]["content"] == "second answer"
        with store.connection() as connection:
            connection.execute(
                "INSERT INTO session_message_archive "
                "(session_id,sequence,id,run_id,role,content,protocol_data,created_at,archived_at) "
                "VALUES('history-session',0,'archived-first',NULL,'user','archived prompt',NULL,?,?)",
                ("2026-12-06T11:59:00+00:00", "2026-12-07T12:00:00+00:00"),
            )
        archived_page = client.get(
            f"{path}?limit=1&order=oldest&include_compacted=true", headers=HEADERS
        )
        assert archived_page.status_code == 200
        assert archived_page.json()["data"] == [
            {
                "id": "archived-first",
                "session_id": "history-session",
                "role": "user",
                "content": "archived prompt",
                "timestamp": "2026-12-06T11:59:00+00:00",
                "compacted": True,
            }
        ]
        assert archived_page.json()["pagination"]["include_compacted"] is True
        assert client.get(f"{path}?include_compacted=yes", headers=HEADERS).status_code == 400


def test_hermes_timeline_can_page_and_jump_across_compression_lineage(
    workspace_tmp_path: Path,
) -> None:
    store = RunStore(workspace_tmp_path / "api-server-hermes-timeline-lineage.sqlite3")
    app = create_app(FixtureProvider(), SecretStr(TOKEN), store=store)
    with TestClient(app) as client:
        with store.connection() as connection:
            for session_id, parent_id, created, ended, reason in (
                (
                    "timeline-root",
                    None,
                    "2026-12-06T11:00:00+00:00",
                    "2026-12-06T11:59:00+00:00",
                    "compression",
                ),
                ("timeline-tip", "timeline-root", "2026-12-06T12:00:00+00:00", None, None),
            ):
                connection.execute(
                    "INSERT INTO sessions(id,parent_session_id,channel,account_id,title,created_at,"
                    "updated_at,ended_at,end_reason) VALUES(?,?,'cli','local-user',?,?,?,?,?)",
                    (session_id, parent_id, session_id, created, created, ended, reason),
                )
                connection.execute(
                    "INSERT INTO cli_chat_config(session_id,model,workspace,mode) "
                    "VALUES(?, 'fixture/model', NULL, 'observe')",
                    (session_id,),
                )
            for session_id, message_id, content, timestamp in (
                (
                    "timeline-root",
                    "timeline-root-prompt",
                    "root prompt",
                    "2026-12-06T11:30:00+00:00",
                ),
                ("timeline-tip", "timeline-tip-prompt", "tip prompt", "2026-12-06T12:01:00+00:00"),
            ):
                connection.execute(
                    "INSERT INTO messages(id,session_id,sequence,role,content,created_at) "
                    "VALUES(?,?,1,'user',?,?)",
                    (message_id, session_id, content, timestamp),
                )

        timeline = "/api/sessions/timeline-tip/timeline"
        first = client.get(f"{timeline}?include_ancestors=true&limit=1", headers=HEADERS)
        assert first.status_code == 200
        assert first.json()["entries"][0]["source_session_id"] == "timeline-root"
        assert first.json()["pagination"]["next_cursor_session_id"] == "timeline-root"
        second = client.get(
            f"{timeline}?include_ancestors=true&limit=1&after_row_id=1&after_session_id=timeline-root",
            headers=HEADERS,
        )
        assert second.status_code == 200
        assert second.json()["entries"][0]["preview"] == "tip prompt"
        assert second.json()["pagination"]["has_more"] is False
        around = client.get(
            "/api/sessions/timeline-tip/messages/around?row_id=1&source_session_id=timeline-root",
            headers=HEADERS,
        )
        assert around.status_code == 200
        assert around.json()["messages"][0]["content"] == "root prompt"
        invalid = client.get(
            "/api/sessions/timeline-tip/messages/around?row_id=1&source_session_id=unrelated",
            headers=HEADERS,
        )
        assert invalid.status_code == 404


def test_hermes_session_fork_copies_a_local_transcript_independently(
    workspace_tmp_path: Path,
) -> None:
    store = RunStore(workspace_tmp_path / "api-server-hermes-session-fork.sqlite3")
    app = create_app(FixtureProvider(), SecretStr(TOKEN), store=store)
    with TestClient(app) as client:
        fork_path = "/api/sessions/source-session/fork"
        assert client.post(fork_path, json={}).status_code == 401
        capabilities = client.get("/v1/capabilities", headers=HEADERS).json()
        assert capabilities["features"]["native_session_fork"] is True
        assert capabilities["features"]["native_session_fork_idempotency"] is True
        assert capabilities["features"]["native_session_latest_descendant"] is True
        assert capabilities["endpoints"]["session_fork"] == {
            "method": "POST",
            "path": "/api/sessions/{session_id}/fork",
        }
        assert client.post(fork_path, headers=HEADERS, json={}).status_code == 404
        source = client.post(
            "/api/sessions",
            headers=HEADERS,
            json={"id": "source-session", "model": "fixture/model", "title": "Source"},
        )
        assert source.status_code == 201
        assert client.get(
            "/api/sessions/source-session/latest-descendant", headers=HEADERS
        ).json() == {
            "requested_session_id": "source-session",
            "session_id": "source-session",
            "path": ["source-session"],
            "changed": False,
        }
        with store.connection() as connection:
            for sequence, role, content in (
                (1, "user", "first request"),
                (2, "assistant", "first answer"),
            ):
                connection.execute(
                    "INSERT INTO messages(id,session_id,run_id,sequence,role,content,created_at) "
                    "VALUES(?,?,NULL,?,?,?,?)",
                    (
                        f"fork-source-{sequence}",
                        "source-session",
                        sequence,
                        role,
                        content,
                        f"2026-12-06T12:00:0{sequence}+00:00",
                    ),
                )
            connection.execute(
                "UPDATE messages SET protocol_data=? WHERE id='fork-source-2'",
                (
                    json.dumps(
                        {
                            "messages": [
                                {
                                    "role": "assistant",
                                    "content": None,
                                    "tool_calls": [
                                        {
                                            "id": "fork-call-1",
                                            "type": "function",
                                            "function": {
                                                "name": "workspace.list_files",
                                                "arguments": "{}",
                                            },
                                        }
                                    ],
                                },
                                {
                                    "role": "tool",
                                    "tool_call_id": "fork-call-1",
                                    "content": '{"items":[]}',
                                },
                                {"role": "assistant", "content": "first answer"},
                            ]
                        }
                    ),
                ),
            )

        fork = client.post(
            fork_path,
            headers=HEADERS,
            json={"id": "child-session", "title": "Independent branch"},
        )
        assert fork.status_code == 201
        assert fork.json()["object"] == "hermes.session"
        assert fork.json()["session"]["id"] == "child-session"
        assert fork.json()["session"]["parent_session_id"] == "source-session"
        assert fork.json()["session"]["model"] == "fixture/model"
        assert fork.json()["session"]["title"] == "Independent branch"
        assert fork.json()["session"]["message_count"] == 2
        assert CLIChatStore(store).get_protocol_history("child-session") == [
            {"role": "user", "content": "first request"},
            {
                "role": "assistant",
                "content": None,
                "tool_calls": [
                    {
                        "id": "fork-call-1",
                        "type": "function",
                        "function": {"name": "workspace.list_files", "arguments": "{}"},
                    }
                ],
            },
            {"role": "tool", "tool_call_id": "fork-call-1", "content": '{"items":[]}'},
            {"role": "assistant", "content": "first answer"},
        ]
        source_descendant = client.get(
            "/api/sessions/source-session/latest-descendant", headers=HEADERS
        ).json()
        assert source_descendant["session_id"] == "source-session"
        assert source_descendant["changed"] is False
        assert (
            client.get("/api/sessions/child-session/latest-descendant", headers=HEADERS).json()[
                "session_id"
            ]
            == "child-session"
        )
        assert (
            client.get(
                "/api/sessions/missing-session/latest-descendant", headers=HEADERS
            ).status_code
            == 404
        )
        source_session = client.get("/api/sessions/source-session", headers=HEADERS).json()[
            "session"
        ]
        assert source_session["end_reason"] == "branched"
        assert isinstance(source_session["ended_at"], str)
        assert (
            client.post(
                fork_path,
                headers=HEADERS,
                json={"id": "second-child"},
            ).status_code
            == 409
        )
        assert (
            client.post(
                "/api/sessions/source-session/chat",
                headers=HEADERS,
                json={"input": "A branched session cannot accept another turn."},
            ).status_code
            == 409
        )
        with pytest.raises(ValueError, match="ended because it was branched"):
            store.create_run(
                objective="A branched session cannot accept another turn.",
                acceptance_criteria=["The ended session is rejected."],
                workspace=None,
                mode="observe",
                model="fixture/model",
                hermes_session_id="source-session",
                hermes_session_input="Try another turn",
            )
        source_messages = client.get(
            "/api/sessions/source-session/messages", headers=HEADERS
        ).json()["data"]
        fork_messages = client.get("/api/sessions/child-session/messages", headers=HEADERS).json()[
            "data"
        ]
        assert [item["content"] for item in fork_messages] == [
            item["content"] for item in source_messages
        ]
        assert {item["id"] for item in source_messages}.isdisjoint(
            item["id"] for item in fork_messages
        )
        assert (
            _patch_session_metadata(client, "source-session", {"title": "Renamed"}).status_code
            == 200
        )
        assert _get_hermes_session(client, "source-session")["title"] == "Renamed"
        assert (
            client.get("/api/sessions/child-session", headers=HEADERS).json()["session"]["title"]
            == "Independent branch"
        )
        assert (
            client.get("/api/sessions/child-session", headers=HEADERS).json()["session"][
                "parent_session_id"
            ]
            == "source-session"
        )
        assert (
            client.post(fork_path, headers=HEADERS, json={"id": "source-session"}).status_code
            == 409
        )
        assert (
            client.post(
                fork_path,
                headers=HEADERS,
                json={"id": "a", "session_id": "b"},
            ).status_code
            == 422
        )
        assert (
            client.post(fork_path, headers=HEADERS, json={"model": "fixture/model"}).status_code
            == 422
        )

        active = client.post(
            "/api/sessions",
            headers=HEADERS,
            json={"id": "active-session", "model": "fixture/model"},
        )
        assert active.status_code == 201
        store.create_run(
            objective="Keep this session active for the fork guard.",
            acceptance_criteria=["The session remains unmodified."],
            workspace=None,
            mode="observe",
            model="fixture/model",
            hermes_session_id="active-session",
            hermes_session_input="active turn",
        )
        assert (
            client.post("/api/sessions/active-session/fork", headers=HEADERS, json={}).status_code
            == 409
        )


def test_hermes_session_fork_is_revision_fenced_and_idempotent(workspace_tmp_path: Path) -> None:
    store = RunStore(workspace_tmp_path / "api-server-hermes-session-fork-receipts.sqlite3")
    app = create_app(FixtureProvider(), SecretStr(TOKEN), store=store)
    with TestClient(app) as client:
        created = client.post(
            "/api/sessions",
            headers=HEADERS,
            json={"id": "fork-fenced-source", "model": "fixture/model", "title": "Source"},
        )
        assert created.status_code == 201
        snapshot = client.get(
            "/api/sessions/fork-fenced-source/mutation-snapshot", headers=HEADERS
        ).json()
        body = {
            "request_id": "fork-once",
            "expected_revision": snapshot["runtime_revision"],
            "expected_generation": snapshot["runtime_generation"],
            "title": "Child copy",
        }
        stale = client.post(
            "/api/sessions/fork-fenced-source/fork",
            headers=HEADERS,
            json={**body, "expected_revision": snapshot["runtime_revision"] + 1},
        )
        assert stale.status_code == 409, stale.text
        assert stale.json()["detail"] == "session_revision_conflict"
        assert (
            "end_reason"
            not in client.get("/api/sessions/fork-fenced-source", headers=HEADERS).json()["session"]
        )

        first = client.post("/api/sessions/fork-fenced-source/fork", headers=HEADERS, json=body)
        assert first.status_code == 201
        first_session = first.json()["session"]
        assert first_session["parent_session_id"] == "fork-fenced-source"
        assert first_session["title"] == "Child copy"
        assert first.json()["replayed"] is False

        retry = client.post("/api/sessions/fork-fenced-source/fork", headers=HEADERS, json=body)
        assert retry.status_code == 201
        assert retry.json()["replayed"] is True
        assert retry.json()["session"]["id"] == first_session["id"]

        changed = client.post(
            "/api/sessions/fork-fenced-source/fork",
            headers=HEADERS,
            json={**body, "title": "Different child"},
        )
        assert changed.status_code == 409
        assert changed.json()["detail"] == "mutation_idempotency_conflict"


def test_hermes_session_reset_is_revision_fenced_and_idempotent(
    workspace_tmp_path: Path,
) -> None:
    store = RunStore(workspace_tmp_path / "api-server-hermes-session-reset-receipts.sqlite3")
    app = create_app(FixtureProvider(), SecretStr(TOKEN), store=store)
    with TestClient(app) as client:
        reset_path = "/api/sessions/reset-source/reset"
        body = {"request_id": "reset-once", "expected_revision": 0}
        assert client.post(reset_path, json=body).status_code == 401
        capabilities = client.get("/v1/capabilities", headers=HEADERS).json()
        assert capabilities["features"]["native_session_reset"] is True
        assert capabilities["features"]["native_session_reset_idempotency"] is True
        assert capabilities["endpoints"]["session_reset"] == {
            "method": "POST",
            "path": "/api/sessions/{session_id}/reset",
        }
        assert client.post(reset_path, headers=HEADERS, json=body).status_code == 404

        created = client.post(
            "/api/sessions",
            headers=HEADERS,
            json={"id": "reset-source", "model": "fixture/model", "title": "Fresh start"},
        )
        assert created.status_code == 201
        with store.connection() as connection:
            connection.execute(
                "INSERT INTO messages(id,session_id,run_id,sequence,role,content,created_at) "
                "VALUES('reset-source-message','reset-source',NULL,1,'user','keep old history',?)",
                ("2026-12-09T12:00:00+00:00",),
            )
        snapshot = client.get(
            "/api/sessions/reset-source/mutation-snapshot", headers=HEADERS
        ).json()
        body["expected_revision"] = snapshot["runtime_revision"]
        body["expected_generation"] = snapshot["runtime_generation"]

        stale = client.post(
            reset_path,
            headers=HEADERS,
            json={**body, "expected_revision": snapshot["runtime_revision"] + 1},
        )
        assert stale.status_code == 409
        assert stale.json()["detail"] == "session_revision_conflict"
        assert (
            "end_reason"
            not in client.get("/api/sessions/reset-source", headers=HEADERS).json()["session"]
        )

        first = client.post(reset_path, headers=HEADERS, json=body)
        assert first.status_code == 201
        child = first.json()["session"]
        assert first.json()["replayed"] is False
        assert child["id"].startswith("reset_")
        assert child["parent_session_id"] == "reset-source"
        assert child["title"] == "Fresh start"
        assert child["model"] == "fixture/model"
        assert child["message_count"] == 0
        assert (
            client.get("/api/sessions/reset-source", headers=HEADERS).json()["session"][
                "end_reason"
            ]
            == "session_reset"
        )
        old_messages = client.get("/api/sessions/reset-source/messages", headers=HEADERS).json()[
            "data"
        ]
        assert [message["content"] for message in old_messages] == ["keep old history"]
        assert (
            client.get(f"/api/sessions/{child['id']}/messages", headers=HEADERS).json()["data"]
            == []
        )

        retry = client.post(reset_path, headers=HEADERS, json=body)
        assert retry.status_code == 201
        assert retry.json()["replayed"] is True
        assert retry.json()["session"]["id"] == child["id"]
        changed = client.post(
            reset_path,
            headers=HEADERS,
            json={**body, "expected_revision": snapshot["runtime_revision"] + 1},
        )
        assert changed.status_code == 409
        assert changed.json()["detail"] == "mutation_idempotency_conflict"

        active = client.post(
            "/api/sessions",
            headers=HEADERS,
            json={"id": "reset-active", "model": "fixture/model"},
        )
        assert active.status_code == 201
        active_snapshot = client.get(
            "/api/sessions/reset-active/mutation-snapshot", headers=HEADERS
        ).json()
        store.create_run(
            objective="Keep the reset target active.",
            acceptance_criteria=["The active session is not reset."],
            workspace=None,
            mode="observe",
            model="fixture/model",
            hermes_session_id="reset-active",
            hermes_session_input="active turn",
        )
        blocked = client.post(
            "/api/sessions/reset-active/reset",
            headers=HEADERS,
            json={
                "request_id": "reset-active-once",
                "expected_revision": active_snapshot["runtime_revision"],
                "expected_generation": active_snapshot["runtime_generation"],
            },
        )
        assert blocked.status_code == 409
        assert blocked.json()["detail"] == "Cannot reset a session while its run is active."


def test_hermes_session_latest_descendant_follows_compression_not_forks(
    workspace_tmp_path: Path,
) -> None:
    store = RunStore(workspace_tmp_path / "api-server-session-latest-descendant.sqlite3")
    app = create_app(FixtureProvider(), SecretStr(TOKEN), store=store)
    now = datetime.now(UTC).isoformat()
    records = (
        (
            "compression-root",
            None,
            "2026-12-01T00:00:00+00:00",
            "2026-12-01T00:01:00+00:00",
            "compression",
        ),
        (
            "compression-middle",
            "compression-root",
            "2026-12-01T00:02:00+00:00",
            "2026-12-01T00:03:00+00:00",
            "compression",
        ),
        ("compression-tip", "compression-middle", "2026-12-01T00:04:00+00:00", None, None),
        ("fork-root", None, "2026-12-02T00:00:00+00:00", "2026-12-02T00:01:00+00:00", "branched"),
        ("fork-child", "fork-root", "2026-12-02T00:02:00+00:00", None, None),
    )
    with store.connection() as connection:
        for session_id, parent_id, created_at, ended_at, end_reason in records:
            connection.execute(
                "INSERT INTO sessions(id,parent_session_id,channel,account_id,title,created_at,"
                "updated_at,ended_at,end_reason) VALUES(?,?,'cli','local-user',?,?,?,?,?)",
                (session_id, parent_id, session_id, created_at, now, ended_at, end_reason),
            )
            connection.execute(
                "INSERT INTO cli_chat_config(session_id,model,workspace,mode) "
                "VALUES(?, 'fixture/model', NULL, 'observe')",
                (session_id,),
            )

    with TestClient(app) as client:
        root = client.get("/api/sessions/compression-root/latest-descendant", headers=HEADERS)
        assert root.status_code == 200
        assert root.json() == {
            "requested_session_id": "compression-root",
            "session_id": "compression-tip",
            "path": ["compression-root", "compression-middle", "compression-tip"],
            "changed": True,
        }
        middle = client.get("/api/sessions/compression-middle/latest-descendant", headers=HEADERS)
        assert middle.json()["path"] == ["compression-middle", "compression-tip"]
        assert middle.json()["session_id"] == "compression-tip"
        fork = client.get("/api/sessions/fork-root/latest-descendant", headers=HEADERS)
        assert fork.status_code == 200
        assert fork.json() == {
            "requested_session_id": "fork-root",
            "session_id": "fork-root",
            "path": ["fork-root"],
            "changed": False,
        }


def test_hermes_session_tool_call_history_is_bounded_and_excludes_internal_tools(
    workspace_tmp_path: Path,
) -> None:
    store = RunStore(workspace_tmp_path / "api-server-hermes-session-tool-calls.sqlite3")
    app = create_app(FixtureProvider(), SecretStr(TOKEN), store=store)
    with TestClient(app) as client:
        assert client.get("/api/sessions/tool-session/tool-calls").status_code == 401
        created = client.post(
            "/api/sessions",
            headers=HEADERS,
            json={"id": "tool-session", "model": "fixture/model"},
        )
        assert created.status_code == 201
        capabilities = client.get("/v1/capabilities", headers=HEADERS).json()
        assert capabilities["features"]["native_session_tool_call_details"] is False
        assert capabilities["features"]["session_tool_calls_local_subset"] is True
        assert capabilities["endpoints"]["session_tool_calls"] == {
            "method": "GET",
            "path": "/api/sessions/{session_id}/tool-calls",
        }

        run = store.create_run(
            objective="Test the session tool history projection.",
            acceptance_criteria=["Only public completed call details are returned."],
            workspace=None,
            mode="observe",
            model="fixture/model",
            hermes_session_id="tool-session",
            hermes_session_input="List the requested item.",
        )
        run_id = run["id"]
        now = "2026-12-07T12:00:00+00:00"
        with store.connection() as connection:
            connection.execute(
                "INSERT INTO messages(id,session_id,run_id,sequence,role,content,created_at) "
                "VALUES('tool-history-assistant','tool-session',?,1,'assistant','Done.',?)",
                (run_id, now),
            )
            for call_id, name, internal, result in (
                (
                    "a-public-call",
                    "workspace.list_files",
                    False,
                    '{"ok":true,"items":["README.md"]}',
                ),
                (
                    "z-large-call",
                    "workspace.read_file",
                    False,
                    json.dumps({"content": "é" * 18_000}),
                ),
                (
                    "internal-call",
                    "verification.inspect",
                    True,
                    '{"ok":true,"items":["README.md"]}',
                ),
            ):
                connection.execute(
                    "INSERT INTO tool_calls(id,task_id,run_id,tool_name,tool_version,arguments,"
                    "idempotency_key,state,result,error,created_at,updated_at,provider_call_id) "
                    "VALUES(?,NULL,?,?, '1',?,?,'completed',?,NULL,?,?,?)",
                    (
                        f"row-{call_id}",
                        run_id,
                        name,
                        '{"path":"."}',
                        f"key-{call_id}",
                        result,
                        now,
                        now,
                        call_id,
                    ),
                )
                RunStore.record_event(
                    connection,
                    run_id,
                    "tool.intended",
                    {"call_id": call_id, "tool": name, "internal": internal},
                )

        page = client.get("/api/sessions/tool-session/tool-calls?limit=1", headers=HEADERS)
        assert page.status_code == 200
        assert page.json() == {
            "object": "list",
            "session_id": "tool-session",
            "data": [
                {
                    "id": "a-public-call",
                    "run_id": run_id,
                    "name": "workspace.list_files",
                    "version": "1",
                    "arguments": {"path": "."},
                    "state": "completed",
                    "result": {"ok": True, "items": ["README.md"]},
                    "timestamp": now,
                }
            ],
            "pagination": {"limit": 1, "offset": 0, "total": 2},
        }
        large_result = client.get(
            "/api/sessions/tool-session/tool-calls?limit=1&offset=1", headers=HEADERS
        ).json()["data"][0]["result"]
        assert large_result["truncated"] is True
        assert len(large_result["preview"].encode("utf-8")) <= 32 * 1024
        assert client.get("/api/sessions/missing/tool-calls", headers=HEADERS).status_code == 404
        assert (
            client.get(
                "/api/sessions/tool-session/tool-calls?limit=101", headers=HEADERS
            ).status_code
            == 422
        )


def test_hermes_session_export_can_include_compression_ancestors(
    workspace_tmp_path: Path,
) -> None:
    store = RunStore(workspace_tmp_path / "api-server-hermes-session-export-lineage.sqlite3")
    app = create_app(FixtureProvider(), SecretStr(TOKEN), store=store)
    with TestClient(app) as client:
        with store.connection() as connection:
            for session_id, parent_id, created, ended, reason in (
                (
                    "export-root",
                    None,
                    "2026-12-06T11:00:00+00:00",
                    "2026-12-06T11:59:00+00:00",
                    "compression",
                ),
                ("export-tip", "export-root", "2026-12-06T12:00:00+00:00", None, None),
            ):
                connection.execute(
                    "INSERT INTO sessions(id,parent_session_id,channel,account_id,title,created_at,"
                    "updated_at,ended_at,end_reason) VALUES(?,?,'cli','local-user',?,?,?,?,?)",
                    (session_id, parent_id, session_id, created, created, ended, reason),
                )
                connection.execute(
                    "INSERT INTO cli_chat_config(session_id,model,workspace,mode) "
                    "VALUES(?, 'fixture/model', NULL, 'observe')",
                    (session_id,),
                )
            for session_id, message_id, content, timestamp in (
                (
                    "export-root",
                    "export-root-prompt",
                    "prompt before compression",
                    "2026-12-06T11:30:00+00:00",
                ),
                (
                    "export-tip",
                    "export-tip-prompt",
                    "prompt after compression",
                    "2026-12-06T12:01:00+00:00",
                ),
            ):
                connection.execute(
                    "INSERT INTO messages(id,session_id,sequence,role,content,created_at) "
                    "VALUES(?,?,1,'user',?,?)",
                    (message_id, session_id, content, timestamp),
                )

        export_path = "/api/sessions/export-tip/export"
        default_export = client.get(export_path, headers=HEADERS)
        assert default_export.status_code == 200
        assert [message["content"] for message in default_export.json()["messages"]] == [
            "prompt after compression"
        ]
        lineage_export = client.get(f"{export_path}?include_ancestors=true", headers=HEADERS)
        assert lineage_export.status_code == 200
        assert [
            (message["session_id"], message["content"])
            for message in lineage_export.json()["messages"]
        ] == [
            ("export-root", "prompt before compression"),
            ("export-tip", "prompt after compression"),
        ]


def test_hermes_session_export_includes_saved_tool_protocol_messages(
    workspace_tmp_path: Path,
) -> None:
    store = RunStore(workspace_tmp_path / "api-server-hermes-session-protocol-export.sqlite3")
    app = create_app(FixtureProvider(), SecretStr(TOKEN), store=store)
    protocol = [
        {
            "role": "assistant",
            "content": None,
            "tool_calls": [
                {
                    "id": "export-call-1",
                    "type": "function",
                    "function": {"name": "workspace.list_files", "arguments": "{}"},
                }
            ],
        },
        {"role": "tool", "tool_call_id": "export-call-1", "content": '{"items":[]}'},
        {"role": "assistant", "content": "The directory is empty."},
    ]
    with TestClient(app) as client:
        created = client.post(
            "/api/sessions",
            headers=HEADERS,
            json={"id": "protocol-export", "model": "fixture/model"},
        )
        assert created.status_code == 201
        run_id = store.create_run(
            objective="Create a tool-assisted export fixture",
            acceptance_criteria=[],
            workspace=None,
            mode="observe",
            model="fixture/model",
        )["id"]
        CLIChatStore(store).append_turn(
            "protocol-export",
            run_id=run_id,
            model="fixture/model",
            workspace=None,
            mode="observe",
            user_message="List the directory.",
            assistant_message="The directory is empty.",
            protocol_messages=protocol,
        )

        exported = client.get("/api/sessions/protocol-export/export", headers=HEADERS)
        assert exported.status_code == 200
        messages = exported.json()["messages"]
        assert [message["role"] for message in messages] == [
            "user",
            "assistant",
            "tool",
            "assistant",
        ]
        assert messages[1]["tool_calls"] == protocol[0]["tool_calls"]
        assert messages[2]["tool_call_id"] == "export-call-1"
        assert messages[3]["content"] == "The directory is empty."


def test_saved_session_protocol_omits_internal_tool_calls_and_results(
    workspace_tmp_path: Path,
) -> None:
    store = RunStore(workspace_tmp_path / "api-server-session-public-protocol.sqlite3")
    run_id = store.create_run(
        objective="Keep private coordinator tools out of session replay",
        acceptance_criteria=[],
        workspace=None,
        mode="observe",
        model="fixture/model",
    )["id"]
    now = "2026-12-07T12:00:00+00:00"
    calls = [
        (
            "public-call",
            "workspace.list_files",
            False,
            '{"items":["README.md"]}',
        ),
        (
            "internal-call",
            "verification.inspect",
            True,
            '{"private":"coordinator detail"}',
        ),
    ]
    assistant = {
        "role": "assistant",
        "content": None,
        "tool_calls": [
            {
                "id": call_id,
                "type": "function",
                "function": {"name": name, "arguments": "{}"},
            }
            for call_id, name, _internal, _result in calls
        ],
    }
    with store.connection() as connection:
        store.record_event(
            connection,
            run_id,
            "model.message",
            {"inference_id": "00000000-0000-4000-8000-000000000001", "message": assistant},
        )
        for call_id, name, internal, result in calls:
            connection.execute(
                "INSERT INTO tool_calls(id,task_id,run_id,tool_name,tool_version,arguments,"
                "idempotency_key,state,result,error,created_at,updated_at,provider_call_id) "
                "VALUES(?,NULL,?,?, '1','{}',?,'completed',?,NULL,?,?,?)",
                (
                    f"row-{call_id}",
                    run_id,
                    name,
                    f"key-{call_id}",
                    result,
                    now,
                    now,
                    call_id,
                ),
            )
            store.record_event(
                connection,
                run_id,
                "tool.intended",
                {"call_id": call_id, "tool": name, "internal": internal},
            )
            store.record_event(
                connection,
                run_id,
                "tool.completed",
                {"call_id": call_id, "internal": internal},
            )

    assert store.conversation_messages(run_id) == [
        {
            "role": "assistant",
            "content": None,
            "tool_calls": [assistant["tool_calls"][0]],
        },
        {"role": "tool", "tool_call_id": "public-call", "content": calls[0][3]},
    ]


def test_hermes_session_chat_submits_a_durable_coordinator_run(
    workspace_tmp_path: Path,
) -> None:
    store = RunStore(workspace_tmp_path / "api-server-hermes-session-chat.sqlite3")
    app = create_app(FixtureProvider(), SecretStr(TOKEN), store=store)
    with TestClient(app) as client:
        path = "/api/sessions/chat-session/chat/submit"
        assert client.post(path, json={"input": "Hello"}).status_code == 401
        capabilities = client.get("/v1/capabilities", headers=HEADERS).json()
        assert capabilities["features"]["native_session_chat_submit"] is False
        assert capabilities["features"]["session_chat_submit_local_subset"] is True
        assert capabilities["features"]["native_session_chat_sync"] is True
        assert capabilities["features"]["native_session_chat_stream"] is True
        assert capabilities["endpoints"]["session_chat_stream"] == {
            "method": "POST",
            "path": "/api/sessions/{session_id}/chat/stream",
        }
        assert capabilities["endpoints"]["session_chat_submit"] == {
            "method": "POST",
            "path": "/api/sessions/{session_id}/chat/submit",
        }
        assert capabilities["endpoints"]["session_chat_sync"] == {
            "method": "POST",
            "path": "/api/sessions/{session_id}/chat",
        }
        assert client.post(path, headers=HEADERS, json={"input": "Hello"}).status_code == 404
        created = client.post(
            "/api/sessions",
            headers=HEADERS,
            json={"id": "chat-session", "model": "fixture/model"},
        )
        assert created.status_code == 201

        headers = {**HEADERS, "Idempotency-Key": "hermes-session-chat-1"}
        response = client.post(
            path,
            headers=headers,
            json={"input": "Hello from the session API", "instructions": "Be concise."},
        )
        assert response.status_code == 202
        accepted = response.json()
        assert accepted["object"] == "hermes.session.chat.submit"
        assert accepted["session_id"] == "chat-session"
        assert accepted["run_id"]
        assert accepted["status"] == "accepted"
        assert accepted["events_url"] == f"/v1/runs/{accepted['run_id']}/events"
        assert accepted["replayed"] is False
        replay = client.post(
            path,
            headers=headers,
            json={"input": "Hello from the session API", "instructions": "Be concise."},
        )
        assert replay.status_code == 202
        assert replay.json()["run_id"] == accepted["run_id"]
        assert replay.json()["replayed"] is True
        run = store.get_run(accepted["run_id"])
        assert run is not None
        assert run["model"] == "fixture/model"
        events = store.list_events(accepted["run_id"])
        queued = next(event for event in events if event["event_type"] == "run.queued")
        assert queued["payload"]["hermes_session_id"] == "chat-session"
        assert queued["payload"]["hermes_session_input"] == "Hello from the session API"
        assert queued["payload"]["hermes_session_history"] == []

        client.post(
            "/api/sessions",
            headers=HEADERS,
            json={"id": "already-active-chat", "model": "fixture/model"},
        )
        store.create_run(
            objective="Keep the session busy for the chat admission guard.",
            acceptance_criteria=["A second turn is refused."],
            workspace=None,
            mode="observe",
            model="fixture/model",
            hermes_session_id="already-active-chat",
            hermes_session_input="First turn",
        )
        assert (
            client.post(
                "/api/sessions/already-active-chat/chat/submit",
                headers=HEADERS,
                json={"input": "Second turn"},
            ).status_code
            == 409
        )

        assert client.post(path, headers=HEADERS, json={}).status_code == 422
        assert (
            client.post(
                path,
                headers=HEADERS,
                json={"input": "Hello", "message": "Hello"},
            ).status_code
            == 422
        )
        assert (
            client.post(
                path, headers=HEADERS, json={"input": "Hello", "model": "other"}
            ).status_code
            == 422
        )


def test_hermes_session_chat_stream_uses_durable_run_events(
    workspace_tmp_path: Path,
) -> None:
    store = RunStore(workspace_tmp_path / "api-server-hermes-session-chat-stream.sqlite3")
    provider = FixtureProvider()
    provider.stream_gate = threading.Event()
    app = create_app(provider, SecretStr(TOKEN), store=store)
    with TestClient(app) as client:
        created = client.post(
            "/api/sessions",
            headers=HEADERS,
            json={"id": "stream-session", "model": "fixture/model"},
        )
        assert created.status_code == 201
        assert (
            client.post(
                "/api/sessions/stream-session/chat/stream", json={"input": "Unauthenticated"}
            ).status_code
            == 401
        )
        with client.stream(
            "POST",
            "/api/sessions/stream-session/chat/stream",
            headers=HEADERS,
            json={"input": "Stream this turn"},
        ) as response:
            assert response.status_code == 200
            assert response.headers["content-type"].startswith("text/event-stream")
            lines = iter(response.iter_lines())
            assert next(lines) == "event: run.started"
            data = json.loads(next(lines).removeprefix("data: "))
            assert data["session_id"] == "stream-session"
            run_id = data["run_id"]
            for line in lines:
                if line == "event: assistant.delta":
                    delta = json.loads(next(lines).removeprefix("data: "))
                    assert delta["delta"] == "hello"
                    break
            else:
                pytest.fail("Session stream ended before its first assistant delta.")
        run = store.get_run(run_id)
        assert run is not None
        assert run["model"] == "fixture/model"


def test_hermes_session_chat_waits_for_a_durable_coordinator_result(
    workspace_tmp_path: Path,
) -> None:
    store = RunStore(workspace_tmp_path / "api-server-hermes-session-chat-sync.sqlite3")
    app = create_app(FixtureProvider(), SecretStr(TOKEN), store=store)
    with TestClient(app) as client:
        path = "/api/sessions/sync-session/chat"
        assert client.post(path, json={"input": "Hello"}).status_code == 401
        created = client.post(
            "/api/sessions",
            headers=HEADERS,
            json={"id": "sync-session", "model": "fixture/model"},
        )
        assert created.status_code == 201
        response = client.post(path, headers=HEADERS, json={"input": "Return a short greeting"})
        assert response.status_code == 200
        result = response.json()
        assert result["object"] == "hermes.session.chat.completion"
        assert result["session_id"] == "sync-session"
        assert result["message"]["role"] == "assistant"
        assert isinstance(result["message"]["content"], str)
        assert result["usage"]["unmeasured_calls"] >= 0
        assert result["runtime"]["model"] == "fixture/model"
        run_id = result["xaa"]["run_id"]
        run = store.get_run(run_id)
        assert run is not None
        assert result["xaa"]["run_status"] == run["state"]
        assert result["xaa"]["events_url"] == f"/v1/runs/{run_id}/events"


def test_hermes_session_chat_replays_ordered_tool_protocol_history(
    workspace_tmp_path: Path,
) -> None:
    store = RunStore(workspace_tmp_path / "api-server-hermes-session-protocol.sqlite3")
    provider = FixtureProvider()
    app = create_app(provider, SecretStr(TOKEN), store=store)
    protocol = [
        {
            "role": "assistant",
            "content": None,
            "tool_calls": [
                {
                    "id": "prior-call-1",
                    "type": "function",
                    "function": {"name": "workspace.list_files", "arguments": "{}"},
                }
            ],
        },
        {"role": "tool", "tool_call_id": "prior-call-1", "content": '{"items":["README.md"]}'},
        {"role": "assistant", "content": "I found README.md."},
    ]
    with TestClient(app) as client:
        created = client.post(
            "/api/sessions",
            headers=HEADERS,
            json={"id": "protocol-session", "model": "fixture/model"},
        )
        assert created.status_code == 201
        prior_run = store.create_run(
            objective="Prior fixture turn",
            acceptance_criteria=[],
            workspace=None,
            mode="observe",
            model="fixture/model",
        )["id"]
        CLIChatStore(store).append_turn(
            "protocol-session",
            run_id=prior_run,
            model="fixture/model",
            workspace=None,
            mode="observe",
            user_message="List the files.",
            assistant_message="I found README.md.",
            protocol_messages=protocol,
        )

        response = client.post(
            "/api/sessions/protocol-session/chat",
            headers=HEADERS,
            json={"input": "What did the listing show?"},
        )
        assert response.status_code == 200, response.text
        assert provider.last_chat_messages is not None
        history_start = next(
            index
            for index, message in enumerate(provider.last_chat_messages)
            if message.get("role") == "user" and message.get("content") == "List the files."
        )
        assert provider.last_chat_messages[history_start : history_start + 4] == [
            {"role": "user", "content": "List the files."},
            *protocol,
        ]
        assert any(
            message.get("content") == "What did the listing show?"
            for message in provider.last_chat_messages
        )


def test_hermes_session_model_lock_persists_only_available_models(
    workspace_tmp_path: Path,
) -> None:
    class TwoModelFixtureProvider(FixtureProvider):
        async def models(self) -> list[ModelInfo]:
            return [ModelInfo(id="fixture/model"), ModelInfo(id="fixture/alternate")]

    store = RunStore(workspace_tmp_path / "api-server-hermes-model-lock.sqlite3")
    app = create_app(
        TwoModelFixtureProvider(),
        SecretStr(TOKEN),
        store=store,
    )
    with TestClient(app) as client:
        path = "/api/sessions/model-lock-session/model"
        assert client.post(path, json={"model": "fixture/model"}).status_code == 401
        capabilities = client.get("/v1/capabilities", headers=HEADERS).json()
        assert capabilities["features"]["native_session_model_lock"] is True
        assert capabilities["endpoints"]["session_model_lock"] == {
            "method": "POST",
            "path": "/api/sessions/{session_id}/model",
        }
        assert (
            client.post(path, headers=HEADERS, json={"model": "fixture/model"}).status_code == 404
        )
        created = client.post(
            "/api/sessions",
            headers=HEADERS,
            json={"id": "model-lock-session", "model": "fixture/model"},
        )
        assert created.status_code == 201

        locked = client.post(
            path,
            headers=HEADERS,
            json={"model_id": "fixture/alternate", "provider_id": "lm-studio"},
        )
        assert locked.status_code == 200
        assert locked.json() == {
            "object": "hermes.session.model_lock",
            "session_id": "model-lock-session",
            "runtime": {
                "provider": "lm-studio",
                "model": "fixture/alternate",
                "route_source": "xaa_active_model_catalog",
                "requested": {"provider": "lm-studio", "model": "fixture/alternate"},
                "model_lock": "accepted",
            },
        }
        assert (
            client.get("/api/sessions/model-lock-session", headers=HEADERS).json()["session"][
                "model"
            ]
            == "fixture/alternate"
        )
        assert (
            client.post(path, headers=HEADERS, json={"model": "missing/model"}).status_code == 409
        )
        assert (
            client.post(
                path, headers=HEADERS, json={"model": "fixture/model", "provider": "other"}
            ).status_code
            == 409
        )
        assert (
            client.post(
                path,
                headers=HEADERS,
                json={"model": "fixture/model", "model_id": "fixture/model"},
            ).status_code
            == 422
        )

        forked = client.post(
            "/api/sessions/model-lock-session/fork", headers=HEADERS, json={"id": "branched-lock"}
        )
        assert forked.status_code == 201
        assert (
            client.post(path, headers=HEADERS, json={"model": "fixture/model"}).status_code == 409
        )

        active_created = client.post(
            "/api/sessions",
            headers=HEADERS,
            json={"id": "active-model-lock", "model": "fixture/model"},
        )
        assert active_created.status_code == 201
        store.create_run(
            objective="Keep the model lock session busy.",
            acceptance_criteria=["The selected model remains unchanged."],
            workspace=None,
            mode="observe",
            model="fixture/model",
            hermes_session_id="active-model-lock",
            hermes_session_input="An already admitted turn",
        )
        assert (
            client.post(
                "/api/sessions/active-model-lock/model",
                headers=HEADERS,
                json={"model": "fixture/model"},
            ).status_code
            == 409
        )


def test_hermes_session_metadata_can_close_an_idle_session_atomically(
    workspace_tmp_path: Path,
) -> None:
    store = RunStore(workspace_tmp_path / "api-server-hermes-session-metadata.sqlite3")
    app = create_app(FixtureProvider(), SecretStr(TOKEN), store=store)
    with TestClient(app) as client:
        path = "/api/sessions/metadata-session"
        assert client.patch(path, json={"end_reason": "finished"}).status_code == 401
        capabilities = client.get("/v1/capabilities", headers=HEADERS).json()
        assert capabilities["features"]["native_session_end_reason_update"] is True
        assert capabilities["features"]["native_session_sidebar_metadata_update"] is True
        assert capabilities["endpoints"]["session_end_reason_update"] == {
            "method": "PATCH",
            "path": "/api/sessions/{session_id}",
        }
        assert capabilities["endpoints"]["session_sidebar_metadata_update"] == {
            "method": "PATCH",
            "path": "/api/sessions/{session_id}",
        }
        created = client.post(
            "/api/sessions",
            headers=HEADERS,
            json={"id": "metadata-session", "model": "fixture/model", "title": "Before"},
        )
        assert created.status_code == 201
        updated = _patch_session_metadata(
            client,
            "metadata-session",
            {
                "title": "Finished",
                "end_reason": "owner_finished",
                "archived": True,
                "hidden": True,
            },
        )
        assert updated.status_code == 200
        assert updated.json()["session_id"] == "metadata-session"
        updated_session = _get_hermes_session(client, "metadata-session")
        assert updated_session["title"] == "Finished"
        assert updated_session["end_reason"] == "owner_finished"
        assert updated_session["ended_at"]
        assert updated_session["archived"] is True
        assert updated_session["hidden"] is True
        pinned = _patch_session_metadata(client, "metadata-session", {"pinned": True})
        assert pinned.status_code == 200
        pinned_session = _get_hermes_session(client, "metadata-session")
        assert pinned_session["pinned"] is True
        assert pinned_session["hidden"] is False
        assert client.get("/api/sessions", headers=HEADERS).json()["data"] == []
        archived = _patch_session_metadata(
            client,
            "metadata-session",
            {"pinned": False, "archived": True, "hidden": False},
        )
        assert archived.status_code == 200
        assert [
            session["id"]
            for session in client.get("/api/sessions?archived=only", headers=HEADERS).json()["data"]
        ] == ["metadata-session"]
        assert client.get("/api/sessions?archived=invalid", headers=HEADERS).status_code == 400
        assert [
            session["id"]
            for session in client.get("/api/sessions?archived=include", headers=HEADERS).json()[
                "data"
            ]
        ] == ["metadata-session"]
        assert [
            session["id"]
            for session in client.get("/api/sessions?min_messages=1", headers=HEADERS).json()[
                "data"
            ]
        ] == []
        assert client.get("/api/sessions?min_messages=-1", headers=HEADERS).status_code == 422
        assert client.get("/api/sessions?order=invalid", headers=HEADERS).status_code == 400
        assert client.get("/api/sessions?order=recent", headers=HEADERS).status_code == 200
        _patch_session_metadata(client, "metadata-session", {"archived": False})
        unpinned = _patch_session_metadata(
            client,
            "metadata-session",
            {"pinned": False, "archived": False, "hidden": True},
        )
        assert unpinned.status_code == 200
        assert client.get("/api/sessions", headers=HEADERS).json()["data"] == []
        assert client.get("/api/sessions?include_hidden=true", headers=HEADERS).json()["data"] == []
        hidden_title = client.get(
            "/api/sessions?title=Finished&include_hidden=true", headers=HEADERS
        )
        assert [session["id"] for session in hidden_title.json()["data"]] == ["metadata-session"]
        same_reason = _patch_session_metadata(
            client, "metadata-session", {"end_reason": "owner_finished"}
        )
        assert same_reason.status_code == 200
        assert (
            _patch_session_metadata(
                client, "metadata-session", {"end_reason": "different"}
            ).status_code
            == 409
        )
        assert (
            client.post(f"{path}/chat", headers=HEADERS, json={"input": "Too late"}).status_code
            == 409
        )
        assert _patch_session_metadata(client, "metadata-session", {}).status_code == 422
        assert (
            _patch_session_metadata(client, "metadata-session", {"title": None}).status_code == 422
        )
        unread = _patch_session_metadata(client, "metadata-session", {"unread": True})
        assert unread.status_code == 200
        assert _get_hermes_session(client, "metadata-session")["unread"] is True
        visible_with_hidden = client.get(
            "/api/sessions?title=Finished&include_hidden=true", headers=HEADERS
        )
        assert visible_with_hidden.json()["data"][0]["unread"] is True
        _patch_session_metadata(client, "metadata-session", {"unread": False})

        active_created = client.post(
            "/api/sessions",
            headers=HEADERS,
            json={"id": "active-metadata", "model": "fixture/model", "title": "Keep"},
        )
        assert active_created.status_code == 201
        store.create_run(
            objective="Keep metadata session active.",
            acceptance_criteria=["Metadata is not partially changed."],
            workspace=None,
            mode="observe",
            model="fixture/model",
            hermes_session_id="active-metadata",
            hermes_session_input="Active turn",
        )
        blocked = _patch_session_metadata(
            client,
            "active-metadata",
            {"title": "Must roll back", "end_reason": "owner_finished", "hidden": True},
        )
        assert blocked.status_code == 409
        assert (
            client.get("/api/sessions/active-metadata", headers=HEADERS).json()["session"]["title"]
            == "Keep"
        )
        active_summary = client.get("/api/sessions/active-metadata", headers=HEADERS).json()[
            "session"
        ]
        assert active_summary["hidden"] is False


def test_v1_cors_allows_configured_desktop_origin_only(workspace_tmp_path: Path) -> None:
    app = create_app(
        FixtureProvider(),
        SecretStr(TOKEN),
        store=RunStore(workspace_tmp_path / "api-server-cors.sqlite3"),
    )
    with TestClient(app) as client:
        allowed = client.options(
            "/v1/models",
            headers={"Origin": "https://tauri.localhost", "Access-Control-Request-Method": "GET"},
        )
        denied = client.options(
            "/v1/models",
            headers={"Origin": "https://untrusted.example", "Access-Control-Request-Method": "GET"},
        )
        assert allowed.status_code == 200
        assert allowed.headers["access-control-allow-origin"] == "https://tauri.localhost"
        assert denied.status_code == 400
        assert "access-control-allow-origin" not in denied.headers


def test_hermes_session_mutation_snapshot_tracks_changes_and_recreation(
    workspace_tmp_path: Path,
) -> None:
    store = RunStore(workspace_tmp_path / "session-snapshot.sqlite3")
    app = create_app(FixtureProvider(), SecretStr(TOKEN), store=store)
    with TestClient(app) as client:
        assert client.get("/api/sessions/snapshot/mutation-snapshot").status_code == 401
        missing = client.get("/api/sessions/snapshot/mutation-snapshot", headers=HEADERS).json()
        assert missing == {
            "session_id": "snapshot",
            "exists": False,
            "runtime_revision": 0,
            "runtime_generation": None,
        }
        created = client.post(
            "/api/sessions",
            headers=HEADERS,
            json={"id": "snapshot", "model": "fixture/model"},
        )
        assert created.status_code == 201
        path = "/api/sessions/snapshot/mutation-snapshot"
        first = client.get(path, headers=HEADERS).json()
        assert first["exists"] is True
        assert first["runtime_revision"] == 0
        assert isinstance(first["runtime_generation"], str)
        assert first["runtime_generation"]

        changed = _patch_session_metadata(client, "snapshot", {"title": "Renamed"})
        assert changed.status_code == 200
        second = client.get(path, headers=HEADERS).json()
        assert second["runtime_revision"] == 1
        assert second["runtime_generation"] == first["runtime_generation"]

        with store.connection() as connection:
            connection.execute(
                "INSERT INTO messages(id,session_id,run_id,sequence,role,content,created_at) "
                "VALUES('snapshot:1','snapshot',NULL,1,'user','hello','2026-12-07T00:00:00Z')"
            )
        third = client.get(path, headers=HEADERS).json()
        assert third["runtime_revision"] == 2

        assert client.delete("/api/sessions/snapshot", headers=HEADERS).status_code == 200
        assert (
            client.post(
                "/api/sessions",
                headers=HEADERS,
                json={"id": "snapshot", "model": "fixture/model"},
            ).status_code
            == 201
        )
        recreated = client.get(path, headers=HEADERS).json()
        assert recreated["runtime_revision"] == 0
        assert recreated["runtime_generation"] != first["runtime_generation"]


def test_hermes_session_metadata_updates_are_revision_fenced_and_idempotent(
    workspace_tmp_path: Path,
) -> None:
    store = RunStore(workspace_tmp_path / "session-update-receipts.sqlite3")
    app = create_app(FixtureProvider(), SecretStr(TOKEN), store=store)
    with TestClient(app) as client:
        created = client.post(
            "/api/sessions",
            headers=HEADERS,
            json={"id": "fenced-session", "model": "fixture/model", "title": "Before"},
        )
        assert created.status_code == 201
        snapshot_path = "/api/sessions/fenced-session/mutation-snapshot"
        initial = client.get(snapshot_path, headers=HEADERS).json()
        assert initial["runtime_revision"] == 0

        identity = {
            "request_id": "rename-once",
            "expected_revision": initial["runtime_revision"],
            "expected_generation": initial["runtime_generation"],
        }
        first = client.patch(
            "/api/sessions/fenced-session",
            headers=HEADERS,
            json={**identity, "title": "After"},
        )
        assert first.status_code == 200, first.text
        assert set(first.json()) == {"ok", "session_id", "revision", "replayed"}
        assert first.json()["session_id"] == "fenced-session"
        assert first.json()["revision"] == 1
        assert first.json()["replayed"] is False

        retry = client.patch(
            "/api/sessions/fenced-session",
            headers=HEADERS,
            json={**identity, "title": "After"},
        )
        assert retry.status_code == 200
        assert retry.json()["replayed"] is True
        assert retry.json()["revision"] == 1
        assert client.get(snapshot_path, headers=HEADERS).json()["runtime_revision"] == 1

        changed_fence = client.patch(
            "/api/sessions/fenced-session",
            headers=HEADERS,
            json={
                "request_id": "rename-once",
                "expected_revision": 1,
                "expected_generation": initial["runtime_generation"],
                "title": "After",
            },
        )
        assert changed_fence.status_code == 409
        assert changed_fence.json()["detail"] == "mutation_idempotency_conflict"

        reused_id = client.patch(
            "/api/sessions/fenced-session",
            headers=HEADERS,
            json={**identity, "title": "Different payload"},
        )
        assert reused_id.status_code == 409
        assert reused_id.json()["detail"] == "mutation_idempotency_conflict"

        stale = client.patch(
            "/api/sessions/fenced-session",
            headers=HEADERS,
            json={
                "request_id": "stale-rename",
                "expected_revision": 0,
                "expected_generation": initial["runtime_generation"],
                "title": "Must not apply",
            },
        )
        assert stale.status_code == 409
        assert stale.json()["detail"] == "session_revision_conflict"
        wrong_generation = client.patch(
            "/api/sessions/fenced-session",
            headers=HEADERS,
            json={
                "request_id": "wrong-generation",
                "expected_revision": 1,
                "expected_generation": "0" * 32,
                "title": "Must not apply",
            },
        )
        assert wrong_generation.status_code == 409
        assert wrong_generation.json()["detail"] == "session_generation_conflict"
        missing_identity = client.patch(
            "/api/sessions/fenced-session", headers=HEADERS, json={"title": "Unfenced"}
        )
        assert missing_identity.status_code == 409
        current = client.get("/api/sessions/fenced-session", headers=HEADERS).json()["session"]
        assert current["title"] == "After"
        assert client.get(snapshot_path, headers=HEADERS).json()["runtime_revision"] == 1
        with store.connection() as connection:
            receipt = connection.execute(
                "SELECT session_id,payload_digest,result_revision FROM session_mutation_receipts "
                "WHERE request_id='rename-once'"
            ).fetchone()
            assert receipt["session_id"] == "fenced-session"
            assert receipt["result_revision"] == 1
            assert len(receipt["payload_digest"]) == 64

        assert client.delete("/api/sessions/fenced-session", headers=HEADERS).status_code == 200
        recreated = client.post(
            "/api/sessions",
            headers=HEADERS,
            json={"id": "fenced-session", "model": "fixture/model", "title": "Fresh"},
        )
        assert recreated.status_code == 201
        replay_after_recreation = client.patch(
            "/api/sessions/fenced-session",
            headers=HEADERS,
            json={**identity, "title": "After"},
        )
        assert replay_after_recreation.status_code == 200
        assert replay_after_recreation.json()["replayed"] is True
        assert (
            client.get("/api/sessions/fenced-session", headers=HEADERS).json()["session"]["title"]
            == "Fresh"
        )


def test_hermes_session_delete_can_be_revision_fenced_and_replayed(
    workspace_tmp_path: Path,
) -> None:
    store = RunStore(workspace_tmp_path / "session-delete-receipts.sqlite3")
    app = create_app(FixtureProvider(), SecretStr(TOKEN), store=store)
    with TestClient(app) as client:
        created = client.post(
            "/api/sessions",
            headers=HEADERS,
            json={"id": "fenced-delete", "model": "fixture/model", "title": "Before"},
        )
        assert created.status_code == 201
        snapshot_path = "/api/sessions/fenced-delete/mutation-snapshot"
        initial = client.get(snapshot_path, headers=HEADERS).json()
        updated = client.patch(
            "/api/sessions/fenced-delete",
            headers=HEADERS,
            json={
                "request_id": "prepare-delete",
                "expected_revision": initial["runtime_revision"],
                "expected_generation": initial["runtime_generation"],
                "title": "Updated",
            },
        )
        assert updated.status_code == 200
        assert updated.json()["revision"] == 1

        stale = client.request(
            "DELETE",
            "/api/sessions/fenced-delete",
            headers=HEADERS,
            json={
                "request_id": "stale-delete",
                "expected_revision": initial["runtime_revision"],
                "expected_generation": initial["runtime_generation"],
            },
        )
        assert stale.status_code == 409
        assert stale.json()["detail"] == "session_revision_conflict"
        assert client.get("/api/sessions/fenced-delete", headers=HEADERS).status_code == 200

        current = client.get(snapshot_path, headers=HEADERS).json()
        identity = {
            "request_id": "delete-once",
            "expected_revision": current["runtime_revision"],
            "expected_generation": current["runtime_generation"],
        }
        first = client.request(
            "DELETE", "/api/sessions/fenced-delete", headers=HEADERS, json=identity
        )
        assert first.status_code == 200
        assert first.json() == {
            "id": "fenced-delete",
            "object": "hermes.session",
            "deleted": True,
            "revision": 1,
            "replayed": False,
        }
        retry = client.request(
            "DELETE", "/api/sessions/fenced-delete", headers=HEADERS, json=identity
        )
        assert retry.status_code == 200
        assert retry.json()["replayed"] is True
        assert retry.json()["revision"] == 1
        assert client.get("/api/sessions/fenced-delete", headers=HEADERS).status_code == 404

        recreated = client.post(
            "/api/sessions",
            headers=HEADERS,
            json={"id": "fenced-delete", "model": "fixture/model", "title": "Fresh"},
        )
        assert recreated.status_code == 201
        replay_after_recreation = client.request(
            "DELETE", "/api/sessions/fenced-delete", headers=HEADERS, json=identity
        )
        assert replay_after_recreation.status_code == 200
        assert replay_after_recreation.json()["replayed"] is True
        assert (
            client.get("/api/sessions/fenced-delete", headers=HEADERS).json()["session"]["title"]
            == "Fresh"
        )
        reused_id = client.request(
            "DELETE",
            "/api/sessions/fenced-delete",
            headers=HEADERS,
            json={**identity, "expected_generation": "different-generation"},
        )
        assert reused_id.status_code == 409
        assert reused_id.json()["detail"] == "mutation_idempotency_conflict"


def test_hermes_owner_backfill_is_scoped_and_idempotent(workspace_tmp_path: Path) -> None:
    store = RunStore(workspace_tmp_path / "session-owner-backfill.sqlite3")
    app = create_app(FixtureProvider(), SecretStr(TOKEN), store=store)
    now = "2026-12-07T00:00:00+00:00"
    with store.connection() as connection:
        connection.execute(
            "INSERT INTO sessions(id,channel,account_id,title,created_at,updated_at) "
            "VALUES('legacy-owner','cli',NULL,'Legacy',?,?)",
            (now, now),
        )
        connection.execute(
            "INSERT INTO cli_chat_config(session_id,model,workspace,mode) "
            "VALUES('legacy-owner','fixture/model',NULL,'observe')"
        )
        connection.execute(
            "INSERT INTO sessions(id,channel,account_id,title,created_at,updated_at) "
            "VALUES('foreign-owner', 'telegram', NULL, 'Foreign', ?, ?)",
            (now, now),
        )

    with TestClient(app) as client:
        path = "/api/sessions/owner-backfill"
        assert client.post(path, json={}).status_code == 401
        assert client.post(path, headers=HEADERS, json={"profile": "other"}).status_code == 422
        result = client.post(path, headers=HEADERS, json={})
        assert result.status_code == 200
        assert result.json() == {"ok": True, "stamped": 1, "account_id": "local-user"}
        session = client.get("/api/sessions/legacy-owner", headers=HEADERS)
        assert session.status_code == 200
        assert session.json()["session"]["id"] == "legacy-owner"
        repeated = client.post(path, headers=HEADERS, json={})
        assert repeated.status_code == 200
        assert repeated.json()["stamped"] == 0

    with store.connection() as connection:
        owner = connection.execute(
            "SELECT account_id FROM sessions WHERE id='legacy-owner'"
        ).fetchone()[0]
        foreign_owner = connection.execute(
            "SELECT account_id FROM sessions WHERE id='foreign-owner'"
        ).fetchone()[0]
    assert owner == "local-user"
    assert foreign_owner is None


def test_hermes_session_prune_previews_then_deletes_a_bounded_safe_subset(
    workspace_tmp_path: Path,
) -> None:
    store = RunStore(workspace_tmp_path / "session-prune.sqlite3")
    app = create_app(FixtureProvider(), SecretStr(TOKEN), store=store)
    now = datetime.now(UTC)
    old = (now - timedelta(days=120)).isoformat()
    recent = now.isoformat()

    def add_session(
        connection,
        session_id: str,
        *,
        created_at: str,
        updated_at: str,
        ended: bool = True,
        pinned: bool = False,
        archived: bool = False,
        parent_session_id: str | None = None,
    ) -> None:
        connection.execute(
            "INSERT INTO sessions(id,parent_session_id,channel,account_id,title,pinned,archived,"
            "created_at,updated_at,ended_at,end_reason) "
            "VALUES(?,?,'cli','local-user',?,?,?,?,?,?,?)",
            (
                session_id,
                parent_session_id,
                session_id,
                int(pinned),
                int(archived),
                created_at,
                updated_at,
                updated_at if ended else None,
                "completed" if ended else None,
            ),
        )
        connection.execute(
            "INSERT INTO cli_chat_config(session_id,model,workspace,mode) "
            "VALUES(?,'fixture/model',NULL,'observe')",
            (session_id,),
        )
        if session_id == "prune-old":
            connection.execute(
                "INSERT INTO messages(id,session_id,sequence,role,content,created_at) "
                "VALUES('prune-old:1',?,1,'user','old transcript',?)",
                (session_id, created_at),
            )

    run = store.create_run(
        objective="Keep an active linked session",
        acceptance_criteria=[],
        workspace=None,
        mode="observe",
        model="fixture/model",
    )
    with store.connection() as connection:
        add_session(connection, "prune-old", created_at=old, updated_at=old)
        add_session(
            connection,
            "prune-child",
            created_at=recent,
            updated_at=recent,
            parent_session_id="prune-old",
        )
        add_session(connection, "prune-open", created_at=old, updated_at=old, ended=False)
        add_session(connection, "prune-pinned", created_at=old, updated_at=old, pinned=True)
        add_session(connection, "prune-archived", created_at=old, updated_at=old, archived=True)
        add_session(connection, "prune-active", created_at=old, updated_at=old)
        add_session(connection, "prune-recent", created_at=recent, updated_at=recent)
        foreign = connection.execute(
            "INSERT INTO sessions(id,channel,account_id,title,created_at,updated_at,ended_at) "
            "VALUES('prune-foreign','telegram','remote','Foreign',?,?,?)",
            (old, old, old),
        )
        assert foreign.rowcount == 1
        store.record_event(
            connection,
            run["id"],
            "run.queued",
            {"hermes_session_id": "prune-active"},
        )

    with TestClient(app) as client:
        path = "/api/sessions/prune"
        assert client.post(path, json={}).status_code == 401
        assert (
            client.post(path, headers=HEADERS, json={"unknown_filter": "value"}).status_code == 422
        )
        capabilities = client.get("/v1/capabilities", headers=HEADERS).json()
        assert capabilities["features"]["native_session_prune"] is False
        assert capabilities["features"]["session_prune_local_subset"] is True

        request = {"older_than_days": 90.0, "dry_run": True}
        preview = client.post(path, headers=HEADERS, json=request)
        assert preview.status_code == 200
        assert preview.json()["matched"] == 2
        assert preview.json()["skipped_open"] == 1
        assert preview.json()["skipped_active"] == 1
        assert {item["id"] for item in preview.json()["sessions"]} == {
            "prune-old",
            "prune-active",
        }
        assert client.get("/api/sessions/prune-old", headers=HEADERS).status_code == 200

        removed = client.post(path, headers=HEADERS, json={"older_than_days": 90.0})
        assert removed.status_code == 200
        assert removed.json() == {
            "ok": True,
            "removed": 1,
            "skipped_open": 1,
            "skipped_active": 1,
            "skipped_lineage": 0,
            "remaining": 0,
        }
        assert client.get("/api/sessions/prune-old", headers=HEADERS).status_code == 404
        assert client.get("/api/sessions/prune-active", headers=HEADERS).status_code == 200
        assert client.get("/api/sessions/prune-open", headers=HEADERS).status_code == 200
        assert client.get("/api/sessions/prune-pinned", headers=HEADERS).status_code == 200
        assert client.get("/api/sessions/prune-archived", headers=HEADERS).status_code == 200
        assert client.get("/api/sessions/prune-recent", headers=HEADERS).status_code == 200

        include_pinned_preview = client.post(
            path,
            headers=HEADERS,
            json={"older_than_days": 90.0, "include_pinned": True, "dry_run": True},
        )
        assert include_pinned_preview.status_code == 200, include_pinned_preview.text
        assert "prune-pinned" in {item["id"] for item in include_pinned_preview.json()["sessions"]}
        include_pinned_delete = client.post(
            path, headers=HEADERS, json={"older_than_days": 90.0, "include_pinned": True}
        )
        assert include_pinned_delete.status_code == 200, include_pinned_delete.text
        assert include_pinned_delete.json()["removed"] == 1
        assert client.get("/api/sessions/prune-pinned", headers=HEADERS).status_code == 404
        assert client.get("/api/sessions/prune-active", headers=HEADERS).status_code == 200
        assert client.get("/api/sessions/prune-open", headers=HEADERS).status_code == 200

    with store.connection() as connection:
        child_parent = connection.execute(
            "SELECT parent_session_id FROM sessions WHERE id='prune-child'"
        ).fetchone()[0]
    assert child_parent is None


def test_hermes_session_prune_filters_by_model_and_start_window(
    workspace_tmp_path: Path,
) -> None:
    store = RunStore(workspace_tmp_path / "session-prune-model-window.sqlite3")
    app = create_app(FixtureProvider(), SecretStr(TOKEN), store=store)
    now = datetime.now(UTC)
    old = (now - timedelta(days=120)).isoformat()
    recent = (now - timedelta(days=10)).isoformat()
    boundary = (now - timedelta(days=30)).isoformat()
    with store.connection() as connection:
        for session_id, created_at, model in (
            ("prune-qwen-old", old, "qwen/qwen3.5-9b"),
            ("prune-qwen-recent", recent, "qwen/qwen3.5-9b"),
            ("prune-qwen-boundary", boundary, "qwen/qwen3.5-9b"),
            ("prune-mistral-old", old, "mistral/small"),
        ):
            connection.execute(
                "INSERT INTO sessions(id,channel,account_id,title,created_at,updated_at,ended_at) "
                "VALUES(?,'cli','local-user',?,?,?,?)",
                (session_id, session_id, created_at, created_at, created_at),
            )
            connection.execute(
                "INSERT INTO cli_chat_config(session_id,model,workspace,mode) "
                "VALUES(?,?,NULL,'observe')",
                (session_id, model),
            )
        connection.execute(
            "INSERT INTO messages(id,session_id,sequence,role,content,created_at,protocol_data) "
            "VALUES('prune-qwen-old:tool-trace','prune-qwen-old',1,'assistant','done',?,?)",
            (
                old,
                json.dumps(
                    {
                        "messages": [
                            {
                                "role": "assistant",
                                "tool_calls": [{"id": "call-1"}, {"id": "call-2"}],
                            }
                        ]
                    }
                ),
            ),
        )
        connection.execute(
            "INSERT INTO session_message_archive "
            "(session_id,sequence,id,run_id,role,content,protocol_data,created_at,archived_at) "
            "VALUES('prune-qwen-recent',1,'prune-qwen-recent:tool-trace',NULL,'assistant','done',?,?,?)",
            (
                json.dumps({"messages": [{"role": "assistant", "tool_calls": [{"id": "call-3"}]}]}),
                recent,
                recent,
            ),
        )
        connection.execute(
            "INSERT INTO messages(id,session_id,sequence,role,content,created_at,protocol_data) "
            "VALUES('prune-mistral-old:corrupt-trace','prune-mistral-old',1,'assistant','done',?,'not-json')",
            (old,),
        )

    with TestClient(app) as client:
        path = "/api/sessions/prune"
        model_matches = client.post(
            path,
            headers=HEADERS,
            json={"model_like": "QWEN", "dry_run": True},
        )
        assert model_matches.status_code == 200, model_matches.text
        assert {row["id"] for row in model_matches.json()["sessions"]} == {
            "prune-qwen-old",
            "prune-qwen-boundary",
            "prune-qwen-recent",
        }

        bounded_model_matches = client.post(
            path,
            headers=HEADERS,
            json={"model_like": "qwen", "older_than_days": 90, "dry_run": True},
        )
        assert bounded_model_matches.status_code == 200, bounded_model_matches.text
        assert [row["id"] for row in bounded_model_matches.json()["sessions"]] == ["prune-qwen-old"]

        calls_with_at_least_one = client.post(
            path,
            headers=HEADERS,
            json={"model_like": "qwen", "min_tool_calls": 1, "dry_run": True},
        )
        assert calls_with_at_least_one.status_code == 200, calls_with_at_least_one.text
        assert {row["id"] for row in calls_with_at_least_one.json()["sessions"]} == {
            "prune-qwen-old",
            "prune-qwen-recent",
        }

        calls_with_at_most_one = client.post(
            path,
            headers=HEADERS,
            json={"model_like": "qwen", "max_tool_calls": 1, "dry_run": True},
        )
        assert calls_with_at_most_one.status_code == 200, calls_with_at_most_one.text
        assert [row["id"] for row in calls_with_at_most_one.json()["sessions"]] == [
            "prune-qwen-boundary",
            "prune-qwen-recent",
        ]

        unknown_tool_count = client.post(
            path,
            headers=HEADERS,
            json={"model_like": "mistral", "max_tool_calls": 0, "dry_run": True},
        )
        assert unknown_tool_count.status_code == 200, unknown_tool_count.text
        assert unknown_tool_count.json()["matched"] == 0

        explicit_age_and_calls = client.post(
            path,
            headers=HEADERS,
            json={
                "model_like": "qwen",
                "min_tool_calls": 1,
                "older_than_days": 90,
                "dry_run": True,
            },
        )
        assert explicit_age_and_calls.status_code == 200, explicit_age_and_calls.text
        assert [row["id"] for row in explicit_age_and_calls.json()["sessions"]] == [
            "prune-qwen-old"
        ]
        assert (
            client.post(
                path,
                headers=HEADERS,
                json={"min_tool_calls": 2, "max_tool_calls": 1, "dry_run": True},
            ).status_code
            == 422
        )

        before = client.post(
            path,
            headers=HEADERS,
            json={"started_before": boundary, "dry_run": True},
        )
        assert before.status_code == 200, before.text
        assert {row["id"] for row in before.json()["sessions"]} == {
            "prune-qwen-old",
            "prune-mistral-old",
        }

        after = client.post(
            path,
            headers=HEADERS,
            json={"started_after": boundary, "dry_run": True},
        )
        assert after.status_code == 200, after.text
        assert [row["id"] for row in after.json()["sessions"]] == [
            "prune-qwen-boundary",
            "prune-qwen-recent",
        ]
        assert (
            client.post(
                path, headers=HEADERS, json={"started_after": "not-a-date", "dry_run": True}
            ).status_code
            == 422
        )


def test_hermes_session_prune_filters_by_last_activity_window(workspace_tmp_path: Path) -> None:
    store = RunStore(workspace_tmp_path / "session-prune-last-activity.sqlite3")
    app = create_app(FixtureProvider(), SecretStr(TOKEN), store=store)
    now = datetime.now(UTC).replace(microsecond=0)
    created = (now - timedelta(days=120)).isoformat()
    before = (now - timedelta(days=30)).isoformat()
    cases = (
        ("activity-old", (now - timedelta(days=40)).isoformat(), None),
        (
            "activity-recent-message",
            (now - timedelta(days=60)).isoformat(),
            (now - timedelta(days=5)).isoformat(),
        ),
        ("activity-boundary", before, None),
        ("activity-invalid", "not-a-timestamp", None),
    )
    with store.connection() as connection:
        for session_id, updated_at, message_at in cases:
            connection.execute(
                "INSERT INTO sessions(id,channel,account_id,title,created_at,updated_at,ended_at) "
                "VALUES(?,'cli','local-user',?,?,?,?)",
                (session_id, session_id, created, updated_at, created),
            )
            connection.execute(
                "INSERT INTO cli_chat_config(session_id,model,workspace,mode) "
                "VALUES(?, 'qwen/qwen3.5-9b', NULL, 'observe')",
                (session_id,),
            )
            if message_at is not None:
                connection.execute(
                    "INSERT INTO messages(id,session_id,sequence,role,content,created_at) "
                    "VALUES(?,?,1,'user','saved turn',?)",
                    (f"{session_id}:message", session_id, message_at),
                )

    with TestClient(app) as client:
        path = "/api/sessions/prune"
        older = client.post(
            path,
            headers=HEADERS,
            json={"last_active_before": before, "dry_run": True},
        )
        assert older.status_code == 200, older.text
        assert [row["id"] for row in older.json()["sessions"]] == ["activity-old"]

        newer_with_default_age = client.post(
            path,
            headers=HEADERS,
            json={"last_active_after": before, "dry_run": True},
        )
        assert newer_with_default_age.status_code == 200, newer_with_default_age.text
        assert newer_with_default_age.json()["matched"] == 0

        newer = client.post(
            path,
            headers=HEADERS,
            json={"last_active_after": before, "older_than_days": None, "dry_run": True},
        )
        assert newer.status_code == 200, newer.text
        assert {row["id"] for row in newer.json()["sessions"]} == {
            "activity-recent-message",
            "activity-boundary",
        }

        for field in ("last_active_before", "last_active_after"):
            invalid = client.post(
                path,
                headers=HEADERS,
                json={field: "not-a-timestamp", "dry_run": True},
            )
            assert invalid.status_code == 422

        removed = client.post(
            path,
            headers=HEADERS,
            json={"last_active_before": before},
        )
        assert removed.status_code == 200, removed.text
        assert removed.json()["removed"] == 1
        assert client.get("/api/sessions/activity-old", headers=HEADERS).status_code == 404
        assert client.get("/api/sessions/activity-boundary", headers=HEADERS).status_code == 200
        assert (
            client.get("/api/sessions/activity-recent-message", headers=HEADERS).status_code == 200
        )


def test_hermes_session_prune_filters_by_provider(workspace_tmp_path: Path) -> None:
    store = RunStore(workspace_tmp_path / "session-prune-provider.sqlite3")
    app = create_app(FixtureProvider(), SecretStr(TOKEN), store=store)
    now = datetime.now(UTC).isoformat()
    old = (datetime.now(UTC) - timedelta(days=120)).isoformat()
    models = (
        ("prune-lm-studio", "qwen/qwen3.5-9b", now),
        ("prune-lm-studio-old", "qwen/qwen3.5-9b", old),
        ("prune-openai-compatible", "openai-compatible::gpt-4o-mini", now),
        ("prune-profile-one", "openai-compatible-profile::profile-one::gpt-4o-mini", now),
        ("prune-profile-two", "openai-compatible-profile::profile-two::gpt-4o-mini", now),
        ("prune-unknown-namespace", "unsupported::model", now),
    )
    with store.connection() as connection:
        for session_id, model, created_at in models:
            connection.execute(
                "INSERT INTO sessions(id,channel,account_id,title,created_at,updated_at,ended_at) "
                "VALUES(?,'cli','local-user',?,?,?,?)",
                (session_id, session_id, created_at, created_at, created_at),
            )
            connection.execute(
                "INSERT INTO cli_chat_config(session_id,model,workspace,mode) "
                "VALUES(?,?,NULL,'observe')",
                (session_id, model),
            )

    with TestClient(app) as client:
        path = "/api/sessions/prune"
        for provider, expected in (
            ("LM-STUDIO", {"prune-lm-studio", "prune-lm-studio-old"}),
            ("openai-compatible", {"prune-openai-compatible"}),
            ("profile-one", {"prune-profile-one"}),
        ):
            response = client.post(
                path,
                headers=HEADERS,
                json={"provider": provider, "dry_run": True},
            )
            assert response.status_code == 200, response.text
            assert {row["id"] for row in response.json()["sessions"]} == expected
        unsupported = client.post(
            path,
            headers=HEADERS,
            json={"provider": "unsupported", "dry_run": True},
        )
        assert unsupported.status_code == 200, unsupported.text
        assert unsupported.json()["matched"] == 0

        local_user = client.post(
            path,
            headers=HEADERS,
            json={"user_id": "local-user", "dry_run": True},
        )
        assert local_user.status_code == 200, local_user.text
        assert {row["id"] for row in local_user.json()["sessions"]} == {
            session_id for session_id, _model, _created_at in models
        }

        other_user = client.post(
            path,
            headers=HEADERS,
            json={"user_id": "another-user", "dry_run": True},
        )
        assert other_user.status_code == 200, other_user.text
        assert other_user.json()["matched"] == 0

        local_chat = client.post(
            path,
            headers=HEADERS,
            json={"chat_id": "prune-profile-one", "dry_run": True},
        )
        assert local_chat.status_code == 200, local_chat.text
        assert [row["id"] for row in local_chat.json()["sessions"]] == ["prune-profile-one"]

        local_chat_type = client.post(
            path,
            headers=HEADERS,
            json={"chat_type": "cli", "dry_run": True},
        )
        assert local_chat_type.status_code == 200, local_chat_type.text
        assert {row["id"] for row in local_chat_type.json()["sessions"]} == {
            session_id for session_id, _model, _created_at in models
        }

        other_chat_type = client.post(
            path,
            headers=HEADERS,
            json={"chat_type": "telegram", "dry_run": True},
        )
        assert other_chat_type.status_code == 200, other_chat_type.text
        assert other_chat_type.json()["matched"] == 0


def test_hermes_session_prune_filters_by_saved_git_branch(workspace_tmp_path: Path) -> None:
    store = RunStore(workspace_tmp_path / "session-prune-branch.sqlite3")
    app = create_app(FixtureProvider(), SecretStr(TOKEN), store=store)
    old = (datetime.now(UTC) - timedelta(days=120)).isoformat()
    records = (
        ("branch-feature", "feature/Session-Prune"),
        ("branch-release", "release/0.1"),
        ("branch-unknown", None),
    )
    with store.connection() as connection:
        for session_id, branch in records:
            connection.execute(
                "INSERT INTO sessions(id,channel,account_id,title,created_at,updated_at,ended_at) "
                "VALUES(?,'cli','local-user',?,?,?,?)",
                (session_id, session_id, old, old, old),
            )
            connection.execute(
                "INSERT INTO cli_chat_config(session_id,model,workspace,git_branch,mode) "
                "VALUES(?, 'qwen/qwen3.5-9b', NULL, ?, 'observe')",
                (session_id, branch),
            )

    with TestClient(app) as client:
        response = client.post(
            "/api/sessions/prune",
            headers=HEADERS,
            json={"branch_like": "session-prune", "dry_run": True},
        )
        assert response.status_code == 200, response.text
        assert response.json()["matched"] == 1
        assert [row["id"] for row in response.json()["sessions"]] == ["branch-feature"]
        assert (
            client.post(
                "/api/sessions/prune",
                headers=HEADERS,
                json={"branch_like": "   ", "dry_run": True},
            ).status_code
            == 422
        )


def test_hermes_session_prune_filters_by_measured_tokens(workspace_tmp_path: Path) -> None:
    store = RunStore(workspace_tmp_path / "session-prune-tokens.sqlite3")
    app = create_app(FixtureProvider(), SecretStr(TOKEN), store=store)
    now = datetime.now(UTC).isoformat()
    old = (datetime.now(UTC) - timedelta(days=120)).isoformat()
    with store.connection() as connection:
        for session_id, created_at in (
            ("prune-token-known", old),
            ("prune-token-unknown", now),
            ("prune-token-empty", now),
            ("prune-token-unmeasured", now),
            ("prune-token-malformed", now),
            ("prune-token-broken-link", now),
        ):
            connection.execute(
                "INSERT INTO sessions(id,channel,account_id,title,created_at,updated_at,ended_at) "
                "VALUES(?,'cli','local-user',?,?,?,?)",
                (session_id, session_id, created_at, created_at, created_at),
            )
            connection.execute(
                "INSERT INTO cli_chat_config(session_id,model,workspace,mode) "
                "VALUES(?, 'qwen/qwen3.5-9b', NULL, 'observe')",
                (session_id,),
            )

    run = store.create_run(
        objective="Persist measured session usage",
        acceptance_criteria=[],
        workspace=None,
        mode="observe",
        model="qwen/qwen3.5-9b",
    )
    run_id = str(run["id"])
    with store.connection() as connection:
        connection.execute("UPDATE runs SET state='completed' WHERE id=?", (run_id,))
        queued_row = connection.execute(
            "SELECT payload FROM run_events WHERE run_id=? AND event_type='run.queued'",
            (run_id,),
        ).fetchone()
        assert queued_row is not None
        queued_payload = json.loads(str(queued_row["payload"]))
        queued_payload["hermes_session_id"] = "prune-token-known"
        connection.execute(
            "UPDATE run_events SET payload=? WHERE run_id=? AND event_type='run.queued'",
            (json.dumps(queued_payload), run_id),
        )
        store.record_event(
            connection,
            run_id,
            "model.inference.started",
            {"inference_id": "token-call"},
        )
        store.record_event(
            connection,
            run_id,
            "model.message",
            {
                "inference_id": "token-call",
                "usage": {"prompt_tokens": 3, "completion_tokens": 2, "total_tokens": 5},
            },
        )
        connection.execute(
            "INSERT INTO messages(id,session_id,run_id,sequence,role,content,created_at) "
            "VALUES('prune-token-known:1','prune-token-known',?,1,'assistant','answer',?)",
            (run_id, old),
        )
        connection.execute(
            "INSERT INTO messages(id,session_id,sequence,role,content,created_at) "
            "VALUES('prune-token-unknown:1','prune-token-unknown',1,'user','imported',?)",
            (now,),
        )
        connection.execute(
            "INSERT INTO messages(id,session_id,run_id,sequence,role,content,created_at) "
            "VALUES('prune-token-broken-link:1','prune-token-broken-link',?,1,'assistant','answer',?)",
            (run_id, now),
        )

    unmeasured_run = store.create_run(
        objective="Persist unmeasured session usage",
        acceptance_criteria=[],
        workspace=None,
        mode="observe",
        model="qwen/qwen3.5-9b",
    )
    unmeasured_run_id = str(unmeasured_run["id"])
    malformed_run = store.create_run(
        objective="Persist malformed session usage",
        acceptance_criteria=[],
        workspace=None,
        mode="observe",
        model="qwen/qwen3.5-9b",
    )
    malformed_run_id = str(malformed_run["id"])
    with store.connection() as connection:
        for session_id, linked_run_id in (
            ("prune-token-unmeasured", unmeasured_run_id),
            ("prune-token-malformed", malformed_run_id),
        ):
            connection.execute("UPDATE runs SET state='completed' WHERE id=?", (linked_run_id,))
            queued_row = connection.execute(
                "SELECT payload FROM run_events WHERE run_id=? AND event_type='run.queued'",
                (linked_run_id,),
            ).fetchone()
            assert queued_row is not None
            queued_payload = json.loads(str(queued_row["payload"]))
            queued_payload["hermes_session_id"] = session_id
            connection.execute(
                "UPDATE run_events SET payload=? WHERE run_id=? AND event_type='run.queued'",
                (json.dumps(queued_payload), linked_run_id),
            )
            connection.execute(
                "INSERT INTO messages(id,session_id,run_id,sequence,role,content,created_at) "
                "VALUES(?,?,?,1,'assistant','answer',?)",
                (f"{session_id}:1", session_id, linked_run_id, now),
            )
        store.record_event(
            connection,
            unmeasured_run_id,
            "model.inference.started",
            {"inference_id": "unmeasured-call"},
        )
        connection.execute(
            "INSERT INTO run_events(run_id,sequence,event_type,payload,created_at) "
            "VALUES(?,(SELECT MAX(sequence)+1 FROM run_events WHERE run_id=?),'model.message','[]',?)",
            (malformed_run_id, malformed_run_id, now),
        )

    with TestClient(app) as client:
        path = "/api/sessions/prune"
        at_least_five = client.post(
            path,
            headers=HEADERS,
            json={"min_tokens": 5, "dry_run": True},
        )
        assert at_least_five.status_code == 200, at_least_five.text
        assert [row["id"] for row in at_least_five.json()["sessions"]] == ["prune-token-known"]

        at_most_four = client.post(
            path,
            headers=HEADERS,
            json={"max_tokens": 4, "dry_run": True},
        )
        assert at_most_four.status_code == 200, at_most_four.text
        assert [row["id"] for row in at_most_four.json()["sessions"]] == ["prune-token-empty"]

        explicit_age = client.post(
            path,
            headers=HEADERS,
            json={"min_tokens": 5, "older_than_days": 90, "dry_run": True},
        )
        assert explicit_age.status_code == 200, explicit_age.text
        assert [row["id"] for row in explicit_age.json()["sessions"]] == ["prune-token-known"]
        assert (
            client.post(
                path,
                headers=HEADERS,
                json={"min_tokens": 6, "max_tokens": 5, "dry_run": True},
            ).status_code
            == 422
        )


def test_hermes_session_prune_defaults_missing_cost_to_zero_and_aggregates_by_session(
    workspace_tmp_path: Path,
) -> None:
    store = RunStore(workspace_tmp_path / "session-prune-cost.sqlite3")
    app = create_app(FixtureProvider(), SecretStr(TOKEN), store=store)
    old = (datetime.now(UTC) - timedelta(days=120)).isoformat()
    sessions = {
        "prune-cost-actual": {
            "actual_cost_usd": "0.012500",
            "estimated_cost_usd": "0.020000",
        },
        "prune-cost-cross-run": {"actual_cost_usd": "0.010000"},
        "prune-cost-estimated": {"estimated_cost_usd": "0.020000"},
        "prune-cost-actual-zero": {
            "actual_cost_usd": "0",
            "estimated_cost_usd": "0.020000",
        },
        "prune-cost-unmeasured-tokens": {"actual_cost_usd": "0.005000"},
        "prune-cost-unknown": {},
        "prune-cost-no-run": None,
    }
    with store.connection() as connection:
        for session_id in sessions:
            connection.execute(
                "INSERT INTO sessions(id,channel,account_id,title,created_at,updated_at,ended_at) "
                "VALUES(?,'cli','local-user',?,?,?,?)",
                (session_id, session_id, old, old, old),
            )
            connection.execute(
                "INSERT INTO cli_chat_config(session_id,model,workspace,mode) "
                "VALUES(?, 'compatible::provider-model', NULL, 'observe')",
                (session_id,),
            )

    def add_cost_run(session_id: str, cost_fields: dict[str, str]) -> None:
        run = store.create_run(
            objective="Persist provider-reported cost",
            acceptance_criteria=[],
            workspace=None,
            mode="observe",
            model="compatible::provider-model",
        )
        run_id = str(run["id"])
        with store.connection() as connection:
            connection.execute("UPDATE runs SET state='completed' WHERE id=?", (run_id,))
            queued_row = connection.execute(
                "SELECT payload FROM run_events WHERE run_id=? AND event_type='run.queued'",
                (run_id,),
            ).fetchone()
            assert queued_row is not None
            queued_payload = json.loads(str(queued_row["payload"]))
            queued_payload["hermes_session_id"] = session_id
            connection.execute(
                "UPDATE run_events SET payload=? WHERE run_id=? AND event_type='run.queued'",
                (json.dumps(queued_payload), run_id),
            )
            store.record_event(
                connection, run_id, "model.inference.started", {"inference_id": session_id}
            )
            usage_payload = {
                "prompt_tokens": 3,
                "completion_tokens": 2,
                "total_tokens": 5,
                **cost_fields,
            }
            if session_id == "prune-cost-unmeasured-tokens":
                usage_payload = cost_fields
            store.record_event(
                connection,
                run_id,
                "model.message",
                {
                    "inference_id": session_id,
                    "usage": usage_payload,
                },
            )
            next_sequence = int(
                connection.execute(
                    "SELECT COALESCE(MAX(sequence), 0) + 1 FROM messages WHERE session_id=?",
                    (session_id,),
                ).fetchone()[0]
            )
            connection.execute(
                "INSERT INTO messages(id,session_id,run_id,sequence,role,content,created_at) "
                "VALUES(?,?,?,?,'assistant','answer',?)",
                (f"{session_id}:{run_id}:{next_sequence}", session_id, run_id, next_sequence, old),
            )

    for session_id, cost_fields in sessions.items():
        if cost_fields is not None:
            add_cost_run(session_id, cost_fields)
    add_cost_run("prune-cost-cross-run", {"estimated_cost_usd": "0.020000"})

    with TestClient(app) as client:
        path = "/api/sessions/prune"
        minimum = client.post(path, headers=HEADERS, json={"min_cost": 0.0125, "dry_run": True})
        assert minimum.status_code == 200, minimum.text
        assert {row["id"] for row in minimum.json()["sessions"]} == {
            "prune-cost-actual",
            "prune-cost-estimated",
        }
        maximum = client.post(path, headers=HEADERS, json={"max_cost": 0.015, "dry_run": True})
        assert maximum.status_code == 200, maximum.text
        assert {row["id"] for row in maximum.json()["sessions"]} == {
            "prune-cost-actual",
            "prune-cost-cross-run",
            "prune-cost-actual-zero",
            "prune-cost-unmeasured-tokens",
            "prune-cost-unknown",
            "prune-cost-no-run",
        }
        zero = client.post(path, headers=HEADERS, json={"max_cost": 0, "dry_run": True})
        assert zero.status_code == 200, zero.text
        assert {row["id"] for row in zero.json()["sessions"]} == {
            "prune-cost-actual-zero",
            "prune-cost-unknown",
            "prune-cost-no-run",
        }
        invalid_range = client.post(
            path,
            headers=HEADERS,
            json={"min_cost": 0.02, "max_cost": 0.01, "dry_run": True},
        )
        assert invalid_range.status_code == 422


def test_hermes_session_prune_preserves_incomplete_compression_lineages(
    workspace_tmp_path: Path,
) -> None:
    store = RunStore(workspace_tmp_path / "session-prune-lineage.sqlite3")
    app = create_app(FixtureProvider(), SecretStr(TOKEN), store=store)
    old_parent = (datetime.now(UTC) - timedelta(days=150)).isoformat()
    old_child = (datetime.now(UTC) - timedelta(days=149)).isoformat()
    recent = datetime.now(UTC).isoformat()
    records = (
        ("lineage-stale-root", None, old_parent, old_parent, "compression"),
        ("lineage-recent-tip", "lineage-stale-root", recent, recent, None),
        ("lineage-old-root", None, old_parent, old_parent, "compression"),
        ("lineage-old-tip", "lineage-old-root", old_child, old_child, None),
        ("lineage-fork-root", None, old_parent, old_parent, "branched"),
        ("lineage-fork-child", "lineage-fork-root", recent, recent, None),
    )
    with store.connection() as connection:
        for session_id, parent_id, created_at, updated_at, end_reason in records:
            connection.execute(
                "INSERT INTO sessions(id,parent_session_id,channel,account_id,title,created_at,"
                "updated_at,ended_at,end_reason) VALUES(?,?,'cli','local-user',?,?,?,?,?)",
                (
                    session_id,
                    parent_id,
                    session_id,
                    created_at,
                    updated_at,
                    updated_at,
                    end_reason,
                ),
            )
            connection.execute(
                "INSERT INTO cli_chat_config(session_id,model,workspace,mode) "
                "VALUES(?, 'qwen/qwen3.5-9b', NULL, 'observe')",
                (session_id,),
            )

    with TestClient(app) as client:
        path = "/api/sessions/prune"
        preview = client.post(path, headers=HEADERS, json={"dry_run": True})
        assert preview.status_code == 200, preview.text
        preview_body = preview.json()
        preview_ids = {row["id"] for row in preview_body["sessions"]}
        assert preview_body["skipped_lineage"] == 1
        assert "lineage-stale-root" not in preview_ids
        assert "lineage-old-root" in preview_ids
        assert "lineage-old-tip" in preview_ids
        assert "lineage-fork-root" in preview_ids

        removed = client.post(path, headers=HEADERS, json={})
        assert removed.status_code == 200, removed.text
        assert removed.json()["removed"] == 3
        with store.connection() as connection:
            surviving = {
                str(row["id"])
                for row in connection.execute("SELECT id FROM sessions WHERE id LIKE 'lineage-%'")
            }
            assert surviving == {
                "lineage-stale-root",
                "lineage-recent-tip",
                "lineage-fork-child",
            }


def test_hermes_session_prune_batches_oversized_compression_lineage_from_tip(
    workspace_tmp_path: Path,
) -> None:
    store = RunStore(workspace_tmp_path / "session-prune-long-lineage.sqlite3")
    app = create_app(FixtureProvider(), SecretStr(TOKEN), store=store)
    created = datetime.now(UTC) - timedelta(days=150)
    with store.connection() as connection:
        parent_id = None
        for index in range(201):
            session_id = f"lineage-cap-{index:03}"
            created_at = (created + timedelta(seconds=index)).isoformat()
            end_reason = "compression" if index < 200 else "completed"
            connection.execute(
                "INSERT INTO sessions(id,parent_session_id,channel,account_id,title,created_at,"
                "updated_at,ended_at,end_reason) VALUES(?,?,'cli','local-user',?,?,?,?,?)",
                (session_id, parent_id, session_id, created_at, created_at, created_at, end_reason),
            )
            connection.execute(
                "INSERT INTO cli_chat_config(session_id,model,workspace,mode) "
                "VALUES(?, 'qwen/qwen3.5-9b', NULL, 'observe')",
                (session_id,),
            )
            parent_id = session_id

    with TestClient(app) as client:
        path = "/api/sessions/prune"
        preview = client.post(path, headers=HEADERS, json={"dry_run": True})
        assert preview.status_code == 200, preview.text
        assert preview.json()["matched"] == 201
        assert len(preview.json()["sessions"]) == 200
        assert "lineage-cap-000" not in {row["id"] for row in preview.json()["sessions"]}
        assert "lineage-cap-200" in {row["id"] for row in preview.json()["sessions"]}

        response = client.post(path, headers=HEADERS, json={})
        assert response.status_code == 200, response.text
        assert response.json()["removed"] == 200
        assert response.json()["remaining"] == 1
        with store.connection() as connection:
            remaining = [
                str(row["id"])
                for row in connection.execute(
                    "SELECT id FROM sessions WHERE id LIKE 'lineage-cap-%'"
                )
            ]
        assert remaining == ["lineage-cap-000"]

        response = client.post(path, headers=HEADERS, json={})
        assert response.status_code == 200, response.text
        assert response.json()["removed"] == 1


def test_hermes_session_prune_filters_by_workspace_path_boundary(
    workspace_tmp_path: Path,
) -> None:
    store = RunStore(workspace_tmp_path / "session-prune-workspace.sqlite3")
    app = create_app(FixtureProvider(), SecretStr(TOKEN), store=store)
    old = (datetime.now(UTC) - timedelta(days=120)).isoformat()
    with store.connection() as connection:
        for session_id, workspace in (
            ("prune-workspace-exact", "/workspace/project"),
            ("prune-workspace-child", "/workspace/project/subdir"),
            ("prune-workspace-sibling", "/workspace/project-copy"),
            ("prune-workspace-windows-child", "C:\\Workspace\\Project\\child"),
            ("prune-workspace-unknown", None),
        ):
            connection.execute(
                "INSERT INTO sessions(id,channel,account_id,title,created_at,updated_at,ended_at) "
                "VALUES(?,'cli','local-user',?,?,?,?)",
                (session_id, session_id, old, old, old),
            )
            connection.execute(
                "INSERT INTO cli_chat_config(session_id,model,workspace,mode) "
                "VALUES(?,'fixture/model',?,'observe')",
                (session_id, workspace),
            )

    with TestClient(app) as client:
        response = client.post(
            "/api/sessions/prune",
            headers=HEADERS,
            json={"cwd_prefix": "/workspace/project/", "dry_run": True},
        )
        assert response.status_code == 200, response.text
        assert {row["id"] for row in response.json()["sessions"]} == {
            "prune-workspace-exact",
            "prune-workspace-child",
        }
        windows_path = client.post(
            "/api/sessions/prune",
            headers=HEADERS,
            json={"cwd_prefix": "C:/Workspace/Project/", "dry_run": True},
        )
        assert windows_path.status_code == 200, windows_path.text
        assert [row["id"] for row in windows_path.json()["sessions"]] == [
            "prune-workspace-windows-child"
        ]
        assert (
            client.post(
                "/api/sessions/prune",
                headers=HEADERS,
                json={"cwd_prefix": "   ", "dry_run": True},
            ).status_code
            == 422
        )


def test_hermes_session_prune_caps_each_delete_batch_at_two_hundred(
    workspace_tmp_path: Path,
) -> None:
    store = RunStore(workspace_tmp_path / "session-prune-cap.sqlite3")
    app = create_app(FixtureProvider(), SecretStr(TOKEN), store=store)
    old = (datetime.now(UTC) - timedelta(days=120)).isoformat()
    with store.connection() as connection:
        for index in range(201):
            session_id = f"prune-cap-{index:03d}"
            connection.execute(
                "INSERT INTO sessions(id,channel,account_id,title,created_at,updated_at,ended_at) "
                "VALUES(?,'cli','local-user',?,?,?,?)",
                (session_id, session_id, old, old, old),
            )
            connection.execute(
                "INSERT INTO cli_chat_config(session_id,model,workspace,mode) "
                "VALUES(?,'fixture/model',NULL,'observe')",
                (session_id,),
            )

    with TestClient(app) as client:
        path = "/api/sessions/prune"
        preview = client.post(
            path,
            headers=HEADERS,
            json={"older_than_days": 90.0, "dry_run": True},
        )
        assert preview.status_code == 200
        assert preview.json()["matched"] == 201
        assert len(preview.json()["sessions"]) == 200
        assert preview.json()["preview_truncated"] is True
        removed = client.post(path, headers=HEADERS, json={"older_than_days": 90.0})
        assert removed.status_code == 200
        assert removed.json()["removed"] == 200
        assert removed.json()["remaining"] == 1
        assert client.get("/api/sessions/prune-cap-200", headers=HEADERS).status_code == 200


def test_chat_completion_request_schema_is_published_in_openapi(workspace_tmp_path: Path) -> None:
    app = create_app(
        FixtureProvider(),
        SecretStr(TOKEN),
        store=RunStore(workspace_tmp_path / "api-server-openapi.sqlite3"),
    )
    with TestClient(app) as client:
        openapi = client.get("/openapi.json").json()
        operation = openapi["paths"]["/v1/chat/completions"]["post"]
        schema = operation["requestBody"]["content"]["application/json"]["schema"]
        assert set(schema["required"]) == {"model", "messages"}
        assert set(schema["properties"]) == {
            "model",
            "messages",
            "stream",
            "top_k",
            "seed",
            "logit_bias",
            "max_tokens",
            "max_completion_tokens",
            "temperature",
            "top_p",
            "presence_penalty",
            "frequency_penalty",
            "stop",
            "response_format",
            "stream_options",
            "tools",
            "tool_choice",
            "parallel_tool_calls",
        }
        stream_options = schema["properties"]["stream_options"]
        stream_options_schema = stream_options["anyOf"][0]
        assert set(stream_options_schema["properties"]) == {"include_usage"}
        assert stream_options_schema["properties"]["include_usage"]["type"] == "boolean"
        search_operation = openapi["paths"]["/api/sessions/search"]["get"]
        search_response = search_operation["responses"]["200"]["content"]["application/json"][
            "schema"
        ]
        assert search_response["$ref"] == "#/components/schemas/HermesSessionSearchResponse"
        search_schema = openapi["components"]["schemas"]["HermesSessionSearchResult"]
        assert set(search_schema["required"]) >= {
            "id",
            "source",
            "model",
            "title",
            "last_active",
            "message_count",
            "session_id",
            "lineage_root",
            "snippet",
        }


def test_hermes_empty_session_count_and_cleanup_are_authenticated_and_bounded(
    workspace_tmp_path: Path,
) -> None:
    store = RunStore(workspace_tmp_path / "api-server-empty-sessions.sqlite3")
    app = create_app(FixtureProvider(), SecretStr(TOKEN), store=store)
    with TestClient(app) as client:
        assert client.get("/api/sessions/empty/count").status_code == 401
        assert client.delete("/api/sessions/empty").status_code == 401
        capabilities = client.get("/v1/capabilities", headers=HEADERS).json()
        assert capabilities["features"]["native_session_empty_count"] is True
        assert capabilities["features"]["native_session_empty_delete"] is True
        assert capabilities["endpoints"]["sessions_empty_count"] == {
            "method": "GET",
            "path": "/api/sessions/empty/count",
        }
        assert capabilities["endpoints"]["sessions_empty_delete"] == {
            "method": "DELETE",
            "path": "/api/sessions/empty",
        }

        for session_id in (
            "empty-ended",
            "empty-archived",
            "empty-transcript",
            "empty-open",
            "empty-live-run",
        ):
            created = client.post(
                f"/chat/sessions/{session_id}",
                headers=HEADERS,
                json={"model": "fixture/model", "workspace": None, "mode": "observe"},
            )
            assert created.status_code == 200

        for session_id in ("empty-ended", "empty-archived", "empty-transcript"):
            ended = _patch_session_metadata(client, session_id, {"end_reason": "finished"})
            assert ended.status_code == 200
        archived = _patch_session_metadata(client, "empty-archived", {"archived": True})
        assert archived.status_code == 200

        with store.connection() as connection:
            connection.execute(
                "INSERT INTO messages(id,session_id,run_id,sequence,role,content,created_at) "
                "VALUES('kept-message','empty-transcript',NULL,0,'user','keep me',?)",
                ("2026-12-07T00:00:00+00:00",),
            )
        live_run = store.create_run(
            objective="Protect a live session",
            acceptance_criteria=[],
            workspace=None,
            mode="observe",
            model="fixture/model",
        )
        with store.connection() as connection:
            RunStore.record_event(
                connection,
                str(live_run["id"]),
                "run.queued",
                {"hermes_session_id": "empty-live-run"},
            )
            # Model a stale end marker to verify that the deletion query also
            # checks the durable active-run claim instead of trusting metadata.
            connection.execute(
                "UPDATE sessions SET ended_at=? WHERE id='empty-live-run'",
                ("2026-12-07T00:00:00+00:00",),
            )

        count = client.get("/api/sessions/empty/count", headers=HEADERS)
        assert count.status_code == 200
        assert count.json() == {"count": 1}
        deleted = client.delete("/api/sessions/empty", headers=HEADERS)
        assert deleted.status_code == 200
        assert deleted.json() == {"ok": True, "deleted": 1}
        assert client.get("/api/sessions/empty/count", headers=HEADERS).json() == {"count": 0}
        assert client.get("/api/sessions/empty-ended", headers=HEADERS).status_code == 404
        for session_id in ("empty-archived", "empty-transcript", "empty-open", "empty-live-run"):
            assert client.get(f"/api/sessions/{session_id}", headers=HEADERS).status_code == 200
        with store.connection() as connection:
            assert (
                connection.execute(
                    "SELECT content FROM messages WHERE id='kept-message'"
                ).fetchone()[0]
                == "keep me"
            )


def test_hermes_bulk_session_delete_is_owned_bounded_and_skips_active_runs(
    workspace_tmp_path: Path,
) -> None:
    store = RunStore(workspace_tmp_path / "api-server-bulk-session-delete.sqlite3")
    app = create_app(FixtureProvider(), SecretStr(TOKEN), store=store)
    with TestClient(app) as client:
        assert client.post("/api/sessions/bulk-delete", json={"ids": []}).status_code == 401
        capabilities = client.get("/v1/capabilities", headers=HEADERS).json()
        assert capabilities["features"]["native_session_bulk_delete"] is True
        assert capabilities["endpoints"]["sessions_bulk_delete"] == {
            "method": "POST",
            "path": "/api/sessions/bulk-delete",
        }
        for session_id in ("bulk-parent", "bulk-child", "bulk-delete", "bulk-active"):
            created = client.post(
                f"/chat/sessions/{session_id}",
                headers=HEADERS,
                json={"model": "fixture/model", "workspace": None, "mode": "observe"},
            )
            assert created.status_code == 200

        with store.connection() as connection:
            connection.execute(
                "UPDATE sessions SET parent_session_id='bulk-parent' WHERE id='bulk-child'"
            )
            now = "2026-12-07T00:00:00+00:00"
            connection.execute(
                "INSERT INTO sessions(id,channel,account_id,title,created_at,updated_at) "
                "VALUES('bulk-foreign','telegram','another-account','Foreign',?,?)",
                (now, now),
            )
        live_run = store.create_run(
            objective="Protect a live bulk-delete session",
            acceptance_criteria=[],
            workspace=None,
            mode="observe",
            model="fixture/model",
        )
        with store.connection() as connection:
            RunStore.record_event(
                connection,
                str(live_run["id"]),
                "run.queued",
                {"hermes_session_id": "bulk-active"},
            )
        foreign_run = store.create_run(
            objective="Do not inspect a foreign session",
            acceptance_criteria=[],
            workspace=None,
            mode="observe",
            model="fixture/model",
        )
        with store.connection() as connection:
            RunStore.record_event(
                connection,
                str(foreign_run["id"]),
                "run.queued",
                {"hermes_session_id": "bulk-foreign"},
            )

        response = client.post(
            "/api/sessions/bulk-delete",
            headers=HEADERS,
            json={
                "ids": [
                    "bulk-parent",
                    "bulk-delete",
                    "bulk-active",
                    "missing-session",
                    "bulk-foreign",
                    "bulk-parent",
                ]
            },
        )
        assert response.status_code == 200
        assert response.json() == {"ok": True, "deleted": 2, "skipped_active": ["bulk-active"]}
        assert client.get("/api/sessions/bulk-parent", headers=HEADERS).status_code == 404
        assert client.get("/api/sessions/bulk-delete", headers=HEADERS).status_code == 404
        assert client.get("/api/sessions/bulk-active", headers=HEADERS).status_code == 200
        child = client.get("/api/sessions/bulk-child", headers=HEADERS)
        assert child.status_code == 200
        assert "parent_session_id" not in child.json()["session"]
        with store.connection() as connection:
            assert tuple(
                connection.execute(
                    "SELECT channel,account_id FROM sessions WHERE id='bulk-foreign'"
                ).fetchone()
            ) == ("telegram", "another-account")

        too_many = client.post(
            "/api/sessions/bulk-delete",
            headers=HEADERS,
            json={"ids": [f"session-{index}" for index in range(501)]},
        )
        assert too_many.status_code == 422
        invalid_id = client.post(
            "/api/sessions/bulk-delete",
            headers=HEADERS,
            json={"ids": ["invalid id"]},
        )
        assert invalid_id.status_code == 422


def test_hermes_session_import_round_trips_text_without_runtime_grants(
    workspace_tmp_path: Path,
) -> None:
    store = RunStore(workspace_tmp_path / "api-server-session-import.sqlite3")
    app = create_app(FixtureProvider(), SecretStr(TOKEN), store=store)
    with TestClient(app) as client:
        assert client.post("/api/sessions/import", json={"sessions": []}).status_code == 401
        capabilities = client.get("/v1/capabilities", headers=HEADERS).json()
        assert capabilities["features"]["session_import_local_text_subset"] is True
        assert capabilities["features"]["native_session_import"] is False
        assert capabilities["endpoints"]["sessions_import_local_text_subset"] == {
            "method": "POST",
            "path": "/api/sessions/import",
        }

        created = client.post(
            "/chat/sessions/import-source",
            headers=HEADERS,
            json={"model": "fixture/model", "workspace": None, "mode": "observe"},
        )
        assert created.status_code == 200
        with store.connection() as connection:
            for sequence, role, content in (
                (1, "user", "Imported question"),
                (2, "assistant", "Imported answer"),
            ):
                connection.execute(
                    "INSERT INTO messages(id,session_id,run_id,sequence,role,content,created_at) "
                    "VALUES(?, 'import-source', NULL, ?, ?, ?, '2026-12-07T12:00:00+00:00')",
                    (f"import-source:{sequence}", sequence, role, content),
                )
        exported_response = client.get("/api/sessions/import-source/export", headers=HEADERS)
        assert exported_response.status_code == 200
        exported = exported_response.json()
        exported["id"] = "import-copy"
        exported["workspace"] = str(workspace_tmp_path)
        exported["mode"] = "workspace"
        imported_response = client.post(
            "/api/sessions/import",
            headers=HEADERS,
            json={"sessions": [exported], "request_id": "ignored-upstream-receipt"},
        )
        assert imported_response.status_code == 201
        assert imported_response.json()["imported"] == 1
        assert imported_response.json()["data"][0]["id"] == "import-copy"
        messages = client.get("/api/sessions/import-copy/messages", headers=HEADERS)
        assert [item["content"] for item in messages.json()["data"]] == [
            "Imported question",
            "Imported answer",
        ]

        tool_protocol = [
            {
                "role": "system",
                "content": "Historical system prompt; never apply to a new run.",
                "timestamp": "2026-12-07T12:00:00+00:00",
            },
            {
                "role": "developer",
                "content": "Historical developer note; never apply to a new run.",
                "timestamp": "2026-12-07T12:00:00.500000+00:00",
            },
            {
                "role": "user",
                "content": "List the files.",
                "timestamp": "2026-12-07T12:00:01+00:00",
            },
            {
                "role": "assistant",
                "content": None,
                "tool_calls": [
                    {
                        "id": "imported-call-1",
                        "type": "function",
                        "function": {"name": "workspace.list_files", "arguments": "{}"},
                    }
                ],
                "timestamp": "2026-12-07T12:00:02+00:00",
            },
            {
                "role": "tool",
                "tool_call_id": "imported-call-1",
                "content": '{"items":["README.md"]}',
                "timestamp": "2026-12-07T12:00:03+00:00",
            },
            {
                "role": "assistant",
                "content": "Found README.md.",
                "timestamp": "2026-12-07T12:00:04+00:00",
            },
        ]
        imported_tool_history = client.post(
            "/api/sessions/import",
            headers=HEADERS,
            json={
                "sessions": [
                    {
                        "id": "import-tool-history",
                        "model": "fixture/model",
                        "messages": tool_protocol,
                    }
                ]
            },
        )
        assert imported_tool_history.status_code == 201
        imported_desktop_history = client.get("/chat/sessions/import-tool-history", headers=HEADERS)
        assert imported_desktop_history.status_code == 200
        desktop_messages = imported_desktop_history.json()["messages"]
        assert [item["role"] for item in desktop_messages] == [
            "system",
            "developer",
            "user",
            "assistant",
            "tool",
            "assistant",
        ]
        assert all(item["run_id"] is None for item in desktop_messages)
        unsupported_role = client.post(
            "/api/sessions/import",
            headers=HEADERS,
            json={
                "sessions": [
                    {
                        "id": "import-unsupported-role",
                        "model": "fixture/model",
                        "messages": [{"role": "function", "content": "legacy result"}],
                    }
                ]
            },
        )
        assert unsupported_role.status_code == 422
        tool_history = client.get(
            "/api/sessions/import-tool-history/messages?order=oldest&include_protocol=true",
            headers=HEADERS,
        ).json()["messages"]
        assert [item["role"] for item in tool_history] == [
            "system",
            "developer",
            "user",
            "assistant",
            "tool",
            "assistant",
        ]
        assert tool_history[3]["protocol_messages"] == [
            {key: tool_protocol[3][key] for key in ("role", "content", "tool_calls")}
        ]
        assert tool_history[4]["protocol_messages"] == [
            {key: tool_protocol[4][key] for key in ("role", "content", "tool_call_id")}
        ]
        from xaa.storage.cli_chat import CLIChatStore

        prompt_history = CLIChatStore(store).get_protocol_history("import-tool-history")
        assert all(item["role"] not in {"system", "developer"} for item in prompt_history)
        assert [item["content"] for item in prompt_history if item["role"] == "user"] == [
            "List the files."
        ]
        exported_tool_history = client.get(
            "/api/sessions/import-tool-history/export", headers=HEADERS
        ).json()["messages"]
        assert [
            {
                key: item[key]
                for key in ("role", "content", "tool_calls", "tool_call_id")
                if key in item
            }
            for item in exported_tool_history
        ] == [
            {
                key: item[key]
                for key in ("role", "content", "tool_calls", "tool_call_id")
                if key in item
            }
            for item in tool_protocol
        ]
        imported_tool_calls = client.get(
            "/api/sessions/import-tool-history/tool-calls?limit=10", headers=HEADERS
        )
        assert imported_tool_calls.status_code == 200
        assert imported_tool_calls.json()["data"] == [
            {
                "id": "imported-call-1",
                "run_id": None,
                "name": "workspace.list_files",
                "version": None,
                "arguments": {},
                "state": "imported",
                "result": {"items": ["README.md"]},
                "timestamp": "2026-12-07T12:00:02.000000+00:00",
                "source": "imported_transcript",
            }
        ]
        assert imported_tool_calls.json()["pagination"]["total"] == 1
        local_run_id = store.create_run(
            objective="Record one actually executed local tool call.",
            acceptance_criteria=[],
            workspace=None,
            mode="observe",
            model="fixture/model",
            hermes_session_id="import-tool-history",
            hermes_session_input="List the files locally.",
        )["id"]
        with store.connection() as connection:
            connection.execute(
                "INSERT INTO messages(id,session_id,run_id,sequence,role,content,created_at) "
                "VALUES('import-tool-history:local-assistant','import-tool-history',?,7,"
                "'assistant','Done.',?)",
                (local_run_id, "2026-12-07T12:00:02+00:00"),
            )
            connection.execute(
                "INSERT INTO tool_calls(id,task_id,run_id,tool_name,tool_version,arguments,"
                "idempotency_key,state,result,error,created_at,updated_at,provider_call_id) "
                "VALUES('import-local-call',NULL,?,'workspace.list_files','1','{}',"
                "'import-local-key','completed','{\"items\":[\"local.txt\"]}',NULL,?,?,"
                "'local-call-id')",
                (
                    local_run_id,
                    "2026-12-07T12:00:02+00:00",
                    "2026-12-07T12:00:02+00:00",
                ),
            )
            RunStore.record_event(
                connection,
                local_run_id,
                "tool.intended",
                {"call_id": "local-call-id", "tool": "workspace.list_files", "internal": False},
            )
        mixed_page = client.get(
            "/api/sessions/import-tool-history/tool-calls?limit=1", headers=HEADERS
        ).json()
        imported_page = client.get(
            "/api/sessions/import-tool-history/tool-calls?limit=1&offset=1", headers=HEADERS
        ).json()
        assert mixed_page["data"][0]["id"] == "local-call-id"
        assert imported_page["data"][0]["id"] == "imported-call-1"
        assert mixed_page["pagination"]["total"] == imported_page["pagination"]["total"] == 2
        with store.connection() as connection:
            connection.execute(
                "INSERT INTO session_message_archive(session_id,sequence,id,run_id,role,content,"
                "protocol_data,created_at,archived_at) SELECT session_id,sequence,id,run_id,role,"
                "content,protocol_data,created_at,'2026-12-10T12:00:00+00:00' FROM messages "
                "WHERE session_id='import-tool-history' AND sequence IN (4,5,7)"
            )
            connection.execute(
                "DELETE FROM messages WHERE session_id='import-tool-history' AND sequence IN (4,5,7)"
            )
        compacted_calls = client.get(
            "/api/sessions/import-tool-history/tool-calls?limit=10", headers=HEADERS
        ).json()["data"]
        assert {item["id"] for item in compacted_calls} == {"local-call-id", "imported-call-1"}
        assert all(item["compacted"] is True for item in compacted_calls)
        with store.connection() as connection:
            config = connection.execute(
                "SELECT model,workspace,mode FROM cli_chat_config WHERE session_id='import-copy'"
            ).fetchone()
            assert tuple(config) == ("fixture/model", None, "observe")

        duplicate = client.post(
            "/api/sessions/import", headers=HEADERS, json={"sessions": [exported]}
        )
        assert duplicate.status_code == 409
        atomic_batch = client.post(
            "/api/sessions/import",
            headers=HEADERS,
            json={
                "sessions": [
                    {"id": "must-not-partially-import", "model": "fixture/model"},
                    exported,
                ]
            },
        )
        assert atomic_batch.status_code == 409
        assert (
            client.get("/api/sessions/must-not-partially-import", headers=HEADERS).status_code
            == 404
        )
        malformed_role = {
            **exported,
            "id": "import-bad-role",
            "messages": [{"role": "tool", "content": "ignored?"}],
        }
        invalid = client.post(
            "/api/sessions/import",
            headers=HEADERS,
            json={"sessions": [malformed_role]},
        )
        assert invalid.status_code == 422
        naive_timestamp = {
            **exported,
            "id": "import-naive-timestamp",
            "messages": [
                {"role": "user", "content": "timestamp", "timestamp": "2026-12-07T12:00:00"}
            ],
        }
        invalid_timestamp = client.post(
            "/api/sessions/import",
            headers=HEADERS,
            json={"sessions": [naive_timestamp]},
        )
        assert invalid_timestamp.status_code == 422
        valid_batch = client.post(
            "/api/sessions/import",
            headers=HEADERS,
            json={
                "sessions": [
                    {"id": "import-batch-one", "model": "fixture/model"},
                    {"id": "import-batch-two", "model": "fixture/model"},
                ]
            },
        )
        assert valid_batch.status_code == 201
        assert valid_batch.json()["imported"] == 2
        oversized = client.post(
            "/api/sessions/import",
            headers=HEADERS,
            json={
                "sessions": [
                    {
                        "id": "import-large",
                        "model": "fixture/model",
                        "messages": [{"role": "user", "content": "x" * (4 * 1024 * 1024)}],
                    }
                ]
            },
        )
        assert oversized.status_code == 413
