"""Conservative entity matching and unit-aware comparison helpers."""

from collections import defaultdict
import re

from app.models.extracted_entity import ExtractedEntityRecord

LENGTH_TO_METRES = {
    "millimetres": 0.001,
    "mm": 0.001,
    "centimetres": 0.01,
    "cm": 0.01,
    "metres": 1.0,
    "m": 1.0,
    "kilometres": 1000.0,
    "km": 1000.0,
}

SPEED_UNITS = {"km/h", "kmph", "kph"}


def parse_float(val: str | None) -> float | None:
    """Parse a numeric string safely without guessing."""
    if val is None:
        return None
    try:
        return float(str(val).replace(",", "").strip())
    except ValueError:
        return None


def convert_to_canonical_unit(
    value_str: str | None,
    unit: str | None,
) -> tuple[float, str] | None:
    """Convert compatible length or speed values to canonical metres or km/h."""
    num = parse_float(value_str)
    if num is None or not unit:
        return None

    u = unit.strip().lower()
    if u in LENGTH_TO_METRES:
        return num * LENGTH_TO_METRES[u], "metres"
    if u in SPEED_UNITS:
        return num, "km/h"
    if u in {"lanes", "percent", "msa", "vehicles_per_day", "pcu_per_day"}:
        return num, u.lower()
    if u in {"inr_lakh", "lakh", "lakhs", "lac", "lacs"}:
        return num, "inr_lakh"
    if u in {"inr_crore", "crore", "crores", "cr"}:
        return num * 100.0, "inr_lakh"
    if u == "inr":
        return num / 100000.0, "inr_lakh"
    return None


def extract_structure_identifier(entity: ExtractedEntityRecord) -> str | None:
    """Extract an explicit structure identifier (e.g. MJB-1, Culvert No. 4) if present."""
    attrs = entity.attributes or {}
    if attrs.get("identifier"):
        return str(attrs["identifier"]).strip().upper()

    m = re.search(
        r"\b([A-Z]{2,5}[-/]\d+|[Nn]o\.?\s*\d+)\b",
        entity.raw_value or "",
    )
    if m:
        return re.sub(r"\s+", "", m.group(1)).upper()
    return None


def group_structures_by_identity(
    structures: list[ExtractedEntityRecord],
) -> tuple[dict[str, list[ExtractedEntityRecord]], list[ExtractedEntityRecord]]:
    """Group structures conservatively by (subtype, explicit_identifier); leave unlabelled separate."""
    grouped: dict[str, list[ExtractedEntityRecord]] = defaultdict(list)
    unidentified: list[ExtractedEntityRecord] = []

    for ent in structures:
        subtype = (ent.entity_subtype or "structure").lower()
        ident = extract_structure_identifier(ent)
        if ident:
            grouped[f"{subtype}::{ident}"].append(ent)
        else:
            unidentified.append(ent)

    return dict(grouped), unidentified
