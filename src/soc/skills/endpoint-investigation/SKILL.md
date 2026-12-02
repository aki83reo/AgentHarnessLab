---
name: endpoint-investigation
description: Investigate processes and host activity. Use for suspicious execution, unsigned programs, removable media, and missing endpoint telemetry.
---

# Endpoint investigation

## Investigation objective

Determine what ran on the device, whether that execution fits the user's work, and whether the host record is complete enough to decide.

## When to use

Use this skill when an alert or a session involves a process, a script, an unsigned program, a new or untrusted device, removable media, or a question about what the host did after a sign-in.

## Investigation guidance

Stay inside the investigation cutoff. Select endpoint events by the user, device, session, or process name already identified. Read each event's action, process name, parent process, target, and signature state.

A process start is who launched what. The parent process shows the launcher, such as a shell, an editor, or an installer. The target shows the script, archive, or path being acted on. An unsigned process is a lead. Combine it with the parent, the target, and the user's role before deciding what it means.

Check the device that produced the events. Compare the owner with the user in the session. Record management state and compliance status. An unmanaged device, a device with no owner, or a non-compliant device changes how much trust the host record deserves. A managed, compliant device owned by that user is the normal place for their work.

Correlate the process with file and network activity on the same device and session. A build tool that writes a build output and talks to a package registry is a different picture from a process whose target is a sensitive archive and whose session then connects to consumer storage or personal webmail. Use the timestamps only to see order. Use the shared identifiers to claim they belong together.

Legitimate developer or maintenance activity fits the user's role, runs on their enrolled device, and matches a known work pattern: a signed tool, a build or package target, or an approved maintenance window described by policy. A prior closed incident can show that the same pattern was accepted before. Malicious behaviour is execution that does not fit the role, especially an unsigned process aimed at sensitive data, launched from an unexpected parent, on a device the user does not own. Retrieve the department policy and any closed incidents before using either explanation.

If endpoint telemetry is unavailable, do not treat an empty endpoint result as a quiet host. Say the sensor cannot answer. Identity, file, network, or DLP channels may still be available on that device. Investigate the channels that are available, and state that the process question is unanswered when endpoint coverage is missing. An available channel with no events means that sensor was quiet for the filters used.

## Relevant existing tools

`get_endpoint_events`, `get_device_details`, `get_file_activity`, `get_network_activity`, `get_user_profile`, `get_previous_incidents`, `get_security_policies`.

Pass `as_of` on event lookups when a cutoff was given. `get_device_details` reports telemetry coverage for the endpoint, file, and network channels.

## Evidence requirements

Cite the returned record identifiers. Needed host evidence is the process, parent, target, and signature state; the device owner, management state, compliance status, and telemetry coverage; and the file or network events that share the device and session. Include a policy or closed-incident identifier when one is used to explain the activity.

## Common investigation mistakes

- Treating an unsigned process as malicious without the parent, the target, and the user's role.
- Treating a developer tool as safe without checking the device, the target, and the destination of the session.
- Reading an empty endpoint list as "nothing ran" when endpoint telemetry is unavailable.
- Correlating a process with a file or network flow from a different session or device.
- Stating a maintenance or developer policy, or a prior accepted incident, without retrieving that record.
