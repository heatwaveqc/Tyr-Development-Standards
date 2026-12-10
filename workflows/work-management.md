# Work management
Maintain one GitHub ledger of approved actionable slices (target, acceptance, owner, dependencies, PR, state, next action), unresolved owner decisions and runtime acceptance/evidence. Update at material transitions; distinguish design, research, technical and QA blockers. Search existing work before claiming it. Live chats favor design when selecting work; scheduled work favors approved unclaimed current-sprint slices. Execute explicit authorized tasks; before claiming no work, reconcile live issues/branches/implementation. Use existing ownership and queues.

## Mandatory GitHub status vocabulary

Use these exact searchable labels on issues and pull requests. They express evidenced work state, not priority, approval authority, branch mergeability, or release status. Preserve unrelated type, priority and subsystem labels. Each independently actionable slice has one current status; transitions replace its old status, not accumulate historical labels.

| Label | Meaning / entry gate | Applies to |
| --- | --- | --- |
| `status: needs-triage` | Scope, ownership, or next action has not yet been sufficiently evaluated. | Issue / PR |
| `status: needs-decision` | A specific unresolved owner design/scope/balance choice prevents the next action; record question, options/constraints, affected slice and decision owner. | Issue / PR |
| `status: needs-research` | A specific technical investigation or missing evidence is needed before proceeding; record deliverable and owner. | Issue / PR |
| `status: ready-to-code` | Requirements approved, bounded acceptance criteria and dependencies understood, implementation can begin; not currently claimed. | Issue / PR |
| `status: coding` | A named writer has claimed the slice and is implementing it on its identified workstream. | Issue / PR |
| `status: blocked` | A concrete engineering/external dependency prevents the next action; record dependency, owner, unblock condition, and next review. | Issue / PR |
| `status: needs-review` | Implementation or other scoped deliverable is present; verification/review required for source readiness remains outstanding. | Issue / PR |
| `status: ready-for-integration` | Independently coherent owner-approved source scope verified at exact current head, target/dependency order and handoff recorded; eligible for designated writer integration review. For ordinary activated exact-current execution, applicable quick checks may be explicitly pending at queue submission and preauthorization; successful exact checks remain mandatory before merge. Otherwise applicable quick checks must be satisfied before marking ready. Known substantive failures return to the accountable writer. | Issue / PR |
| `status: awaiting-build` | Source integrated into the required target baseline, pending an available appropriately authorized build or equivalent runtime-test prerequisite. | Issue |
| `status: ready-for-qa` | Required exact candidate and setup available, acceptance case executable under applicable QA authorization. | Issue |
| `status: complete` | All acceptance criteria for this scope satisfied with evidence; close completed issue. | Issue |
| `status: deferred` | Intentionally postponed within owner-approved scope/priorities; record reason and revisit condition. | Issue / PR |

Adopt exact labels and reconcile open work from evidence. If administration is unavailable, use the exact textual status temporarily and report the provisioning blocker; preserve unrelated labels.

## Deferred work and automatic reactivation

Record deferred slice status, reason, reactivation date (ISO date or none), verifiable condition (including manual owner approval or none), and intended status. Keep release target separate. If both triggers exist, both must hold; date begins in project timezone. Never invent triggers or approvals.

During normal backlog reconciliation, verify current item, owner instruction, trigger evidence, dependencies, supersession and source/check state. Reactivate only open nonsuperseded work with satisfied triggers, using the actual evidenced entry status; record prior/new state, evidence, next owner/action and reconcile parent/PR projections. Otherwise retain deferral with blocker and next review. Idempotent reactivation is eligibility for prioritization, not coding, integration, build, release or destructive authority.

## Completeness and mixed-status issues

- Issues represent goal acceptance; PRs represent independently reviewable source/documentation slices. Use draft for unfinished proposals/code, non-draft for review-ready scope; native badges do not establish readiness.
- Single-slice issues and PRs have one current status. Mixed issues list stable slice ID, acceptance, status, owner, dependency, linked PR/child, evidence and next action. Project distinct unfinished statuses onto parent labels, removing only when no corresponding slice remains; complete only on all acceptance. Split only for actual independent ownership/acceptance.
- Count objective slice states, not percentages or duplicate linked PRs. Distinguish source, integration, build and runtime acceptance. Research-only work needs no artificial build/QA state. Mark persistent administrative trackers and exclude them from feature counts.

## Independent research, documentation and QA evidence deliverables

Research, design documentation (approved decisions or clearly identified proposals) and QA evidence may integrate independently of downstream implementation or runtime QA. Verify scoped questions, sources/snapshot, limitations, exact head, target/dependencies and applicable checks; self-review and direct ready-for-integration handoff are permitted within local authority. Use actual remaining status if unfinished. Merge evidence is not approval of proposals, runtime acceptance or release. Close accepted finite evidence-only issues; keep broader acceptance open.

## Mandatory transitions and handoff

1. Triage existing work, acceptance, owner and dependencies; unknown state is needs-triage.
2. Record decisions/evidence; promote approved unblocked slices to ready-to-code; claim named writer/workstream and mark coding. Transfer explicitly.
3. Review exact source, then record ready-for-integration handoff under [CI](continuous-integration.md), including actual check state, dependency order and locally delegated admission/grant. Reassess changed head/evidence; pending CI is permitted only under applicable delegation. Known failures return to writer.
4. After verified integration, reconcile PR and issue/successor; close superseded donors only after preservation and dependency reconciliation. Runtime QA belongs in the issue, not an open integrated PR.
5. Runtime-dependent work moves to awaiting-build then ready-for-qa when exact authorized candidate/setup exists. Record results and remaining cases; regress failed QA to actual actionable state. Complete only against original target and actual acceptance; accepted pilots graduate, temporary restrictions have exit conditions.
6. At decisions, checkpoints, review, integration, QA, transfers or closure, reconcile label projections and canonical current ledger; preserve final disposition.

## Queue reconciliation and reporting

The ledger is evidence; labels are routing. Reconcile both against live PR/branch/check state. Report actionable decision, research, available coding, integration and QA queues separately from active, review, blocked, deferred, awaiting-build and triage; deduplicate slices, distinguish subsystem/final integration and report opened/merged/closed-unmerged/net PR counts and cleanup debt. Initial adoption reconciles actual open work; report missing labels, stale claims and concrete blockers with owner/next review. No status confers authority.
