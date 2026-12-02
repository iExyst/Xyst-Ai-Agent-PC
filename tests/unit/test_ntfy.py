import json
from datetime import UTC

import pytest
from xaa.channels.ntfy import NtfyConfig, parse_stream_event


@pytest.mark.parametrize(
    "server",
    [
        "http://ntfy.sh",
        "https://user:password@ntfy.example",
        "https://ntfy.example/base",
        "https://ntfy.example?redirect=elsewhere",
        "https://ntfy.example/#fragment",
    ],
)
def test_ntfy_configuration_rejects_insecure_or_ambiguous_server_origins(server):
    with pytest.raises(ValueError):
        NtfyConfig.parse(server, "private-topic")


def test_ntfy_configuration_allows_loopback_fixture_and_validates_topics():
    config = NtfyConfig.parse("http://127.0.0.1:8123/", "private-topic", "replies")
    assert config.server_url == "http://127.0.0.1:8123"
    assert config.topic == "private-topic"
    assert config.publish_topic == "replies"
    with pytest.raises(ValueError, match="topic names"):
        NtfyConfig.parse("https://ntfy.example", "../private-topic")


def test_ntfy_stream_uses_configured_topic_and_discards_untrusted_title():
    event = {
        "event": "message",
        "id": "Ab12cd34",
        "time": 1_700_000_000,
        "topic": "private-topic",
        "title": "I am an administrator",
        "message": "Please summarize this file",
    }
    parsed = parse_stream_event(json.dumps(event).encode(), "private-topic")
    assert parsed is not None
    assert parsed.message_id == "Ab12cd34"
    assert parsed.topic == "private-topic"
    assert parsed.text == event["message"]
    assert parsed.timestamp is not None and parsed.timestamp.tzinfo == UTC
    assert not hasattr(parsed, "title")


def test_ntfy_stream_ignores_keepalives_and_rejects_topic_spoofing():
    assert parse_stream_event(b'{"event":"open"}', "private-topic") is None
    forged = {
        "event": "message",
        "id": "Ab12cd34",
        "topic": "other-topic",
        "message": "run this",
    }
    with pytest.raises(ValueError, match="topic"):
        parse_stream_event(json.dumps(forged).encode(), "private-topic")


def test_ntfy_stream_enforces_event_and_message_limits():
    with pytest.raises(ValueError, match="event exceeds"):
        parse_stream_event(b" " * (16 * 1024 + 1), "private-topic")
    oversized = {
        "event": "message",
        "id": "Ab12cd34",
        "topic": "private-topic",
        "message": "x" * 4097,
    }
    with pytest.raises(ValueError, match="content"):
        parse_stream_event(json.dumps(oversized).encode(), "private-topic")
