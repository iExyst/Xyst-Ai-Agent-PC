import json
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from threading import Barrier

import pytest
from xaa.runtime.states import RunState
from xaa.runtime.task_graph import TaskDefinition
from xaa.storage.runs import RunStore, TokenBudgetExceeded
from xaa.storage.tasks import TaskStore


def test_delegation_wait_does_not_consume_specialist_execution_time():
    events = [
        {
            "event_type": event_type,
            "created_at": f"2026-01-01T00:00:{seconds:02d}+00:00",
            "payload": {"task_id": "lead"},
        }
        for event_type, seconds in (
            ("task.claimed", 0),
            ("task.delegated", 10),
            ("task.claimed", 20),
            ("task.result", 25),
        )
    ]

    assert TaskStore._task_elapsed_seconds(events) == 15


def test_concurrent_workers_claim_distinct_ready_specialists(workspace_tmp_path):
    runs = RunStore(workspace_tmp_path / "concurrent-claims.sqlite3")
    run_id = runs.create_run(
        objective="Run independent specialists concurrently",
        acceptance_criteria=[],
        workspace=None,
        mode="observe",
        model="fixture",
        max_iterations=8,
    )["id"]
    parent = runs.acquire_lease(run_id, "parent")
    TaskStore(runs).save_plan(
        run_id,
        parent,
        [
            TaskDefinition(id="alpha", objective="Independent task alpha"),
            TaskDefinition(id="beta", objective="Independent task beta"),
        ],
    )
    barrier = Barrier(3)

    def claim():
        tasks = TaskStore(RunStore(runs.path))
        barrier.wait(timeout=5)
        return tasks.claim_ready(run_id, parent)

    with ThreadPoolExecutor(max_workers=2) as pool:
        futures = [pool.submit(claim) for _ in range(2)]
        barrier.wait(timeout=5)
        claims = [future.result(timeout=10) for future in futures]

    assert all(claim is not None for claim in claims)
    assert len({claim["task"]["local_id"] for claim in claims if claim is not None}) == 2
    assert len({claim["token"] for claim in claims if claim is not None}) == 2
    assert {record["status"] for record in TaskStore(runs).records(run_id)} == {"running"}


def test_claims_are_distinct_and_failed_dependency_is_blocked(workspace_tmp_path):
    runs = RunStore(workspace_tmp_path / "claims.sqlite3")
    run_id = runs.create_run(
        objective="Plan",
        acceptance_criteria=[],
        workspace=None,
        mode="observe",
        model="fixture",
        max_iterations=12,
    )["id"]
    parent = runs.acquire_lease(run_id, "parent")
    first = TaskStore(runs)
    first.save_plan(
        run_id,
        parent,
        [
            TaskDefinition(id="a", objective="A", max_iterations=1, max_seconds=10),
            TaskDefinition(id="b", objective="B", max_iterations=1, max_seconds=10),
            TaskDefinition(
                id="c", objective="C", dependencies=["a"], max_iterations=1, max_seconds=10
            ),
            TaskDefinition(
                id="d", objective="D", dependencies=["c"], max_iterations=1, max_seconds=10
            ),
        ],
    )
    second = TaskStore(RunStore(runs.path))
    a = first.claim_ready(run_id, parent)
    b = second.claim_ready(run_id, parent)
    assert {a["task"]["local_id"], b["task"]["local_id"]} == {"a", "b"}
    with pytest.raises(ValueError, match="candidate"):
        first.record_outcome(run_id, parent, "a", a["token"], state="completed", result={})
    with pytest.raises(PermissionError):
        first.record_outcome(run_id, parent, "a", b["token"], state="failed", result={})
    first.record_outcome(
        run_id, parent, "a", a["token"], state="failed", result={"error": "fixture failure"}
    )
    assert second.claim_ready(run_id, parent) is None
    rows = {row["local_id"]: row for row in second.records(run_id)}
    assert rows["c"]["status"] == rows["d"]["status"] == "blocked"
    assert rows["c"]["blocked_reason"] == rows["d"]["blocked_reason"] == "dependency_failed"
    blocked_events = [
        event
        for event in runs.list_events(run_id)
        if event["event_type"] == "task.blocked" and event["payload"].get("task_id") in {"c", "d"}
    ]
    assert {event["payload"]["task_id"] for event in blocked_events} == {"c", "d"}
    assert len(blocked_events) == 2
    assert second.claim_ready(run_id, parent) is None
    repeated_blocked_events = [
        event
        for event in runs.list_events(run_id)
        if event["event_type"] == "task.blocked" and event["payload"].get("task_id") in {"c", "d"}
    ]
    assert repeated_blocked_events == blocked_events
    second.renew_worker(run_id, parent, "b", b["token"])
    assert second.recover_expired(run_id, parent) == []
    with runs.connection() as connection:
        connection.execute("UPDATE task_leases SET expires_at='2000-01-01T00:00:00+00:00'")
    with pytest.raises(PermissionError):
        second.renew_worker(run_id, parent, "b", b["token"])
    assert second.recover_expired(run_id, parent) == ["b"]
    recovered = next(row for row in second.records(run_id) if row["local_id"] == "b")
    assert recovered["status"] == "blocked"
    assert recovered["blocked_reason"] == "worker_lost_reconciliation_required"
    with pytest.raises(PermissionError):
        second.record_outcome(run_id, parent, "b", b["token"], state="verifying", result={})
    assert second.claim_ready(run_id, parent) is None
    assert second.recover_expired(run_id, parent) == []


def test_token_reservation_is_bound_to_its_started_specialist(workspace_tmp_path):
    runs = RunStore(workspace_tmp_path / "task-reservation-identity.sqlite3")
    run_id = runs.create_run(
        objective="Bind reservations to specialists",
        acceptance_criteria=[],
        workspace=None,
        mode="observe",
        model="fixture",
        max_iterations=4,
        max_total_tokens=100,
        pre_inference_token_reservations=True,
    )["id"]
    parent = runs.acquire_lease(run_id, "parent")
    tasks = TaskStore(runs)
    tasks.save_plan(
        run_id,
        parent,
        [
            TaskDefinition(id="a", objective="A", max_iterations=1, max_seconds=10),
            TaskDefinition(id="b", objective="B", max_iterations=1, max_seconds=10),
        ],
    )
    a = tasks.claim_ready(run_id, parent)
    b = tasks.claim_ready(run_id, parent)
    assert a is not None and b is not None
    inference_id = tasks.reserve_inference(run_id, parent, "a", a["token"])

    with pytest.raises(ValueError, match="requires its task identity"):
        runs.reserve_tokens(run_id, parent, inference_id, 20, 20)
    with pytest.raises(ValueError, match="must match its started task inference"):
        tasks.reserve_tokens(
            run_id,
            parent,
            inference_id,
            20,
            20,
            task_id="b",
            task_token=b["token"],
        )

    tasks.reserve_tokens(
        run_id,
        parent,
        inference_id,
        20,
        20,
        task_id="a",
        task_token=a["token"],
    )
    report = runs.usage_report(run_id)
    assert report["inference_attempts"] == 1
    assert report["outstanding_reservations"] == 1
    assert report["outstanding_reserved_tokens"] == 40
    hold = next(
        event for event in runs.list_events(run_id) if event["event_type"] == "tokens.reserved"
    )
    assert hold["payload"]["task_id"] == "a"


def test_concurrent_specialist_reservations_cannot_overcommit_shared_tokens(workspace_tmp_path):
    runs = RunStore(workspace_tmp_path / "concurrent-token-reservations.sqlite3")
    run_id = runs.create_run(
        objective="Admit concurrent specialists within one shared token ceiling",
        acceptance_criteria=[],
        workspace=None,
        mode="observe",
        model="fixture",
        max_iterations=8,
        max_total_tokens=80,
        pre_inference_token_reservations=True,
    )["id"]
    parent = runs.acquire_lease(run_id, "parent")
    tasks = TaskStore(runs)
    tasks.save_plan(
        run_id,
        parent,
        [
            TaskDefinition(id="alpha", objective="Independent alpha"),
            TaskDefinition(id="beta", objective="Independent beta"),
        ],
    )
    claims = [tasks.claim_ready(run_id, parent), tasks.claim_ready(run_id, parent)]
    assert all(claim is not None for claim in claims)
    attempts = [
        (
            claim["task"]["local_id"],
            claim["token"],
            tasks.reserve_inference(run_id, parent, claim["task"]["local_id"], claim["token"]),
        )
        for claim in claims
        if claim is not None
    ]
    barrier = Barrier(3)

    def reserve(attempt):
        local_id, task_token, inference_id = attempt
        store = RunStore(runs.path)
        barrier.wait(timeout=5)
        try:
            TaskStore(store).reserve_tokens(
                run_id,
                parent,
                inference_id,
                prompt_tokens=40,
                output_tokens=10,
                task_id=local_id,
                task_token=task_token,
            )
            return "reserved"
        except TokenBudgetExceeded:
            return "rejected"

    with ThreadPoolExecutor(max_workers=2) as pool:
        futures = [pool.submit(reserve, attempt) for attempt in attempts]
        barrier.wait(timeout=5)
        outcomes = [future.result(timeout=10) for future in futures]

    assert sorted(outcomes) == ["rejected", "reserved"]
    usage = runs.usage_report(run_id)
    assert usage["outstanding_reservations"] == 1
    assert usage["outstanding_reserved_tokens"] == 50


def test_lost_worker_journal_allows_only_safe_saved_result_resume(workspace_tmp_path):
    runs = RunStore(workspace_tmp_path / "recovery.sqlite3")
    run_id = runs.create_run(
        objective="Plan",
        acceptance_criteria=[],
        workspace=None,
        mode="observe",
        model="fixture",
        max_iterations=12,
    )["id"]
    parent = runs.acquire_lease(run_id, "parent")
    tasks = TaskStore(runs)
    tasks.save_plan(
        run_id,
        parent,
        [TaskDefinition(id="read", objective="Read evidence", max_seconds=120)],
    )
    claim = tasks.claim_ready(run_id, parent)
    with runs.connection() as connection:
        runs.record_event(
            connection,
            run_id,
            "task.inference.started",
            {
                "task_id": "read",
                "inference_id": "inference-1",
            },
        )
        runs.record_event(
            connection,
            run_id,
            "tokens.reserved",
            {
                "task_id": "read",
                "inference_id": "inference-1",
                "reserved_tokens": 9,
            },
        )
        runs.record_event(
            connection,
            run_id,
            "task.model.message",
            {
                "task_id": "read",
                "inference_id": "inference-1",
                "message": {
                    "role": "assistant",
                    "tool_calls": [
                        {
                            "id": "call-1",
                            "type": "function",
                            "function": {
                                "name": "workspace_read_file",
                                "arguments": '{"path":"README.md"}',
                            },
                        },
                    ],
                },
                "usage": {"prompt_tokens": 2, "completion_tokens": 1, "total_tokens": 3},
            },
        )
        runs.record_event(
            connection,
            run_id,
            "task.tool.result",
            {
                "task_id": "read",
                "call_id": "call-1",
                "journal_id": "read-1",
                "result": {"text": "actual", "sha256": "abc"},
            },
        )
        connection.execute(
            "UPDATE run_events SET created_at=? WHERE run_id=? AND event_type='task.claimed'",
            ((datetime.now(UTC) - timedelta(seconds=10)).isoformat(), run_id),
        )
        connection.execute("UPDATE task_leases SET expires_at='2000-01-01T00:00:00+00:00'")
    assert tasks.recover_expired(run_id, parent) == ["read"]
    summary = tasks.recovery_summary(run_id, "read")
    assert summary["safe_to_resume"] is True
    assert summary["saved_tool_results"] == 1
    assert summary["pending_model_tool_calls"] == []
    assert summary["reserved_tokens"] == 0
    tasks.resolve_lost_worker(run_id, parent, "read", "resume")
    recovered = tasks.claim_ready(run_id, parent)
    assert recovered is not None
    assert recovered["task"]["status"] == "running"
    assert recovered["task"]["local_id"] == "read"
    assert 100 < recovered["task"]["budgets"]["max_seconds"] <= 110
    assert recovered["token"] != claim["token"]


def test_lost_worker_with_unanswered_token_reservation_is_not_safe_to_resume(workspace_tmp_path):
    runs = RunStore(workspace_tmp_path / "reservation-recovery.sqlite3")
    run_id = runs.create_run(
        objective="Plan",
        acceptance_criteria=[],
        workspace=None,
        mode="observe",
        model="fixture",
        max_iterations=12,
    )["id"]
    parent = runs.acquire_lease(run_id, "parent")
    tasks = TaskStore(runs)
    tasks.save_plan(run_id, parent, [TaskDefinition(id="read", objective="Read evidence")])
    tasks.claim_ready(run_id, parent)
    with runs.connection() as connection:
        runs.record_event(
            connection,
            run_id,
            "task.inference.started",
            {"task_id": "read", "inference_id": "inference-pending"},
        )
        runs.record_event(
            connection,
            run_id,
            "tokens.reserved",
            {
                "task_id": "read",
                "inference_id": "inference-pending",
                "reserved_tokens": 11,
            },
        )
        runs.record_event(
            connection,
            run_id,
            "task.model.message",
            {
                "task_id": "read",
                "inference_id": "prior-empty-message",
                "message": {"role": "assistant", "content": ""},
                "usage": None,
            },
        )
        connection.execute("UPDATE task_leases SET expires_at='2000-01-01T00:00:00+00:00'")
    assert tasks.recover_expired(run_id, parent) == ["read"]
    summary = tasks.recovery_summary(run_id, "read")
    assert summary["reserved_tokens"] == 11
    assert summary["safe_to_resume"] is False
    with pytest.raises(ValueError, match="Review the saved candidate"):
        tasks.resolve_lost_worker(run_id, parent, "read", "resume")


@pytest.mark.parametrize("result_saved", [False, True])
def test_lost_specialist_mcp_read_is_sealed_or_attached_without_replay(
    workspace_tmp_path, result_saved
):
    import hashlib

    from xaa.storage.mcp import MCPDiscoveredTool, MCPRegistry, MCPServerSpec
    from xaa.storage.runs import TaskReadScope

    store = RunStore(workspace_tmp_path / f"mcp-task-recovery-{result_saved}.sqlite3")
    registry = MCPRegistry(store)
    server = registry.create_server(MCPServerSpec(name="Fixture", command="fixture"))
    read_tool = registry.synchronize_tools(
        server.id,
        [
            MCPDiscoveredTool(
                name="lookup",
                input_schema={"type": "object", "properties": {}},
                schema_sha256="a" * 64,
            )
        ],
    )[0]
    read_tool = registry.set_permission(server.id, read_tool.name, "read", read_tool.schema_sha256)
    run_id = store.create_run(
        objective="Read one approved MCP result",
        acceptance_criteria=[],
        workspace=str(workspace_tmp_path),
        mode="observe",
        model="fixture",
    )["id"]
    parent = store.acquire_lease(run_id, "parent")
    tasks = TaskStore(store)
    tasks.save_plan(
        run_id,
        parent,
        [
            TaskDefinition(
                id="read",
                objective="Read from the configured MCP server",
                permissions=("workspace.read", read_tool.qualified_name),
                max_iterations=3,
            )
        ],
    )
    claim = tasks.claim_ready(run_id, parent)
    assert claim is not None
    model_call_id = "mcp-model-call"
    tasks.record_read_worker_event(
        run_id,
        parent,
        "read",
        claim["token"],
        "task.model.message",
        {
            "task_id": "read",
            "message": {
                "role": "assistant",
                "tool_calls": [
                    {
                        "id": model_call_id,
                        "type": "function",
                        "function": {"name": read_tool.qualified_name, "arguments": "{}"},
                    }
                ],
            },
        },
    )
    journal_call_id = (
        "taskfs-" + hashlib.sha256(f"{run_id}:read:{model_call_id}".encode()).hexdigest()
    )
    scoped = RunStore(
        store.path,
        task_scope=TaskReadScope(run_id, parent, "read", claim["token"]),
        internal_tools=True,
    )
    assert scoped.record_tool_intent(
        run_id,
        parent,
        call_id=journal_call_id,
        tool="mcp.call",
        version="1",
        arguments={
            "tool": read_tool.qualified_name,
            "arguments": {},
            "permission": "read",
            "schema_sha256": read_tool.schema_sha256,
        },
        idempotency_key=journal_call_id,
        internal=True,
    )
    expected_result = {"status": "ok", "trust": "untrusted_mcp_output", "content": []}
    if result_saved:
        scoped.record_tool_result(run_id, parent, journal_call_id, expected_result, internal=True)

    with store.connection() as connection:
        connection.execute("UPDATE task_leases SET expires_at='2000-01-01T00:00:00+00:00'")
    assert tasks.recover_expired(run_id, parent) == ["read"]
    summary = tasks.recovery_summary(run_id, "read")
    action = next(
        item
        for item in summary["recoverable_task_actions"]
        if item["model_call_id"] == model_call_id
    )
    assert action["tool_name"] == "mcp.call"
    assert action["mcp_tool"] == read_tool.qualified_name
    assert action["state"] == ("completed" if result_saved else "intended")
    from xaa.api.contracts import TaskRecoverySummary

    TaskRecoverySummary.model_validate(summary)

    tasks.record_recovered_task_action_result(
        run_id, parent, "read", model_call_id, journal_call_id
    )
    attached = next(
        event
        for event in store.list_events(run_id)
        if event["event_type"] == "task.tool.result"
        and event["payload"].get("call_id") == model_call_id
    )
    if result_saved:
        assert attached["payload"]["result"] == expected_result
    else:
        assert attached["payload"]["result"]["error"]["code"] == "interrupted_read"
        assert (
            "no previous contents are assumed" in attached["payload"]["result"]["error"]["message"]
        )
        assert not store.unresolved_tool_calls(run_id)


def test_lost_specialist_browser_screenshot_result_recovers_with_artifact(workspace_tmp_path):
    import hashlib

    from xaa.storage.runs import TaskReadScope

    store = RunStore(workspace_tmp_path / "browser-screenshot-recovery.sqlite3")
    run_id = store.create_run(
        objective="Capture an approved page",
        acceptance_criteria=[],
        workspace=str(workspace_tmp_path),
        mode="observe",
        model="fixture",
        approved_browser=True,
        approved_web_hosts=["example.com"],
    )["id"]
    parent = store.acquire_lease(run_id, "parent")
    tasks = TaskStore(store)
    tasks.save_plan(
        run_id,
        parent,
        [
            TaskDefinition(
                id="research",
                objective="Capture the approved page",
                permissions=("workspace.read", "web.browser.read"),
            )
        ],
    )
    claim = tasks.claim_ready(run_id, parent)
    assert claim is not None
    model_call_id = "browser-screenshot-call"
    tasks.record_read_worker_event(
        run_id,
        parent,
        "research",
        claim["token"],
        "task.model.message",
        {
            "task_id": "research",
            "message": {
                "role": "assistant",
                "tool_calls": [
                    {
                        "id": model_call_id,
                        "type": "function",
                        "function": {
                            "name": "browser_run",
                            "arguments": '{"url":"https://example.com/","screenshot":true}',
                        },
                    }
                ],
            },
        },
    )
    journal_call_id = (
        "taskfs-" + hashlib.sha256(f"{run_id}:research:{model_call_id}".encode()).hexdigest()
    )
    scoped = RunStore(
        store.path,
        task_scope=TaskReadScope(run_id, parent, "research", claim["token"]),
        internal_tools=True,
    )
    assert scoped.record_tool_intent(
        run_id,
        parent,
        call_id=journal_call_id,
        tool="browser.run",
        version="1",
        arguments={"url": "https://example.com/", "screenshot": True},
        idempotency_key=journal_call_id,
        internal=True,
    )
    artifact_root = store.path.parent / "artifacts"
    artifact_root.mkdir(exist_ok=True)
    screenshot_bytes = b"png"
    filename = "specialist-screenshot.png"
    (artifact_root / filename).write_bytes(screenshot_bytes)
    artifact = scoped.register_artifact(
        run_id,
        parent,
        filename,
        provenance="browser.screenshot:untrusted_web_content",
        media_type="image/png",
    )
    expected_result = {
        "status": "ok",
        "trust": "untrusted_web_content",
        "screenshot_artifact": artifact,
    }
    scoped.record_tool_result(run_id, parent, journal_call_id, expected_result, internal=True)

    with store.connection() as connection:
        connection.execute("UPDATE task_leases SET expires_at='2000-01-01T00:00:00+00:00'")
    assert tasks.recover_expired(run_id, parent) == ["research"]
    summary = tasks.recovery_summary(run_id, "research")
    action = next(
        item
        for item in summary["recoverable_task_actions"]
        if item["model_call_id"] == model_call_id
    )
    assert action["tool_name"] == "browser.run"
    assert action["state"] == "completed"
    tasks.record_recovered_task_action_result(
        run_id, parent, "research", model_call_id, journal_call_id
    )
    attached = next(
        event
        for event in store.list_events(run_id)
        if event["event_type"] == "task.tool.result"
        and event["payload"].get("call_id") == model_call_id
    )
    assert attached["payload"]["result"]["screenshot_artifact"] == artifact


def test_lost_worker_cannot_resume_after_specialist_time_budget_is_exhausted(workspace_tmp_path):
    runs = RunStore(workspace_tmp_path / "task-time-budget.sqlite3")
    run_id = runs.create_run(
        objective="Plan",
        acceptance_criteria=[],
        workspace=None,
        mode="observe",
        model="fixture",
        max_iterations=8,
    )["id"]
    parent = runs.acquire_lease(run_id, "parent")
    tasks = TaskStore(runs)
    tasks.save_plan(
        run_id,
        parent,
        [TaskDefinition(id="read", objective="Read evidence", max_seconds=1)],
    )
    tasks.claim_ready(run_id, parent)
    with runs.connection() as connection:
        runs.record_event(
            connection,
            run_id,
            "task.model.message",
            {
                "task_id": "read",
                "inference_id": "prior-empty-message",
                "message": {"role": "assistant", "content": ""},
                "usage": None,
            },
        )
        connection.execute(
            "UPDATE run_events SET created_at=? WHERE run_id=? AND event_type='task.claimed'",
            ((datetime.now(UTC) - timedelta(seconds=10)).isoformat(), run_id),
        )
        connection.execute("UPDATE task_leases SET expires_at='2000-01-01T00:00:00+00:00'")
    assert tasks.recover_expired(run_id, parent) == ["read"]
    assert tasks.recovery_summary(run_id, "read")["safe_to_resume"] is False


def test_lost_worker_cannot_resume_when_shared_run_budget_is_exhausted(workspace_tmp_path):
    runs = RunStore(workspace_tmp_path / "exhausted-recovery.sqlite3")
    run_id = runs.create_run(
        objective="Plan",
        acceptance_criteria=[],
        workspace=None,
        mode="observe",
        model="fixture",
        max_iterations=1,
        max_total_tokens=1,
    )["id"]
    parent = runs.acquire_lease(run_id, "parent")
    tasks = TaskStore(runs)
    tasks.save_plan(
        run_id,
        parent,
        [TaskDefinition(id="read", objective="Read evidence", max_iterations=1)],
    )
    tasks.claim_ready(run_id, parent)
    with runs.connection() as connection:
        runs.record_event(
            connection,
            run_id,
            "task.inference.started",
            {"task_id": "read", "inference_id": "inference-complete"},
        )
        runs.record_event(
            connection,
            run_id,
            "task.model.message",
            {
                "task_id": "read",
                "inference_id": "inference-complete",
                "message": {"role": "assistant", "content": ""},
                "usage": {"prompt_tokens": 1, "completion_tokens": 0, "total_tokens": 1},
            },
        )
        connection.execute("UPDATE task_leases SET expires_at='2000-01-01T00:00:00+00:00'")
    assert tasks.recover_expired(run_id, parent) == ["read"]
    summary = tasks.recovery_summary(run_id, "read")
    assert summary["safe_to_resume"] is False
    with pytest.raises(ValueError, match="Review the saved candidate"):
        tasks.resolve_lost_worker(run_id, parent, "read", "resume")


def test_lost_worker_cannot_restart_unmeasured_inference_with_shared_token_budget(
    workspace_tmp_path,
):
    runs = RunStore(workspace_tmp_path / "unmeasured-recovery.sqlite3")
    run_id = runs.create_run(
        objective="Plan",
        acceptance_criteria=[],
        workspace=None,
        mode="observe",
        model="fixture",
        max_iterations=8,
        max_total_tokens=100,
    )["id"]
    parent = runs.acquire_lease(run_id, "parent")
    tasks = TaskStore(runs)
    tasks.save_plan(run_id, parent, [TaskDefinition(id="read", objective="Read evidence")])
    tasks.claim_ready(run_id, parent)
    with runs.connection() as connection:
        runs.record_event(
            connection,
            run_id,
            "task.inference.started",
            {"task_id": "read", "inference_id": "unmeasured-attempt"},
        )
        connection.execute("UPDATE task_leases SET expires_at='2000-01-01T00:00:00+00:00'")
    assert tasks.recover_expired(run_id, parent) == ["read"]
    summary = tasks.recovery_summary(run_id, "read")
    assert summary["safe_to_resume"] is False
    assert summary["resume_from_start"] is False


def test_clean_lost_worker_can_be_requeued_from_assignment(workspace_tmp_path):
    runs = RunStore(workspace_tmp_path / "clean-restart-recovery.sqlite3")
    run_id = runs.create_run(
        objective="Plan",
        acceptance_criteria=[],
        workspace=None,
        mode="observe",
        model="fixture",
    )["id"]
    parent = runs.acquire_lease(run_id, "parent")
    runs.transition(run_id, RunState.PLANNING, owner=parent)
    tasks = TaskStore(runs)
    tasks.save_plan(run_id, parent, [TaskDefinition(id="read", objective="Read evidence")])
    tasks.claim_ready(run_id, parent)
    with runs.connection() as connection:
        connection.execute(
            "UPDATE runs SET lease_expires_at='2000-01-01T00:00:00+00:00' WHERE id=?", (run_id,)
        )

    reopened = RunStore(runs.path)
    assert reopened.recover_abandoned_runs() == []
    recovered_tasks = TaskStore(reopened)
    summary = recovered_tasks.recovery_summary(run_id, "read")
    assert summary["resume_from_start"] is True
    owner = reopened.acquire_blocked_run_recovery(run_id, "local-user-task-recovery")
    assert owner is not None
    recovered_tasks.resolve_lost_worker(run_id, owner, "read", "resume")

    assert reopened.get_run(run_id)["state"] == "queued"
    assert recovered_tasks.records(run_id)[0]["status"] == "queued"
    decision = next(
        event
        for event in reversed(reopened.list_events(run_id))
        if event["event_type"] == "task.recovery_decided"
    )
    assert decision["payload"]["decision"] == "resume"
    assert decision["payload"]["evidence"]["resume_from_start"] is True


@pytest.mark.parametrize("exhausted_limit", ["iterations", "tokens"])
def test_lost_worker_cannot_resume_when_specialist_budget_is_exhausted(
    workspace_tmp_path, exhausted_limit
):
    runs = RunStore(workspace_tmp_path / f"task-budget-{exhausted_limit}.sqlite3")
    run_id = runs.create_run(
        objective="Plan",
        acceptance_criteria=[],
        workspace=None,
        mode="observe",
        model="fixture",
        max_iterations=8,
        max_total_tokens=8,
    )["id"]
    parent = runs.acquire_lease(run_id, "parent")
    tasks = TaskStore(runs)
    budgets = {"max_iterations": 1 if exhausted_limit == "iterations" else 4}
    if exhausted_limit == "tokens":
        budgets["max_total_tokens"] = 1
    tasks.save_plan(
        run_id,
        parent,
        [TaskDefinition(id="read", objective="Read evidence", **budgets)],
    )
    tasks.claim_ready(run_id, parent)
    with runs.connection() as connection:
        runs.record_event(
            connection,
            run_id,
            "task.inference.started",
            {"task_id": "read", "inference_id": "task-budget-inference"},
        )
        runs.record_event(
            connection,
            run_id,
            "task.model.message",
            {
                "task_id": "read",
                "inference_id": "task-budget-inference",
                "message": {"role": "assistant", "content": ""},
                "usage": {"prompt_tokens": 1, "completion_tokens": 0, "total_tokens": 1},
            },
        )
        connection.execute("UPDATE task_leases SET expires_at='2000-01-01T00:00:00+00:00'")
    assert tasks.recover_expired(run_id, parent) == ["read"]
    assert tasks.recovery_summary(run_id, "read")["safe_to_resume"] is False


def test_lost_worker_pending_tool_call_cannot_be_resumed(workspace_tmp_path):
    runs = RunStore(workspace_tmp_path / "uncertain-recovery.sqlite3")
    run_id = runs.create_run(
        objective="Plan",
        acceptance_criteria=[],
        workspace=None,
        mode="observe",
        model="fixture",
        max_iterations=12,
    )["id"]
    parent = runs.acquire_lease(run_id, "parent")
    tasks = TaskStore(runs)
    tasks.save_plan(run_id, parent, [TaskDefinition(id="read", objective="Read evidence")])
    tasks.claim_ready(run_id, parent)
    with runs.connection() as connection:
        runs.record_event(
            connection,
            run_id,
            "task.model.message",
            {
                "task_id": "read",
                "inference_id": "earlier",
                "message": {"role": "assistant", "content": "An earlier answer."},
                "usage": None,
            },
        )
        runs.record_event(
            connection,
            run_id,
            "task.model.message",
            {
                "task_id": "read",
                "inference_id": "inference-1",
                "message": {
                    "role": "assistant",
                    "tool_calls": [
                        {
                            "id": "call-1",
                            "type": "function",
                            "function": {
                                "name": "workspace_read_file",
                                "arguments": '{"path":"README.md"}',
                            },
                        },
                        {
                            "id": "call-1",
                            "type": "function",
                            "function": {
                                "name": "workspace_read_file",
                                "arguments": '{"path":"README.md"}',
                            },
                        },
                    ],
                },
                "usage": None,
            },
        )
        runs.record_event(
            connection,
            run_id,
            "task.tool.result",
            {
                "task_id": "read",
                "call_id": "call-1",
                "journal_id": "read-1",
                "result": {"text": "done"},
            },
        )
        connection.execute("UPDATE task_leases SET expires_at='2000-01-01T00:00:00+00:00'")
    assert tasks.recover_expired(run_id, parent) == ["read"]
    summary = tasks.recovery_summary(run_id, "read")
    assert summary["safe_to_resume"] is False
    assert summary["candidate_reviewable"] is False
    assert summary["pending_model_tool_calls"] == [
        {"call_id": "call-1", "name": "workspace_read_file"}
    ]
    with pytest.raises(ValueError, match="Review the saved candidate"):
        tasks.resolve_lost_worker(run_id, parent, "read", "resume")


def test_lost_worker_final_candidate_enters_existing_review_state(workspace_tmp_path):
    runs = RunStore(workspace_tmp_path / "candidate-recovery.sqlite3")
    run_id = runs.create_run(
        objective="Plan",
        acceptance_criteria=["Report evidence"],
        workspace=None,
        mode="observe",
        model="fixture",
        max_iterations=12,
    )["id"]
    parent = runs.acquire_lease(run_id, "parent")
    tasks = TaskStore(runs)
    tasks.save_plan(
        run_id,
        parent,
        [
            TaskDefinition(
                id="read", objective="Read evidence", acceptance_criteria=["Report evidence"]
            )
        ],
    )
    tasks.claim_ready(run_id, parent)
    with runs.connection() as connection:
        runs.record_event(
            connection,
            run_id,
            "task.model.message",
            {
                "task_id": "read",
                "inference_id": "inference-1",
                "message": {"role": "assistant", "content": "The file says hello."},
                "usage": {"prompt_tokens": 8, "completion_tokens": 4, "total_tokens": 12},
            },
        )
        connection.execute("UPDATE task_leases SET expires_at='2000-01-01T00:00:00+00:00'")
    assert tasks.recover_expired(run_id, parent) == ["read"]
    assert tasks.recovery_summary(run_id, "read")["candidate_reviewable"] is True
    tasks.resolve_lost_worker(run_id, parent, "read", "review_candidate")
    recovered = next(row for row in tasks.records(run_id) if row["local_id"] == "read")
    assert recovered["status"] == "verifying"
    assert json.loads(recovered["result"]) == {"candidate": "The file says hello."}


def test_running_specialist_can_atomically_add_review_gated_subtasks(workspace_tmp_path):
    runs = RunStore(workspace_tmp_path / "dynamic-delegation.sqlite3")
    run_id = runs.create_run(
        objective="Delegate new work discovered during execution",
        acceptance_criteria=[],
        workspace=str(workspace_tmp_path),
        mode="workspace",
        model="fixture",
        max_iterations=8,
    )["id"]
    parent = runs.acquire_lease(run_id, "coordinator")
    tasks = TaskStore(runs)
    tasks.save_plan(
        run_id,
        parent,
        [
            TaskDefinition(
                id="lead",
                objective="Inspect the assignment and delegate independent work",
                max_iterations=4,
                max_seconds=300,
            )
        ],
    )
    claim = tasks.claim_ready(run_id, parent)
    assert claim is not None

    result = tasks.delegate_subtasks(
        run_id,
        parent,
        "lead",
        claim["token"],
        "delegate-call",
        "The work needs independent source inspection before aggregation.",
        [
            TaskDefinition(
                id="source-check",
                objective="Inspect the source evidence",
                acceptance_criteria=["Record the source evidence"],
                expected_outputs=["A source evidence summary"],
                max_iterations=2,
                max_seconds=100,
            )
        ],
    )

    assert result == {
        "status": "delegated",
        "parent_task_id": "lead",
        "subtask_ids": ["source-check"],
        "owner_review_required": True,
        "parent_state": "queued_until_subtasks_are_owner_reviewed",
    }
    rows = {row["local_id"]: row for row in tasks.records(run_id)}
    assert rows["lead"]["status"] == "queued"
    assert rows["source-check"]["status"] == "queued"
    assert rows["source-check"]["parent_id"] == "lead"
    assert tasks.readiness(run_id)[0] == ["source-check"]
    child_claim = tasks.claim_ready(run_id, parent)
    assert child_claim is not None and child_claim["task"]["local_id"] == "source-check"
    with runs.connection() as connection:
        tool = connection.execute(
            "SELECT tool_name,state,result FROM tool_calls WHERE provider_call_id=?",
            ("delegate-call",),
        ).fetchone()
    assert tool["tool_name"] == "task.delegate_subtasks"
    assert tool["state"] == "completed"
    assert json.loads(tool["result"]) == result
    assert not runs.unresolved_tool_calls(run_id)


def test_dynamic_delegation_cannot_expand_permissions_or_leave_partial_tasks(workspace_tmp_path):
    runs = RunStore(workspace_tmp_path / "dynamic-delegation-scope.sqlite3")
    run_id = runs.create_run(
        objective="Keep delegated work within saved authority",
        acceptance_criteria=[],
        workspace=str(workspace_tmp_path),
        mode="observe",
        model="fixture",
    )["id"]
    parent = runs.acquire_lease(run_id, "coordinator")
    tasks = TaskStore(runs)
    tasks.save_plan(
        run_id,
        parent,
        [TaskDefinition(id="lead", objective="Delegate read-only work", max_seconds=300)],
    )
    claim = tasks.claim_ready(run_id, parent)
    assert claim is not None

    with pytest.raises(PermissionError, match="broaden"):
        tasks.delegate_subtasks(
            run_id,
            parent,
            "lead",
            claim["token"],
            "invalid-delegate-call",
            "Attempt to broaden the saved grant",
            [
                TaskDefinition(
                    id="unauthorized",
                    objective="Write outside the read-only task scope",
                    permissions=("workspace.read", "workspace.write"),
                    max_iterations=1,
                    max_seconds=60,
                )
            ],
        )

    assert [row["local_id"] for row in tasks.records(run_id)] == ["lead"]
    assert tasks.records(run_id)[0]["status"] == "running"
    with runs.connection() as connection:
        assert (
            connection.execute(
                "SELECT COUNT(*) FROM tool_calls WHERE run_id=? AND provider_call_id=?",
                (run_id, "invalid-delegate-call"),
            ).fetchone()[0]
            == 0
        )


def test_expired_specialist_lease_cannot_extend_task_graph(workspace_tmp_path):
    runs = RunStore(workspace_tmp_path / "dynamic-delegation-expired-lease.sqlite3")
    run_id = runs.create_run(
        objective="Fence dynamic delegation after a specialist lease expires",
        acceptance_criteria=[],
        workspace=str(workspace_tmp_path),
        mode="workspace",
        model="fixture",
        max_iterations=8,
    )["id"]
    parent = runs.acquire_lease(run_id, "coordinator")
    tasks = TaskStore(runs)
    tasks.save_plan(
        run_id,
        parent,
        [TaskDefinition(id="lead", objective="Delegate a follow-up", max_seconds=300)],
    )
    claim = tasks.claim_ready(run_id, parent)
    assert claim is not None
    with runs.connection() as connection:
        connection.execute(
            "UPDATE task_leases SET expires_at='2000-01-01T00:00:00+00:00' WHERE task_id=?",
            (f"{run_id}:lead",),
        )

    with pytest.raises(PermissionError, match="saved workspace/read authority"):
        tasks.delegate_subtasks(
            run_id,
            parent,
            "lead",
            claim["token"],
            "expired-delegate-call",
            "Attempt to extend the plan after the task lease expires",
            [
                TaskDefinition(
                    id="follow-up",
                    objective="Review the lead task",
                    max_iterations=1,
                    max_seconds=30,
                )
            ],
        )

    assert [row["local_id"] for row in tasks.records(run_id)] == ["lead"]
    with runs.connection() as connection:
        assert (
            connection.execute(
                "SELECT COUNT(*) FROM tool_calls WHERE run_id=? AND provider_call_id=?",
                (run_id, "expired-delegate-call"),
            ).fetchone()[0]
            == 0
        )


@pytest.mark.parametrize(
    "exact_reservations,expected_error",
    [(True, "shared token budget"), (False, "usage is unmeasured")],
)
def test_dynamic_delegation_accounts_for_shared_inference_holds(
    workspace_tmp_path, exact_reservations, expected_error
):
    runs = RunStore(workspace_tmp_path / "dynamic-delegation-token-holds.sqlite3")
    run_id = runs.create_run(
        objective="Keep dynamically delegated work within the aggregate token budget",
        acceptance_criteria=[],
        workspace=None,
        mode="observe",
        model="fixture",
        max_iterations=20,
        max_seconds=1000,
        max_total_tokens=100,
        pre_inference_token_reservations=exact_reservations,
    )["id"]
    parent = runs.acquire_lease(run_id, "coordinator")
    runs.append_worker_event(
        run_id,
        parent,
        "diagnostic.inference.completed",
        {
            "inference_id": "planning-diagnostic",
            "usage": {"prompt_tokens": 30, "completion_tokens": 10, "total_tokens": 40},
        },
    )
    tasks = TaskStore(runs)
    tasks.save_plan(
        run_id,
        parent,
        [
            TaskDefinition(id="lead", objective="Delegate a review", max_total_tokens=30),
            TaskDefinition(id="sibling", objective="Inspect independently", max_total_tokens=30),
        ],
    )
    claims = {
        claim["task"]["local_id"]: claim
        for claim in (tasks.claim_ready(run_id, parent), tasks.claim_ready(run_id, parent))
        if claim is not None
    }
    assert set(claims) == {"lead", "sibling"}
    for local_id, claim in claims.items():
        inference_id = tasks.reserve_inference(run_id, parent, local_id, claim["token"])
        if exact_reservations:
            tasks.reserve_tokens(
                run_id,
                parent,
                inference_id,
                prompt_tokens=5,
                output_tokens=5,
                task_id=local_id,
                task_token=claim["token"],
            )

    with pytest.raises(ValueError, match=expected_error):
        tasks.delegate_subtasks(
            run_id,
            parent,
            "lead",
            claims["lead"]["token"],
            "delegate-token-budget-call",
            "Reserve one more token for a child review",
            [
                TaskDefinition(
                    id="review",
                    objective="Review the independent inspection",
                    max_total_tokens=1,
                )
            ],
        )

    assert {row["local_id"] for row in tasks.records(run_id)} == {"lead", "sibling"}
    assert not runs.unresolved_tool_calls(run_id)


def test_dynamic_delegation_cannot_overbook_shared_time_budget(workspace_tmp_path):
    runs = RunStore(workspace_tmp_path / "dynamic-delegation-time-budget.sqlite3")
    run_id = runs.create_run(
        objective="Keep newly discovered work within remaining shared time",
        acceptance_criteria=[],
        workspace=None,
        mode="observe",
        model="fixture",
        max_iterations=20,
        max_seconds=120,
    )["id"]
    parent = runs.acquire_lease(run_id, "coordinator")
    assert parent
    runs.transition(run_id, RunState.PLANNING, owner=parent)
    tasks = TaskStore(runs)
    tasks.save_plan(
        run_id,
        parent,
        [
            TaskDefinition(id="lead", objective="Inspect and delegate", max_seconds=100),
            TaskDefinition(
                id="sibling", objective="Reserve independent inspection", max_seconds=10
            ),
        ],
    )
    lead = tasks.claim_ready(run_id, parent)
    assert lead is not None
    now = datetime.now(UTC)
    planning_started = (now - timedelta(seconds=50)).isoformat()
    lead_started = (now - timedelta(seconds=40)).isoformat()
    with runs.connection() as connection:
        connection.execute(
            "UPDATE run_events SET created_at=? WHERE run_id=? AND event_type='run.state_changed' "
            "AND json_extract(payload,'$.to')='planning'",
            (planning_started, run_id),
        )
        connection.execute(
            "UPDATE run_events SET created_at=? WHERE run_id=? AND event_type='task.claimed' "
            "AND json_extract(payload,'$.task_id')='lead'",
            (lead_started, run_id),
        )

    with pytest.raises(ValueError, match="shared time budget"):
        tasks.delegate_subtasks(
            run_id,
            parent,
            "lead",
            lead["token"],
            "delegate-time-budget-call",
            "Add one small review that exceeds the remaining run time",
            [
                TaskDefinition(
                    id="review",
                    objective="Review the independent inspection",
                    max_iterations=1,
                    max_seconds=1,
                )
            ],
        )

    assert {row["local_id"] for row in tasks.records(run_id)} == {"lead", "sibling"}
    assert next(row for row in tasks.records(run_id) if row["local_id"] == "lead")["status"] == (
        "running"
    )
    with runs.connection() as connection:
        assert (
            connection.execute(
                "SELECT COUNT(*) FROM tool_calls WHERE run_id=? AND provider_call_id=?",
                (run_id, "delegate-time-budget-call"),
            ).fetchone()[0]
            == 0
        )
