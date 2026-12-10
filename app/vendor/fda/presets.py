"""Aesthetic-device watch presets.

Presets are *search seeds*, not an authoritative taxonomy. Only product codes that were checked
against live openFDA records are listed (GEX = powered laser surgical instrument,
LMH = implant, dermal, for aesthetic use). Add your own via `productCodes`.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Watch:
    """One search target. keywords/product_codes are OR-ed; manufacturers and committees AND-ed."""

    label: str
    keywords: tuple[str, ...] = ()
    product_codes: tuple[str, ...] = ()
    manufacturers: tuple[str, ...] = ()
    committees: tuple[str, ...] = ()


@dataclass(frozen=True)
class Preset:
    key: str
    title: str
    keywords: tuple[str, ...] = ()
    product_codes: tuple[str, ...] = ()
    committees: tuple[str, ...] = ()

    def to_watch(self, manufacturers: tuple[str, ...] = (), extra_committees: tuple[str, ...] = ()) -> Watch:
        committees = tuple(dict.fromkeys((*self.committees, *extra_committees)))
        return Watch(
            label=self.key,
            keywords=self.keywords,
            product_codes=self.product_codes,
            manufacturers=manufacturers,
            committees=committees,
        )


PRESETS: dict[str, Preset] = {
    p.key: p
    for p in (
        Preset(
            "dermal_fillers",
            "Dermal fillers",
            keywords=("dermal filler", "dermal implant"),
            product_codes=("LMH",),
        ),
        Preset(
            "skin_boosters_injectors",
            "Skin boosters, mesotherapy & injectors",
            keywords=("skin booster", "mesotherapy", "microneedling", "microneedle", "needle-free injector"),
        ),
        Preset(
            "laser_devices",
            "Aesthetic / surgical lasers (General & Plastic Surgery)",
            keywords=("laser", "intense pulsed light"),
            product_codes=("GEX",),
            committees=("SU",),
        ),
        Preset(
            "rf_devices",
            "Radiofrequency devices (General & Plastic Surgery)",
            keywords=("radiofrequency", "radio frequency", "RF microneedling"),
            committees=("SU",),
        ),
        Preset(
            "hifu_ultrasound",
            "HIFU / focused ultrasound",
            keywords=("high intensity focused ultrasound", "HIFU", "micro-focused ultrasound"),
        ),
        Preset(
            "body_contouring",
            "Body contouring & fat reduction",
            keywords=("body contouring", "cryolipolysis", "lipolysis", "cellulite", "fat reduction"),
        ),
        Preset(
            "hair_removal",
            "Hair removal",
            keywords=("hair removal", "epilation"),
        ),
        Preset(
            "general_plastic_surgery_all",
            "Everything under General & Plastic Surgery (SU) - broad, no recall coverage",
            committees=("SU",),
        ),
    )
}

# Used when the caller supplies no targets at all. The broad SU preset is opt-in only.
DEFAULT_PRESET_KEYS: tuple[str, ...] = tuple(k for k in PRESETS if k != "general_plastic_surgery_all")
