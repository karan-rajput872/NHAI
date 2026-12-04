"""ReportLab PDF renderer for Stage 6 engineering review reports."""

import io
from pathlib import Path
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen import canvas
from reportlab.platypus import (
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

from app.schemas.report import ReportPayload


def _register_unicode_fonts() -> tuple[str, str]:
    """Register a Unicode-capable TTF font pair when available on Windows/Linux."""
    candidates = [
        (
            Path(r"C:\Windows\Fonts\arial.ttf"),
            Path(r"C:\Windows\Fonts\arialbd.ttf"),
            "DPR-Arial",
            "DPR-Arial-Bold",
        ),
        (
            Path("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"),
            Path("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"),
            "DPR-DejaVu",
            "DPR-DejaVu-Bold",
        ),
    ]
    for reg_path, bold_path, reg_name, bold_name in candidates:
        if reg_path.exists():
            try:
                if reg_name not in pdfmetrics.getRegisteredFontNames():
                    pdfmetrics.registerFont(TTFont(reg_name, str(reg_path)))
                if bold_path.exists() and bold_name not in pdfmetrics.getRegisteredFontNames():
                    pdfmetrics.registerFont(TTFont(bold_name, str(bold_path)))
                    return reg_name, bold_name
                return reg_name, reg_name
            except Exception:
                continue
    return "Helvetica", "Helvetica-Bold"


class _NumberedCanvas(canvas.Canvas):
    """Canvas adding 'Page X of Y' footer to every PDF page."""

    def __init__(self, *args, font_name: str = "Helvetica", **kwargs):
        super().__init__(*args, **kwargs)
        self._saved_page_states: list[dict] = []
        self._footer_font = font_name

    def showPage(self):
        self._saved_page_states.append(dict(self.__dict__))
        self._startPage()

    def save(self):
        num_pages = len(self._saved_page_states)
        for state in self._saved_page_states:
            self.__dict__.update(state)
            self._draw_page_footer(num_pages)
            super().showPage()
        super().save()

    def _draw_page_footer(self, page_count: int) -> None:
        self.saveState()
        self.setFont(self._footer_font, 8)
        self.setFillColor(colors.HexColor("#475569"))
        self.drawString(
            18 * mm,
            10 * mm,
            "DPR Intelligence — NHAI Innovation Hackathon 8.0",
        )
        self.drawRightString(
            A4[0] - 18 * mm,
            10 * mm,
            f"Page {self._pageNumber} of {page_count}",
        )
        self.restoreState()


def _p(text: object, style: ParagraphStyle) -> Paragraph:
    raw = "" if text is None else str(text)
    return Paragraph(escape(raw).replace("\n", "<br/>"), style)


def _styled_kv_table(rows: list[tuple[str, str]], label_style: ParagraphStyle, val_style: ParagraphStyle) -> Table:
    data = [[_p(k, label_style), _p(v, val_style)] for k, v in rows]
    tbl = Table(data, colWidths=[48 * mm, 126 * mm], repeatRows=0)
    tbl.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (0, -1), colors.HexColor("#f1f5f9")),
                ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#cbd5e1")),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("LEFTPADDING", (0, 0), (-1, -1), 6),
                ("RIGHTPADDING", (0, 0), (-1, -1), 6),
                ("TOPPADDING", (0, 0), (-1, -1), 4),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
            ]
        )
    )
    return tbl


def render_pdf_report(payload: ReportPayload) -> bytes:
    """Render a professional ReportLab PDF engineering review report."""
    font_regular, font_bold = _register_unicode_fonts()

    buf = io.BytesIO()
    doc = SimpleDocTemplate(
        buf,
        pagesize=A4,
        leftMargin=18 * mm,
        rightMargin=18 * mm,
        topMargin=16 * mm,
        bottomMargin=18 * mm,
        title=f"DPR Review Report - {payload.document.original_filename}",
    )

    styles = getSampleStyleSheet()
    title_style = ParagraphStyle(
        "DPRTitle",
        parent=styles["Heading1"],
        fontName=font_bold,
        fontSize=15,
        textColor=colors.HexColor("#0f172a"),
        spaceAfter=4,
    )
    h2_style = ParagraphStyle(
        "DPRH2",
        parent=styles["Heading2"],
        fontName=font_bold,
        fontSize=11.5,
        textColor=colors.HexColor("#1e293b"),
        spaceBefore=10,
        spaceAfter=4,
    )
    h3_style = ParagraphStyle(
        "DPRH3",
        parent=styles["Heading3"],
        fontName=font_bold,
        fontSize=10,
        textColor=colors.HexColor("#1d4ed8"),
        spaceBefore=8,
        spaceAfter=3,
    )
    body_style = ParagraphStyle(
        "DPRBody",
        parent=styles["Normal"],
        fontName=font_regular,
        fontSize=8.5,
        leading=11.5,
        textColor=colors.HexColor("#1e293b"),
    )
    label_style = ParagraphStyle(
        "DPRLabel",
        parent=body_style,
        fontName=font_bold,
    )
    disclaimer_style = ParagraphStyle(
        "DPRDisclaimer",
        parent=body_style,
        fontSize=8,
        textColor=colors.HexColor("#475569"),
    )

    story: list = []
    d = payload.document

    story.append(_p("DPR Intelligence — Engineering Review Report", title_style))
    story.append(_p(d.disclaimer, disclaimer_style))
    story.append(Spacer(1, 6))

    # A. Document Information
    story.append(_p("1. Document Information", h2_style))
    story.append(
        _styled_kv_table(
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
            label_style,
            body_style,
        )
    )

    # B. Validation Summary
    story.append(_p("2. Validation Summary", h2_style))
    val_rows = [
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
    ]
    story.append(_styled_kv_table(val_rows, label_style, body_style))

    # B2. Compliance & Traceability Register
    if payload.validations:
        story.append(_p("2A. Compliance & Validation Traceability Register", h2_style))
        comp_data = [
            [
                _p("Rule / Type", label_style),
                _p("Status / Reason", label_style),
                _p("Standard / Verification", label_style),
                _p("Evidence (Doc / Page)", label_style),
                _p("Expected / Observed / Diff", label_style),
            ]
        ]
        for v in payload.validations:
            std_info = (
                f"{v.standard_title or 'N/A'} ({v.standard_edition or 'N/A'}) "
                f"Cl. {v.clause_reference or 'N/A'} [{v.source_verification_status}]"
            )
            ev_info = (
                f"Docs: {', '.join(doc_id[:8] for doc_id in v.evidence_document_ids) or d.document_id[:8]}\n"
                f"Pages: {', '.join(str(p) for p in v.evidence_pages) or 'N/A'}"
            )
            val_cmp = (
                f"Exp: {v.expected_value or 'N/A'}\n"
                f"Obs: {v.observed_value or 'N/A'}\n"
                f"Diff: {v.difference or 'N/A'}"
            )
            comp_data.append(
                [
                    _p(f"{v.rule_id} ({v.domain})\n{v.evaluation_type}", body_style),
                    _p(f"{v.validation_status}\n{v.evaluation_reason or ''}", body_style),
                    _p(std_info, body_style),
                    _p(ev_info, body_style),
                    _p(val_cmp, body_style),
                ]
            )
        comp_tbl = Table(
            comp_data,
            colWidths=[32 * mm, 28 * mm, 42 * mm, 32 * mm, 40 * mm],
            repeatRows=1,
        )
        comp_tbl.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#e2e8f0")),
                    ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#cbd5e1")),
                    ("VALIGN", (0, 0), (-1, -1), "TOP"),
                    ("LEFTPADDING", (0, 0), (-1, -1), 4),
                    ("RIGHTPADDING", (0, 0), (-1, -1), 4),
                    ("TOPPADDING", (0, 0), (-1, -1), 4),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
                ]
            )
        )
        story.append(comp_tbl)

    # C. Severity & Review Status Summary
    story.append(_p("3. Severity & Review Status Summary", h2_style))
    sev_rows = [
        ("CRITICAL", str(payload.severity_counts.get("CRITICAL", 0))),
        ("MAJOR", str(payload.severity_counts.get("MAJOR", 0))),
        ("MINOR", str(payload.severity_counts.get("MINOR", 0))),
        ("ADVISORY", str(payload.severity_counts.get("ADVISORY", 0))),
        (
            "Review Statuses",
            ", ".join(
                f"{k}: {v}" for k, v in payload.review_status_counts.items() if v > 0
            )
            or "None",
        ),
    ]
    story.append(_styled_kv_table(sev_rows, label_style, body_style))

    # D & E. Observation Details & Evidence Register
    story.append(
        _p(
            f"4. Engineering Observations & Evidence ({len(payload.observations)})",
            h2_style,
        )
    )

    if not payload.observations:
        story.append(
            _p(
                "No engineering observations matched the selected criteria for this document.",
                body_style,
            )
        )
    else:
        for obs in payload.observations:
            story.append(
                _p(f"[{obs.severity}] {obs.observation_code}: {obs.title}", h3_style)
            )
            obs_kv = [
                ("Observation Status", obs.observation_status),
                ("Category", obs.observation_category),
                ("Rule", f"{obs.rule_id} (v{obs.rule_version})"),
                ("Description", obs.description),
                ("Expected Value", obs.expected_value or "N/A"),
                ("Observed Value", obs.observed_value or "N/A"),
                ("Difference", obs.difference or "N/A"),
                ("Technical Basis", obs.technical_basis),
                ("Suggested Action", obs.suggested_action),
                ("Extraction Confidence", f"{obs.confidence:.3f}"),
                (
                    "Reviewed At",
                    obs.reviewed_at.isoformat() if obs.reviewed_at else "Pending review",
                ),
                ("Reviewer Comment", obs.reviewer_comment or "None"),
                ("Resolution Note", obs.resolution_note or "None"),
            ]
            story.append(_styled_kv_table(obs_kv, label_style, body_style))
            story.append(Spacer(1, 4))

            if obs.evidences:
                ev_header = [
                    _p("Source Doc", label_style),
                    _p("Page / Table / Row", label_style),
                    _p("Role", label_style),
                    _p("Raw / Normalized Value", label_style),
                    _p("Source Text & Method", label_style),
                ]
                ev_data = [ev_header]
                for ev in obs.evidences:
                    loc = f"p.{ev.page_number}" if ev.page_number is not None else "p.N/A"
                    if ev.source_table_id:
                        loc += f" | tbl:{ev.source_table_id[:8]}"
                    if ev.source_row_index is not None:
                        loc += f" | row:{ev.source_row_index}"
                    val_str = ev.raw_value
                    if ev.normalized_value:
                        val_str += f"\n(norm: {ev.normalized_value} {ev.normalized_unit or ''})".rstrip()
                    src_str = f"{ev.source_text}\n[{ev.extraction_method}, conf={ev.extraction_confidence:.2f}]"
                    ev_data.append(
                        [
                            _p(ev.document_name, body_style),
                            _p(loc, body_style),
                            _p(ev.evidence_role, body_style),
                            _p(val_str, body_style),
                            _p(src_str, body_style),
                        ]
                    )

                ev_tbl = Table(
                    ev_data,
                    colWidths=[30 * mm, 28 * mm, 24 * mm, 36 * mm, 56 * mm],
                    repeatRows=1,
                )
                ev_tbl.setStyle(
                    TableStyle(
                        [
                            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#e2e8f0")),
                            ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#cbd5e1")),
                            ("VALIGN", (0, 0), (-1, -1), "TOP"),
                            ("LEFTPADDING", (0, 0), (-1, -1), 4),
                            ("RIGHTPADDING", (0, 0), (-1, -1), 4),
                            ("TOPPADDING", (0, 0), (-1, -1), 3),
                            ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
                        ]
                    )
                )
                story.append(ev_tbl)
            story.append(Spacer(1, 8))

    doc.build(
        story,
        canvasmaker=lambda *args, **kwargs: _NumberedCanvas(
            *args, font_name=font_regular, **kwargs
        ),
    )
    return buf.getvalue()
