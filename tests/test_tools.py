"""The first three investigation tools, called the way an agent would call them."""

import inspect

import soc.tools as tools


def test_maya_alert_returns_the_bucharest_session():
    alert = tools.get_alert.invoke({"alert_id": "alt_20261118_001"})

    assert alert["user_id"] == "usr_maya_chen"
    assert alert["device_id"] == "dev_0001"
    assert alert["session_id"] == "ses_0003"
    assert alert["source_ip"] == "198.51.100.180"
    assert "error" not in alert


def test_unknown_alert_is_a_clear_miss():
    result = tools.get_alert.invoke({"alert_id": "alt_00000000_000"})
    assert result == {"error": "No alert found for alert_id 'alt_00000000_000'."}


def test_maya_profile_returns_her_role_and_office():
    profile = tools.get_user_profile.invoke({"user_id": "usr_maya_chen"})

    assert profile["display_name"] == "Maya Chen"
    assert profile["department"] == "Security"
    assert profile["title"] == "SOC Analyst"
    assert profile["office"] == "Austin"
    assert profile["country"] == "US"


def test_unknown_user_is_a_clear_miss():
    result = tools.get_user_profile.invoke({"user_id": "usr_nobody"})
    assert result == {"error": "No employee found for user_id 'usr_nobody'."}


def test_maya_login_history_by_session_is_the_bucharest_sign_in():
    result = tools.get_login_history.invoke({"session_id": "ses_0003"})

    assert result["count"] == 5
    assert [event["event_id"] for event in result["events"]] == [
        "login_0005",
        "login_0006",
        "login_0007",
        "login_0008",
        "login_0009",
    ]
    assert result["events"][0]["timestamp"] < result["events"][-1]["timestamp"]
    assert {event["user_id"] for event in result["events"]} == {"usr_maya_chen"}


def test_password_spray_history_is_the_six_failures_from_one_address():
    result = tools.get_login_history.invoke({"source_ip": "192.0.2.44"})

    assert result["count"] == 6
    assert [event["event_id"] for event in result["events"]] == [
        "login_0042",
        "login_0043",
        "login_0044",
        "login_0045",
        "login_0046",
        "login_0047",
    ]
    assert {event["result"] for event in result["events"]} == {"failure"}
    assert len({event["user_id"] for event in result["events"]}) == 6


def test_login_filters_combine_with_and():
    result = tools.get_login_history.invoke(
        {"user_id": "usr_maya_chen", "source_ip": "192.0.2.44"}
    )
    assert [event["event_id"] for event in result["events"]] == ["login_0047"]


def test_login_history_respects_as_of():
    result = tools.get_login_history.invoke(
        {"session_id": "ses_0003", "as_of": "2026-11-18T14:10:04Z"}
    )
    assert [event["event_id"] for event in result["events"]] == [
        "login_0005",
        "login_0006",
        "login_0007",
        "login_0008",
    ]


def test_login_history_requires_a_filter_and_reports_an_empty_match():
    missing_filter = tools.get_login_history.invoke({})
    assert missing_filter == {
        "error": "Provide at least one of user_id, session_id, or source_ip."
    }

    empty = tools.get_login_history.invoke({"session_id": "ses_does_not_exist"})
    assert empty == {"count": 0, "events": []}


def test_tools_do_not_read_the_answer_key():
    source = inspect.getsource(tools)
    assert "load_golden_cases" not in source
    assert "evaluation" not in source


def test_maya_session_shows_denials_then_the_upload_and_dlp():
    prompts = tools.get_mfa_events.invoke({"session_id": "ses_0003"})
    device = tools.get_device_details.invoke({"device_id": "dev_0001"})
    files = tools.get_file_activity.invoke({"session_id": "ses_0003"})
    flows = tools.get_network_activity.invoke({"session_id": "ses_0003"})
    dlp = tools.get_dlp_events.invoke({"session_id": "ses_0003"})

    assert [event["result"] for event in prompts["events"]] == [
        "denied",
        "denied",
        "denied",
        "approved",
    ]
    assert device["devices"][0]["management_state"] == "unmanaged"
    assert device["devices"][0]["owner_user_id"] is None
    assert files["events"][0]["event_id"] == "file_0002"
    assert files["events"][0]["sensitivity"] == "confidential"
    assert flows["events"][0]["event_id"] == "net_0002"
    assert flows["events"][0]["category"] == "consumer_storage"
    assert dlp["events"][0]["event_id"] == "dlp_0001"
    assert dlp["events"][0]["network_event_id"] == "net_0002"
    assert dlp["events"][0]["source_file_event_ids"] == ["file_0002"]


def test_priya_upload_has_no_dlp_hit_on_a_live_sensor():
    files = tools.get_file_activity.invoke({"session_id": "ses_0008"})
    flows = tools.get_network_activity.invoke({"session_id": "ses_0008", "category": "consumer_storage"})
    dlp = tools.get_dlp_events.invoke({"user_id": "usr_priya_nair"})

    assert [event["event_id"] for event in files["events"]] == ["file_0006", "file_0007"]
    assert {event["sensitivity"] for event in files["events"]} == {"restricted"}
    assert flows["events"][0]["event_id"] == "net_0004"
    assert flows["events"][0]["destination_ip"] == "192.0.2.80"
    assert dlp == {"count": 0, "events": []}


def test_jonah_unsigned_build_tool_matches_the_engineering_policy():
    events = tools.get_endpoint_events.invoke({"user_id": "usr_jonah_ellis", "process_name": "esbuild"})
    flows = tools.get_network_activity.invoke({"session_id": "ses_0011", "category": "package_registry"})
    policy = tools.get_security_policies.invoke({"policy_id": "pol_devtools", "department": "Engineering"})
    history = tools.get_previous_incidents.invoke({"user_id": "usr_jonah_ellis", "keyword": "esbuild"})

    assert events["events"][0]["event_id"] == "ep_0004"
    assert events["events"][0]["signed"] is False
    assert events["events"][0]["device_id"] == "dev_0004"
    assert flows["events"][0]["event_id"] == "net_0005"
    assert flows["events"][0]["bytes_received"] > flows["events"][0]["bytes_sent"]
    assert policy["policies"][0]["rule"]["type"] == "developer_tooling"
    assert history["incidents"][0]["incident_id"] == "inc_20260211_0001"


def test_owen_telemetry_is_on_the_device_and_his_host_logs_are_empty():
    device = tools.get_device_details.invoke({"user_id": "usr_owen_hart"})
    files = tools.get_file_activity.invoke({"user_id": "usr_owen_hart"})
    endpoint = tools.get_endpoint_events.invoke({"user_id": "usr_owen_hart"})
    network = tools.get_network_activity.invoke({"user_id": "usr_owen_hart"})
    dlp = tools.get_dlp_events.invoke({"user_id": "usr_owen_hart"})

    coverage = device["devices"][0]["telemetry"]
    assert coverage["identity"] == "available"
    assert coverage["file"] == "unavailable"
    assert coverage["endpoint"] == "unavailable"
    assert coverage["network"] == "unavailable"
    assert coverage["dlp"] == "unavailable"
    assert files == endpoint == network == dlp == {"count": 0, "events": []}


def test_helen_office_session_has_host_evidence_and_the_berlin_session_does_not():
    device = tools.get_device_details.invoke({"hostname": "CHI-LPT-HBROOKS"})
    office_files = tools.get_file_activity.invoke({"session_id": "ses_0051"})
    office_endpoint = tools.get_endpoint_events.invoke({"session_id": "ses_0051"})
    office_network = tools.get_network_activity.invoke({"session_id": "ses_0051"})
    berlin_endpoint = tools.get_endpoint_events.invoke({"session_id": "ses_0052"})
    berlin_network = tools.get_network_activity.invoke({"session_id": "ses_0052"})

    assert device["devices"][0]["telemetry"]["endpoint"] == "available"
    assert office_files["events"][0]["path"].startswith("finance/")
    assert office_endpoint["events"][0]["signed"] is True
    assert office_network["events"][0]["category"] == "corporate_saas"
    assert berlin_endpoint == {"count": 0, "events": []}
    assert berlin_network == {"count": 0, "events": []}


def test_password_spray_address_never_reached_mfa():
    prompts = tools.get_mfa_events.invoke({"source_ip": "192.0.2.44"})
    flows = tools.get_network_activity.invoke({"source_ip": "198.51.100.180", "destination_ip": "192.0.2.80"})

    assert prompts == {"count": 0, "events": []}
    assert [event["event_id"] for event in flows["events"]] == ["net_0002"]


def test_policies_can_be_one_a_department_or_all():
    one = tools.get_security_policies.invoke({"policy_id": "pol_hr_data"})
    people = tools.get_security_policies.invoke({"department": "People"})
    everyone = tools.get_security_policies.invoke({})

    assert one["policies"][0]["policy_id"] == "pol_hr_data"
    assert "pol_hr_data" in {policy["policy_id"] for policy in people["policies"]}
    assert "pol_devtools" not in {policy["policy_id"] for policy in people["policies"]}
    assert everyone["count"] == 8


def test_previous_incidents_honor_keyword_and_as_of():
    liam = tools.get_previous_incidents.invoke(
        {"user_id": "usr_liam_okafor", "keyword": "United Kingdom"}
    )
    too_early = tools.get_previous_incidents.invoke(
        {"user_id": "usr_liam_okafor", "as_of": "2026-03-12T16:39:59Z"}
    )
    missing = tools.get_previous_incidents.invoke({})

    assert liam["incidents"][0]["incident_id"] == "inc_20260312_0001"
    assert too_early == {"count": 0, "incidents": []}
    assert missing == {"error": "Provide at least one of user_id or keyword."}


def test_event_tools_reject_a_missing_filter_and_return_an_empty_list():
    missing = tools.get_file_activity.invoke({})
    unknown = tools.get_endpoint_events.invoke({"device_id": "dev_missing"})
    quiet_laptop = tools.get_endpoint_events.invoke({"device_id": "dev_maya_mbp"})

    assert missing == {"error": "Provide at least one of user_id, device_id, session_id, or path."}
    assert unknown == {"count": 0, "events": []}
    assert quiet_laptop == {"count": 0, "events": []}
