# AgentHarnessLab

A small lab for building an agent harness one layer at a time. The use case is a security analyst working an open queue of identity, endpoint, and data-loss alerts at a fictional company, Northwind.

The question the later layers will have to answer is: given an alert and the evidence around it, is this a true positive, and what should the disposition be? This repository does not answer that question in the evidence itself. Layer 0 only builds the records, the schemas, and the checks that keep those records consistent.

## Current boundary

**Layer 0 is the only implemented layer.** `src/soc/tools.py` is a placeholder. There is no model client, agent loop, planner, subagent, skill, memory store, or vector database.

Do not start the next layer until that step is explicitly approved.

## Roadmap

| Layer | Focus | Status |
| --- | --- | --- |
| 0 | Project skeleton, synthetic SOC data, schemas, consistency tests | Done |
| 1 | Agent execution loop | Not started |
| 2 | Planning | Not started |
| 3 | Subagents | Not started |
| 4 | Skills | Not started |
| 5 | Context engineering | Not started |
| 6 | Memory | Not started |
| 7 | Verification | Not started |
| 8 | Security | Not started |
| 9 | Observability | Not started |

## Layout

```text
AgentHarnessLab/
├── data/                         Runtime evidence. Safe to show an investigator.
├── evaluation/golden_cases.json  Scoring key. Not runtime evidence.
├── src/soc/                      Schemas, loader, and the empty tool module.
├── tests/                        Referential integrity and scenario facts.
├── docs/                         Architecture and the Layer 0 review notes.
├── .env.example                  Unused in this layer.
├── requirements.txt
└── pyproject.toml                Lets pytest import the soc package from src/.
```

`data/` contains employees, devices, alerts, sign-ins, MFA, endpoint telemetry, file activity, network connections, security policies, and closed historical incidents. Those closed incidents are case history an analyst could look up. They are not labels for the open alerts.

`evaluation/golden_cases.json` is the only file with `expected_verdict`. The loader that reads `data/` does not open it.

## Run the checks

Python 3.11 or newer:

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
pytest
```

## What the data is

Northwind is fictional. Mailboxes use `@northwind.example`. Every IP address is in an RFC 5737 documentation range (`192.0.2.0/24`, `198.51.100.0/24`, or `203.0.113.0/24`). Nothing here is a procedure for attacking a real environment.

The open queue has ten alerts. Four are true positives, four are false positives, and two are inconclusive, scored only in the golden file. Andre Kowal and Chris Dalton have no open alert. Sofia Reid's ordinary week, plus sampled weekday activity for the directory, gives the queue normal activity to compare against.


## Work with me

Building an AI agent with MCP tools? I offer 1:1 AI security reviews and Agentic AI mentoring on weekends (IST):

**[Book a session on Topmate](https://topmate.io/ashis_deb)** — agent threat modelling, MCP tool permissions, prompt-injection defence, and GenAI/AI-security interview prep.
