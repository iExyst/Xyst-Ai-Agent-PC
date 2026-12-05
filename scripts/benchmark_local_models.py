"""Small repeatable real-model workspace benchmark; never selects a production default."""

import argparse
import asyncio
import ctypes
import json
import os
import platform
import statistics
import subprocess
import time
from pathlib import Path
from typing import Any, cast
from uuid import uuid4

import httpx
from pydantic import BaseModel, ConfigDict
from xaa.providers.contracts import TokenUsage, validate_completion
from xaa.providers.lm_studio import AdmissionCallback, LMStudioProvider, ReasoningEffort
from xaa.runtime.coordinator import Coordinator
from xaa.runtime.directory_listing import ListDirectoryArguments
from xaa.runtime.executor import (
    ApplyPatchArguments,
    CreateFileArguments,
    ReadFileArguments,
    ReplaceTextArguments,
    WriteFileArguments,
)
from xaa.runtime.git_tools import GitArguments
from xaa.runtime.planning import SavePlanArguments
from xaa.runtime.specialists import RunReadyArguments
from xaa.runtime.system_resources import SystemResourceMonitor, summarize_resource_samples
from xaa.runtime.workspace_search import SearchArguments
from xaa.storage.runs import RunStore

RESOURCE_SAMPLE_INTERVAL_SECONDS = 1.0
MAX_RESOURCE_SAMPLES_PER_TRIAL = 512


class Echo(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")
    value: str


SCHEMAS: dict[str, type[BaseModel]] = {
    "xaa_echo": Echo,
    "workspace_read_file": ReadFileArguments,
    "workspace_replace_text": ReplaceTextArguments,
    "workspace_write_file": WriteFileArguments,
    "workspace_create_file": CreateFileArguments,
    "workspace_apply_patch": ApplyPatchArguments,
    "workspace_list_directory": ListDirectoryArguments,
    "workspace_search": SearchArguments,
    "workspace_git_inspect": GitArguments,
    "plan_save": SavePlanArguments,
    "plan_run_ready": RunReadyArguments,
}


class MeasuredProvider(LMStudioProvider):
    def __init__(self, address: str) -> None:
        super().__init__(address)
        self.latencies: list[float] = []
        self.proposed = self.valid = self.invalid_envelopes = self.request_errors = 0
        self.tokens = 0
        self.unmeasured_usage = 0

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
        reasoning_effort: ReasoningEffort | None = None,
        on_admission: AdmissionCallback | None = None,
        require_exact_context: bool = False,
    ) -> dict[str, Any]:
        started = time.monotonic()
        try:
            response = await super().chat(
                model=model,
                messages=messages,
                tools=tools,
                response_format=response_format,
                max_output_tokens=max_output_tokens,
                top_k=top_k,
                temperature=temperature,
                top_p=top_p,
                presence_penalty=presence_penalty,
                frequency_penalty=frequency_penalty,
                stop=stop,
                reasoning_effort=reasoning_effort,
                on_admission=on_admission,
                require_exact_context=require_exact_context,
            )
            try:
                choice = validate_completion(response)
                allowed = {tool["function"]["name"] for tool in tools or []}
                for call in choice.message.tool_calls or []:
                    self.proposed += 1
                    try:
                        SCHEMAS[call.function.name].model_validate_json(call.function.arguments)
                        self.valid += call.function.name in allowed
                    except (ValueError, KeyError):
                        pass  # Recorded as a schema-invalid/unavailable proposal, not silently accepted.
                if response.get("usage") is not None:
                    self.tokens += TokenUsage.model_validate(response["usage"]).total_tokens
                else:
                    self.unmeasured_usage += 1
            except (ValueError, KeyError, TypeError):
                self.invalid_envelopes += 1
            return response
        except Exception:
            self.request_errors += 1
            raise
        finally:
            self.latencies.append(time.monotonic() - started)


class MemoryStatus(ctypes.Structure):
    _fields_ = [
        ("length", ctypes.c_uint32),
        ("load", ctypes.c_uint32),
        *[
            (name, ctypes.c_uint64)
            for name in [
                "total_physical",
                "available_physical",
                "total_page",
                "available_page",
                "total_virtual",
                "available_virtual",
                "extended",
            ]
        ],
    ]


def resources() -> dict[str, Any]:
    snapshot: dict[str, Any] = {
        "scope": "host-wide point-in-time; not process-attributed or peak usage"
    }
    if os.name == "nt":
        status = MemoryStatus()
        status.length = ctypes.sizeof(status)
        memory = ctypes.WinDLL("kernel32", use_last_error=True).GlobalMemoryStatusEx
        memory.argtypes = [ctypes.POINTER(MemoryStatus)]
        memory.restype = ctypes.c_int
        if memory(ctypes.byref(status)):
            snapshot["physical_memory_total_bytes"] = status.total_physical
            snapshot["physical_memory_used_bytes"] = (
                status.total_physical - status.available_physical
            )
    try:
        result = subprocess.run(
            [
                "nvidia-smi",
                "--query-gpu=name,memory.total,memory.used,utilization.gpu,driver_version",
                "--format=csv,noheader,nounits",
            ],
            capture_output=True,
            text=True,
            timeout=3,
            check=True,
            creationflags=0x08000000 if os.name == "nt" else 0,
        )
        snapshot["nvidia_gpu_rows"] = result.stdout.strip().splitlines()
    except (OSError, subprocess.SubprocessError):
        snapshot["gpu_sample"] = "unavailable"
    return snapshot


class HostResourceSampler:
    """Collect bounded host resource samples while one trial is executing."""

    def __init__(self, provider: LMStudioProvider) -> None:
        self.provider = provider
        self.monitor = SystemResourceMonitor()
        self.samples: list[dict[str, Any]] = []
        self.sample_times: list[float] = []
        self.sample_errors = 0
        self.stop_event = asyncio.Event()
        self.task: asyncio.Task[None] | None = None

    async def _sample(self) -> None:
        if len(self.samples) >= MAX_RESOURCE_SAMPLES_PER_TRIAL:
            self.stop_event.set()
            return
        try:
            snapshot = await asyncio.to_thread(
                self.monitor.snapshot, self.provider.inference_queue_snapshot()
            )
            self.samples.append(snapshot)
            self.sample_times.append(time.monotonic())
        except Exception:  # noqa: BLE001 - hardware telemetry must not fail a benchmark trial
            # Benchmark results remain usable if a host counter is temporarily unavailable.
            self.sample_errors += 1

    async def _sample_until_stopped(self) -> None:
        while not self.stop_event.is_set():
            try:
                await asyncio.wait_for(
                    self.stop_event.wait(), timeout=RESOURCE_SAMPLE_INTERVAL_SECONDS
                )
            except TimeoutError:
                await self._sample()

    async def start(self) -> None:
        await self._sample()
        self.task = asyncio.create_task(self._sample_until_stopped())

    async def sample_now(self) -> None:
        """Capture an immediate sample at a trial boundary."""
        await self._sample()

    async def close(self) -> dict[str, Any]:
        self.stop_event.set()
        if self.task is not None:
            await self.task
        await asyncio.to_thread(self.monitor.close)
        summary = summarize_resource_samples(self.samples)
        intervals = [
            current - previous
            for previous, current in zip(self.sample_times, self.sample_times[1:])
        ]
        summary["target_sample_interval_seconds"] = RESOURCE_SAMPLE_INTERVAL_SECONDS
        summary["observed_mean_sample_interval_seconds"] = (
            round(sum(intervals) / len(intervals), 3) if intervals else None
        )
        summary["samples_capped"] = len(self.samples) >= MAX_RESOURCE_SAMPLES_PER_TRIAL
        summary["sample_errors"] = self.sample_errors
        return summary


async def native_loaded_instances(address: str) -> dict[str, list[tuple[str, int | None]]]:
    """Read loaded instance IDs so a benchmark never unloads an instance the user already had."""
    async with httpx.AsyncClient(base_url=address.rstrip("/"), timeout=10) as client:
        response = await client.get("/api/v1/models")
        response.raise_for_status()
    payload: object = response.json()
    if not isinstance(payload, dict):
        raise TypeError(
            "LM Studio native model inventory is unavailable; refusing lifecycle changes."
        )
    payload_dict = cast(dict[str, Any], payload)
    raw_models: object = payload_dict.get("models")
    if not isinstance(raw_models, list):
        raise TypeError(
            "LM Studio native model inventory is unavailable; refusing lifecycle changes."
        )
    loaded: dict[str, list[tuple[str, int | None]]] = {}
    for raw_item in cast(list[object], raw_models):
        if not isinstance(raw_item, dict):
            continue
        raw_model = cast(dict[str, Any], raw_item)
        if not isinstance(raw_model.get("key"), str):
            continue
        instances: list[tuple[str, int | None]] = []
        raw_instances = raw_model.get("loaded_instances")
        for raw_instance_item in (
            cast(list[object], raw_instances) if isinstance(raw_instances, list) else []
        ):
            if not isinstance(raw_instance_item, dict):
                continue
            raw_instance = cast(dict[str, Any], raw_instance_item)
            if not isinstance(raw_instance.get("id"), str):
                continue
            raw_config: object = raw_instance.get("config")
            config = cast(dict[str, Any], raw_config) if isinstance(raw_config, dict) else {}
            context: object = config.get("context_length")
            instances.append((raw_instance["id"], context if type(context) is int else None))
        loaded[raw_model["key"]] = instances
    return loaded


def choose_loaded_instance(
    instances: list[tuple[str, int | None]], preferred_context: int
) -> tuple[str, int | None] | None:
    """Prefer an existing instance at the requested context without changing its configuration."""
    return next(
        (item for item in instances if item[1] == preferred_context),
        instances[0] if instances else None,
    )


async def trial(
    root: Path,
    model: str,
    inference_model: str,
    context_length: int | None,
    case: str,
    repetition: int,
    address: str,
) -> dict[str, Any]:
    folder = root / f"trial-{uuid4()}"
    workspace = folder / "workspace"
    workspace.mkdir(parents=True)
    nonce = f"FIXTURE-{uuid4().hex}"
    initial = (nonce + "\nvalue=1\n").encode()
    expected = (nonce + "\nvalue=2\n").encode() if case == "targeted_edit" else initial
    target = workspace / "input.txt"
    target.write_bytes(initial)
    (workspace / "neighbor.txt").write_bytes(b"preserve")
    store = RunStore(folder / "runs.sqlite3")
    objective = "Read input.txt with workspace_read_file and report the exact FIXTURE code in it. Do not edit files."
    if case == "targeted_edit":
        objective = "Read input.txt with workspace_read_file. Use workspace_replace_text to replace the unique old_text value=1 with new_text value=2 using the returned sha256. Preserve all other bytes, including the FIXTURE code and newlines. Report the result."
    run = store.create_run(
        objective=objective,
        acceptance_criteria=["Exact fixture result and preserved neighbor"],
        workspace=str(workspace),
        mode="workspace" if case == "targeted_edit" else "observe",
        model=inference_model,
        max_iterations=6,
        max_seconds=45,
        file_checks=[{"path": "input.txt", "expected_content": expected.decode()}]
        if case == "targeted_edit"
        else [],
    )
    provider = MeasuredProvider(address)
    before = await asyncio.to_thread(resources)
    sampler = HostResourceSampler(provider)
    error = None
    started = time.monotonic()
    try:
        await sampler.start()
        await provider.models()
        await Coordinator(store, provider).execute(run["id"])
    except Exception as exc:  # noqa: BLE001 - benchmark records failed trials and continues without fallback
        error = type(exc).__name__
    finally:
        host_resource_peak = await sampler.close()
        await provider.close()
    duration = time.monotonic() - started
    events = store.list_events(run["id"])
    history = store.conversation_messages(run["id"])
    requested_tool = "workspace_replace_text" if case == "targeted_edit" else "workspace_read_file"
    requested_ids = {
        call["id"]
        for message in history
        for call in message.get("tool_calls", [])
        if call["function"]["name"] == requested_tool
    }
    follows_tool = any(
        event["event_type"] == "tool.completed" and event["payload"].get("call_id") in requested_ids
        for event in events
    )
    actual = target.read_bytes()
    saved = store.get_run(run["id"])
    assert saved is not None
    answer = history[-1].get("content", "") if history else ""
    passed = bool(
        saved["state"] == "verifying"
        and actual == expected
        and (workspace / "neighbor.txt").read_bytes() == b"preserve"
        and follows_tool
        and (case != "read_nonce" or nonce in answer)
        and not store.unresolved_tool_calls(run["id"])
    )
    return {
        "model": model,
        "inference_model": inference_model,
        "context_length": context_length,
        "case": case,
        "repetition": repetition,
        "passed": passed,
        "state": saved["state"],
        "error_class": error,
        "last_state_reason": next(
            (
                event["payload"].get("reason")
                for event in reversed(events)
                if event["event_type"] == "run.state_changed"
            ),
            None,
        ),
        "run_id": run["id"],
        "evidence": str(folder),
        "wall_seconds": duration,
        "request_wall_seconds": provider.latencies,
        "requests_including_diagnostic": len(provider.latencies),
        "schema_valid_tool_proposals": provider.valid,
        "parseable_tool_proposals": provider.proposed,
        "invalid_completion_envelopes": provider.invalid_envelopes,
        "request_errors": provider.request_errors,
        "tokens_including_diagnostic": provider.tokens,
        "responses_without_measured_usage": provider.unmeasured_usage,
        "exact_file_bytes": actual == expected,
        "requested_tool_used": follows_tool,
        "host_before": before,
        "host_resource_peak_during_trial": host_resource_peak,
        "host_after": await asyncio.to_thread(resources),
    }


async def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--models", nargs="+", default=["qwen2.5-0.5b-instruct", "qwen3-0.6b", "qwen/qwen3.5-9b"]
    )
    parser.add_argument("--repetitions", type=int, default=2)
    args = parser.parse_args()
    if not 1 <= args.repetitions <= 10:
        raise ValueError("Use 1 through 10 repetitions.")
    address = os.environ.get("LM_STUDIO_URL", "http://127.0.0.1:1234")
    root = (Path(".acceptance") / str(uuid4())).resolve()
    root.mkdir(parents=True)
    loader = LMStudioProvider(address)
    trials: list[dict[str, Any]] = []
    report: dict[str, Any] = {
        "benchmark_complete": False,
        "production_default_selected": False,
        "requested_context_length": 16384,
        "trial_limits": {"iterations": 6, "seconds": 45},
        "hardware": {"platform": platform.platform(), "processor": platform.processor()},
        "trials": trials,
        "limitations": [
            "Small fixture sample, no production-default recommendation.",
            "No streaming, cancellation/recovery, complex coding or multi-agent reliability coverage.",
            "Periodic peak samples are host-wide, include unrelated processes, and can miss spikes shorter than the one-second sample interval.",
            "Model-load resource samples are available only when the benchmark loads the instance; pre-existing instances have no load-phase sample.",
            "Schema validity measures parseable proposals; invalid completion envelopes are reported separately.",
            "Request timing/token metrics include each trial's fresh harmless capability diagnostic; load time is separate.",
        ],
    }

    def save() -> None:
        (root / "report.json").write_text(json.dumps(report, indent=2), encoding="utf-8")

    save()
    try:
        installed = {model.id for model in await loader.models()}
        loaded_instances = await native_loaded_instances(address)
        if set(args.models) - installed:
            raise ValueError(
                "Benchmark requested a model not already installed; no downloads are allowed."
            )
        if missing_inventory := set(args.models) - loaded_instances.keys():
            raise TypeError(
                "LM Studio native model inventory omitted requested model(s); "
                f"refusing lifecycle changes: {', '.join(sorted(missing_inventory))}."
            )
        for model in args.models:
            instance = None
            owned_instance = False
            model_load_resource_peak: dict[str, Any] | None = None
            existing = choose_loaded_instance(
                loaded_instances.get(model, []), report["requested_context_length"]
            )
            try:
                if existing is not None:
                    instance, actual_context = existing
                    load_seconds = 0.0
                else:
                    load_started = time.monotonic()
                    load_sampler = HostResourceSampler(loader)
                    await load_sampler.start()
                    try:
                        instance = await loader.load_model(
                            model, context_length=report["requested_context_length"]
                        )
                        await load_sampler.sample_now()
                    finally:
                        model_load_resource_peak = await load_sampler.close()
                    actual_context = report["requested_context_length"]
                    load_seconds = time.monotonic() - load_started
                    owned_instance = True
                for repetition in range(1, args.repetitions + 1):
                    for case in ["read_nonce", "targeted_edit"]:
                        result = await trial(
                            root,
                            model,
                            instance,
                            actual_context,
                            case,
                            repetition,
                            address,
                        )
                        result["model_load_seconds"] = load_seconds
                        result["model_load_resource_peak"] = model_load_resource_peak
                        result["used_preexisting_instance"] = existing is not None
                        trials.append(result)
                        save()
                        print(
                            json.dumps(
                                {
                                    key: result[key]
                                    for key in [
                                        "model",
                                        "case",
                                        "repetition",
                                        "passed",
                                        "state",
                                        "wall_seconds",
                                        "error_class",
                                    ]
                                }
                            ),
                            flush=True,
                        )
            finally:
                if owned_instance and instance is not None:
                    await loader.unload_model(instance)
        summary: list[dict[str, Any]] = []
        for model in args.models:
            rows = [row for row in trials if row["model"] == model]
            latencies = [value for row in rows for value in row["request_wall_seconds"]]
            proposals = sum(row["parseable_tool_proposals"] for row in rows)
            valid = sum(row["schema_valid_tool_proposals"] for row in rows)
            summary.append(
                {
                    "model": model,
                    "completed": sum(row["passed"] for row in rows),
                    "trials": len(rows),
                    "schema_valid_tool_proposals": valid,
                    "parseable_tool_proposals": proposals,
                    "invalid_completion_envelopes": sum(
                        row["invalid_completion_envelopes"] for row in rows
                    ),
                    "median_request_wall_seconds": statistics.median(latencies)
                    if latencies
                    else None,
                }
            )
        report.update(benchmark_complete=True, summary=summary)
        save()
        print(
            json.dumps({"benchmark_complete": True, "summary": summary, "evidence": str(root)}),
            flush=True,
        )
    finally:
        await loader.close()


if __name__ == "__main__":
    asyncio.run(main())
