"""Deterministic regex/label-based highway entity extraction from persisted page text."""

import re

from app.extraction.normalizers import (
    EntityCandidate,
    clamp_snippet,
    normalize_chainage,
    normalize_chainage_with_notation,
    normalize_compound_dimension,
    normalize_dimension,
    normalize_indian_amount,
)

# Chainage range: e.g. "0+000 to 12+500", "Km 12+500 - Km 25+000", "Km 0.0 to Km 12.5"
CHAINAGE_RANGE_RE = re.compile(
    r"((?:(?:ch(?:ainage)?\.?|km\.?)\s*)?\d{1,4}\+\d{3}|(?:ch(?:ainage)?\.?|km\.?)\s*\d{1,4}(?:\.\d+)?(?:\s*km)?)\s*(?:to|-|–|—)\s*((?:(?:ch(?:ainage)?\.?|km\.?)\s*)?\d{1,4}\+\d{3}|(?:ch(?:ainage)?\.?|km\.?)\s*\d{1,4}(?:\.\d+)?(?:\s*km)?)",
    re.IGNORECASE,
)

# Standalone chainage with context: valid Km+m or explicit Km/Ch decimal notation
CHAINAGE_POINT_RE = re.compile(
    r"(?<![+\d.])((?:(?:ch(?:ainage)?\.?|km\.?)\s*)?\d{1,4}\+\d{3}|(?:ch(?:ainage)?\.?|km\.?)\s*\d{1,4}(?:\.\d+)?\b(?:\s*km)?)(?![+\d.])",
    re.IGNORECASE,
)

# Project Metadata labeled patterns
METADATA_PATTERNS: list[tuple[str, str, re.Pattern[str], float]] = [
    (
        "project_name",
        "project_name",
        re.compile(r"(?:project\s*name|name\s*of\s*(?:the\s*)?project|project\s*title)\s*[:\-–]\s*([^\n\r]{4,180})", re.IGNORECASE),
        0.88,
    ),
    (
        "nh_number",
        "highway_number",
        re.compile(r"(?:nh\s*(?:no\.?|number)\s*[:\-–]\s*(NH[-\s]?\d+[A-Z]?)|\b(NH[-\s]?\d{1,3}[A-Z]?)\b)", re.IGNORECASE),
        0.85,
    ),
    (
        "state",
        "location",
        re.compile(r"(?:state)\s*[:\-–]\s*([A-Za-z][A-Za-z\s&]{1,60}?)(?:\n|\r|,|;|$)", re.IGNORECASE),
        0.86,
    ),
    (
        "district",
        "location",
        re.compile(r"(?:district(?:s)?)\s*[:\-–]\s*([A-Za-z][A-Za-z\s,&]{1,80}?)(?:\n|\r|;|$)", re.IGNORECASE),
        0.86,
    ),
    (
        "package_number",
        "package",
        re.compile(r"(?:package\s*(?:no\.?|number)?)\s*[:\-–]\s*([A-Za-z0-9\-/]{1,40})", re.IGNORECASE),
        0.86,
    ),
    (
        "project_authority",
        "authority",
        re.compile(r"(?:authority|implementing\s*agency|client)\s*[:\-–]\s*([^\n\r]{2,120})", re.IGNORECASE),
        0.85,
    ),
    (
        "concessionaire",
        "contractor",
        re.compile(r"(?:concessionaire|contractor|epc\s*contractor)\s*[:\-–]\s*([^\n\r]{2,120})", re.IGNORECASE),
        0.85,
    ),
    (
        "road_category",
        "road_category",
        re.compile(r"(?:road\s*category|lane\s*configuration|configuration)\s*[:\-–]\s*([^\n\r]{3,80})", re.IGNORECASE),
        0.84,
    ),
]

DESIGN_SPEED_RE = re.compile(
    r"(?:design\s*speed)\s*[:\-–]?\s*(\d{2,3}(?:\.\d+)?)\s*(km/h|kmph|kph)\b",
    re.IGNORECASE,
)

PROJECT_LENGTH_RE = re.compile(
    r"(?:project\s*length|total\s*length|design\s*length)\s*[:\-–]?\s*(\d+(?:,\d+)*(?:\.\d+)?)\s*(km|kms|kilometres?|kilometers?|m|metres?|meters?)\b",
    re.IGNORECASE,
)

# Compound road geometry dimensions (e.g. "Carriageway Width: 2 x 7.0 m", "2 Nos. x 7.0 m")
COMPOUND_GEOMETRY_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("carriageway_width", re.compile(r"(?:carriageway\s*width|width\s*of\s*carriageway)\s*[:\-–]?\s*(\d+)\s*(?:nos?\.?\s*)?[x×]\s*(\d+(?:\.\d+)?)\s*(m|mtrs?|metres?|meters?|mm|cm)\b", re.IGNORECASE)),
    ("lane_width", re.compile(r"(?:lane\s*width)\s*[:\-–]?\s*(\d+)\s*(?:nos?\.?\s*)?[x×]\s*(\d+(?:\.\d+)?)\s*(m|mtrs?|metres?|meters?|mm|cm)\b", re.IGNORECASE)),
    ("shoulder_width", re.compile(r"(?:(?:paved\s*|earthen\s*)?shoulder\s*width)\s*[:\-–]?\s*(\d+)\s*(?:nos?\.?\s*)?[x×]\s*(\d+(?:\.\d+)?)\s*(m|mtrs?|metres?|meters?|mm|cm)\b", re.IGNORECASE)),
    ("median_width", re.compile(r"(?:median\s*width|width\s*of\s*median)\s*[:\-–]?\s*(\d+)\s*(?:nos?\.?\s*)?[x×]\s*(\d+(?:\.\d+)?)\s*(m|mtrs?|metres?|meters?|mm|cm)\b", re.IGNORECASE)),
    ("formation_width", re.compile(r"(?:formation\s*width)\s*[:\-–]?\s*(\d+)\s*(?:nos?\.?\s*)?[x×]\s*(\d+(?:\.\d+)?)\s*(m|mtrs?|metres?|meters?|mm|cm)\b", re.IGNORECASE)),
]

# Road geometry labeled dimensions
GEOMETRY_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("carriageway_width", re.compile(r"(?:carriageway\s*width|width\s*of\s*carriageway)\s*[:\-–]?\s*(\d+(?:\.\d+)?)\s*(m|mtrs?|metres?|meters?|mm|cm)\b", re.IGNORECASE)),
    ("lane_width", re.compile(r"(?:lane\s*width)\s*[:\-–]?\s*(\d+(?:\.\d+)?)\s*(m|mtrs?|metres?|meters?|mm|cm)\b", re.IGNORECASE)),
    ("shoulder_width", re.compile(r"(?:(?:paved\s*|earthen\s*)?shoulder\s*width)\s*[:\-–]?\s*(\d+(?:\.\d+)?)\s*(m|mtrs?|metres?|meters?|mm|cm)\b", re.IGNORECASE)),
    ("median_width", re.compile(r"(?:median\s*width|width\s*of\s*median)\s*[:\-–]?\s*(\d+(?:\.\d+)?)\s*(m|mtrs?|metres?|meters?|mm|cm)\b", re.IGNORECASE)),
    ("formation_width", re.compile(r"(?:formation\s*width)\s*[:\-–]?\s*(\d+(?:\.\d+)?)\s*(m|mtrs?|metres?|meters?|mm|cm)\b", re.IGNORECASE)),
    ("right_of_way", re.compile(r"(?:right\s*of\s*way|prow|row)\s*[:\-–]?\s*(\d+(?:\.\d+)?)\s*(m|mtrs?|metres?|meters?)\b", re.IGNORECASE)),
    ("road_length", re.compile(r"(?:road\s*length)\s*[:\-–]?\s*(\d+(?:,\d+)*(?:\.\d+)?)\s*(km|kms|kilometres?|m|metres?)\b", re.IGNORECASE)),
]

NUM_LANES_RE = re.compile(
    r"\b(\d+)\s*[-\s]?\s*(?:lane|laning)\b|(?:number\s*of\s*lanes)\s*[:\-–]\s*(\d+)\b",
    re.IGNORECASE,
)

# Pavement design layers
PAVEMENT_LAYER_NAMES = r"(GSB|WMM|WBM|DBM|BC|PQC|DLC|CTSBM|SMA|SDBC)"
PAVEMENT_WITH_UNIT_RE = re.compile(
    rf"\b{PAVEMENT_LAYER_NAMES}\b(?:\s*\([^)]*\))?\s*(?:[:\-–]|of|thickness\s*[:\-–]?)?\s*(\d+(?:\.\d+)?)\s*(mm|cm|m)\b",
    re.IGNORECASE,
)
PAVEMENT_AMBIGUOUS_RE = re.compile(
    rf"\b{PAVEMENT_LAYER_NAMES}\b\s*(?:[:\-–]|thickness\s*[:\-–]?)\s*(\d+(?:\.\d+)?)(?!\s*(?:mm|cm|m|km|%|\+))\b",
    re.IGNORECASE,
)

# Structures
STRUCTURE_RE = re.compile(
    r"\b(Major\s+Bridge|Minor\s+Bridge|ROB|RUB|VUP|PUP|Box\s+Culvert|Pipe\s+Culvert|Slab\s+Culvert|Culvert|Flyover|Underpass)\b([^\n\r]{0,160})",
    re.IGNORECASE,
)
SPAN_RE = re.compile(r"(?:span\s*(?:arrangement)?\s*[:\-–]?\s*)(\d+\s*[x×]\s*\d+(?:\.\d+)?\s*(?:m|mm)?|\d+(?:\.\d+)?\s*m)", re.IGNORECASE)
OPENINGS_RE = re.compile(r"(?:no\.?\s*of\s*openings|openings|vents)\s*[:\-–]?\s*(\d+)", re.IGNORECASE)
STRUCT_DIM_RE = re.compile(r"\b(length|width|height)\s*[:\-–]?\s*(\d+(?:\.\d+)?)\s*(m|mm|cm)\b", re.IGNORECASE)

# Cost estimates
COST_PATTERNS: list[tuple[str, str, re.Pattern[str]]] = [
    ("construction_cost", "component_cost", re.compile(r"(?:civil\s*/?\s*construction\s*cost|construction\s*cost|civil\s*works\s*cost)\s*[:\-–]?\s*((?:Rs\.?|INR|₹)?\s*\d[\d,]*(?:\.\d+)?(?:\s*(?:Crore|Cr\.?|Lakh|Lakhs))?)", re.IGNORECASE)),
    ("land_acquisition_cost", "component_cost", re.compile(r"(?:land\s*acquisition\s*(?:\(LA\)\s*)?cost|LA\s*cost)\s*[:\-–]?\s*((?:Rs\.?|INR|₹)?\s*\d[\d,]*(?:\.\d+)?(?:\s*(?:Crore|Cr\.?|Lakh|Lakhs))?)", re.IGNORECASE)),
    ("utility_shifting_cost", "component_cost", re.compile(r"(?:utility\s*shifting\s*cost)\s*[:\-–]?\s*((?:Rs\.?|INR|₹)?\s*\d[\d,]*(?:\.\d+)?(?:\s*(?:Crore|Cr\.?|Lakh|Lakhs))?)", re.IGNORECASE)),
    ("grand_total_cost", "grand_total", re.compile(r"(?:grand\s*total(?:\s*project\s*cost)?|total\s*project\s*cost|total\s*estimated\s*cost)\s*[:\-–]?\s*((?:Rs\.?|INR|₹)?\s*\d[\d,]*(?:\.\d+)?(?:\s*(?:Crore|Cr\.?|Lakh|Lakhs))?)", re.IGNORECASE)),
]

# Traffic & survey data
TRAFFIC_PATTERNS: list[tuple[str, str, str, re.Pattern[str]]] = [
    ("aadt", "traffic_volume", "vehicles_per_day", re.compile(r"\bAADT\s*[:\-–]?\s*(\d[\d,]*(?:\.\d+)?)\s*(?:vehicles/day|veh/day|PCU/day)?", re.IGNORECASE)),
    ("traffic_volume_pcu", "traffic_volume", "pcu_per_day", re.compile(r"(?:traffic\s*volume|design\s*traffic)\s*[:\-–]?\s*(\d[\d,]*(?:\.\d+)?)\s*(PCU/day|PCUs/day|vehicles/day)", re.IGNORECASE)),
    ("cbr", "soil_parameter", "percent", re.compile(r"(?:design\s*)?\bCBR\s*(?:value)?\s*[:\-–=]?\s*(\d+(?:\.\d+)?)\s*%?", re.IGNORECASE)),
    ("msa", "design_traffic", "msa", re.compile(r"(?:design\s*traffic\s*)?\bMSA\s*[:\-–=]?\s*(\d+(?:\.\d+)?)|(\d+(?:\.\d+)?)\s*MSA\b", re.IGNORECASE)),
]


SECTION_HEADING_RE = re.compile(
    r"^\s*(?:section|chapter|package)\s*[:\-–]?\s*[A-Za-z0-9.\-/\s]{1,80}$",
    re.IGNORECASE,
)
TRAIL_COLON_RE = re.compile(r"[:\-–]\s*$")
STANDALONE_UNIT_RE = re.compile(r"^(?:mm|cm|m|km|km/h|kmph|crore|cr\.?|lakh|lakhs)\b", re.IGNORECASE)


def _join_split_continuations(raw_lines: list[str]) -> list[str]:
    """Safely join label-only lines with their value line and numeric values with detached units."""
    joined: list[str] = []
    i = 0
    while i < len(raw_lines):
        curr = raw_lines[i].strip()
        if not curr:
            joined.append("")
            i += 1
            continue

        if i + 1 < len(raw_lines):
            nxt = raw_lines[i + 1].strip()
            if nxt and not SECTION_HEADING_RE.match(nxt):
                if TRAIL_COLON_RE.search(curr) and len(nxt) <= 80:
                    joined.append(f"{curr} {nxt}")
                    i += 2
                    continue
                if re.search(r"\d+(?:\.\d+)?\s*$", curr) and STANDALONE_UNIT_RE.match(nxt) and len(nxt) <= 20:
                    joined.append(f"{curr} {nxt}")
                    i += 2
                    continue

        joined.append(curr)
        i += 1
    return joined


def extract_entities_from_page_text(
    page_number: int,
    text: str,
) -> list[EntityCandidate]:
    """Extract structured highway engineering entities from a single page's text."""
    if not text or not text.strip():
        return []

    candidates: list[EntityCandidate] = []
    lines = _join_split_continuations(text.splitlines())
    current_section: str | None = None

    for line in lines:
        stripped = line.strip()
        if not stripped:
            continue
        if SECTION_HEADING_RE.match(stripped) and ":" not in stripped:
            current_section = clamp_snippet(stripped, 120)
        snippet = clamp_snippet(stripped)

        # 1. Project Metadata
        for field_name, subtype, pattern, conf in METADATA_PATTERNS:
            m = pattern.search(stripped)
            if m:
                raw_val = (m.group(1) or (m.group(2) if m.lastindex and m.lastindex >= 2 else "")).strip()
                if raw_val:
                    norm_val = raw_val.upper().replace(" ", "-") if field_name == "nh_number" else " ".join(raw_val.split())
                    candidates.append(
                        EntityCandidate(
                            entity_type="project_metadata",
                            entity_subtype=subtype,
                            field_name=field_name,
                            raw_value=raw_val,
                            normalized_value=norm_val,
                            normalized_unit=None,
                            attributes=None,
                            page_number=page_number,
                            source_table_id=None,
                            source_row_index=None,
                            source_text=snippet,
                            extraction_method="regex_labeled_text",
                            confidence=conf,
                        )
                    )

        ds_match = DESIGN_SPEED_RE.search(stripped)
        if ds_match:
            val_s, unit_s = ds_match.group(1), ds_match.group(2)
            norm_v, norm_u, status = normalize_dimension(val_s, unit_s, domain="speed")
            candidates.append(
                EntityCandidate(
                    entity_type="project_metadata",
                    entity_subtype="design_speed",
                    field_name="design_speed",
                    raw_value=f"{val_s} {unit_s}",
                    normalized_value=norm_v,
                    normalized_unit=norm_u,
                    attributes=None,
                    page_number=page_number,
                    source_table_id=None,
                    source_row_index=None,
                    source_text=snippet,
                    extraction_method="regex_labeled_text",
                    confidence=0.9,
                    extraction_status=status,
                )
            )

        pl_match = PROJECT_LENGTH_RE.search(stripped)
        if pl_match:
            val_s, unit_s = pl_match.group(1), pl_match.group(2)
            norm_v, norm_u, status = normalize_dimension(val_s, unit_s, domain="geometry")
            candidates.append(
                EntityCandidate(
                    entity_type="project_metadata",
                    entity_subtype="project_length",
                    field_name="project_length",
                    raw_value=f"{val_s} {unit_s}",
                    normalized_value=norm_v,
                    normalized_unit=norm_u,
                    attributes=None,
                    page_number=page_number,
                    source_table_id=None,
                    source_row_index=None,
                    source_text=snippet,
                    extraction_method="regex_labeled_text",
                    confidence=0.9,
                    extraction_status=status,
                )
            )

        # 2. Chainage ranges & standalone points
        range_spans: list[tuple[int, int]] = []
        for rm in CHAINAGE_RANGE_RE.finditer(stripped):
            start_raw, end_raw = rm.group(1).strip(), rm.group(2).strip()
            start_norm = normalize_chainage_with_notation(start_raw)
            end_norm = normalize_chainage_with_notation(end_raw)
            if start_norm and end_norm:
                range_spans.append((rm.start(), rm.end()))
                start_m, _, start_not = start_norm
                end_m, _, end_not = end_norm
                candidates.append(
                    EntityCandidate(
                        entity_type="chainage",
                        entity_subtype="chainage_range",
                        field_name="chainage_range",
                        raw_value=f"{start_raw} to {end_raw}",
                        normalized_value=f"{start_m}-{end_m}",
                        normalized_unit="metres",
                        attributes={
                            "start_raw": start_raw,
                            "end_raw": end_raw,
                            "start_m": start_m,
                            "end_m": end_m,
                            "span_m": end_m - start_m,
                            "start_notation": start_not,
                            "end_notation": end_not,
                        },
                        page_number=page_number,
                        source_table_id=None,
                        source_row_index=None,
                        source_text=snippet,
                        extraction_method="regex_pattern_text",
                        confidence=0.92,
                    )
                )

        for pm in CHAINAGE_POINT_RE.finditer(stripped):
            if any(s <= pm.start() and pm.end() <= e for s, e in range_spans):
                continue
            pt_raw = pm.group(1).strip()
            pt_norm = normalize_chainage_with_notation(pt_raw)
            if pt_norm:
                pt_m, unit, notation = pt_norm
                has_label = bool(re.search(r"\b(?:ch(?:ainage)?|km)\b", stripped, re.IGNORECASE))
                candidates.append(
                    EntityCandidate(
                        entity_type="chainage",
                        entity_subtype="chainage_point",
                        field_name="chainage",
                        raw_value=pt_raw,
                        normalized_value=str(pt_m),
                        normalized_unit=unit,
                        attributes={"notation": notation},
                        page_number=page_number,
                        source_table_id=None,
                        source_row_index=None,
                        source_text=snippet,
                        extraction_method="regex_pattern_text",
                        confidence=0.88 if has_label else 0.72,
                    )
                )

        # 3. Road Geometry (check compound expressions before scalar patterns)
        matched_geo_fields: set[str] = set()
        for field_name, c_pattern in COMPOUND_GEOMETRY_PATTERNS:
            cgm = c_pattern.search(stripped)
            if cgm:
                count_s, val_s, unit_s = cgm.group(1), cgm.group(2), cgm.group(3)
                norm_v, norm_u, status, attrs = normalize_compound_dimension(
                    count_s, val_s, unit_s, domain="geometry"
                )
                matched_geo_fields.add(field_name)
                candidates.append(
                    EntityCandidate(
                        entity_type="road_geometry",
                        entity_subtype="dimension",
                        field_name=field_name,
                        raw_value=cgm.group(0).split(":", 1)[-1].strip()
                        if ":" in cgm.group(0)
                        else f"{count_s} x {val_s} {unit_s}",
                        normalized_value=norm_v,
                        normalized_unit=norm_u,
                        attributes=attrs,
                        page_number=page_number,
                        source_table_id=None,
                        source_row_index=None,
                        source_text=snippet,
                        extraction_method="regex_labeled_text",
                        confidence=0.88,
                        extraction_status=status,
                    )
                )

        for field_name, pattern in GEOMETRY_PATTERNS:
            if field_name in matched_geo_fields:
                continue
            gm = pattern.search(stripped)
            if gm:
                val_s, unit_s = gm.group(1), gm.group(2)
                norm_v, norm_u, status = normalize_dimension(val_s, unit_s, domain="geometry")
                candidates.append(
                    EntityCandidate(
                        entity_type="road_geometry",
                        entity_subtype="dimension",
                        field_name=field_name,
                        raw_value=f"{val_s} {unit_s}",
                        normalized_value=norm_v,
                        normalized_unit=norm_u,
                        attributes=None,
                        page_number=page_number,
                        source_table_id=None,
                        source_row_index=None,
                        source_text=snippet,
                        extraction_method="regex_labeled_text",
                        confidence=0.88,
                        extraction_status=status,
                    )
                )

        lm = NUM_LANES_RE.search(stripped)
        if lm:
            lane_count = lm.group(1) or lm.group(2)
            if lane_count:
                candidates.append(
                    EntityCandidate(
                        entity_type="road_geometry",
                        entity_subtype="lane_configuration",
                        field_name="number_of_lanes",
                        raw_value=lm.group(0).strip(),
                        normalized_value=lane_count,
                        normalized_unit="lanes",
                        attributes=None,
                        page_number=page_number,
                        source_table_id=None,
                        source_row_index=None,
                        source_text=snippet,
                        extraction_method="regex_labeled_text",
                        confidence=0.86,
                    )
                )

        # 4. Pavement Design
        matched_layers: set[str] = set()
        for pm in PAVEMENT_WITH_UNIT_RE.finditer(stripped):
            layer = pm.group(1).upper()
            val_s, unit_s = pm.group(2), pm.group(3)
            norm_v, norm_u, status = normalize_dimension(val_s, unit_s, domain="pavement")
            matched_layers.add(layer)
            candidates.append(
                EntityCandidate(
                    entity_type="pavement_design",
                    entity_subtype="pavement_layer",
                    field_name=f"{layer.lower()}_thickness",
                    raw_value=f"{layer} {val_s} {unit_s}",
                    normalized_value=norm_v,
                    normalized_unit=norm_u,
                    attributes={"layer_name": layer},
                    page_number=page_number,
                    source_table_id=None,
                    source_row_index=None,
                    source_text=snippet,
                    extraction_method="regex_labeled_text",
                    confidence=0.9,
                    extraction_status=status,
                )
            )

        for am in PAVEMENT_AMBIGUOUS_RE.finditer(stripped):
            layer = am.group(1).upper()
            if layer in matched_layers:
                continue
            val_s = am.group(2)
            candidates.append(
                EntityCandidate(
                    entity_type="pavement_design",
                    entity_subtype="pavement_layer",
                    field_name=f"{layer.lower()}_thickness",
                    raw_value=f"{layer} {val_s}",
                    normalized_value=None,
                    normalized_unit=None,
                    attributes={"layer_name": layer, "unlabeled_number": val_s},
                    page_number=page_number,
                    source_table_id=None,
                    source_row_index=None,
                    source_text=snippet,
                    extraction_method="regex_pattern_text",
                    confidence=0.45,
                    extraction_status="ambiguous",
                )
            )

        # 5. Structures (scoped chainage proximity — avoids cross-structure bleed)
        for sm in STRUCTURE_RE.finditer(stripped):
            stype = " ".join(sm.group(1).split())
            tail = sm.group(2) or ""
            next_struct = STRUCTURE_RE.search(tail)
            if next_struct:
                tail = tail[: next_struct.start()]
            attrs: dict[str, str | bool] = {"structure_type": stype}

            ch_matches = list(CHAINAGE_POINT_RE.finditer(tail))
            ambiguous_ch = False
            if len(ch_matches) == 1:
                ch_norm = normalize_chainage(ch_matches[0].group(1))
                if ch_norm:
                    attrs["chainage_raw"] = ch_matches[0].group(1)
                    attrs["chainage_m"] = str(ch_norm[0])
            elif len(ch_matches) > 1:
                attrs["chainage_ambiguous"] = True
                ambiguous_ch = True

            sp_m = SPAN_RE.search(tail)
            if sp_m:
                attrs["span"] = sp_m.group(1).strip()

            op_m = OPENINGS_RE.search(tail)
            if op_m:
                attrs["openings"] = op_m.group(1).strip()

            for dm in STRUCT_DIM_RE.finditer(tail):
                attrs[dm.group(1).lower()] = f"{dm.group(2)} {dm.group(3)}"

            has_detail = len(attrs) > 1 and not ambiguous_ch
            candidates.append(
                EntityCandidate(
                    entity_type="structure",
                    entity_subtype=stype.lower().replace(" ", "_"),
                    field_name="highway_structure",
                    raw_value=f"{stype}{tail}".strip(),
                    normalized_value=stype,
                    normalized_unit=None,
                    attributes=attrs,
                    page_number=page_number,
                    source_table_id=None,
                    source_row_index=None,
                    source_text=snippet,
                    extraction_method="regex_labeled_text",
                    confidence=0.86 if has_detail else (0.5 if ambiguous_ch else 0.68),
                    extraction_status="ambiguous" if ambiguous_ch else ("extracted" if has_detail else "partial"),
                )
            )

        # 7. Cost Estimates
        for field_name, subtype, pattern in COST_PATTERNS:
            cm = pattern.search(stripped)
            if cm:
                raw_amt = cm.group(1).strip()
                norm_v, norm_u = normalize_indian_amount(raw_amt, stripped)
                candidates.append(
                    EntityCandidate(
                        entity_type="cost_estimate",
                        entity_subtype=subtype,
                        field_name=field_name,
                        raw_value=raw_amt,
                        normalized_value=norm_v,
                        normalized_unit=norm_u,
                        attributes=None,
                        page_number=page_number,
                        source_table_id=None,
                        source_row_index=None,
                        source_text=snippet,
                        extraction_method="regex_labeled_text",
                        confidence=0.88 if norm_v else 0.55,
                        extraction_status="extracted" if norm_v else "partial",
                    )
                )

        # 8. Traffic & Survey Data
        for field_name, subtype, default_unit, pattern in TRAFFIC_PATTERNS:
            tm = pattern.search(stripped)
            if tm:
                raw_val = (tm.group(1) or (tm.group(2) if tm.lastindex and tm.lastindex >= 2 else "")).strip()
                if raw_val:
                    norm_v = raw_val.replace(",", "")
                    candidates.append(
                        EntityCandidate(
                            entity_type="traffic_survey",
                            entity_subtype=subtype,
                            field_name=field_name,
                            raw_value=tm.group(0).strip(),
                            normalized_value=norm_v,
                            normalized_unit=default_unit,
                            attributes=None,
                            page_number=page_number,
                            source_table_id=None,
                            source_row_index=None,
                            source_text=snippet,
                            extraction_method="regex_labeled_text",
                            confidence=0.86,
                        )
                    )

    if current_section:
        for c in candidates:
            if c.attributes is None:
                c.attributes = {}
            c.attributes.setdefault("section_context", current_section)

    return candidates
