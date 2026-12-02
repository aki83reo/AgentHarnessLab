---
name: data-exfiltration
description: Investigate whether sensitive data left the organization. Use for file access, archives, outbound transfers, and DLP confirmation.
---

# Data exfiltration

## Investigation objective

Determine whether a user accessed sensitive data and whether that data was transferred outside the organization.

## When to use

Use this skill when an alert or an earlier session involves a sensitive file, an archive, removable media, a large outbound transfer, consumer storage, personal webmail, or a DLP event.

## Investigation guidance

Keep the investigation inside the cutoff. Choose filters from identifiers already in hand: user, device, session, path, destination, or a known event identifier. A shared session or device identifier places a file, a process, and a network flow in the same activity. Shared session and device identifiers alone do not confirm the identity of transferred files.

Identify sensitive access from file actions and the sensitivity label. Read, write, and copy are different actions. Confidential and restricted paths matter more than public or internal paths in the user's own work. Compare the path with the user's department and role before treating a read as unexpected.

Look for archive creation and related endpoint activity on the same device and session. An archive tool, a copy onto removable media, or a script whose target is a sensitive path is a staging lead. Note the process name, parent process, target, and whether the process was signed.

Review outbound network flows for the same session. Record the destination domain, category, direction, and bytes sent. Consumer storage and personal webmail are external destinations. Corporate SaaS and internal flows are a different category. Large bytes sent make a flow more important. They do not by themselves name the file.

Use DLP to confirm the file identity. A DLP row names the transferred path, the classification, the destination, the network event it belongs to, and the file events it came from. Correlate those identifiers with the file row and the network row. The DLP link is what names the file that moved.

Outbound traffic is a transfer of bytes. Confirmed data exfiltration is a sensitive file tied to an external destination by a DLP row. A sensitive read with no outbound flow, or an outbound flow with no identified file, is incomplete. Say which link is missing.

Check policies that apply to the user's department before calling a transfer a policy violation. Report records that conflict, such as a path in a file event that differs from the path on the DLP row. Report a missing link when file, endpoint, network, or DLP telemetry is available and that lookup was not run, or when it was run and returned no row. If the device says a channel is unavailable, the empty result means the sensor cannot answer.

## Relevant existing tools

`get_file_activity`, `get_endpoint_events`, `get_network_activity`, `get_dlp_events`, `get_device_details`, `get_user_profile`, `get_security_policies`.

`get_dlp_events` can be filtered by `network_event_id`. `get_file_activity` can be filtered by the start of a path. Pass `as_of` on event lookups when a cutoff was given.

## Evidence requirements

Cite the returned record identifiers. A complete account includes the file path, action, and sensitivity; any process that staged or archived it; the outbound destination, category, and bytes; and any DLP row that connects a file event to a network event. Include the policy identifier when a rule is applied.

## Common investigation mistakes

- Calling every outbound flow exfiltration before a file is identified.
- Calling a sensitive read exfiltration when no transfer is tied to that file.
- Joining a file and a network flow that do not share a session, device, or DLP link.
- Stating a data-transfer policy without retrieving it.
- Saying the file contents are unknown without checking file activity and DLP when those channels are available.
- Ignoring a conflict between the path, classification, or destination on two records.
