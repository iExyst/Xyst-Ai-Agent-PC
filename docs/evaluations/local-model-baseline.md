# Local-model baseline

## Current-code structured tool diagnostic (2026-12-07)

The final local-model gate passed on the already-installed `qwen/qwen3.5-9b` using the default loopback endpoint. `scripts/lm_studio_tool_diagnostic.py` requested one harmless `add_numbers(40, 2)` tool call, parsed and validated its integer arguments, returned `42`, and received the correct final response. The saved acceptance is [`.acceptance/live-lm-studio-diagnostic-20261207-6f5f335cfb9547e8823f432afe1523af/report.json`](../../.acceptance/live-lm-studio-diagnostic-20261207-6f5f335cfb9547e8823f432afe1523af/report.json). The diagnostic unloaded its model; the local API server was stopped afterward. No project workspace content, downloads, or cloud inference were used. This is a single integration diagnostic and does not replace the broader multi-repetition benchmark or prove general model reliability.

## Current Windows host spot check (2026-11-29)

Ran `uv run python scripts/benchmark_local_models.py --models qwen/qwen3.5-9b --repetitions 2` on Windows 11 build 26200 with an AMD Family 26 processor and NVIDIA RTX 5080 (driver 621.24). The benchmark found no preexisting loaded instance, loaded the already-installed model at 16,384 context in 5.86 seconds, ran four isolated fixtures, and unloaded the instance afterward. Two random-nonce reads and two targeted file edits passed (**4/4**) and reached `verifying`; the unrelated fixture file stayed unchanged and no tool intent remained unresolved. All **11/11** proposed tool calls were parseable and schema-valid, with zero invalid completion envelopes or request errors. Median request latency, including each harmless capability diagnostic, was **1.98 seconds**; median trial durations were **10.53 seconds** for reads and **20.36 seconds** for edits.

One-second host-wide telemetry sampled ten times per trial and observed maximum CPU utilization of 58.9%, RAM use of 43.0 GiB, RTX 5080 memory use of 10.40 GiB at 97% utilization, and AMD integrated-GPU memory use of 372.5 MiB at 14%. These counters include unrelated processes and are not model-attributed. No CUDA process memory was available from `nvidia-smi` in this host configuration. The report, four per-trial SQLite journals and fixture workspaces are retained in [`.acceptance/1bfa8c84-97d0-402a-9c42-f592b0c2a271/`](../../.acceptance/1bfa8c84-97d0-402a-9c42-f592b0c2a271/).

This small synthetic sample does not measure production reliability or select a default. The benchmark itself does not kill/restart processes; see the separately documented live process-recovery acceptances. Broader model coverage, streaming cancellation/recovery, complex coding, multi-agent reliability and process-attributed resource peaks remain unevaluated here. No model was downloaded and no preexisting model instance was changed.

## Ten-repetition focused LM Studio evaluation (2026-11-28)

To extend the three-model comparison without spending additional runs on the two small models that passed only 1/6 each, ran `uv run python scripts/benchmark_local_models.py --models qwen/qwen3.5-9b --repetitions 10` on the same Windows 11 / RTX 5080 host. The model passed **15/20** exact-fixture trials: **9/10** random-marker reads and **6/10** targeted edits. Median trial times were 10.91 s and 30.74 s respectively. All **63/63** proposed tool calls were schema-valid, with zero invalid completion envelopes; schema validity again did not guarantee task completion. Failures were one incorrect/missing marker, one 45-second request timeout, one iteration-budget exhaustion, one context-budget exhaustion, and one provider error. The report is `.acceptance/42ddd218-e499-4c44-bf81-91a67b9c6314/report.json`, with per-trial SQLite journals and workspaces alongside it. The harness unloaded the model; `lms ps` confirmed no models remained loaded.

Median individual request latency, including the harmless capability diagnostic, was 2.211 s across 117 requests. Host-wide sampled RTX 5080 use peaked at 13,386,121,216 bytes (12.47 GiB) and 97% utilization during a trial; these are system-wide samples, not model-attributed measurements or guaranteed hardware peaks. Python again emitted a Windows Proactor `ConnectionResetError` callback during final teardown after writing the complete report. The 20 bounded trials improve the estimate for this one model and two synthetic fixtures, but do not establish a production default or cover complex coding, broad multi-agent behavior, real user projects, or process-attributed resources.

Additional live checks with this model passed: streaming through the ACP client completed a real `workspace.read_file` request, forwarded four model deltas and five text chunks, and left the answer awaiting independent review ([report](../../.acceptance/acp-streaming-live-y47wtnrc/report.json)); cancellation after the first stream chunk was followed by a successful successor inference ([report](../../.acceptance/7b3c8e11-c9d4-4b66-b16d-1d6dd1300c27/cancellation.json)); and the native Windows desktop plus bundled engine survived process death during real named-specialist inference, resumed from its saved tool result without rereading, and reached independent review with the workspace unchanged ([acceptance evidence](../../.acceptance/native-live-specialist-restart-e7344173-fca9-4da0-9512-9bdf6748703c/)). These are single-path checks, not broad reliability estimates. Provider/default-model selection remains explicit.

Measured 2026-11-03 against the running local LM Studio installation. No cloud requests, downloads or production default selection. Exact discovered model identifiers are below; model weight files and quantizations were not fingerprinted.

| Model identifier | Read nonce | Targeted edit | Total passed | Schema-valid / parseable proposals | Median request seconds | Median trial seconds |
|---|---:|---:|---:|---:|---:|---:|
| `qwen2.5-0.5b-instruct` | 2/2 | 0/2 | 2/4 | 8/8 | 0.199 | 1.245 |
| `qwen3-0.6b` | 1/2 | 0/2 | 1/4 | 7/7 | 0.695 | 2.203 |
| `qwen/qwen3.5-9b` | 2/2 | 2/2 | 4/4 | 11/11 | 1.699 | 11.211 |

Each trial used a fresh capability diagnostic, SQLite journal and random fixture. Read trials required reporting the exact nonce without modifying bytes. Edit trials required a targeted replacement preserving the nonce, newline and neighboring file. Passing requires a successful requested tool result, exact expected bytes, the coordinator's verifying state and no unresolved tool intent. This is fixture success, not user acceptance or autonomous completion. A post-run journal audit confirmed all seven passing trials had successful requested tool results; the harness now explicitly enforces that stronger condition.

Models ran sequentially at context length 16,384, with six coordinator iterations and 45 seconds per trial. Request timings and proposal counts include the fresh diagnostic; model loading is measured separately. All recorded completion envelopes were valid. Schema-valid proposals alone did not predict task success.

The 0.5B edit failures ended with exhausted iteration budget and a filesystem-worker interruption; the latter's underlying cause remains unclassified. The 0.6B failures included two failed capability diagnostics and an empty final response after read/replace proposals; that edit did not satisfy the expected bytes. Failed trials remain in the report and journals.

Hardware: Windows 11 build 26200, processor identifier `AMD64 Family 26 Model 68 Stepping 0, AuthenticAMD`, NVIDIA GeForce RTX 5080 with 16,303 MiB reported GPU memory, driver 621.01. After-trial host GPU memory ranged from 3,963–3,968 MiB for the 0.5B trials, 5,774–5,793 MiB for 0.6B and 10,114–10,128 MiB for 9B. These are host-wide point snapshots, including background usage; they are neither model-attributed allocations nor peaks. Host RAM snapshots are in the raw report.

Evidence: `.acceptance/92dcb1db-e855-4741-95e8-dde01ac3f5df/report.json`, `outcome-audit.json` and per-trial SQLite journals/workspaces. Local evidence is excluded from normal source staging. Reproduce with `uv run python scripts/benchmark_local_models.py`; optional `--models` accepts already-installed identifiers and `--repetitions` accepts 1–10. This invokes real model loading, inference and unloading.

Four trials per model are insufficient to choose a production default. Streaming, cancellation, recovery, complex coding, multi-agent reliability, repeated load behavior and per-process peak resources remain unevaluated by this benchmark. The UI therefore requires an explicit model choice.

Harness evolution after this baseline: capability diagnostics now have a fixed 512-token output cap and run-triggered diagnostic usage is journaled. The recorded 12 trials predate those changes and have not been rerun; compare future results using their recorded policy rather than assuming identical conditions.

## Refreshed comparison (2026-11-07)

A repeat with the current runtime and the same three installed model identifiers completed all 12 trials at the 16,384-token requested context: `.acceptance/a5144fab-5e9d-4f65-ab40-e87aae067e24/report.json`. Results were `qwen2.5-0.5b-instruct` 1/4, `qwen3-0.6b` 0/4, and `qwen/qwen3.5-9b` 1/4. All 19 parseable tool proposals were schema-valid, but this did not predict task completion. Median request latencies including diagnostics were 6.57 s, 6.42 s, and 11.93 s; mean trial durations were 31.22 s, 26.35 s, and 50.03 s. The two small models had four `ProviderError` trials combined; the 9B had two `TimeoutError` trials. The 0.6B read produced a candidate without the required nonce. No model passed either targeted edit in this refreshed sample.

These results are not directly comparable to the 2026-11-03 baseline: LM Studio already had multiple model instances loaded before the run, including two 9B instances; host GPU memory samples were around 15.4 GiB of 16.3 GiB. This was not a controlled idle-machine comparison, and host snapshots are not peak or per-model measurements. The follow-up one-repetition 9B run after the harness fix also failed both trials (`.acceptance/ad33a895-0772-448a-b994-d431395a95e3/report.json`), with one provider error and one timeout while reusing an existing 16,384-context instance. It did not load or unload that instance. The preloaded instance counts for the three benchmarked models were restored after the first refreshed attempt; current configurations are recorded in LM Studio itself, not asserted from benchmark outcomes.

The harness now reads LM Studio's native loaded-instance inventory, reuses a preexisting instance (preferring the requested context), records the selected instance/context, and unloads only an instance it loaded itself. This avoids changing an existing instance's lifecycle and reports a different existing context honestly. A default remains unselected. The newer sample shows that the old four-trial 9B success is not a reliability guarantee; an idle, serialized, repeated benchmark with process-attributed peak resource metrics is still needed before recommending a default.

## Latest bounded comparison (2026-11-28)

Ran `uv run python scripts/benchmark_local_models.py --repetitions 1` on Windows 11 build 26200 with an AMD Family 26 processor and RTX 5080 (driver 621.24). The two synthetic cases per model produced the following one-sample outcomes:

| Model identifier | Read nonce | Targeted edit | Median trial seconds | Median request seconds |
|---|---:|---:|---:|---:|
| `qwen2.5-0.5b-instruct` | 0/1 | 0/1 | 2.989 | 0.304 |
| `qwen3-0.6b` | 1/1 | 0/1 | 17.256 | 1.263 |
| `qwen/qwen3.5-9b` | 1/1 | 0/1 | 12.045 | 2.666 |

All 12 proposed tool calls were parseable and schema-valid; no completion envelope was invalid. Both 0.5B runs stopped with `filesystem_worker_interrupted` before a journaled public tool call. The 0.6B edit hallucinated `expected_sha256` rather than using the hash from its read, was safely rejected as `file_changed`, repeatedly claimed the file had changed despite independent verification, and exhausted context. The 9B edit run stopped at `diagnostic_output_limit` before task execution. Both read-nonce successes reached candidate verification with the exact random marker and no file edits. The 9B trial reused a preexisting 32,768-context instance; the other models were loaded by the harness at 16,384 context. No instance was unloaded if it existed before the run.

Full per-trial tokens, request timings, host-resource samples, state journals, and fixture evidence are in `.acceptance/e41d302d-7f54-4b6d-b463-fd1bf1e819ba/report.json` and its `trial-*` subdirectories. Resource samples are host-wide, not process-attributed. This one repetition measures observed bounded behavior, not a stable completion rate; tool-schema validity did not predict success. It does not justify a production default. Broader repeated reliability, streaming, cancellation/recovery, complex coding, multi-agent behavior, and per-process peak-resource measurements remain open.

## Three-repetition comparison (2026-11-28)

Ran `uv run python scripts/benchmark_local_models.py --repetitions 3` on the same Windows 11 / RTX 5080 hardware. All models loaded at 16,384 context and were unloaded by the harness afterward; `lms ps` reported no loaded models. The 18 trials yielded 7 exact-fixture passes:

| Model identifier | Read nonce | Targeted edit | Total passed | Median trial seconds | Median request seconds |
|---|---:|---:|---:|---:|---:|
| `qwen2.5-0.5b-instruct` | 1/3 | 0/3 | 1/6 | 2.69 | 0.361 |
| `qwen3-0.6b` | 1/3 | 0/3 | 1/6 | 13.91 | 1.394 |
| `qwen/qwen3.5-9b` | 3/3 | 2/3 | 5/6 | 27.21 | 2.975 |

All 50 proposed tool calls were parseable and schema-valid, with zero invalid completion envelopes. The smaller-model edit cases blocked on exhausted iteration budget, filesystem-worker interruption, or context exhaustion; their read trials sometimes reached verification without the required nonce. The 9B model passed all three reads and two edits; its remaining edit failed with a 45-second `TimeoutError`. Model outputs and independent fixture checks remain authoritative: a schema-valid proposal did not guarantee the expected file state. The full report and per-trial SQLite journals are in `.acceptance/7319ea61-48ab-4a49-81c0-9356e5754ecd/`.

The benchmark process exited successfully and recorded `benchmark_complete: true`; Python also emitted a Windows Proactor `ConnectionResetError` callback during final connection teardown. This did not coincide with a failed report write, and no model remained loaded, but the teardown warning is retained as a harness/runtime cleanup limitation. Three repetitions of two simple cases remain too small to estimate general reliability or select a default model. Streaming, cancellation/recovery, complex coding, multi-agent reliability, and process-attributed peak-resource testing remain open.
