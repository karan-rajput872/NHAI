"""Executive intelligence summary & multi-format risk register export (Phase J)."""

from __future__ import annotations

from datetime import datetime, timezone
from io import BytesIO
import json

from openpyxl import Workbook
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.models.document import DocumentRecord
from app.models.finding_review import FindingReviewRecord
from app.models.project import ProjectRecord
from app.models.risk_intelligence import (
    ProjectRiskRecord,
    RiskCorrelationGroupRecord,
    RiskTrendEventRecord,
)
from app.models.validation_result import ValidationResultRecord
from app.reports.excel_renderer import sanitize_excel_cell
from app.reports.report_service import sanitize_download_stem
from app.schemas.risk import ExecutiveSummaryResponse
from app.services.risk_analytics_service import OPEN_REVIEW_STATUSES
from app.services.risk_register_service import RiskValidationError
from app.services.risk_scoring_service import (
    PROVISIONAL_DISCLAIMER,
    RISK_MODEL_VERSION,
    _extract_confidence,
)

EXPORT_MEDIA_TYPES = {
    "json": "application/json",
    "xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    "pdf": "application/pdf",
}


def build_executive_summary(db: Session, *, project: ProjectRecord) -> ExecutiveSummaryResponse:
    """Build an evidence-backed executive intelligence overview for a single project."""
    now = datetime.now(timezone.utc)

    documents_assessed = int(
        db.query(func.count(DocumentRecord.id))
        .filter(DocumentRecord.project_id == project.id)
        .scalar()
        or 0
    )
    findings = (
        db.query(ValidationResultRecord)
        .filter(ValidationResultRecord.project_id == project.id)
        .all()
    )
    total_validation_findings = len(findings)
    low_confidence_finding_count = sum(
        1 for f in findings if (_extract_confidence(f) is None or (_extract_confidence(f) or 0.0) < 0.70)
    )

    total_risks = int(
        db.query(func.count(ProjectRiskRecord.id))
        .filter(ProjectRiskRecord.project_id == project.id)
        .scalar()
        or 0
    )
    risk_counts_by_priority = {
        str(p): int(c)
        for p, c in db.query(ProjectRiskRecord.effective_priority, func.count(ProjectRiskRecord.id))
        .filter(ProjectRiskRecord.project_id == project.id)
        .group_by(ProjectRiskRecord.effective_priority)
        .all()
    }
    risk_counts_by_status = {
        str(s): int(c)
        for s, c in db.query(ProjectRiskRecord.status, func.count(ProjectRiskRecord.id))
        .filter(ProjectRiskRecord.project_id == project.id)
        .group_by(ProjectRiskRecord.status)
        .all()
    }
    high_priority_unresolved_count = int(
        db.query(func.count(ProjectRiskRecord.id))
        .filter(
            ProjectRiskRecord.project_id == project.id,
            ProjectRiskRecord.effective_priority.in_(["CRITICAL", "HIGH"]),
            ProjectRiskRecord.status.notin_(["RESOLVED", "CLOSED"]),
        )
        .scalar()
        or 0
    )

    review_counts_by_status = {
        str(s): int(c)
        for s, c in db.query(FindingReviewRecord.status, func.count(FindingReviewRecord.id))
        .filter(FindingReviewRecord.project_id == project.id)
        .group_by(FindingReviewRecord.status)
        .all()
    }
    unassigned_reviews = int(
        db.query(func.count(FindingReviewRecord.id))
        .filter(
            FindingReviewRecord.project_id == project.id,
            FindingReviewRecord.assigned_to_user_id.is_(None),
            FindingReviewRecord.status.in_(OPEN_REVIEW_STATUSES),
        )
        .scalar()
        or 0
    )

    correlation_group_count = int(
        db.query(func.count(RiskCorrelationGroupRecord.id))
        .filter(RiskCorrelationGroupRecord.project_id == project.id)
        .scalar()
        or 0
    )
    recent_trend_counts = {
        str(et): int(c)
        for et, c in db.query(RiskTrendEventRecord.event_type, func.count(RiskTrendEventRecord.id))
        .filter(RiskTrendEventRecord.project_id == project.id)
        .group_by(RiskTrendEventRecord.event_type)
        .all()
    }

    return ExecutiveSummaryResponse(
        project_id=project.id,
        project_name=project.name,
        generated_at=now,
        risk_model_version=RISK_MODEL_VERSION,
        disclaimer=PROVISIONAL_DISCLAIMER,
        documents_assessed=documents_assessed,
        total_validation_findings=total_validation_findings,
        total_risks=total_risks,
        risk_counts_by_priority=risk_counts_by_priority,
        risk_counts_by_status=risk_counts_by_status,
        high_priority_unresolved_count=high_priority_unresolved_count,
        review_counts_by_status=review_counts_by_status,
        unassigned_reviews=unassigned_reviews,
        correlation_group_count=correlation_group_count,
        recent_trend_counts=recent_trend_counts,
        low_confidence_finding_count=low_confidence_finding_count,
    )


def export_risk_register_bytes(
    db: Session,
    *,
    project: ProjectRecord,
    export_format: str,
) -> tuple[bytes, str, str]:
    """Export project risk register and executive summary in JSON, XLSX, or PDF."""
    fmt = export_format.strip().lower()
    if fmt not in EXPORT_MEDIA_TYPES:
        raise RiskValidationError(
            f"Unsupported export format '{export_format}'. Supported: json, xlsx, pdf."
        )

    summary = build_executive_summary(db, project=project)
    risks = (
        db.query(ProjectRiskRecord)
        .filter(ProjectRiskRecord.project_id == project.id)
        .order_by(ProjectRiskRecord.system_score.desc(), ProjectRiskRecord.first_detected_at.asc())
        .all()
    )

    stem = sanitize_download_stem(project.name)
    filename = f"{stem}-risk-register.{fmt}"

    if fmt == "json":
        payload = {
            "executive_summary": summary.model_dump(mode="json"),
            "risk_model_version": RISK_MODEL_VERSION,
            "disclaimer": PROVISIONAL_DISCLAIMER,
            "risks": [
                {
                    "id": r.id,
                    "title": r.title,
                    "description": r.description,
                    "risk_category": r.risk_category,
                    "status": r.status,
                    "effective_priority": r.effective_priority,
                    "system_priority": r.system_priority,
                    "human_priority_override": r.human_priority_override,
                    "system_score": r.system_score,
                    "evidence_confidence": r.evidence_confidence,
                    "risk_model_version": r.risk_model_version,
                    "assigned_to_user_id": r.assigned_to_user_id,
                    "source_finding_ids": list(r.source_finding_ids or []),
                    "source_document_ids": list(r.source_document_ids or []),
                    "source_references": list(r.source_references or []),
                }
                for r in risks
            ],
        }
        return json.dumps(payload, indent=2).encode("utf-8"), EXPORT_MEDIA_TYPES["json"], filename

    if fmt == "xlsx":
        wb = Workbook()
        ws_summary = wb.active
        ws_summary.title = "Executive Summary"
        summary_rows = [
            ["Field", "Value"],
            ["Project ID", summary.project_id],
            ["Project Name", summary.project_name],
            ["Generated At (UTC)", summary.generated_at.isoformat()],
            ["Risk Model Version", summary.risk_model_version],
            ["Disclaimer", summary.disclaimer],
            ["Documents Assessed", summary.documents_assessed],
            ["Total Validation Findings", summary.total_validation_findings],
            ["Low-Confidence Findings", summary.low_confidence_finding_count],
            ["Total Risks", summary.total_risks],
            ["High/Critical Unresolved Risks", summary.high_priority_unresolved_count],
            ["Unassigned Open Reviews", summary.unassigned_reviews],
            ["Correlation Groups", summary.correlation_group_count],
        ]
        for row in summary_rows:
            ws_summary.append([sanitize_excel_cell(col) for col in row])

        ws_risks = wb.create_sheet("Risk Register")
        headers = [
            "Risk ID",
            "Title",
            "Category",
            "Status",
            "Effective Priority",
            "System Priority",
            "Human Override",
            "System Score",
            "Evidence Confidence",
            "Model Version",
            "Source Findings",
            "Source Documents",
        ]
        ws_risks.append([sanitize_excel_cell(h) for h in headers])
        for r in risks:
            row = [
                r.id,
                r.title,
                r.risk_category,
                r.status,
                r.effective_priority,
                r.system_priority,
                r.human_priority_override or "",
                r.system_score if r.system_score is not None else "UNASSESSED",
                r.evidence_confidence if r.evidence_confidence is not None else "UNKNOWN",
                r.risk_model_version,
                ", ".join(str(fid) for fid in (r.source_finding_ids or [])),
                ", ".join(str(did) for did in (r.source_document_ids or [])),
            ]
            ws_risks.append([sanitize_excel_cell(col) for col in row])

        buf = BytesIO()
        wb.save(buf)
        return buf.getvalue(), EXPORT_MEDIA_TYPES["xlsx"], filename

    # fmt == "pdf"
    buf = BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4, title=f"{project.name} - Risk Register")
    styles = getSampleStyleSheet()
    elements = [
        Paragraph(f"Executive Risk Intelligence Report: {project.name}", styles["Title"]),
        Spacer(1, 8),
        Paragraph(f"Model Version: {summary.risk_model_version}", styles["Normal"]),
        Paragraph(f"Disclaimer: {summary.disclaimer}", styles["Italic"]),
        Spacer(1, 10),
        Paragraph(
            (
                f"Documents Assessed: {summary.documents_assessed} | "
                f"Findings: {summary.total_validation_findings} | "
                f"Total Risks: {summary.total_risks} | "
                f"Unresolved High/Critical: {summary.high_priority_unresolved_count}"
            ),
            styles["Normal"],
        ),
        Spacer(1, 12),
    ]

    table_data = [["Title", "Priority", "Score", "Status", "Category"]]
    for r in risks[:50]:
        table_data.append([
            (r.title or "")[:55],
            r.effective_priority,
            f"{r.system_score:.1f}" if r.system_score is not None else "UNASSESSED",
            r.status,
            r.risk_category,
        ])
    if len(table_data) == 1:
        table_data.append(["No project risks recorded", "-", "-", "-", "-"])

    table = Table(table_data, repeatRows=1)
    table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1f2937")),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.whitesmoke),
                ("GRID", (0, 0), (-1, -1), 0.5, colors.grey),
                ("FONTSIZE", (0, 0), (-1, -1), 8),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ]
        )
    )
    elements.append(table)
    doc.build(elements)
    return buf.getvalue(), EXPORT_MEDIA_TYPES["pdf"], filename
