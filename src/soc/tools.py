"""Lookups over the SOC evidence.

Each tool reads one kind of record and filters it. The caller decides what
the rows mean. These tools do not open the answer key.
"""

import logging
from datetime import datetime

from langchain_core.tools import tool

from soc.data_loader import load_runtime_data

TOOLS_IMPLEMENTED = True
logger = logging.getLogger(__name__)


def report_tool(name: str, result: dict) -> dict:
    """Log the outcome of a lookup and return the same result."""
    if "error" in result:
        logger.error("tool %s failed matches=0: %s", name, result["error"])
    else:
        matches = result["count"] if "count" in result else 1
        logger.info("tool %s completed matches=%s", name, matches)
    logger.debug("tool %s output %s", name, result)
    return result


def load_evidence(as_of: str | None = None):
    """Load the runtime evidence, optionally cut off at an ISO-8601 UTC time.

    Returns the data and the cutoff. The cutoff is None when as_of is omitted.
    Event logs are already limited to that time. Closed incidents are not, so
    a tool that reads them compares their closed_at with the cutoff.
    """
    if not as_of:
        return load_runtime_data(), None
    try:
        # The data files write UTC as 2026-11-18T14:21:00Z.
        cutoff = datetime.fromisoformat(as_of.replace("Z", "+00:00"))
    except ValueError:
        raise ValueError(f"as_of must be an ISO-8601 time, got {as_of!r}.") from None
    return load_runtime_data(as_of=cutoff), cutoff


@tool
def get_alert(alert_id: str) -> dict:
    """Retrieve one alert by alert_id.

    Returns the alert, including user_id, device_id, session_id, and source_ip.
    Returns an error when the id is unknown.
    """
    logger.info("tool get_alert started args=%s", {"alert_id": alert_id})
    data, _cutoff = load_evidence()
    for alert in data.alerts:
        if alert.alert_id == alert_id:
            return report_tool("get_alert", alert.model_dump(mode="json"))
    return report_tool("get_alert", {"error": f"No alert found for alert_id {alert_id!r}."})


@tool
def get_user_profile(user_id: str) -> dict:
    """Retrieve one employee by user_id.

    title is the job role. office and country are the office location.
    Returns an error when the id is unknown.
    """
    logger.info("tool get_user_profile started args=%s", {"user_id": user_id})
    data, _cutoff = load_evidence()
    for user in data.users:
        if user.user_id == user_id:
            return report_tool("get_user_profile", user.model_dump(mode="json"))
    return report_tool("get_user_profile", {"error": f"No employee found for user_id {user_id!r}."})


@tool
def get_login_history(
    user_id: str | None = None,
    session_id: str | None = None,
    source_ip: str | None = None,
    as_of: str | None = None,
) -> dict:
    """Retrieve login events that match every filter you pass.

    Pass at least one of user_id, session_id, or source_ip. as_of is an
    ISO-8601 UTC time. Events after as_of are left out. Events come back oldest first.
    """
    arguments = {"user_id": user_id, "session_id": session_id, "source_ip": source_ip, "as_of": as_of}
    logger.info("tool get_login_history started args=%s", arguments)
    if not user_id and not session_id and not source_ip:
        return report_tool(
            "get_login_history",
            {"error": "Provide at least one of user_id, session_id, or source_ip."},
        )
    try:
        data, _cutoff = load_evidence(as_of)
    except ValueError as exc:
        return report_tool("get_login_history", {"error": str(exc)})

    matches = []
    for event in data.login_events:
        if user_id and event.user_id != user_id:
            continue
        if session_id and event.session_id != session_id:
            continue
        if source_ip and event.source_ip != source_ip:
            continue
        matches.append(event)
    matches.sort(key=lambda event: event.timestamp)
    events = [event.model_dump(mode="json") for event in matches]
    return report_tool("get_login_history", {"count": len(events), "events": events})


@tool
def get_mfa_events(
    user_id: str | None = None,
    session_id: str | None = None,
    source_ip: str | None = None,
    as_of: str | None = None,
) -> dict:
    """Retrieve MFA prompts that match every filter you pass.

    Pass at least one of user_id, session_id, or source_ip. as_of is an
    ISO-8601 UTC time. Prompts come back oldest first.
    """
    arguments = {"user_id": user_id, "session_id": session_id, "source_ip": source_ip, "as_of": as_of}
    logger.info("tool get_mfa_events started args=%s", arguments)
    if not user_id and not session_id and not source_ip:
        return report_tool(
            "get_mfa_events",
            {"error": "Provide at least one of user_id, session_id, or source_ip."},
        )
    try:
        data, _cutoff = load_evidence(as_of)
    except ValueError as exc:
        return report_tool("get_mfa_events", {"error": str(exc)})

    matches = []
    for event in data.mfa_events:
        if user_id and event.user_id != user_id:
            continue
        if session_id and event.session_id != session_id:
            continue
        if source_ip and event.source_ip != source_ip:
            continue
        matches.append(event)
    matches.sort(key=lambda event: event.timestamp)
    events = [event.model_dump(mode="json") for event in matches]
    return report_tool("get_mfa_events", {"count": len(events), "events": events})


@tool
def get_device_details(
    device_id: str | None = None,
    user_id: str | None = None,
    hostname: str | None = None,
) -> dict:
    """Retrieve laptops that match every filter you pass.

    Pass at least one of device_id, user_id, or hostname. user_id matches the
    owner. Each laptop includes its telemetry coverage.
    """
    arguments = {"device_id": device_id, "user_id": user_id, "hostname": hostname}
    logger.info("tool get_device_details started args=%s", arguments)
    if not device_id and not user_id and not hostname:
        return report_tool(
            "get_device_details",
            {"error": "Provide at least one of device_id, user_id, or hostname."},
        )

    data, _cutoff = load_evidence()
    matches = []
    for device in data.devices:
        if device_id and device.device_id != device_id:
            continue
        if user_id and device.owner_user_id != user_id:
            continue
        if hostname and device.hostname != hostname:
            continue
        matches.append(device)
    devices = [device.model_dump(mode="json") for device in matches]
    return report_tool("get_device_details", {"count": len(devices), "devices": devices})


@tool
def get_endpoint_events(
    user_id: str | None = None,
    device_id: str | None = None,
    session_id: str | None = None,
    process_name: str | None = None,
    as_of: str | None = None,
) -> dict:
    """Retrieve endpoint events that match every filter you pass.

    Pass at least one of user_id, device_id, session_id, or process_name.
    as_of is an ISO-8601 UTC time. Events come back oldest first.
    """
    arguments = {
        "user_id": user_id,
        "device_id": device_id,
        "session_id": session_id,
        "process_name": process_name,
        "as_of": as_of,
    }
    logger.info("tool get_endpoint_events started args=%s", arguments)
    if not user_id and not device_id and not session_id and not process_name:
        return report_tool(
            "get_endpoint_events",
            {"error": "Provide at least one of user_id, device_id, session_id, or process_name."},
        )
    try:
        data, _cutoff = load_evidence(as_of)
    except ValueError as exc:
        return report_tool("get_endpoint_events", {"error": str(exc)})

    matches = []
    for event in data.endpoint_events:
        if user_id and event.user_id != user_id:
            continue
        if device_id and event.device_id != device_id:
            continue
        if session_id and event.session_id != session_id:
            continue
        if process_name and event.process_name != process_name:
            continue
        matches.append(event)
    matches.sort(key=lambda event: event.timestamp)
    events = [event.model_dump(mode="json") for event in matches]
    return report_tool("get_endpoint_events", {"count": len(events), "events": events})


@tool
def get_file_activity(
    user_id: str | None = None,
    device_id: str | None = None,
    session_id: str | None = None,
    path: str | None = None,
    as_of: str | None = None,
) -> dict:
    """Retrieve file activity that matches every filter you pass.

    Pass at least one of user_id, device_id, session_id, or path. path matches
    the start of the file path, so "finance/" keeps the finance tree. as_of is
    an ISO-8601 UTC time. Events come back oldest first.
    """
    arguments = {"user_id": user_id, "device_id": device_id, "session_id": session_id, "path": path, "as_of": as_of}
    logger.info("tool get_file_activity started args=%s", arguments)
    if not user_id and not device_id and not session_id and not path:
        return report_tool(
            "get_file_activity",
            {"error": "Provide at least one of user_id, device_id, session_id, or path."},
        )
    try:
        data, _cutoff = load_evidence(as_of)
    except ValueError as exc:
        return report_tool("get_file_activity", {"error": str(exc)})

    matches = []
    for event in data.file_activity:
        if user_id and event.user_id != user_id:
            continue
        if device_id and event.device_id != device_id:
            continue
        if session_id and event.session_id != session_id:
            continue
        if path and not event.path.startswith(path):
            continue
        matches.append(event)
    matches.sort(key=lambda event: event.timestamp)
    events = [event.model_dump(mode="json") for event in matches]
    return report_tool("get_file_activity", {"count": len(events), "events": events})


@tool
def get_network_activity(
    user_id: str | None = None,
    device_id: str | None = None,
    session_id: str | None = None,
    source_ip: str | None = None,
    destination_ip: str | None = None,
    category: str | None = None,
    as_of: str | None = None,
) -> dict:
    """Retrieve network flows that match every filter you pass.

    Pass at least one of user_id, device_id, session_id, source_ip,
    destination_ip, or category. as_of is an ISO-8601 UTC time. Flows come
    back oldest first.
    """
    arguments = {
        "user_id": user_id,
        "device_id": device_id,
        "session_id": session_id,
        "source_ip": source_ip,
        "destination_ip": destination_ip,
        "category": category,
        "as_of": as_of,
    }
    logger.info("tool get_network_activity started args=%s", arguments)
    if not any((user_id, device_id, session_id, source_ip, destination_ip, category)):
        return report_tool(
            "get_network_activity",
            {
                "error": "Provide at least one of user_id, device_id, session_id, source_ip, destination_ip, or category."
            },
        )
    try:
        data, _cutoff = load_evidence(as_of)
    except ValueError as exc:
        return report_tool("get_network_activity", {"error": str(exc)})

    matches = []
    for event in data.network_events:
        if user_id and event.user_id != user_id:
            continue
        if device_id and event.device_id != device_id:
            continue
        if session_id and event.session_id != session_id:
            continue
        if source_ip and event.source_ip != source_ip:
            continue
        if destination_ip and event.destination_ip != destination_ip:
            continue
        if category and event.category != category:
            continue
        matches.append(event)
    matches.sort(key=lambda event: event.timestamp)
    events = [event.model_dump(mode="json") for event in matches]
    return report_tool("get_network_activity", {"count": len(events), "events": events})


@tool
def get_dlp_events(
    user_id: str | None = None,
    device_id: str | None = None,
    session_id: str | None = None,
    network_event_id: str | None = None,
    as_of: str | None = None,
) -> dict:
    """Retrieve DLP events that match every filter you pass.

    Pass at least one of user_id, device_id, session_id, or network_event_id.
    as_of is an ISO-8601 UTC time. Events come back oldest first.
    """
    arguments = {
        "user_id": user_id,
        "device_id": device_id,
        "session_id": session_id,
        "network_event_id": network_event_id,
        "as_of": as_of,
    }
    logger.info("tool get_dlp_events started args=%s", arguments)
    if not user_id and not device_id and not session_id and not network_event_id:
        return report_tool(
            "get_dlp_events",
            {"error": "Provide at least one of user_id, device_id, session_id, or network_event_id."},
        )
    try:
        data, _cutoff = load_evidence(as_of)
    except ValueError as exc:
        return report_tool("get_dlp_events", {"error": str(exc)})

    matches = []
    for event in data.dlp_events:
        if user_id and event.user_id != user_id:
            continue
        if device_id and event.device_id != device_id:
            continue
        if session_id and event.session_id != session_id:
            continue
        if network_event_id and event.network_event_id != network_event_id:
            continue
        matches.append(event)
    matches.sort(key=lambda event: event.timestamp)
    events = [event.model_dump(mode="json") for event in matches]
    return report_tool("get_dlp_events", {"count": len(events), "events": events})


@tool
def get_security_policies(
    policy_id: str | None = None,
    department: str | None = None,
) -> dict:
    """Retrieve security policies by id, by department, or all of them.

    With no arguments, every policy is returned. With both arguments, the
    policy must have that id and must apply to that department.
    """
    arguments = {"policy_id": policy_id, "department": department}
    logger.info("tool get_security_policies started args=%s", arguments)
    data, _cutoff = load_evidence()
    if policy_id and not any(policy.policy_id == policy_id for policy in data.security_policies):
        return report_tool("get_security_policies", {"error": f"No policy found for policy_id {policy_id!r}."})

    matches = []
    for policy in data.security_policies:
        if policy_id and policy.policy_id != policy_id:
            continue
        if department and department not in policy.applies_to_departments:
            continue
        matches.append(policy)
    policies = [policy.model_dump(mode="json") for policy in matches]
    return report_tool("get_security_policies", {"count": len(policies), "policies": policies})


@tool
def get_previous_incidents(
    user_id: str | None = None,
    keyword: str | None = None,
    as_of: str | None = None,
) -> dict:
    """Retrieve closed incidents for a user, a keyword, or both.

    Pass at least one of user_id or keyword. The keyword is matched, without
    regard to case, against the title, summary, and resolution. as_of is an
    ISO-8601 UTC time. An incident is included only when it was already closed
    at that time. Incidents come back in the order they were opened.
    """
    arguments = {"user_id": user_id, "keyword": keyword, "as_of": as_of}
    logger.info("tool get_previous_incidents started args=%s", arguments)
    if not user_id and not keyword:
        return report_tool("get_previous_incidents", {"error": "Provide at least one of user_id or keyword."})
    try:
        data, cutoff = load_evidence(as_of)
    except ValueError as exc:
        return report_tool("get_previous_incidents", {"error": str(exc)})

    needle = keyword.lower() if keyword else None
    matches = []
    for incident in data.historical_incidents:
        if cutoff and incident.closed_at > cutoff:
            continue
        if user_id and user_id not in incident.user_ids:
            continue
        if needle:
            text = f"{incident.title} {incident.summary} {incident.resolution}".lower()
            if needle not in text:
                continue
        matches.append(incident)
    matches.sort(key=lambda incident: incident.opened_at)
    incidents = [incident.model_dump(mode="json") for incident in matches]
    return report_tool("get_previous_incidents", {"count": len(incidents), "incidents": incidents})


# The eleven investigation tools, in the order a person would meet them.
SOC_TOOLS = [
    get_alert,
    get_user_profile,
    get_login_history,
    get_mfa_events,
    get_device_details,
    get_endpoint_events,
    get_file_activity,
    get_network_activity,
    get_dlp_events,
    get_security_policies,
    get_previous_incidents,
]
