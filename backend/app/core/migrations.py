"""Schema-verified Alembic baseline inspection and adoption safeguards."""

from __future__ import annotations

import argparse
from dataclasses import dataclass, field
from pathlib import Path

from alembic import command
from alembic.config import Config
from sqlalchemy import Engine, inspect, text

from app.core.config import BACKEND_ROOT, get_settings, normalize_database_url
from app.core.database import create_db_engine

CORE_TABLES_0001: dict[str, set[str]] = {
    "documents": {
        "id",
        "original_filename",
        "storage_filename",
        "document_type",
        "file_size_bytes",
        "mime_type",
        "page_count",
        "total_characters",
        "table_count",
        "warning_count",
        "status",
        "extraction_method",
        "extraction_summary",
        "error_message",
        "uploaded_at",
        "processed_at",
        "created_at",
        "updated_at",
    },
    "document_pages": {
        "id",
        "document_id",
        "page_number",
        "extracted_text",
        "char_count",
        "is_empty_text",
        "needs_ocr",
        "extraction_status",
        "extraction_method",
        "extracted_at",
        "error_message",
    },
    "document_tables": {
        "id",
        "document_id",
        "page_number",
        "table_index",
        "row_count",
        "column_count",
        "table_data",
        "extraction_status",
        "extraction_method",
        "extracted_at",
        "error_message",
    },
    "extracted_entities": {
        "id",
        "document_id",
        "entity_type",
        "entity_subtype",
        "field_name",
        "raw_value",
        "normalized_value",
        "normalized_unit",
        "attributes",
        "page_number",
        "source_table_id",
        "source_row_index",
        "source_text",
        "extraction_method",
        "confidence",
        "extraction_status",
        "created_at",
        "updated_at",
    },
    "validation_results": {
        "id",
        "document_id",
        "rule_id",
        "rule_name",
        "validation_category",
        "validation_status",
        "summary",
        "explanation",
        "expected_value",
        "observed_value",
        "difference",
        "tolerance",
        "source_entity_ids",
        "source_references",
        "rule_version",
        "evaluated_at",
        "attributes",
    },
    "review_observations": {
        "id",
        "document_id",
        "validation_result_id",
        "observation_code",
        "title",
        "description",
        "observation_category",
        "severity",
        "observation_status",
        "suggested_action",
        "technical_basis",
        "confidence",
        "rule_id",
        "rule_version",
        "created_at",
        "updated_at",
        "reviewed_at",
        "reviewer_comment",
        "resolution_note",
        "attributes",
    },
    "observation_evidences": {
        "id",
        "observation_id",
        "validation_result_id",
        "source_entity_id",
        "document_id",
        "document_name",
        "page_number",
        "source_table_id",
        "source_row_index",
        "evidence_type",
        "field_name",
        "raw_value",
        "normalized_value",
        "normalized_unit",
        "source_text",
        "extraction_method",
        "extraction_confidence",
        "evidence_role",
    },
}

PROJECTS_COLUMNS: set[str] = {
    "id",
    "name",
    "description",
    "location",
    "highway_number",
    "project_metadata",
    "created_at",
    "updated_at",
}

STANDARDS_COLUMNS: set[str] = {
    "id",
    "source_code",
    "authority",
    "document_title",
    "document_code",
    "edition",
    "revision",
    "publication_year",
    "clause_reference",
    "page_reference",
    "requirement_summary",
    "source_uri",
    "source_sha256",
    "verification_status",
    "applicability_conditions",
    "effective_from",
    "effective_until",
    "verified_by",
    "verified_at",
    "verification_notes",
    "created_at",
    "updated_at",
}

KNOWN_APP_TABLES = set(CORE_TABLES_0001.keys()) | {
    "projects",
    "standards_sources",
    "users",
    "project_memberships",
    "storage_cleanup_audits",
    "storage_quarantine_items",
    "finding_reviews",
    "finding_review_actions",
    "project_risks",
    "risk_assessments",
    "risk_actions",
    "risk_correlation_groups",
    "risk_trend_events",
    "risk_explanations",
    "refresh_sessions",
    "external_identities",
    "auth_action_tokens",
}
HEAD_REVISION = "0010_phase_n_full_authentication"

FINDING_REVIEWS_COLUMNS: set[str] = {
    "id",
    "project_id",
    "primary_document_id",
    "validation_result_id",
    "finding_fingerprint",
    "rule_id",
    "rule_version",
    "validation_category",
    "status",
    "latest_decision",
    "assigned_to_user_id",
    "created_by_user_id",
    "version",
    "target_due_date",
    "finding_snapshot",
    "created_at",
    "updated_at",
    "resolved_at",
}

FINDING_REVIEW_ACTIONS_COLUMNS: set[str] = {
    "id",
    "review_id",
    "actor_user_id",
    "action_type",
    "previous_status",
    "new_status",
    "decision",
    "justification",
    "previous_assignee_id",
    "new_assignee_id",
    "evidence_references",
    "created_at",
}

STORAGE_AUDIT_COLUMNS: set[str] = {
    "id",
    "operation_id",
    "actor_user_id",
    "action",
    "target_identifier",
    "original_filename",
    "quarantine_filename",
    "file_size_bytes",
    "status",
    "reason",
    "error_code",
    "created_at",
    "completed_at",
    "audit_metadata",
}

STORAGE_QUARANTINE_COLUMNS: set[str] = {
    "id",
    "operation_id",
    "original_filename",
    "original_relative_location",
    "quarantine_filename",
    "file_size_bytes",
    "original_mtime",
    "quarantined_at",
    "reason",
    "related_document_id",
    "state",
    "restored_at",
    "purged_at",
    "actor_user_id",
}

USERS_COLUMNS: set[str] = {
    "id",
    "email",
    "hashed_password",
    "full_name",
    "role",
    "is_active",
    "created_at",
    "updated_at",
    "last_login_at",
}

PROJECT_MEMBERSHIPS_COLUMNS: set[str] = {
    "id",
    "project_id",
    "user_id",
    "membership_role",
    "created_at",
}


@dataclass
class BaselineVerificationReport:
    """Result of inspecting an existing database before Alembic baseline stamping."""

    status: str  # "empty" | "matched" | "already_stamped" | "incompatible"
    matched_revision: str | None = None
    current_alembic_revision: str | None = None
    missing_tables: list[str] = field(default_factory=list)
    missing_columns: dict[str, list[str]] = field(default_factory=dict)
    stamped: bool = False
    message: str = ""


def _build_revision_specs() -> list[tuple[str, dict[str, set[str]]]]:
    """Return known historical schema states ordered from newest to oldest."""
    spec_0001 = {t: set(cols) for t, cols in CORE_TABLES_0001.items()}

    spec_0002 = {t: set(cols) for t, cols in spec_0001.items()}
    spec_0002["projects"] = set(PROJECTS_COLUMNS)
    spec_0002["documents"].add("project_id")

    spec_0003 = {t: set(cols) for t, cols in spec_0002.items()}
    spec_0003["standards_sources"] = set(STANDARDS_COLUMNS)
    spec_0003["validation_results"].add("project_id")

    spec_0004 = {t: set(cols) for t, cols in spec_0003.items()}
    spec_0004["document_pages"].add("layout_metadata")

    spec_0005 = {t: set(cols) for t, cols in spec_0004.items()}
    spec_0005["users"] = set(USERS_COLUMNS)
    spec_0005["project_memberships"] = set(PROJECT_MEMBERSHIPS_COLUMNS)
    spec_0005["projects"].add("owner_user_id")
    spec_0005["documents"].add("owner_user_id")

    spec_0006 = {t: set(cols) for t, cols in spec_0005.items()}
    spec_0006["storage_cleanup_audits"] = set(STORAGE_AUDIT_COLUMNS)
    spec_0006["storage_quarantine_items"] = set(STORAGE_QUARANTINE_COLUMNS)

    spec_0007 = {t: set(cols) for t, cols in spec_0006.items()}
    spec_0007["finding_reviews"] = set(FINDING_REVIEWS_COLUMNS)
    spec_0007["finding_review_actions"] = set(FINDING_REVIEW_ACTIONS_COLUMNS)

    spec_0009 = {t: set(cols) for t, cols in spec_0007.items()}
    spec_0009["project_risks"] = {
        "id", "project_id", "finding_review_id", "validation_result_id", "primary_document_id",
        "risk_fingerprint", "title", "description", "risk_category", "status", "system_score",
        "system_priority", "human_priority_override", "effective_priority", "risk_model_version",
        "evidence_confidence", "assigned_to_user_id", "created_by_user_id", "target_due_date",
        "mitigation_notes", "version", "source_finding_ids", "source_document_ids",
        "source_references", "first_detected_at", "last_detected_at", "last_assessed_at",
        "resolved_at", "closed_at",
    }
    spec_0009["risk_assessments"] = {
        "id", "risk_id", "project_id", "risk_model_version", "risk_score", "risk_level",
        "severity_score", "impact_score", "recurrence_count", "confidence_score", "scope_count",
        "review_state_at_assessment", "human_override_at_assessment", "calculation_explanation",
        "source_finding_ids", "source_document_ids", "assessed_at",
    }
    spec_0009["risk_actions"] = {
        "id", "risk_id", "actor_user_id", "action_type", "previous_status", "new_status",
        "previous_priority", "new_priority", "previous_assignee_id", "new_assignee_id",
        "justification", "created_at",
    }
    spec_0009["risk_correlation_groups"] = {
        "id", "project_id", "correlation_key", "match_classification", "algorithm_version",
        "confidence", "matching_dimensions", "matching_rationale", "related_risk_ids",
        "related_finding_ids", "source_document_ids", "first_observed_at", "last_observed_at",
    }
    spec_0009["risk_trend_events"] = {
        "id", "project_id", "risk_id", "event_type", "risk_model_version", "previous_level",
        "new_level", "previous_score", "new_score", "details", "recorded_at",
    }
    spec_0009["risk_explanations"] = {
        "id", "risk_id", "project_id", "provider", "is_ai_generated", "approval_status",
        "explanation_text", "structured_context", "created_by_user_id", "approved_by_user_id",
        "approval_note", "created_at", "reviewed_at",
    }

    spec_0010 = {t: set(cols) for t, cols in spec_0009.items()}
    spec_0010["users"] = set(spec_0009["users"]) | {
        "has_password",
        "auth_provider",
        "email_verified",
        "is_guest",
    }
    spec_0010["refresh_sessions"] = {
        "id", "user_id", "token_hash", "token_family_id", "remember_me",
        "user_agent", "created_at", "expires_at", "last_used_at",
        "revoked_at", "replaced_by_session_id",
    }
    spec_0010["external_identities"] = {
        "id", "user_id", "provider", "provider_subject", "email", "created_at",
    }
    spec_0010["auth_action_tokens"] = {
        "id", "user_id", "token_type", "token_hash", "expires_at", "used_at", "created_at",
    }

    return [
        ("0010_phase_n_full_authentication", spec_0010),
        ("0009_phase_j_engineering_intelligence", spec_0009),
        ("0008_phase_i_residual_hardening", spec_0007),
        ("0007_phase_i_review_workflow", spec_0007),
        ("0006_phase_g_storage_audit", spec_0006),
        ("0005_phase_f_authentication_rbac", spec_0005),
        ("0004_phase_d_layout_metadata", spec_0004),
        ("0003_phase_c_standards_and_validation_project", spec_0003),
        ("0002_phase_b_projects", spec_0002),
        ("0001_stage1_5_core_schema", spec_0001),
    ]


def _check_spec(
    existing_tables: set[str],
    columns_by_table: dict[str, set[str]],
    spec: dict[str, set[str]],
) -> tuple[list[str], dict[str, list[str]]]:
    missing_tables = sorted(t for t in spec if t not in existing_tables)
    missing_columns: dict[str, list[str]] = {}
    for table, required_cols in spec.items():
        if table not in existing_tables:
            continue
        present = columns_by_table.get(table, set())
        missing = sorted(required_cols - present)
        if missing:
            missing_columns[table] = missing
    return missing_tables, missing_columns


def inspect_database_schema_revision(target_engine: Engine) -> BaselineVerificationReport:
    """Inspect a database and independently verify its schema against known Alembic revisions."""
    inspector = inspect(target_engine)
    existing_tables = set(inspector.get_table_names())
    app_tables_present = existing_tables & KNOWN_APP_TABLES
    columns_by_table = {
        tbl: {col["name"] for col in inspector.get_columns(tbl)}
        for tbl in app_tables_present
    }
    specs = _build_revision_specs()
    spec_map = dict(specs)

    if "alembic_version" in existing_tables:
        with target_engine.connect() as conn:
            row = conn.execute(text("SELECT version_num FROM alembic_version LIMIT 1")).fetchone()
            current_rev = str(row[0]) if row else None
        if current_rev:
            rev_spec = spec_map.get(current_rev)
            if rev_spec is None:
                return BaselineVerificationReport(
                    status="incompatible",
                    current_alembic_revision=current_rev,
                    message=f"Database is stamped at unknown revision '{current_rev}'.",
                )
            rev_missing_tables, rev_missing_cols = _check_spec(existing_tables, columns_by_table, rev_spec)
            if rev_missing_tables or rev_missing_cols:
                return BaselineVerificationReport(
                    status="incompatible",
                    current_alembic_revision=current_rev,
                    missing_tables=rev_missing_tables,
                    missing_columns=rev_missing_cols,
                    message=(
                        f"Database is stamped at '{current_rev}', but is missing expected schema elements."
                    ),
                )
            return BaselineVerificationReport(
                status="already_stamped",
                matched_revision=current_rev,
                current_alembic_revision=current_rev,
                message=f"Database is tracked by Alembic at revision '{current_rev}' and schema verified.",
            )

    if not app_tables_present:
        return BaselineVerificationReport(
            status="empty",
            message="Database has no application tables. Run 'alembic upgrade head' directly instead of stamping.",
        )
    # Match the most specific (newest) known schema where all required tables/columns exist.
    # Also ensure we do not stamp an older revision if newer tables/columns exist partially.
    for idx, (rev_id, spec) in enumerate(specs):
        missing_tables, missing_columns = _check_spec(existing_tables, columns_by_table, spec)
        if not missing_tables and not missing_columns:
            # Verify no partial newer-revision columns/tables exist beyond this revision
            if idx > 0:
                newer_rev, newer_spec = specs[idx - 1]
                extra_tables = set(newer_spec.keys()) - set(spec.keys())
                partial_newer_tables = extra_tables & existing_tables
                partial_newer_cols: list[str] = []
                for tbl in set(spec.keys()) & set(newer_spec.keys()):
                    diff_cols = newer_spec[tbl] - spec[tbl]
                    present_diff = diff_cols & columns_by_table.get(tbl, set())
                    for c in sorted(present_diff):
                        partial_newer_cols.append(f"{tbl}.{c}")
                if partial_newer_tables or partial_newer_cols:
                    return BaselineVerificationReport(
                        status="incompatible",
                        missing_tables=sorted(extra_tables - existing_tables),
                        missing_columns={},
                        message=(
                            f"Ambiguous schema: matches '{rev_id}' base, but has partial elements of "
                            f"'{newer_rev}' ({sorted(partial_newer_tables) + partial_newer_cols}). Refusing stamp."
                        ),
                    )
            return BaselineVerificationReport(
                status="matched",
                matched_revision=rev_id,
                message=f"Verified schema matches Alembic revision '{rev_id}'.",
            )

    # Report gaps against the head schema so operators know exactly what is missing.
    head_missing_tables, head_missing_cols = _check_spec(existing_tables, columns_by_table, specs[0][1])
    return BaselineVerificationReport(
        status="incompatible",
        missing_tables=head_missing_tables,
        missing_columns=head_missing_cols,
        message=(
            "Database schema does not match any supported baseline revision. "
            "Refusing automatic stamp to prevent schema corruption."
        ),
    )


def check_runtime_schema_compatibility(target_engine: Engine) -> dict:
    """Read-only check verifying that all HEAD_REVISION tables and columns exist."""
    inspector = inspect(target_engine)
    existing_tables = set(inspector.get_table_names())
    app_tables_present = existing_tables & KNOWN_APP_TABLES
    columns_by_table = {
        tbl: {col["name"] for col in inspector.get_columns(tbl)}
        for tbl in app_tables_present
    }
    specs = dict(_build_revision_specs())
    head_spec = specs[HEAD_REVISION]
    missing_tables, missing_columns = _check_spec(existing_tables, columns_by_table, head_spec)

    current_rev: str | None = None
    if "alembic_version" in existing_tables:
        with target_engine.connect() as conn:
            row = conn.execute(text("SELECT version_num FROM alembic_version LIMIT 1")).fetchone()
            current_rev = str(row[0]) if row else None

    schema_compatible = not missing_tables and not missing_columns
    migration_current = current_rev == HEAD_REVISION and schema_compatible
    return {
        "schema_compatible": schema_compatible,
        "migration_current": migration_current,
        "current_revision": current_rev,
        "expected_head_revision": HEAD_REVISION,
        "missing_tables": missing_tables,
        "missing_columns": missing_columns,
    }


def verify_and_stamp_baseline(
    database_url: str,
    *,
    stamp: bool = False,
    alembic_ini_path: Path | None = None,
) -> BaselineVerificationReport:
    """Verify an existing database schema and optionally stamp it at the matching Alembic revision."""
    normalized_url = normalize_database_url(database_url, ensure_sqlite_parent=False)
    target_engine = create_db_engine(normalized_url)
    try:
        report = inspect_database_schema_revision(target_engine)
    finally:
        target_engine.dispose()

    if stamp and report.status == "matched" and report.matched_revision:
        ini_path = alembic_ini_path or (BACKEND_ROOT / "alembic.ini")
        cfg = Config(str(ini_path))
        cfg.set_main_option("script_location", str(BACKEND_ROOT / "alembic"))
        cfg.set_main_option("sqlalchemy.url", normalized_url)
        command.stamp(cfg, report.matched_revision)
        report.stamped = True
        report.current_alembic_revision = report.matched_revision
        report.message = (
            f"Stamped database at verified revision '{report.matched_revision}'. "
            "Run 'alembic upgrade head' if a newer revision exists."
        )

    return report


def _main() -> int:
    parser = argparse.ArgumentParser(description="Inspect and safely stamp an existing DPR Intelligence database.")
    parser.add_argument("--stamp", action="store_true", help="Stamp the database if schema verification succeeds.")
    parser.add_argument("--database-url", default=None, help="Optional database URL override.")
    args = parser.parse_args()

    url = args.database_url or get_settings().resolved_database_url
    report = verify_and_stamp_baseline(url, stamp=args.stamp)
    print(f"status={report.status} matched_revision={report.matched_revision} stamped={report.stamped}")
    print(report.message)
    if report.missing_tables:
        print(f"missing_tables={report.missing_tables}")
    if report.missing_columns:
        print(f"missing_columns={report.missing_columns}")
    return 0 if report.status in {"matched", "already_stamped", "empty"} else 2


if __name__ == "__main__":
    raise SystemExit(_main())
