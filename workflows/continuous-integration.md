# Continuous integration contract

Integration is a continuous engineering function, not a second implementation
team. The feature writer owns current-base reconciliation, source regressions,
and semantic conflicts in their work; the designated integration writer owns
ordering, critical technical review, candidate verification and the shared branch.
Keep one live PR per coherent independently reviewable slice. Keep dependency
stacks shallow; avoid speculative splitting. Synchronize before handoff, and
after relevant baseline changes. Use additive module registrations and stable
interfaces to reduce hot-file contention; do not create a second engine or
undertake speculative rewrites.

## Machine-readable handoff

A completed source handoff includes exactly one HTML comment in the PR body:

```
<!-- tyr-integration
{"schema":1,"head":"<40 lowercase hex SHA>","target":"dev/progression","writer":"progression workstream","depends_on":[123],"acceptance":"#456","scope":"bounded approved behavior"}
-->
```

Use the actual target, exact current head, distinct positive same-repository PR
numbers (empty array when none), accountable workstream, canonical acceptance
issue and concrete scope. Keep human notes for design evidence, changed paths,
checks, exceptions, runtime QA, and next action. The block is a source handoff,
not an approval, CI receipt, merge command or release authorization. Update it
when the head or target changes. Cross-repository dependencies belong in explicit linked issue/PR notes with artifact receipts per [upstream/downstream workflow](upstream-downstream.md); never put foreign PR numbers in the same-repository `depends_on` array. Non-draft plus the existing
`status: ready-for-integration` label is required for the new queue. Never infer
completion from stale comments; missing/invalid handoffs remain visible as
legacy/needs-handoff. No blanket conversion of legacy drafts.

## Candidate verification

A green feature head is not proof that its combination with the current target
works. Verify the prospective merge against exact current target and feature
SHAs, preserving both parents and actual candidate tree. Run the repository's
applicable lightweight checks on that candidate; store exact head/base/tree,
check results and run URL. Recheck freshness before integration. A change in
either parent invalidates the candidate evidence. Review semantic collisions
even if Git merges cleanly. CI failure returns to the accountable feature
writer (or integration writer for shared baseline/infrastructure failures).
An integration-ready label is not permission to bypass local checks or scope.
A combined subsystem head must pass before pack promotion.

## Repository-native queue

Use the shared queue inventory script from a trusted immutable revision;
consume the GitHub API in a single read-only run, paginate, inspect actual
open PRs, labels, handoffs, dependencies, changed paths, current base heads,
mergeability and live check state. Report collisions, stale handoffs, failed
checks, dependency waits, and candidates needing review; evidence gaps are
not green. Run automatically on relevant PR activity or a modest schedule
where available, with manual dispatch fallback. Inventory reports remain
advisory: no automatic label promotion, draft conversion, ref deletion or
merge authority arises from a report. Authorized execution is a separate
opt-in layer under the contract below. Preserve owner/design/authorization
and branch-protection rules. Do not require a chat reminder merely to refresh
inventory or communicate verified CI completion.

Generated metadata is not a semantic conflict. Regenerate deterministic
lock hashes from the reviewed candidate's intended indexed paths and bytes;
preserve source selections and pin decisions, reject divergent actual
versions/ownership, and verify the complete chain. Never infer new installed
files from all untracked content or silently resolve conflicting manifests.
Automation never grants permission for assembly, boot, packaging or release.

## Risk-proportionate review and single-account operation (owner decision 2026-12-03)

Tyr is an owner-operated development ecosystem with concurrent agents. Separate responsibilities and review from implementation, not necessarily GitHub accounts or chat sessions. Do not require an additional account, distinct author/reviewer IDs, or a native APPROVED review where local native protection does not require one. A separate agent or fresh context is preferable for substantial features, shared interfaces and complex integrations; routine mechanical/documentation changes may use a concise critical self-review. An authorized writer may perform a deliberate second review pass as though reviewing another writer's work for ordinary feature scope where locally delegated. For security, permissions, destructive operations and distribution changes retain explicit owner authority and heightened review; honor stricter local and native requirements. Never bypass protection or fabricate an identity or independent review.

Review the exact diff against approved scope, dependencies and compatibility, tests and omissions, failure paths, and unintended changes; record actual review mode (self/second pass/separate agent), accountable workstream, exact reviewed head/candidate, findings and disposition in the existing handoff/ledger. A review is not authorization. Only the owner or an expressly delegated integration writer may grant merge authority within the approved boundary, including when their authenticated account is also the author. A role label is not authenticated identity; with a shared account we cannot independently authenticate which chat performed review. Treat that as an explicit trust-model limitation, not an excuse to disable authorization or accept candidate-controlled grants.

## Authorized integration execution (owner decision 2026-12-03)

The designated integration writer may delegate mechanical execution of
critically reviewed, owner-approved source integration to a repository-local
executor under explicitly reviewed local opt-in. The executor is the writer's
controlled execution mechanism, not another decision maker or competing writer.
The integration writer retains semantic review, scope, dependency order,
compatibility and escalation responsibility. Do not require the owner or agent
to relay green CI or repeat a merge click after valid authorization.

- Keep durable, authenticated, revocable, expiring authorization separate
  from source handoff and CI evidence. Bind repository, allowed target,
  specific PR and exact reviewed feature head, accountable integration
  identity, scope/acceptance, dependencies and explicitly reviewed
  compatibility constraints. Authorization may precede CI completion.
  Use an approved trusted control-plane grant mechanism, authenticated to
  an owner or expressly delegated integration actor under reviewed local
  configuration, not candidate-controlled content. A single-account author
  may also be that authorized actor; distinct account IDs and native APPROVED
  reviews are optional mechanisms, not universal requirements. Review mode
  and delegated scope must be recorded, without claiming independently
  authenticated agents. Readiness labels, handoff/PR body, feature author
  instructions, a green job, dashboard, candidate publication or arbitrary
  issue text never authorize merging. Reject grants outside the approved
  channel, unauthorized actors, out-of-scope grants, ambiguous grants and
  replay; retain explicit prepare/test versus merge authority. Recheck
  revocation, expiry and policy before write.
- Use trusted default-branch controller/configuration, immutable reviewed
  tooling and least-privilege repository-scoped credentials. Candidate code
  and its CI run read-only without write credentials, privileged caches or
  secrets. Enforce actual native branch protections, required reviews and
  contexts without bypass. Native auto-merge/merge queue is acceptable only
  when it enforces this contract. The exact current candidate must pass all
  applicable checks under the reviewed policy; verify head/base, ordered
  parents, tree, workflow identity, run/attempt and live evidence.
- Serialize per target and reserve reviewed members. Verify live leases and
  ensure the protected merge operation enforces the reviewed/tested base
  and exact head atomically (or equivalent native strict protection).
  A pre-read plus head-only API or post-merge discovery is not sufficient.
  No direct protected-ref writes, force pushes, ruleset bypasses or merging
  with unknown enforcement. If safe enforcement is unavailable, report and
  retain read-only operation. Reconcile manual writers and uncertain results
  before retry; verify resulting tree, ancestry and PR disposition.
- Advance on verified CI completion with independent scheduled reconciliation
  for missed/suppressed events. Deduplicate exact authorization and snapshot;
  no blind retries, skipped-check substitution or repeated failing tests.
  Preserve objective ledger transitions, receipts, outstanding QA and
  responsible writer. Stop or escalate failed checks, semantic overlap,
  unknown scope, moved feature head, expired/revoked approval and stale
  or insufficient evidence. Unrelated authorized work may proceed safely.
- Begin with guarded single-PR execution. Extend only after verified pilot to
  durable ordered plans of reviewed exact heads and existing compatible 2–5
  member batches. A planned earlier merge may advance the base: invalidate
  old evidence, regenerate/test the new candidate and proceed only if it
  fits the reviewed compatibility envelope. Unexpected base/paths/overlap
  require renewed review. Never preapprove arbitrary future feature heads.
  Later bounded deterministic reconciliation may be separately reviewed and
  authorized; preserve memberships, pins, semantic source and provenance.
- No blanket ecosystem enablement: [Standards #48](https://github.com/heatwaveqc/Tyr-Development-Standards/issues/48)
  tracks phased implementation and Standards pilot; consumer adoption requires
  reviewed immutable tooling, verified local enforcement and explicit local
  authority. Existing advisory/publisher mechanisms and stricter local
  restrictions stay in force until opted in. No new design decisions, full
  assembly, boot, packaging, release stage/publication, dependency pin changes,
  or destructive ref actions are implied by integration authorization.

## Evidence-first integration operation

Optimize lead time and trustworthy results, not PR count or green badges.
Automate repeatable mechanics and evidence collection; leave semantic scope,
authority and risk decisions with accountable reviewers. A handoff should
carry enough state for a successor to continue without reconstructing a chat.
Keep implementation, integration, runtime acceptance and release independent.
Do not require a human to repeatedly prompt a queue inventory.

Use actual prospective merge commit, ordered parents and tree. Ordinary PR CI
may already test the prospective combination: corroborate exact checkout and
full SHA, workflow revision, run/attempt, actual job and step outcomes, and
live freshness. Check workflow content against a trusted reviewed revision;
never treat arbitrary log text, skipped jobs, a successful wrapper, or an
artifact assertion as proof. Deduplicate supplemental checks only under an
explicit, reviewed path/job/workflow coverage policy; missing or ambiguous
evidence retains the checks. Required protection contexts remain mandatory.
Verify each new accumulated baseline independently before promotion.

### Queue and observability

Run read-only inventory on a modest schedule and selected meaningful events;
provide manual refresh. Coalesce event bursts without canceling in-flight
useful work. Metadata-only changes on non-default branches may need a trusted
no-checkout signal on that branch, or a separately authorized refresh command.
Filter event source, repository and workflow; do not interpret successful
skipped runs as inventories. Require the real upstream artifact before
selecting candidates. Deduplicate exact attempted snapshots (including failed
attempts), not just PR numbers; distinguish retryable infrastructure failure
from semantic/test failure. Never silently substitute older successful evidence.

If an integration client cannot read scheduled Actions runs, publish a bounded
current administrative dashboard through an accessible issue or equivalent.
Show timestamp, current target tips, newest execution and newest actual
inventory, ready/blocked/legacy counts, failures, exact candidate receipts,
and whether evidence is stale. Use independent periodic reconciliation as
fallback for missed events. Separate the trusted reporter from untrusted
candidate execution; parse bounded artifact data, never extract or execute it.
Scope issue writes to one locally configured marker-guarded destination.
Dashboard is an observation, not authorization or the canonical work ledger.

### Reconciliation, batching and publication

Prefer native Git objects over manual patch replay, retaining modes, binary
blobs, renames and ancestry. Reconcile on isolated feature/candidate refs,
not directly on shared branches. The feature writer owns semantic conflicts;
the integrator may perform explicitly delegated legacy reconciliation.
Treat a clean text merge as insufficient for semantic compatibility.

Select two to five independently approved compatible PRs for a small batch
when appropriate; record exact heads, target, reviewed order, dependencies,
and original acceptance issues. Reserve members so parallel integrators do
not independently merge them. Construct a candidate with every original head
as an ancestor. Review cumulative delta and overlap, run applicable combined
checks, recheck all member/target leases before merge. Split failing batches
for diagnosis; never waive checks. Verify the actual integrated tree and
member ancestry afterward, confirm original PR disposition, clear temporary
reservation, retain QA and provenance. Restore individual eligibility if
batch abandoned. Do not close unrelated work or retire refs as a side effect.

A trusted remote publication job may create a new isolated candidate ref only
after explicit local authorization, verified live same-repo open non-draft
members, exact handoffs, ready labels and merged dependencies. Use full
history, immutable reviewed tooling, a deterministic destination, create-only
lease, and pre/post live identity checks. No candidate source execution in
a write-capable job; no persisted credentials in testing jobs. Reject workflow
changes in restricted publisher; route them through separately reviewed
authorized infrastructure publication. Record actual ref readback, candidate,
parents/tree, members and run. No merge or arbitrary branch update by the publisher; the separately authorized executor above may consume verified candidate evidence after local adoption.
Open ordinary candidate PR separately and verify actual CI: GitHub-token
pushes do not reliably trigger other workflows. Publication is not integration.
Rehearsal with draft members is read-only and cannot confer eligibility.

### Legacy migration

Inventory existing work, not just new handoffs. Classify independently:
complete/current, complete/stale or conflicting, dependency-blocked,
incomplete, superseded. Preserve original scope and provenance. Convert only
after reviewing actual source and CI; refresh handoffs and rerun current
checks. Transfer writer responsibility explicitly when the old workstream
is unavailable. Mechanical reconciliation is not permission to invent
missing functionality. Leave residual implementation with named owner,
next action and acceptance criteria. Preserve original runtime/release gates.

### Reusable implementation

See [GitHub integration adoption](github-integration-tooling.md) for tooling,
policy, deployment and consumer-specific verification. Minecraft consumers
also use the [Packwiz profile](../profiles/minecraft-packwiz.md).

## Operating metrics

Track time ready-to-integrate, current actionable backlog, stale handoffs,
dependency waits, unresolved collisions, and combined check failures. Initial
targets: review within four hours when staffed, synchronize before handoff,
ordinary stack depth at most two, fewer than ten ready PRs, zero manual hash
arithmetic. These are operating targets, not grounds to waive review.
