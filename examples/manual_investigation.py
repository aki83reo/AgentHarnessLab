"""Walk Maya's alert by hand, using the eleven investigation tools.

This script only retrieves evidence. It does not score the case.
"""

import json
import sys
from pathlib import Path

# Let `python examples/manual_investigation.py` find the soc package.
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from soc.tools import (  # noqa: E402
    get_alert,
    get_device_details,
    get_dlp_events,
    get_endpoint_events,
    get_file_activity,
    get_login_history,
    get_mfa_events,
    get_network_activity,
    get_previous_incidents,
    get_security_policies,
    get_user_profile,
)

ALERT_ID = "alt_20261118_001"
AS_OF = "2026-11-18T14:35:00Z"


def show(tool_name, params, result):
    print(f"\n{'=' * 72}")
    print(tool_name)
    print(f"{'=' * 72}")
    print("input:")
    print(json.dumps(params, indent=2))
    print("output:")
    print(json.dumps(result, indent=2))


# 1. Start from the alert. Every later id comes from this response.
alert_params = {"alert_id": ALERT_ID}
alert = get_alert.invoke(alert_params)
show("get_alert", alert_params, alert)

user_id = alert["user_id"]
device_id = alert["device_id"]
session_id = alert["session_id"]
source_ip = alert["source_ip"]

# 2. Who is this user?
profile_params = {"user_id": user_id}
profile = get_user_profile.invoke(profile_params)
show("get_user_profile", profile_params, profile)

# 3. All of this user's sign-ins at or before the cutoff.
history_params = {"user_id": user_id, "as_of": AS_OF}
history = get_login_history.invoke(history_params)
show("get_login_history (user history)", history_params, history)

# 4. Sign-ins that belong only to the alert's session.
session_login_params = {"session_id": session_id, "as_of": AS_OF}
session_logins = get_login_history.invoke(session_login_params)
show("get_login_history (alert session)", session_login_params, session_logins)

# 5. MFA prompts on that same session.
mfa_params = {"session_id": session_id, "source_ip": source_ip, "as_of": AS_OF}
mfa = get_mfa_events.invoke(mfa_params)
show("get_mfa_events", mfa_params, mfa)

# 6. The device named on the alert, including its telemetry coverage.
device_params = {"device_id": device_id}
device = get_device_details.invoke(device_params)
show("get_device_details", device_params, device)

# 7. Endpoint, file, network, and DLP rows for the alert session.
endpoint_params = {"session_id": session_id, "device_id": device_id, "as_of": AS_OF}
endpoint = get_endpoint_events.invoke(endpoint_params)
show("get_endpoint_events", endpoint_params, endpoint)

file_params = {"session_id": session_id, "user_id": user_id, "as_of": AS_OF}
files = get_file_activity.invoke(file_params)
show("get_file_activity", file_params, files)

network_params = {"session_id": session_id, "source_ip": source_ip, "as_of": AS_OF}
network = get_network_activity.invoke(network_params)
show("get_network_activity", network_params, network)

# The DLP lookup uses the network event id returned above, when one exists.
network_event_id = network["events"][0]["event_id"] if network["events"] else None
dlp_params = {"session_id": session_id, "network_event_id": network_event_id, "as_of": AS_OF}
dlp = get_dlp_events.invoke(dlp_params)
show("get_dlp_events", dlp_params, dlp)

# 8. Policies for the department named on the profile.
policy_params = {"department": profile["department"]}
policies = get_security_policies.invoke(policy_params)
show("get_security_policies", policy_params, policies)

# 9. Closed incidents for this user that were already closed at the cutoff.
incident_params = {"user_id": user_id, "as_of": AS_OF}
incidents = get_previous_incidents.invoke(incident_params)
show("get_previous_incidents", incident_params, incidents)
