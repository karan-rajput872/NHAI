"""python-docx renderer for Stage 6 editable engineering review reports."""

import io
from docx import Document

from app.schemas.report import ReportPayload


def _add_kv_table(doc: Document, rows: list[tuple[str, str]]) -> None:
    table = doc.add_table(rows=len(rows), cols=2)
    table.style = "Table Grid"
    for idx, (k, v) in enumerate(rows):
        row_cells = table.rows[idx].cells
        row_cells[0].text = str(k)
        row_cells[1].text = "" if v is None else str(v)


def render_docx_report(payload: ReportPayload) -> bytes:
    """Render an editable Word (.docx) engineering review report."""
    doc = Document()
    d = payload.document

    doc.add_heading("DPR Intelligence — Engineering Review Report", level=0)
    disclaimer_p = doc.add_paragraph(d.disclaimer)
    disclaimer_p.italic = True

    # A. Document Information
    doc.add_heading("1. Document Information", level=1)
    _add_kv_table(
        doc,
        [
            ("Document ID", d.document_id),
            ("Original Filename", d.original_filename),
            ("Document Type", d.document_type),
            ("Uploaded At", d.uploaded_at.isoformat()),
            ("Page Count", str(d.page_count)),
            ("Extracted Tables", str(d.table_count)),
            ("Report Generated At", d.generated_at.isoformat()),
            (
                "Applied Filters",
                ", ".join(f"{k}={v}" for k, v in payload.applied_filters.items())
                or "None",
            ),
        ],
    )

    # B. Validation Summary
    doc.add_heading("2. Validation Summary", level=1)
    _add_kv_table(
        doc,
        [
            ("PASS", str(payload.validation_counts_by_status.get("PASS", 0))),
            ("FAIL", str(payload.validation_counts_by_status.get("FAIL", 0))),
            (
                "REVIEW_REQUIRED",
                str(payload.validation_counts_by_status.get("REVIEW_REQUIRED", 0)),
            ),
            (
                "NOT_EVALUATED",
                str(payload.validation_counts_by_status.get("NOT_EVALUATED", 0)),
            ),
            ("ERROR", str(payload.validation_counts_by_status.get("ERROR", 0))),
            (
                "By Category",
                ", ".join(
                    f"{k}: {v}"
                    for k, v in sorted(payload.validation_counts_by_category.items())
                )
                or "None",
            ),
        ],
    )

    # C. Severity Summary
    if payload.validations:
        doc.add_heading("2A. Compliance & Validation Traceability Register", level=1)
        ctbl = doc.add_table(rows=len(payload.validations) + 1, cols=6)
        ctbl.style = "Table Grid"
        c_headers = [
            "Rule / Type",
            "Status / Reason",
            "Standard / Edition / Clause",
            "Verification",
            "Evidence (Docs / Pages)",
            "Expected / Observed / Diff",
        ]
        for idx, h in enumerate(c_headers):
            ctbl.rows[0].cells[idx].text = h
        for r_idx, v in enumerate(payload.validations, start=1):
            cells = ctbl.rows[r_idx].cells
            cells[0].text = f"{v.rule_id} [{v.domain}] ({v.evaluation_type})"
            cells[1].text = f"{v.validation_status} ({v.evaluation_reason or ''})".strip()
            cells[2].text = f"{v.standard_title or 'N/A'} | {v.standard_edition or 'N/A'} | Cl. {v.clause_reference or 'N/A'}"
            cells[3].text = v.source_verification_status
            cells[4].text = (
                f"Docs: {', '.join(doc_id[:8] for doc_id in v.evidence_document_ids) or payload.document.document_id[:8]}; "
                f"Pages: {', '.join(str(p) for p in v.evidence_pages) or 'N/A'}"
            )
            cells[5].text = f"Exp: {v.expected_value or 'N/A'} | Obs: {v.observed_value or 'N/A'} | Diff: {v.difference or 'N/A'}"

    # C. Severity Summary
    doc.add_heading("3. Severity & Review Status Summary", level=1)
    _add_kv_table(
        doc,
        [
            ("CRITICAL", str(payload.severity_counts.get("CRITICAL", 0))),
            ("MAJOR", str(payload.severity_counts.get("MAJOR", 0))),
            ("MINOR", str(payload.severity_counts.get("MINOR", 0))),
            ("ADVISORY", str(payload.severity_counts.get("ADVISORY", 0))),
            (
                "Review Statuses",
                ", ".join(
                    f"{k}: {v}"
                    for k, v in payload.review_status_counts.items()
                    if v > 0
                )
                or "None",
            ),
        ],
    )

    # D & E. Observations & Evidence
    doc.add_heading(
        f"4. Engineering Observations & Evidence ({len(payload.observations)})",
        level=1,
    )

    if not payload.observations:
        doc.add_paragraph(
            "No engineering observations matched the selected criteria for this document."
        )
    else:
        for obs in payload.observations:
            doc.add_heading(
                f"[{obs.severity}] {obs.observation_code}: {obs.title}",
                level=2,
            )
            _add_kv_table(
                doc,
                [
                    ("Observation Status", obs.observation_status),
                    ("Category", obs.observation_category),
                    ("Rule", f"{obs.rule_id} (v{obs.rule_version})"),
                    ("Description", obs.description),
                    ("Expected Value", obs.expected_value or "N/A"),
                    ("Observed Value", obs.observed_value or "N/A"),
                    ("Difference", obs.difference or "N/A"),
                    ("Technical Basis", obs.technical_basis),
                    ("Suggested Corrective Action", obs.suggested_action),
                    ("Extraction Confidence", f"{obs.confidence:.3f}"),
                    (
                        "Reviewed At",
                        obs.reviewed_at.isoformat()
                        if obs.reviewed_at
                        else "Pending review",
                    ),
                    ("Reviewer Comment", obs.reviewer_comment or "None"),
                    ("Resolution Note", obs.resolution_note or "None"),
                ],
            )

            doc.add_heading("Supporting Evidence", level=3)
            if not obs.evidences:
                doc.add_paragraph("No evidence records attached.")
            else:
                ev_tbl = doc.add_table(rows=len(obs.evidences) + 1, cols=7)
                ev_tbl.style = "Table Grid"
                headers = [
                    "Source Document",
                    "Page",
                    "Table / Row",
                    "Role",
                    "Field",
                    "Raw / Normalized Value",
                    "Source Text & Method",
                ]
                for c_idx, h in enumerate(headers):
                    ev_tbl.rows[0].cells[c_idx].text = h

                for r_idx, ev in enumerate(obs.evidences, start=1):
                    cells = ev_tbl.rows[r_idx].cells
                    cells[0].text = ev.document_name
                    cells[1].text = (
                        str(ev.page_number) if ev.page_number is not None else "N/A"
                    )
                    tbl_ref = ev.source_table_id[:8] if ev.source_table_id else "N/A"
                    row_ref = (
                        str(ev.source_row_index)
                        if ev.source_row_index is not None
                        else "N/A"
                    )
                    cells[2].text = f"{tbl_ref} / {row_ref}"
                    cells[3].text = ev.evidence_role
                    cells[4].text = ev.field_name
                    norm_part = (
                        f" (norm: {ev.normalized_value} {ev.normalized_unit or ''})".rstrip()
                        if ev.normalized_value
                        else ""
                    )
                    cells[5].text = f"{ev.raw_value}{norm_part}"
                    cells[6].text = (
                        f"{ev.source_text} [{ev.extraction_method}, conf={ev.extraction_confidence:.2f}]"
                    )

    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()
