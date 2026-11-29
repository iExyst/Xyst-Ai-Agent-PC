"""Launch a real browser request through the packaged one-file engine worker."""

import base64
import hashlib
import json
import os
import subprocess
import time
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from packaged_browser_download import verify_packaged_browser_download
from xaa.runtime.browser import BrowserWorkerResponse as WorkerResult


def main() -> None:
    executable = Path("apps/desktop/src-tauri/binaries/xaa-engine-x86_64-pc-windows-msvc.exe")
    request = {
        "url": "https://example.com/",
        "approved_hosts": ["example.com"],
        "links": [],
        "screenshot": True,
    }
    completed = subprocess.run(
        [str(executable.resolve()), "--browser-worker"],
        input=json.dumps(request, separators=(",", ":")).encode(),
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
        timeout=60,
        check=False,
        creationflags=0x08000000,
    )
    if completed.returncode != 0 or len(completed.stdout) > 1_048_576:
        raise RuntimeError("Frozen browser worker exited without a bounded result.")
    response = WorkerResult.model_validate_json(completed.stdout)
    if not response.ok:
        raise RuntimeError(response.error or "Frozen browser worker failed.")
    result = response.result
    if not result or "title" not in result:
        raise RuntimeError("Frozen browser worker reported success without page evidence.")
    screenshot = base64.b64decode(result.pop("screenshot_png"), validate=True)
    if result.get("title") != "Example Domain" or not screenshot.startswith(b"\x89PNG\r\n\x1a\n"):
        raise RuntimeError("Frozen browser worker returned invalid page or screenshot evidence.")
    scroll_request = {
        "url": "https://www.w3.org/WAI/ARIA/apg/patterns/disclosure/examples/disclosure-navigation/",
        "approved_hosts": ["www.w3.org", "aria-at.w3.org"],
        "scroll_pages": 1,
    }
    scroll_completed = subprocess.run(
        [str(executable.resolve()), "--browser-worker"],
        input=json.dumps(scroll_request, separators=(",", ":")).encode(),
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
        timeout=60,
        check=False,
        creationflags=0x08000000,
    )
    if scroll_completed.returncode != 0 or len(scroll_completed.stdout) > 1_048_576:
        raise RuntimeError("Frozen browser scroll worker exited without a bounded result.")
    scroll_response = WorkerResult.model_validate_json(scroll_completed.stdout)
    if not scroll_response.ok:
        raise RuntimeError(scroll_response.error or "Frozen browser scroll failed.")
    scroll = scroll_response.result
    if scroll.get("scrolled_pages") != 1 or scroll.get("trust") != "untrusted_web_content":
        raise RuntimeError("Frozen browser worker did not verify one bounded scroll step.")
    interaction_request = {
        "url": "https://www.w3.org/WAI/ARIA/apg/patterns/disclosure/examples/disclosure-navigation/",
        "approved_hosts": ["www.w3.org", "aria-at.w3.org"],
        "button_name": "Academics",
    }
    interaction_completed = subprocess.run(
        [str(executable.resolve()), "--browser-worker"],
        input=json.dumps(interaction_request, separators=(",", ":")).encode(),
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
        timeout=60,
        check=False,
        creationflags=0x08000000,
    )
    if interaction_completed.returncode != 0 or len(interaction_completed.stdout) > 1_048_576:
        raise RuntimeError("Frozen browser interaction worker exited without a bounded result.")
    interaction_response = WorkerResult.model_validate_json(interaction_completed.stdout)
    if not interaction_response.ok:
        raise RuntimeError(interaction_response.error or "Frozen browser interaction failed.")
    interaction = interaction_response.result
    if (
        interaction.get("clicked_button") != "Academics"
        or not isinstance(interaction.get("button_expanded_before"), bool)
        or not isinstance(interaction.get("button_expanded"), bool)
        or interaction["button_expanded_before"] == interaction["button_expanded"]
    ):
        raise RuntimeError("Frozen browser worker did not verify that the button state changed.")
    fill_request = {
        "url": "https://httpbin.org/forms/post",
        "approved_hosts": ["httpbin.org"],
        "filling": {
            "form_index": 0,
            "values": [
                {"name": "custname", "value": "XAA frozen fill-only diagnostic"},
                {"name": "custemail", "value": "fill-only@example.invalid"},
            ],
        },
    }
    fill_completed = subprocess.run(
        [str(executable.resolve()), "--browser-worker"],
        input=json.dumps(fill_request, separators=(",", ":")).encode(),
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
        timeout=60,
        check=False,
        creationflags=0x08000000,
    )
    if fill_completed.returncode != 0 or len(fill_completed.stdout) > 1_048_576:
        raise RuntimeError("Frozen browser fill worker exited without a bounded result.")
    fill_response = WorkerResult.model_validate_json(fill_completed.stdout)
    if not fill_response.ok:
        raise RuntimeError(fill_response.error or "Frozen browser fill worker failed.")
    form_fill = fill_response.result
    if (
        form_fill.get("filled_fields") != ["custname", "custemail"]
        or form_fill.get("submitted") is not False
    ):
        raise RuntimeError("Frozen browser worker did not complete a fill-only action.")
    download = verify_packaged_browser_download(executable.resolve(strict=True))
    cancel_request = {
        "url": "https://httpbin.org/delay/10",
        "approved_hosts": ["httpbin.org"],
        "links": [],
        "screenshot": False,
    }
    worker = subprocess.Popen(
        [str(executable.resolve()), "--browser-worker"],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
        creationflags=0x08000000,
    )
    assert worker.stdin is not None
    worker.stdin.write(json.dumps(cancel_request, separators=(",", ":")).encode())
    worker.stdin.close()
    time.sleep(4)
    if worker.poll() is not None:
        raise RuntimeError("Frozen browser worker exited before the cancellation window.")
    cancelled_at = time.monotonic()
    taskkill = subprocess.run(
        [
            os.path.join(os.environ["SystemRoot"], "System32", "taskkill.exe"),
            "/PID",
            str(worker.pid),
            "/T",
            "/F",
        ],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        timeout=8,
        check=False,
        creationflags=0x08000000,
    )
    worker.wait(timeout=8)
    cancellation_elapsed_ms = round((time.monotonic() - cancelled_at) * 1000)
    if taskkill.returncode != 0 or cancellation_elapsed_ms >= 8000:
        raise RuntimeError("Frozen browser worker process tree did not stop within its bound.")
    if worker.stdout is not None:
        worker.stdout.close()

    report: dict[str, Any] = {
        "checked_at_utc": datetime.now(UTC).isoformat(),
        "frozen_engine_sha256": hashlib.sha256(executable.read_bytes()).hexdigest(),
        "browser": "Microsoft Edge via packaged Playwright worker",
        "result": {
            "status": "ok",
            "title": result["title"],
            "trust": result["trust"],
            "content_characters": len(result["content"]),
            "screenshot_bytes": len(screenshot),
            "screenshot_sha256": hashlib.sha256(screenshot).hexdigest(),
            "scroll": {
                "url": scroll["url"],
                "requested_pages": scroll_request["scroll_pages"],
                "scrolled_pages": scroll["scrolled_pages"],
                "content_characters": len(str(scroll.get("content", ""))),
                "trust": scroll["trust"],
            },
            "interaction": {
                "url": interaction["url"],
                "clicked_button": interaction["clicked_button"],
                "button_expanded_before_click": interaction["button_expanded_before"],
                "button_expanded_after_click": interaction["button_expanded"],
                "trust": interaction["trust"],
            },
            "form_fill": {
                "url": form_fill["url"],
                "filled_fields": form_fill["filled_fields"],
                "submitted": form_fill["submitted"],
                "trust": form_fill["trust"],
            },
            "download": download,
        },
        "cancellation": {
            "url": cancel_request["url"],
            "process_tree_terminated": True,
            "exit_code": worker.returncode,
            "cleanup_elapsed_ms": cancellation_elapsed_ms,
        },
    }
    run_id = os.environ.get("GITHUB_RUN_ID", str(os.getpid()))
    acceptance = Path(".acceptance") / f"browser-frozen-cancel-{run_id}"
    acceptance.mkdir(parents=True, exist_ok=False)
    (acceptance / "report.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    target = Path("docs/releases/evidence/browser-frozen-live.json")
    target.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
