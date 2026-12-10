# Technical review

Review the exact diff independently of implementation assumptions, against original approved purpose, applicable product profile, existing architecture, compatibility, meaningful tests and material risks. Challenge literal compliance that defeats intent, as well as missing or unjustified guarantees; propose a better approach where warranted.

Actively seek simplification. Prefer removing unnecessary code, abstractions, restrictions and defensive mechanisms over repairing or extending them. Where existing architecture or native interfaces provide the required guarantees, rely on their established contracts. Evaluate whether simplification preserves actual requirements and avoids introducing vulnerabilities or material failure modes. Check whether tests encode unintended restrictions.

Identify concrete defects and proportionate remedies; do not manufacture findings, demand speculative safeguards or reward deletion for its own sake. A reviewer may conclude the implementation is already appropriate. Review depth follows consequence and scope.

Use fresh context for substantial or consequential changes where practical; a deliberate critical self-review is valid within delegated authority. Routine changes need only proportionate review. Record the actual review mode, exact scope, findings and disposition through the existing [CI handoff](../workflows/continuous-integration.md#risk-proportionate-review-and-single-account-operation-owner-decision-2026-12-03). Review is not authorization.
