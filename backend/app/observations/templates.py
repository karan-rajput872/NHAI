"""Rule-specific suggested corrective action and technical basis templates."""

CORRECTIVE_ACTIONS: dict[str, str] = {
    "VAL-CH-001": "Review the project alignment and section chainage tables. Confirm the correct start and end chainage bounds and reconcile any reversed or conflicting ranges.",
    "VAL-CH-002": "Review the relevant structure schedule and project report. Confirm the correct chainage against the approved alignment documentation and reconcile the discrepancy.",
    "VAL-GEO-001": "Review the road cross-section and geometry chapters across the DPR volumes. Confirm the approved dimension and unit before updating inconsistent sections.",
    "VAL-PAV-001": "Review the pavement design section and technical schedule. Confirm the approved pavement layer thickness and update inconsistent documentation.",
    "VAL-STR-001": "Review the bridge/culvert GAD and structure schedule. Confirm the approved span, width, length, and opening counts and reconcile discrepancies.",
    "VAL-BOQ-001": "Review the BOQ schedule for missing item numbers, units, quantities, or duplicate item references and confirm the intended measurement basis.",
    "VAL-BOQ-002": "Recheck the recorded quantity, rate, unit and amount. Confirm rounding and applicable calculation basis before revising the estimate.",
    "VAL-COST-001": "Reconcile the component totals against the reported grand total and verify the estimate's included cost components.",
    "VAL-REQ-001": "Review the cited standard clause requirement against the extracted DPR parameter and obtain design justification or revise the design submission.",
}

FALLBACK_ACTION = (
    "Obtain the missing supporting document or confirm the information with the responsible engineering team."
)


def get_suggested_action(rule_id: str, validation_status: str) -> str:
    """Return a deterministic corrective action prompt without claiming it has been executed."""
    if validation_status == "REVIEW_REQUIRED" and rule_id not in CORRECTIVE_ACTIONS:
        return FALLBACK_ACTION
    return CORRECTIVE_ACTIONS.get(rule_id, FALLBACK_ACTION)
