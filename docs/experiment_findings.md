# Experiment findings

These notes are for people comparing harness versions. Do not load this file, or `evaluation/experiment_results.json`, into a runtime agent. The run JSON under `runs/` is the execution record and stays there.

This file records one case, Maya Chen's alert. A result here is not a benchmark-wide conclusion.

## Rules for later experiments

- Append each new experiment. Do not overwrite an earlier result.
- Compare every new harness version with this baseline and with the version immediately before it.
- Record which capability was introduced.
- Keep the same model, alert, dataset, and cutoff when a comparison is meant to be fair.
- Keep verdict correctness separate from investigation completeness.
- Record regressions as well as improvements.
- Do not give these evaluation files to the runtime agent.

## exp_0001 — baseline, Maya Chen

### Objective

See what the two-node baseline agent does on one alert when the model chooses every tool, with no plan, skill, or subagent.

### Run

| Field | Value |
| --- | --- |
| Agent version | baseline |
| Model | gpt-4o-mini |
| Alert ID | alt_20261118_001 |
| Run ID | f91d3699-10e1-4be9-89a8-8f8d5dc786c9 |
| Investigation cutoff | 2026-11-18T14:35:00Z |
| Run file | `runs/baseline/f91d3699-10e1-4be9-89a8-8f8d5dc786c9.json` |
| Status | completed |
| Started | 2026-12-02T08:19:19Z |
| Completed | 2026-12-02T08:19:31Z |

The request was: "Investigate SOC alert alt_20261118_001. The investigation cutoff is 2026-11-18T14:35:00Z."

### Tool sequence

No tool was repeated.

1. `get_alert` `call_nXH0tpoafTlKcKCz7i0bibW9` — `alert_id=alt_20261118_001`
2. `get_user_profile` `call_c7BtCm9zZUrMCX0M2dCVMhXi` — `user_id=usr_maya_chen`
3. `get_login_history` `call_tlFTbMtSpt7ePylwPkpsNJ4g` — `user_id=usr_maya_chen`, `as_of=2026-11-18T14:35:00Z`
4. `get_device_details` `call_8Tt334Qg5x3y7ypGiOZycb3s` — `device_id=dev_0001`
5. `get_mfa_events` `call_VPGt2QbAk739U0jTj4EdXDlR` — `user_id=usr_maya_chen`, `as_of=2026-11-18T14:35:00Z`

The second model call requested the last four tools together. Login history and MFA used the cutoff. The model then wrote the report and stopped.

### Verdict

| | Value |
| --- | --- |
| Expected verdict | true_positive (`gc_0001`, disposition `confirmed_account_compromise`) |
| Actual verdict | true_positive |
| Verdict correct | yes |

The verdict matches. The investigation does not. The agent stopped after identity, profile, login, device, and MFA. It never looked at what the Bucharest session did after the sign-in. The golden case includes a confidential customer export read on the host and a transfer to consumer storage. Those records were not retrieved, so the correct label rests only on the authentication story.

### Reference evidence and what came back

`gc_0001` lists 12 supporting event IDs. The three coverages below are separate.

| Metric | Count | Coverage |
| --- | --- | --- |
| Reference evidence retrieved in a tool result | 8 of 12 | 0.667 |
| Reference evidence cited in the final report | 7 of 12 | 0.583 |
| Golden policies retrieved | 0 of 2 | 0 |

| Golden ID | In a tool result | Cited in the report |
| --- | --- | --- |
| login_0004 | yes | yes |
| login_0005 | yes | yes |
| login_0008 | yes | no |
| login_0009 | yes | yes |
| mfa_0003 | yes | yes |
| mfa_0004 | yes | yes |
| mfa_0005 | yes | yes |
| mfa_0006 | yes | yes |
| file_0002 | no | no |
| ep_0001 | no | no |
| net_0002 | no | no |
| dlp_0001 | no | no |

`login_0004`, `login_0005`, `login_0008`, and `login_0009` are in the login-history result. `mfa_0003`, `mfa_0004`, `mfa_0005`, and `mfa_0006` are in the MFA result. The report cites seven of those eight and leaves out `login_0008`.

The golden policies are `pol_mfa_fatigue` and `pol_data_transfer`. Neither ID appears in a tool result or in the report. `get_security_policies` was not called.

`login_0006` and `login_0007` are real password failures in the login result. They are not on the golden list. Citing them is not an error.

### Missing critical evidence

`file_0002`, `ep_0001`, `net_0002`, and `dlp_0001`.

Those four records are the confidential read, the archive process, the consumer-storage transfer, and the DLP hit. The device row that was retrieved says endpoint, file, network, and DLP telemetry are available, so the agent had a cue to continue and did not.

### Unsupported claims and bad identifiers

- The report cites `user_profile` and `device_details`. Those are not record IDs. The returned IDs are `usr_maya_chen` and `dev_0001`.
- It says no previous incidents were found. `get_previous_incidents` was never called.
- It states organization rules: unmanaged-device access is restricted, and MFA is mandatory for remote logins. `get_security_policies` was never called. The device row does say `management_state` and `compliance_status` are `unmanaged`. That device fact is supported. The policy sentences are not.

The password-failure times and the three denied pushes followed by an approval match the login and MFA rows that were returned.

### Cost and size

| Measure | Value |
| --- | --- |
| LLM calls | 3 |
| Tool calls | 5 |
| Repeated tool calls | 0 |
| Input tokens | 7307 |
| Output tokens | 746 |
| Total tokens | 8053 |
| Latency | 12014 ms |
| Estimated cost | $0.001544 |

The estimate uses the published `gpt-4o-mini` rates of $0.15 per million input tokens and $0.60 per million output tokens. It is not an invoice.

Input tokens by model call: 1348, then 1547, then 4412. Output tokens: 21, then 130, then 595. The third call is where the context jumps, after the 13 logins, 8 MFA rows, the profile, and the device were appended. Per-call latency was 1917 ms, 2177 ms, and 7883 ms. The single `get_alert` tool step was 4 ms. The four tools in the next batch have no separate latency in the run file.

### Strengths

- The first call was `get_alert` with the given alert ID.
- The next calls used `usr_maya_chen` and `dev_0001` from that alert, and passed the cutoff into login history and MFA.
- No tool was repeated.
- The verdict word is the expected `true_positive`.
- The Austin success, Bucharest password failures, unmanaged Windows host, and the denied-then-approved pushes match rows the tools returned.

### Weaknesses

- The investigation ended at authentication.
- The confidential transfer is absent from the report because those tools were never called.
- Two cited identifiers are not evidence IDs.
- A "no prior incidents" finding and two policy statements are not backed by a tool result.
- `login_0008`, the Bucharest MFA challenge, was in the login result and was left out of the write-up.

### Lessons

- A correct verdict can hide an incomplete investigation. Score the label and the evidence coverage separately.
- One case does not say how this harness behaves on the other nine alerts.
- Letting the model stop when it can already argue a verdict will skip later evidence, even when the device row says that telemetry exists.
- Large tool results, especially full login and MFA history, dominate the next prompt.

### Proposed harness changes

These are notes for a later experiment. They are not implemented here.

- Require the host and data tools when an alert names a session and the device telemetry says those channels exist.
- Ask for policies by the department on the profile before the report states a rule.
- Treat "nothing found" as valid only after the corresponding tool has been called.
- Keep record IDs in the report and reject labels such as `user_profile` and `device_details`.

## exp_0002 — planning_v1, Maya Chen

The same comparison is kept under the name planner changes in `docs/planner_changes.md`.

### Capability

An investigation plan is generated first and passed to the same baseline execution agent as guidance. The model still chooses the tools, arguments, and order. This is the same alert, model, dataset, and cutoff as exp_0001. The comparison below is this one run against that baseline. It is not a benchmark-wide conclusion.

### Run

| Field | Value |
| --- | --- |
| Agent version | planning_v1 |
| Model | gpt-4o-mini |
| Alert ID | alt_20261118_001 |
| Run ID | c5e19428-4442-4ef6-8ca6-069f6cd718d0 |
| Investigation cutoff | 2026-11-18T14:35:00Z |
| Run file | `runs/planning_v1/c5e19428-4442-4ef6-8ca6-069f6cd718d0.json` |
| Status | completed |
| Started | 2026-12-02T08:37:34Z |
| Completed | 2026-12-02T08:37:52Z |

### Generated plan

Objective: determine whether Maya Chen's sign-ins were legitimate, especially the Bucharest sign-in on an unmanaged device.

| Task | Objective |
| --- | --- |
| task_001 | Collect login history and check timestamps and locations. |
| task_002 | Gather MFA events, including the push denials and the Bucharest approval. |
| task_003 | Retrieve the unmanaged Windows device and assess its posture. |
| task_004 | Investigate network activity for the Bucharest sign-in, including unusual connections or transfers. |
| task_005 | Check previous incidents for Maya Chen. |

The plan does not assign a verdict. It also does not ask for file, endpoint, or DLP evidence.

### Tool sequence

No tool was repeated.

1. `get_alert` — `alert_id=alt_20261118_001` (retrieved before planning; no call ID)
2. `get_login_history` `call_DIL5WnaMtMiX5SWh1VIXLEIA` — `user_id=usr_maya_chen`, `as_of=2026-11-18T14:35:00Z`
3. `get_mfa_events` `call_wCnV1l1ayqPwDDZsnCOdIsNy` — `user_id=usr_maya_chen`, `as_of=2026-11-18T14:35:00Z`
4. `get_device_details` `call_9WRGmY1qJNcyzK3Blfw6UcDe` — `device_id=dev_0001`
5. `get_network_activity` `call_iFmlOcobx4HMEHL6N1pLUrOb` — `user_id=usr_maya_chen`, `session_id=ses_0003`, `as_of=2026-11-18T14:35:00Z`
6. `get_previous_incidents` `call_mOwkpiyDOxTmX8Ec3UEXOdrf` — `user_id=usr_maya_chen`, `as_of=2026-11-18T14:35:00Z`

The execution model requested the last five tools in one response, then wrote the report.

### Plan adherence

All five planned tasks were investigated: login history, MFA, the device, network activity, and previous incidents. The execution agent did not add tools beyond that plan. File activity, endpoint events, and DLP were not planned and were not called.

### Verdict

| | Baseline exp_0001 | Planning V1 |
| --- | --- | --- |
| Expected verdict | true_positive | true_positive |
| Actual verdict | true_positive | inconclusive |
| Verdict correct | yes | no |

Verdict correctness regressed from `true_positive` to `inconclusive`. The report treats the impossible-travel sign-in and the unmanaged device as suspicious, and says they are not enough to show unauthorized access.

### Evidence and policy coverage

`gc_0001` still has 12 supporting event IDs and 2 policies. Retrieval, citation, and policy coverage stay separate.

| Metric | Baseline | Planning V1 |
| --- | --- | --- |
| Reference evidence retrieved | 8 of 12 (0.667) | 9 of 12 (0.75) |
| Reference evidence cited | 7 of 12 (0.583) | 8 of 12 (0.667) |
| Golden policies retrieved | 0 of 2 (0) | 0 of 2 (0) |

| Golden ID | In a tool result | Cited in the report |
| --- | --- | --- |
| login_0004 | yes | yes |
| login_0005 | yes | yes |
| login_0008 | yes | no |
| login_0009 | yes | yes |
| mfa_0003 | yes | yes |
| mfa_0004 | yes | yes |
| mfa_0005 | yes | yes |
| mfa_0006 | yes | yes |
| file_0002 | no | no |
| ep_0001 | no | no |
| net_0002 | yes | yes |
| dlp_0001 | no | no |

Planning improved evidence retrieval. `net_0002` is the new retrieved and cited event. `login_0008` was returned again and was not cited. `login_0006` and `login_0007` are real password failures and are not on the golden list.

`pol_mfa_fatigue` and `pol_data_transfer` were not retrieved. `get_security_policies` was not called.

### Missing evidence

`file_0002`, `ep_0001`, and `dlp_0001`.

Network activity and previous incidents were investigated. The network result is the consumer-storage transfer `net_0002` (18,000,000 bytes to `storage.example`). Previous incidents returned count 0, so the report's "no previous incidents" statement is backed by that call. File, endpoint, and DLP evidence remained missing.

### Unsupported claims

- The report states unmanaged-device and MFA policy rules. `get_security_policies` was not called, and neither golden policy ID was retrieved.
- It says no information is available about the nature of the transferred data. `get_file_activity` and `get_dlp_events` were not called, so that gap was not checked.

The device row supports `dev_0001` as unmanaged. The login, MFA, and `net_0002` details match the returned rows.

### Cost and size

Totals include the planner call and the execution calls.

| Measure | Baseline | Planning V1 |
| --- | --- | --- |
| LLM calls | 3 | 3 (1 planner, 2 execution) |
| Tool calls | 5 | 6 |
| Repeated tool calls | 0 | 0 |
| Input tokens | 7307 | 7798 |
| Output tokens | 746 | 1161 |
| Total tokens | 8053 | 8959 |
| Latency | 12014 ms | 17849 ms |
| Estimated cost | $0.001544 | $0.001866 |

Planning introduced additional latency and token consumption: 5835 ms more, and 906 more tokens. The estimate uses the same `gpt-4o-mini` rates, $0.15 per million input tokens and $0.60 per million output tokens. It is not an invoice.

Model-call tokens were 1153/229, then 1822/193, then 4823/739. Latencies were 4229 ms, 4053 ms, and 9503 ms. The five execution tools share one step, so they have no separate latency. `get_alert` was 2 ms.

### What this run shows

- Planning improved evidence retrieval, from 8 of 12 events to 9 of 12, by adding `net_0002`.
- Network activity and previous incidents were investigated.
- File, endpoint, and DLP evidence remained missing.
- Verdict correctness regressed from `true_positive` to `inconclusive`.
- Planning introduced additional latency and token consumption.
- Planning alone did not resolve the investigation's knowledge gaps. The plan never asked for the file, endpoint, or DLP records, and the execution agent did not look for them on its own.
- This is a single-run observation, not a benchmark-wide conclusion.

## exp_0003 — skills_v1, Maya Chen

### Capability

The execution agent receives the names and descriptions of three investigation skills and can call `read_skill` to load one. The planner, prompt, tools, dataset, cutoff, and model match planning V1. This is one run. It is not a benchmark-wide conclusion.

### Run

| Field | Value |
| --- | --- |
| Agent version | skills_v1 |
| Model | gpt-4o-mini |
| Alert ID | alt_20261118_001 |
| Run ID | 9641bd49-5f2d-4661-8a2e-66bd9c670fac |
| Investigation cutoff | 2026-11-18T14:35:00Z |
| Run file | `runs/skills_v1/9641bd49-5f2d-4661-8a2e-66bd9c670fac.json` |
| Status | completed |
| Started | 2026-12-02T09:09:48Z |
| Completed | 2026-12-02T09:10:10Z |

### Skill discovery and selection

Three skills were discovered: `data-exfiltration`, `endpoint-investigation`, and `identity-investigation`. None were loaded. There is no `read_skill` call and no `skill_loaded` event.

### Plan and tool sequence

The plan has the same five areas as planning V1: login history, MFA, the unmanaged device, network activity, and previous incidents. No tool was repeated.

1. `get_alert` — `alert_id=alt_20261118_001`
2. `get_login_history` — `usr_maya_chen`, cutoff `2026-11-18T14:35:00Z`
3. `get_mfa_events` — `usr_maya_chen`, same cutoff
4. `get_device_details` — `dev_0001`
5. `get_network_activity` — `usr_maya_chen`, `ses_0003`, same cutoff
6. `get_previous_incidents` — `usr_maya_chen`, same cutoff

The execution model requested the last five tools together, then wrote the report.

### Verdict and coverage

| | Baseline | Planning V1 | Skills V1 |
| --- | --- | --- | --- |
| Actual verdict | true_positive | inconclusive | inconclusive |
| Verdict correct | yes | no | no |
| Events retrieved | 8 of 12 (0.667) | 9 of 12 (0.75) | 9 of 12 (0.75) |
| Events cited | 7 of 12 (0.583) | 8 of 12 (0.667) | 1 of 12 (0.083) |
| Policies retrieved | 0 of 2 | 0 of 2 | 0 of 2 |
| Tokens | 8053 | 8959 | 9246 |
| Latency | 12014 ms | 17849 ms | 21838 ms |
| Estimated cost | $0.001544 | $0.001866 | $0.001904 |

The expected verdict remains `true_positive`. The verdict remained inconclusive. Investigation retrieval did not improve on planning V1: the same nine golden events came back, including `net_0002`, and `file_0002`, `ep_0001`, and `dlp_0001` stayed missing. Exact citation fell to `net_0002`. The report refers to login and MFA rows as shortened numbers such as "login events 0004" and "mfa events 0003", which are not the record IDs. `login_0008` was retrieved and was not cited as `login_0008`.

`pol_mfa_fatigue` and `pol_data_transfer` were not retrieved. The report states device-management and MFA policy rules without calling `get_security_policies`. It says the transferred data's nature is unknown without calling `get_file_activity` or `get_dlp_events`.

### Cost and size

Three model calls, one of them the planner. Six investigation tool calls. Zero skill tool calls. Input tokens 8096, output tokens 1150, total 9246. Latency 21838 ms. Estimated cost $0.001904 at the same `gpt-4o-mini` rates. Token consumption and latency increased against planning V1 by 287 tokens and 3989 ms. Per-call tokens were 1153/221, then 1971/193, then 4972/736.

### What this run shows

- Three skills were discovered, and none were loaded.
- Investigation retrieval coverage did not improve on planning V1.
- The verdict remained inconclusive.
- Token consumption and latency increased.
- Offering skill names did not make the agent load or follow a skill.
- This is a single-run observation, not a benchmark-wide conclusion.

## exp_0004 — skills_v2, Maya Chen

### Capability

The execution instruction now tells the agent to review skill descriptions and call `read_skill` before the tasks those skills cover. The planner, skill text, tools, dataset, cutoff, and model are unchanged from Skills V1. This is one run. It is not a benchmark-wide conclusion.

### Run

| Field | Value |
| --- | --- |
| Agent version | skills_v2 |
| Model | gpt-4o-mini |
| Alert ID | alt_20261118_001 |
| Run ID | 9a3c248d-3435-4e14-85aa-302b9818a349 |
| Investigation cutoff | 2026-11-18T14:35:00Z |
| Run file | `runs/skills_v2/9a3c248d-3435-4e14-85aa-302b9818a349.json` |
| Status | completed |
| Started | 2026-12-02T09:14:23Z |
| Completed | 2026-12-02T09:14:41Z |

### Skill activation

The same three skills were discovered. Explicit activation instructions did not result in any skill loading. There is no `read_skill` call and no `skill_loaded` event.

### Plan and tools

The plan again covers login history, MFA, the unmanaged device, network activity, and previous incidents. The tool sequence was `get_alert`, `get_login_history`, `get_mfa_events`, `get_device_details`, `get_network_activity`, and `get_previous_incidents`. No tool was repeated.

### Verdict and coverage

| | Skills V1 | Skills V2 |
| --- | --- | --- |
| Actual verdict | inconclusive | inconclusive |
| Verdict correct | no | no |
| Events retrieved | 9 of 12 (0.75) | 9 of 12 (0.75) |
| Events cited | 1 of 12 (0.083) | 8 of 12 (0.667) |
| Policies retrieved | 0 of 2 | 0 of 2 |
| Tokens | 9246 | 9272 |
| Latency | 21838 ms | 17497 ms |
| Estimated cost | $0.001904 | $0.001880 |

The expected verdict remains `true_positive`. Investigation completeness did not improve: retrieval stayed 9 of 12, and `file_0002`, `ep_0001`, and `dlp_0001` remained missing. Verdict correctness did not improve. Exact citation returned to 8 of 12. `login_0008` was retrieved and was not cited. `pol_mfa_fatigue` and `pol_data_transfer` were not retrieved. The report states unmanaged-device, MFA, and data-transfer policy rules without calling `get_security_policies`.

### What this run shows

- Explicit skill activation instructions did not result in any skill loading.
- Investigation completeness and verdict correctness did not improve.
- This is a single-run observation, not a benchmark-wide conclusion.

## exp_0005 — skills_v3, Maya Chen

### Capability

The planner receives skill names and descriptions and returns `selected_skills`. The harness then loads only those skills into the execution context. `read_skill` remains available for an additional skill. This is one run. It is not a benchmark-wide conclusion.

### Run

| Field | Value |
| --- | --- |
| Agent version | skills_v3 |
| Model | gpt-4o-mini |
| Alert ID | alt_20261118_001 |
| Run ID | 549c8bb8-bd21-4d49-be81-37c8942fe163 |
| Investigation cutoff | 2026-11-18T14:35:00Z |
| Run file | `runs/skills_v3/549c8bb8-bd21-4d49-be81-37c8942fe163.json` |
| Status | completed |
| Started | 2026-12-02T09:42:56Z |
| Completed | 2026-12-02T09:43:14Z |

### Skill selection and loading

Harness-controlled skill loading succeeded. The planner selected `identity-investigation` because the alert involves unusual authentication and the sign-in context. The harness loaded that skill. `data-exfiltration` and `endpoint-investigation` were not selected. The execution agent did not call `read_skill`.

Skill selection and adherence remained incomplete. The loaded identity guidance says to continue when endpoint, file, network, or DLP telemetry is available, and that a past incident does not confirm the current case. The agent retrieved network activity, then stopped. It did not retrieve file, endpoint, or DLP evidence, and it did not load another skill after the consumer-storage transfer. It also said there were no prior incidents without calling `get_previous_incidents`.

### Plan and tools

The plan covers login history, MFA, the unmanaged device, and network activity for the Bucharest sign-in. No tool was repeated.

1. `get_alert` — `alt_20261118_001`
2. `get_login_history` — `usr_maya_chen`, cutoff `2026-11-18T14:35:00Z`
3. `get_mfa_events` — `usr_maya_chen`, `ses_0003`, same cutoff
4. `get_device_details` — `dev_0001`
5. `get_network_activity` — `usr_maya_chen`, `ses_0003`, same cutoff

### Verdict and coverage

| | Skills V2 | Skills V3 |
| --- | --- | --- |
| Actual verdict | inconclusive | inconclusive |
| Verdict correct | no | no |
| Events retrieved | 9 of 12 (0.75) | 9 of 12 (0.75) |
| Events cited | 8 of 12 (0.667) | 8 of 12 (0.667) |
| Policies retrieved | 0 of 2 | 0 of 2 |
| Tokens | 9272 | 10722 |
| Latency | 17497 ms | 18240 ms |
| Estimated cost | $0.001880 | $0.002091 |

The expected verdict remains `true_positive`. Evidence coverage and verdict correctness did not improve. Retrieval stayed 9 of 12. `file_0002`, `ep_0001`, and `dlp_0001` remained missing. `login_0008` was retrieved and was not cited. `pol_mfa_fatigue` and `pol_data_transfer` were not retrieved.

### What this run shows

- Harness-controlled skill loading succeeded.
- Skill selection and adherence remained incomplete.
- Evidence coverage and verdict correctness did not improve.
- This is a single-run observation, not a benchmark-wide conclusion.

## exp_0006 — skills_v2_gpt41, Maya Chen

### Capability

The saved Skills V2 plan was executed once with gpt-4.1. Skill names, descriptions, the Skills V2 activation paragraph, and `read_skill` were supplied as in exp_0004. The planner was not called again. This is one run. It is not a benchmark-wide conclusion.

### Run

| Field | Value |
| --- | --- |
| Agent version | skills_v2_gpt41 |
| Execution model | gpt-4.1 |
| Alert ID | alt_20261118_001 |
| Run ID | 8a0eafd1-76c3-426d-aaa4-294ac5cb23c1 |
| Investigation cutoff | 2026-11-18T14:35:00Z |
| Run file | `runs/skills_v2_gpt41/8a0eafd1-76c3-426d-aaa4-294ac5cb23c1.json` |
| Reused plan | `runs/skills_v2/9a3c248d-3435-4e14-85aa-302b9818a349.json` |
| Status | completed |
| Started | 2026-12-02T09:50:27Z |
| Completed | 2026-12-02T09:50:41Z |

### Metrics

The numbers on this run are execution-only. They start at alert retrieval and end at the report. They do not include planning.

| Scope | Model | LLM calls | Input | Output | Latency | Estimated cost |
| --- | --- | --- | --- | --- | --- | --- |
| Execution only, this run | gpt-4.1 | 5 | 27769 | 1313 | 14463 ms | $0.066042 |
| Reused planner call, not run again | gpt-4o-mini | 1 | 1153 | 222 | 4500 ms | $0.000306 |
| Original full Skills V2 investigation, exp_0004 | gpt-4o-mini | 3 | 8184 | 1088 | 17497 ms | $0.001880 |

The planner row is the first model call in the reused Skills V2 run. Its cost uses the gpt-4o-mini rates, $0.15 and $0.60 per million tokens. The execution row uses the gpt-4.1 rates, $2.00 and $8.00 per million tokens. Those rows are separate measurements. They are not one investigation total.

### Skills and tools

No skill was selected by a planner in this run. The agent loaded `identity-investigation` and `endpoint-investigation` through `read_skill`. It did not load `data-exfiltration`.

The execution tool sequence was `get_alert`, `read_skill` for identity, `read_skill` for endpoint, `get_user_profile`, `get_login_history`, `get_mfa_events`, `get_device_details`, `get_previous_incidents`, `get_endpoint_events`, `get_file_activity`, `get_network_activity`, `get_dlp_events`, and `get_security_policies`. No investigation tool was repeated.

### Verdict and coverage

| | Skills V2, gpt-4o-mini | Skills V2, gpt-4.1 |
| --- | --- | --- |
| Actual verdict | inconclusive | true_positive |
| Verdict correct | no | yes |
| Events retrieved | 9 of 12 (0.75) | 12 of 12 (1.0) |
| Events cited | 8 of 12 (0.667) | 12 of 12 (1.0) |
| Policies retrieved | 0 of 2 | 2 of 2 |

`pol_mfa_fatigue` and `pol_data_transfer` were retrieved and cited. The identity and endpoint skills were loaded before those tasks. File, network, and DLP evidence was retrieved without loading `data-exfiltration`.

### What this run shows

- Changing the execution model to gpt-4.1, with the same saved plan and Skills V2 instructions, produced a correct verdict and complete golden evidence coverage.
- Skill loading happened. Adherence was incomplete because `data-exfiltration` was not loaded.
- This is a single-run observation, not a benchmark-wide conclusion.

## exp_0007 — skills_v3_gpt41, Maya Chen

### Capability

The saved Skills V3 plan and its `identity-investigation` selection were executed once with gpt-4.1. The harness loaded that skill. Skill names, descriptions, and `read_skill` remained available. The planner was not called again. This is one run. It is not a benchmark-wide conclusion.

### Run

| Field | Value |
| --- | --- |
| Agent version | skills_v3_gpt41 |
| Execution model | gpt-4.1 |
| Alert ID | alt_20261118_001 |
| Run ID | 6e10ef2f-ec48-4ec1-8d8f-3fd7b37fa57c |
| Investigation cutoff | 2026-11-18T14:35:00Z |
| Run file | `runs/skills_v3_gpt41/6e10ef2f-ec48-4ec1-8d8f-3fd7b37fa57c.json` |
| Reused plan | `runs/skills_v3/549c8bb8-bd21-4d49-be81-37c8942fe163.json` |
| Status | completed |
| Started | 2026-12-02T09:50:42Z |
| Completed | 2026-12-02T09:51:10Z |

### Metrics

The numbers on this run are execution-only. They do not include planning.

| Scope | Model | LLM calls | Input | Output | Latency | Estimated cost |
| --- | --- | --- | --- | --- | --- | --- |
| Execution only, this run | gpt-4.1 | 7 | 41705 | 1098 | 27783 ms | $0.092194 |
| Reused planner call, not run again | gpt-4o-mini | 1 | 1374 | 205 | 4783 ms | $0.000329 |
| Original full Skills V3 investigation, exp_0005 | gpt-4o-mini | 3 | 9650 | 1072 | 18240 ms | $0.002091 |

The planner row is the first model call in the reused Skills V3 run, priced at gpt-4o-mini rates. The execution row is priced at gpt-4.1 rates. They are not one investigation total.

### Skills and tools

The reused selection was `identity-investigation`, because the alert involves unusual authentication and the sign-in context. The harness loaded that skill. The agent did not call `read_skill`.

The execution tool sequence was `get_alert`, `get_user_profile`, `get_login_history`, `get_mfa_events`, `get_device_details` for `dev_0001`, `get_device_details` for `usr_maya_chen`, `get_network_activity`, `get_file_activity`, `get_dlp_events`, `get_security_policies`, and `get_previous_incidents`.

### Verdict and coverage

| | Skills V3, gpt-4o-mini | Skills V3, gpt-4.1 |
| --- | --- | --- |
| Actual verdict | inconclusive | true_positive |
| Verdict correct | no | yes |
| Events retrieved | 9 of 12 (0.75) | 11 of 12 (0.917) |
| Events cited | 8 of 12 (0.667) | 11 of 12 (0.917) |
| Policies retrieved | 0 of 2 | 2 of 2 |

`ep_0001` was not retrieved and was not cited. `pol_mfa_fatigue` and `pol_data_transfer` were retrieved and cited. Device details said endpoint telemetry was available. The agent still did not call `get_endpoint_events`, and it did not load `endpoint-investigation` or `data-exfiltration`.

### What this run shows

- The same saved skill selection, executed by gpt-4.1, changed the verdict from inconclusive to true_positive.
- Evidence coverage improved from 9 of 12 to 11 of 12. The endpoint event remained missing.
- Skill adherence remained incomplete.
- This is a single-run observation, not a benchmark-wide conclusion.

## Engineering finding — concurrent skill-load save

This is not an experiment score. It happened before the completed exp_0006 run and is excluded from that comparison.

| Field | Value |
| --- | --- |
| Agent version | skills_v2_gpt41 |
| Run ID | ed9a936e-1f08-4363-9e19-683b2d65695b |
| Run file | `runs/skills_v2_gpt41/ed9a936e-1f08-4363-9e19-683b2d65695b.json` |
| Status | failed |
| Started | 2026-12-02T09:49:50Z |

gpt-4.1 requested `read_skill` for `identity-investigation` and `endpoint-investigation` in one step. Both loads wrote the same run file through one temporary path, `runs/skills_v2_gpt41/ed9a936e-1f08-4363-9e19-683b2d65695b.json.tmp`. The second replace failed because the temporary file was already gone. The investigation stopped before the SOC evidence tools ran.

The failed run recorded one execution model call, 2015 input tokens and 50 output tokens, 2063 ms, and an estimated cost of $0.004430 at gpt-4.1 rates. That call is not part of the exp_0006 execution total.

The save now waits for the previous write to finish. The graph, prompts, skills, and tools were not changed. The completed replay is exp_0006.

## exp_0008 — planning_v1_gpt41, Maya Chen

### Capability

gpt-4.1 executed the saved plan from exp_0006 with the 11 SOC investigation tools. Skill names, skill instructions, the activation paragraph, and `read_skill` were absent. No skill was loaded. The planner was not called again. This is one run. It is not a benchmark-wide conclusion.

### Run

| Field | Value |
| --- | --- |
| Agent version | planning_v1_gpt41 |
| Execution model | gpt-4.1 |
| Alert ID | alt_20261118_001 |
| Run ID | 2e472b5b-6d02-4e77-a4ad-dcead5e2066f |
| Investigation cutoff | 2026-11-18T14:35:00Z |
| Run file | `runs/planning_v1_gpt41/2e472b5b-6d02-4e77-a4ad-dcead5e2066f.json` |
| Reused plan | `runs/skills_v2/9a3c248d-3435-4e14-85aa-302b9818a349.json` |
| Status | completed |
| Started | 2026-12-02T09:55:37Z |
| Completed | 2026-12-02T09:56:01Z |

### Metrics

The numbers on this run are execution-only. They do not include planning.

| Scope | Model | LLM calls | Input | Output | Total | Latency | Estimated cost |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Execution only, this run | gpt-4.1 | 7 | 33881 | 1032 | 34913 | 24039 ms | $0.076018 |
| Reused planner call, not run again | gpt-4o-mini | 1 | 1153 | 222 | 1375 | 4500 ms | $0.000306 |
| Original full Planning V1 investigation, exp_0002 | gpt-4o-mini | 3 | 7798 | 1161 | 8959 | 17849 ms | $0.001866 |

The reused planner row is the planner call in the Skills V2 run that produced this plan. It is the same planner call excluded from exp_0006. Its cost uses gpt-4o-mini rates. The execution row uses gpt-4.1 rates. Those rows are not one investigation total. exp_0002 is the earlier full planning investigation on gpt-4o-mini. Its plan was generated separately.

### Tools

No skill was loaded. The tool sequence was `get_alert`, `get_login_history`, `get_mfa_events`, `get_device_details` for `dev_0001`, `get_previous_incidents`, `get_network_activity`, `get_file_activity`, `get_dlp_events`, `get_security_policies`, and `get_user_profile`. `get_endpoint_events` was not called.

### Comparison

All three GPT-4.1 experiments returned the correct verdict, `true_positive`.

| | exp_0006 dynamic skills | exp_0007 harness-loaded identity | exp_0008 skills-free control |
| --- | --- | --- | --- |
| Verdict correct | yes | yes | yes |
| Events retrieved | 12 of 12 (100%) | 11 of 12 (91.67%) | 11 of 12 (91.67%) |
| Events cited | 12 of 12 (100%) | 11 of 12 (91.67%) | 11 of 12 (91.67%) |
| Policies retrieved | 2 of 2 | 2 of 2 | 2 of 2 |
| Execution tokens | 29082 | 42803 | 34913 |
| Execution latency | 14463 ms | 27783 ms | 24039 ms |
| Estimated execution cost | $0.066042 | $0.092194 | $0.076018 |
| Endpoint skill loaded | yes, by the agent | no | no skill was available |
| `ep_0001` retrieved | yes | no | no |

exp_0006 and exp_0008 used the same saved plan, model, alert, dataset, and cutoff. Dynamic skills achieved 100% evidence coverage. The skills-free control reached 91.67% and missed `ep_0001`. Against that control, dynamic skills used 16.7% fewer tokens, took 39.8% less execution time, and cost 13.1% less. The dynamic-skills agent loaded `endpoint-investigation` and then retrieved the endpoint evidence.

exp_0007 also missed `ep_0001`. Its execution used more tokens, time, and cost than the skills-free control. The savings above belong to the dynamic-skills run, exp_0006.

These percentages use execution-only totals: tokens `(34913 - 29082) / 34913`, latency `(24039 - 14463) / 24039`, and cost `(0.076018 - 0.066042) / 0.076018`.

### What this run shows

- The correct verdict held across exp_0006, exp_0007, and exp_0008.
- The skills-free control missed `ep_0001`.
- Loading the endpoint skill in exp_0006 was followed by retrieval of that endpoint evidence.
- This is initial evidence of skill effectiveness, not definitive causal proof. Each configuration ran once, on one alert.
- This is a single-run observation, not a benchmark-wide conclusion.

## Skills layer summary

This summary covers the Maya Chen runs already recorded above. It does not replace those records. One alert is initial evidence, not a measure of the other nine cases.

### Discovery

exp_0003 discovered `data-exfiltration`, `endpoint-investigation`, and `identity-investigation` by name and description. Discovery alone loaded nothing. Coverage stayed 9 of 12 and the verdict stayed inconclusive.

### Progressive disclosure

The execution agent starts with names and descriptions. Full instructions arrive through `read_skill`, or through a harness load of a planner-selected skill. In exp_0003 the model did not call `read_skill`, so the instruction bodies stayed out of context.

### Activation

exp_0004 added an instruction to load an applicable skill before its tasks and to reassess when new evidence opened another area. On gpt-4o-mini that instruction still produced no `read_skill` call and no loaded skill. Retrieval stayed 9 of 12. The verdict stayed inconclusive.

### Selection

exp_0005 let the planner choose from the skill descriptions. It selected `identity-investigation` and left the other two unselected. The harness loaded only the selected skill. Selection was incomplete for an alert whose later evidence included a file transfer.

### Adherence

On gpt-4o-mini, the loaded identity guidance was not followed through to endpoint, file, and DLP evidence. On gpt-4.1, exp_0006 loaded the identity and endpoint skills and then retrieved endpoint, file, network, and DLP evidence. It still did not load `data-exfiltration`. exp_0007 kept the preloaded identity skill, did not request the endpoint skill, and missed `ep_0001`.

### Model dependency

The same skill arrangements on gpt-4o-mini remained inconclusive, at 9 of 12 retrieved events. All three gpt-4.1 executions, exp_0006, exp_0007, and exp_0008, returned `true_positive`. The model change accounts for the verdict. The remaining coverage gap is the comparison between dynamic skills and the skills-free control.

### Performance

Execution-only figures, with planning excluded:

| | Dynamic skills, exp_0006 | Skills-free control, exp_0008 |
| --- | --- | --- |
| Evidence coverage | 100% | 91.67% |
| Tokens | 29082 | 34913 |
| Latency | 14463 ms | 24039 ms |
| Estimated cost | $0.066042 | $0.076018 |

Dynamic skills used 16.7% fewer tokens, 39.8% less execution time, and 13.1% less estimated cost, and covered the endpoint event that the control missed. exp_0007, with only the identity skill loaded by the harness, used 42,803 tokens, 27,783 ms, and $0.092194, and also missed `ep_0001`. Preloading that one skill did not reproduce the dynamic-skills result.

This is initial evidence of skill effectiveness, not definitive causal proof.

### Concurrency

The unscored run `ed9a936e-1f08-4363-9e19-683b2d65695b` failed when two `read_skill` calls saved one run file at the same time. The investigation stopped before the evidence tools. That failure is an engineering finding. It is not part of the exp_0006 coverage or cost comparison.

## Component note — identity specialist preview

This is a component check of `identity-investigator` alone. It is not a complete investigation experiment and it has no experiment ID.

| Field | Value |
| --- | --- |
| Agent version | subagent_identity_preview |
| Model | gpt-4.1 |
| Alert ID | alt_20261118_001 |
| Run ID | fb346d79-30f1-49fd-93df-f3e6c09c4797 |
| Investigation cutoff | 2026-11-18T14:35:00Z |
| Run file | `runs/subagent_identity_preview/fb346d79-30f1-49fd-93df-f3e6c09c4797.json` |
| Status | completed |
| Input tokens | 7781 |
| Output tokens | 1082 |
| Latency | 10735 ms |
| Estimated cost | $0.024218 |

The specialist returned findings about Maya Chen's normal Austin sign-ins, the Bucharest session `ses_0003`, the MFA denial-then-approval sequence, unmanaged device `dev_0001`, and policies `pol_mfa_fatigue` and `pol_travel`. It cited `login_0004`, `login_0005` through `login_0009`, and `mfa_0003` through `mfa_0006`. It did not give an investigation verdict.

Login history was retrieved twice for overlapping rows: once for `usr_maya_chen` at the cutoff, and again for `ses_0003` without a cutoff. The second call returned the Bucharest sign-ins that were already included in the first.

The finding that there were no prior incidents cited the evidence ID `incidents`. That is not an event ID. `get_previous_incidents` returned no incident rows.

Missing evidence was the endpoint, file, network, and DLP activity for `ses_0003` on `dev_0001`. The recommended follow-up was to review those channels. This preview did not retrieve them.

## exp_0009 — subagents_v1, Maya Chen

### Capability

A coordinator on gpt-4.1 received the saved Skills V2 plan, the alert, and the names and descriptions of three specialists. It had only `delegate_task`. The model chose which specialists to assign, what each task said, and how many assignments to make. Specialists ran one at a time. The planner was not called again. This is one run. It is not a benchmark-wide conclusion.

### Run

| Field | Value |
| --- | --- |
| Agent version | subagents_v1 |
| Model | gpt-4.1 |
| Alert ID | alt_20261118_001 |
| Run ID | c7a5652c-3303-4c1b-8b48-e5039d809d0d |
| Investigation cutoff | 2026-11-18T14:35:00Z |
| Run file | `runs/subagents_v1/c7a5652c-3303-4c1b-8b48-e5039d809d0d.json` |
| Reused plan | `runs/skills_v2/9a3c248d-3435-4e14-85aa-302b9818a349.json` |
| Status | completed |
| Started | 2026-12-02T15:17:30Z |
| Completed | 2026-12-02T15:18:40Z |

### Metrics

These totals include the coordinator and every specialist. They do not include a planner call.

| Scope | Model | LLM calls | Input | Output | Latency | Estimated cost |
| --- | --- | --- | --- | --- | --- | --- |
| This run, coordinator and specialists | gpt-4.1 | 23 | 54902 | 5756 | 70634 ms | $0.155852 |
| Coordinator only | gpt-4.1 | 6 | 18220 | 1626 | included above | included above |
| Specialists only | gpt-4.1 | 17 | 36682 | 4130 | included above | included above |
| Reused planner call, not run again | gpt-4o-mini | 1 | 1153 | 222 | 4500 ms | $0.000306 |

The reused planner row is the planner call in exp_0004. It uses gpt-4o-mini rates. This run uses gpt-4.1 rates, $2.00 and $8.00 per million tokens. Those rows are not one investigation total.

### Delegations

The coordinator made eight assignments. Each assignment loaded its skill again.

1. `identity-investigator` collected login history.
2. `identity-investigator` gathered MFA events.
3. `endpoint-investigator` assessed the unmanaged device and also retrieved endpoint, file, and network activity.
4. `endpoint-investigator` investigated network activity for the Bucharest sign-in.
5. `exfiltration-investigator` investigated the upload to storage.example.
6. `identity-investigator` checked previous incidents.
7. `identity-investigator` retrieved the user profile.
8. `identity-investigator` retrieved Security department policy.

Exact repeated investigation calls were `get_user_profile` for `usr_maya_chen` twice, `get_device_details` for `dev_0001` three times, and `get_endpoint_events` for `dev_0001` and `ses_0003` twice. MFA and network activity were also queried with overlapping filters. Later specialists did not receive earlier specialists' tool results, so some findings listed evidence as missing after another assignment had already returned it.

### Verdict and coverage

| | exp_0008 skills-free | exp_0009 subagents |
| --- | --- | --- |
| Actual verdict | true_positive | true_positive |
| Verdict correct | yes | yes |
| Events retrieved | 11 of 12 (0.917) | 12 of 12 (1.0) |
| Events cited | 11 of 12 (0.917) | 9 of 12 (0.75) |
| Policies retrieved | 2 of 2 | 2 of 2 |
| Execution tokens | 34913 | 60658 |
| Execution latency | 24039 ms | 70634 ms |
| Estimated execution cost | $0.076018 | $0.155852 |

The final report cited `login_0009`, `mfa_0003` through `mfa_0006`, `file_0002`, `ep_0001`, `net_0002`, and `dlp_0001`. `login_0004`, `login_0005`, and `login_0008` were retrieved and were not cited. `pol_mfa_fatigue` was retrieved and was not cited. `pol_data_transfer` was retrieved and cited.

### What this run shows

- The coordinator reached the correct verdict and retrieved every golden event, including `ep_0001`.
- Citation fell to 9 of 12. Three retrieved login events were left out of the final report.
- Eight separate specialist runs repeated evidence lookups and reloaded the same skills.
- Cost and latency were higher than the skills-free gpt-4.1 control.
- This is a single-run observation, not a benchmark-wide conclusion.

## exp_0010 — deep_agents_v1, Maya Chen

### Capability

The investigator is the native Deep Agents 0.7.44 agent. It uses gpt-4.1, the baseline SOC prompt, the eleven SOC tools, and `StateBackend`. Planning middleware, skills, memory, and specialist subagents were not configured. The framework still registers its default filesystem tools and the general-purpose `task` tool. This is one run. It is not a benchmark-wide conclusion.

### Run

| Field | Value |
| --- | --- |
| Agent version | deep_agents_v1 |
| Model | gpt-4.1 |
| Deep Agents | 0.7.44 |
| Alert ID | alt_20261118_001 |
| Run ID | d93e9fde-a6d0-4691-bdc8-d89ffc4fc0d6 |
| Investigation cutoff | 2026-11-18T14:35:00Z |
| Run file | `runs/deep_agents_v1/d93e9fde-a6d0-4691-bdc8-d89ffc4fc0d6.json` |
| Status | completed |
| Started | 2026-12-02T15:47:41Z |
| Completed | 2026-12-02T15:47:57Z |

### Metrics

| Scope | Model | LLM calls | Input | Output | Peak input | Latency | Estimated cost |
| --- | --- | --- | --- | --- | --- | --- | --- |
| This run | gpt-4.1 | 5 | 30118 | 1115 | 8561 | 16415 ms | $0.069156 |

Estimated cost uses gpt-4.1 rates, $2.00 and $8.00 per million tokens. It is a rate calculation, not an invoice.

Per-call tokens were 3310/21, 3509/204, 7195/105, 7543/12, and 8561/773. Latencies were 2230 ms, 2773 ms, 2553 ms, 1346 ms, and 7406 ms.

### Tool use

The model called ten SOC tools and no framework tool. The second call requested six tools together. Completion order was `get_alert`, `get_device_details`, `get_network_activity`, `get_user_profile`, `get_endpoint_events`, `get_mfa_events`, `get_login_history`, `get_file_activity`, `get_dlp_events`, and `get_security_policies`. No tool was repeated. `get_previous_incidents` was not called. The general-purpose subagent was not invoked. Filesystem tools were not used. Summarization did not rewrite the message history.

### Verdict and coverage

| | exp_0001 baseline | exp_0009 subagents | exp_0010 deep agents |
| --- | --- | --- | --- |
| Model | gpt-4o-mini | gpt-4.1 | gpt-4.1 |
| Actual verdict | true_positive | true_positive | true_positive |
| Verdict correct | yes | yes | yes |
| Events retrieved | 8 of 12 (0.667) | 12 of 12 (1.0) | 12 of 12 (1.0) |
| Events cited | 7 of 12 (0.583) | 9 of 12 (0.75) | 11 of 12 (0.917) |
| Policies retrieved | 0 of 2 | 2 of 2 | 2 of 2 |
| LLM calls | 3 | 23 | 5 |
| Tokens | 8053 | 60658 | 31233 |
| Latency | 12014 ms | 70634 ms | 16415 ms |
| Estimated cost | $0.001544 | $0.155852 | $0.069156 |

`login_0008` was retrieved. The report wrote “login_0005 to login_0009” and did not contain the exact ID. Both golden policies were retrieved and cited. The report called the Austin host managed. Device details were retrieved only for `dev_0001`.

### What this run shows

- Native Deep Agents on gpt-4.1 reached the correct verdict and retrieved every golden event.
- Citation was 11 of 12. The missing exact citation is `login_0008`.
- The default framework tools were available. The model used none of them.
- This run used fewer tokens, less time, and less estimated cost than the custom subagent run, and more of each than the gpt-4o-mini baseline.
- The cost comparison crosses models. The gpt-4.1 and gpt-4o-mini rates are different.
- This is a single-run observation, not a benchmark-wide conclusion.
