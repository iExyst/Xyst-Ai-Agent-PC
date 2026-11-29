"""Verify packaged CLI entry points in the frozen engine without inference."""

from __future__ import annotations

import argparse
import asyncio
import base64
import hashlib
import json
import os
import socket
import subprocess
import sys
import tempfile
import wave
from importlib.metadata import version
from io import BytesIO
from pathlib import Path
from typing import Any, cast
from uuid import uuid4

import uvicorn
from acp import (
    PROTOCOL_VERSION,
    audio_block,
    embedded_blob_resource,
    resource_block,
    spawn_agent_process,
)
from acp.interfaces import Client
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

_FIXTURE_TOKEN = "frozen-acp-fixture-token-long-enough-for-xaa"
_FIXTURE_DOCUMENT = b"Packaged ACP document acceptance fixture."


def _fixture_wav() -> bytes:
    output = BytesIO()
    with wave.open(output, "wb") as wav:
        wav.setnchannels(1)
        wav.setsampwidth(2)
        wav.setframerate(16_000)
        wav.writeframes(b"\0\0" * 160)
    return output.getvalue()


class _AcpUpdateSink:
    async def session_update(self, session_id: str, update: Any, **kwargs: Any) -> None:
        return None


def _fixture_api() -> tuple[FastAPI, dict[str, Any]]:
    app = FastAPI()
    state: dict[str, Any] = {"sessions": {}, "requests": {}, "runs": {}}

    @app.middleware("http")
    async def require_fixture_token(request: Request, call_next: Any) -> Any:
        if request.headers.get("authorization") != f"Bearer {_FIXTURE_TOKEN}":
            return JSONResponse(status_code=401, content={"detail": "unauthorized"})
        return await call_next(request)

    @app.get("/models")
    async def list_models() -> list[dict[str, str]]:
        return [{"id": "frozen-fixture-model"}]

    @app.post("/chat/sessions/{session_id}")
    async def create_session(session_id: str, request: Request) -> dict[str, Any]:
        settings = await request.json()
        record: dict[str, Any] = {
            "session_id": session_id,
            "model": settings["model"],
            "workspace": settings["workspace"],
            "mode": settings["mode"],
            "messages": [],
        }
        state["sessions"][session_id] = record
        return record

    @app.get("/chat/sessions/{session_id}")
    async def get_session(session_id: str) -> Any:
        record = state["sessions"].get(session_id)
        if record is None:
            return JSONResponse(status_code=404, content={"detail": "not found"})
        return record

    @app.post("/runs")
    async def create_run(request: Request) -> dict[str, str]:
        payload = await request.json()
        run_id = uuid4().hex
        state["requests"][run_id] = payload
        state["runs"][run_id] = "completed"
        return {"id": run_id}

    @app.get("/runs/{run_id}")
    async def get_run(run_id: str) -> Any:
        state_value = state["runs"].get(run_id)
        if state_value is None:
            return JSONResponse(status_code=404, content={"detail": "not found"})
        return {"state": state_value}

    @app.get("/runs/{run_id}/events")
    async def get_run_events(run_id: str, after: int = 0) -> list[dict[str, Any]]:
        if after >= 1:
            return []
        return [
            {
                "sequence": 1,
                "event_type": "model.message",
                "payload": {"message": {"content": "Frozen ACP fixture accepted."}},
            }
        ]

    @app.post("/chat/sessions/{session_id}/turn")
    async def save_turn(session_id: str, request: Request) -> Any:
        turn = await request.json()
        record = state["sessions"][session_id]
        record["messages"].extend(
            [
                {"role": "user", "content": turn["user_message"], "run_id": turn["run_id"]},
                {
                    "role": "assistant",
                    "content": turn["assistant_message"],
                    "run_id": turn["run_id"],
                },
            ]
        )
        return record

    return app, state


async def _accept_frozen_acp_document(
    engine: Path, workspace: Path, *, source_python: bool = False
) -> dict[str, Any]:
    app, state = _fixture_api()
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as reservation:
        reservation.bind(("127.0.0.1", 0))
        port = int(reservation.getsockname()[1])
    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, log_level="critical"))
    server_task = asyncio.create_task(server.serve())
    try:
        deadline = asyncio.get_running_loop().time() + 10
        while not server.started:
            if server_task.done():
                await server_task
                raise RuntimeError("Frozen ACP fixture API stopped before starting.")
            if asyncio.get_running_loop().time() >= deadline:
                raise TimeoutError("Frozen ACP fixture API did not start.")
            await asyncio.sleep(0.02)

        sink = _AcpUpdateSink()
        process_env = {**os.environ, "XAA_API_TOKEN": _FIXTURE_TOKEN}
        if source_python:
            command = sys.executable
            command_args = (
                "-m",
                "xaa.cli",
                "--api-url",
                f"http://127.0.0.1:{port}",
                "acp",
                "--model",
                "frozen-fixture-model",
                "--workspace",
                str(workspace),
                "--mode",
                "observe",
            )
        else:
            command = str(engine)
            command_args = (
                "--cli",
                "--api-url",
                f"http://127.0.0.1:{port}",
                "acp",
                "--model",
                "frozen-fixture-model",
                "--workspace",
                str(workspace),
                "--mode",
                "observe",
            )
        async with spawn_agent_process(
            cast(Client, sink),
            command,
            *command_args,
            env=process_env,
            cwd=workspace,
        ) as (connection, _process):
            initialized = await connection.initialize(protocol_version=PROTOCOL_VERSION)
            if initialized.protocol_version != PROTOCOL_VERSION:
                raise RuntimeError("Frozen ACP negotiated an unexpected protocol version.")
            session = await connection.new_session(cwd=str(workspace), mcp_servers=[])
            encoded_document = base64.b64encode(_FIXTURE_DOCUMENT).decode("ascii")
            prompt_result = await connection.prompt(
                session_id=session.session_id,
                prompt=[
                    resource_block(
                        embedded_blob_resource(
                            "file:///fixture/brief.txt",
                            encoded_document,
                            mime_type="text/plain",
                        )
                    )
                ],
            )
            if prompt_result.stop_reason != "end_turn":
                raise RuntimeError("Frozen ACP document prompt did not finish its fixture turn.")

        if len(state["requests"]) != 1:
            raise RuntimeError("Frozen ACP did not submit exactly one fixture run.")
        request = cast(dict[str, Any], next(iter(state["requests"].values())))
        expected_data_url = (
            f"data:text/plain;base64,{base64.b64encode(_FIXTURE_DOCUMENT).decode('ascii')}"
        )
        if request.get("document") != expected_data_url:
            raise RuntimeError("Frozen ACP did not forward the embedded document bytes.")
        if request.get("document_filename") != "acp-attachment.txt":
            raise RuntimeError("Frozen ACP did not send the canonical document filename.")
        if request.get("image") is not None:
            raise RuntimeError("Frozen ACP misclassified the document as an image.")
        if (
            "embedded document resource supplied as untrusted input"
            not in str(request.get("objective", "")).lower()
        ):
            raise RuntimeError("Frozen ACP omitted the embedded-document trust boundary.")
        saved_turns = next(iter(state["sessions"].values()))["messages"]
        if (
            len(saved_turns) != 2
            or "Document attachment (acp-attachment.txt)" not in saved_turns[0]["content"]
        ):
            raise RuntimeError("Frozen ACP did not save only the document attachment reference.")
        return {
            "passed": True,
            "document_filename": "acp-attachment.txt",
            "document_bytes": len(_FIXTURE_DOCUMENT),
            "document_sha256": hashlib.sha256(_FIXTURE_DOCUMENT).hexdigest(),
            "document_forwarded": True,
            "saved_attachment_reference_only": True,
            "model_inference_requested": False,
        }
    finally:
        server.should_exit = True
        try:
            await asyncio.wait_for(server_task, timeout=5)
        except TimeoutError:
            server_task.cancel()
            await asyncio.gather(server_task, return_exceptions=True)


async def _accept_frozen_acp_audio(engine: Path, workspace: Path) -> dict[str, Any]:
    app, state = _fixture_api()
    audio = _fixture_wav()
    encoded_audio = base64.b64encode(audio).decode("ascii")
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as reservation:
        reservation.bind(("127.0.0.1", 0))
        port = int(reservation.getsockname()[1])
    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, log_level="critical"))
    server_task = asyncio.create_task(server.serve())
    try:
        deadline = asyncio.get_running_loop().time() + 10
        while not server.started:
            if server_task.done():
                await server_task
                raise RuntimeError("Frozen ACP audio fixture API stopped before starting.")
            if asyncio.get_running_loop().time() >= deadline:
                raise TimeoutError("Frozen ACP audio fixture API did not start.")
            await asyncio.sleep(0.02)

        async with spawn_agent_process(
            cast(Client, _AcpUpdateSink()),
            str(engine),
            "--cli",
            "--api-url",
            f"http://127.0.0.1:{port}",
            "acp",
            "--model",
            "frozen-fixture-model",
            "--workspace",
            str(workspace),
            "--mode",
            "observe",
            env={**os.environ, "XAA_API_TOKEN": _FIXTURE_TOKEN},
            cwd=workspace,
        ) as (connection, _process):
            initialized = await connection.initialize(protocol_version=PROTOCOL_VERSION)
            capabilities = initialized.agent_capabilities
            if (
                capabilities is None
                or capabilities.prompt_capabilities is None
                or capabilities.prompt_capabilities.audio is not True
            ):
                raise RuntimeError("Frozen ACP did not advertise Windows WAV input.")
            session = await connection.new_session(cwd=str(workspace), mcp_servers=[])
            response = await connection.prompt(
                session_id=session.session_id,
                prompt=[audio_block(encoded_audio, "audio/wav")],
            )
            if response.stop_reason != "end_turn":
                raise RuntimeError("Frozen ACP audio prompt did not finish its fixture turn.")
        if len(state["requests"]) != 1:
            raise RuntimeError("Frozen ACP audio did not submit exactly one fixture run.")
        request = next(iter(state["requests"].values()))
        if request.get("audio") != f"data:audio/wav;base64,{encoded_audio}":
            raise RuntimeError("Frozen ACP did not forward the WAV attachment bytes.")
        if request.get("audio_filename") != "acp-attachment.wav":
            raise RuntimeError("Frozen ACP did not send the canonical WAV filename.")
        if request.get("transcription_provider") != "windows_offline":
            raise RuntimeError("Frozen ACP did not select local Windows offline transcription.")
        saved_turns = next(iter(state["sessions"].values()))["messages"]
        if len(saved_turns) != 2 or encoded_audio in saved_turns[0]["content"]:
            raise RuntimeError("Frozen ACP did not persist only an audio reference in history.")
        if "Audio attachment (acp-attachment.wav)" not in saved_turns[0]["content"]:
            raise RuntimeError("Frozen ACP omitted its saved audio reference.")
        return {
            "passed": True,
            "audio_filename": "acp-attachment.wav",
            "audio_bytes": len(audio),
            "audio_sha256": hashlib.sha256(audio).hexdigest(),
            "audio_forwarded": True,
            "windows_offline_transcription_selected": True,
            "saved_audio_reference_only": True,
            "model_inference_requested": False,
        }
    finally:
        server.should_exit = True
        try:
            await asyncio.wait_for(server_task, timeout=5)
        except TimeoutError:
            server_task.cancel()
            await asyncio.gather(server_task, return_exceptions=True)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--engine", type=Path, required=True)
    args = parser.parse_args()
    expected_version = version("xaa-engine")
    result = subprocess.run(
        [str(args.engine.resolve()), "--cli", "acp", "--version"],
        capture_output=True,
        text=True,
        timeout=30,
        check=False,
    )
    expected_output = f"Xyst AI Agent ACP {expected_version}"
    if result.returncode != 0 or result.stdout.strip() != expected_output:
        raise RuntimeError(
            "Frozen ACP version check failed: "
            f"exit={result.returncode}; stdout={result.stdout[-300:]!r}; "
            f"stderr={result.stderr[-1000:]!r}"
        )
    with tempfile.TemporaryDirectory(prefix="xaa-frozen-acp-") as temporary_directory:
        workspace = Path(temporary_directory).resolve()
        acp_document_acceptance = asyncio.run(
            _accept_frozen_acp_document(args.engine.resolve(), workspace)
        )
        acp_audio_acceptance = asyncio.run(
            _accept_frozen_acp_audio(args.engine.resolve(), workspace)
        )
    compression = subprocess.run(
        [str(args.engine.resolve()), "--cli", "compress-trajectories", "--help"],
        capture_output=True,
        text=True,
        timeout=30,
        check=False,
    )
    required_help = (
        "Conversation JSONL or one native X.A.A. trajectory JSON export",
        "New compressed JSONL or derived JSON output path",
        "Exact loaded LM Studio model ID",
    )
    normalized_help = " ".join(compression.stdout.split())
    if compression.returncode != 0 or any(text not in normalized_help for text in required_help):
        raise RuntimeError(
            "Frozen trajectory compression CLI check failed: "
            f"exit={compression.returncode}; stdout={compression.stdout[-1000:]!r}; "
            f"stderr={compression.stderr[-1000:]!r}"
        )
    report: dict[str, Any] = {
        "passed": True,
        "engine": args.engine.name,
        "version": expected_version,
        "acp_cli_version_verified": True,
        "acp_embedded_document_stdio_verified": acp_document_acceptance,
        "acp_audio_stdio_verified": acp_audio_acceptance,
        "trajectory_compression_cli_help_verified": True,
        "model_inference_requested": False,
    }
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
