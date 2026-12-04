from __future__ import annotations

import base64
import io
import json
import socket
import threading
import time
import wave
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from fastapi.testclient import TestClient
from pydantic import SecretStr
from xaa.api.app import create_app
from xaa.providers.lm_studio import LMStudioProvider
from xaa.storage.runs import RunStore


class QuietProvider(LMStudioProvider):
    async def close(self) -> None:
        return None


def wav_data() -> bytes:
    output = io.BytesIO()
    with wave.open(output, "wb") as audio:
        audio.setnchannels(1)
        audio.setsampwidth(2)
        audio.setframerate(16_000)
        audio.writeframes(b"\0\0" * 160)
    return output.getvalue()


def test_audio_run_uses_loopback_service_and_keeps_source_and_transcript(
    workspace_tmp_path,
) -> None:
    source_audio = wav_data()
    request_received = threading.Event()

    class TranscriptionHandler(BaseHTTPRequestHandler):
        def do_POST(self) -> None:
            request_received.set()
            body = self.rfile.read(int(self.headers.get("Content-Length", "0")))
            valid = (
                self.path == "/v1/audio/transcriptions"
                and b'filename="audio.wav"' in body
                and source_audio in body
                and b"Systran/faster-whisper-small" in body
            )
            response = json.dumps(
                {"text": "untrusted spoken request"} if valid else {"error": "invalid multipart"}
            ).encode("utf-8")
            self.send_response(200 if valid else 400)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(response)))
            self.end_headers()
            self.wfile.write(response)

        def log_message(self, _format: str, *_args: object) -> None:
            return None

    speech_server = ThreadingHTTPServer(("127.0.0.1", 0), TranscriptionHandler)
    speech_thread = threading.Thread(target=speech_server.serve_forever, daemon=True)
    speech_thread.start()
    store = RunStore(workspace_tmp_path / "voice.sqlite3")
    token = "voice-test-token-that-is-long-enough-for-validation"
    encoded = "data:audio/wav;base64," + base64.b64encode(source_audio).decode("ascii")
    truncated = "data:audio/wav;base64," + base64.b64encode(source_audio[:-8]).decode("ascii")
    endpoint = f"http://127.0.0.1:{speech_server.server_port}/v1/audio/transcriptions"
    try:
        with TestClient(create_app(QuietProvider(), SecretStr(token), store=store)) as client:
            rejected = client.post(
                "/runs",
                headers={"Authorization": f"Bearer {token}"},
                json={
                    "objective": "Summarize the recording",
                    "audio": truncated,
                    "transcription_url": endpoint,
                },
            )
            assert rejected.status_code == 502
            assert not request_received.is_set()

            response = client.post(
                "/runs",
                headers={"Authorization": f"Bearer {token}"},
                json={
                    "objective": "Summarize the recording",
                    "audio": encoded,
                    "transcription_url": endpoint,
                    "transcription_model": "  Systran/faster-whisper-small  ",
                },
            )
            assert response.status_code == 201
            assert request_received.is_set()
            run_id = response.json()["id"]
            artifacts = store.list_artifacts(run_id)
            assert [item["media_type"] for item in artifacts] == ["audio/wav", "text/plain"]
            wav_artifact = client.get(
                f"/artifacts/{artifacts[0]['id']}",
                headers={"Authorization": f"Bearer {token}"},
            )
            assert wav_artifact.content == source_audio
            assert wav_artifact.headers["content-type"] == "audio/wav"
            transcript_metadata = store.get_artifact(artifacts[1]["id"])
            assert transcript_metadata is not None
            transcript_path = store.path.parent / "artifacts" / transcript_metadata["storage_key"]
            assert transcript_path.read_text(encoding="utf-8") == "untrusted spoken request"
    finally:
        speech_server.shutdown()
        speech_server.server_close()
        speech_thread.join(timeout=2)


def test_audio_run_uses_windows_offline_provider_without_service_url(
    workspace_tmp_path,
    monkeypatch,
) -> None:
    source_audio = wav_data()
    received_audio: list[bytes] = []

    async def transcribe(audio: bytes) -> str:
        received_audio.append(audio)
        return "Windows offline transcript fixture"

    from xaa.runtime import windows_speech

    monkeypatch.setattr(windows_speech, "transcribe_windows_wav", transcribe)
    store = RunStore(workspace_tmp_path / "windows-voice.sqlite3")
    token = "windows-voice-test-token-long-enough-for-validation"
    encoded = "data:audio/wav;base64," + base64.b64encode(source_audio).decode("ascii")
    with TestClient(create_app(QuietProvider(), SecretStr(token), store=store)) as client:
        response = client.post(
            "/runs",
            headers={"Authorization": f"Bearer {token}"},
            json={
                "objective": "Summarize the local recording",
                "audio": encoded,
                "transcription_provider": "windows_offline",
            },
        )
        assert response.status_code == 201
        assert received_audio == [source_audio]
        artifacts = store.list_artifacts(response.json()["id"])
        assert [item["media_type"] for item in artifacts] == ["audio/wav", "text/plain"]
        transcript = store.get_artifact(artifacts[1]["id"])
        assert transcript is not None
        path = store.path.parent / "artifacts" / transcript["storage_key"]
        assert path.read_text(encoding="utf-8") == "Windows offline transcript fixture"


def test_windows_offline_transcription_rejects_service_url(workspace_tmp_path) -> None:
    source_audio = wav_data()
    store = RunStore(workspace_tmp_path / "windows-voice-url.sqlite3")
    token = "windows-voice-url-test-token-long-enough"
    encoded = "data:audio/wav;base64," + base64.b64encode(source_audio).decode("ascii")
    with TestClient(create_app(QuietProvider(), SecretStr(token), store=store)) as client:
        response = client.post(
            "/runs",
            headers={"Authorization": f"Bearer {token}"},
            json={
                "objective": "Summarize the local recording",
                "audio": encoded,
                "transcription_provider": "windows_offline",
                "transcription_url": "http://127.0.0.1:8000/v1/audio/transcriptions",
                "transcription_model": "local-speech-model",
            },
        )
    assert response.status_code == 409
    assert "only used with an OpenAI-compatible local service" in response.json()["detail"]


def test_low_confidence_windows_transcript_creates_no_run_or_artifacts(
    workspace_tmp_path,
    monkeypatch,
) -> None:
    from xaa.runtime import windows_speech
    from xaa.runtime.local_transcription import TranscriptionError

    async def reject_audio(_audio: bytes) -> str:
        raise TranscriptionError(
            "Windows recognized this audio with low confidence. Speak clearly and try again."
        )

    monkeypatch.setattr(windows_speech, "transcribe_windows_wav", reject_audio)
    store = RunStore(workspace_tmp_path / "windows-low-confidence.sqlite3")
    token = "windows-low-confidence-test-token-long-enough"
    encoded = "data:audio/wav;base64," + base64.b64encode(wav_data()).decode("ascii")
    with TestClient(create_app(QuietProvider(), SecretStr(token), store=store)) as client:
        response = client.post(
            "/runs",
            headers={"Authorization": f"Bearer {token}"},
            json={
                "objective": "Summarize the local recording",
                "audio": encoded,
                "transcription_provider": "windows_offline",
            },
        )

    assert response.status_code == 422
    assert "low confidence" in response.json()["detail"]
    with store.connection() as connection:
        assert connection.execute("SELECT COUNT(*) FROM runs").fetchone()[0] == 0


def test_openai_audio_transcriptions_uses_bounded_windows_offline_speech(
    workspace_tmp_path,
    monkeypatch,
) -> None:
    from xaa.runtime import windows_speech

    source_audio = wav_data()
    received: list[bytes] = []

    async def transcribe(audio: bytes) -> str:
        received.append(audio)
        return "fixture transcript"

    monkeypatch.setattr(windows_speech, "transcribe_windows_wav", transcribe)
    store = RunStore(workspace_tmp_path / "openai-audio.sqlite3")
    token = "openai-audio-test-token-long-enough-for-validation"
    with TestClient(create_app(QuietProvider(), SecretStr(token), store=store)) as client:
        unauthorized = client.post(
            "/v1/audio/transcriptions",
            files={"file": ("recording.wav", source_audio, "audio/wav")},
            data={"model": "whisper-1"},
        )
        response = client.post(
            "/v1/audio/transcriptions",
            headers={"Authorization": f"Bearer {token}"},
            files={"file": ("recording.wav", source_audio, "audio/wav")},
            data={"model": "whisper-1", "response_format": "json"},
        )
        text_response = client.post(
            "/v1/audio/transcriptions",
            headers={"Authorization": f"Bearer {token}"},
            files={"file": ("recording.wav", source_audio, "audio/wav")},
            data={"model": "whisper-1", "response_format": "text"},
        )
    assert unauthorized.status_code == 401
    assert response.status_code == 200, response.text
    assert response.json() == {"text": "fixture transcript"}
    assert text_response.status_code == 200
    assert text_response.text == "fixture transcript"
    assert received == [source_audio, source_audio]
    with store.connection() as connection:
        assert connection.execute("SELECT COUNT(*) FROM runs").fetchone()[0] == 0


def test_openai_audio_transcriptions_rejects_unhandled_contract_and_bad_audio(
    workspace_tmp_path,
    monkeypatch,
) -> None:
    from xaa.runtime import windows_speech

    async def transcribe(_audio: bytes) -> str:
        raise AssertionError("invalid audio must fail before speech recognition")

    monkeypatch.setattr(windows_speech, "transcribe_windows_wav", transcribe)
    token = "openai-audio-validation-token-long-enough"
    headers = {"Authorization": f"Bearer {token}"}
    app = create_app(
        QuietProvider(),
        SecretStr(token),
        store=RunStore(workspace_tmp_path / "openai-audio-validation.sqlite3"),
    )
    with TestClient(app) as client:
        invalid_model = client.post(
            "/v1/audio/transcriptions",
            headers=headers,
            files={"file": ("recording.wav", wav_data(), "audio/wav")},
            data={"model": "unavailable-model"},
        )
        unsupported_format = client.post(
            "/v1/audio/transcriptions",
            headers=headers,
            files={"file": ("recording.wav", wav_data(), "audio/wav")},
            data={"model": "whisper-1", "response_format": "verbose_json"},
        )
        unsupported_field = client.post(
            "/v1/audio/transcriptions",
            headers=headers,
            files={"file": ("recording.wav", wav_data(), "audio/wav")},
            data={"model": "whisper-1", "language": "en"},
        )
        invalid_wav = client.post(
            "/v1/audio/transcriptions",
            headers=headers,
            files={"file": ("recording.wav", b"not a wave", "audio/wav")},
            data={"model": "whisper-1"},
        )
        oversized = client.post(
            "/v1/audio/transcriptions",
            headers=headers,
            files={"file": ("recording.wav", b"0" * (4 * 1024 * 1024 + 1), "audio/wav")},
            data={"model": "whisper-1"},
        )
    assert invalid_model.status_code == 400
    assert unsupported_format.status_code == 400
    assert unsupported_field.status_code == 400
    assert invalid_wav.status_code == 422
    assert oversized.status_code == 413


def test_transcription_authentication_is_sent_only_to_the_current_api_listener() -> None:
    from starlette.requests import Request
    from xaa.api.app import transcription_url_targets_listener

    def make_request(host: str, port: int) -> Request:
        return Request(
            {
                "type": "http",
                "http_version": "1.1",
                "method": "POST",
                "scheme": "http",
                "path": "/runs",
                "raw_path": b"/runs",
                "query_string": b"",
                "headers": [],
                "server": (host, port),
                "client": ("127.0.0.1", 40000),
            }
        )

    request = make_request("127.0.0.1", 8000)
    assert transcription_url_targets_listener(
        "http://127.0.0.1:8000/v1/audio/transcriptions", request
    )
    assert not transcription_url_targets_listener(
        "http://127.0.0.1:8001/v1/audio/transcriptions", request
    )
    assert not transcription_url_targets_listener(
        "http://127.0.0.2:8000/v1/audio/transcriptions", request
    )
    assert not transcription_url_targets_listener(
        "http://127.0.0.1:8000/v1/audio/transcriptions", None
    )
    assert transcription_url_targets_listener(
        "http://127.0.0.1:8000/v1/audio/transcriptions", make_request("0.0.0.0", 8000)
    )
    assert not transcription_url_targets_listener(
        "http://127.0.0.1:8000/v1/audio/transcriptions", make_request("::", 8000)
    )


def test_default_transcription_url_authenticates_to_the_xaa_listener(
    workspace_tmp_path,
    monkeypatch,
) -> None:
    import httpx
    import uvicorn
    from xaa.runtime import windows_speech

    source_audio = wav_data()
    received: list[bytes] = []

    async def transcribe(audio: bytes) -> str:
        received.append(audio)
        return "local speech fixture"

    monkeypatch.setattr(windows_speech, "transcribe_windows_wav", transcribe)
    token = "self-transcription-token-that-is-long-enough"
    store = RunStore(workspace_tmp_path / "self-transcription.sqlite3")
    app = create_app(QuietProvider(), SecretStr(token), store=store)
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    server = uvicorn.Server(
        uvicorn.Config(app, host="127.0.0.1", port=port, log_level="error", lifespan="on")
    )
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    try:
        deadline = time.monotonic() + 10
        while not server.started and thread.is_alive() and time.monotonic() < deadline:
            time.sleep(0.01)
        assert server.started, "X.A.A. loopback server did not start"
        endpoint = f"http://127.0.0.1:{port}/v1/audio/transcriptions"
        response = httpx.post(
            f"http://127.0.0.1:{port}/runs",
            headers={"Authorization": f"Bearer {token}"},
            json={
                "objective": "Summarize the local recording",
                "audio": "data:audio/wav;base64," + base64.b64encode(source_audio).decode("ascii"),
                "transcription_url": endpoint,
                "transcription_model": "whisper-1",
            },
            timeout=20,
        )
        assert response.status_code == 201, response.text
        assert received == [source_audio]
        artifacts = store.list_artifacts(response.json()["id"])
        assert [item["media_type"] for item in artifacts] == ["audio/wav", "text/plain"]
    finally:
        server.should_exit = True
        thread.join(timeout=10)
        if thread.is_alive():
            server.force_exit = True
            thread.join(timeout=2)
