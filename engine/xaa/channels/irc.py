"""TLS and SASL authenticated IRC text channel with durable message handling."""

from __future__ import annotations

import asyncio
import base64
import hashlib
import json
import logging
import re
import ssl
from collections.abc import Callable
from dataclasses import dataclass
from ipaddress import ip_address
from typing import cast
from uuid import uuid4

from xaa.credentials import CredentialStore
from xaa.runtime.states import RunState
from xaa.storage.runs import RunStore, utc_now

logger = logging.getLogger(__name__)

MAX_IRC_LINE_BYTES = 512
MAX_IRC_MESSAGE_BYTES = 4096
MAX_IRC_REPLY_BYTES = 16 * 1024
_ACCOUNT = re.compile(r"[A-Za-z0-9_.-]{1,64}\Z")
_HOST_LABEL = re.compile(r"[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?\Z")
_NICK = re.compile(r"[A-Za-z_\[\]\\`^{}|][A-Za-z0-9_\[\]\\`^{}|-]{0,29}\Z")
_CHANNEL = re.compile(r"[#&+!][^\x00\x07\r\n ,:]{1,63}\Z")
_MSGID = re.compile(r"[^\x00-\x20\x7f]{1,128}\Z")


@dataclass(frozen=True)
class IrcConfig:
    server: str
    port: int
    nickname: str
    sasl_account: str
    sasl_password: str
    channels: tuple[str, ...]
    allowed_accounts: frozenset[str]

    @classmethod
    def parse(
        cls,
        server: str,
        port: int,
        nickname: str,
        sasl_account: str,
        sasl_password: str,
        channels: list[str] | tuple[str, ...],
        allowed_accounts: list[str] | tuple[str, ...],
    ) -> IrcConfig:
        host = server.strip().rstrip(".").lower()
        if not host or len(host) > 253 or any(ch in host for ch in "\r\n/@"):
            raise ValueError("IRC server must be a hostname or IP address.")
        try:
            host = host.encode("idna").decode("ascii")
            parsed_ip = ip_address(host.strip("[]"))
        except UnicodeError:
            raise ValueError("IRC server hostname is invalid.") from None
        except ValueError:
            parsed_ip = None
            if any(_HOST_LABEL.fullmatch(label) is None for label in host.split(".")):
                raise ValueError("IRC server hostname is invalid.") from None
        if parsed_ip is not None:
            host = parsed_ip.compressed
        if type(port) is not int or not 1 <= port <= 65535:
            raise ValueError("IRC TLS port must be from 1 through 65535.")
        nick = nickname.strip()
        account = sasl_account.strip()
        password = sasl_password
        if _NICK.fullmatch(nick) is None:
            raise ValueError("IRC nickname is invalid.")
        if _ACCOUNT.fullmatch(account) is None:
            raise ValueError("IRC SASL account is invalid.")
        if (
            not password
            or len(password.encode("utf-8")) > 256
            or any(c in password for c in "\r\n\x00")
        ):
            raise ValueError("IRC SASL password is invalid.")
        normalized_channels = tuple(item.strip() for item in channels)
        if not 1 <= len(normalized_channels) <= 20 or any(
            _CHANNEL.fullmatch(item) is None for item in normalized_channels
        ):
            raise ValueError("Configure between 1 and 20 valid IRC channels.")
        if len({_irc_casefold(item) for item in normalized_channels}) != len(normalized_channels):
            raise ValueError("IRC channel list contains duplicate entries.")
        accounts = frozenset(item.strip().casefold() for item in allowed_accounts)
        if (
            not accounts
            or len(accounts) > 100
            or any(_ACCOUNT.fullmatch(item) is None for item in accounts)
        ):
            raise ValueError("Allowlist at least one and at most 100 valid IRC SASL accounts.")
        if len(accounts) != len({item.strip().casefold() for item in allowed_accounts}):
            raise ValueError("IRC account allowlist contains duplicate entries.")
        config = cls(host, port, nick, account, password, normalized_channels, accounts)
        secret_bytes = json.dumps(
            {
                "server": config.server,
                "port": config.port,
                "nickname": config.nickname,
                "sasl_account": config.sasl_account,
                "sasl_password": config.sasl_password,
                "channels": config.channels,
                "allowed_accounts": sorted(config.allowed_accounts),
            },
            separators=(",", ":"),
        ).encode("utf-8")
        if len(secret_bytes) > 4096:
            raise ValueError("IRC settings exceed the secure credential storage limit.")
        return config

    @classmethod
    def from_secret(cls, value: str) -> IrcConfig:
        try:
            raw: object = json.loads(value)
        except json.JSONDecodeError:
            raise ValueError("Stored IRC settings are invalid.") from None
        if not isinstance(raw, dict):
            raise TypeError("Stored IRC settings are invalid.")
        fields = cast(dict[str, object], raw)
        server, port, nickname = fields.get("server"), fields.get("port"), fields.get("nickname")
        account, password = fields.get("sasl_account"), fields.get("sasl_password")
        channels, allowed = fields.get("channels"), fields.get("allowed_accounts")
        if (
            not isinstance(server, str)
            or type(port) is not int
            or not isinstance(nickname, str)
            or not isinstance(account, str)
            or not isinstance(password, str)
            or not isinstance(channels, list)
            or not isinstance(allowed, list)
        ):
            raise ValueError("Stored IRC settings are invalid.")
        parsed_channels = [item for item in cast(list[object], channels) if isinstance(item, str)]
        parsed_accounts = [item for item in cast(list[object], allowed) if isinstance(item, str)]
        if len(parsed_channels) != len(cast(list[object], channels)) or len(parsed_accounts) != len(
            cast(list[object], allowed)
        ):
            raise ValueError("Stored IRC settings are invalid.")
        return cls.parse(
            server, port, nickname, account, password, parsed_channels, parsed_accounts
        )


@dataclass(frozen=True)
class IrcMessage:
    msgid: str
    account: str
    sender_nick: str
    target: str
    text: str


def _irc_casefold(value: str) -> str:
    return value.lower().translate(str.maketrans({"[": "{", "]": "}", "\\": "|", "^": "~"}))


def _unescape_tag(value: str) -> str:
    replacements = {":": ";", "s": " ", "\\": "\\", "r": "\r", "n": "\n"}
    return re.sub(r"\\([:s\\rn])", lambda match: replacements[match.group(1)], value)


def _parse_capabilities(value: str) -> dict[str, str | None]:
    capabilities: dict[str, str | None] = {}
    for item in value.split():
        name, has_value, capability_value = item.partition("=")
        if name:
            capabilities[name.casefold()] = capability_value if has_value else None
    return capabilities


def parse_irc_message(line: bytes, config: IrcConfig) -> IrcMessage | None:
    """Parse an authenticated PRIVMSG; reject messages without stable server identity."""
    if len(line) > MAX_IRC_LINE_BYTES or not line.endswith(b"\r\n"):
        raise ValueError("IRC line is malformed or exceeds 512 bytes.")
    if b"\x00" in line or b"\r" in line[:-2]:
        raise ValueError("IRC line is malformed or exceeds 512 bytes.")
    try:
        value = line.rstrip(b"\r\n").decode("utf-8", errors="strict")
    except UnicodeDecodeError:
        raise ValueError("IRC line is not valid UTF-8.") from None
    tags: dict[str, str | None] = {}
    if value.startswith("@"):
        tag_part, separator, value = value.partition(" ")
        if not separator:
            raise ValueError("IRC tag line is malformed.")
        for item in tag_part[1:].split(";"):
            key, has_equal, raw = item.partition("=")
            if not key or len(key) > 64:
                raise ValueError("IRC message tag name is invalid.")
            if key in tags:
                raise ValueError("IRC message contains duplicate tags.")
            tags[key] = _unescape_tag(raw) if has_equal else None
    prefix: str | None = None
    if value.startswith(":"):
        prefix, separator, value = value[1:].partition(" ")
        if not separator:
            raise ValueError("IRC prefix line is malformed.")
    command, separator, rest = value.partition(" ")
    if not command:
        return None
    if command.upper() != "PRIVMSG":
        return None
    if prefix is None or not separator:
        raise ValueError("IRC PRIVMSG is missing its sender.")
    sender_nick, bang, _ = prefix.partition("!")
    if not bang or _NICK.fullmatch(sender_nick) is None:
        raise ValueError("IRC PRIVMSG has an invalid sender prefix.")
    target, separator, text = rest.partition(" :")
    if not separator or not target or not text:
        raise ValueError("IRC PRIVMSG has no target or text.")
    account, msgid = tags.get("account"), tags.get("msgid")
    if not isinstance(account, str) or _ACCOUNT.fullmatch(account) is None:
        return None
    if account.casefold() == config.sasl_account.casefold():
        return None
    if _irc_casefold(sender_nick) == _irc_casefold(config.nickname):
        return None
    if account.casefold() not in config.allowed_accounts:
        return None
    if not isinstance(msgid, str) or _MSGID.fullmatch(msgid) is None:
        return None
    if len(text.encode("utf-8")) > MAX_IRC_MESSAGE_BYTES or not text.strip():
        return None
    if _irc_casefold(target) not in {
        *(_irc_casefold(channel) for channel in config.channels),
        _irc_casefold(config.nickname),
    }:
        return None
    return IrcMessage(msgid, account.casefold(), sender_nick, target, text.strip())


def split_irc_privmsg(target: str, text: str) -> list[bytes]:
    """Split a UTF-8 reply into RFC-sized PRIVMSG lines without splitting codepoints."""
    if not target or any(char in target for char in " \r\n\x00,:"):
        raise ValueError("IRC reply target is invalid.")
    if len(text.encode("utf-8")) > MAX_IRC_REPLY_BYTES:
        text = text.encode("utf-8")[:MAX_IRC_REPLY_BYTES].decode("utf-8", errors="ignore")
    prefix = f"PRIVMSG {target} :"
    budget = MAX_IRC_LINE_BYTES - len((prefix + "\r\n").encode("utf-8"))
    chunks: list[str] = []
    current = ""
    for char in text:
        if char in "\r\n\x00":
            char = " "
        if len((current + char).encode("utf-8")) > budget:
            chunks.append(current)
            current = ""
        current += char
    if current:
        chunks.append(current)
    return [(prefix + chunk + "\r\n").encode("utf-8") for chunk in chunks]


class IrcStore:
    """Durable IRC deduplication, channel isolation, and reply reconciliation."""

    def __init__(self, runs: RunStore) -> None:
        self.runs = runs

    @staticmethod
    def account_id(config: IrcConfig) -> str:
        identity = f"{config.server}\0{config.port}\0{config.sasl_account}".encode()
        return hashlib.sha256(identity).hexdigest()

    def accept_message(
        self, config: IrcConfig, message: IrcMessage, model: str | None
    ) -> str | None:
        if message.account not in config.allowed_accounts:
            return None
        account_id = self.account_id(config)
        now = utc_now()
        target_identity = (
            "dm"
            if _irc_casefold(message.target) == _irc_casefold(config.nickname)
            else _irc_casefold(message.target)
        )
        external_identity = f"{message.account}:{target_identity}"
        with self.runs.connection() as connection:
            connection.execute("BEGIN IMMEDIATE")
            inserted = connection.execute(
                "INSERT OR IGNORE INTO irc_messages(account_id,message_id,state,created_at,updated_at) "
                "VALUES(?,?,'processing',?,?)",
                (account_id, message.msgid, now, now),
            ).rowcount
            if inserted != 1:
                return None
            if model is None:
                connection.execute(
                    "UPDATE irc_messages SET state='ignored',updated_at=? WHERE account_id=? AND message_id=?",
                    (now, account_id, message.msgid),
                )
                return None
            binding = connection.execute(
                "SELECT s.id FROM channel_bindings b JOIN sessions s ON s.id=b.session_id "
                "WHERE b.channel='irc' AND b.account_id=? AND b.external_identity=? AND b.authorized=1",
                (account_id, external_identity),
            ).fetchone()
            session_id = str(binding["id"]) if binding else str(uuid4())
            if binding is None:
                connection.execute(
                    "INSERT INTO sessions(id,channel,account_id,title,created_at,updated_at) VALUES(?,?,?,?,?,?)",
                    (
                        session_id,
                        "irc",
                        account_id,
                        f"IRC {message.account} {target_identity}",
                        now,
                        now,
                    ),
                )
                connection.execute(
                    "INSERT INTO channel_bindings(id,channel,account_id,external_identity,session_id,identity_link_id,authorized,created_at) "
                    "VALUES(?, 'irc', ?, ?, ?, NULL, 1, ?)",
                    (str(uuid4()), account_id, external_identity, session_id, now),
                )
            run_id = str(uuid4())
            connection.execute(
                "INSERT INTO runs(id,objective,acceptance_criteria,workspace,mode,model,state,created_at,updated_at) "
                "VALUES(?,?, '[]',NULL,'observe',?,'queued',?,?)",
                (run_id, message.text[:4000], model, now, now),
            )
            connection.execute(
                "INSERT INTO run_limits(run_id,max_iterations,max_seconds) VALUES(?,8,900)",
                (run_id,),
            )
            connection.execute("INSERT INTO run_checks(run_id,checks) VALUES(?,'[]')", (run_id,))
            RunStore.record_event(
                connection,
                run_id,
                "run.created",
                {
                    "channel": "irc",
                    "message_id": message.msgid,
                    "account": message.account,
                    "target": target_identity,
                    "memory_scope": f"channel-session:{session_id}",
                },
            )
            RunStore.record_event(
                connection,
                run_id,
                "message.user",
                {"message": {"role": "user", "content": message.text[:4000]}},
            )
            sequence = connection.execute(
                "SELECT COALESCE(MAX(sequence),0)+1 FROM messages WHERE session_id=?",
                (session_id,),
            ).fetchone()[0]
            connection.execute(
                "INSERT INTO messages(id,session_id,sequence,role,content,created_at) VALUES(?,?,?,'user',?,?)",
                (str(uuid4()), session_id, sequence, message.text[:4000], now),
            )
            connection.execute("UPDATE sessions SET updated_at=? WHERE id=?", (now, session_id))
            connection.execute(
                "UPDATE irc_messages SET session_id=?,run_id=?,reply_target=?,state='queued',delivery_state='pending',updated_at=? "
                "WHERE account_id=? AND message_id=?",
                (
                    session_id,
                    run_id,
                    message.target
                    if _irc_casefold(message.target)
                    in {_irc_casefold(channel) for channel in config.channels}
                    else message.sender_nick,
                    now,
                    account_id,
                    message.msgid,
                ),
            )
            return run_id

    def reconcile_abandoned_sends(self, account_id: str) -> int:
        with self.runs.connection() as connection:
            return connection.execute(
                "UPDATE irc_messages SET delivery_state='unknown',updated_at=? "
                "WHERE account_id=? AND delivery_state='sending'",
                (utc_now(), account_id),
            ).rowcount

    def claim_delivery(self, account_id: str) -> dict[str, str] | None:
        terminal = (
            RunState.COMPLETED.value,
            RunState.FAILED.value,
            RunState.BLOCKED.value,
            RunState.CANCELLED.value,
        )
        with self.runs.connection() as connection:
            connection.execute("BEGIN IMMEDIATE")
            row = connection.execute(
                "SELECT m.message_id,m.reply_target,m.run_id,r.state "
                "FROM irc_messages m JOIN runs r ON r.id=m.run_id "
                "WHERE m.account_id=? AND m.delivery_state='pending' ORDER BY m.created_at LIMIT 1",
                (account_id,),
            ).fetchone()
            if row is None or row["state"] not in terminal:
                return None
            answer = ""
            if row["state"] == RunState.COMPLETED.value:
                result = connection.execute(
                    "SELECT payload FROM run_events WHERE run_id=? AND event_type='model.message' ORDER BY sequence DESC LIMIT 1",
                    (row["run_id"],),
                ).fetchone()
                if result:
                    payload: object = json.loads(result["payload"])
                    payload_map = (
                        cast(dict[str, object], payload) if isinstance(payload, dict) else {}
                    )
                    body = payload_map.get("message")
                    body_map = cast(dict[str, object], body) if isinstance(body, dict) else {}
                    candidate = body_map.get("content")
                    answer = candidate if isinstance(candidate, str) else ""
            if not answer.strip():
                answer = (
                    "Your X.A.A. run needs attention. Please review its status in the desktop app."
                )
            answer = answer.encode("utf-8")[:MAX_IRC_REPLY_BYTES].decode("utf-8", errors="ignore")
            changed = connection.execute(
                "UPDATE irc_messages SET reply_body=?,delivery_state='sending',updated_at=? "
                "WHERE account_id=? AND message_id=? AND delivery_state='pending'",
                (answer, utc_now(), account_id, row["message_id"]),
            ).rowcount
            if changed != 1:
                return None
            return {
                "message_id": str(row["message_id"]),
                "target": str(row["reply_target"]),
                "body": answer,
            }

    def finish_delivery(self, account_id: str, message_id: str, *, sent: bool) -> None:
        with self.runs.connection() as connection:
            connection.execute("BEGIN IMMEDIATE")
            row = connection.execute(
                "SELECT session_id,run_id,reply_body FROM irc_messages "
                "WHERE account_id=? AND message_id=? AND delivery_state='sending'",
                (account_id, message_id),
            ).fetchone()
            if row is None:
                return
            now = utc_now()
            connection.execute(
                "UPDATE irc_messages SET delivery_state=?,updated_at=? "
                "WHERE account_id=? AND message_id=? AND delivery_state='sending'",
                ("sent" if sent else "unknown", now, account_id, message_id),
            )
            if sent and row["session_id"] is not None and row["reply_body"] is not None:
                session_id = str(row["session_id"])
                sequence = connection.execute(
                    "SELECT COALESCE(MAX(sequence),0)+1 FROM messages WHERE session_id=?",
                    (session_id,),
                ).fetchone()[0]
                connection.execute(
                    "INSERT INTO messages(id,session_id,run_id,sequence,role,content,created_at) "
                    "VALUES(?,?,?,?,'assistant',?,?)",
                    (
                        str(uuid4()),
                        session_id,
                        row["run_id"],
                        sequence,
                        str(row["reply_body"]),
                        now,
                    ),
                )
                connection.execute("UPDATE sessions SET updated_at=? WHERE id=?", (now, session_id))

    def reconcile_delivery(self, account_id: str, message_id: str, resolution: str) -> bool:
        """Apply an explicit owner decision to an ambiguous send, once."""
        if resolution not in {"delivered", "retry"}:
            raise ValueError("Invalid IRC delivery reconciliation.")
        state = "sent" if resolution == "delivered" else "pending"
        now = utc_now()
        with self.runs.connection() as connection:
            connection.execute("BEGIN IMMEDIATE")
            row = connection.execute(
                "SELECT session_id,run_id,reply_body FROM irc_messages "
                "WHERE account_id=? AND message_id=? AND delivery_state='unknown'",
                (account_id, message_id),
            ).fetchone()
            if row is None:
                return False
            changed = connection.execute(
                "UPDATE irc_messages SET delivery_state=?,updated_at=? "
                "WHERE account_id=? AND message_id=? AND delivery_state='unknown'",
                (state, now, account_id, message_id),
            ).rowcount
            if changed != 1:
                return False
            RunStore.record_event(
                connection,
                str(row["run_id"]),
                "channel.delivery_reconciled",
                {"channel": "irc", "message_id": message_id, "resolution": resolution},
            )
            if (
                resolution == "delivered"
                and row["session_id"] is not None
                and row["reply_body"] is not None
            ):
                session_id = str(row["session_id"])
                sequence = connection.execute(
                    "SELECT COALESCE(MAX(sequence),0)+1 FROM messages WHERE session_id=?",
                    (session_id,),
                ).fetchone()[0]
                connection.execute(
                    "INSERT INTO messages(id,session_id,run_id,sequence,role,content,created_at) "
                    "VALUES(?,?,?,?,'assistant',?,?)",
                    (
                        str(uuid4()),
                        session_id,
                        row["run_id"],
                        sequence,
                        str(row["reply_body"]),
                        now,
                    ),
                )
                connection.execute("UPDATE sessions SET updated_at=? WHERE id=?", (now, session_id))
        return True

    def delivery_status(self, account_id: str) -> dict[str, int]:
        with self.runs.connection() as connection:
            rows = connection.execute(
                "SELECT delivery_state,COUNT(*) AS total FROM irc_messages "
                "WHERE account_id=? AND delivery_state IS NOT NULL GROUP BY delivery_state",
                (account_id,),
            ).fetchall()
        return {str(row["delivery_state"]): int(row["total"]) for row in rows}

    def unknown_deliveries(self, account_id: str) -> list[dict[str, str | None]]:
        with self.runs.connection() as connection:
            rows = connection.execute(
                "SELECT message_id,run_id,updated_at FROM irc_messages "
                "WHERE account_id=? AND delivery_state='unknown' ORDER BY updated_at DESC LIMIT 100",
                (account_id,),
            ).fetchall()
        return [
            {
                "message_id": str(row["message_id"]),
                "run_id": str(row["run_id"]) if row["run_id"] is not None else None,
                "updated_at": str(row["updated_at"]),
            }
            for row in rows
        ]


class IrcService:
    """Keep one authenticated TLS connection, reconnecting without replaying replies."""

    def __init__(
        self,
        runs: RunStore,
        credentials: CredentialStore,
        submit: Callable[[str], None],
        *,
        ssl_context_factory: Callable[[], ssl.SSLContext] = ssl.create_default_context,
    ) -> None:
        self.runs = runs
        self.credentials = credentials
        self.submit = submit
        self.store = IrcStore(runs)
        self.ssl_context_factory = ssl_context_factory
        self.task: asyncio.Task[None] | None = None
        self.connected = False

    def start(self) -> None:
        if self.task is None:
            self.task = asyncio.create_task(self.run(), name="irc-channel")

    async def close(self) -> None:
        task, self.task = self.task, None
        if task is not None:
            task.cancel()
            await asyncio.gather(task, return_exceptions=True)
        self.connected = False

    def _config(self) -> IrcConfig | None:
        value = self.credentials.get("irc-channel-config")
        if not value:
            return None
        return IrcConfig.from_secret(value)

    async def run(self) -> None:
        while True:
            try:
                config = self._config()
                if config is not None:
                    await self.cycle(config)
                await asyncio.sleep(2)
            except asyncio.CancelledError:
                raise
            except (
                OSError,
                RuntimeError,
                TimeoutError,
                TypeError,
                ValueError,
                ssl.SSLError,
            ) as exc:
                logger.warning("IRC channel disconnected (%s)", type(exc).__name__)
                await asyncio.sleep(2)

    async def cycle(self, config: IrcConfig) -> None:
        account_id = self.store.account_id(config)
        self.store.reconcile_abandoned_sends(account_id)
        context = self.ssl_context_factory()
        reader, writer = await asyncio.open_connection(
            config.server,
            config.port,
            ssl=context,
            server_hostname=config.server,
            limit=MAX_IRC_LINE_BYTES,
        )
        authenticated = False
        registered = False
        capabilities: dict[str, str | None] = {}
        try:
            await self._send(writer, "CAP LS 302")
            await self._send(writer, f"NICK {config.nickname}")
            await self._send(writer, f"USER {config.nickname} 0 * :Xyst AI Agent")
            while True:
                try:
                    raw = await asyncio.wait_for(reader.readline(), timeout=1.0)
                except TimeoutError:
                    if registered:
                        await self._deliver_pending(config, account_id, writer)
                    continue
                if not raw:
                    raise OSError("IRC server closed the connection.")
                if len(raw) > MAX_IRC_LINE_BYTES or not raw.endswith(b"\r\n"):
                    raise ValueError("IRC server sent an oversized or incomplete line.")
                value = raw.decode("utf-8", errors="strict").rstrip("\r\n")
                if value.startswith("PING "):
                    await self._send(writer, "PONG " + value[5:])
                    continue
                pieces = value.split(" ")
                command = pieces[1] if value.startswith(":") and len(pieces) > 1 else ""
                if command == "CAP" and "LS" in pieces:
                    capabilities.update(_parse_capabilities(value.partition(" :")[2]))
                    if "*" not in pieces:
                        required = {"sasl", "account-tag", "message-tags"}
                        if not required.issubset(capabilities):
                            raise ValueError(
                                "IRC server must support SASL, account-tag and message-tags."
                            )
                        if "plain" not in (capabilities["sasl"] or "").casefold().split(","):
                            raise ValueError("IRC server must advertise SASL PLAIN over TLS.")
                        await self._send(writer, "CAP REQ :sasl account-tag message-tags")
                elif command == "CAP" and "ACK" in pieces:
                    accepted = _parse_capabilities(value.partition(" :")[2])
                    required = {"sasl", "account-tag", "message-tags"}
                    if not required.issubset(accepted):
                        raise ValueError(
                            "IRC server rejected a required authentication capability."
                        )
                    if "plain" not in (accepted["sasl"] or "").casefold().split(","):
                        raise ValueError("IRC server rejected SASL PLAIN.")
                    await self._send(writer, "AUTHENTICATE PLAIN")
                elif command == "CAP" and "NAK" in pieces:
                    raise ValueError("IRC server rejected the required capabilities.")
                elif value == "AUTHENTICATE +":
                    payload = base64.b64encode(
                        f"{config.sasl_account}\0{config.sasl_account}\0{config.sasl_password}".encode()
                    ).decode("ascii")
                    await self._send(writer, "AUTHENTICATE " + payload)
                elif command == "903":
                    authenticated = True
                    await self._send(writer, "CAP END")
                elif command in {"904", "905", "906", "907"}:
                    raise ValueError("IRC SASL authentication failed.")
                elif command == "001":
                    if not authenticated:
                        raise ValueError("IRC server registered the client before SASL completed.")
                    registered = True
                    self.connected = True
                    for channel in config.channels:
                        await self._send(writer, f"JOIN {channel}")
                elif command == "433":
                    raise ValueError("Configured IRC nickname is already in use.")
                elif command == "ERROR":
                    raise OSError("IRC server reported a connection error.")
                else:
                    message = parse_irc_message(raw, config)
                    if message is not None and registered:
                        with self.runs.connection() as connection:
                            row = connection.execute(
                                "SELECT selected_model FROM provider_profiles WHERE id='lm-studio'"
                            ).fetchone()
                        model = str(row[0]) if row and row[0] else None
                        run_id = self.store.accept_message(config, message, model)
                        if run_id is not None:
                            self.submit(run_id)
                    if registered:
                        await self._deliver_pending(config, account_id, writer)
        finally:
            self.connected = False
            writer.close()
            await writer.wait_closed()

    @staticmethod
    async def _send(writer: asyncio.StreamWriter, line: str) -> None:
        raw = line.encode("utf-8")
        if len(raw) + 2 > MAX_IRC_LINE_BYTES or any(c in line for c in "\r\n\x00"):
            raise ValueError("IRC outbound line is invalid or too long.")
        writer.write(raw + b"\r\n")
        await writer.drain()

    async def _deliver_pending(
        self, config: IrcConfig, account_id: str, writer: asyncio.StreamWriter
    ) -> None:
        for _ in range(10):
            item = self.store.claim_delivery(account_id)
            if item is None:
                return
            try:
                for line in split_irc_privmsg(item["target"], item["body"]):
                    writer.write(line)
                    await writer.drain()
            except (OSError, ValueError):
                self.store.finish_delivery(account_id, item["message_id"], sent=False)
                raise
            else:
                self.store.finish_delivery(account_id, item["message_id"], sent=True)
