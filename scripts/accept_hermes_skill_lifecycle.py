"""Accept one pinned Hermes skill through X.A.A.'s authenticated lifecycle API.

The selected procedure is imported only. Its instructions and assets are never
executed, no model is contacted, and activation must remain blocked pending evaluation.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import tempfile
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, cast

from audit_execution_inventory import PIN, ROOT, check_reference
from fastapi.testclient import TestClient
from pydantic import SecretStr
from xaa.api.app import create_app
from xaa.providers.lm_studio import LMStudioProvider
from xaa.storage.runs import RunStore

INVENTORY = Path("docs/parity/skill-package-inventory.json")
PACKAGE_NAME = "agent-merge-conflict-arbiter"
SKILL_PATH = "optional-skills/autonomous-ai-agents/agent-merge-conflict-arbiter/SKILL.md"
TOKEN = "xaa-hermes-skill-lifecycle-acceptance-token-2026"


class NoInferenceProvider(LMStudioProvider):
    async def chat(
        self,
        *,
        model: str,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]] | None = None,
        response_format: dict[str, Any] | None = None,
        max_output_tokens: int | None = None,
        top_k: int | None = None,
        seed: int | None = None,
        logit_bias: dict[str, int | float] | None = None,
        temperature: float | None = None,
        top_p: float | None = None,
        presence_penalty: float | None = None,
        frequency_penalty: float | None = None,
        stop: list[str] | None = None,
        reasoning_effort: Any = None,
        on_admission: Any = None,
        require_exact_context: bool = False,
    ) -> dict[str, Any]:
        raise AssertionError("skill lifecycle acceptance must not request model inference")

    async def close(self) -> None:
        return None


def _check(response: Any, expected: int, label: str) -> Any:
    if response.status_code != expected:
        raise RuntimeError(
            f"{label}: expected HTTP {expected}, received {response.status_code}: {response.text}"
        )
    return response.json() if response.content else None


def _pinned_package() -> tuple[dict[str, Any], Path]:
    check_reference()
    inventory: Any = json.loads(INVENTORY.read_text(encoding="utf-8"))
    if inventory.get("reference_commit") != PIN:
        raise ValueError("skill package inventory does not match the pinned Hermes revision")
    raw_packages = inventory.get("packages")
    if not isinstance(raw_packages, list):
        raise TypeError("skill package inventory has no package list")
    package: dict[str, Any] | None = None
    for raw_package in cast(list[Any], raw_packages):
        if isinstance(raw_package, dict):
            candidate_package = cast(dict[str, Any], raw_package)
            if candidate_package.get("name") != PACKAGE_NAME:
                continue
            package = candidate_package
            break
    if package is None or package.get("skill_path") != SKILL_PATH:
        raise ValueError("the selected skill is absent from the pinned package inventory")
    expected: str | None = None
    raw_files = package.get("files")
    if isinstance(raw_files, list):
        for raw_file in cast(list[Any], raw_files):
            if isinstance(raw_file, dict):
                candidate_file = cast(dict[str, Any], raw_file)
                if candidate_file.get("path") != "SKILL.md":
                    continue
                candidate = candidate_file.get("sha256")
                expected = candidate if isinstance(candidate, str) else None
                break
    skill_file = ROOT / SKILL_PATH
    actual = hashlib.sha256(skill_file.read_bytes()).hexdigest()
    if not isinstance(expected, str) or actual != expected:
        raise ValueError("selected pinned Hermes skill source hash does not match the inventory")
    return package, skill_file


def accept(report_path: Path) -> dict[str, Any]:
    package, skill_file = _pinned_package()
    report_path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="xaa-hermes-skill-lifecycle-") as temporary:
        store = RunStore(Path(temporary) / "runs.sqlite3")
        app = create_app(NoInferenceProvider(), SecretStr(TOKEN), store=store)
        headers = {"Authorization": f"Bearer {TOKEN}"}
        import_payload = {
            "root": str(skill_file.parent.parent),
            "package_name": PACKAGE_NAME,
            "skill_name": PACKAGE_NAME,
        }

        with TestClient(app) as client:
            _check(
                client.post("/extensions/packages/import-skill", json=import_payload),
                401,
                "Unauthenticated package import",
            )
            imported = _check(
                client.post(
                    "/extensions/packages/import-skill",
                    headers=headers,
                    json=import_payload,
                ),
                201,
                "Authenticated pinned package import",
            )
            if imported["lifecycle_state"] != "candidate" or imported["active_version"] is not None:
                raise AssertionError(
                    "imported Hermes procedure did not remain an inactive candidate"
                )

            skill_id = imported["id"]
            version = _check(
                client.get(f"/skills/{skill_id}/versions/1", headers=headers),
                200,
                "Persisted imported procedure version",
            )
            evidence = version["evaluation_evidence"]
            source = evidence["source"]
            source_hash = hashlib.sha256(skill_file.read_bytes()).hexdigest()
            if (
                evidence.get("state") != "candidate"
                or evidence.get("provenance") != "hermes_skill"
                or source.get("content_sha256") != source_hash
                or source.get("package_version") != package.get("version")
            ):
                raise AssertionError("persisted candidate provenance or source digest is incorrect")

            decision = {
                "action": "activate",
                "target_version": 1,
                "expected_active_version": None,
                "expected_latest_version": 1,
                "expected_lifecycle_revision": 0,
                "rationale": "Acceptance confirms an unevaluated import cannot be activated.",
            }
            _check(
                client.post(f"/skills/{skill_id}/lifecycle", json=decision),
                401,
                "Unauthenticated lifecycle decision",
            )
            _check(
                client.post(f"/skills/{skill_id}/lifecycle", headers=headers, json=decision),
                409,
                "Activation before evaluation",
            )
            lifecycle = _check(
                client.get(f"/skills/{skill_id}/lifecycle", headers=headers),
                200,
                "Lifecycle history after rejected activation",
            )
            if lifecycle:
                raise AssertionError("rejected activation unexpectedly wrote lifecycle history")

        with store.connection() as connection:
            runs = int(connection.execute("SELECT COUNT(*) FROM runs").fetchone()[0])
            tool_calls = int(connection.execute("SELECT COUNT(*) FROM tool_calls").fetchone()[0])
        if runs or tool_calls:
            raise AssertionError(
                "package lifecycle acceptance unexpectedly created execution activity"
            )

        result = {
            "acceptance": "pinned-hermes-skill-import-and-inactive-lifecycle",
            "checked_at": datetime.now(UTC).isoformat(),
            "hermes_commit": PIN,
            "package": PACKAGE_NAME,
            "package_version": package.get("version"),
            "skill_sha256": source_hash,
            "imported_state": imported["lifecycle_state"],
            "active_version": imported["active_version"],
            "activation_before_evaluation": "rejected_http_409",
            "lifecycle_events": len(lifecycle),
            "runs_created": runs,
            "tool_calls_created": tool_calls,
            "model_inference": "not used",
            "skill_instructions_executed": False,
        }

    report_path.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    return result


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--report",
        type=Path,
        default=Path(".acceptance/skill-lifecycle")
        / os.environ.get("GITHUB_RUN_ID", "local")
        / "report.json",
    )
    args = parser.parse_args()
    result = accept(args.report)
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
