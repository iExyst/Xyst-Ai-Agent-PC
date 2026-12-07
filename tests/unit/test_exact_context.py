import asyncio
import json
import time
from typing import Any

import httpx
import pytest
from xaa.providers.lm_studio import ContextLimitError, LMStudioProvider, ProviderError
from xaa.providers.tokenization import PromptCount, PromptCountError, PromptCountRequest
from xaa.runtime.coordinator import Coordinator
from xaa.runtime.specialists import SpecialistRunner
from xaa.runtime.task_graph import TaskDefinition
from xaa.storage.runs import RunStore
from xaa.storage.tasks import TaskStore


@pytest.mark.asyncio
async def test_lm_studio_forwards_structured_output_in_chat_and_stream_requests() -> None:
    payloads: list[dict[str, Any]] = []

    async def respond(request: httpx.Request) -> httpx.Response:
        payloads.append(json.loads(request.content))
        if payloads[-1]["stream"]:
            return httpx.Response(
                200,
                headers={"content-type": "text/event-stream"},
                content='data: {"choices":[]}\n\ndata: [DONE]\n\n',
            )
        return httpx.Response(200, json={"choices": [{"message": {"content": "{}"}}]})

    provider = LMStudioProvider(transport=httpx.MockTransport(respond))
    response_format = {"type": "json_object"}
    try:
        await provider._chat(
            model="fixture/model",
            messages=[{"role": "user", "content": "Return JSON."}],
            response_format=response_format,
        )
        async for _chunk in provider._stream(
            model="fixture/model",
            messages=[{"role": "user", "content": "Return JSON."}],
            response_format=response_format,
        ):
            pass
        assert [payload["response_format"] for payload in payloads] == [
            response_format,
            response_format,
        ]
        assert [payload["stream"] for payload in payloads] == [False, True]
    finally:
        await provider.close()


@pytest.mark.asyncio
async def test_lm_studio_explains_streamed_structured_output_rejection() -> None:
    provider = LMStudioProvider(transport=httpx.MockTransport(lambda _request: httpx.Response(400)))
    try:
        with pytest.raises(
            ProviderError, match="may not support the requested structured-output format"
        ):
            async for _chunk in provider._stream(
                model="fixture/model",
                messages=[{"role": "user", "content": "Return JSON."}],
                response_format={"type": "json_object"},
            ):
                pass
    finally:
        await provider.close()


@pytest.mark.asyncio
async def test_chat_can_disable_reasoning_without_changing_default_requests() -> None:
    payloads: list[dict[str, Any]] = []

    async def respond(request: httpx.Request) -> httpx.Response:
        payloads.append(json.loads(request.content))
        return httpx.Response(
            200,
            json={
                "choices": [
                    {
                        "message": {"role": "assistant", "content": "summary"},
                        "finish_reason": "stop",
                    }
                ],
                "usage": {"prompt_tokens": 2, "completion_tokens": 1, "total_tokens": 3},
            },
        )

    provider = LMStudioProvider(transport=httpx.MockTransport(respond))
    try:
        await provider.chat(
            model="fixture",
            messages=[{"role": "user", "content": "summarize"}],
            max_output_tokens=32,
            reasoning_effort="none",
        )
        await provider.chat(model="fixture", messages=[{"role": "user", "content": "chat"}])
        assert payloads[0]["reasoning_effort"] == "none"
        assert payloads[0]["max_tokens"] == 32
        assert "reasoning_effort" not in payloads[1]
    finally:
        await provider.close()


class CountedProvider(LMStudioProvider):
    def __init__(self, *, exact_context=True):
        super().__init__(exact_context=exact_context)
        self.counted = asyncio.Event()
        self.release = asyncio.Event()
        self.predictions = []
        self.unloaded = False
        self.failure = False
        self.tokens = 20

    async def _count_prompt_owned(self, request):
        assert self._inference_lock.locked()
        self.counted.set()
        await self.release.wait()
        if self.failure:
            raise PromptCountError("fixture failure")
        return PromptCount(
            model=request.model,
            prompt_tokens=self.tokens,
            context_length=1024,
            sdk_version="fixture",
        )

    async def _chat(self, **kwargs):
        assert self._inference_lock.locked()
        assert not self.unloaded
        self.predictions.append(kwargs)
        return {"ok": True}

    async def _stream(self, **kwargs):
        assert self._inference_lock.locked()
        assert not self.unloaded
        self.predictions.append(kwargs)
        yield "fixture"

    async def _unload_model(self, instance_id):
        self.unloaded = True


@pytest.mark.parametrize("streamed", [False, True])
async def test_count_inference_and_lifecycle_share_one_owner(streamed):
    provider = CountedProvider()

    async def predict():
        if streamed:
            return [
                chunk
                async for chunk in provider.stream(
                    model="fixture", messages=[{"role": "user", "content": "hello"}]
                )
            ]
        return await provider.chat(model="fixture", messages=[{"role": "user", "content": "hello"}])

    try:
        prediction = asyncio.create_task(predict())
        await provider.counted.wait()
        unload = asyncio.create_task(provider.unload_model("fixture"))
        await asyncio.sleep(0)
        assert not provider.unloaded
        provider.release.set()
        await prediction
        await unload
        assert provider.predictions[0]["max_output_tokens"] == 512
        assert provider.unloaded
    finally:
        await provider.close()


@pytest.mark.parametrize("failure", [False, True])
async def test_count_failure_or_context_exhaustion_prevents_prediction(failure):
    provider = CountedProvider()
    provider.release.set()
    provider.failure = failure
    provider.tokens = 1000
    try:
        with pytest.raises(ContextLimitError):
            await provider.chat(
                model="fixture",
                messages=[{"role": "user", "content": "hello"}],
                max_output_tokens=25,
            )
        assert not provider.predictions
        assert not provider._inference_lock.locked()
        provider.failure = False
        provider.tokens = 998
        assert await provider.chat(
            model="fixture", messages=[{"role": "user", "content": "hello"}], max_output_tokens=25
        ) == {"ok": True}
    finally:
        await provider.close()


async def test_cancelled_count_releases_owner_without_prediction():
    provider = CountedProvider()
    try:
        prediction = asyncio.create_task(
            provider.chat(model="fixture", messages=[{"role": "user", "content": "hello"}])
        )
        await provider.counted.wait()
        prediction.cancel()
        with pytest.raises(asyncio.CancelledError):
            await prediction
        assert not provider.predictions
        await asyncio.wait_for(provider.unload_model("fixture"), 1)
    finally:
        await provider.close()


async def test_inventory_websocket_count_error_retries_twice_within_deadline(monkeypatch):
    from xaa.providers import tokenization

    provider = LMStudioProvider()
    request = PromptCountRequest.model_validate(
        {"model": "fixture", "messages": [{"role": "user", "content": "hello"}]}
    )
    timeouts = []
    calls = 0

    async def count_prompt(base_url, payload, credential, *, timeout):
        nonlocal calls
        assert base_url == provider.base_url
        assert payload is request
        assert credential is None
        calls += 1
        timeouts.append(timeout)
        if calls < 3:
            raise PromptCountError(
                "safe failure",
                worker_error_type="LMStudioWebsocketError",
                worker_error_stage="model_inventory",
            )
        return PromptCount(
            model="fixture", prompt_tokens=1, context_length=1024, sdk_version="fixture"
        )

    monkeypatch.setattr(tokenization, "count_prompt", count_prompt)
    try:
        result = await provider._count_prompt_owned(request)
        assert result.prompt_tokens == 1
        assert calls == 3
        assert 0 < timeouts[0] <= 20
        assert timeouts[0] > timeouts[1] > timeouts[2] > 0
    finally:
        await provider.close()


async def test_inventory_websocket_count_error_stops_after_two_retries(monkeypatch):
    from xaa.providers import tokenization

    provider = LMStudioProvider()
    request = PromptCountRequest.model_validate(
        {"model": "fixture", "messages": [{"role": "user", "content": "hello"}]}
    )
    calls = 0

    async def count_prompt(base_url, payload, credential, *, timeout):
        nonlocal calls
        calls += 1
        raise PromptCountError(
            "safe failure",
            worker_error_type="LMStudioWebsocketError",
            worker_error_stage="model_inventory",
        )

    monkeypatch.setattr(tokenization, "count_prompt", count_prompt)
    try:
        with pytest.raises(PromptCountError, match="safe failure"):
            await provider._count_prompt_owned(request)
        assert calls == 3
    finally:
        await provider.close()


@pytest.mark.parametrize(
    ("error_type", "stage"),
    [("LMStudioServerError", "model_inventory"), ("LMStudioWebsocketError", "tokenization")],
)
async def test_count_error_outside_inventory_websocket_is_not_retried(
    monkeypatch, error_type, stage
):
    from xaa.providers import tokenization

    provider = LMStudioProvider()
    request = PromptCountRequest.model_validate(
        {"model": "fixture", "messages": [{"role": "user", "content": "hello"}]}
    )
    calls = 0

    async def count_prompt(base_url, payload, credential, *, timeout):
        nonlocal calls
        calls += 1
        raise PromptCountError(
            "safe failure", worker_error_type=error_type, worker_error_stage=stage
        )

    monkeypatch.setattr(tokenization, "count_prompt", count_prompt)
    try:
        with pytest.raises(PromptCountError):
            await provider._count_prompt_owned(request)
        assert calls == 1
    finally:
        await provider.close()


async def test_per_request_exact_admission_is_available_when_global_mode_is_off():
    provider = CountedProvider(exact_context=False)
    provider.release.set()
    admissions = []
    try:
        result = await provider.chat(
            model="fixture",
            messages=[{"role": "user", "content": "hello"}],
            require_exact_context=True,
            on_admission=lambda prompt, output: admissions.append((prompt, output)),
        )
        assert result == {"ok": True}
        assert admissions == [(21, 512)]
        assert provider.predictions[0]["max_output_tokens"] == 512
    finally:
        await provider.close()


async def test_per_request_exact_admission_covers_streaming():
    provider = CountedProvider(exact_context=False)
    provider.release.set()
    admissions = []
    try:
        chunks = [
            chunk
            async for chunk in provider.stream(
                model="fixture",
                messages=[{"role": "user", "content": "hello"}],
                require_exact_context=True,
                on_admission=lambda prompt, output: admissions.append((prompt, output)),
            )
        ]
        assert chunks == ["fixture"]
        assert admissions == [(21, 512)]
        assert provider.predictions[0]["max_output_tokens"] == 512
    finally:
        await provider.close()


async def test_per_request_exact_count_failure_blocks_before_prediction():
    provider = CountedProvider(exact_context=False)
    provider.release.set()
    provider.failure = True
    try:
        with pytest.raises(ContextLimitError, match="could not count") as failure:
            await provider.chat(
                model="fixture",
                messages=[{"role": "user", "content": "hello"}],
                require_exact_context=True,
            )
        assert failure.value.reason == "prompt_count_unavailable"
        assert not provider.predictions
    finally:
        await provider.close()


async def test_exact_count_one_token_overage_uses_reserved_margin():
    provider = CountedProvider()
    provider.release.set()
    admissions = []

    async def one_token_overage(**kwargs):
        provider.predictions.append(kwargs)
        return {
            "choices": [{"message": {"role": "assistant", "content": "candidate"}}],
            "usage": {"prompt_tokens": 21, "completion_tokens": 1, "total_tokens": 22},
        }

    provider._chat = one_token_overage
    try:
        response = await provider.chat(
            model="fixture",
            messages=[{"role": "user", "content": "hello"}],
            require_exact_context=True,
            on_admission=lambda prompt, output: admissions.append((prompt, output)),
        )
        assert response["usage"]["prompt_tokens"] == 21
        assert admissions == [(21, 512)]
    finally:
        await provider.close()


async def test_exact_count_mismatch_beyond_reserved_margin_discards_response():
    provider = CountedProvider()
    provider.release.set()

    async def mismatching_chat(**kwargs):
        provider.predictions.append(kwargs)
        return {
            "choices": [{"message": {"role": "assistant", "tool_calls": []}}],
            "usage": {"prompt_tokens": 22, "completion_tokens": 1, "total_tokens": 23},
        }

    provider._chat = mismatching_chat
    try:
        with pytest.raises(ContextLimitError) as failure:
            await provider.chat(
                model="fixture",
                messages=[{"role": "user", "content": "hello"}],
                require_exact_context=True,
            )
        assert failure.value.reason == "prompt_count_mismatch"
        assert failure.value.counted_prompt_tokens == 20
        assert failure.value.reported_prompt_tokens == 22
        assert failure.value.measured_usage == {
            "prompt_tokens": 22,
            "completion_tokens": 1,
            "total_tokens": 23,
        }
        assert len(provider.predictions) == 1
    finally:
        await provider.close()


async def test_exact_count_mismatch_in_stream_discards_final_chunk():
    import json

    provider = CountedProvider()
    provider.release.set()

    async def stream(**kwargs):
        yield json.dumps({"choices": [{"delta": {"content": "candidate"}}]})
        yield json.dumps(
            {
                "choices": [],
                "usage": {"prompt_tokens": 22, "completion_tokens": 1, "total_tokens": 23},
            }
        )

    provider._stream = stream
    try:
        with pytest.raises(ContextLimitError) as failure:
            _ = [
                chunk
                async for chunk in provider.stream(
                    model="fixture",
                    messages=[{"role": "user", "content": "hello"}],
                    require_exact_context=True,
                )
            ]
        assert failure.value.reason == "prompt_count_mismatch"
        assert provider.predictions == []
    finally:
        await provider.close()


async def test_run_reports_exact_count_unavailable_instead_of_context_overflow(
    workspace_tmp_path,
):
    store = RunStore(workspace_tmp_path / "count-unavailable.sqlite3")
    run = store.create_run(
        objective="Return a short answer",
        acceptance_criteria=[],
        workspace=None,
        mode="observe",
        model="fixture",
        max_total_tokens=1000,
        pre_inference_token_reservations=True,
    )

    class UnavailableCounter(LMStudioProvider):
        async def _count_prompt_owned(self, request):
            raise PromptCountError(
                "fixture failure",
                worker_error_type="LMStudioServerError",
                worker_error_stage="tokenization",
                worker_error_code="generic.tokenizeFailed",
            )

        async def _chat(self, **kwargs):
            raise AssertionError("Uncounted inference must not be sent")

    provider = UnavailableCounter(exact_context=False)
    try:
        await Coordinator(store, provider).execute(run["id"])
    finally:
        await provider.close()

    blocked = [
        event
        for event in store.list_events(run["id"])
        if event["event_type"] == "run.state_changed" and event["payload"].get("to") == "blocked"
    ]
    assert blocked[-1]["payload"]["reason"] == "prompt_count_unavailable"
    events = store.list_events(run["id"])
    assert not any(event["event_type"] == "model.message" for event in events)
    failure = next(event for event in events if event["event_type"] == "context.admission_failed")
    assert failure["payload"] == {
        "reason": "prompt_count_unavailable",
        "counter_error_type": "LMStudioServerError",
        "counter_error_stage": "tokenization",
        "counter_error_code": "generic.tokenizeFailed",
    }


async def test_tool_diagnostic_records_exact_counter_failure(workspace_tmp_path):
    store = RunStore(workspace_tmp_path / "diagnostic-count-unavailable.sqlite3")
    run = store.create_run(
        objective="Return a short answer",
        acceptance_criteria=[],
        workspace=None,
        mode="observe",
        model="fixture",
        max_total_tokens=1000,
        pre_inference_token_reservations=True,
    )

    class UnavailableCounter(LMStudioProvider):
        async def _count_prompt_owned(self, request):
            raise PromptCountError(
                "fixture failure",
                worker_error_type="LMStudioWebsocketError",
                worker_error_stage="model_inventory",
                worker_error_code="websocket_timeout",
            )

        async def _chat(self, **kwargs):
            raise AssertionError("Uncounted diagnostic inference must not be sent")

    provider = UnavailableCounter(exact_context=False)
    try:
        await Coordinator(store, provider).execute(run["id"])
    finally:
        await provider.close()

    events = store.list_events(run["id"])
    assert store.get_run(run["id"])["state"] == "blocked"
    failure = next(event for event in events if event["event_type"] == "context.admission_failed")
    assert failure["payload"] == {
        "reason": "prompt_count_unavailable",
        "counter_error_type": "LMStudioWebsocketError",
        "counter_error_stage": "model_inventory",
        "counter_error_code": "websocket_timeout",
    }
    assert not any(event["event_type"] == "diagnostic.inference.completed" for event in events)


async def test_run_blocks_on_prompt_count_mismatch_and_accounts_discarded_usage(workspace_tmp_path):
    store = RunStore(workspace_tmp_path / "count-mismatch.sqlite3")
    run = store.create_run(
        objective="Return a short answer",
        acceptance_criteria=[],
        workspace=None,
        mode="observe",
        model="fixture",
        max_total_tokens=1000,
        pre_inference_token_reservations=True,
    )

    class MismatchingProvider(CountedProvider):
        async def _chat(self, **kwargs):
            return {
                "choices": [
                    {
                        "message": {
                            "role": "assistant",
                            "tool_calls": [
                                {
                                    "id": "never-run",
                                    "type": "function",
                                    "function": {
                                        "name": "workspace_read_file",
                                        "arguments": '{"path":"secret.txt"}',
                                    },
                                }
                            ],
                        }
                    }
                ],
                "usage": {"prompt_tokens": 22, "completion_tokens": 1, "total_tokens": 23},
            }

    provider = MismatchingProvider(exact_context=False)
    provider.release.set()
    try:
        await Coordinator(store, provider).execute(run["id"])
    finally:
        await provider.close()

    events = store.list_events(run["id"])
    assert store.get_run(run["id"])["state"] == "blocked"
    assert not any(event["event_type"] in {"model.message", "tool.intended"} for event in events)
    assert not store.unresolved_tool_calls(run["id"])
    failed = next(event for event in events if event["event_type"] == "context.admission_failed")
    assert failed["payload"] == {
        "reason": "prompt_count_mismatch",
        "counted_prompt_tokens": 20,
        "reported_prompt_tokens": 22,
    }
    assert store.token_usage(run["id"]) == {
        "prompt_tokens": 22,
        "completion_tokens": 1,
        "total_tokens": 23,
        "unmeasured_calls": 0,
    }
    assert store.usage_report(run["id"])["outstanding_reservations"] == 0


async def test_specialist_mismatch_blocks_task_and_accounts_usage_without_tool_intent(
    workspace_tmp_path,
):
    store = RunStore(workspace_tmp_path / "specialist-count-mismatch.sqlite3")
    run = store.create_run(
        objective="Inspect the workspace",
        acceptance_criteria=[],
        workspace=str(workspace_tmp_path),
        mode="observe",
        model="fixture",
        max_total_tokens=1000,
        max_output_tokens=100,
        pre_inference_token_reservations=True,
    )
    parent = store.acquire_lease(run["id"], "coordinator")
    tasks = TaskStore(store)
    tasks.save_plan(
        run["id"],
        parent,
        [TaskDefinition(id="inspect", objective="Read input.txt", max_iterations=1)],
    )

    class MismatchingProvider(CountedProvider):
        async def _chat(self, **kwargs):
            return {
                "choices": [
                    {
                        "message": {
                            "role": "assistant",
                            "tool_calls": [
                                {
                                    "id": "never-run",
                                    "type": "function",
                                    "function": {
                                        "name": "workspace_read_file",
                                        "arguments": '{"path":"input.txt"}',
                                    },
                                }
                            ],
                        }
                    }
                ],
                "usage": {"prompt_tokens": 22, "completion_tokens": 1, "total_tokens": 23},
            }

    provider = MismatchingProvider(exact_context=False)
    provider.release.set()
    try:
        statuses = await SpecialistRunner(store, provider).run_ready(
            run["id"], parent, deadline=time.monotonic() + 10
        )
    finally:
        await provider.close()

    assert statuses == [{"task_id": "inspect", "status": "blocked"}]
    assert tasks.records(run["id"])[0]["blocked_reason"] == "prompt_count_mismatch"
    events = store.list_events(run["id"])
    assert not any(
        event["event_type"] in {"task.model.message", "tool.intended"} for event in events
    )
    incomplete = next(event for event in events if event["event_type"] == "task.model.incomplete")
    assert incomplete["payload"]["response_discarded"] is True
    assert incomplete["payload"]["usage"]["total_tokens"] == 23
    assert store.token_usage(run["id"])["total_tokens"] == 23
    assert store.usage_report(run["id"])["outstanding_reservations"] == 0


async def test_conservative_context_estimate_bounds_image_data_url():
    provider = LMStudioProvider()
    provider._context_limits["fixture"] = 10_000
    try:
        provider._check_context(
            "fixture",
            [
                {
                    "role": "user",
                    "content": [
                        {"type": "text", "text": "Describe this"},
                        {
                            "type": "image_url",
                            "image_url": {"url": "data:image/png;base64," + "A" * 4_000_000},
                        },
                    ],
                }
            ],
            max_output_tokens=512,
        )
    finally:
        await provider.close()


@pytest.mark.parametrize("reverse_instances", [False, True])
async def test_discovery_preserves_loaded_instance_context_boundaries(reverse_instances):
    import httpx
    from xaa.providers.lm_studio import ContextLimitError

    instances = [
        {"id": "fixture", "config": {"context_length": 4096}},
        {"id": "fixture:2", "config": {"context_length": 16384}},
    ]
    if reverse_instances:
        instances.reverse()

    def handle(request):
        if request.url.path == "/v1/models":
            return httpx.Response(200, json={"data": [{"id": "fixture"}]})
        return httpx.Response(
            200,
            json={"models": [{"key": "fixture", "loaded_instances": instances}]},
        )

    provider = LMStudioProvider()
    await provider._client.aclose()
    provider._client = httpx.AsyncClient(
        base_url=provider.base_url, transport=httpx.MockTransport(handle)
    )
    try:
        models = await provider.models()
        assert {
            instance.id: instance.context_length for instance in models[0].loaded_instances
        } == {"fixture": 4096, "fixture:2": 16384}
        messages = [{"role": "user", "content": "x" * 4500}]
        with pytest.raises(ContextLimitError):
            provider._check_context("fixture", messages, None, max_output_tokens=512)
        provider._check_context("fixture:2", messages, None, max_output_tokens=512)

        instances.clear()
        await provider.models()
        assert "fixture" not in provider._context_limits
        assert "fixture:2" not in provider._context_limits
    finally:
        await provider.close()


async def test_discovery_uses_smallest_context_for_ambiguous_base_alias():
    import httpx
    from xaa.providers.lm_studio import ContextLimitError

    def handle(request):
        if request.url.path == "/v1/models":
            return httpx.Response(200, json={"data": [{"id": "fixture"}]})
        return httpx.Response(
            200,
            json={
                "models": [
                    {
                        "key": "fixture",
                        "loaded_instances": [
                            {"id": "fixture:1", "config": {"context_length": 4096}},
                            {"id": "fixture:2", "config": {"context_length": 16384}},
                        ],
                    }
                ]
            },
        )

    provider = LMStudioProvider()
    await provider._client.aclose()
    provider._client = httpx.AsyncClient(
        base_url=provider.base_url, transport=httpx.MockTransport(handle)
    )
    try:
        await provider.models()
        with pytest.raises(ContextLimitError):
            provider._check_context("fixture", [{"role": "user", "content": "x" * 4500}], None)
        provider._check_context("fixture:2", [{"role": "user", "content": "x" * 4500}], None)
    finally:
        await provider.close()


@pytest.mark.parametrize("loaded_first", [False, True])
async def test_discovery_merges_duplicate_native_catalog_rows(loaded_first):
    import httpx

    unloaded = {
        "key": "fixture",
        "max_context_length": 32768,
        "size_bytes": 100,
        "capabilities": {"vision": True, "trained_for_tool_use": True},
        "loaded_instances": [],
    }
    loaded = {
        "key": "fixture",
        "max_context_length": 65536,
        "size_bytes": 90,
        "capabilities": {"vision": True, "trained_for_tool_use": True},
        "loaded_instances": [{"id": "fixture:loaded", "config": {"context_length": 16384}}],
    }
    entries = [loaded, unloaded] if loaded_first else [unloaded, loaded]

    def handle(request):
        if request.url.path == "/v1/models":
            return httpx.Response(200, json={"data": [{"id": "fixture"}]})
        return httpx.Response(200, json={"models": entries})

    provider = LMStudioProvider()
    await provider._client.aclose()
    provider._client = httpx.AsyncClient(
        base_url=provider.base_url, transport=httpx.MockTransport(handle)
    )
    try:
        models = await provider.models()
        model = next(item for item in models if item.id == "fixture")
        assert model.loaded is True
        assert model.context_length == 32768
        assert model.size_bytes == 100
        assert model.capabilities.vision is True
        assert model.capabilities.trained_for_tool_use is True
        assert [(instance.id, instance.context_length) for instance in model.loaded_instances] == [
            ("fixture:loaded", 16384)
        ]
        assert provider.context_limit_for("fixture") == 16384
        assert provider.context_limit_for("fixture:loaded") == 16384
    finally:
        await provider.close()


async def test_streamed_default_cap_is_verified_after_assembly():
    import json

    import httpx
    from xaa.providers.lm_studio import ProviderError

    provider = CountedProvider()
    provider.release.set()
    # Use the production streaming transport rather than the fixture's raw stream.
    provider._stream = LMStudioProvider._stream.__get__(provider)
    await provider._client.aclose()

    def handle(request):
        payload = json.loads(request.content)
        assert payload["max_tokens"] == 512
        chunks = [
            {"choices": [{"index": 0, "delta": {"content": "answer"}, "finish_reason": None}]},
            {"choices": [{"index": 0, "delta": {}, "finish_reason": "stop"}]},
            {
                "choices": [],
                "usage": {"prompt_tokens": 20, "completion_tokens": 513, "total_tokens": 533},
            },
        ]
        return httpx.Response(
            200,
            text="".join("data: " + json.dumps(chunk) + "\n\n" for chunk in chunks)
            + "data: [DONE]\n\n",
        )

    provider._client = httpx.AsyncClient(
        base_url=provider.base_url, transport=httpx.MockTransport(handle)
    )
    try:
        with pytest.raises(ProviderError, match="exceeded"):
            await provider.chat_streamed(
                model="fixture", messages=[{"role": "user", "content": "hello"}]
            )
    finally:
        await provider.close()
