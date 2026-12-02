"""Load the SOC evidence from data/, and the answer key from evaluation/.

The answer key is a separate function on purpose. An investigation should not
be able to open it as if it were another log.
"""

from __future__ import annotations

import json
import logging
from datetime import datetime, timedelta
from pathlib import Path

from soc.schemas import GoldenCase, RuntimeData

# These are the only evidence files this loader opens.
RUNTIME_FILES: tuple[str, ...] = (
    "users.json",
    "devices.json",
    "alerts.json",
    "login_events.json",
    "mfa_events.json",
    "endpoint_events.json",
    "file_activity.json",
    "network_events.json",
    "dlp_events.json",
    "security_policies.json",
    "historical_incidents.json",
)

# as_of can drop rows from these logs. The other files have no event timestamp,
# so a time cutoff leaves them as they are.
EVENT_LOGS: tuple[str, ...] = (
    "login_events",
    "mfa_events",
    "endpoint_events",
    "file_activity",
    "network_events",
    "dlp_events",
)

# data_loader.py is at src/soc/data_loader.py. parents[2] is the repo root.
ROOT = Path(__file__).resolve().parents[2]
DATA_DIR = ROOT / "data"
GOLDEN_CASES_PATH = ROOT / "evaluation" / "golden_cases.json"
logger = logging.getLogger(__name__)


def read_json_list(path: Path) -> list:
    """Open one JSON file. Every data file in this lab is a list of records."""
    with path.open(encoding="utf-8") as handle:
        records = json.load(handle)
    if not isinstance(records, list):
        raise ValueError(f"{path.name} must contain a JSON list")
    return records


def load_runtime_data(data_dir: Path | None = None, *, as_of: datetime | None = None) -> RuntimeData:
    """Load the evidence. as_of keeps an event only when its time is at or before that instant."""
    folder = data_dir or DATA_DIR

    raw = {}
    for filename in RUNTIME_FILES:
        # "login_events.json" becomes the field name "login_events".
        field_name = filename.removesuffix(".json")
        raw[field_name] = read_json_list(folder / filename)

    data = RuntimeData.model_validate(raw)
    if as_of is not None:
        if as_of.tzinfo is None or as_of.utcoffset() != timedelta(0):
            logger.error("runtime data rejected cutoff=%s", as_of.isoformat())
            raise ValueError("as_of must be timezone-aware UTC")
        visible = {}
        for field_name in EVENT_LOGS:
            events = getattr(data, field_name)
            visible[field_name] = [event for event in events if event.timestamp <= as_of]
        data = data.model_copy(update=visible)
        logger.info("loaded runtime data cutoff=%s", as_of.isoformat())
    else:
        logger.info("loaded runtime data")
    logger.debug(
        "runtime record counts users=%s devices=%s alerts=%s logins=%s mfa=%s endpoint=%s files=%s network=%s dlp=%s policies=%s incidents=%s",
        len(data.users),
        len(data.devices),
        len(data.alerts),
        len(data.login_events),
        len(data.mfa_events),
        len(data.endpoint_events),
        len(data.file_activity),
        len(data.network_events),
        len(data.dlp_events),
        len(data.security_policies),
        len(data.historical_incidents),
    )
    return data


def load_golden_cases(path: Path | None = None) -> list[GoldenCase]:
    """Load the scoring key. These cases are not part of RuntimeData."""
    cases = read_json_list(path or GOLDEN_CASES_PATH)
    return [GoldenCase.model_validate(case) for case in cases]
