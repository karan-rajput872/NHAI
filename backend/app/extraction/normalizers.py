"""Deterministic normalizers and candidate DTO for Stage 3 highway entity extraction."""

from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
import re

CHAINAGE_STRICT_RE = re.compile(
    r"^\s*(?:ch(?:ainage)?\.?\s*|km\.?\s*)?(\d{1,4})\+(\d{3})\s*$",
    re.IGNORECASE,
)
CHAINAGE_DECIMAL_RE = re.compile(
    r"^\s*(?:(?:ch(?:ainage)?\.?|km\.?)\s*(\d{1,4}(?:\.\d+)?)\s*(?:km|kms)?|(\d{1,4}\.\d+)\s*(?:km|kms))\s*$",
    re.IGNORECASE,
)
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


def normalize_chainage_with_notation(raw: str) -> tuple[int, str, str] | None:
    """Normalize highway chainage ('12+500' or explicit 'Km 12.5') to integer metres + notation."""
    text = raw or ""
    match = CHAINAGE_STRICT_RE.match(text)
    if match:
        km_part = int(match.group(1))
        m_part = int(match.group(2))
        if m_part < 0 or m_part > 999:
            return None
        return km_part * 1000 + m_part, "metres", "km_plus_m"

    dec_match = CHAINAGE_DECIMAL_RE.match(text)
    if dec_match:
        km_str = dec_match.group(1) or dec_match.group(2)
        try:
            metres_dec = Decimal(km_str) * Decimal("1000")
            return int(metres_dec.to_integral_value()), "metres", "decimal_km"
        except (InvalidOperation, ValueError):
            return None

    return None


def normalize_chainage(raw: str) -> tuple[int, str] | None:
    """Normalize valid highway chainage (e.g. '12+500' or 'Km 12.5') to integer metres."""
    parsed = normalize_chainage_with_notation(raw)
    if parsed is None:
        return None
    return parsed[0], parsed[1]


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


def normalize_compound_dimension(
    count_str: str,
    value_str: str,
    unit_str: str | None,
    domain: str = "geometry",
) -> tuple[str | None, str | None, str, dict | None]:
    """Normalize compound dimensions like '2 x 7.0 m' or '2 Nos. x 7.0 m' using exact Decimal."""
    try:
        count_dec = Decimal(count_str.replace(",", "").strip())
        val_dec = Decimal(value_str.replace(",", "").strip())
    except (InvalidOperation, AttributeError):
        return None, None, "ambiguous", None

    if count_dec <= 0 or val_dec <= 0:
        return None, None, "ambiguous", None

    total_dec = count_dec * val_dec
    norm_v, norm_u, status = normalize_dimension(str(total_dec), unit_str, domain=domain)
    single_v, _, _ = normalize_dimension(str(val_dec), unit_str, domain=domain)
    attrs = {
        "compound": True,
        "count": _format_number(float(count_dec)),
        "unit_dimension": single_v or str(val_dec),
        "total_dimension": norm_v,
        "unit": norm_u,
    }
    return norm_v, norm_u, status, attrs


def normalize_cost_to_lakh(value_str: str | None, unit: str | None) -> Decimal | None:
    """Convert supported INR cost units (INR, INR_lakh, INR_crore) to exact Decimal INR_lakh."""
    if not value_str or not unit:
        return None
    try:
        val = Decimal(str(value_str).replace(",", "").strip())
    except (InvalidOperation, ValueError):
        return None

    u = unit.strip().lower()
    if u in {"inr_lakh", "lakh", "lakhs", "lac", "lacs"}:
        return val
    if u in {"inr_crore", "crore", "crores", "cr"}:
        return val * Decimal("100")
    if u == "inr":
        return val / Decimal("100000")
    return None


def convert_cost_unit(
    value_str: str | None,
    from_unit: str | None,
    target_unit: str | None,
) -> Decimal | None:
    """Convert between supported INR cost units without rounding away meaningful differences."""
    in_lakh = normalize_cost_to_lakh(value_str, from_unit)
    if in_lakh is None or not target_unit:
        return None

    t = target_unit.strip().lower()
    if t == "inr_lakh":
        return in_lakh
    if t == "inr_crore":
        return in_lakh / Decimal("100")
    if t == "inr":
        return in_lakh * Decimal("100000")
    return None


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
