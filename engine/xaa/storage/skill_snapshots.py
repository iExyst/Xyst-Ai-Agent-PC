"""Canonical, content-addressed manifests for immutable procedure packages."""

from __future__ import annotations

import hashlib
import json
from collections.abc import Mapping, Sequence
from typing import Any


def package_snapshot_manifest(
    *,
    name: str,
    content: str,
    required_tools: Sequence[Mapping[str, Any]],
    required_permissions: Sequence[str],
    description: str,
    category: str,
    assets: Sequence[Mapping[str, str]],
) -> dict[str, Any]:
    """Return the stable package identity payload, excluding mutable review state."""
    tools = sorted(
        (dict(tool) for tool in required_tools),
        key=lambda tool: (str(tool.get("name", "")), str(tool.get("version", ""))),
    )
    files = sorted(
        (
            {
                "path": str(asset["path"]),
                "media_type": str(asset["media_type"]),
                "sha256": str(asset["sha256"]),
            }
            for asset in assets
        ),
        key=lambda asset: asset["path"],
    )
    return {
        "schema": "xaa.skill-package.v1",
        "name": name,
        "content": content,
        "description": description,
        "category": category,
        "required_tools": tools,
        "required_permissions": sorted(set(required_permissions)),
        "assets": files,
    }


def package_snapshot_digest(manifest: Mapping[str, Any]) -> str:
    """Hash a canonical procedure package manifest using UTF-8 JSON bytes."""
    encoded = json.dumps(
        dict(manifest), sort_keys=True, ensure_ascii=False, separators=(",", ":")
    ).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()
