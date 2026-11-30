import multiprocessing
import os
import sqlite3
from pathlib import Path

from xaa.runtime.states import RunState
from xaa.storage.runs import RunStore


def _commit_intent_then_exit(database: str, run_id: str) -> None:
    store = RunStore(Path(database))
    token = store.acquire_lease(run_id, "abrupt-worker")
    assert token
    store.transition(run_id, RunState.PLANNING, owner=token)
    store.record_tool_intent(
        run_id,
        token,
        call_id="external-send-1",
        tool="external.send",
        version="1",
        arguments={"destination": "fixture", "message": "one send"},
        idempotency_key="external-send-1",
    )
    # Simulate abrupt worker termination after the intent commit, without
    # releasing its lease or running normal Python shutdown handlers.
    os._exit(0)


def _hold_partial_run_update(database: str, run_id: str, ready) -> None:
    connection = sqlite3.connect(database, timeout=10)
    try:
        connection.execute("BEGIN IMMEDIATE")
        connection.execute("UPDATE runs SET state='completed' WHERE id=?", (run_id,))
        sequence = connection.execute(
            "SELECT COALESCE(MAX(sequence), 0) + 1 FROM run_events WHERE run_id=?", (run_id,)
        ).fetchone()[0]
        connection.execute(
            "INSERT INTO run_events(run_id,sequence,event_type,payload,created_at) "
            "VALUES(?,?, 'test.uncommitted', '{}', '2026-11-29T00:00:00+00:00')",
            (run_id, sequence),
        )
        ready.set()
        ready.wait(30)
    finally:
        connection.close()


def test_every_run_store_connection_uses_full_synchronous_wal(workspace_tmp_path):
    store = RunStore(workspace_tmp_path / "durability.sqlite3")

    with store.connection() as connection:
        assert connection.execute("PRAGMA journal_mode").fetchone()[0].lower() == "wal"
        # SQLite reports FULL as numeric value 2.
        assert connection.execute("PRAGMA synchronous").fetchone()[0] == 2


def test_committed_external_intent_survives_abrupt_worker_exit(workspace_tmp_path):
    database = workspace_tmp_path / "abrupt-worker.sqlite3"
    store = RunStore(database)
    run_id = store.create_run(
        objective="Recover an interrupted external write",
        acceptance_criteria=[],
        workspace=None,
        mode="observe",
        model=None,
    )["id"]

    worker = multiprocessing.get_context("spawn").Process(
        target=_commit_intent_then_exit, args=(str(database), run_id)
    )
    worker.start()
    worker.join(timeout=20)
    if worker.is_alive():
        worker.terminate()
        worker.join(timeout=5)
        raise AssertionError("Abrupt-exit worker did not finish.")
    assert worker.exitcode == 0

    reopened = RunStore(database)
    unresolved = reopened.unresolved_tool_calls(run_id)
    assert len(unresolved) == 1
    assert unresolved[0]["tool_name"] == "external.send"
    assert reopened.get_run(run_id)["state"] == "planning"
    connection = sqlite3.connect(database)
    try:
        with connection:
            connection.execute(
                "UPDATE runs SET lease_expires_at = ? WHERE id = ?",
                ("2000-01-01T00:00:00+00:00", run_id),
            )
        assert connection.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
    finally:
        connection.close()

    assert reopened.recover_abandoned_runs() == []
    assert reopened.get_run(run_id)["state"] == "blocked"
    assert len(reopened.unresolved_tool_calls(run_id)) == 1
    assert reopened.list_events(run_id)[-1]["event_type"] == "run.recovered"


def test_killed_uncommitted_run_transition_rolls_back_as_one_transaction(workspace_tmp_path):
    database = workspace_tmp_path / "uncommitted-worker.sqlite3"
    store = RunStore(database)
    run_id = store.create_run(
        objective="Recover a transaction interrupted before commit",
        acceptance_criteria=[],
        workspace=None,
        mode="observe",
        model=None,
    )["id"]
    token = store.acquire_lease(run_id, "setup")
    assert token
    store.transition(run_id, RunState.PLANNING, owner=token)
    store.release_lease(run_id, token)

    context = multiprocessing.get_context("spawn")
    ready = context.Event()
    worker = context.Process(target=_hold_partial_run_update, args=(str(database), run_id, ready))
    worker.start()
    try:
        assert ready.wait(15), "Worker never opened its uncommitted transaction."
        worker.terminate()
        worker.join(timeout=10)
        assert not worker.is_alive()
        assert worker.exitcode is not None and worker.exitcode != 0
    finally:
        if worker.is_alive():
            worker.kill()
            worker.join(timeout=5)

    reopened = RunStore(database)
    assert reopened.get_run(run_id)["state"] == "planning"
    assert all(event["event_type"] != "test.uncommitted" for event in reopened.list_events(run_id))
    connection = sqlite3.connect(database)
    try:
        assert connection.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
    finally:
        connection.close()
    assert reopened.recover_abandoned_runs() == []
    assert reopened.get_run(run_id)["state"] == "queued"
