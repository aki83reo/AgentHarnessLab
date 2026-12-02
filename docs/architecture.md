# Architecture

Layer 0 is a typed dataset with a hard split between evidence and the answer key. Later layers should investigate through tools wrapped around this data. They should not import the golden cases, and they should not be given `docs/layer_00_findings.md`, which discusses the expected dispositions for human review.

## Evidence flow

```text
data/*.json
    │
    ▼
load_runtime_data()  ── validates ──►  RuntimeData
                                         users, devices, alerts,
                                         logins, mfa, endpoint,
                                         files, network, dlp,
                                         policies, historical incidents

evaluation/golden_cases.json
    │
    ▼
load_golden_cases() ── validates ──►  list[GoldenCase]
```

`load_runtime_data` only opens the eleven files named in `RUNTIME_FILES`. Alerts describe what a detector observed. A record cannot carry `expected_verdict`; the models reject unknown fields.

`src/soc/tools.py` is the investigation seam. It exposes eleven LangChain tools. Each one calls `load_runtime_data()` and returns a JSON-serializable dict. None of them load golden cases.

| Tool | Filters | Returns |
| --- | --- | --- |
| `get_alert(alert_id)` | alert id | one alert, or an error |
| `get_user_profile(user_id)` | user id | one employee. `title` is the job role |
| `get_login_history(user_id, session_id, source_ip, as_of)` | at least one of user, session, source IP | login rows, oldest first |
| `get_mfa_events(user_id, session_id, source_ip, as_of)` | at least one of user, session, source IP | MFA prompts, oldest first |
| `get_device_details(device_id, user_id, hostname)` | at least one filter | laptops, including telemetry |
| `get_endpoint_events(user_id, device_id, session_id, process_name, as_of)` | at least one filter besides as_of | endpoint rows, oldest first |
| `get_file_activity(user_id, device_id, session_id, path, as_of)` | at least one filter besides as_of | file rows. `path` is a prefix |
| `get_network_activity(user_id, device_id, session_id, source_ip, destination_ip, category, as_of)` | at least one filter besides as_of | flows, oldest first |
| `get_dlp_events(user_id, device_id, session_id, network_event_id, as_of)` | at least one filter besides as_of | DLP rows, oldest first |
| `get_security_policies(policy_id, department)` | id, department, both, or neither | one policy, the department's policies, or all eight |
| `get_previous_incidents(user_id, keyword, as_of)` | user, keyword, or both | closed incidents, oldest opening first |

Filters on one call combine with AND. `as_of` is an ISO-8601 UTC time. Event tools drop rows after that time. `get_previous_incidents` keeps an incident only when `closed_at` is at or before `as_of`. A tool returns the matching rows and does not decide what a gap means. Telemetry coverage is a field on the device, read with `get_device_details`.

## Baseline agent

`soc_agent()` in `src/soc/agent.py` is a dictionary: the name `baseline`, the model, `SOC_SYSTEM_PROMPT`, and `SOC_TOOLS`. It does not run the graph.

`get_llm()` in `src/harness/llm.py` builds one ChatOpenAI model at temperature 0. `LLM_MODEL` selects the model and defaults to `gpt-4o-mini`. The key is `OPENAI_API_KEY`, or `LLM_API_KEY` when the first variable is empty. The key is not printed and is not stored in a run file.

`build_agent()` in `src/harness/execution.py` compiles two nodes from that dictionary. `agent` sends the configured prompt, the conversation, and the bound tools to the model. `tools` runs whatever the model requested. The graph starts at `agent`. `tools_condition` routes a tool call to `tools` and a final answer to the end. `tools` always returns to `agent`. The model chooses the tools, their arguments, and when to stop. The investigation cutoff is text in the request and an optional argument on a tool. The graph does not enforce it.

`start_run` in `src/observability/run_tracker.py` takes an `agent_version` and returns the run dictionary. The same dictionary is written to `runs/<agent_version>/<run_id>.json` after it is created, after each trace event, and when the run finishes. `record_step` appends the event it is given. `finish_run` writes the final response, the measured metrics, the completion time, and the status. The file is replaced atomically. A run that never reaches `finish_run` stays `running` and keeps the steps already saved. `src/observability/tracing.py` turns model and tool messages into those trace events.

## How records join

People, devices, and sessions are the join keys.

```mermaid
erDiagram
    USER ||--o{ DEVICE : owns
    USER ||--o{ LOGIN : "signs in"
    DEVICE ||--o{ LOGIN : "seen on"
    LOGIN ||--o{ MFA : "challenged by"
    LOGIN ||--o{ ENDPOINT : "during session"
    LOGIN ||--o{ FILE_ACTIVITY : "during session"
    LOGIN ||--o{ NETWORK : "during session"
    NETWORK ||--o| DLP : "may explain"
    FILE_ACTIVITY ||--o{ DLP : "may be the source"
    USER |o--o{ ALERT : "may be the subject"
    DEVICE |o--o{ ALERT : "may be involved"
    LOGIN |o--o{ ALERT : "may be cited"
    USER }o--o{ HISTORICAL_INCIDENT : "may appear in"
    ALERT ||--|| GOLDEN_CASE : "scored by"
    GOLDEN_CASE }o--o{ POLICY : cites
```

`GOLDEN_CASE` is stored outside `data/`. The line in the diagram is a scoring relationship, not a field on the alert.

A few rules keep the joins meaningful:

- A managed device has an owner. An unmanaged device has no owner. Events may still attribute that unmanaged device to the account that authenticated.
- When a device has an owner, activity on it uses that owner's account.
- Rows in one `session_id` share a user, a device, a source IP, and a network zone.
- A completed sign-in is two login rows: `mfa_challenge` when the password is accepted, and `success` when the session is issued. MFA rows sit between those timestamps. A session that is only `failure` has no MFA row.
- File, endpoint, and network rows cite a session that already exists in the login log.
- The password-spray alert has no user, device, or session. Its attempts share one source IP and a short time window, and each attempt has its own failed session.

## Address plan

Office and VPN zones are tagged on the login row and checked against this map.

| Address | Meaning |
| --- | --- |
| `203.0.113.10` | Austin office |
| `203.0.113.20` | Chicago office |
| `203.0.113.30` | New York office |
| `203.0.113.40` | Seattle office |
| `203.0.113.60` | Denver office |
| `203.0.113.70` | San Francisco office |
| `203.0.113.15` | Internal admin host |
| `203.0.113.100` | Corporate SaaS |
| `198.51.100.21` | Corporate VPN exit, Krakow |
| `198.51.100.41` | Corporate VPN exit, London |
| `198.51.100.180` | Untrusted, Bucharest |
| `198.51.100.190` | Untrusted, Amsterdam |
| `192.0.2.44` | Untrusted, password spray |
| `192.0.2.10` | Package registry |
| `192.0.2.80` | Consumer storage |
| `192.0.2.90` | Personal webmail |

## Policies and history

Security policies are runtime data. Several rules are structured (`deny_threshold`, `weekdays`, path prefixes) so a later tool can apply them instead of guessing from prose. The statement field is the human-readable version of the same rule.

Historical incidents are closed cases from 2025 and earlier in 2026. They are available as case history. They are not the disposition of the November queue. The earliest open alert is 11 November 2026, and every historical case is closed before that.

## What an investigator has to notice

Alert text is not the whole session. Maya's identity alert is created at 14:20 UTC, after the Bucharest sign-in and before the customer-file read and the consumer-storage connection. Liam's new-country alert fires at sign-in; the sales-file reads come later. A later agent has to query a window around the alert, not stop at `summary`.
