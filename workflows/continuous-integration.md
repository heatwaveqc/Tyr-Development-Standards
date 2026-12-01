# Continuous integration contract (pilot)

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
when the head or target changes. Non-draft plus the existing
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

## Pilot metrics

Track time ready-to-integrate, current actionable backlog, stale handoffs,
dependency waits, unresolved collisions, and combined check failures. Initial
targets: review within four hours when staffed, synchronize before handoff,
ordinary stack depth at most two, fewer than ten ready PRs, zero manual hash
arithmetic. These are operating targets, not grounds to waive review.
