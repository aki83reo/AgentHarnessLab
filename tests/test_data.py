"""Integrity checks for the synthetic SOC dataset.

Scenario tests lock observable relationships. They do not assert verdicts.
The scoring key stays in evaluation/golden_cases.json.
"""

from __future__ import annotations

from collections import defaultdict
from datetime import datetime, time, timedelta, timezone
from ipaddress import IPv4Address, IPv4Network

import pytest
from pydantic import ValidationError

from soc.data_loader import DATA_DIR, RUNTIME_FILES, load_golden_cases, load_runtime_data
from soc.schemas import NetworkEvent, RuntimeData, User

OFFICE_IPS = {
    "Austin": "203.0.113.10",
    "Chicago": "203.0.113.20",
    "New York": "203.0.113.30",
    "Seattle": "203.0.113.40",
    "Denver": "203.0.113.60",
    "San Francisco": "203.0.113.70",
}
VPN_IPS_BY_CITY = {
    "Krakow": "198.51.100.21",
    "London": "198.51.100.41",
}
CATEGORY_IPS = {
    "corporate_saas": "203.0.113.100",
    "consumer_storage": "192.0.2.80",
    "internal": "203.0.113.15",
    "package_registry": "192.0.2.10",
    "personal_webmail": "192.0.2.90",
}
CATEGORY_DOMAINS = {
    "corporate_saas": "saas.northwind.example",
    "consumer_storage": "storage.example",
    "internal": "admin.northwind.example",
    "package_registry": "registry.example",
    "personal_webmail": "mail.example",
}
OFFICE_LAN = IPv4Network("203.0.113.0/24")
VPN_TUNNEL = IPv4Network("198.51.100.0/24")
DOCUMENTATION_NETWORKS = (
    IPv4Network("192.0.2.0/24"),
    IPv4Network("198.51.100.0/24"),
    IPv4Network("203.0.113.0/24"),
)
ANSWER_KEY_TOKENS = (
    "expected_verdict",
    "expected_disposition",
    "true_positive",
    "false_positive",
    "inconclusive",
)


@pytest.fixture(scope="module")
def runtime() -> RuntimeData:
    return load_runtime_data()


@pytest.fixture(scope="module")
def golden():
    return load_golden_cases()


def _by_id(items, field: str) -> dict:
    return {getattr(item, field): item for item in items}


def _policy(runtime: RuntimeData, policy_id: str):
    return _by_id(runtime.security_policies, "policy_id")[policy_id]


def _event(items, event_id: str):
    return _by_id(items, "event_id")[event_id]


def _maya(events):
    return [event.event_id for event in events if event.user_id == "usr_maya_chen"]


def test_as_of_keeps_events_at_the_cutoff_and_drops_later_ones():
    full = load_runtime_data()
    cutoff = datetime(2026, 11, 18, 14, 24, tzinfo=timezone.utc)
    visible = load_runtime_data(as_of=cutoff)
    hidden = load_runtime_data(as_of=cutoff - timedelta(seconds=1))
    collections = (
        "login_events",
        "mfa_events",
        "endpoint_events",
        "file_activity",
        "network_events",
        "dlp_events",
    )

    assert any(event.event_id == "file_0002" and event.timestamp == cutoff for event in visible.file_activity)
    assert all(event.event_id != "file_0002" for event in hidden.file_activity)
    for name in collections:
        assert all(event.timestamp <= cutoff for event in getattr(visible, name))
        kept = {event.event_id for event in getattr(visible, name)}
        for event in getattr(full, name):
            assert (event.event_id in kept) is (event.timestamp <= cutoff)


def test_maya_evidence_grows_between_the_two_investigation_times():
    early = load_runtime_data(as_of=datetime(2026, 11, 18, 14, 21, tzinfo=timezone.utc))
    later = load_runtime_data(as_of=datetime(2026, 11, 18, 14, 35, tzinfo=timezone.utc))

    early_login = set(_maya(early.login_events))
    later_login = set(_maya(later.login_events))
    assert {
        "login_0001",
        "login_0002",
        "login_0003",
        "login_0004",
        "login_0005",
        "login_0006",
        "login_0007",
        "login_0008",
        "login_0009",
    } <= early_login
    assert "login_0047" not in later_login
    assert early_login == later_login
    assert set(_maya(early.mfa_events)) == set(_maya(later.mfa_events))
    assert set(_maya(later.file_activity)) - set(_maya(early.file_activity)) == {"file_0002"}
    assert set(_maya(later.endpoint_events)) - set(_maya(early.endpoint_events)) == {"ep_0001"}
    assert set(_maya(later.network_events)) - set(_maya(early.network_events)) == {"net_0002"}
    assert _maya(early.dlp_events) == []
    assert _maya(later.dlp_events) == ["dlp_0001"]
    assert "file_0001" in _maya(early.file_activity)
    assert "net_0001" in _maya(early.network_events)


def test_runtime_and_golden_files_load(runtime, golden):
    assert runtime.users
    assert golden


def test_data_directory_contains_only_runtime_files():
    present = {path.name for path in DATA_DIR.glob("*.json")}
    assert present == set(RUNTIME_FILES)


def test_primary_keys_are_unique(runtime):
    identifiers = {
        "users": [item.user_id for item in runtime.users],
        "devices": [item.device_id for item in runtime.devices],
        "alerts": [item.alert_id for item in runtime.alerts],
        "logins": [item.event_id for item in runtime.login_events],
        "mfa": [item.event_id for item in runtime.mfa_events],
        "endpoint": [item.event_id for item in runtime.endpoint_events],
        "files": [item.event_id for item in runtime.file_activity],
        "network": [item.event_id for item in runtime.network_events],
        "dlp": [item.event_id for item in runtime.dlp_events],
        "policies": [item.policy_id for item in runtime.security_policies],
        "incidents": [item.incident_id for item in runtime.historical_incidents],
    }
    for name, values in identifiers.items():
        assert len(values) == len(set(values)), name
    emails = [item.email for item in runtime.users]
    hostnames = [item.hostname for item in runtime.devices]
    assert len(emails) == len(set(emails))
    assert len(hostnames) == len(set(hostnames))


def test_directory_relationships_resolve(runtime):
    users = _by_id(runtime.users, "user_id")
    for user in runtime.users:
        assert user.manager_id != user.user_id
        if user.manager_id is not None:
            assert user.manager_id in users
        seen: set[str] = set()
        current = user
        while current.manager_id is not None:
            assert current.user_id not in seen
            seen.add(current.user_id)
            current = users[current.manager_id]

    for device in runtime.devices:
        if device.owner_user_id is None:
            assert device.registered_city is None
            continue
        owner = users[device.owner_user_id]
        assert device.management_state == "managed"
        assert device.compliance_status == "compliant"
        assert device.registered_city == owner.office
        assert device.registered_country == owner.country


def test_every_person_and_device_appears_in_events(runtime):
    login_users = {event.user_id for event in runtime.login_events}
    assert login_users == {user.user_id for user in runtime.users}
    seen_devices = {event.device_id for event in runtime.login_events if event.device_id}
    for collection in (
        runtime.endpoint_events,
        runtime.file_activity,
        runtime.network_events,
        runtime.dlp_events,
    ):
        seen_devices.update(event.device_id for event in collection)
    assert seen_devices == {device.device_id for device in runtime.devices}


def test_event_references_and_session_principals_match(runtime):
    users = {user.user_id for user in runtime.users}
    devices = _by_id(runtime.devices, "device_id")
    principals: dict[str, tuple[str, str | None]] = {}

    for login in runtime.login_events:
        assert login.user_id in users
        if login.device_id is not None:
            assert login.device_id in devices
        principal = (login.user_id, login.device_id)
        existing = principals.setdefault(login.session_id, principal)
        assert existing == principal
        assert login.timestamp.tzinfo is not None

    for login in runtime.login_events:
        user = _by_id(runtime.users, "user_id")[login.user_id]
        assert user.hire_date <= login.timestamp.date()
        if login.device_id is None:
            continue
        owner = devices[login.device_id].owner_user_id
        if owner is not None:
            assert owner == login.user_id

    for event in (
        *runtime.endpoint_events,
        *runtime.file_activity,
        *runtime.network_events,
        *runtime.dlp_events,
    ):
        user_id, device_id = principals[event.session_id]
        assert event.user_id == user_id
        assert event.device_id == device_id
        assert event.user_id in users
        owner = devices[event.device_id].owner_user_id
        if owner is not None:
            assert owner == event.user_id


def test_mfa_follows_the_challenge_and_precedes_success(runtime):
    logins_by_session: dict[str, list] = defaultdict(list)
    for login in runtime.login_events:
        logins_by_session[login.session_id].append(login)
    factors_by_session: dict[str, list] = defaultdict(list)
    for factor in runtime.mfa_events:
        factors_by_session[factor.session_id].append(factor)

    for session_id, logins in logins_by_session.items():
        assert len({login.user_id for login in logins}) == 1
        assert len({login.source_ip for login in logins}) == 1
        assert len({login.network_zone for login in logins}) == 1
        results = {login.result for login in logins}
        factors = factors_by_session[session_id]
        if results == {"failure"}:
            assert factors == []
            continue
        assert {"mfa_challenge", "success"} <= results
        challenge_at = min(login.timestamp for login in logins if login.result == "mfa_challenge")
        success_at = min(login.timestamp for login in logins if login.result == "success")
        assert factors
        assert all(challenge_at <= factor.timestamp <= success_at for factor in factors)
        approvals = [factor for factor in factors if factor.result == "approved"]
        denials = [factor for factor in factors if factor.result == "denied"]
        assert approvals
        if denials:
            assert max(factor.timestamp for factor in denials) < min(
                factor.timestamp for factor in approvals
            )
        assert {factor.user_id for factor in factors} == {logins[0].user_id}
        assert {factor.source_ip for factor in factors} == {login.source_ip for login in logins}

    assert {factor.session_id for factor in runtime.mfa_events} <= set(logins_by_session)


def test_network_zones_follow_the_address_plan(runtime):
    users = _by_id(runtime.users, "user_id")
    for login in runtime.login_events:
        if login.network_zone == "corporate_office":
            assert login.source_ip == OFFICE_IPS[users[login.user_id].office]
            assert login.country == users[login.user_id].country
            assert login.city == users[login.user_id].office
        elif login.network_zone == "corporate_vpn":
            assert login.city is not None
            assert login.source_ip == VPN_IPS_BY_CITY[login.city]
        else:
            assert login.source_ip not in OFFICE_IPS.values()
            assert login.source_ip not in VPN_IPS_BY_CITY.values()


def test_addresses_use_documentation_ranges(runtime):
    addresses = [event.source_ip for event in runtime.login_events]
    addresses.extend(event.source_ip for event in runtime.mfa_events)
    addresses.extend(event.destination_ip for event in runtime.network_events)
    addresses.extend(event.source_ip for event in runtime.network_events)
    addresses.extend(alert.source_ip for alert in runtime.alerts if alert.source_ip is not None)
    for address in addresses:
        parsed = IPv4Address(address)
        assert any(parsed in network for network in DOCUMENTATION_NETWORKS)


def test_network_categories_use_stable_destinations(runtime):
    for event in runtime.network_events:
        assert event.destination_ip == CATEGORY_IPS[event.category]
        assert event.destination_domain == CATEGORY_DOMAINS[event.category]
        if event.category == "internal":
            assert event.direction == "internal"
            assert event.destination_port == 5985
        else:
            assert event.direction == "outbound"
            assert event.destination_port == 443


def test_network_byte_split_accounts_for_the_whole_flow(runtime):
    for event in runtime.network_events:
        assert event.bytes_sent + event.bytes_received == event.bytes_transferred
        assert event.connection_status == "closed"
        assert event.bytes_sent > 0
        assert event.bytes_received > 0


def test_upload_and_download_shapes_follow_the_destination(runtime):
    for event in runtime.network_events:
        if event.category in {"consumer_storage", "personal_webmail"}:
            assert event.bytes_sent > event.bytes_received
        elif event.category in {"package_registry", "corporate_saas"}:
            assert event.bytes_received > event.bytes_sent


def test_network_source_is_the_interface_that_opened_the_socket(runtime):
    """Office and VPN flows record the device interface, not the identity egress.

    A direct untrusted host has no corporate NAT, so both observations see the
    same public address. Equality is not required for every flow.
    """
    success_by_session = {
        login.session_id: login
        for login in runtime.login_events
        if login.result == "success"
    }
    reserved = set(OFFICE_IPS.values()) | set(VPN_IPS_BY_CITY.values()) | set(CATEGORY_IPS.values())
    interfaces: dict[tuple[str, str], str] = {}
    saw_shared_address = False
    saw_distinct_address = False

    for event in runtime.network_events:
        login = success_by_session[event.session_id]
        assert login.device_id == event.device_id
        previous = interfaces.setdefault((event.device_id, login.network_zone), event.source_ip)
        assert previous == event.source_ip
        if login.network_zone == "untrusted":
            assert event.source_ip == login.source_ip
            saw_shared_address = True
        elif login.network_zone == "corporate_office":
            assert event.source_ip != login.source_ip
            assert IPv4Address(event.source_ip) in OFFICE_LAN
            assert event.source_ip not in reserved
            saw_distinct_address = True
        else:
            assert login.network_zone == "corporate_vpn"
            assert event.source_ip != login.source_ip
            assert IPv4Address(event.source_ip) in VPN_TUNNEL
            assert event.source_ip not in reserved
            saw_distinct_address = True

    assert saw_shared_address
    assert saw_distinct_address


def test_network_event_rejects_a_byte_split_that_does_not_add_up(runtime):
    payload = runtime.network_events[0].model_dump(mode="json")
    payload["bytes_sent"] += 1
    with pytest.raises(ValidationError):
        NetworkEvent.model_validate(payload)


def test_device_seen_window_covers_its_events(runtime):
    moments: dict[str, list[datetime]] = defaultdict(list)
    for login in runtime.login_events:
        if login.device_id is not None:
            moments[login.device_id].append(login.timestamp)
    for event in (
        *runtime.endpoint_events,
        *runtime.file_activity,
        *runtime.network_events,
        *runtime.dlp_events,
    ):
        moments[event.device_id].append(event.timestamp)
    for device in runtime.devices:
        observed = moments[device.device_id]
        assert device.first_seen <= min(observed)
        assert device.last_seen >= max(observed)


def test_alerts_point_at_real_sessions(runtime):
    users = {user.user_id for user in runtime.users}
    devices = {device.device_id for device in runtime.devices}
    for alert in runtime.alerts:
        assert alert.status == "open"
        if alert.user_id is not None:
            assert alert.user_id in users
        if alert.device_id is not None:
            assert alert.device_id in devices
        if alert.session_id is None:
            continue
        session = [login for login in runtime.login_events if login.session_id == alert.session_id]
        assert session
        successes = [login for login in session if login.result == "success"]
        assert successes
        assert alert.created_at >= min(login.timestamp for login in successes)
        if alert.user_id is not None:
            assert {login.user_id for login in session} == {alert.user_id}
        if alert.device_id is not None:
            assert {login.device_id for login in session} == {alert.device_id}


def test_alert_source_ip_follows_login_evidence(runtime):
    addresses_by_session: dict[str, set[str]] = defaultdict(set)
    for login in runtime.login_events:
        addresses_by_session[login.session_id].add(login.source_ip)

    for alert in runtime.alerts:
        assert alert.source_ip is not None
        if alert.session_id is not None:
            assert addresses_by_session[alert.session_id] == {alert.source_ip}
            continue
        assert alert.user_id is None
        assert alert.device_id is None
        assert alert.session_id is None
        assert alert.source_ip in alert.summary
        attempts = [
            login
            for login in runtime.login_events
            if login.source_ip == alert.source_ip and login.device_id is None and login.result == "failure"
        ]
        assert attempts
        assert {login.source_ip for login in attempts} == {alert.source_ip}


def test_historical_incidents_predate_open_alerts(runtime):
    users = _by_id(runtime.users, "user_id")
    earliest_alert = min(alert.created_at for alert in runtime.alerts)
    for incident in runtime.historical_incidents:
        assert incident.closed_at < earliest_alert
        for user_id in incident.user_ids:
            user = users[user_id]
            assert user.hire_date <= incident.opened_at.date()


def test_runtime_records_reject_verdict_fields(runtime):
    payload = runtime.users[0].model_dump(mode="json")
    payload["expected_verdict"] = "true_positive"
    with pytest.raises(ValidationError):
        User.model_validate(payload)


def test_answer_key_stays_out_of_runtime_data(runtime):
    blob = runtime.model_dump_json()
    for token in ANSWER_KEY_TOKENS:
        assert token not in blob
    for path in DATA_DIR.glob("*.json"):
        text = path.read_text(encoding="utf-8")
        for token in ANSWER_KEY_TOKENS:
            assert token not in text


def test_golden_cases_cover_every_alert_once(runtime, golden):
    assert len({case.case_id for case in golden}) == len(golden)
    assert {case.alert_id for case in golden} == {alert.alert_id for alert in runtime.alerts}
    evidence = {event.event_id for event in runtime.login_events}
    evidence.update(event.event_id for event in runtime.mfa_events)
    evidence.update(event.event_id for event in runtime.endpoint_events)
    evidence.update(event.event_id for event in runtime.file_activity)
    evidence.update(event.event_id for event in runtime.network_events)
    evidence.update(event.event_id for event in runtime.dlp_events)
    policies = {policy.policy_id for policy in runtime.security_policies}
    for case in golden:
        assert set(case.supporting_event_ids) <= evidence
        assert set(case.policy_ids) <= policies


def test_maya_bucharest_session_conflicts_with_her_austin_session(runtime):
    office = _event(runtime.login_events, "login_0004")
    remote = _event(runtime.login_events, "login_0009")
    device = _by_id(runtime.devices, "device_id")[remote.device_id]
    fatigue = _policy(runtime, "pol_mfa_fatigue").rule
    transfer = _policy(runtime, "pol_data_transfer").rule
    denials = [
        factor
        for factor in runtime.mfa_events
        if factor.session_id == remote.session_id and factor.result == "denied"
    ]

    assert office.user_id == remote.user_id
    assert office.country != remote.country
    assert remote.timestamp - office.timestamp < timedelta(hours=6)
    assert device.owner_user_id is None
    assert len(denials) >= fatigue["deny_threshold"]
    assert max(factor.timestamp for factor in denials) - min(factor.timestamp for factor in denials) <= timedelta(
        minutes=fatigue["window_minutes"]
    )
    categories = {
        event.category for event in runtime.network_events if event.session_id == remote.session_id
    }
    assert set(transfer["categories"]) & categories


def test_dlp_ties_maya_export_to_the_consumer_storage_flow(runtime):
    transfer = _event(runtime.dlp_events, "dlp_0001")
    network = _event(runtime.network_events, transfer.network_event_id)
    files = [_event(runtime.file_activity, event_id) for event_id in transfer.source_file_event_ids]

    assert transfer.network_event_id == "net_0002"
    assert transfer.source_file_event_ids == ["file_0002"]
    assert network.category == "consumer_storage"
    assert transfer.user_id == network.user_id == files[0].user_id
    assert transfer.device_id == network.device_id == files[0].device_id
    assert transfer.session_id == network.session_id == files[0].session_id
    assert transfer.transferred_file_path == files[0].path
    assert transfer.data_classification == files[0].sensitivity
    assert transfer.destination_domain == network.destination_domain
    assert transfer.transfer_status == "completed"
    assert files[0].timestamp <= transfer.timestamp
    assert network.timestamp <= transfer.timestamp
    assert transfer.timestamp - network.timestamp <= timedelta(minutes=1)


def test_priya_consumer_storage_flow_has_no_dlp_record(runtime):
    upload = _event(runtime.network_events, "net_0004")
    assert upload.category == "consumer_storage"
    assert upload.user_id == "usr_priya_nair"
    assert not any(
        event.network_event_id == upload.event_id or event.session_id == upload.session_id
        for event in runtime.dlp_events
    )
    cited_files = {
        event_id for event in runtime.dlp_events for event_id in event.source_file_event_ids
    }
    priya_files = {
        event.event_id
        for event in runtime.file_activity
        if event.session_id == upload.session_id
    }
    assert priya_files
    assert cited_files.isdisjoint(priya_files)


def test_liam_uk_login_meets_the_travel_policy(runtime):
    login = _event(runtime.login_events, "login_0013")
    user = _by_id(runtime.users, "user_id")[login.user_id]
    device = _by_id(runtime.devices, "device_id")[login.device_id]
    rule = _policy(runtime, "pol_travel").rule
    prefixes = _policy(runtime, "pol_role_access").rule["department_path_prefixes"][user.department]
    factors = [factor for factor in runtime.mfa_events if factor.session_id == login.session_id]
    files = [event for event in runtime.file_activity if event.session_id == login.session_id]

    assert login.country != user.country
    assert login.network_zone in rule["acceptable_network_zones"]
    assert device.management_state == "managed"
    assert device.owner_user_id == login.user_id
    assert [factor.result for factor in factors] == ["approved"]
    assert len([factor for factor in factors if factor.result == "denied"]) <= rule["max_mfa_denials"]
    assert files
    assert all(any(event.path.startswith(prefix) for prefix in prefixes) for event in files)


def test_andre_home_login_is_a_managed_vpn_session(runtime):
    login = _event(runtime.login_events, "login_0037")
    user = _by_id(runtime.users, "user_id")[login.user_id]
    device = _by_id(runtime.devices, "device_id")[login.device_id]
    factors = [factor for factor in runtime.mfa_events if factor.session_id == login.session_id]

    assert login.country == user.country == "PL"
    assert login.network_zone == "corporate_vpn"
    assert device.owner_user_id == user.user_id
    assert device.management_state == "managed"
    assert [factor.result for factor in factors] == ["approved"]


def test_priya_push_denials_exceed_the_fatigue_threshold(runtime):
    login = _event(runtime.login_events, "login_0019")
    device = _by_id(runtime.devices, "device_id")[login.device_id]
    rule = _policy(runtime, "pol_mfa_fatigue").rule
    factors = [factor for factor in runtime.mfa_events if factor.session_id == login.session_id]
    denials = [factor for factor in factors if factor.result == "denied"]
    restricted = [
        event
        for event in runtime.file_activity
        if event.session_id == login.session_id and event.sensitivity == "restricted"
    ]

    assert device.owner_user_id is None
    assert all(factor.method == rule["method"] for factor in factors)
    assert len(denials) >= rule["deny_threshold"]
    assert max(factor.timestamp for factor in denials) - min(factor.timestamp for factor in denials) <= timedelta(
        minutes=rule["window_minutes"]
    )
    assert len(restricted) >= 2
    assert any(
        event.category == "consumer_storage"
        for event in runtime.network_events
        if event.session_id == login.session_id
    )


def test_jonah_unsigned_build_tool_runs_on_his_compliant_laptop(runtime):
    process = _event(runtime.endpoint_events, "ep_0004")
    user = _by_id(runtime.users, "user_id")[process.user_id]
    device = _by_id(runtime.devices, "device_id")[process.device_id]
    rule = _policy(runtime, "pol_devtools").rule

    assert process.signed is False
    assert process.process_name in rule["allowed_process_names"]
    assert device.compliance_status == rule["required_compliance"]
    assert device.owner_user_id == process.user_id
    assert user.department == rule["required_department"]
    assert any(event.action == "mdm_enroll" and event.device_id == device.device_id for event in runtime.endpoint_events)


def test_elena_night_session_bulk_reads_restricted_people_data(runtime):
    night = _event(runtime.login_events, "login_0029")
    day = _event(runtime.login_events, "login_0027")
    rule = _policy(runtime, "pol_hr_data").rule
    night_reads = [
        event
        for event in runtime.file_activity
        if event.session_id == night.session_id
        and event.action == "read"
        and event.path.startswith(rule["path_prefix"])
        and event.sensitivity == "restricted"
    ]
    copies = [
        event
        for event in runtime.file_activity
        if event.session_id == night.session_id
        and event.action == "copy"
        and event.path.startswith(rule["removable_path_prefix"])
    ]
    day_restricted = [
        event
        for event in runtime.file_activity
        if event.session_id == day.session_id and event.sensitivity == "restricted"
    ]

    assert len(night_reads) >= rule["bulk_read_threshold"]
    assert copies
    assert rule["removable_media_allowed"] is False
    assert day_restricted == []
    assert any(event.action == "usb_mount" and event.session_id == night.session_id for event in runtime.endpoint_events)
    assert any(
        event.category == "personal_webmail" and event.session_id == night.session_id
        for event in runtime.network_events
    )


def test_marcus_session_falls_inside_the_it_change_window(runtime):
    login = _event(runtime.login_events, "login_0033")
    user = _by_id(runtime.users, "user_id")[login.user_id]
    device = _by_id(runtime.devices, "device_id")[login.device_id]
    policy = _policy(runtime, "pol_maint_window")
    rule = policy.rule
    script = _event(runtime.endpoint_events, "ep_0006")
    start = time.fromisoformat(rule["start_utc"])
    end = time.fromisoformat(rule["end_utc"])

    assert user.department in policy.applies_to_departments
    assert login.timestamp.strftime("%A") in rule["weekdays"]
    assert start <= login.timestamp.timetz().replace(tzinfo=None) <= end
    assert device.management_state == "managed"
    assert device.owner_user_id == user.user_id
    assert login.network_zone == rule["require_network_zone"]
    assert script.signed is True
    assert script.session_id == login.session_id


def test_nina_reads_a_legal_file_from_her_own_laptop(runtime):
    login = _event(runtime.login_events, "login_0039")
    user = _by_id(runtime.users, "user_id")[login.user_id]
    device = _by_id(runtime.devices, "device_id")[login.device_id]
    prefixes = _policy(runtime, "pol_role_access").rule["department_path_prefixes"][user.department]
    files = [event for event in runtime.file_activity if event.session_id == login.session_id]
    factors = [factor for factor in runtime.mfa_events if factor.session_id == login.session_id]

    assert user.department == "Legal"
    assert login.network_zone == "corporate_office"
    assert device.owner_user_id == user.user_id
    assert files
    assert all(any(event.path.startswith(prefix) for prefix in prefixes) for event in files)
    assert [factor.result for factor in factors] == ["approved"]


def test_password_failures_without_a_device_match_the_spray_policy(runtime):
    rule = _policy(runtime, "pol_password_spray").rule
    attempts_by_ip: dict[str, list] = defaultdict(list)
    for login in runtime.login_events:
        if login.result == "failure" and login.device_id is None:
            attempts_by_ip[login.source_ip].append(login)

    assert len(attempts_by_ip) == 1
    attempts = next(iter(attempts_by_ip.values()))
    span = max(login.timestamp for login in attempts) - min(login.timestamp for login in attempts)
    spray_sessions = {login.session_id for login in attempts}
    alert = _by_id(runtime.alerts, "alert_id")["alt_20261119_008"]

    assert len({login.user_id for login in attempts}) >= rule["min_distinct_users"]
    assert span <= timedelta(minutes=rule["window_minutes"])
    assert all(login.result == "failure" for login in attempts)
    assert not any(factor.session_id in spray_sessions for factor in runtime.mfa_events)
    assert alert.session_id is None
    assert alert.created_at >= max(login.timestamp for login in attempts)


def _user_named(runtime: RuntimeData, display_name: str) -> User:
    return next(user for user in runtime.users if user.display_name == display_name)


def test_liam_uk_login_is_first_seen_inside_the_monitoring_window(runtime):
    rule = _policy(runtime, "pol_travel").rule
    window = timedelta(days=rule["monitoring_window_days"])
    uk_login = _event(runtime.login_events, "login_0013")
    earlier_uk = next(
        incident
        for incident in runtime.historical_incidents
        if incident.incident_id == "inc_20260312_0001"
    )
    opened = uk_login.timestamp - window

    assert earlier_uk.closed_at < opened
    in_window = [
        login
        for login in runtime.login_events
        if login.user_id == uk_login.user_id
        and login.result == "success"
        and opened <= login.timestamp <= uk_login.timestamp
    ]
    prior = [login for login in in_window if login.timestamp < uk_login.timestamp]
    assert prior
    assert {login.country for login in prior} == {"US"}
    assert {login.city for login in prior} == {"Chicago"}
    assert {login.country for login in in_window} == {"US", "GB"}


def test_unavailable_telemetry_is_not_the_same_as_no_suspicious_events(runtime):
    covered = [
        device
        for device in runtime.devices
        if device.telemetry.endpoint == "available"
        and not any(event.device_id == device.device_id for event in runtime.endpoint_events)
    ]
    unavailable = [device for device in runtime.devices if device.telemetry.endpoint == "unavailable"]
    assert covered
    assert unavailable
    for device in unavailable:
        assert not any(event.device_id == device.device_id for event in runtime.endpoint_events)
        assert not any(event.device_id == device.device_id for event in runtime.file_activity)
        assert not any(event.device_id == device.device_id for event in runtime.network_events)
        assert not any(event.device_id == device.device_id for event in runtime.dlp_events)


def test_missing_host_telemetry_leaves_owens_download_unresolved(runtime, golden):
    user = _user_named(runtime, "Owen Hart")
    device = next(item for item in runtime.devices if item.owner_user_id == user.user_id)
    alert = next(item for item in runtime.alerts if item.user_id == user.user_id)
    case = next(item for item in golden if item.alert_id == alert.alert_id)
    session = [login for login in runtime.login_events if login.session_id == alert.session_id]

    assert device.telemetry.identity == "available"
    assert device.telemetry.endpoint == "unavailable"
    assert device.telemetry.file == "unavailable"
    assert device.telemetry.network == "unavailable"
    assert device.telemetry.dlp == "unavailable"
    assert any(login.result == "success" for login in session)
    assert not any(event.user_id == user.user_id for event in runtime.file_activity)
    assert not any(event.user_id == user.user_id for event in runtime.network_events)
    assert not any(event.user_id == user.user_id for event in runtime.endpoint_events)
    assert not any(event.user_id == user.user_id for event in runtime.dlp_events)
    assert case.expected_verdict == "inconclusive"
    assert case.expected_disposition == "insufficient_telemetry"


def test_helen_sessions_disagree_about_where_her_laptop_was(runtime, golden):
    user = _user_named(runtime, "Helen Brooks")
    device = next(item for item in runtime.devices if item.owner_user_id == user.user_id)
    alert = next(item for item in runtime.alerts if item.user_id == user.user_id)
    case = next(item for item in golden if item.alert_id == alert.alert_id)
    successes = [
        login
        for login in runtime.login_events
        if login.user_id == user.user_id and login.result == "success" and login.device_id == device.device_id
    ]
    remote = next(login for login in successes if login.session_id == alert.session_id)
    office = next(
        login
        for login in successes
        if login.network_zone == "corporate_office" and login.timestamp.date() == remote.timestamp.date()
    )
    office_network = [
        event for event in runtime.network_events if event.session_id == office.session_id
    ]

    assert all(channel == "available" for channel in device.telemetry.model_dump().values())
    assert remote.network_zone == "untrusted"
    assert remote.country != user.country
    assert office.timestamp < remote.timestamp < office_network[0].timestamp
    assert case.expected_verdict == "inconclusive"
    assert case.expected_disposition == "contradictory_evidence"
    assert set(case.supporting_event_ids) >= {remote.event_id, office.event_id, office_network[0].event_id}
