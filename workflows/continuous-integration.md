# Continuous integration contract

Integration is a continuous engineering function, not a second implementation
team. The feature writer owns current-base reconciliation, source regressions,
and semantic conflicts in their work; the designated integration writer owns
ordering, independent review, candidate verification and the shared branch.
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
where available, with manual dispatch fallback. Reports are advisory: no
automatic label promotion, draft conversion, ref deletion or merge in v1.
Preserve owner/design/authorization and branch-protection rules. Event-driven
native merge queues can be adopted later only after eligibility, exact
candidate check enforcement and merge authority are verified. Do not require
a chat reminder merely to refresh the inventory.

Generated metadata is not a semantic conflict. Regenerate deterministic
lock hashes from the reviewed candidate's intended indexed paths and bytes;
preserve source selections and pin decisions, reject divergent actual
versions/ownership, and verify the complete chain. Never infer new installed
files from all untracked content or silently resolve conflicting manifests.
Automation never grants permission for assembly, boot, packaging or release.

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
parents/tree, members and run. No auto-merge or arbitrary branch update.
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
