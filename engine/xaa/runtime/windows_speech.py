"""On-device transcription through an installed Windows speech recognizer."""

from __future__ import annotations

import asyncio
import base64
import json
import math
import os
import subprocess
import wave
from array import array
from importlib import import_module, resources
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any, cast

from xaa.runtime.local_transcription import MAX_TRANSCRIPT_BYTES, TranscriptionError, validate_wav

_POWERSHELL_PROGRAM = r"""$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = [System.Text.UTF8Encoding]::new($false)
Add-Type -AssemblyName System.Speech
$audioBytes = [System.Convert]::FromBase64String([Console]::In.ReadToEnd())
$audioStream = [System.IO.MemoryStream]::new($audioBytes)
$recognizerInfo = [System.Speech.Recognition.SpeechRecognitionEngine]::InstalledRecognizers() | Select-Object -First 1
if ($null -eq $recognizerInfo) { throw 'No Windows speech recognizer is installed.' }
$recognizer = [System.Speech.Recognition.SpeechRecognitionEngine]::new($recognizerInfo)
try {
    $recognizer.LoadGrammar([System.Speech.Recognition.DictationGrammar]::new())
    $recognizer.SetInputToWaveStream($audioStream)
    $result = $recognizer.Recognize([System.TimeSpan]::FromSeconds(30))
    if ($null -eq $result -or [string]::IsNullOrWhiteSpace($result.Text)) {
        [Console]::Out.Write((@{error='no_speech_recognized'} | ConvertTo-Json -Compress))
        return
    }
    if ($result.Text.Length -gt 48000) { throw 'The recognized text exceeds the response limit.' }
    [Console]::Out.Write((@{text=$result.Text; culture=$recognizerInfo.Culture.Name; confidence=$result.Confidence} | ConvertTo-Json -Compress))
}
finally {
    $recognizer.Dispose()
    $audioStream.Dispose()
}
"""
_POWERSHELL_ENCODED = base64.b64encode(_POWERSHELL_PROGRAM.encode("utf-16le")).decode("ascii")
_MAX_RESPONSE_BYTES = 64 * 1024
_RECOGNITION_TIMEOUT_SECONDS = 40
MAX_TELEGRAM_OPUS_SECONDS = 60
MAX_API_COMPRESSED_AUDIO_SECONDS = 60
MIN_SPEECH_CONFIDENCE = 0.15


def decode_telegram_ogg_opus(audio: bytes) -> bytes:
    """Decode a bounded Telegram Ogg/Opus voice note to mono 16 kHz PCM WAV."""
    if not audio or len(audio) > 4 * 1024 * 1024:
        raise TranscriptionError("Ogg/Opus voice notes must be between 1 byte and 4 MiB.")
    if os.name != "nt":
        raise TranscriptionError("Ogg/Opus decoding is available only on Windows.")
    try:
        soundfile_ffi: Any = import_module("_soundfile").ffi

        decoder: Any = soundfile_ffi.dlopen(
            str(resources.files("_soundfile_data").joinpath("libsndfile_x64.dll"))
        )
        with TemporaryDirectory(prefix="xaa-telegram-audio-") as directory:
            source_path = Path(directory) / "voice-note.ogg"
            source_path.write_bytes(audio)
            info: Any = soundfile_ffi.new("SF_INFO *")
            source: Any = decoder.sf_wchar_open(
                soundfile_ffi.new("wchar_t[]", str(source_path)), 0x10, info
            )
            if source == soundfile_ffi.NULL:
                raise TranscriptionError("Audio is not a valid Ogg/Opus recording.")
            try:
                frames = int(info.frames)
                channels = int(info.channels)
                audio_format = int(info.format)
                if (
                    audio_format & 0x0FFF0000 != 0x00200000
                    or audio_format & 0x0000FFFF != 0x0064
                    or info.samplerate != 48_000
                    or channels not in {1, 2}
                    or frames < 1
                    or frames > 48_000 * MAX_TELEGRAM_OPUS_SECONDS
                ):
                    raise TranscriptionError(
                        "Ogg/Opus audio must be mono or stereo and no longer than 60 seconds."
                    )
                samples: Any = soundfile_ffi.new("short[]", frames * channels)
                if decoder.sf_readf_short(source, samples, frames) != frames:
                    raise TranscriptionError("Ogg/Opus audio is truncated or malformed.")
                interleaved = memoryview(soundfile_ffi.buffer(samples, frames * channels * 2)).cast(
                    "h"
                )
                resampled = array("h")
                for frame_start in range(0, frames, 3):
                    group_count = min(3, frames - frame_start)
                    total = 0
                    for frame in range(frame_start, frame_start + group_count):
                        offset = frame * channels
                        total += sum(interleaved[offset : offset + channels]) // channels
                    value = total // group_count if total >= 0 else -((-total) // group_count)
                    resampled.append(value)
            finally:
                decoder.sf_close(source)
        output = BytesIO()
        with wave.open(output, "wb") as wav:
            wav.setnchannels(1)
            wav.setsampwidth(2)
            wav.setframerate(16_000)
            wav.writeframes(resampled.tobytes())
        decoded = output.getvalue()
        validate_wav(decoded)
        return decoded
    except TranscriptionError:
        raise
    except (
        ImportError,
        AttributeError,
        RuntimeError,
        OSError,
        ValueError,
        TypeError,
        wave.Error,
        EOFError,
    ):
        raise TranscriptionError("Audio is not a valid Ogg/Opus recording.") from None


async def transcribe_windows_ogg_opus(audio: bytes) -> str:
    """Decode Ogg/Opus locally and pass PCM WAV to Windows SAPI."""
    return await transcribe_windows_wav(decode_telegram_ogg_opus(audio))


async def transcribe_windows_mp3(audio: bytes) -> str:
    """Decode a bounded MP3 locally and pass PCM WAV to Windows SAPI."""
    return await transcribe_windows_wav(decode_openai_audio_to_wav(audio, encoding="mp3"))


def decode_openai_audio_to_wav(audio: bytes, *, encoding: str) -> bytes:
    """Decode bounded MP3 or FLAC input to mono 16 kHz PCM WAV."""
    formats = {
        "mp3": (0x00230000, {0x0082}),
        "flac": (0x00170000, {0x0001, 0x0002, 0x0003}),
    }
    expected = formats.get(encoding)
    if expected is None:
        raise TranscriptionError("Audio format is not supported.")
    if not audio or len(audio) > 4 * 1024 * 1024:
        raise TranscriptionError("Audio files must be between 1 byte and 4 MiB.")
    if os.name != "nt":
        raise TranscriptionError("Compressed audio decoding is available only on Windows.")
    format_name = encoding.upper()
    try:
        soundfile_ffi: Any = import_module("_soundfile").ffi
        decoder: Any = soundfile_ffi.dlopen(
            str(resources.files("_soundfile_data").joinpath("libsndfile_x64.dll"))
        )
        with TemporaryDirectory(prefix="xaa-api-audio-") as directory:
            source_path = Path(directory) / f"audio.{encoding}"
            source_path.write_bytes(audio)
            info: Any = soundfile_ffi.new("SF_INFO *")
            source: Any = decoder.sf_wchar_open(
                soundfile_ffi.new("wchar_t[]", str(source_path)), 0x10, info
            )
            if source == soundfile_ffi.NULL:
                raise TranscriptionError(f"Audio is not a valid {format_name} recording.")
            try:
                frames = int(info.frames)
                channels = int(info.channels)
                audio_format = int(info.format)
                sample_rate = int(info.samplerate)
                if (
                    audio_format & 0x0FFF0000 != expected[0]
                    or audio_format & 0x0000FFFF not in expected[1]
                    or sample_rate not in range(8_000, 96_001)
                    or channels not in {1, 2}
                    or frames < 1
                    or frames > sample_rate * MAX_API_COMPRESSED_AUDIO_SECONDS
                ):
                    raise TranscriptionError(
                        f"{format_name} audio must be mono or stereo, 8–96 kHz, and no longer than 60 seconds."
                    )
                samples: Any = soundfile_ffi.new("short[]", frames * channels)
                if decoder.sf_readf_short(source, samples, frames) != frames:
                    raise TranscriptionError(f"{format_name} audio is truncated or malformed.")
                interleaved = memoryview(soundfile_ffi.buffer(samples, frames * channels * 2)).cast(
                    "h"
                )
                output_frames = frames * 16_000 // sample_rate
                resampled = array("h")
                for output_frame in range(output_frames):
                    frame_start = output_frame * sample_rate // 16_000
                    frame_stop = (output_frame + 1) * sample_rate // 16_000
                    if frame_stop <= frame_start:
                        frame_stop = frame_start + 1
                    total = 0
                    sample_count = 0
                    for frame in range(frame_start, min(frame_stop, frames)):
                        offset = frame * channels
                        frame_total = sum(interleaved[offset : offset + channels])
                        total += frame_total // channels
                        sample_count += 1
                    value = total // sample_count
                    resampled.append(value)
            finally:
                decoder.sf_close(source)
        output = BytesIO()
        with wave.open(output, "wb") as wav:
            wav.setnchannels(1)
            wav.setsampwidth(2)
            wav.setframerate(16_000)
            wav.writeframes(resampled.tobytes())
        decoded = output.getvalue()
        validate_wav(decoded)
        return decoded
    except TranscriptionError:
        raise
    except (
        ImportError,
        AttributeError,
        RuntimeError,
        OSError,
        ValueError,
        TypeError,
        wave.Error,
        EOFError,
    ):
        raise TranscriptionError(f"Audio is not a valid {format_name} recording.") from None


async def transcribe_windows_wav(audio: bytes) -> str:
    """Transcribe PCM WAV locally using the first installed Windows recognizer."""
    validate_wav(audio)
    if os.name != "nt":
        raise TranscriptionError("Windows offline speech recognition is available only on Windows.")
    system_root = os.environ.get("SystemRoot", r"C:\Windows")
    powershell = Path(system_root) / "System32" / "WindowsPowerShell" / "v1.0" / "powershell.exe"
    if not powershell.is_file():
        raise TranscriptionError(
            "Windows PowerShell is unavailable. Select a compatible local speech service instead."
        )

    child_environment = {
        key: value
        for key, value in os.environ.items()
        if key.upper()
        in {
            "SYSTEMROOT",
            "WINDIR",
            "TEMP",
            "TMP",
            "USERPROFILE",
            "HOMEDRIVE",
            "HOMEPATH",
            "USERNAME",
            "USERDOMAIN",
        }
    }
    child_environment["PATH"] = str(powershell.parent)
    creationflags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    try:
        process = await asyncio.create_subprocess_exec(
            str(powershell),
            "-NoLogo",
            "-NoProfile",
            "-NonInteractive",
            "-EncodedCommand",
            _POWERSHELL_ENCODED,
            stdin=asyncio.subprocess.PIPE,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
            env=child_environment,
            creationflags=creationflags,
        )
    except OSError:
        raise TranscriptionError(
            "Could not start Windows offline speech recognition. Select a compatible local speech service instead."
        ) from None

    try:
        stdout, _stderr = await asyncio.wait_for(
            process.communicate(base64.b64encode(audio)),
            timeout=_RECOGNITION_TIMEOUT_SECONDS,
        )
    except TimeoutError:
        try:
            process.kill()
        except ProcessLookupError:
            pass
        await process.wait()
        raise TranscriptionError(
            "Windows offline speech recognition timed out. Try a shorter recording."
        ) from None
    except asyncio.CancelledError:
        try:
            process.kill()
        except ProcessLookupError:
            pass
        await process.wait()
        raise

    if process.returncode != 0 or len(stdout) > _MAX_RESPONSE_BYTES:
        raise TranscriptionError(
            "Windows could not transcribe this audio. Check that a compatible offline speech language is installed, or select a local speech service."
        )
    try:
        result = json.loads(stdout.decode("utf-8"))
    except (json.JSONDecodeError, UnicodeDecodeError):
        raise TranscriptionError(
            "Windows speech recognition returned an invalid response."
        ) from None
    if not isinstance(result, dict):
        raise TranscriptionError("Windows speech recognition returned no usable transcript.")
    result = cast(dict[str, object], result)
    if result.get("error") == "no_speech_recognized":
        raise TranscriptionError(
            "Windows did not detect speech in this recording. Check the microphone input and try again."
        )
    text = result.get("text")
    if not isinstance(text, str) or not text.strip() or len(text) > MAX_TRANSCRIPT_BYTES:
        raise TranscriptionError("Windows speech recognition returned no usable transcript.")
    confidence = result.get("confidence")
    if (
        isinstance(confidence, bool)
        or not isinstance(confidence, (float, int))
        or not math.isfinite(confidence)
        or not 0 <= confidence <= 1
    ):
        raise TranscriptionError("Windows speech recognition returned an invalid confidence score.")
    if confidence < MIN_SPEECH_CONFIDENCE:
        raise TranscriptionError(
            "Windows recognized this audio with low confidence. Speak clearly and try again, or select a local speech service."
        )
    return text.strip()
