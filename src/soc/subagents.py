"""Configurations for SOC specialist subagents.

These dictionaries name each specialist, its skill, and the tools it may use.
Nothing in this module runs a specialist or decides an investigation verdict.
"""

from soc.tools import SOC_TOOLS

MODEL_NAME = "gpt-4.1"

# The main agent owns the verdict. Every specialist reports evidence instead.
FINDINGS = (
    "Report only findings that the retrieved evidence supports. "
    "Cite the exact evidence ID for each finding. "
    "State which relevant evidence is missing. "
    "State which questions remain unresolved. "
    "Do not decide the overall investigation verdict. The main agent decides that."
)


def allowed_tools(names: list[str]) -> list:
    """Return the existing SOC tools named here, in the given order."""
    by_name = {tool.name: tool for tool in SOC_TOOLS}
    missing = [name for name in names if name not in by_name]
    if missing:
        raise ValueError("Unknown SOC tool: " + ", ".join(missing))
    return [by_name[name] for name in names]


IDENTITY_INVESTIGATOR = {
    "name": "identity-investigator",
    "description": "Authentication, MFA, user behaviour, and device trust.",
    "model_name": MODEL_NAME,
    "instructions": (
        "Investigate authentication, MFA, user behaviour, and device trust. "
        "Use the identity-investigation skill. "
        + FINDINGS
    ),
    "skill_name": "identity-investigation",
    "tools": allowed_tools(
        [
            "get_user_profile",
            "get_login_history",
            "get_mfa_events",
            "get_device_details",
            "get_previous_incidents",
            "get_security_policies",
        ]
    ),
}

ENDPOINT_INVESTIGATOR = {
    "name": "endpoint-investigator",
    "description": "Process execution, host activity, and suspicious file operations.",
    "model_name": MODEL_NAME,
    "instructions": (
        "Investigate process execution, host activity, and suspicious file operations. "
        "Use the endpoint-investigation skill. "
        + FINDINGS
    ),
    "skill_name": "endpoint-investigation",
    "tools": allowed_tools(
        [
            "get_endpoint_events",
            "get_device_details",
            "get_file_activity",
            "get_network_activity",
            "get_user_profile",
            "get_previous_incidents",
            "get_security_policies",
        ]
    ),
}

EXFILTRATION_INVESTIGATOR = {
    "name": "exfiltration-investigator",
    "description": "Sensitive file access, outbound transfers, and DLP confirmation.",
    "model_name": MODEL_NAME,
    "instructions": (
        "Investigate sensitive file access, outbound transfers, and DLP confirmation. "
        "Use the data-exfiltration skill. "
        + FINDINGS
    ),
    "skill_name": "data-exfiltration",
    "tools": allowed_tools(
        [
            "get_file_activity",
            "get_endpoint_events",
            "get_network_activity",
            "get_dlp_events",
            "get_device_details",
            "get_user_profile",
            "get_security_policies",
        ]
    ),
}

SUBAGENTS = [
    IDENTITY_INVESTIGATOR,
    ENDPOINT_INVESTIGATOR,
    EXFILTRATION_INVESTIGATOR,
]
