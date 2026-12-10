"""openFDA `search=` expression builders (pure functions, no I/O)."""

from __future__ import annotations

import re
from datetime import date

from .constants import ADVISORY_COMMITTEES
from .presets import Watch

# Per-endpoint field mapping. `committee` is None where it is not applied.
FIELD_MAP: dict[str, dict] = {
    "510k": {
        "name": ("device_name", "openfda.device_name"),
        "code": ("product_code",),
        "company": ("applicant",),
        "committee": ("advisory_committee", "code"),
        "date": "decision_date",
    },
    "pma": {
        "name": ("trade_name", "generic_name"),
        "code": ("product_code",),
        "company": ("applicant",),
        "committee": ("advisory_committee", "code"),
        "date": "decision_date",
    },
    "event": {
        "name": ("device.brand_name", "device.generic_name"),
        "code": ("device.device_report_product_code",),
        "company": ("device.manufacturer_d_name", "manufacturer_name"),
        "committee": ("device.openfda.medical_specialty_description", "description"),
        "date": "date_received",
    },
    # Recall records have no `advisory_committee`; the same panel description is available as
    # `openfda.medical_specialty_description` and is applied in build_subject_search as a fallback
    # only when the watch has no product codes (PMA-era codes such as LMH are filed as 'Unknown').
    "recall": {
        "name": ("product_description", "openfda.device_name"),
        "code": ("product_code",),
        "company": ("recalling_firm",),
        "committee": None,
        "date": "event_date_posted",
    },
}


def clean_term(value: str) -> str:
    """Make a value safe inside a double-quoted openFDA phrase."""
    text = re.sub(r'["\\]', " ", str(value))
    return re.sub(r"\s+", " ", text).strip()


def phrase_any(fields: tuple[str, ...], values: tuple[str, ...]) -> str | None:
    parts = [f'{field}:"{clean_term(v)}"' for v in values if clean_term(v) for field in fields]
    if not parts:
        return None
    return "(" + " OR ".join(parts) + ")"


def date_range(field: str, start: date, end: date) -> str:
    return f"{field}:[{start:%Y%m%d} TO {end:%Y%m%d}]"


def date_field(endpoint: str) -> str:
    return FIELD_MAP[endpoint]["date"]


def _committee_values(endpoint: str, codes: tuple[str, ...]) -> tuple[str, ...]:
    kind = FIELD_MAP[endpoint]["committee"][1]
    if kind == "code":
        return tuple(c.upper() for c in codes)
    return tuple(ADVISORY_COMMITTEES[c.upper()] for c in codes if c.upper() in ADVISORY_COMMITTEES)


def build_subject_search(endpoint: str, watch: Watch) -> str | None:
    """Search without the date clause. Returns None if the watch has nothing usable for this endpoint."""
    fm = FIELD_MAP[endpoint]
    # Recall name matching runs against free-text `product_description`, where a generic keyword
    # also hits unrelated products ("laser" matches industrial laser cutters and laser-sintered
    # toe implants). When the watch names FDA product codes, those are authoritative for recalls,
    # so the keyword clause is skipped instead of OR-ed in.
    keywords = () if endpoint == "recall" and watch.product_codes else watch.keywords
    subject_parts = [
        phrase_any(fm["name"], keywords),
        phrase_any(fm["code"], watch.product_codes),
    ]
    subject_parts = [p for p in subject_parts if p]
    subject = "(" + " OR ".join(subject_parts) + ")" if len(subject_parts) > 1 else (subject_parts[0] if subject_parts else None)
    company = phrase_any(fm["company"], watch.manufacturers)
    committee = None
    if fm["committee"] is not None and watch.committees:
        committee = phrase_any((fm["committee"][0],), _committee_values(endpoint, watch.committees))
    elif endpoint == "recall" and watch.committees and not watch.product_codes and (subject or company):
        # Recall rows have no advisory_committee, but 98% expose the same panel description under
        # openfda. Use it as a fallback when the watch has nothing more precise than keywords or a
        # company name (product codes take precedence and skip this, since PMA-era codes such as
        # LMH are filed under 'Unknown').
        committee = phrase_any(
            ("openfda.medical_specialty_description",), _committee_values("event", watch.committees)
        )

    parts = [p for p in (subject, company, committee) if p]
    # A committee alone is a valid watch only where the endpoint supports committee filtering.
    return " AND ".join(parts) if parts else None


def build_search(endpoint: str, watch: Watch, start: date, end: date, extra: str | None = None) -> str | None:
    base = build_subject_search(endpoint, watch)
    if base is None:
        return None
    parts = [base, date_range(date_field(endpoint), start, end)]
    if extra:
        parts.append(extra)
    return " AND ".join(parts)
