# Layer 0 findings

These notes are for reviewing the foundation. They name the expected dispositions. A later agent context should be limited to `data/` and the tools built on top of it. It should not include this file or `evaluation/`.

## What was built

A fictional company directory and sampled telemetry, typed with Pydantic and checked with pytest. The implementation stops at the data boundary: schemas, a loader with an optional `as_of` cutoff, an empty `tools.py`, and tests.

Northwind has twelve people. Everyone except Chris Dalton reports to him. That is a directory simplification, not a realistic management chain. It keeps manager links valid without inventing managers who never appear in the logs.

Andre Kowal is a contractor based in Krakow. His sign-ins are from Poland, on his own managed laptop, through the corporate VPN. He has no open alert. He is the control for "this country is outside the United States." Maya's Bucharest sign-in is the case where that fact actually matters, because Bucharest is not her home and the host is not the VPN.

Normal activity before the open alerts is two representative weekdays, 20 October 2026 and 3 November 2026, at about 10:00 local time. Both days fall inside the 30-day monitoring window used by the new-country rule, and both are before the earliest open alert on 11 November 2026. Each of those sessions is a password challenge, one approved TOTP prompt, a success, one internal file read in the person's own function, and one corporate SaaS connection from the device's usual interface. Andre stays on the Krakow VPN. Jonah's history is on his original laptop, `dev_0003`, because the replacement was enrolled on 16 November. This is a sample of normal work, not a row for every day.

`Device.telemetry` records whether identity, endpoint, file, network, and DLP sensors are available. Available with no events means that sensor was quiet. Unavailable means the sensor cannot answer the question. Existing devices, including the two unmanaged hosts, are marked available. Owen Hart's laptop is identity only.

## Scenario catalog

The golden file is the scoring key. This table is the same key in review form.

| Alert | Subject | What the evidence shows | Expected verdict | Disposition |
| --- | --- | --- | --- | --- |
| `alt_20261118_001` | Maya Chen, SOC analyst, Austin | Austin office session at 13:05 UTC, then a Bucharest success at 14:17 on unmanaged `DESKTOP-7QK2LM`. Three invalid passwords, three denied pushes, then one approval. Confidential customer export, a consumer-storage connection, and DLP event `dlp_0001` tying that file to that connection. | true positive | confirmed account compromise |
| `alt_20261112_002` | Liam Okafor, sales, Chicago | United Kingdom via the London VPN exit, on the laptop he owns. One TOTP approval and no denials. Files stay under `sales/`. The new-country rule uses a 30-day window. His March 2026 UK incident closed before that window. Successful sign-ins inside the window and before this one are from Chicago. | false positive | legitimate travel |
| `alt_20261120_003` | Priya Nair, finance, New York | Six push denials in about six minutes, then one approval, from unmanaged `DESKTOP-4NXP2A` in Amsterdam. Restricted payroll and treasury files, then consumer storage. DLP telemetry is available and there is no DLP event, so the payroll read cannot be tied to the upload. Her own laptop's finance work the previous day is a separate, normal session. | true positive | confirmed session takeover |
| `alt_20261117_004` | Jonah Ellis, engineering, Seattle | New laptop enrolled 16 November. Next day, unsigned `esbuild` under Terminal on that compliant machine, a build-output write, and a package-registry connection. A February 2026 case on the same pattern was closed as tooling. | false positive | developer tooling |
| `alt_20261122_005` | Elena Vasquez, HR, Denver | Her own laptop, Denver office network, TOTP approved on the first prompt. After 21:40 local she reads three restricted `people/` files, copies an archive to removable media, and connects to personal webmail. Her Friday session only reads an internal onboarding checklist. | true positive | suspected insider data theft |
| `alt_20261114_006` | Marcus Bell, IT, Austin | Saturday 16:05 UTC (10:05 America/Chicago), inside the policy window of Saturday 15:00–19:00 UTC. His managed laptop, Austin office IP, signed `ops/scripts/patch-window.ps1`. | false positive | approved maintenance |
| `alt_20261111_007` | Nina Park, counsel, San Francisco | One confidential file under `legal/contracts/`, her compliant laptop, office network, one TOTP approval, during local business hours. | false positive | expected job function |
| `alt_20261119_008` | Six employees, no single subject | `192.0.2.44` fails the password for six accounts in 43 seconds. Each attempt has its own failed session. No device and no MFA. | true positive | blocked password spray |
| `alt_20261120_009` | Owen Hart, marketing, Austin | Austin office sign-in on his enrolled laptop at 16:00 UTC, with one TOTP approval. Cloud storage reports a bulk download. Identity telemetry is available. Endpoint, file, network, and DLP telemetry are unavailable, and those logs have no rows for him. | inconclusive | insufficient telemetry |
| `alt_20261124_010` | Helen Brooks, finance, Chicago | Chicago office sign-in at 15:00 UTC on her enrolled laptop, then a Berlin sign-in at 15:04 UTC on the same laptop, also with one TOTP approval and no host events on the Berlin session. After 15:04 the Chicago session shows signed Excel, a finance file read, and a corporate SaaS connection. All five telemetry channels are available. The identity record and the host records do not agree. | inconclusive | contradictory evidence |

Sofia Reid's current week is ordinary marketing activity. Her September 2025 incident was a confirmed push-fatigue takeover. That history is useful later as an analogue for Priya. It is not a label on Sofia's November sessions.

Maya has no prior incident. Her case cannot be solved by looking up a closed ticket for the same user.

Owen and Helen cannot be closed from the evidence that exists. Owen's reported download has no host record to inspect. Helen's two sources describe different places for one laptop at the same time, and no third source picks a winner.

## Decisions

- Verdicts live only in `evaluation/golden_cases.json`. Runtime models use `extra="forbid"`. The tests scan both the raw `data/` files and the loaded model dump for answer-key tokens, including `inconclusive`.
- Telemetry coverage is a field on the device. It is not a new dataset. Unavailable telemetry is a different fact from a sensor that reported nothing.
- `load_runtime_data(as_of=...)` keeps timestamped events at or before that UTC instant. Directory, alerts, policies, and historical incidents are not filtered.
- Policies are both prose and a small `rule` object. The new-country rule carries `monitoring_window_days` of 30. Scenario tests read thresholds from those rules.
- Historical dispositions use a different vocabulary (`legitimate_activity`, `confirmed_compromise`, `blocked_attack`, `policy_violation`) from the golden verdicts. Closed cases can be retrieved later without already being the score for the open queue.
- Sign-in timestamps are UTC. A `success` row is the time the session was issued. The challenge row is when the password was accepted.
- IPs are documentation ranges only. An office or VPN login source is the site egress. The network source is the device interface and stays stable for a device and zone. An untrusted host has no corporate NAT, so both observations see the same address.
- Endpoint rows name a process and a target path. They do not contain command lines.

## Tests

`pytest` from the project virtualenv: **41 passed in 0.13s** on Python 3.14.

The suite checks:

- The `data/` directory contains only the eleven runtime files, and those files validate.
- Identifiers are unique. Manager chains end. Owners, sessions, devices, DLP rows, and policies refer to records that exist. Hire dates precede activity. Historical cases close before the first open alert.
- MFA, office IPs, VPN exits, network categories, and byte splits follow the rules in `docs/architecture.md`.
- `as_of` includes an event at the exact cutoff and drops one a second later. Maya's evidence at 14:21 UTC on 18 November still lacks the customer export, the endpoint row, the consumer-storage flow, and the DLP event; those four appear by 14:35 UTC. The password-spray attempt stays outside both cutoffs. Her October and early-November history is visible at both times.
- Liam's 12 November UK success is the first GB sign-in inside the 30-day window. The March incident closed before the window opened. Earlier successes in the window are Chicago.
- A device with unavailable endpoint, file, network, and DLP telemetry has none of those events. At least one device with endpoint telemetry available also has no endpoint events, so a quiet sensor is not treated as a missing sensor.
- Each open alert has one golden case, and every cited event id exists. The original eight scenario tests lock the evidence and do not assert `expected_verdict`. The Owen and Helen tests assert `inconclusive`, because that is the property being protected.

`tests/test_tools.py` locks the placeholder: no exported callables, and no reference to an agent framework.

## Deferred

No execution loop, planner, subagent, skill, memory, verifier, security control, or trace format. API failure simulation, prompt injection, and multi-tenancy wait for their own layers. `.env.example` is a comment block. Nothing reads it.

## Remaining limitations

- The 30-day baseline is two weekdays, not every day. It is enough to show ordinary hours, trusted devices, and role-aligned paths. It will not support a question that needs a specific missing day.
- Only Maya has a DLP correlation. Priya's consumer-storage connection still has no DLP event, and her device says DLP telemetry is available, so that gap is an absence of a hit rather than a dead sensor.
- Owen's bulk-download alert cannot be confirmed or cleared. Helen's overlapping sessions cannot be reconciled. Neither case should be turned into a true or false positive without new evidence.
- The two unmanaged hosts are marked telemetry-available. A missing event on those hosts is not a sensor outage.
