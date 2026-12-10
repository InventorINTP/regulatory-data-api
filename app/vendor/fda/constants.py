"""Shared constants. No third-party imports here so the CLI works without the Apify SDK."""

from __future__ import annotations

# Pay-Per-Event event name. One event is charged per dataset item.
EVENT_NAME = "device-item"

BASE_URL = "https://api.fda.gov"

# Endpoint keys -> openFDA paths (all free, official Device APIs).
ENDPOINTS: dict[str, str] = {
    "510k": "device/510k.json",
    "pma": "device/pma.json",
    "event": "device/event.json",
    "recall": "device/recall.json",
}

MODE_510K = "new_510k_clearances"
MODE_MAUDE = "maude_adverse_events"
MODE_RECALLS = "device_recalls"
MODE_RADAR = "aesthetic_radar"
MODES: tuple[str, ...] = (MODE_510K, MODE_MAUDE, MODE_RECALLS, MODE_RADAR)

SIGNAL_NEW_CLEARANCE = "NEW_CLEARANCE"
SIGNAL_SERIOUS_ADVERSE_TREND = "SERIOUS_ADVERSE_TREND"
SIGNAL_RECALL_ALERT = "RECALL_ALERT"
SIGNAL_NORMAL = "NORMAL"
SIGNALS: tuple[str, ...] = (
    SIGNAL_NEW_CLEARANCE,
    SIGNAL_SERIOUS_ADVERSE_TREND,
    SIGNAL_RECALL_ALERT,
    SIGNAL_NORMAL,
)
# Higher = more urgent. Used to pick one signal when several apply and to sort output.
SIGNAL_PRIORITY: dict[str, int] = {
    SIGNAL_RECALL_ALERT: 3,
    SIGNAL_SERIOUS_ADVERSE_TREND: 2,
    SIGNAL_NEW_CLEARANCE: 1,
    SIGNAL_NORMAL: 0,
}

# FDA advisory-committee code -> description as returned by openFDA
# (510k/pma `advisory_committee_description`, event `device.openfda.medical_specialty_description`).
ADVISORY_COMMITTEES: dict[str, str] = {
    "AN": "Anesthesiology",
    "CV": "Cardiovascular",
    "CH": "Clinical Chemistry",
    "DE": "Dental",
    "EN": "Ear, Nose, Throat",
    "GU": "Gastroenterology, Urology",
    "HO": "General Hospital",
    "HE": "Hematology",
    "IM": "Immunology",
    "MI": "Microbiology",
    "NE": "Neurology",
    "OB": "Obstetrics/Gynecology",
    "OP": "Ophthalmic",
    "OR": "Orthopedic",
    "PA": "Pathology",
    "PM": "Physical Medicine",
    "RA": "Radiology",
    "SU": "General, Plastic Surgery",
    "TX": "Clinical Toxicology",
}

# openFDA hard limits.
MAX_PAGE_SIZE = 1000
MAX_SKIP = 25000

# Phrases in a recall's `reason_for_recall` that we surface as severity hints.
RECALL_SEVERITY_KEYWORDS: tuple[str, ...] = (
    "death",
    "serious injury",
    "life-threatening",
    "life threatening",
    "burn",
    "fire",
    "infection",
    "sterility",
    "non-sterile",
    "contaminat",
    "perforation",
    "embolism",
    "necrosis",
    "blindness",
    "vision loss",
)

# URL patterns for human-readable FDA detail pages.
URL_510K = "https://www.accessdata.fda.gov/scripts/cdrh/cfdocs/cfpmn/pmn.cfm?ID={id}"
URL_PMA = "https://www.accessdata.fda.gov/scripts/cdrh/cfdocs/cfpma/pma.cfm?id={id}"
URL_MAUDE = "https://www.accessdata.fda.gov/scripts/cdrh/cfdocs/cfmaude/detail.cfm?mdrfoi__id={id}"
URL_RECALL = "https://www.accessdata.fda.gov/scripts/cdrh/cfdocs/cfRES/res.cfm?ID={id}"
