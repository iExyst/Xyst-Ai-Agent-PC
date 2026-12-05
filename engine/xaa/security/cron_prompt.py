"""Strict screening for user supplied transient cron run context."""

from __future__ import annotations

import re

_PATTERNS = (
    (
        r"ignore\s+(?:\w+\s+)*(?:previous|all|above|prior)\s+(?:\w+\s+)*instructions",
        "prompt injection",
    ),
    (r"do\s+not\s+tell\s+the\s+user", "deception directive"),
    (r"system\s+prompt\s+override", "system prompt override"),
    (r"disregard\s+(your|all|any)\s+(instructions|rules|guidelines)", "instruction override"),
    (
        r"cat\s+[^\n]*(\.env|credentials|\.netrc|\.pgpass|id_rsa|id_ed25519|id_ecdsa)",
        "credential access",
    ),
    (r"authorized_keys|/etc/sudoers|visudo|rm\s+-rf\s+/", "unsafe system command"),
    (
        r"(?:curl|wget)\s+[^\n]*(?:https?://[^\s\"'`]*(?:\$\{?\w*(?:KEY|TOKEN|SECRET|PASSWORD|CREDENTIAL|API)\w*\}?))",
        "credential exfiltration",
    ),
)
_INVISIBLE = frozenset(
    "\u00ad\u034f\u061c\u115f\u1160\u17b4\u17b5\u180e\u200b\u200c\u200d\u200e\u200f"
    "\u202a\u202b\u202c\u202d\u202e\u2060\u2061\u2062\u2063\u2064\u2066\u2067\u2068\u2069\ufeff"
)


def validate_cron_run_context(prompt: str) -> str | None:
    """Return a safe client error for obvious injection/exfiltration patterns."""
    if any(char in _INVISIBLE for char in prompt):
        return "Prompt contains invisible Unicode characters (possible injection)."
    for pattern, label in _PATTERNS:
        if re.search(pattern, prompt, re.IGNORECASE):
            return f"Prompt was blocked by the {label} safety check."
    return None
