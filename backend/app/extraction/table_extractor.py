"""Conservative deterministic entity extraction from persisted PDF tables."""

import re

from app.extraction.normalizers import (
    EntityCandidate,
    clamp_snippet,
    normalize_chainage,
    normalize_dimension,
    normalize_indian_amount,
)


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


def _extract_boq_table(
    table_id: str,
    page_number: int,
    rows: list[list[str | None]],
    headers: list[str],
    start_row: int,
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
    for r_idx in range(start_row, len(rows)):
        row = rows[r_idx]
        desc = _cell(row, desc_col)
        if not desc:
            continue

        item_no = _cell(row, item_col)
        unit = _cell(row, unit_col)
        qty = _cell(row, qty_col)
        rate = _cell(row, rate_col)
        amt = _cell(row, amt_col)
        chainage = _cell(row, ch_col)

        if not any([qty, rate, amt]):
            continue

        attrs = {
            "item_number": item_no or None,
            "description": desc,
            "quantity": qty or None,
            "unit": unit or None,
            "rate": rate or None,
            "amount": amt or None,
            "chainage": chainage or None,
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
) -> list[EntityCandidate]:
    comp_col = _find_col(headers, ("cost head", "component", "particulars", "description", "item"))
    amt_col = _find_col(headers, ("amount", "cost", "inr", "rs", "crore", "lakh", "estimate"))
    if comp_col is None or amt_col is None:
        return []

    amt_header = headers[amt_col] if amt_col < len(headers) else ""
    results: list[EntityCandidate] = []
    for r_idx in range(start_row, len(rows)):
        row = rows[r_idx]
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
                attributes={"component": comp, "header": amt_header},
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


def extract_entities_from_table(
    table_id: str,
    page_number: int,
    table_data: dict,
) -> list[EntityCandidate]:
    """Conservatively extract structured entities from a persisted DocumentTableRecord."""
    rows: list[list[str | None]] = table_data.get("raw_rows") or []
    if len(rows) < 2:
        return []

    headers = [_cell(rows[0], i) for i in range(len(rows[0]))]
    if not any(headers):
        return []

    results: list[EntityCandidate] = []
    boq_items = _extract_boq_table(table_id, page_number, rows, headers, start_row=1)
    if boq_items:
        return boq_items

    cost_items = _extract_cost_table(table_id, page_number, rows, headers, start_row=1)
    if cost_items:
        results.extend(cost_items)

    pav_items = _extract_pavement_table(table_id, page_number, rows, headers, start_row=1)
    if pav_items:
        results.extend(pav_items)

    struct_items = _extract_structure_table(table_id, page_number, rows, headers, start_row=1)
    if struct_items:
        results.extend(struct_items)

    return results
