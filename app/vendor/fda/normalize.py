"""Raw openFDA record -> flat, consistently named output item. Pure functions."""

from __future__ import annotations

import re
from datetime import date, datetime
from typing import Any, Iterable

from .constants import (
    RECALL_SEVERITY_KEYWORDS,
    SIGNAL_NORMAL,
    SIGNAL_PRIORITY,
    URL_510K,
    URL_MAUDE,
    URL_PMA,
    URL_RECALL,
)

_WS = re.compile(r"\s+")
# Characters openFDA's Lucene parser rejects inside a phrase. MAUDE brand names carry mojibake
# such as 'BodyTite¿' (U+00BF), which makes the whole request fail with "Search not supported".
_UNSAFE_SEARCH_CHARS = re.compile(r"[^\w\s.,&+/'()\-]", re.UNICODE)


def parse_date(value: Any) -> str | None:
    """Accepts 'YYYYMMDD', 'YYYY-MM-DD', date/datetime. Returns ISO 'YYYY-MM-DD' or None."""
    if value is None:
        return None
    if isinstance(value, datetime):
        return value.date().isoformat()
    if isinstance(value, date):
        return value.isoformat()
    text = str(value).strip()
    if not text:
        return None
    for fmt in ("%Y%m%d", "%Y-%m-%d"):
        try:
            return datetime.strptime(text[:10] if fmt == "%Y-%m-%d" else text[:8], fmt).date().isoformat()
        except ValueError:
            continue
    return None


def days_between(iso: str | None, today: date) -> int | None:
    if not iso:
        return None
    try:
        return (today - date.fromisoformat(iso)).days
    except ValueError:
        return None


def clean_text(value: Any, limit: int | None = None) -> str | None:
    if value is None:
        return None
    text = _WS.sub(" ", str(value)).strip()
    if not text:
        return None
    if limit and len(text) > limit:
        text = text[: limit - 1].rstrip() + "…"
    return text


def clean_product_code(value: Any) -> str | None:
    """Recall records carry codes like 'IZL--'; strip the padding."""
    text = clean_text(value)
    if not text:
        return None
    text = text.strip("-").upper()
    return text or None


def search_safe_term(value: Any) -> str | None:
    """Clean a free-text term so it can be used inside an openFDA quoted phrase."""
    text = clean_text(value)
    if not text:
        return None
    text = _UNSAFE_SEARCH_CHARS.sub(" ", text)
    return _WS.sub(" ", text).strip() or None


def unique(values: Iterable[Any]) -> list[str]:
    seen: dict[str, None] = {}
    for v in values:
        text = clean_text(v)
        if text and text not in seen:
            seen[text] = None
    return list(seen)


def _as_list(value: Any) -> list[Any]:
    if value is None:
        return []
    return value if isinstance(value, list) else [value]


def _flag(value: Any) -> bool | None:
    text = clean_text(value)
    if text is None:
        return None
    return text.upper() in {"Y", "YES", "TRUE", "1"}


def _first(*values: Any) -> str | None:
    for v in values:
        text = clean_text(v)
        if text:
            return text
    return None


def _base(record_type: str, *, source_id: str | None, detail_url: str | None, device_name: str | None,
          company: str | None, product_code: str | None, primary_date: str | None,
          endpoint: str, today: date, retrieved_at: str) -> dict[str, Any]:
    return {
        "record_type": record_type,
        "risk_or_catalyst_signal": SIGNAL_NORMAL,
        "signal_priority": SIGNAL_PRIORITY[SIGNAL_NORMAL],
        "signal_reasons": [],
        "primary_date": primary_date,
        "days_since_primary_date": days_between(primary_date, today),
        "source_id": source_id,
        "device_name": device_name,
        "company": company,
        "product_code": product_code,
        "detail_url": detail_url,
        "matched_watches": [],
        "source_endpoint": endpoint,
        "retrieved_at": retrieved_at,
    }


def normalize_510k(raw: dict[str, Any], *, today: date, retrieved_at: str) -> dict[str, Any]:
    openfda = raw.get("openfda") or {}
    k = clean_text(raw.get("k_number"))
    decision = parse_date(raw.get("decision_date"))
    received = parse_date(raw.get("date_received"))
    item = _base(
        "510k_clearance",
        source_id=k,
        detail_url=URL_510K.format(id=k) if k else None,
        device_name=_first(raw.get("device_name"), openfda.get("device_name")),
        company=clean_text(raw.get("applicant")),
        product_code=clean_product_code(raw.get("product_code")),
        primary_date=decision,
        endpoint="device/510k.json",
        today=today,
        retrieved_at=retrieved_at,
    )
    review_days = None
    if decision and received:
        review_days = (date.fromisoformat(decision) - date.fromisoformat(received)).days
    item.update(
        k_number=k,
        applicant=item["company"],
        decision_date=decision,
        date_received=received,
        review_days=review_days,
        decision_code=clean_text(raw.get("decision_code")),
        decision_description=clean_text(raw.get("decision_description")),
        clearance_type=clean_text(raw.get("clearance_type")),
        advisory_committee=clean_text(raw.get("advisory_committee")),
        advisory_committee_description=clean_text(raw.get("advisory_committee_description")),
        device_class=clean_text(openfda.get("device_class")),
        regulation_number=clean_text(openfda.get("regulation_number")),
        third_party_review=_flag(raw.get("third_party_flag")),
        expedited_review=_flag(raw.get("expedited_review_flag")),
        city=clean_text(raw.get("city")),
        state=clean_text(raw.get("state")),
        country=clean_text(raw.get("country_code")),
    )
    return item


def normalize_pma(raw: dict[str, Any], *, today: date, retrieved_at: str) -> dict[str, Any]:
    pma = clean_text(raw.get("pma_number"))
    supplement = clean_text(raw.get("supplement_number"))
    decision = parse_date(raw.get("decision_date"))
    received = parse_date(raw.get("date_received"))
    item = _base(
        "pma_approval",
        source_id=f"{pma}{supplement or ''}" if pma else None,
        detail_url=URL_PMA.format(id=pma) if pma else None,
        device_name=_first(raw.get("trade_name"), raw.get("generic_name")),
        company=clean_text(raw.get("applicant")),
        product_code=clean_product_code(raw.get("product_code")),
        primary_date=decision,
        endpoint="device/pma.json",
        today=today,
        retrieved_at=retrieved_at,
    )
    item.update(
        pma_number=pma,
        supplement_number=supplement,
        is_original_pma=not supplement,
        applicant=item["company"],
        decision_date=decision,
        date_received=received,
        decision_code=clean_text(raw.get("decision_code")),
        supplement_type=clean_text(raw.get("supplement_type")),
        supplement_reason=clean_text(raw.get("supplement_reason"), 300),
        advisory_committee=clean_text(raw.get("advisory_committee")),
        advisory_committee_description=clean_text(raw.get("advisory_committee_description")),
        expedited_review=_flag(raw.get("expedited_review_flag")),
        state=clean_text(raw.get("state")),
    )
    return item


_EVENT_TYPES = {
    "death": "DEATH",
    "injury": "INJURY",
    "malfunction": "MALFUNCTION",
    "other": "OTHER",
}


def normalize_event_type(value: Any) -> str:
    text = (clean_text(value) or "").lower()
    return _EVENT_TYPES.get(text, "UNKNOWN")


def normalize_event(raw: dict[str, Any], *, today: date, retrieved_at: str, include_narrative: bool = False) -> dict[str, Any]:
    devices = [d for d in _as_list(raw.get("device")) if isinstance(d, dict)]
    patients = [p for p in _as_list(raw.get("patient")) if isinstance(p, dict)]
    dev = devices[0] if devices else {}
    report_number = clean_text(raw.get("report_number"))
    mdr_key = clean_text(raw.get("mdr_report_key"))
    received = parse_date(raw.get("date_received"))
    event_type = normalize_event_type(raw.get("event_type"))
    codes = unique(clean_product_code(d.get("device_report_product_code")) for d in devices)
    item = _base(
        "maude_event",
        source_id=report_number or mdr_key,
        detail_url=URL_MAUDE.format(id=mdr_key) if mdr_key else None,
        device_name=_first(dev.get("brand_name"), dev.get("generic_name")),
        company=_first(dev.get("manufacturer_d_name"), raw.get("manufacturer_name")),
        product_code=codes[0] if codes else None,
        primary_date=received,
        endpoint="device/event.json",
        today=today,
        retrieved_at=retrieved_at,
    )
    patient_problems = unique(p for pat in patients for p in _as_list(pat.get("patient_problems")))
    device_problems = unique(_as_list(raw.get("product_problems")))
    openfda = dev.get("openfda") or {}
    item.update(
        report_number=report_number,
        event_type=event_type,
        serious=event_type in {"DEATH", "INJURY"},
        date_received=received,
        date_of_event=parse_date(raw.get("date_of_event")),
        brand_name=clean_text(dev.get("brand_name")),
        generic_name=clean_text(dev.get("generic_name")),
        model_number=clean_text(dev.get("model_number")),
        manufacturer=item["company"],
        product_codes=codes,
        device_class=clean_text(openfda.get("device_class")),
        medical_specialty=clean_text(openfda.get("medical_specialty_description")),
        patient_problems=patient_problems,
        device_problems=device_problems,
        number_devices_in_event=_to_int(raw.get("number_devices_in_event")),
        number_patients_in_event=_to_int(raw.get("number_patients_in_event")),
        report_source=clean_text(raw.get("report_source_code")),
    )
    if include_narrative:
        texts = [t.get("text") for t in _as_list(raw.get("mdr_text")) if isinstance(t, dict)]
        item["narrative"] = clean_text(" ".join(str(t) for t in texts if t), 1500)
    return item


def _to_int(value: Any) -> int | None:
    try:
        return int(str(value).strip())
    except (TypeError, ValueError):
        return None


def severity_keywords(text: str | None) -> list[str]:
    low = (text or "").lower()
    return [k for k in RECALL_SEVERITY_KEYWORDS if k in low]


def normalize_recall(raw: dict[str, Any], *, today: date, retrieved_at: str) -> dict[str, Any]:
    openfda = raw.get("openfda") or {}
    res_event = clean_text(raw.get("res_event_number"))
    res_no = clean_text(raw.get("product_res_number"))
    initiated = parse_date(raw.get("event_date_initiated"))
    posted = parse_date(raw.get("event_date_posted"))
    terminated = parse_date(raw.get("event_date_terminated"))
    reason = clean_text(raw.get("reason_for_recall"), 600)
    item = _base(
        "device_recall",
        source_id=res_no or res_event,
        detail_url=URL_RECALL.format(id=res_event) if res_event else None,
        device_name=_first(openfda.get("device_name"), clean_text(raw.get("product_description"), 120)),
        company=clean_text(raw.get("recalling_firm")),
        product_code=clean_product_code(raw.get("product_code")),
        primary_date=posted or initiated,
        endpoint="device/recall.json",
        today=today,
        retrieved_at=retrieved_at,
    )
    status = clean_text(raw.get("recall_status"))
    item.update(
        res_event_number=res_event,
        product_res_number=res_no,
        recalling_firm=item["company"],
        recall_status=status,
        is_active=(status or "").lower() not in {"terminated", "completed"},
        event_date_initiated=initiated,
        event_date_posted=posted,
        event_date_terminated=terminated,
        product_description=clean_text(raw.get("product_description"), 600),
        reason_for_recall=reason,
        root_cause=clean_text(raw.get("root_cause_description")),
        corrective_action=clean_text(raw.get("action"), 400),
        product_quantity=clean_text(raw.get("product_quantity")),
        k_numbers=unique(_as_list(raw.get("k_numbers"))),
        pma_numbers=unique(_as_list(raw.get("pma_numbers"))),
        severity_keywords=severity_keywords(reason),
        state=clean_text(raw.get("state")),
    )
    return item


# Public alias for modules that build their own item types (MAUDE summaries).
base_item = _base
