---
name: identity-investigation
description: Investigate who signed in, from where, and on which device. Use for unusual authentication, MFA fatigue, device trust, and suspicious sessions.
---

# Identity investigation

## Investigation objective

Decide whether the authentication activity matches the user's normal access, and whether the session still needs host and data investigation.

## When to use

Use this skill when an alert involves a sign-in, an account, a source address, repeated prompts, a new or untrusted device, or a session whose user is in question.

## Investigation guidance

Start from the alert. Take the user, device, session, and source address it names, and stay inside the investigation cutoff.

Establish normal behaviour from the user's office, country, role, and department, and from their other sign-ins before the alert. Compare city, country, network zone, device, and time of day with that history. A single new place is a lead. It becomes unusual when it conflicts with the user's usual location or device, or when the time gap makes both sessions hard to reconcile.

Read the authentication sequence for the session under review. Note password failures, MFA challenges, denied prompts, and the prompt that was approved. Repeated denied pushes followed by an approval on the same session are an MFA-fatigue pattern. Record the method, push or TOTP, and the source address on each prompt.

Assess the device separately from the sign-in result. Check the owner, management state, compliance status, and which telemetry channels are available. A device with no owner is unmanaged. A managed, compliant device owned by the same user is a different trust situation. A new first-seen time on the device matters when it lines up with the suspicious session.

Tie login and MFA rows to the same session, device, and source address before treating them as one access. A failed attempt and a later success can be the same session or two different ones. Use the session identifier to keep them apart.

Suspicious authentication is a pattern: unusual location, an untrusted device, or a fatigue sequence. Confirmed compromise needs that pattern plus evidence of what this session did afterward. Historical incidents provide context but do not independently confirm a current compromise. Authentication evidence alone supports suspicion. It does not finish the investigation when the device can still show endpoint, file, network, or DLP activity.

Continue the investigation when a session succeeded and any of those telemetry channels are available. Also continue when a denied-prompt sequence ended in approval, when the device is unmanaged or not owned by the user, or when prior closed incidents show a related pattern. Choose the later lookups from what those records contain. An empty result is meaningful only after the lookup was run. If a channel is unavailable, say that the sensor cannot answer.

Check policies for the user's department before stating an authentication or device rule. Check closed incidents for the user before saying there is no prior case.

## Relevant existing tools

`get_alert`, `get_user_profile`, `get_login_history`, `get_mfa_events`, `get_device_details`, `get_previous_incidents`, `get_security_policies`.

When the session needs follow-up, the host and data tools are `get_endpoint_events`, `get_file_activity`, `get_network_activity`, and `get_dlp_events`. Pass `as_of` on event lookups when a cutoff was given.

## Evidence requirements

Cite the returned record identifiers. Useful identity evidence is the user's usual location and role, the login results and failure reasons, the MFA results, and the device owner, management state, compliance status, and telemetry coverage. State which session, device, and source address those rows share.

## Common investigation mistakes

- Treating the alert summary as a fact before the records are retrieved.
- Using one tool order for every alert.
- Calling a successful unusual sign-in a confirmed compromise before looking at the session's later activity.
- Saying no prior incidents or stating a policy rule without retrieving those records.
- Treating an empty event list as "nothing happened" when the device's telemetry for that channel is unavailable.
- Citing a tool name instead of the record identifier that was returned.
