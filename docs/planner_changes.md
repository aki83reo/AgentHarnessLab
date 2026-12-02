# Planner changes

These notes compare the planning-enabled investigation with the original baseline. Do not load this file, `docs/experiment_findings.md`, or `evaluation/experiment_results.json` into a runtime agent. The run JSON stays at `runs/planning_v1/c5e19428-4442-4ef6-8ca6-069f6cd718d0.json`.

The scored record is `exp_0002` in `evaluation/experiment_results.json`. This is one run of Maya Chen's alert, not a benchmark-wide conclusion.

## What changed

An investigation plan is generated first and passed to the same baseline execution agent as guidance. The model still chooses the tools, arguments, and order. The model, alert, dataset, and cutoff match baseline `exp_0001`.

| Field | Value |
| --- | --- |
| Agent version | planning_v1 |
| Model | gpt-4o-mini |
| Alert ID | alt_20261118_001 |
| Run ID | c5e19428-4442-4ef6-8ca6-069f6cd718d0 |
| Investigation cutoff | 2026-11-18T14:35:00Z |
| Started | 2026-12-02T08:37:34Z |
| Completed | 2026-12-02T08:37:52Z |

## Generated plan

Objective: determine whether Maya Chen's sign-ins were legitimate, especially the Bucharest sign-in on an unmanaged device.

| Task | Objective |
| --- | --- |
| task_001 | Collect login history and check timestamps and locations. |
| task_002 | Gather MFA events, including the push denials and the Bucharest approval. |
| task_003 | Retrieve the unmanaged Windows device and assess its posture. |
| task_004 | Investigate network activity for the Bucharest sign-in, including unusual connections or transfers. |
| task_005 | Check previous incidents for Maya Chen. |

The plan does not assign a verdict. It does not ask for file, endpoint, or DLP evidence. All five tasks were executed. The execution agent did not add tools beyond the plan.

## Tool sequence

No tool was repeated.

1. `get_alert` — `alert_id=alt_20261118_001` (retrieved before planning)
2. `get_login_history` — `user_id=usr_maya_chen`, `as_of=2026-11-18T14:35:00Z`
3. `get_mfa_events` — `user_id=usr_maya_chen`, `as_of=2026-11-18T14:35:00Z`
4. `get_device_details` — `device_id=dev_0001`
5. `get_network_activity` — `user_id=usr_maya_chen`, `session_id=ses_0003`, `as_of=2026-11-18T14:35:00Z`
6. `get_previous_incidents` — `user_id=usr_maya_chen`, `as_of=2026-11-18T14:35:00Z`

## Comparison with the baseline

| | Baseline exp_0001 | Planning V1 |
| --- | --- | --- |
| Expected verdict | true_positive | true_positive |
| Actual verdict | true_positive | inconclusive |
| Verdict correct | yes | no |
| Events retrieved | 8 of 12 (0.667) | 9 of 12 (0.75) |
| Events cited | 7 of 12 (0.583) | 8 of 12 (0.667) |
| Policies retrieved | 0 of 2 | 0 of 2 |
| Missing events | file_0002, ep_0001, net_0002, dlp_0001 | file_0002, ep_0001, dlp_0001 |
| LLM calls | 3 | 3 (1 planner, 2 execution) |
| Tool calls | 5 | 6 |
| Tokens | 8053 | 8959 |
| Latency | 12014 ms | 17849 ms |
| Estimated cost | $0.001544 | $0.001866 |

`net_0002` is the added retrieved and cited event. `login_0008` was returned and was not cited. `pol_mfa_fatigue` and `pol_data_transfer` were not retrieved. The cost uses `gpt-4o-mini` rates of $0.15 per million input tokens and $0.60 per million output tokens. It is not an invoice. Planner tokens and latency are included.

## What this run shows

- Planning improved evidence retrieval.
- Network activity and previous incidents were investigated. Previous incidents returned count 0.
- File, endpoint, and DLP evidence remained missing.
- Verdict correctness regressed from `true_positive` to `inconclusive`.
- Planning introduced additional latency and token consumption.
- Planning alone did not resolve the investigation's knowledge gaps.
- This is a single-run observation, not a benchmark-wide conclusion.
