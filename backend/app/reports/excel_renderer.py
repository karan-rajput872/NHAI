"""openpyxl Excel renderer with formula-injection neutralization and 4 structured worksheets."""

import io
from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

from app.schemas.report import ReportPayload

FORMULA_PREFIXES = ("=", "+", "-", "@", "\t", "\r")


def sanitize_excel_cell(value: object) -> object:
    """Neutralize Excel formula injection on string cells while preserving numbers."""
    if value is None:
        return ""
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return value
    text = str(value)
    if text and (text[0] in FORMULA_PREFIXES or text.lstrip().startswith(FORMULA_PREFIXES)):
        return f"'{text}"
    return text


def _style_header_and_autofit(ws, header_row: int = 1) -> None:
    header_fill = PatternFill(start_color="1E293B", end_color="1E293B", fill_type="solid")
    header_font = Font(bold=True, color="FFFFFF")
    wrap_align = Alignment(wrap_text=True, vertical="top")

    ws.freeze_panes = f"A{header_row + 1}"
    if ws.max_row >= header_row and ws.max_column >= 1:
        last_col = get_column_letter(ws.max_column)
        ws.auto_filter.ref = f"A{header_row}:{last_col}{ws.max_row}"

    for col_idx in range(1, ws.max_column + 1):
        col_letter = get_column_letter(col_idx)
        max_len = 12
        for row_idx in range(1, ws.max_row + 1):
            cell = ws.cell(row=row_idx, column=col_idx)
            cell.alignment = wrap_align
            if row_idx == header_row:
                cell.fill = header_fill
                cell.font = header_font
            val_len = len(str(cell.value or ""))
            if val_len > max_len:
                max_len = val_len
        ws.column_dimensions[col_letter].width = min(max_len + 4, 48)


def render_excel_report(payload: ReportPayload) -> bytes:
    """Render a 4-sheet Excel (.xlsx) engineering observation & evidence register."""
    wb = Workbook()
    d = payload.document

    # 1. Summary
    ws_sum = wb.active
    ws_sum.title = "Summary"
    ws_sum.append(["Field", "Value"])
    summary_rows: list[tuple[str, object]] = [
        ("Document ID", d.document_id),
        ("Original Filename", d.original_filename),
        ("Document Type", d.document_type),
        ("Uploaded At", d.uploaded_at.isoformat()),
        ("Page Count", d.page_count),
        ("Table Count", d.table_count),
        ("Generated At", d.generated_at.isoformat()),
        ("Disclaimer", d.disclaimer),
        (
            "Applied Filters",
            ", ".join(f"{k}={v}" for k, v in payload.applied_filters.items()) or "None",
        ),
        ("Validation PASS", payload.validation_counts_by_status.get("PASS", 0)),
        ("Validation FAIL", payload.validation_counts_by_status.get("FAIL", 0)),
        (
            "Validation REVIEW_REQUIRED",
            payload.validation_counts_by_status.get("REVIEW_REQUIRED", 0),
        ),
        (
            "Validation NOT_EVALUATED",
            payload.validation_counts_by_status.get("NOT_EVALUATED", 0),
        ),
        ("Validation ERROR", payload.validation_counts_by_status.get("ERROR", 0)),
        ("Severity CRITICAL", payload.severity_counts.get("CRITICAL", 0)),
        ("Severity MAJOR", payload.severity_counts.get("MAJOR", 0)),
        ("Severity MINOR", payload.severity_counts.get("MINOR", 0)),
        ("Severity ADVISORY", payload.severity_counts.get("ADVISORY", 0)),
        ("Total Observations (Filtered)", len(payload.observations)),
    ]
    for k, v in summary_rows:
        ws_sum.append([sanitize_excel_cell(k), sanitize_excel_cell(v)])
    _style_header_and_autofit(ws_sum)

    # 2. Validation_Results (preserves original columns A..L and appends compliance traceability M..X)
    ws_val = wb.create_sheet("Validation_Results")
    ws_val.append(
        [
            "Validation ID",
            "Rule ID",
            "Rule Name",
            "Category",
            "Status",
            "Summary",
            "Expected Value",
            "Observed Value",
            "Difference",
            "Tolerance",
            "Rule Version",
            "Evaluated At",
            "Project ID",
            "Domain",
            "Evaluation Type",
            "Evaluation Reason",
            "Source ID",
            "Standard Title",
            "Edition",
            "Clause",
            "Verification Status",
            "Evidence Document",
            "Page Number",
            "Explanation",
        ]
    )
    for v in payload.validations:
        ws_val.append(
            [
                sanitize_excel_cell(v.id),
                sanitize_excel_cell(v.rule_id),
                sanitize_excel_cell(v.rule_name),
                sanitize_excel_cell(v.validation_category),
                sanitize_excel_cell(v.validation_status),
                sanitize_excel_cell(v.summary),
                sanitize_excel_cell(v.expected_value),
                sanitize_excel_cell(v.observed_value),
                sanitize_excel_cell(v.difference),
                sanitize_excel_cell(v.tolerance),
                sanitize_excel_cell(v.rule_version),
                sanitize_excel_cell(v.evaluated_at.isoformat()),
                sanitize_excel_cell(v.project_id or d.project_id or ""),
                sanitize_excel_cell(v.domain),
                sanitize_excel_cell(v.evaluation_type),
                sanitize_excel_cell(v.evaluation_reason or ""),
                sanitize_excel_cell(v.source_id or ""),
                sanitize_excel_cell(v.standard_title or ""),
                sanitize_excel_cell(v.standard_edition or ""),
                sanitize_excel_cell(v.clause_reference or ""),
                sanitize_excel_cell(v.source_verification_status),
                sanitize_excel_cell(", ".join(v.evidence_document_ids) or d.document_id),
                sanitize_excel_cell(", ".join(str(p) for p in v.evidence_pages)),
                sanitize_excel_cell(v.explanation or v.summary),
            ]
        )
    _style_header_and_autofit(ws_val)

    # 3. Observations
    ws_obs = wb.create_sheet("Observations")
    ws_obs.append(
        [
            "Observation ID",
            "Code",
            "Title",
            "Category",
            "Severity",
            "Review Status",
            "Rule ID",
            "Rule Version",
            "Description",
            "Expected Value",
            "Observed Value",
            "Difference",
            "Technical Basis",
            "Suggested Action",
            "Confidence",
            "Reviewed At",
            "Reviewer Comment",
            "Resolution Note",
        ]
    )
    for o in payload.observations:
        ws_obs.append(
            [
                sanitize_excel_cell(o.id),
                sanitize_excel_cell(o.observation_code),
                sanitize_excel_cell(o.title),
                sanitize_excel_cell(o.observation_category),
                sanitize_excel_cell(o.severity),
                sanitize_excel_cell(o.observation_status),
                sanitize_excel_cell(o.rule_id),
                sanitize_excel_cell(o.rule_version),
                sanitize_excel_cell(o.description),
                sanitize_excel_cell(o.expected_value),
                sanitize_excel_cell(o.observed_value),
                sanitize_excel_cell(o.difference),
                sanitize_excel_cell(o.technical_basis),
                sanitize_excel_cell(o.suggested_action),
                sanitize_excel_cell(o.confidence),
                sanitize_excel_cell(o.reviewed_at.isoformat() if o.reviewed_at else ""),
                sanitize_excel_cell(o.reviewer_comment),
                sanitize_excel_cell(o.resolution_note),
            ]
        )
    _style_header_and_autofit(ws_obs)

    # 4. Evidence_Register
    ws_ev = wb.create_sheet("Evidence_Register")
    ws_ev.append(
        [
            "Evidence ID",
            "Observation Code",
            "Source Document ID",
            "Source Document Name",
            "Page Number",
            "Source Table ID",
            "Source Row Index",
            "Evidence Type",
            "Evidence Role",
            "Field Name",
            "Raw Value",
            "Normalized Value",
            "Normalized Unit",
            "Source Text",
            "Extraction Method",
            "Extraction Confidence",
        ]
    )
    for o in payload.observations:
        for ev in o.evidences:
            ws_ev.append(
                [
                    sanitize_excel_cell(ev.id),
                    sanitize_excel_cell(o.observation_code),
                    sanitize_excel_cell(ev.document_id),
                    sanitize_excel_cell(ev.document_name),
                    sanitize_excel_cell(ev.page_number)
                    if ev.page_number is not None
                    else "",
                    sanitize_excel_cell(ev.source_table_id),
                    sanitize_excel_cell(ev.source_row_index)
                    if ev.source_row_index is not None
                    else "",
                    sanitize_excel_cell(ev.evidence_type),
                    sanitize_excel_cell(ev.evidence_role),
                    sanitize_excel_cell(ev.field_name),
                    sanitize_excel_cell(ev.raw_value),
                    sanitize_excel_cell(ev.normalized_value),
                    sanitize_excel_cell(ev.normalized_unit),
                    sanitize_excel_cell(ev.source_text),
                    sanitize_excel_cell(ev.extraction_method),
                    sanitize_excel_cell(ev.extraction_confidence),
                ]
            )
    _style_header_and_autofit(ws_ev)

    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()
