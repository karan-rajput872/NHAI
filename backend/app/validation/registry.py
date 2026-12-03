"""Validation rule registry with safe per-rule error isolation."""

from app.models.extracted_entity import ExtractedEntityRecord
from app.validation.base import ValidationContext, ValidationFindingCandidate, ValidationRule


class RuleRegistry:
    """Ordered registry of Stage 4 deterministic validation rules."""

    def __init__(self, rules: list[ValidationRule] | None = None) -> None:
        self._rules: list[ValidationRule] = list(rules or [])

    def register(self, rule: ValidationRule) -> None:
        self._rules.append(rule)

    @property
    def rules(self) -> list[ValidationRule]:
        return list(self._rules)

    def run_all(
        self,
        entities: list[ExtractedEntityRecord],
        context: ValidationContext,
    ) -> list[ValidationFindingCandidate]:
        """Execute every registered rule, isolating unexpected rule exceptions as ERROR."""
        findings: list[ValidationFindingCandidate] = []
        for rule in self._rules:
            try:
                rule_findings = rule.evaluate(entities, context)
                findings.extend(rule_findings)
            except Exception as exc:
                findings.append(
                    ValidationFindingCandidate(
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
                    )
                )
        return findings
