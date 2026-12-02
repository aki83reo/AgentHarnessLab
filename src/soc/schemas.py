"""Pydantic models for synthetic SOC evidence and evaluation cases.

Runtime records describe what a detector or log source observed. They do not
carry a verdict. Scoring lives in GoldenCase, which is loaded from
evaluation/ and is not part of RuntimeData.
"""

from __future__ import annotations

from datetime import date, datetime, timedelta
from ipaddress import IPv4Address
from typing import Annotated, Any, Literal

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, field_validator, model_validator

Severity = Literal["low", "medium", "high", "critical"]
AlertStatus = Literal["open", "closed"]
AlertCategory = Literal[
    "impossible_travel",
    "new_country_login",
    "mfa_fatigue",
    "suspicious_process",
    "bulk_data_access",
    "privileged_access",
    "sensitive_access",
    "password_spray",
]
AlertSource = Literal["identity_provider", "endpoint_agent", "cloud_storage"]
NetworkZone = Literal["corporate_office", "corporate_vpn", "untrusted"]
LoginResult = Literal["success", "failure", "mfa_challenge"]
FailureReason = Literal["invalid_password"]
MfaMethod = Literal["push", "totp"]
MfaResult = Literal["approved", "denied"]
EndpointAction = Literal["process_start", "script_execution", "usb_mount", "mdm_enroll"]
FileAction = Literal["read", "write", "copy"]
Sensitivity = Literal["public", "internal", "confidential", "restricted"]
NetworkDirection = Literal["outbound", "internal"]
ConnectionStatus = Literal["closed", "failed", "reset"]
NetworkCategory = Literal[
    "corporate_saas",
    "consumer_storage",
    "internal",
    "package_registry",
    "personal_webmail",
]
ManagementState = Literal["managed", "unmanaged"]
ComplianceStatus = Literal["compliant", "unmanaged", "non_compliant"]
TelemetryState = Literal["available", "unavailable"]
EmploymentType = Literal["employee", "contractor"]
EmploymentStatus = Literal["active"]
IncidentDisposition = Literal[
    "legitimate_activity",
    "confirmed_compromise",
    "blocked_attack",
    "policy_violation",
]
ExpectedVerdict = Literal["true_positive", "false_positive", "inconclusive"]
ExpectedDisposition = Literal[
    "confirmed_account_compromise",
    "legitimate_travel",
    "confirmed_session_takeover",
    "developer_tooling",
    "suspected_insider_data_theft",
    "approved_maintenance",
    "expected_job_function",
    "blocked_password_spray",
    "insufficient_telemetry",
    "contradictory_evidence",
]


def check_utc(value: datetime) -> datetime:
    """JSON has already been parsed. Reject a time that is not UTC."""
    if value.tzinfo is None or value.utcoffset() != timedelta(0):
        raise ValueError("timestamps must be timezone-aware UTC")
    return value


def check_ipv4(value: str) -> str:
    """Reject a value that is not an IPv4 address. The field stays a string."""
    IPv4Address(value)
    return value


# Write UTCTime instead of datetime, and IPAddress instead of str, on those fields.
# Pydantic parses the JSON first, then runs the check above.
UTCTime = Annotated[datetime, AfterValidator(check_utc)]
IPAddress = Annotated[str, AfterValidator(check_ipv4)]


class _Record(BaseModel):
    # extra="forbid" rejects a field this model does not define, including a verdict.
    model_config = ConfigDict(extra="forbid")


class User(_Record):
    user_id: str = Field(pattern=r"^usr_[a-z0-9_]+$")
    display_name: str = Field(min_length=1)
    email: str = Field(pattern=r"^[^@\s]+@northwind\.example$")
    department: str = Field(min_length=1)
    title: str = Field(min_length=1)
    manager_id: str | None = None
    office: str = Field(min_length=1)
    country: str = Field(pattern=r"^[A-Z]{2}$")
    timezone: str = Field(min_length=1)
    employment_type: EmploymentType
    status: EmploymentStatus
    hire_date: date


class TelemetryCoverage(_Record):
    identity: TelemetryState
    endpoint: TelemetryState
    file: TelemetryState
    network: TelemetryState
    dlp: TelemetryState


class Device(_Record):
    device_id: str = Field(pattern=r"^dev_[a-z0-9_]+$")
    hostname: str = Field(min_length=1)
    owner_user_id: str | None = None
    platform: Literal["macOS", "Windows"]
    os_version: str = Field(min_length=1)
    device_type: Literal["laptop"]
    management_state: ManagementState
    compliance_status: ComplianceStatus
    telemetry: TelemetryCoverage
    first_seen: UTCTime
    last_seen: UTCTime
    registered_city: str | None = None
    registered_country: str | None = Field(default=None, pattern=r"^[A-Z]{2}$")

    @model_validator(mode="after")
    def seen_window_and_ownership(self) -> Device:
        if self.last_seen < self.first_seen:
            raise ValueError("last_seen must not precede first_seen")
        unmanaged = self.owner_user_id is None
        if unmanaged and self.management_state != "unmanaged":
            raise ValueError("a device without an owner must be unmanaged")
        if unmanaged and self.compliance_status != "unmanaged":
            raise ValueError("a device without an owner must have unmanaged compliance")
        if not unmanaged and self.management_state != "managed":
            raise ValueError("a device with an owner must be managed")
        if (self.registered_city is None) != (self.registered_country is None):
            raise ValueError("registered city and country must both be set or both be empty")
        return self


class Alert(_Record):
    alert_id: str = Field(pattern=r"^alt_\d{8}_\d{3}$")
    created_at: UTCTime
    severity: Severity
    title: str = Field(min_length=1)
    category: AlertCategory
    status: AlertStatus
    user_id: str | None = None
    device_id: str | None = None
    session_id: str | None = Field(default=None, pattern=r"^ses_[a-z0-9_]+$")
    source_ip: IPAddress | None = None
    source: AlertSource
    summary: str = Field(min_length=1)


class LoginEvent(_Record):
    event_id: str = Field(pattern=r"^login_[a-z0-9_]+$")
    timestamp: UTCTime
    user_id: str
    device_id: str | None = None
    session_id: str = Field(pattern=r"^ses_[a-z0-9_]+$")
    source_ip: IPAddress
    network_zone: NetworkZone
    country: str | None = Field(default=None, pattern=r"^[A-Z]{2}$")
    city: str | None = None
    auth_method: Literal["password"]
    result: LoginResult
    failure_reason: FailureReason | None = None
    user_agent: str = Field(min_length=1)

    @model_validator(mode="after")
    def failure_reason_matches_result(self) -> LoginEvent:
        failed = self.result == "failure"
        if failed and self.failure_reason is None:
            raise ValueError("failed logins need a failure_reason")
        if not failed and self.failure_reason is not None:
            raise ValueError("only failed logins record a failure_reason")
        if (self.country is None) != (self.city is None):
            raise ValueError("city and country must both be set or both be empty")
        return self


class MfaEvent(_Record):
    event_id: str = Field(pattern=r"^mfa_[a-z0-9_]+$")
    timestamp: UTCTime
    user_id: str
    session_id: str = Field(pattern=r"^ses_[a-z0-9_]+$")
    method: MfaMethod
    result: MfaResult
    source_ip: IPAddress


class EndpointEvent(_Record):
    event_id: str = Field(pattern=r"^ep_[a-z0-9_]+$")
    timestamp: UTCTime
    device_id: str
    user_id: str
    session_id: str = Field(pattern=r"^ses_[a-z0-9_]+$")
    action: EndpointAction
    process_name: str | None = None
    parent_process: str | None = None
    target: str = Field(min_length=1)
    signed: bool | None = None


class FileActivity(_Record):
    event_id: str = Field(pattern=r"^file_[a-z0-9_]+$")
    timestamp: UTCTime
    user_id: str
    device_id: str
    session_id: str = Field(pattern=r"^ses_[a-z0-9_]+$")
    action: FileAction
    path: str = Field(min_length=1)
    sensitivity: Sensitivity
    bytes_transferred: int = Field(ge=0)


class NetworkEvent(_Record):
    event_id: str = Field(pattern=r"^net_[a-z0-9_]+$")
    timestamp: UTCTime
    user_id: str
    device_id: str
    session_id: str = Field(pattern=r"^ses_[a-z0-9_]+$")
    direction: NetworkDirection
    source_ip: IPAddress
    destination_ip: IPAddress
    destination_domain: str = Field(pattern=r"^(?:[a-z0-9-]+\.)+example$")
    destination_port: int = Field(ge=1, le=65535)
    protocol: Literal["tcp"]
    bytes_sent: int = Field(ge=0)
    bytes_received: int = Field(ge=0)
    bytes_transferred: int = Field(ge=0)
    connection_status: ConnectionStatus
    category: NetworkCategory

    @model_validator(mode="after")
    def byte_split_matches_total(self) -> NetworkEvent:
        if self.bytes_sent + self.bytes_received != self.bytes_transferred:
            raise ValueError("bytes_sent + bytes_received must equal bytes_transferred")
        return self


class DlpEvent(_Record):
    event_id: str = Field(pattern=r"^dlp_[a-z0-9_]+$")
    timestamp: UTCTime
    user_id: str
    device_id: str
    session_id: str = Field(pattern=r"^ses_[a-z0-9_]+$")
    network_event_id: str = Field(pattern=r"^net_[a-z0-9_]+$")
    source_file_event_ids: list[str] = Field(min_length=1)
    transferred_file_path: str = Field(min_length=1)
    data_classification: Sensitivity
    destination_domain: str = Field(pattern=r"^(?:[a-z0-9-]+\.)+example$")
    transfer_status: Literal["completed", "blocked"]

    @field_validator("source_file_event_ids")
    @classmethod
    def file_event_ids(cls, value: list[str]) -> list[str]:
        # This model cannot look up the file row, so the id itself has to say "file_".
        for event_id in value:
            if not event_id.startswith("file_"):
                raise ValueError("source_file_event_ids must cite file activity")
        return value


class SecurityPolicy(_Record):
    policy_id: str = Field(pattern=r"^pol_[a-z0-9_]+$")
    name: str = Field(min_length=1)
    statement: str = Field(min_length=1)
    applies_to_departments: list[str] = Field(min_length=1)
    rule: dict[str, Any]


class HistoricalIncident(_Record):
    incident_id: str = Field(pattern=r"^inc_\d{8}_[a-z0-9_]+$")
    opened_at: UTCTime
    closed_at: UTCTime
    severity: Severity
    title: str = Field(min_length=1)
    summary: str = Field(min_length=1)
    user_ids: list[str]
    disposition: IncidentDisposition
    resolution: str = Field(min_length=1)

    @model_validator(mode="after")
    def closed_after_opened(self) -> HistoricalIncident:
        if self.closed_at < self.opened_at:
            raise ValueError("closed_at must not precede opened_at")
        return self


class GoldenCase(_Record):
    case_id: str = Field(pattern=r"^gc_[a-z0-9_]+$")
    alert_id: str
    expected_verdict: ExpectedVerdict
    expected_disposition: ExpectedDisposition
    summary: str = Field(min_length=1)
    supporting_event_ids: list[str] = Field(min_length=1)
    policy_ids: list[str] = Field(min_length=1)


class RuntimeData(_Record):
    users: list[User]
    devices: list[Device]
    alerts: list[Alert]
    login_events: list[LoginEvent]
    mfa_events: list[MfaEvent]
    endpoint_events: list[EndpointEvent]
    file_activity: list[FileActivity]
    network_events: list[NetworkEvent]
    dlp_events: list[DlpEvent]
    security_policies: list[SecurityPolicy]
    historical_incidents: list[HistoricalIncident]
