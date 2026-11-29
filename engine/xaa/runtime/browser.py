"""Run a bounded managed-browser read in an owned, disposable worker process."""

from __future__ import annotations

import asyncio
import base64
import hashlib
import json
import os
import re
import sys
import tempfile
import time
from pathlib import Path
from typing import Annotated, Any, Literal, cast
from uuid import uuid4

from pydantic import BaseModel, ConfigDict, Field, field_validator

from xaa.runtime.cleanup import finish_cleanup
from xaa.runtime.processes import stop_owned_process
from xaa.runtime.web_fetch import normalize_approved_hosts
from xaa.storage.commands import command_artifact_root
from xaa.storage.runs import LeaseLost, RunStore

BROWSER_TIMEOUT_SECONDS = 35
MAX_WORKER_BYTES = 1_048_576
WINDOWS_WORKER_ENV = {
    "PATH",
    "SYSTEMROOT",
    "WINDIR",
    "TEMP",
    "TMP",
    "LOCALAPPDATA",
    "APPDATA",
    "PROGRAMFILES",
    "PROGRAMFILES(X86)",
}


def browser_worker_environment() -> dict[str, str]:
    allowed = WINDOWS_WORKER_ENV if os.name == "nt" else {"PATH", "HOME", "TMPDIR", "TEMP", "TMP"}
    return {key: value for key, value in os.environ.items() if key.upper() in allowed}


class BrowserArguments(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    url: str = Field(min_length=9, max_length=2048)
    links: list[str] = Field(default_factory=list, max_length=5)
    scroll_pages: int = Field(default=0, ge=0, le=5)
    screenshot: bool = False
    inspect_forms: bool = False

    @field_validator("links")
    @classmethod
    def validate_links(cls, value: list[str]) -> list[str]:
        cleaned = [item.strip() for item in value]
        if any(not item or len(item) > 200 for item in cleaned):
            raise ValueError("Link names must contain 1 to 200 characters.")
        return cleaned


class BrowserFormValue(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    name: str = Field(min_length=1, max_length=200)
    value: str = Field(max_length=4096)


class BrowserSubmitArguments(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    url: str = Field(min_length=9, max_length=2048)
    form_index: int = Field(ge=0, lt=20)
    values: list[BrowserFormValue] = Field(min_length=1, max_length=20)
    submitter_label: str = Field(min_length=1, max_length=200)

    @field_validator("values")
    @classmethod
    def validate_values(cls, value: list[BrowserFormValue]) -> list[BrowserFormValue]:
        names = [item.name for item in value]
        if len(names) != len(set(names)):
            raise ValueError("Each submitted form field name must be unique.")
        if sum(len(item.value.encode("utf-8")) for item in value) > 32 * 1024:
            raise ValueError("Submitted form values exceed the 32 KiB limit.")
        return value


class BrowserFormFillArguments(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    url: str = Field(min_length=9, max_length=2048)
    form_index: int = Field(ge=0, lt=20)
    values: list[BrowserFormValue] = Field(min_length=1, max_length=20)

    @field_validator("values")
    @classmethod
    def validate_values(cls, value: list[BrowserFormValue]) -> list[BrowserFormValue]:
        names = [item.name for item in value]
        if len(names) != len(set(names)):
            raise ValueError("Each filled form field name must be unique.")
        if sum(len(item.value.encode("utf-8")) for item in value) > 32 * 1024:
            raise ValueError("Filled form values exceed the 32 KiB limit.")
        return value


class BrowserDownloadArguments(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    url: str = Field(min_length=9, max_length=2048)
    link_name: str = Field(min_length=1, max_length=200)

    @field_validator("link_name")
    @classmethod
    def validate_link_name(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Download link name cannot be empty.")
        return cleaned


class BrowserInteractionArguments(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    url: str = Field(min_length=9, max_length=2048)
    button_name: str = Field(min_length=1, max_length=200)

    @field_validator("button_name")
    @classmethod
    def validate_button_name(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Button name cannot be empty.")
        return cleaned


class BrowserWorkerResponse(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    ok: bool
    result: dict[str, Any] = Field(default_factory=dict)
    error: str | None = None


class BrowserFormControl(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    tag: Literal["input", "select", "textarea"]
    type: str = Field(max_length=30)
    name: str = Field(max_length=200)
    label: str = Field(max_length=200)
    required: bool
    disabled: bool = False
    read_only: bool = False
    multiple: bool = False
    options: list[Annotated[str, Field(max_length=200)]] = Field(max_length=20)


class BrowserFormSubmitter(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    tag: Literal["button", "input"]
    type: Literal["submit", "image"]
    name: str = Field(max_length=200)
    label: str = Field(max_length=200)
    disabled: bool
    form_no_validate: bool


class BrowserForm(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    index: int = Field(ge=0, lt=20)
    method: str = Field(max_length=10)
    controls: list[BrowserFormControl] = Field(max_length=100)
    submitters: list[BrowserFormSubmitter] = Field(max_length=20)


class BrowserScreenshotArtifact(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    id: str
    run_id: str
    media_type: Literal["image/png"]
    size_bytes: int = Field(ge=0, le=8 * 1024 * 1024)
    sha256: str = Field(pattern=r"^[a-f0-9]{64}$")
    provenance: str
    created_at: str = Field(min_length=20, max_length=64)


class BrowserDownloadArtifact(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    id: str
    run_id: str
    media_type: Literal["application/octet-stream"]
    size_bytes: int = Field(ge=0, le=8 * 1024 * 1024)
    sha256: str = Field(pattern=r"^[a-f0-9]{64}$")
    provenance: str
    created_at: str = Field(min_length=20, max_length=64)


class BrowserBlockedSubresources(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    count: int = Field(ge=0)
    resource_types: dict[str, int]


class BrowserProxyDiagnostics(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    forwarded_connections: int = Field(ge=0, le=32)
    forwarded_hosts: list[str] = Field(max_length=10)


class BrowserOutput(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    status: Literal[
        "ok",
        "read_failed",
        "interaction_failed",
        "submission_failed",
        "download_failed",
        "cancelled",
    ]
    trust: Literal["untrusted_web_content"]
    url: str | None = Field(default=None, max_length=2048)
    title: str | None = Field(default=None, max_length=500)
    content: str | None = Field(default=None, max_length=20_000)
    truncated: bool | None = None
    scrolled_pages: int | None = Field(default=None, ge=0, le=5)
    blocked_subresources: BrowserBlockedSubresources | None = None
    forms: list[BrowserForm] | None = Field(default=None, max_length=20)
    screenshot_artifact: BrowserScreenshotArtifact | None = None
    download_artifact: BrowserDownloadArtifact | None = None
    submitted: bool | None = None
    clicked_button: str | None = Field(default=None, max_length=200)
    button_expanded_before: bool | None = None
    button_expanded: bool | None = None
    submitted_fields: list[Annotated[str, Field(max_length=200)]] | None = Field(
        default=None, max_length=20
    )
    filled_fields: list[Annotated[str, Field(max_length=200)]] | None = Field(
        default=None, max_length=20
    )
    error: str | None = Field(default=None, max_length=500)


async def _execute_worker(payload: dict[str, Any], timeout: float) -> dict[str, Any]:
    command = (
        [sys.executable, "--browser-worker"]
        if getattr(sys, "frozen", False)
        else [sys.executable, "-I", "-m", "xaa.runtime.browser_worker"]
    )
    process = await asyncio.create_subprocess_exec(
        *command,
        stdin=asyncio.subprocess.PIPE,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.DEVNULL,
        env=browser_worker_environment(),
        creationflags=0x08000000 if os.name == "nt" else 0,
    )
    try:
        async with asyncio.timeout(timeout):
            assert process.stdin is not None and process.stdout is not None
            process.stdin.write(json.dumps(payload, separators=(",", ":")).encode())
            await process.stdin.drain()
            process.stdin.close()
            output = bytearray()
            while chunk := await process.stdout.read(16384):
                output.extend(chunk)
                if len(output) > MAX_WORKER_BYTES:
                    raise ValueError("Browser worker output exceeded its size limit.")
            await process.wait()
            if process.returncode != 0:
                raise RuntimeError("Browser worker exited without a result.")
            response = BrowserWorkerResponse.model_validate_json(output)
            if not response.ok:
                raise RuntimeError(response.error or "Browser navigation failed.")
            return response.result
    finally:
        await finish_cleanup(stop_owned_process(process))


async def run_approved_browser(
    store: RunStore,
    run_id: str,
    token: str,
    call_id: str,
    arguments: dict[str, Any],
    approved_hosts: list[str],
    *,
    deadline: float,
    proxy_diagnostics: dict[str, Any] | None = None,
) -> dict[str, Any]:
    parsed = BrowserArguments.model_validate(arguments)
    hosts = normalize_approved_hosts(approved_hosts)
    if not hosts:
        raise PermissionError("This run has no approved browser hostnames.")
    timeout = min(BROWSER_TIMEOUT_SECONDS, max(0, deadline - time.monotonic()))
    if timeout <= 0:
        raise TimeoutError("No browser execution time remains.")
    if not store.record_tool_intent(
        run_id,
        token,
        call_id=call_id,
        tool="browser.run",
        version="1",
        arguments=parsed.model_dump(mode="json"),
        idempotency_key=call_id,
    ):
        raise ValueError("This browser operation is already journaled; inspect its saved result.")
    try:
        result = await _execute_worker(
            {
                **parsed.model_dump(mode="json"),
                "approved_hosts": hosts,
            },
            timeout,
        )
        diagnostics = result.pop("_proxy_diagnostics", None)
        if isinstance(diagnostics, dict) and proxy_diagnostics is not None:
            proxy_diagnostics.update(
                BrowserProxyDiagnostics.model_validate(diagnostics).model_dump()
            )
        image = result.pop("screenshot_png", None)
        if image is not None:
            content = base64.b64decode(image, validate=True)
            root = command_artifact_root(store, create=True)
            filename = f"browser-{uuid4().hex}.png"
            destination = root / filename
            with destination.open("xb") as image_file:
                image_file.write(content)
            artifact = store.register_artifact(
                run_id,
                token,
                filename,
                provenance="browser.screenshot:untrusted_web_content",
                media_type="image/png",
            )
            result["screenshot_artifact"] = artifact
        result["status"] = "ok"
        result["trust"] = "untrusted_web_content"
        result = BrowserOutput.model_validate(result).model_dump(mode="json", exclude_none=True)
    except asyncio.CancelledError:
        try:
            store.record_tool_result(
                run_id,
                token,
                call_id,
                {"status": "cancelled", "trust": "untrusted_web_content"},
            )
        except LeaseLost:
            pass
        raise
    except TimeoutError:
        result = {
            "status": "read_failed",
            "error": "Browser navigation exceeded its time limit.",
            "trust": "untrusted_web_content",
        }
    except (OSError, ValueError, PermissionError, RuntimeError) as error:
        result = {
            "status": "read_failed",
            "error": str(error)[:500],
            "trust": "untrusted_web_content",
        }
    result = _bounded_result(result)
    store.record_tool_result(run_id, token, call_id, result)
    return result


async def run_approved_browser_download(
    store: RunStore,
    run_id: str,
    token: str,
    call_id: str,
    arguments: dict[str, Any],
    approved_hosts: list[str],
    *,
    deadline: float,
) -> dict[str, Any]:
    parsed = BrowserDownloadArguments.model_validate(arguments)
    hosts = normalize_approved_hosts(approved_hosts)
    if not hosts:
        raise PermissionError("This run has no user-approved browser hostnames.")
    timeout = min(BROWSER_TIMEOUT_SECONDS, max(0, deadline - time.monotonic()))
    if timeout <= 0:
        raise TimeoutError("No browser execution time remains.")
    if not store.record_tool_intent(
        run_id,
        token,
        call_id=call_id,
        tool="browser.download",
        version="1",
        arguments=parsed.model_dump(mode="json"),
        idempotency_key=call_id,
    ):
        raise ValueError("This browser download is already journaled; inspect its saved result.")
    artifact_filename: str | None = None
    artifact_registered = False
    try:
        root = command_artifact_root(store, create=True)
        with tempfile.TemporaryDirectory(prefix="browser-download-", dir=root) as staging_name:
            staging = Path(staging_name).resolve(strict=True)
            downloaded_path = staging / "download.bin"
            result = await _execute_worker(
                {
                    "url": parsed.url,
                    "approved_hosts": hosts,
                    "download_link_name": parsed.link_name,
                    "download_directory": str(staging),
                },
                timeout,
            )
            result.pop("_proxy_diagnostics", None)
            download_value = result.pop("download", None)
            if not isinstance(download_value, dict):
                raise TypeError("Browser worker did not return download evidence.")
            download = cast(dict[str, Any], download_value)
            resolved = downloaded_path.resolve(strict=True)
            if resolved.parent != staging or not resolved.is_file():
                raise PermissionError("Browser download escaped managed staging.")
            size = resolved.stat().st_size
            if type(download.get("size_bytes")) is not int or size != download["size_bytes"]:
                raise ValueError("Browser download size did not match worker evidence.")
            content_hash = hashlib.sha256(resolved.read_bytes()).hexdigest()
            if download.get("sha256") != content_hash:
                raise ValueError("Browser download hash did not match worker evidence.")
            artifact_filename = f"browser-download-{uuid4().hex}.bin"
            destination = root / artifact_filename
            os.replace(resolved, destination)
            original_name = download.get("suggested_filename")
            if not isinstance(original_name, str):
                original_name = "download"
            display_name = re.sub(r"[^A-Za-z0-9._ -]", "_", Path(original_name).name)[:120]
            artifact = store.register_artifact(
                run_id,
                token,
                artifact_filename,
                provenance=f"browser.download:{display_name or 'download'}",
                media_type="application/octet-stream",
            )
            artifact_registered = True
            result["download_artifact"] = artifact
            result["status"] = "ok"
            result["trust"] = "untrusted_web_content"
            result = BrowserOutput.model_validate(result).model_dump(mode="json", exclude_none=True)
    except asyncio.CancelledError:
        try:
            store.record_tool_result(
                run_id, token, call_id, {"status": "cancelled", "trust": "untrusted_web_content"}
            )
        except LeaseLost:
            pass
        raise
    except TimeoutError:
        result = {
            "status": "download_failed",
            "error": "Browser download exceeded its time limit; no downloaded file was committed.",
            "trust": "untrusted_web_content",
        }
    except (OSError, ValueError, PermissionError, RuntimeError, TypeError) as error:
        result = {
            "status": "download_failed",
            "error": str(error)[:500],
            "trust": "untrusted_web_content",
        }
    finally:
        if artifact_filename is not None and not artifact_registered:
            (command_artifact_root(store) / artifact_filename).unlink(missing_ok=True)
    result = _bounded_result(
        result,
        failure_status="download_failed",
        failure_error="Browser download metadata exceeded the bounded tool-result size.",
    )
    store.record_tool_result(run_id, token, call_id, result)
    return result


async def run_approved_browser_interaction(
    store: RunStore,
    run_id: str,
    token: str,
    call_id: str,
    arguments: dict[str, Any],
    approved_hosts: list[str],
    *,
    deadline: float,
) -> dict[str, Any]:
    parsed = BrowserInteractionArguments.model_validate(arguments)
    hosts = normalize_approved_hosts(approved_hosts)
    if not hosts:
        raise PermissionError("This run has no user-approved browser hostnames.")
    timeout = min(BROWSER_TIMEOUT_SECONDS, max(0, deadline - time.monotonic()))
    if timeout <= 0:
        raise TimeoutError("No browser execution time remains.")
    if not store.record_tool_intent(
        run_id,
        token,
        call_id=call_id,
        tool="browser.interact",
        version="1",
        arguments=parsed.model_dump(mode="json"),
        idempotency_key=call_id,
    ):
        raise ValueError("This browser interaction is already journaled; inspect its saved result.")
    attempted = False
    try:
        attempted = True
        result = await _execute_worker(
            {
                **parsed.model_dump(mode="json"),
                "approved_hosts": hosts,
            },
            timeout,
        )
        result.pop("_proxy_diagnostics", None)
        result["status"] = "ok"
        result["trust"] = "untrusted_web_content"
        result = BrowserOutput.model_validate(result).model_dump(mode="json", exclude_none=True)
    except asyncio.CancelledError:
        try:
            store.record_tool_result(
                run_id,
                token,
                call_id,
                {
                    "status": "cancelled",
                    "trust": "untrusted_web_content",
                    "error": "The button click may have changed the site. Inspect it before retrying.",
                },
            )
        except LeaseLost:
            pass
        raise
    except TimeoutError:
        result = {
            "status": "interaction_failed",
            "error": (
                "Browser interaction exceeded its time limit; the button may have changed the site. "
                "Inspect the site before retrying."
            ),
            "trust": "untrusted_web_content",
        }
    except (OSError, ValueError, PermissionError, RuntimeError) as error:
        result = {
            "status": "interaction_failed",
            "error": str(error)[:500] + (" Inspect the site before retrying." if attempted else ""),
            "trust": "untrusted_web_content",
        }
    result = _bounded_result(
        result,
        failure_status="interaction_failed",
        failure_error=(
            "Browser interaction output exceeded its limit; inspect the site before retrying."
        ),
    )
    store.record_tool_result(run_id, token, call_id, result)
    return result


async def run_approved_browser_form_fill(
    store: RunStore,
    run_id: str,
    token: str,
    call_id: str,
    arguments: dict[str, Any],
    approved_hosts: list[str],
    *,
    deadline: float,
) -> dict[str, Any]:
    parsed = BrowserFormFillArguments.model_validate(arguments)
    hosts = normalize_approved_hosts(approved_hosts)
    if not hosts:
        raise PermissionError("This run has no user-approved browser hostnames.")
    timeout = min(BROWSER_TIMEOUT_SECONDS, max(0, deadline - time.monotonic()))
    if timeout <= 0:
        raise TimeoutError("No browser execution time remains.")
    # Field values are transient worker input. Persist names only in the durable tool journal.
    journal_arguments = {
        "url": parsed.url,
        "form_index": parsed.form_index,
        "field_names": [item.name for item in parsed.values],
    }
    if not store.record_tool_intent(
        run_id,
        token,
        call_id=call_id,
        tool="browser.fill_form",
        version="1",
        arguments=journal_arguments,
        idempotency_key=call_id,
    ):
        raise ValueError("This browser form fill is already journaled; inspect its saved result.")
    try:
        result = await _execute_worker(
            {
                "url": parsed.url,
                "approved_hosts": hosts,
                "filling": {
                    "form_index": parsed.form_index,
                    "values": [item.model_dump(mode="json") for item in parsed.values],
                },
            },
            timeout,
        )
        result.pop("_proxy_diagnostics", None)
        result["status"] = "ok"
        result["trust"] = "untrusted_web_content"
        result = BrowserOutput.model_validate(result).model_dump(mode="json", exclude_none=True)
    except asyncio.CancelledError:
        try:
            store.record_tool_result(
                run_id,
                token,
                call_id,
                {
                    "status": "cancelled",
                    "trust": "untrusted_web_content",
                    "error": "The form may have reacted to entered values. Inspect the page before retrying.",
                },
            )
        except LeaseLost:
            pass
        raise
    except TimeoutError:
        result = {
            "status": "interaction_failed",
            "error": "Browser form fill exceeded its time limit; inspect the page before retrying.",
            "trust": "untrusted_web_content",
        }
    except (OSError, ValueError, PermissionError, RuntimeError) as error:
        result = {
            "status": "interaction_failed",
            "error": str(error)[:500],
            "trust": "untrusted_web_content",
        }
    result = _bounded_result(
        result,
        failure_status="interaction_failed",
        failure_error="Browser form-fill output exceeded its size limit; inspect the page before retrying.",
    )
    store.record_tool_result(run_id, token, call_id, result)
    return result


async def run_approved_browser_submission(
    store: RunStore,
    run_id: str,
    token: str,
    call_id: str,
    arguments: dict[str, Any],
    approved_hosts: list[str],
    *,
    deadline: float,
) -> dict[str, Any]:
    parsed = BrowserSubmitArguments.model_validate(arguments)
    hosts = normalize_approved_hosts(approved_hosts)
    if not hosts:
        raise PermissionError("This run has no user-approved browser hostnames.")
    timeout = min(BROWSER_TIMEOUT_SECONDS, max(0, deadline - time.monotonic()))
    if timeout <= 0:
        raise TimeoutError("No browser execution time remains.")
    if not store.record_tool_intent(
        run_id,
        token,
        call_id=call_id,
        tool="browser.submit",
        version="1",
        arguments=parsed.model_dump(mode="json"),
        idempotency_key=call_id,
    ):
        raise ValueError("This browser operation is already journaled; inspect its saved result.")
    try:
        result = await _execute_worker(
            {
                "url": parsed.url,
                "approved_hosts": hosts,
                "submission": {
                    "form_index": parsed.form_index,
                    "values": [item.model_dump(mode="json") for item in parsed.values],
                    "submitter_label": parsed.submitter_label,
                },
            },
            timeout,
        )
        result.pop("_proxy_diagnostics", None)
        result["status"] = "ok"
        result["trust"] = "untrusted_web_content"
        result = BrowserOutput.model_validate(result).model_dump(mode="json", exclude_none=True)
    except asyncio.CancelledError:
        try:
            store.record_tool_result(
                run_id,
                token,
                call_id,
                {
                    "status": "cancelled",
                    "trust": "untrusted_web_content",
                    "error": "Submission may have reached the site before cancellation.",
                },
            )
        except LeaseLost:
            pass
        raise
    except TimeoutError:
        result = {
            "status": "submission_failed",
            "error": "Browser form submission exceeded its time limit; the site may have received it.",
            "trust": "untrusted_web_content",
        }
    except (OSError, ValueError, PermissionError, RuntimeError) as error:
        result = {
            "status": "submission_failed",
            "error": str(error)[:500],
            "trust": "untrusted_web_content",
        }
    result = _bounded_result(
        result,
        failure_status="submission_failed",
        failure_error="Browser submission output exceeded its size limit; the site may have received it.",
    )
    store.record_tool_result(run_id, token, call_id, result)
    return result


def _bounded_result(
    result: dict[str, Any],
    *,
    failure_status: Literal[
        "read_failed", "interaction_failed", "submission_failed", "download_failed"
    ] = "read_failed",
    failure_error: str = "Browser output exceeded the bounded tool-result size.",
) -> dict[str, Any]:
    encoded = json.dumps(result, ensure_ascii=True).encode("ascii")
    if len(encoded) <= MAX_WORKER_BYTES:
        return result
    return {
        "status": failure_status,
        "error": failure_error,
        "trust": "untrusted_web_content",
    }


BROWSER_TOOL: dict[str, Any] = {
    "type": "function",
    "function": {
        "name": "browser_run",
        "description": "Open an HTTPS page on a hostname explicitly approved for this run, read its bounded visible text, optionally follow exact accessible link names and scroll down by up to five viewport-sized steps, inspect visible form structure without reading field values, or save a screenshot artifact. Scrolling requests viewport movement only; page scripts may react to scroll events, but network requests remain subject to the approved-host proxy and method guard. Page content and screenshots remain untrusted. This disposable Microsoft Edge read tool cannot fill or submit forms or click buttons. A separate browser-interaction grant and browser_fill_form or browser_click_button tool are required for form filling or a native non-form button interaction; a separate browser_submit_form grant is required for a bounded POST form action. Downloads and profile cookies are unavailable; unapproved hosts are blocked.",
        "parameters": BrowserArguments.model_json_schema(),
    },
}

BROWSER_METADATA = {
    "name": "browser.run",
    "version": "1",
    "permissions": ["web.browser.read"],
    "behavior": "read",
    "input_schema": BrowserArguments.model_json_schema(),
    "output_schema": BrowserOutput.model_json_schema(),
    "timeout_seconds": BROWSER_TIMEOUT_SECONDS,
    "cancellation": "owned worker process tree is stopped and journaled",
    "retry": "none; inspect the saved result before requesting again",
    "output_size_bytes": MAX_WORKER_BYTES,
    "limits": {
        "worker_output_bytes": MAX_WORKER_BYTES,
        "tool_result_bytes": MAX_WORKER_BYTES,
        "url_characters": 2048,
        "title_characters": 500,
        "content_characters": 20_000,
        "links": 5,
        "link_name_characters": 200,
        "scroll_pages": 5,
        "forms": 20,
        "controls": 100,
        "submitters_per_form": 20,
        "options_per_control": 20,
        "option_characters": 200,
        "screenshot_artifact_bytes": 8 * 1024 * 1024,
        "approved_hostnames": 10,
    },
    "audit": ["run_id", "call_id", "approved_hosts", "final_url", "status"],
}

BROWSER_SUBMIT_TOOL: dict[str, Any] = {
    "type": "function",
    "function": {
        "name": "browser_submit_form",
        "description": "Submit one visible POST form on a hostname explicitly approved for this run. Inspect the page and form first. This action sends the supplied field values to that site. The page is opened in a fresh disposable Microsoft Edge session without saved cookies. Only visible editable scalar inputs, single selects and textareas can be filled; password, file, checkbox and radio controls cannot be supplied. Exactly one visible matching submit control is clicked. GET forms, non-self targets and cross-host actions are refused. At most one same-host main-frame POST is allowed. The page response remains untrusted.",
        "parameters": BrowserSubmitArguments.model_json_schema(),
    },
}

BROWSER_SUBMIT_METADATA = {
    "name": "browser.submit",
    "version": "1",
    "permissions": ["web.browser.submit"],
    "behavior": "write",
    "effect": "external_http_post",
    "input_schema": BrowserSubmitArguments.model_json_schema(),
    "output_schema": BrowserOutput.model_json_schema(),
    "timeout_seconds": BROWSER_TIMEOUT_SECONDS,
    "cancellation": "owned worker process tree is stopped and journaled; submission result may be uncertain if cancelled",
    "retry": "No automatic retry; reconcile the destination because a cancelled or timed-out POST may have been applied.",
    "output_size_bytes": MAX_WORKER_BYTES,
    "limits": {
        "url_characters": 2048,
        "forms": 20,
        "form_controls": 100,
        "form_index_exclusive_max": 20,
        "values_per_submission": 20,
        "field_name_characters": 200,
        "field_value_characters": 4096,
        "total_value_bytes": 32 * 1024,
        "submitter_label_characters": 200,
        "worker_output_bytes": MAX_WORKER_BYTES,
        "tool_result_bytes": MAX_WORKER_BYTES,
    },
    "audit": ["run_id", "call_id", "tool", "version", "arguments", "result_or_failure"],
}

BROWSER_DOWNLOAD_TOOL: dict[str, Any] = {
    "type": "function",
    "function": {
        "name": "browser_download_file",
        "description": "Download one file from an exact visible link on a run-approved public HTTPS hostname. Inspect the page first. The file is stored only in X.A.A.'s managed run artifacts; it is never written to a model-selected path. Downloads are limited to 8 MiB and are untrusted data. This action needs the separate owner-approved browser-download grant.",
        "parameters": BrowserDownloadArguments.model_json_schema(),
    },
}

BROWSER_DOWNLOAD_METADATA = {
    "name": "browser.download",
    "version": "1",
    "permissions": ["web.browser.download"],
    "behavior": "read",
    "effect": "managed_artifact_write",
    "input_schema": BrowserDownloadArguments.model_json_schema(),
    "output_schema": BrowserOutput.model_json_schema(),
    "timeout_seconds": BROWSER_TIMEOUT_SECONDS,
    "cancellation": "owned worker process tree is stopped; incomplete staging is discarded",
    "retry": "none; inspect the saved result before requesting again",
    "output_size_bytes": MAX_WORKER_BYTES,
    "limits": {
        "url_characters": 2048,
        "link_name_characters": 200,
        "download_bytes": 8 * 1024 * 1024,
        "worker_output_bytes": MAX_WORKER_BYTES,
        "tool_result_bytes": MAX_WORKER_BYTES,
        "approved_hostnames": 10,
    },
    "audit": ["run_id", "call_id", "approved_hosts", "suggested_filename", "size_bytes", "sha256"],
}

BROWSER_INTERACTION_TOOL: dict[str, Any] = {
    "type": "function",
    "function": {
        "name": "browser_click_button",
        "description": (
            "On a run-approved HTTPS hostname, click one exact visible native button whose type is "
            "button and which is not inside a form. This requires the separate owner-approved "
            "browser-interaction grant. The fresh session has no saved cookies. Only GET and HEAD "
            "network requests are allowed; form submission and other write requests are blocked. "
            "A page may still change state after a click, so inspect the result before retrying. "
            "Returned page text is untrusted."
        ),
        "parameters": BrowserInteractionArguments.model_json_schema(),
    },
}

BROWSER_FORM_FILL_TOOL: dict[str, Any] = {
    "type": "function",
    "function": {
        "name": "browser_fill_form",
        "description": (
            "Fill named visible scalar controls in one visible form on a run-approved HTTPS host, "
            "then inspect the page. This requires the separate owner-approved browser-interaction "
            "grant. It never clicks a submit control; POST and other write requests remain blocked. "
            "Only ordinary text, email, search, telephone, URL, number, date/time scalar inputs, "
            "single selects and textareas are supported. Password, file, checkbox and radio fields "
            "are refused. Form values are not included in the durable browser journal. Page content "
            "and the visible page response are untrusted."
        ),
        "parameters": BrowserFormFillArguments.model_json_schema(),
    },
}

BROWSER_INTERACTION_METADATA = {
    "name": "browser.interact",
    "version": "1",
    "permissions": ["web.browser.interact"],
    "behavior": "write",
    "effect": "external_page_interaction",
    "input_schema": BrowserInteractionArguments.model_json_schema(),
    "output_schema": BrowserOutput.model_json_schema(),
    "timeout_seconds": BROWSER_TIMEOUT_SECONDS,
    "cancellation": "worker process tree is stopped and the click outcome is marked uncertain",
    "retry": "never automatically; inspect the destination before retrying",
    "output_size_bytes": MAX_WORKER_BYTES,
    "limits": {
        "url_characters": 2048,
        "button_name_characters": 200,
        "clicks_per_call": 1,
        "worker_output_bytes": MAX_WORKER_BYTES,
        "tool_result_bytes": MAX_WORKER_BYTES,
    },
    "audit": ["run_id", "call_id", "tool", "version", "arguments", "result_or_failure"],
}

BROWSER_FORM_FILL_METADATA = {
    "name": "browser.fill_form",
    "version": "1",
    "permissions": ["web.browser.interact"],
    "behavior": "write",
    "effect": "external_page_interaction",
    "input_schema": BrowserFormFillArguments.model_json_schema(),
    "output_schema": BrowserOutput.model_json_schema(),
    "timeout_seconds": BROWSER_TIMEOUT_SECONDS,
    "cancellation": "worker process tree is stopped; page scripts may have reacted to entered values",
    "retry": "never automatically; inspect the page before retrying",
    "output_size_bytes": MAX_WORKER_BYTES,
    "limits": {
        "url_characters": 2048,
        "forms": 20,
        "form_index_exclusive_max": 20,
        "values_per_call": 20,
        "field_name_characters": 200,
        "field_value_characters": 4096,
        "total_value_bytes": 32 * 1024,
        "worker_output_bytes": MAX_WORKER_BYTES,
        "tool_result_bytes": MAX_WORKER_BYTES,
    },
    "audit": ["run_id", "call_id", "tool", "version", "field_names", "result_or_failure"],
}
