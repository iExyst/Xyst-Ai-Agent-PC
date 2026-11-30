from xaa.storage.runs import RunStore


def test_every_run_store_connection_uses_full_synchronous_wal(workspace_tmp_path):
    store = RunStore(workspace_tmp_path / "durability.sqlite3")

    with store.connection() as connection:
        assert connection.execute("PRAGMA journal_mode").fetchone()[0].lower() == "wal"
        # SQLite reports FULL as numeric value 2.
        assert connection.execute("PRAGMA synchronous").fetchone()[0] == 2

