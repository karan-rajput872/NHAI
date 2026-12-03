"""Deterministic normalizers and candidate DTO for Stage 3 highway entity extraction."""

from dataclasses import dataclass
import re

CHAINAGE_STRICT_RE = re.compile(r"^\s*(?:km\.?\s*)?(\d{1,4})\+(\d{3})\s*$", re.IGNORECASE)
NUMBER_CLEAN_RE = re.compile(r"[^\d.]")


@dataclass
class EntityCandidate:
    """Intermediate extracted entity before database persistence."""

    entity_type: str
    entity_subtype: str | None
    field_name: str
    raw_value: str
    normalized_value: str | None
    normalized_unit: str | None
    attributes: dict | None
    page_number: int | None
    source_table_id: str | None
    source_row_index: int | None
    source_text: str
    extraction_method: str
    confidence: float
    extraction_status: str = "extracted"


def clamp_snippet(text: str, max_len: int = 320) -> str:
    """Return a clean, bounded source snippet."""
    cleaned = " ".join(text.split())
    if len(cleaned) <= max_len:
        return cleaned
    return cleaned[: max_len - 3].rstrip() + "..."


def normalize_chainage(raw: str) -> tuple[int, str] | None:
    """Normalize valid highway chainage (e.g. '12+500') to integer metres."""
    match = CHAINAGE_STRICT_RE.match(raw or "")
    if not match:
        return None
    km_part = int(match.group(1))
    m_part = int(match.group(2))
    if m_part < 0 or m_part > 999:
        return None
    return km_part * 1000 + m_part, "metres"


def normalize_dimension(
    value_str: str,
    unit_str: str | None,
    domain: str = "geometry",
) -> tuple[str | None, str | None, str]:
    """Normalize explicit engineering dimension values without guessing ambiguous units."""
    try:
        num = float(value_str.replace(",", "").strip())
    except (ValueError, AttributeError):
        return None, None, "ambiguous"

    if not unit_str or not unit_str.strip():
        return None, None, "ambiguous"

    unit_clean = unit_str.strip().lower().rstrip(".")
    if unit_clean in {"mm", "millimetre", "millimetres", "millimeter", "millimeters"}:
        return _format_number(num), "millimetres", "extracted"

    if unit_clean in {"cm", "centimetre", "centimetres", "centimeter", "centimeters"}:
        if domain == "pavement":
            return _format_number(num * 10.0), "millimetres", "extracted"
        return _format_number(num), "centimetres", "extracted"

    if unit_clean in {"m", "mtr", "mtrs", "metre", "metres", "meter", "meters"}:
        if domain == "pavement":
            return _format_number(num * 1000.0), "millimetres", "extracted"
        return _format_number(num), "metres", "extracted"

    if unit_clean in {"km", "kms", "kilometre", "kilometres", "kilometer", "kilometers"}:
        return _format_number(num), "kilometres", "extracted"

    if unit_clean in {"km/h", "kmph", "kph"}:
        return _format_number(num), "km/h", "extracted"

    return None, None, "ambiguous"


def normalize_indian_amount(raw: str, scale_hint: str | None = None) -> tuple[str | None, str | None]:
    """Normalize Indian comma-formatted numbers and optional Crore/Lakh scale."""
    if not raw:
        return None, None

    text = raw.strip()
    lower = text.lower()
    hint_lower = (scale_hint or "").lower()

    num_match = re.search(r"(\d[\d,]*(?:\.\d+)?)", text)
    if not num_match:
        return None, None

    numeric_str = num_match.group(1).replace(",", "")
    try:
        val = float(numeric_str)
    except ValueError:
        return None, None

    unit = "INR"
    if "crore" in lower or re.search(r"\bcr\b", lower) or "crore" in hint_lower or re.search(r"\bcr\b", hint_lower):
        unit = "INR_crore"
    elif "lakh" in lower or "lac" in lower or "lakh" in hint_lower or "lac" in hint_lower:
        unit = "INR_lakh"

    return _format_number(val), unit


def _format_number(val: float) -> str:
    """Format float without trailing .0 when exact integer, preserving decimal precision."""
    if val.is_integer():
        return str(int(val))
    return f"{val:.6f}".rstrip("0").rstrip(".")
