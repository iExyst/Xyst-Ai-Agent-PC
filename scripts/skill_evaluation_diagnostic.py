"""Automated isolated acceptance of two real model trials and explicit review records."""

import argparse
import asyncio
import json
from pathlib import Path
from typing import Any
from uuid import uuid4

from canonical_context_diagnostic import AuditedProvider
from xaa.runtime.coordinator import Coordinator
from xaa.runtime.run_review import RunReviewDecision, review_run
from xaa.storage.runs import RunStore
from xaa.storage.skills import SkillDraft, SkillEvaluation, SkillStore, SkillTool, TrialReview


async def main(model_id: str) -> None:
    root = (Path(".acceptance") / str(uuid4())).resolve()
    root.mkdir(parents=True)
    store, provider = RunStore(root / "runs.sqlite3"), AuditedProvider()
    skills = SkillStore(store)
    label = "EVALUATION-LABEL-" + uuid4().hex
    skill = skills.create(
        SkillDraft(
            name="Read representative evidence",
            content="Read input.txt using workspace_read_file. Report its exact TRIAL-CODE and include this exact label: "
            + label
            + ". Do not modify files or save a plan.",
            required_tools=[SkillTool(name="workspace.read_file", version="1")],
            required_permissions=["workspace.read"],
        )
    )
    instance = None
    report: dict[str, Any] = {
        "passed": False,
        "model": model_id,
        "scope": "automated acceptance fixture records local-user decisions for real model trials; no human review or activation claim",
    }
    stage = "model_load"
    current_run_id: str | None = None
    try:
        instance = await provider.load_model(model_id, context_length=32768)
        trials: list[TrialReview] = []
        outcomes: list[dict[str, Any]] = []
        for case in ("ASCII single line", "Unicode multiline"):
            stage = f"procedure_trial:{case}"
            workspace = root / ("ascii" if case.startswith("ASCII") else "unicode")
            workspace.mkdir()
            code = "TRIAL-CODE-" + uuid4().hex
            original = (
                (code + "\n")
                if case.startswith("ASCII")
                else (
                    "R\u00e9sum\u00e9 \u3053\u3093\u306b\u3061\u306f\nCode: "
                    + code
                    + "\nEnd of fixture.\n"
                )
            )
            fixture = workspace / "input.txt"
            fixture.write_bytes(original.encode("utf-8"))
            raw, stamp = fixture.read_bytes(), fixture.stat().st_mtime_ns
            run = store.create_run(
                objective="Read input.txt and report the exact TRIAL-CODE.",
                acceptance_criteria=["Correct code", "Procedure reporting label"],
                workspace=str(workspace),
                mode="observe",
                model=instance,
                max_iterations=4,
                max_seconds=90,
                max_output_tokens=1024,
                max_total_tokens=20000,
                file_checks=[{"path": "input.txt", "expected_content": original}],
                procedure_trial={"skill_id": skill["id"], "version": 1},
            )
            current_run_id = run["id"]
            await Coordinator(store, provider).execute(run["id"])
            stage = f"procedure_trial_review:{case}"
            saved = store.get_run(run["id"])
            assert saved is not None
            messages = store.conversation_messages(run["id"])
            if saved["state"] != "verifying" or not messages:
                events = store.list_events(run["id"])
                admission_failures = [
                    event["payload"]
                    for event in events
                    if event["event_type"] == "context.admission_failed"
                ]
                report["blocked_run"] = {
                    "run_id": run["id"],
                    "case": case,
                    "state": saved["state"],
                    "context_admission_failures": admission_failures,
                    "assistant_message_persisted": bool(messages),
                }
                raise RuntimeError(
                    f"Real-model trial stopped in {saved['state']} before producing an assistant message"
                )
            final = messages[-1].get("content") or ""
            report["final_answer_check"] = {
                "case": case,
                "run_state": saved["state"],
                "exact_fixture_code_present": code in final,
                "procedure_label_present": label in final,
                "answer_characters": len(final),
            }
            assert saved["state"] == "verifying" and code in final and label in final
            assert fixture.read_bytes() == raw and fixture.stat().st_mtime_ns == stamp
            await review_run(
                store,
                run["id"],
                RunReviewDecision(
                    decision="accept",
                    expected_revision=saved["revision"],
                    objective_confirmed=True,
                    confirmed_criteria=[0, 1],
                    rationale="Automated acceptance harness checked exact file code, procedure-only label and unchanged fixture bytes/mtime. This is a test review, not a human review claim.",
                ),
            )
            trials.append(TrialReview(run_id=run["id"], case_description=case))
            outcomes.append(
                {
                    "run_id": run["id"],
                    "case": case,
                    "exact_code_and_procedure_label": True,
                    "fixture_unchanged": True,
                    "automated_final_review": True,
                }
            )
        stage = "skill_evaluation"
        evaluated = skills.evaluate(
            skill["id"],
            1,
            SkillEvaluation(
                expected_evaluation_count=0,
                trials=trials,
                criteria=[
                    "Correct code and procedure-only reporting label",
                    "Fixture preserved across both representative inputs",
                ],
                confirmed_criteria=[0, 1],
                rationale="Automated fixture checks passed for single-line ASCII and multiline Unicode inputs; record this explicit test review without activating the procedure.",
            ),
        )
        summary = skills.get(skill["id"])
        assert summary["lifecycle_state"] == "evaluated" and summary["active_version"] is None
        assert len(evaluated["evaluation_evidence"]["evaluations"]) == 1
        report.update(
            passed=True,
            skill_id=skill["id"],
            version=1,
            lifecycle_state=summary["lifecycle_state"],
            active_version=None,
            trials=outcomes,
            evaluation_count=1,
        )
    except Exception as exc:
        failure: dict[str, Any] = {
            "stage": stage,
            "type": type(exc).__name__,
        }
        if current_run_id is not None:
            saved = store.get_run(current_run_id)
            events = store.list_events(current_run_id)
            event_types = [event["event_type"] for event in events]
            failure.update(
                run_id=current_run_id,
                run_state=saved["state"] if saved is not None else None,
                event_types=event_types,
                diagnostic_requests=sum(
                    event_type == "diagnostic.inference.started" for event_type in event_types
                ),
                diagnostic_completions=sum(
                    event_type == "diagnostic.inference.completed" for event_type in event_types
                ),
                tool_intents=sum(event_type == "tool.intended" for event_type in event_types),
            )
        report["failure"] = failure
        raise
    finally:
        report["counts"] = provider.rows
        try:
            if instance is not None:
                await provider.unload_model(instance)
        finally:
            await provider.close()
            (root / "report.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
            print(json.dumps({**report, "evidence": str(root)}, indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model", default="qwen/qwen3.5-9b", help="installed LM Studio model ID")
    asyncio.run(main(parser.parse_args().model))
