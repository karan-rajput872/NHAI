"""Conservative entity matching and unit-aware comparison helpers."""

from collections import defaultdict
from dataclasses import dataclass
from enum import Enum
import re

from app.models.extracted_entity import ExtractedEntityRecord


class MatchClassification(str, Enum):
    """Cross-document / cross-section entity matching confidence levels."""

    CONFIDENT_MATCH = "CONFIDENT_MATCH"
    POSSIBLE_MATCH = "POSSIBLE_MATCH"
    AMBIGUOUS_MATCH = "AMBIGUOUS_MATCH"
    NO_MATCH = "NO_MATCH"


@dataclass
class StructureMatchGroup:
    """Result of conservative cross-document structure matching."""

    classification: MatchClassification
    match_key: str
    entities: list[ExtractedEntityRecord]
    reason: str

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


def _extract_chainage_metres(entity: ExtractedEntityRecord) -> float | None:
    attrs = entity.attributes or {}
    for key in ("chainage_m", "start_chainage_m"):
        val = attrs.get(key)
        if val is not None:
            num = parse_float(str(val))
            if num is not None:
                return num
    return None


def match_structures_conservatively(
    structures: list[ExtractedEntityRecord],
    *,
    nearby_chainage_threshold_m: float = 100.0,
) -> list[StructureMatchGroup]:
    """
    Match structures across sections/documents conservatively.

    - Same (subtype, explicit_identifier) -> CONFIDENT_MATCH
    - Same explicit_identifier across different subtypes -> AMBIGUOUS_MATCH
    - Same subtype without matching identifiers, located within nearby_chainage_threshold_m
      across distinct documents/pages -> POSSIBLE_MATCH (or AMBIGUOUS_MATCH if >2)
    - Otherwise -> NO_MATCH
    """
    groups: list[StructureMatchGroup] = []
    by_ident_only: dict[str, list[ExtractedEntityRecord]] = defaultdict(list)
    unidentified: list[ExtractedEntityRecord] = []

    for ent in structures:
        ident = extract_structure_identifier(ent)
        if ident:
            by_ident_only[ident].append(ent)
        else:
            unidentified.append(ent)

    for ident, ents in sorted(by_ident_only.items()):
        subtypes = {(e.entity_subtype or "structure").lower() for e in ents}
        if len(subtypes) > 1:
            groups.append(
                StructureMatchGroup(
                    classification=MatchClassification.AMBIGUOUS_MATCH,
                    match_key=f"ident::{ident}",
                    entities=ents,
                    reason=(
                        f"Identifier '{ident}' appears under multiple structure subtypes "
                        f"({', '.join(sorted(subtypes))})."
                    ),
                )
            )
        elif len(ents) >= 2:
            groups.append(
                StructureMatchGroup(
                    classification=MatchClassification.CONFIDENT_MATCH,
                    match_key=f"{next(iter(subtypes))}::{ident}",
                    entities=ents,
                    reason=f"Exact match on subtype and structure identifier '{ident}'.",
                )
            )
        else:
            groups.append(
                StructureMatchGroup(
                    classification=MatchClassification.NO_MATCH,
                    match_key=f"{next(iter(subtypes))}::{ident}",
                    entities=ents,
                    reason=f"Single occurrence of structure '{ident}'; no counterpart to compare.",
                )
            )

    # Check unidentified structures for nearby same-subtype candidates across pages/documents
    by_subtype: dict[str, list[ExtractedEntityRecord]] = defaultdict(list)
    for ent in unidentified:
        by_subtype[(ent.entity_subtype or "structure").lower()].append(ent)

    for subtype, ents in sorted(by_subtype.items()):
        used_indices: set[int] = set()
        for i, ent_i in enumerate(ents):
            if i in used_indices:
                continue
            ch_i = _extract_chainage_metres(ent_i)
            if ch_i is None:
                groups.append(
                    StructureMatchGroup(
                        classification=MatchClassification.NO_MATCH,
                        match_key=f"{subtype}::unidentified::{ent_i.id}",
                        entities=[ent_i],
                        reason="Unidentified structure without chainage cannot be matched reliably.",
                    )
                )
                used_indices.add(i)
                continue

            cluster = [ent_i]
            used_indices.add(i)
            for j in range(i + 1, len(ents)):
                if j in used_indices:
                    continue
                ch_j = _extract_chainage_metres(ents[j])
                if ch_j is not None and abs(ch_i - ch_j) <= nearby_chainage_threshold_m:
                    cluster.append(ents[j])
                    used_indices.add(j)

            if len(cluster) >= 2:
                distinct_locations = {(e.document_id, e.page_number) for e in cluster}
                if len(distinct_locations) >= 2:
                    classification = (
                        MatchClassification.POSSIBLE_MATCH
                        if len(cluster) == 2
                        else MatchClassification.AMBIGUOUS_MATCH
                    )
                    groups.append(
                        StructureMatchGroup(
                            classification=classification,
                            match_key=f"{subtype}::ch~{int(round(ch_i))}",
                            entities=cluster,
                            reason=(
                                f"{len(cluster)} unlabelled '{subtype}' entries occur within "
                                f"{nearby_chainage_threshold_m:.0f} m of chainage {ch_i:.1f} m "
                                "without explicit structure IDs."
                            ),
                        )
                    )
                    continue

            for c in cluster:
                groups.append(
                    StructureMatchGroup(
                        classification=MatchClassification.NO_MATCH,
                        match_key=f"{subtype}::unidentified::{c.id}",
                        entities=[c],
                        reason="No cross-section counterpart found.",
                    )
                )

    return groups
