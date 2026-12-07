"""FTS5 index of run objectives and public assistant text; no tool/private metadata."""

import sqlite3


def install_index(connection: sqlite3.Connection) -> None:
    connection.executescript(
        """
        CREATE VIRTUAL TABLE IF NOT EXISTS conversation_fts USING fts5(
            run_id UNINDEXED, source_key UNINDEXED, content,
            tokenize='unicode61 remove_diacritics 2'
        );
        CREATE TRIGGER IF NOT EXISTS conversation_run_insert AFTER INSERT ON runs BEGIN
            INSERT INTO conversation_fts VALUES(new.id,'objective',substr(new.objective,1,65536));
        END;
        CREATE TRIGGER IF NOT EXISTS conversation_run_update AFTER UPDATE OF objective ON runs BEGIN
            DELETE FROM conversation_fts WHERE run_id=old.id AND source_key='objective';
            INSERT INTO conversation_fts VALUES(new.id,'objective',substr(new.objective,1,65536));
        END;
        CREATE TRIGGER IF NOT EXISTS conversation_run_delete AFTER DELETE ON runs BEGIN
            DELETE FROM conversation_fts WHERE run_id=old.id;
        END;
        CREATE TRIGGER IF NOT EXISTS conversation_event_insert AFTER INSERT ON run_events
        WHEN new.event_type IN ('model.message','task.model.message')
             AND json_type(new.payload,'$.message.content')='text' BEGIN
            INSERT INTO conversation_fts VALUES(new.run_id,'event:'||new.sequence,
                substr(json_extract(new.payload,'$.message.content'),1,65536));
        END;
        CREATE TRIGGER IF NOT EXISTS conversation_event_update AFTER UPDATE ON run_events BEGIN
            DELETE FROM conversation_fts WHERE run_id=old.run_id AND source_key='event:'||old.sequence;
            INSERT INTO conversation_fts SELECT new.run_id,'event:'||new.sequence,
                substr(json_extract(new.payload,'$.message.content'),1,65536)
                WHERE new.event_type IN ('model.message','task.model.message')
                AND json_type(new.payload,'$.message.content')='text';
        END;
        CREATE TRIGGER IF NOT EXISTS conversation_event_delete AFTER DELETE ON run_events BEGIN
            DELETE FROM conversation_fts WHERE run_id=old.run_id AND source_key='event:'||old.sequence;
        END;
        """
    )
    # Backfill is transactional and repeatable if an interrupted migration is retried.
    connection.execute("BEGIN IMMEDIATE")
    connection.execute("DELETE FROM conversation_fts")
    connection.execute(
        "INSERT INTO conversation_fts SELECT id,'objective',substr(objective,1,65536) FROM runs"
    )
    connection.execute(
        "INSERT INTO conversation_fts SELECT run_id,'event:'||sequence,"
        "substr(json_extract(payload,'$.message.content'),1,65536) FROM run_events "
        "WHERE event_type IN ('model.message','task.model.message') "
        "AND json_type(payload,'$.message.content')='text'"
    )


def install_cli_session_index(connection: sqlite3.Connection) -> None:
    """Index local session text and public tool names, excluding arguments/results."""
    # Keep these statements inside RunStore's schema transaction. executescript()
    # implicitly commits any open transaction, which would make a process exit
    # during an upgrade leave the schema half-migrated.
    for statement in (
        """CREATE VIRTUAL TABLE IF NOT EXISTS cli_session_fts USING fts5(
            message_id UNINDEXED, session_id UNINDEXED, role UNINDEXED, content,
            tokenize='unicode61 remove_diacritics 2'
        )""",
        """CREATE TABLE IF NOT EXISTS cli_session_search_meta(
            id INTEGER PRIMARY KEY CHECK(id=1), version INTEGER NOT NULL
        )""",
        "INSERT OR IGNORE INTO cli_session_search_meta(id,version) VALUES(1,0)",
    ):
        connection.execute(statement)
    row = connection.execute("SELECT version FROM cli_session_search_meta WHERE id=1").fetchone()
    index_upgrade = row is not None and int(row["version"]) < 3
    if index_upgrade:
        if not connection.in_transaction:
            connection.execute("BEGIN IMMEDIATE")
        for trigger_name in (
            "cli_session_message_insert",
            "cli_session_message_update",
            "cli_session_message_delete",
            "cli_session_archive_insert",
            "cli_session_archive_update",
            "cli_session_archive_delete",
        ):
            connection.execute(f"DROP TRIGGER IF EXISTS {trigger_name}")

    def indexed_content(alias: str) -> str:
        return (
            f"substr(trim(coalesce({alias}.content,'') || ' ' || "
            f"CASE WHEN json_valid({alias}.protocol_data) THEN coalesce(("
            "SELECT group_concat(json_extract(tool_call.value,'$.function.name'),' ') "
            f"FROM json_each({alias}.protocol_data,'$.messages') AS protocol_message, "
            "json_each(protocol_message.value,'$.tool_calls') AS tool_call "
            "WHERE json_extract(protocol_message.value,'$.role')='assistant' "
            "AND json_extract(tool_call.value,'$.function.name') IS NOT NULL"
            "),'') ELSE '' END),1,65536)"
        )

    for statement in (
        f"""CREATE TRIGGER IF NOT EXISTS cli_session_message_insert
        AFTER INSERT ON messages
        WHEN new.role IN ('user','assistant') AND EXISTS (
            SELECT 1 FROM sessions AS s JOIN cli_chat_config AS c ON c.session_id=s.id
            WHERE s.id=new.session_id AND s.channel='cli' AND s.account_id='local-user'
        ) BEGIN
            INSERT INTO cli_session_fts(rowid,message_id,session_id,role,content)
            VALUES(new.rowid,new.id,new.session_id,new.role,{indexed_content("new")});
        END""",
        f"""CREATE TRIGGER IF NOT EXISTS cli_session_message_update
        AFTER UPDATE OF session_id,role,content,protocol_data ON messages BEGIN
            DELETE FROM cli_session_fts WHERE rowid=old.rowid;
            INSERT INTO cli_session_fts(rowid,message_id,session_id,role,content)
            SELECT new.rowid,new.id,new.session_id,new.role,{indexed_content("new")}
            WHERE new.role IN ('user','assistant') AND EXISTS (
                SELECT 1 FROM sessions AS s JOIN cli_chat_config AS c ON c.session_id=s.id
                WHERE s.id=new.session_id AND s.channel='cli' AND s.account_id='local-user'
            );
        END""",
        """CREATE TRIGGER IF NOT EXISTS cli_session_message_delete
        AFTER DELETE ON messages BEGIN
            DELETE FROM cli_session_fts WHERE rowid=old.rowid;
        END""",
        f"""CREATE TRIGGER IF NOT EXISTS cli_session_archive_insert
        AFTER INSERT ON session_message_archive
        WHEN new.role IN ('user','assistant') AND EXISTS (
            SELECT 1 FROM sessions AS s JOIN cli_chat_config AS c ON c.session_id=s.id
            WHERE s.id=new.session_id AND s.channel='cli' AND s.account_id='local-user'
        ) BEGIN
            INSERT INTO cli_session_fts(rowid,message_id,session_id,role,content)
            VALUES(-new.rowid,new.id,new.session_id,new.role,{indexed_content("new")});
        END""",
        f"""CREATE TRIGGER IF NOT EXISTS cli_session_archive_update
        AFTER UPDATE OF session_id,role,content,protocol_data ON session_message_archive BEGIN
            DELETE FROM cli_session_fts WHERE message_id=old.id;
            INSERT INTO cli_session_fts(rowid,message_id,session_id,role,content)
            SELECT -new.rowid,new.id,new.session_id,new.role,{indexed_content("new")}
            WHERE new.role IN ('user','assistant') AND EXISTS (
                SELECT 1 FROM sessions AS s JOIN cli_chat_config AS c ON c.session_id=s.id
                WHERE s.id=new.session_id AND s.channel='cli' AND s.account_id='local-user'
            );
        END""",
        """CREATE TRIGGER IF NOT EXISTS cli_session_archive_delete
        AFTER DELETE ON session_message_archive BEGIN
            DELETE FROM cli_session_fts WHERE message_id=old.id;
        END""",
    ):
        connection.execute(statement)
    if index_upgrade:
        connection.execute("DELETE FROM cli_session_fts")
        connection.execute(
            "INSERT INTO cli_session_fts(rowid,message_id,session_id,role,content) "
            f"SELECT m.rowid,m.id,m.session_id,m.role,{indexed_content('m')} "
            "FROM messages AS m JOIN sessions AS s ON s.id=m.session_id "
            "JOIN cli_chat_config AS c ON c.session_id=s.id "
            "WHERE s.channel='cli' AND s.account_id='local-user' "
            "AND m.role IN ('user','assistant')"
        )
        connection.execute(
            "INSERT INTO cli_session_fts(rowid,message_id,session_id,role,content) "
            f"SELECT -a.rowid,a.id,a.session_id,a.role,{indexed_content('a')} "
            "FROM session_message_archive AS a JOIN sessions AS s ON s.id=a.session_id "
            "JOIN cli_chat_config AS c ON c.session_id=s.id "
            "WHERE s.channel='cli' AND s.account_id='local-user' "
            "AND a.role IN ('user','assistant')"
        )
        connection.execute("UPDATE cli_session_search_meta SET version=3 WHERE id=1")
