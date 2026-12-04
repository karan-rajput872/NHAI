"""Validation rule registry with source-verification gate, applicability checks, and error isolation."""

from app.models.extracted_entity import ExtractedEntityRecord
from app.validation.base import (
    ValidationContext,
    ValidationFindingCandidate,
    ValidationRule,
    build_evaluation_trace,
    build_source_snapshot,
)
from app.validation.confidence_policy import assess_finding_confidence


class RuleRegistry:
    """Ordered registry of Stage 4 deterministic validation and compliance rules."""

    def __init__(self, rules: list[ValidationRule] | None = None) -> None:
        self._rules: list[ValidationRule] = list(rules or [])

    def register(self, rule: ValidationRule) -> None:
        self._rules.append(rule)

    @property
    def rules(self) -> list[ValidationRule]:
        return list(self._rules)

    def _attach_trace(
        self,
        rule: ValidationRule,
        finding: ValidationFindingCandidate,
        context: ValidationContext,
        *,
        source_verification_status: str = "NOT_APPLICABLE",
        evaluation_reason: str | None = None,
        applicability_status: str = "APPLICABLE",
        applicability_reason: str | None = None,
        source_snapshot: dict | None = None,
    ) -> ValidationFindingCandidate:
        attrs = dict(finding.attributes or {})
        contributing_docs = sorted(
            {
                r.get("document_id")
                for r in (finding.source_references or [])
                if r.get("document_id")
            }
        )
        if len(contributing_docs) > 1:
            scope = "cross_document"
        elif len(context.compared_document_ids) > 1:
            scope = "project_wide"
        else:
            scope = "single_document"

        attrs.setdefault("validation_scope", scope)
        attrs.setdefault("primary_document_id", context.primary_document_id)
        attrs.setdefault("compared_document_ids", list(context.compared_document_ids))
        attrs.setdefault("contributing_document_ids", contributing_docs)

        if "evaluation_trace" not in attrs:
            attrs["evaluation_trace"] = build_evaluation_trace(
                rule=rule,
                finding=finding,
                context=context,
                source_verification_status=source_verification_status,
                evaluation_reason=evaluation_reason,
                applicability_status=applicability_status,
                applicability_reason=applicability_reason,
                source_snapshot=source_snapshot,
            )
        finding.attributes = attrs
        return finding

    def run_all(
        self,
        entities: list[ExtractedEntityRecord],
        context: ValidationContext,
    ) -> list[ValidationFindingCandidate]:
        """Execute every active rule with applicability & source-verification gates."""
        findings: list[ValidationFindingCandidate] = []
        for rule in self._rules:
            if not getattr(rule, "is_active", True):
                continue

            # Applicability gate
            app_types = getattr(rule, "applicable_document_types", ())
            if app_types and context.document_type and context.document_type not in app_types:
                f = ValidationFindingCandidate(
                    rule_id=rule.rule_id,
                    rule_name=rule.rule_name,
                    validation_category=rule.category,
                    validation_status="NOT_EVALUATED",
                    summary=f"{rule.rule_name}: not applicable to document type '{context.document_type}'.",
                    explanation=f"Rule applies only to document types: {', '.join(app_types)}.",
                    tolerance=rule.tolerance,
                    rule_version=rule.rule_version,
                    attributes={"evaluation_reason": "NOT_APPLICABLE"},
                )
                findings.append(
                    self._attach_trace(
                        rule,
                        f,
                        context,
                        applicability_status="NOT_APPLICABLE",
                        applicability_reason=f"Document type '{context.document_type}' excluded.",
                        evaluation_reason="NOT_APPLICABLE",
                    )
                )
                continue

            # Mandatory source-verification gate for standards-compliance rules
            req_sources = getattr(rule, "required_source_ids", ())
            if getattr(rule, "rule_kind", "CONSISTENCY") == "STANDARDS_COMPLIANCE" or req_sources:
                blocked_reason = None
                blocked_status = "SOURCE_UNVERIFIED"
                snap = None
                if not req_sources:
                    blocked_reason = "Standards-compliance rule has no registered source IDs."
                else:
                    for sid in req_sources:
                        src = context.registered_sources.get(sid)
                        if src is None:
                            blocked_reason = f"Required standard source '{sid}' is not registered."
                            blocked_status = "SOURCE_UNVERIFIED"
                            break
                        snap = build_source_snapshot(src)
                        if src.verification_status != "VERIFIED":
                            blocked_status = src.verification_status
                            blocked_reason = (
                                f"Required source '{src.source_code}' has status '{src.verification_status}' "
                                "and cannot authorize PASS/FAIL."
                            )
                            break

                if blocked_reason is not None:
                    f = ValidationFindingCandidate(
                        rule_id=rule.rule_id,
                        rule_name=rule.rule_name,
                        validation_category=rule.category,
                        validation_status="NOT_EVALUATED",
                        summary=f"{rule.rule_name}: blocked by unverified or missing source.",
                        explanation=blocked_reason,
                        tolerance=rule.tolerance,
                        rule_version=rule.rule_version,
                        attributes={
                            "evaluation_reason": "SOURCE_UNVERIFIED",
                            "source_verification_status": blocked_status,
                            "source_snapshot": snap,
                        },
                    )
                    findings.append(
                        self._attach_trace(
                            rule,
                            f,
                            context,
                            source_verification_status=blocked_status,
                            evaluation_reason="SOURCE_UNVERIFIED",
                            source_snapshot=snap,
                        )
                    )
                    continue

            try:
                entities_by_id = {e.id: e for e in entities}
                rule_findings = rule.evaluate(entities, context)
                for rf in rule_findings:
                    assessment = assess_finding_confidence(
                        rf.source_entity_ids,
                        entities_by_id,
                        rule_kind=getattr(rule, "rule_kind", "CONSISTENCY"),
                        validation_status=rf.validation_status,
                        min_confidence=context.min_entity_confidence,
                    )
                    attrs = dict(rf.attributes or {})
                    if assessment.min_confidence is not None or assessment.has_uncertain_inputs:
                        attrs["confidence_assessment"] = assessment.to_dict()
                    if assessment.downgrade_fail_to_review:
                        rf.validation_status = "REVIEW_REQUIRED"
                        attrs["evaluation_reason"] = "LOW_CONFIDENCE_OR_UNCERTAIN_EXTRACTION"
                        rf.explanation = f"{rf.explanation} [{assessment.reason}]"
                    rf.attributes = attrs or rf.attributes
                    findings.append(self._attach_trace(rule, rf, context))
            except Exception as exc:
                err_f = ValidationFindingCandidate(
                    rule_id=rule.rule_id,
                    rule_name=rule.rule_name,
                    validation_category=rule.category,
                    validation_status="ERROR",
                    summary=f"{rule.rule_name} encountered an execution error.",
                    explanation=f"Rule execution failed safely: {type(exc).__name__}",
                    tolerance=rule.tolerance,
                    source_entity_ids=[],
                    source_references=[],
                    rule_version=rule.rule_version,
                    attributes={"evaluation_reason": "EXECUTION_ERROR"},
                )
                findings.append(
                    self._attach_trace(
                        rule,
                        err_f,
                        context,
                        evaluation_reason="EXECUTION_ERROR",
                    )
                )
        return findings
