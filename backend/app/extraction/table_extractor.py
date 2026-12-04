"""Advanced deterministic entity extraction from persisted PDF tables (multi-page, headers, merged cells)."""

from dataclasses import dataclass
import re

from app.extraction.normalizers import (
    EntityCandidate,
    clamp_snippet,
    normalize_chainage,
    normalize_dimension,
    normalize_indian_amount,
)

HEADER_KEYWORDS = (
    "item no",
    "item code",
    "sl. no",
    "sl no",
    "sr. no",
    "sr no",
    "description",
    "particulars",
    "item of work",
    "unit",
    "uom",
    "quantity",
    "qty",
    "rate",
    "amount",
    "total",
    "cost head",
    "component",
    "layer",
    "crust",
    "thickness",
    "depth",
    "structure",
    "bridge",
    "culvert",
    "chainage",
    "span",
    "opening",
)

UNIT_SUBHEADER_RE = re.compile(r"\b(mm|cm|m|cum|sqm|rm|mt|nos|inr|rs\.?|crore|lakh|unit)\b", re.IGNORECASE)
CAPTION_PREFIX_RE = re.compile(r"^\s*(?:table|schedule|annexure|appendix)\s+[\dA-Za-z.\-]+", re.IGNORECASE)
SUBTOTAL_ROW_RE = re.compile(r"^\s*(?:sub\s*-?\s*total|total|grand\s+total|carried\s+over)\b", re.IGNORECASE)


def _cell(row: list[str | None], idx: int | None) -> str:
    if idx is None or idx < 0 or idx >= len(row):
        return ""
    val = row[idx]
    return " ".join(str(val).split()) if val is not None else ""


def _find_col(headers: list[str], keywords: tuple[str, ...]) -> int | None:
    for idx, h in enumerate(headers):
        h_low = h.lower()
        if any(kw in h_low for kw in keywords):
            return idx
    return None


def _score_header_row(row: list[str | None]) -> int:
    cells = [_cell(row, i).lower() for i in range(len(row))]
    non_empty = [c for c in cells if c]
    if len(non_empty) < 2:
        return 0
    if len(non_empty) == 1 or (non_empty and CAPTION_PREFIX_RE.match(non_empty[0]) and len(non_empty) <= 2):
        return 0
    score = 0
    for c in non_empty:
        if any(kw in c for kw in HEADER_KEYWORDS):
            score += 2
        elif len(c) <= 24 and not re.match(r"^\d[\d,.\s]*$", c):
            score += 1
    return score


def detect_table_headers(rows: list[list[str | None]]) -> tuple[list[str], int]:
    """
    Detect the true header row (skipping caption rows and combining 2-row unit subheaders).
    Returns (headers, start_data_row_index). Returns ([], 0) if no reliable header is found.
    """
    if len(rows) < 2:
        return [], 0

    best_idx = -1
    best_score = 0
    scan_limit = min(4, len(rows) - 1)
    for idx in range(scan_limit):
        sc = _score_header_row(rows[idx])
        if sc > best_score:
            best_score = sc
            best_idx = idx

    if best_idx < 0 or best_score < 4:
        return [], 0

    col_count = max(len(rows[best_idx]), len(rows[best_idx + 1]) if best_idx + 1 < len(rows) else 0)
    base_headers = [_cell(rows[best_idx], i) for i in range(col_count)]
    start_row = best_idx + 1

    # Merge second header row if it contains units/sub-labels and no numeric data rows
    if best_idx + 1 < len(rows) - 1:
        next_row = rows[best_idx + 1]
        next_cells = [_cell(next_row, i) for i in range(col_count)]
        has_numbers = any(re.match(r"^\d[\d,]*(?:\.\d+)?$", c) for c in next_cells if c)
        has_unit_hints = any(UNIT_SUBHEADER_RE.search(c) for c in next_cells if c)
        if not has_numbers and has_unit_hints:
            base_headers = [
                f"{b} {n}".strip() if n and n.lower() not in b.lower() else b
                for b, n in zip(base_headers, next_cells)
            ]
            start_row = best_idx + 2

    return base_headers, start_row


def _is_repeated_header_row(row: list[str | None], headers: list[str]) -> bool:
    if not headers:
        return False
    row_cells = [_cell(row, i).lower() for i in range(len(headers))]
    hdr_cells = [h.lower() for h in headers]
    non_empty_matches = sum(1 for r, h in zip(row_cells, hdr_cells) if r and h and r == h)
    return non_empty_matches >= max(2, len([h for h in hdr_cells if h]) // 2)


def _extract_boq_table(
    table_id: str,
    page_number: int,
    rows: list[list[str | None]],
    headers: list[str],
    start_row: int,
    extra_attrs: dict | None = None,
) -> list[EntityCandidate]:
    item_col = _find_col(headers, ("item no", "item code", "sl. no", "sl no", "sr. no", "sr no"))
    desc_col = _find_col(headers, ("description", "particulars", "item of work"))
    unit_col = _find_col(headers, ("unit", "uom"))
    qty_col = _find_col(headers, ("quantity", "qty"))
    rate_col = _find_col(headers, ("rate",))
    amt_col = _find_col(headers, ("amount", "total cost", "total"))
    ch_col = _find_col(headers, ("chainage", "location"))

    if desc_col is None or (qty_col is None and amt_col is None):
        return []

    results: list[EntityCandidate] = []
    last_desc = ""
    for r_idx in range(start_row, len(rows)):
        row = rows[r_idx]
        if _is_repeated_header_row(row, headers):
            continue

        desc = _cell(row, desc_col)
        if desc and SUBTOTAL_ROW_RE.match(desc):
            continue

        item_no = _cell(row, item_col)
        unit = _cell(row, unit_col)
        qty = _cell(row, qty_col)
        rate = _cell(row, rate_col)
        amt = _cell(row, amt_col)
        chainage = _cell(row, ch_col)

        # Conservative merged-cell forward fill for vertically merged descriptions
        if not desc and last_desc and (qty or amt) and row[desc_col] is None if desc_col < len(row) else False:
            desc = last_desc

        if not desc or not any([qty, rate, amt]):
            if desc:
                last_desc = desc
            continue

        last_desc = desc
        attrs = {
            "item_number": item_no or None,
            "description": desc,
            "quantity": qty or None,
            "unit": unit or None,
            "rate": rate or None,
            "amount": amt or None,
            "chainage": chainage or None,
            **(extra_attrs or {}),
        }
        snippet = clamp_snippet(" | ".join(c for c in [item_no, desc, qty, unit, rate, amt] if c))
        norm_qty = qty.replace(",", "") if qty and re.match(r"^\d[\d,]*(?:\.\d+)?$", qty) else None
        is_complete = bool(desc and (qty or amt))

        results.append(
            EntityCandidate(
                entity_type="boq_schedule",
                entity_subtype="boq_item",
                field_name="boq_item",
                raw_value=desc,
                normalized_value=norm_qty,
                normalized_unit=unit or None,
                attributes=attrs,
                page_number=page_number,
                source_table_id=table_id,
                source_row_index=r_idx,
                source_text=snippet,
                extraction_method="table_header_row",
                confidence=0.9 if (item_no and unit and qty) else 0.8,
                extraction_status="extracted" if is_complete else "partial",
            )
        )
    return results


def _extract_cost_table(
    table_id: str,
    page_number: int,
    rows: list[list[str | None]],
    headers: list[str],
    start_row: int,
    extra_attrs: dict | None = None,
) -> list[EntityCandidate]:
    comp_col = _find_col(headers, ("cost head", "component", "particulars", "description"))
    if comp_col is None:
        # Match 'item' only when not 'item no' / 'item code'
        for idx, h in enumerate(headers):
            h_low = h.lower()
            if "item" in h_low and "no" not in h_low and "code" not in h_low:
                comp_col = idx
                break
    amt_col = _find_col(headers, ("amount", "cost", "inr", "rs", "crore", "lakh", "estimate"))
    if comp_col is None or amt_col is None:
        return []

    amt_header = headers[amt_col] if amt_col < len(headers) else ""
    results: list[EntityCandidate] = []
    for r_idx in range(start_row, len(rows)):
        row = rows[r_idx]
        if _is_repeated_header_row(row, headers):
            continue
        comp = _cell(row, comp_col)
        amt = _cell(row, amt_col)
        if not comp or not amt:
            continue
        norm_v, norm_u = normalize_indian_amount(amt, amt_header)
        if norm_v is None:
            continue

        comp_low = comp.lower()
        subtype = "grand_total" if "total" in comp_low else "component_cost"
        results.append(
            EntityCandidate(
                entity_type="cost_estimate",
                entity_subtype=subtype,
                field_name=comp_low.replace(" ", "_")[:64],
                raw_value=amt,
                normalized_value=norm_v,
                normalized_unit=norm_u,
                attributes={"component": comp, "header": amt_header, **(extra_attrs or {})},
                page_number=page_number,
                source_table_id=table_id,
                source_row_index=r_idx,
                source_text=clamp_snippet(f"{comp} | {amt}"),
                extraction_method="table_header_row",
                confidence=0.89,
            )
        )
    return results


def _extract_pavement_table(
    table_id: str,
    page_number: int,
    rows: list[list[str | None]],
    headers: list[str],
    start_row: int,
    extra_attrs: dict | None = None,
) -> list[EntityCandidate]:
    layer_col = _find_col(headers, ("layer", "crust", "pavement", "material"))
    thick_col = _find_col(headers, ("thickness", "depth"))
    unit_col = _find_col(headers, ("unit",))
    ch_col = _find_col(headers, ("chainage",))
    if layer_col is None or thick_col is None:
        return []

    thick_header = headers[thick_col] if thick_col < len(headers) else ""
    header_unit_m = re.search(r"\b(mm|cm|m)\b", thick_header, re.IGNORECASE)
    default_unit = header_unit_m.group(1) if header_unit_m else None

    results: list[EntityCandidate] = []
    for r_idx in range(start_row, len(rows)):
        row = rows[r_idx]
        if _is_repeated_header_row(row, headers):
            continue
        layer = _cell(row, layer_col)
        thick_raw = _cell(row, thick_col)
        if not layer or not thick_raw:
            continue

        m = re.search(r"(\d+(?:\.\d+)?)\s*(mm|cm|m)?\b", thick_raw, re.IGNORECASE)
        if not m:
            continue
        val_s = m.group(1)
        unit_s = m.group(2) or _cell(row, unit_col) or default_unit
        norm_v, norm_u, status = normalize_dimension(val_s, unit_s, domain="pavement")

        results.append(
            EntityCandidate(
                entity_type="pavement_design",
                entity_subtype="pavement_layer",
                field_name=f"{layer.lower().replace(' ', '_')}_thickness"[:64],
                raw_value=f"{layer} {thick_raw}",
                normalized_value=norm_v,
                normalized_unit=norm_u,
                attributes={
                    "layer_name": layer,
                    "chainage": _cell(row, ch_col) or None,
                    **(extra_attrs or {}),
                },
                page_number=page_number,
                source_table_id=table_id,
                source_row_index=r_idx,
                source_text=clamp_snippet(f"{layer} | {thick_raw}"),
                extraction_method="table_header_row",
                confidence=0.9 if status == "extracted" else 0.5,
                extraction_status=status,
            )
        )
    return results


def _extract_structure_table(
    table_id: str,
    page_number: int,
    rows: list[list[str | None]],
    headers: list[str],
    start_row: int,
    extra_attrs: dict | None = None,
) -> list[EntityCandidate]:
    type_col = _find_col(headers, ("structure", "type", "bridge", "culvert"))
    ch_col = _find_col(headers, ("chainage", "location"))
    span_col = _find_col(headers, ("span", "vent", "opening"))
    id_col = _find_col(headers, ("id", "no", "sl"))
    if type_col is None or (ch_col is None and span_col is None):
        return []

    results: list[EntityCandidate] = []
    for r_idx in range(start_row, len(rows)):
        row = rows[r_idx]
        if _is_repeated_header_row(row, headers):
            continue
        stype = _cell(row, type_col)
        if not stype:
            continue
        ch_raw = _cell(row, ch_col)
        span = _cell(row, span_col)
        sid = _cell(row, id_col)
        ch_norm = normalize_chainage(ch_raw) if ch_raw else None

        attrs = {
            "structure_type": stype,
            "identifier": sid or None,
            "chainage_raw": ch_raw or None,
            "chainage_m": str(ch_norm[0]) if ch_norm else None,
            "span": span or None,
            **(extra_attrs or {}),
        }
        results.append(
            EntityCandidate(
                entity_type="structure",
                entity_subtype=stype.lower().replace(" ", "_")[:64],
                field_name="highway_structure",
                raw_value=f"{stype} {ch_raw} {span}".strip(),
                normalized_value=stype,
                normalized_unit=None,
                attributes=attrs,
                page_number=page_number,
                source_table_id=table_id,
                source_row_index=r_idx,
                source_text=clamp_snippet(" | ".join(c for c in [sid, stype, ch_raw, span] if c)),
                extraction_method="table_header_row",
                confidence=0.88,
            )
        )
    return results


def _run_table_extractors(
    table_id: str,
    page_number: int,
    rows: list[list[str | None]],
    headers: list[str],
    start_row: int,
    extra_attrs: dict | None = None,
) -> list[EntityCandidate]:
    """Run all applicable table extractors independently (supports hybrid BOQ+cost tables)."""
    results: list[EntityCandidate] = []
    boq_items = _extract_boq_table(table_id, page_number, rows, headers, start_row, extra_attrs)
    results.extend(boq_items)

    # Run cost extractor on non-BOQ tables OR hybrid BOQ tables with explicit cost/currency headers
    has_explicit_cost_header = any(
        any(kw in h.lower() for kw in ("cost head", "cost", "crore", "lakh", "inr", "estimate"))
        for h in headers
    )
    if not boq_items or has_explicit_cost_header:
        results.extend(_extract_cost_table(table_id, page_number, rows, headers, start_row, extra_attrs))

    results.extend(_extract_pavement_table(table_id, page_number, rows, headers, start_row, extra_attrs))
    results.extend(_extract_structure_table(table_id, page_number, rows, headers, start_row, extra_attrs))
    return results


def extract_entities_from_table(
    table_id: str,
    page_number: int,
    table_data: dict,
) -> list[EntityCandidate]:
    """Extract structured entities from a single persisted DocumentTableRecord."""
    rows: list[list[str | None]] = table_data.get("raw_rows") or []
    headers, start_row = detect_table_headers(rows)
    if not headers:
        return []
    extra = {"table_bbox": table_data.get("bbox")} if table_data.get("bbox") else None
    return _run_table_extractors(table_id, page_number, rows, headers, start_row, extra)


@dataclass
class TableRecordInput:
    """Lightweight DTO for multi-page table stitching."""

    id: str
    page_number: int
    column_count: int
    table_data: dict


def extract_entities_from_tables(tables: list[TableRecordInput]) -> list[EntityCandidate]:
    """
    Extract entities across ordered tables, stitching multi-page continuation tables
    (with or without repeated headers) while preserving each row's exact source_table_id and page_number.
    """
    results: list[EntityCandidate] = []
    prev_headers: list[str] | None = None
    prev_page: int | None = None
    prev_col_count: int | None = None
    logical_group_id: str | None = None

    for tbl in tables:
        rows: list[list[str | None]] = tbl.table_data.get("raw_rows") or []
        if not rows:
            continue
        bbox = tbl.table_data.get("bbox")
        headers, start_row = detect_table_headers(rows)

        is_continuation = False
        if (
            prev_headers is not None
            and prev_page is not None
            and tbl.page_number == prev_page + 1
            and tbl.column_count == prev_col_count
        ):
            if headers and [h.lower() for h in headers] == [h.lower() for h in prev_headers]:
                is_continuation = True
            elif not headers and len(rows) >= 1:
                # Headerless continuation page: reuse previous headers starting at row 0
                headers = prev_headers
                start_row = 0
                is_continuation = True

        if not headers:
            prev_headers = None
            prev_page = tbl.page_number
            prev_col_count = tbl.column_count
            logical_group_id = None
            continue

        if not is_continuation:
            logical_group_id = tbl.id

        extra = {"logical_table_id": logical_group_id}
        if bbox:
            extra["table_bbox"] = bbox

        results.extend(_run_table_extractors(tbl.id, tbl.page_number, rows, headers, start_row, extra))

        prev_headers = headers
        prev_page = tbl.page_number
        prev_col_count = tbl.column_count

    return results
