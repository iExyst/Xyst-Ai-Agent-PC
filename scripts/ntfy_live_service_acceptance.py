"""Exercise the ntfy adapter against a pinned, ACL-protected self-hosted server."""

from __future__ import annotations

import argparse
import asyncio
import json
import secrets
import socket
import subprocess
import sys
import tempfile
import time
from collections.abc import Callable
from datetime import datetime
from pathlib import Path
from typing import cast
from uuid import uuid4

import httpx
from xaa.channels.ntfy import NtfyConfig, NtfyService, NtfyStore
from xaa.runtime.states import RunState
from xaa.storage.runs import RunStore, utc_now
from xaa.storage.schedules import ScheduleStore

NTFY_VERSION = "2.38.3"
NTFY_SHA256 = "b47bbfb7f93f0993aa19fc0412a686f11ea350644fcea598b8c37bcae3ced9e8"
NTFY_URL = (
    "https://github.com/binwiederhier/ntfy/releases/download/"
    f"v{NTFY_VERSION}/ntfy_{NTFY_VERSION}_linux_amd64.tar.gz"
)
# Published upstream example bcrypt hash. Authentication in this disposable fixture uses
# generated ntfy access tokens; this hash is never used to authenticate a request.
TEST_PASSWORD_HASH = "$2a$10$/ehiQt.w7lhTmHXq.RNsOOkIwiPPeWFIzWYO3DRxNixnWKLX8.uj."


def _wsl(distro: str, command: str, *, stdin: str | None = None) -> str:
    result = subprocess.run(
        ["wsl.exe", "-d", distro, "--", "bash", "-lc", command],
        input=stdin,
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=90,
        check=False,
    )
    if result.returncode:
        raise RuntimeError(f"WSL command failed ({result.returncode}): {result.stderr[-1200:]}")
    return result.stdout.strip()


def _new_token() -> str:
    # ntfy's declarative auth-token format requires 32 characters including `tk_`.
    return "tk_" + secrets.token_hex(15)[:29]


class _Credentials:
    def __init__(self, values: dict[str, str]):
        self.values = values

    def get(self, profile: str = "lm-studio") -> str | None:
        return self.values.get(profile)


async def _wait_until(predicate: Callable[[], bool], timeout: float, message: str) -> None:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if predicate():
            return
        await asyncio.sleep(0.05)
    raise TimeoutError(message)


def _write_report(path: Path, report: dict[str, object]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")


async def _accept(distro: str, report_path: Path) -> dict[str, object]:
    if sys.platform != "win32":
        raise RuntimeError("The live ntfy acceptance uses the Windows app host and WSL.")
    run_id = uuid4().hex
    wsl_root = f"/tmp/xaa-ntfy-live-{run_id}"
    with socket.socket() as reservation:
        reservation.bind(("127.0.0.1", 0))
        port = int(reservation.getsockname()[1])

    incoming = f"xaa-in-{run_id[:20]}"
    outgoing = f"xaa-out-{run_id[:20]}"
    reader_token = _new_token()
    publisher_token = _new_token()
    sender_token = _new_token()
    wsl_unit = f"xaa-ntfy-{run_id[:16]}.service"
    service: NtfyService | None = None
    stream_failures: list[str] = []
    stream_events: list[dict[str, object]] = []
    completed: dict[str, object] = {"passed": False, "server_version": NTFY_VERSION}

    try:
        install = (
            "set -euo pipefail; "
            f"mkdir -m 700 {wsl_root}; cd {wsl_root}; "
            f"curl -fsSL -o ntfy.tar.gz {NTFY_URL}; "
            f"echo '{NTFY_SHA256}  ntfy.tar.gz' | sha256sum -c -; "
            f"tar -xzf ntfy.tar.gz; "
            f"test -x {wsl_root}/ntfy_{NTFY_VERSION}_linux_amd64/ntfy"
        )
        _wsl(distro, install)

        config = "\n".join(
            [
                f"listen-http: 127.0.0.1:{port}",
                'log-level: "DEBUG"',
                f"base-url: http://127.0.0.1:{port}",
                f"cache-file: {wsl_root}/cache.db",
                f"auth-file: {wsl_root}/auth.db",
                'auth-default-access: "deny-all"',
                "auth-users:",
                f'  - "reader:{TEST_PASSWORD_HASH}:user"',
                f'  - "publisher:{TEST_PASSWORD_HASH}:user"',
                f'  - "sender:{TEST_PASSWORD_HASH}:user"',
                "auth-access:",
                f'  - "reader:{incoming}:ro"',
                f'  - "reader:{outgoing}:ro"',
                f'  - "publisher:{outgoing}:wo"',
                f'  - "sender:{incoming}:wo"',
                "auth-tokens:",
                f'  - "reader:{reader_token}:XAA acceptance reader"',
                f'  - "publisher:{publisher_token}:XAA acceptance publisher"',
                f'  - "sender:{sender_token}:XAA acceptance sender"',
                "",
            ]
        )
        _wsl(distro, f"cat > {wsl_root}/server.yml", stdin=config)
        ntfy_binary = f"{wsl_root}/ntfy_{NTFY_VERSION}_linux_amd64/ntfy"
        _wsl(
            distro,
            f"systemd-run --quiet --unit={wsl_unit.removesuffix('.service')} "
            f"--property=RuntimeMaxSec=180s {ntfy_binary} serve --config {wsl_root}/server.yml",
        )

        server_url = f"http://127.0.0.1:{port}"
        async with httpx.AsyncClient(timeout=3, trust_env=False) as client:
            health_deadline = time.monotonic() + 30
            while time.monotonic() < health_deadline:
                try:
                    health = await client.get(server_url)
                    if health.status_code == 200:
                        break
                except httpx.HTTPError:
                    pass
                await asyncio.sleep(0.25)
            else:
                server_log = _wsl(
                    distro,
                    f"journalctl -u {wsl_unit} -n 30 --no-pager 2>/dev/null || true",
                )
                for secret in (reader_token, publisher_token, sender_token):
                    server_log = server_log.replace(secret, "<redacted>")
                raise TimeoutError(
                    "The loopback ntfy service did not become ready. "
                    f"Sanitized server log: {server_log[-800:]}"
                )

            def auth_headers(token: str) -> dict[str, str]:
                return {"Authorization": f"Bearer {token}"}

            anonymous = await client.get(f"{server_url}/{incoming}/json", params={"poll": "true"})
            reader_read = await client.get(
                f"{server_url}/{incoming}/json",
                params={"poll": "true"},
                headers=auth_headers(reader_token),
            )
            reader_write = await client.post(
                f"{server_url}/{incoming}",
                content="must be denied",
                headers=auth_headers(reader_token),
            )
            publisher_read = await client.get(
                f"{server_url}/{outgoing}/json",
                params={"poll": "true"},
                headers=auth_headers(publisher_token),
            )
            sender_read = await client.get(
                f"{server_url}/{incoming}/json",
                params={"poll": "true"},
                headers=auth_headers(sender_token),
            )
            if not all(
                400 <= response.status_code < 500
                for response in (anonymous, reader_write, publisher_read, sender_read)
            ):
                raise PermissionError(
                    "The ntfy service did not enforce the expected deny/read/write ACLs."
                )
            if reader_read.status_code != 200:
                raise PermissionError(
                    f"The configured ntfy reader token returned HTTP {reader_read.status_code}."
                )

            config_value = NtfyConfig.parse(server_url, incoming, outgoing)
            values = {
                "ntfy-channel-config": json.dumps(
                    {
                        "server_url": config_value.server_url,
                        "topic": config_value.topic,
                        "publish_topic": config_value.publish_topic,
                    },
                    separators=(",", ":"),
                ),
                "ntfy-read-token": reader_token,
                "ntfy-publish-token": publisher_token,
            }
            with tempfile.TemporaryDirectory(prefix="xaa-ntfy-live-") as temporary:
                store = RunStore(Path(temporary) / "xaa.sqlite3")
                with store.connection() as connection:
                    connection.execute(
                        "INSERT INTO provider_profiles(id,adapter,endpoint,selected_model,created_at,updated_at) "
                        "VALUES('lm-studio','lm-studio',?,'acceptance/no-inference',?,?)",
                        (server_url, utc_now(), utc_now()),
                    )

                submitted: list[str] = []

                class CapturingNtfyService(NtfyService):
                    async def _accept_stream_line(self, line: bytes, config: NtfyConfig) -> None:
                        try:
                            event_value: object = json.loads(line)
                        except (UnicodeDecodeError, json.JSONDecodeError):
                            stream_events.append({"invalid_json": True})
                        else:
                            if isinstance(event_value, dict):
                                event = cast(dict[str, object], event_value)
                                tags = event.get("tags")
                                stream_events.append(
                                    {
                                        "event": event.get("event"),
                                        "topic": event.get("topic"),
                                        "id": event.get("id"),
                                        "tagged_xaa_agent": isinstance(tags, list)
                                        and "xaa-agent" in cast(list[object], tags),
                                    }
                                )
                        await super()._accept_stream_line(line, config)

                    async def subscribe_stream(
                        self, client: httpx.AsyncClient, config: NtfyConfig, token: str
                    ) -> None:
                        try:
                            await super().subscribe_stream(client, config, token)
                        except Exception as exc:
                            stream_failures.append(f"{type(exc).__name__}: {exc}"[:300])
                            raise

                service = CapturingNtfyService(store, _Credentials(values), submitted.append)
                service.start()
                await asyncio.sleep(0.3)

                echo = await client.post(
                    f"{server_url}/{incoming}",
                    content="X.A.A. own echo",
                    headers={**auth_headers(sender_token), "X-Tags": "xaa-agent"},
                )
                echo.raise_for_status()
                await asyncio.sleep(0.5)
                if submitted:
                    raise RuntimeError(
                        "The ntfy adapter treated its own tagged reply as an inbound run."
                    )

                inbound = await client.post(
                    f"{server_url}/{incoming}",
                    content="Verify protected ntfy delivery",
                    headers={**auth_headers(sender_token), "Title": "untrusted publisher title"},
                )
                inbound.raise_for_status()
                inbound_cache_response = await client.get(
                    f"{server_url}/{incoming}/json",
                    params={"poll": "true", "since": "all"},
                    headers=auth_headers(reader_token),
                )
                inbound_cache_response.raise_for_status()
                inbound_cache = [
                    json.loads(line)
                    for line in inbound_cache_response.content.splitlines()
                    if line.strip()
                ]
                try:
                    await _wait_until(
                        lambda: len(submitted) == 1,
                        15,
                        "The authenticated ntfy stream did not queue the inbound run.",
                    )
                except TimeoutError as exc:
                    server_log = _wsl(
                        distro,
                        f"journalctl -u {wsl_unit} -n 40 --no-pager 2>/dev/null || true",
                    )
                    for secret in (reader_token, publisher_token, sender_token):
                        server_log = server_log.replace(secret, "<redacted>")
                    raise TimeoutError(
                        f"{exc} Stream failures: {stream_failures[-5:]}. "
                        f"Stream events: {stream_events[-10:]}. "
                        f"Cached input events: {inbound_cache[-5:]}. "
                        f"Sanitized server log: {server_log[-4000:]}"
                    ) from exc
                run_id_value = submitted[0]
                run = store.get_run(run_id_value)
                if run is None or run["state"] != RunState.QUEUED.value:
                    raise RuntimeError(
                        "The accepted ntfy message did not create one queued Observe-mode run."
                    )

                for state in (
                    RunState.PLANNING,
                    RunState.RUNNING,
                    RunState.VERIFYING,
                    RunState.COMPLETED,
                ):
                    store.transition(run_id_value, state)
                with store.connection() as connection:
                    RunStore.record_event(
                        connection,
                        run_id_value,
                        "model.message",
                        {
                            "message": {
                                "role": "assistant",
                                "content": "The protected ntfy reply was delivered.",
                            }
                        },
                    )

                ntfy_store = NtfyStore(store)
                await _wait_until(
                    lambda: ntfy_store.status(ntfy_store.account_id(config_value)).get("sent") == 1,
                    15,
                    "The ntfy adapter did not publish the completed run reply.",
                )
                reply_response = await client.get(
                    f"{server_url}/{outgoing}/json",
                    params={"poll": "true", "since": "all"},
                    headers=auth_headers(reader_token),
                )
                reply_response.raise_for_status()
                parsed_reply_events: list[object] = [
                    json.loads(line) for line in reply_response.content.splitlines() if line.strip()
                ]
                reply_objects = [
                    cast(dict[str, object], event)
                    for event in parsed_reply_events
                    if isinstance(event, dict)
                ]
                replies: list[dict[str, object]] = [
                    event
                    for event in reply_objects
                    if event.get("event") == "message"
                    and event.get("message") == "The protected ntfy reply was delivered."
                    and isinstance(event.get("tags"), list)
                    and "xaa-agent" in cast(list[object], event["tags"])
                ]
                if len(replies) != 1:
                    raise RuntimeError(
                        "The ntfy reply was not visible exactly once with the X.A.A. tag."
                    )

                schedule_store = ScheduleStore(store)
                scheduled_text = "The scheduled ntfy report was delivered."
                scheduled_destination = (
                    f"ntfy:{NtfyStore.account_id(config_value)}:{config_value.publish_topic}"
                )
                schedule = schedule_store.create(
                    job_id=uuid4().hex[:12],
                    name="ntfy delivery acceptance",
                    objective="Verify scheduled ntfy result delivery.",
                    acceptance_criteria=[],
                    workspace=None,
                    model="acceptance/no-inference",
                    start_at=datetime(2030, 1, 2, 10, 0),
                    frequency="once",
                    timezone="UTC",
                    missed_run_policy="skip",
                    max_iterations=8,
                    max_seconds=900,
                    delivery_destination=scheduled_destination,
                    failure_notification_destination=scheduled_destination,
                )
                scheduled_run_id, scheduled_state, created = schedule_store.trigger_now_with_status(
                    str(schedule["id"]),
                    "ntfy-live-acceptance-scheduled-run",
                    preserve_schedule=True,
                )
                if scheduled_run_id is None or scheduled_state != "queued" or not created:
                    raise RuntimeError("The ntfy scheduled occurrence was not created once.")
                for state in (
                    RunState.PLANNING,
                    RunState.RUNNING,
                    RunState.VERIFYING,
                    RunState.COMPLETED,
                ):
                    store.transition(scheduled_run_id, state)
                with store.connection() as connection:
                    RunStore.record_event(
                        connection,
                        scheduled_run_id,
                        "model.message",
                        {"message": {"role": "assistant", "content": scheduled_text}},
                    )
                await _wait_until(
                    lambda: (
                        (saved := schedule_store.get(str(schedule["id"]))) is not None
                        and saved["executions"]
                        and saved["executions"][0]["delivery_evidence"] == "sent"
                    ),
                    15,
                    "The ntfy adapter did not publish the scheduled result.",
                )
                scheduled_response = await client.get(
                    f"{server_url}/{outgoing}/json",
                    params={"poll": "true", "since": "all"},
                    headers=auth_headers(reader_token),
                )
                scheduled_response.raise_for_status()
                final_events = [
                    json.loads(line)
                    for line in scheduled_response.content.splitlines()
                    if line.strip()
                ]
                final_replies: list[dict[str, object]] = []
                for event in final_events:
                    if not isinstance(event, dict):
                        continue
                    event_record = cast(dict[str, object], event)
                    tags = event_record.get("tags")
                    if (
                        event_record.get("event") == "message"
                        and isinstance(tags, list)
                        and "xaa-agent" in cast(list[object], tags)
                    ):
                        final_replies.append(event_record)
                scheduled_replies = [
                    event for event in final_replies if event.get("message") == scheduled_text
                ]
                if len(final_replies) != 2 or len(scheduled_replies) != 1:
                    raise RuntimeError(
                        "The ntfy server did not receive one direct and one scheduled reply."
                    )
                completed.update(
                    {
                        "passed": True,
                        "server_version": NTFY_VERSION,
                        "server_sha256": NTFY_SHA256,
                        "server_scope": "loopback-only Ubuntu 24.04 WSL self-hosted ntfy service",
                        "access_control": {
                            "anonymous_denied": anonymous.status_code in {401, 403},
                            "reader_cannot_publish": reader_write.status_code in {401, 403},
                            "publisher_cannot_subscribe": publisher_read.status_code in {401, 403},
                            "sender_cannot_subscribe": sender_read.status_code in {401, 403},
                            "reader_can_subscribe": reader_read.status_code == 200,
                        },
                        "own_echo_ignored": True,
                        "one_authenticated_inbound_message_queued": True,
                        "run_state_before_simulated_completion": run["state"],
                        "simulated_completion_used_model_inference": False,
                        "one_authenticated_reply_received": True,
                        "reply_tagged_as_xaa_agent": True,
                        "one_scheduled_job_result_received": True,
                        "scheduled_result_tagged_as_xaa_agent": True,
                        "delivery_status": "sent",
                        "model_inference_requested": False,
                        "run_id": run_id_value,
                        "inbound_message_accepted_by_server": inbound.status_code in {200, 201},
                    }
                )
        return completed
    finally:
        if stream_failures:
            completed["stream_failures"] = stream_failures[-5:]
        if service is not None:
            await service.close()
        _wsl(distro, f"systemctl stop {wsl_unit} 2>/dev/null || true")
        if wsl_root.startswith("/tmp/xaa-ntfy-live-") and len(run_id) == 32:
            _wsl(distro, f"rm -rf -- {wsl_root}")
        _write_report(report_path, completed)


async def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--distro", default="Ubuntu-24.04")
    parser.add_argument(
        "--report",
        type=Path,
        default=Path(".acceptance/ntfy-live-service-20261202/report.json"),
    )
    args = parser.parse_args()
    report_path = args.report.resolve()
    try:
        report = await _accept(args.distro, report_path)
    except Exception as exc:
        _write_report(
            report_path,
            {
                "passed": False,
                "server_version": NTFY_VERSION,
                "failure_type": type(exc).__name__,
                "failure": str(exc)[:1200],
                "model_inference_requested": False,
            },
        )
        raise
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    asyncio.run(main())
