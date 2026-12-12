from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta

import pytest
from xaa.runtime.states import RunState
from xaa.storage.runs import InvalidTransition, RunStore, _is_safe_read_intent


def test_candidate_view_schema_upgrade_keeps_prior_read_intents_recoverable() -> None:
    old_arguments = json.dumps({"candidate_id": "a" * 64})
    current_arguments = json.dumps(
        {
            "candidate_id": "a" * 64,
            "file_path": "references/guide.md",
            "file_sha256": "b" * 64,
        }
    )

    assert _is_safe_read_intent("procedure.candidate_view", "1", old_arguments)
    assert _is_safe_read_intent("procedure.candidate_view", "2", current_arguments)


def test_run_start_time_uses_first_planning_event_not_queue_creation(workspace_tmp_path) -> None:
    store = RunStore(workspace_tmp_path / "runs.sqlite3")
    run = store.create_run(
        objective="Wait in queue before running",
        acceptance_criteria=[],
        workspace=None,
        mode="observe",
        model="fixture/model",
    )
    queued_at = (datetime.now(UTC) - timedelta(minutes=5)).isoformat()
    with store.connection() as connection:
        connection.execute("UPDATE runs SET created_at=? WHERE id=?", (queued_at, run["id"]))

    queued = store.get_run(run["id"])
    assert queued is not None
    assert queued["started_at"] is None

    store.transition(run["id"], RunState.PLANNING)
    planning_event = next(
        event
        for event in store.list_events(run["id"])
        if event["event_type"] == "run.state_changed"
        and event["payload"].get("to") == RunState.PLANNING.value
    )
    started = store.get_run(run["id"])
    assert started is not None
    assert started["started_at"] == planning_event["created_at"]
    assert started["started_at"] != started["created_at"]

    store.transition(run["id"], RunState.RUNNING)
    store.transition(run["id"], RunState.VERIFYING)
    continued = store.get_run(run["id"])
    assert continued is not None
    assert continued["started_at"] == planning_event["created_at"]


def test_active_run_time_excludes_owner_clarification_wait(workspace_tmp_path) -> None:
    store = RunStore(workspace_tmp_path / "active-run-time.sqlite3")
    run = store.create_run(
        objective="Wait for an owner answer without spending the run budget",
        acceptance_criteria=[],
        workspace=None,
        mode="observe",
        model="fixture/model",
    )
    store.transition(run["id"], RunState.PLANNING)
    store.transition(run["id"], RunState.RUNNING)
    store.transition(run["id"], RunState.WAITING_FOR_APPROVAL)
    store.transition(run["id"], RunState.QUEUED)
    store.transition(run["id"], RunState.PLANNING)

    start = datetime.now(UTC) - timedelta(hours=2, seconds=20)
    active_timestamps = [
        start,
        start + timedelta(seconds=10),
        start + timedelta(seconds=20),
        start + timedelta(hours=2),
        start + timedelta(hours=2, seconds=10),
    ]
    with store.connection() as connection:
        rows = connection.execute(
            "SELECT sequence FROM run_events WHERE run_id=? AND event_type='run.state_changed' "
            "ORDER BY sequence",
            (run["id"],),
        ).fetchall()
        assert len(rows) == len(active_timestamps)
        for row, changed_at in zip(rows, active_timestamps, strict=True):
            connection.execute(
                "UPDATE run_events SET created_at=? WHERE run_id=? AND sequence=?",
                (changed_at.isoformat(), run["id"], row["sequence"]),
            )

    assert 20 <= store.active_run_seconds(run["id"]) < 120


def test_run_state_and_events_survive_store_reopen(workspace_tmp_path) -> None:
    database = workspace_tmp_path / "runs.sqlite3"
    store = RunStore(database)
    run = store.create_run(
        objective="Summarize a fixture",
        acceptance_criteria=["Include the key result"],
        workspace=None,
        mode="observe",
        model="fixture/model",
    )
    run_id = run["id"]
    assert run["state"] == RunState.QUEUED

    store.transition(run_id, RunState.PLANNING)
    store.transition(run_id, RunState.RUNNING)
    store.transition(run_id, RunState.PAUSED)

    recovered = RunStore(database)
    assert recovered.get_run(run_id)["state"] == RunState.PAUSED
    recovered.transition(run_id, RunState.QUEUED)
    events = recovered.list_events(run_id)
    assert [event["sequence"] for event in events] == [1, 2, 3, 4, 5]
    assert events[-1]["payload"]["to"] == RunState.QUEUED


def test_terminal_state_cannot_resume(workspace_tmp_path) -> None:
    store = RunStore(workspace_tmp_path / "runs.sqlite3")
    run = store.create_run(
        objective="Task",
        acceptance_criteria=[],
        workspace=None,
        mode="observe",
        model=None,
    )
    store.transition(run["id"], RunState.CANCELLED)
    with pytest.raises(InvalidTransition):
        store.transition(run["id"], RunState.QUEUED)
