# Continuous integration contract

Integration is a continuous engineering function, not a second implementation
team. The feature writer owns the approved vertical outcome, current-base
reconciliation, tests and semantic fixes across assigned scopes; the designated
integration writer owns repository ordering, shared-branch integrity, critical
review and exceptions. The same delegated writer may fulfill both roles where
local authority permits; routine mechanics belong to the executor.
Keep one live PR per coherent independently reviewable slice. Keep dependency
stacks shallow; avoid speculative splitting. Synchronize before handoff, and
after relevant baseline changes. Use additive module registrations and stable
interfaces to reduce hot-file contention; do not create a second engine or
undertake speculative rewrites.

## Feature-writer synchronization before final CI (owner decision, 2026-12-04)

The feature writer owns synchronization with the **actual intended PR target**, not merely pulling their own feature branch. Immediately before final applicable quick CI and integration handoff, resolve the live remote target SHA and feature head, incorporate the target into the owned feature branch using the normal non-destructive, lease-checked reconciliation path if needed, preserve all source and pinned donor ancestry, and push the reconciled head through the usual authorized feature-writer transport. Do not force-push, rewrite pinned history, update the shared target, or claim a newer target has been incorporated merely because it was fetched. If the target is already an ancestor, no synchronization commit is necessary. Do not wait for a coder-side game build or other expensive work that lacks separate authorization; run only the applicable authorized validation.

Use ordinary PR CI (or the repository's explicitly approved exact candidate route), not a privileged automation token merely to avoid a native approval requirement. Record the synchronized feature head and target SHA, the exact candidate/tree and applicable check evidence where required, and update the existing machine-readable handoff to the actual pushed head. Re-read the remote target and feature head before marking the reviewed exact handoff integration-ready and before granting authorization; CI may still be pending. Record its actual state, never claim pending CI succeeded. If either ref changes, the old exact CI receipt is stale. For an explicitly advancement-authorized ordinary queued PR, the adopted controller may prove unchanged reviewed feature intent, preserve the original grant through its bounded authenticated lineage, mechanically synchronize the selected feature branch to the current target, and obtain fresh exact CI. Otherwise reconcile the owned branch and refresh the handoff, binding, grant and checks, provided no other workstream has reserved that head. Recheck both refs and successful exact-candidate CI at protected execution. A repeatedly moving target, unresolved file/semantic collision, dependency, or reserved integration attempt belongs with the designated integration writer for coordination; record exact current and validated SHAs, pending status and next action rather than repeatedly churning CI, changing another writer's branch, or invalidating an active grant. The integration writer continues to own final exact candidate review and protection checks; a post-handoff target advance is routine mechanical work where the adopted executor supports it, not permission to merge stale CI.

Measure actual post-synchronization stale handoffs and mechanical refresh interventions per integration target during rollout; separate them from real conflicts, failed CI and policy/authorization holds. This reduces avoidable stale work without changing native strict required checks or authorizing new credentials, executor scope, merge authority or builds.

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
`status: ready-for-integration` label is required for the new queue. For ordinary activated exact-current execution, this means reviewed source submitted to the protected queue, not CI success; it may be set before CI completes. Record pending checks explicitly. Known substantive failures return to the writer, not a new grant. Never infer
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
not green. Run automatically on relevant PR activity and CI completion, with an
agent-accessible authenticated on-demand route and modest scheduled recovery. Inventory reports remain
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

Review the exact diff against approved scope, dependencies and compatibility, tests and omissions, failure paths, and unintended changes; record actual review mode (self/second pass/separate agent), accountable workstream, exact reviewed head/candidate, findings and disposition in the existing handoff/ledger. A review is not authorization. Only the owner or an expressly delegated integration writer may grant merge authority within the approved boundary, including when their authenticated account is also the author. Owner decision 2026-12-05 (#103): activated consumers adopting this delegation expressly make the accountable coding agent the ordinary integration writer for its own owner-approved feature scope. A documented critical second pass, synchronized ready handoff and actual trusted candidate binding precede that agent's own bounded expiring authenticated grant. Issue the grant while CI is pending if those prerequisites are satisfied; do not wait for green CI merely to authorize. Successful exact current required CI and all native safeguards precede protected execution/readback, not grant issuance; do not require a different chat or separate routine integrator authorization. Coordinate single active target transaction and reservations. Sensitive control-plane changes, unresolved cross-feature conflicts, ambiguous results and administrative authority remain with the designated ecosystem integrator/admin. This does not activate an unconfigured consumer or authorize arbitrary code, releases, builds, or destructive actions. A role label is not authenticated identity; with a shared account we cannot independently authenticate which chat performed review. Treat that as an explicit trust-model limitation, not an excuse to disable authorization or accept candidate-controlled grants.

## Authorized integration execution (owner decision 2026-12-03)

**Revised owner direction: automate the common case, not every possible integration.** Target approximately 80% of routine authorized source integrations without manual merge intervention. Estimate initial capability from a small representative recent production PR sample and actual successful production execution; state assumptions and distinguish estimate from measured operation. Measure ongoing outcomes without delaying deployment for exhaustive sampling; never bypass a gate to meet the target. This section supersedes earlier #48 requirements for a custom atomic-base protocol, exhaustive per-merge administrative ruleset visibility, and a separately durable transaction journal/checkpoint or external database. Existing shadow implementation documents describe historical implementation until reconciled; this contract governs the new design.

The designated integration writer retains scope, technical review, dependency order, compatibility and exception ownership. A locally opted-in executor performs routine mechanics. Use the existing queue, grants, ordinary CI receipts, native Git and protected GitHub PR merge. Do not require a human to relay green CI or repeat a merge click after valid authorization.

- **Authority:** Keep explicit authenticated, bounded, expiring, revocable authorization from the owner or expressly delegated integration writer; bind repository/target, PR, exact reviewed feature head, scope, dependency order and review evidence. Single-account operation is supported. A green job, readiness label, handoff or arbitrary PR prose is not authority. Authorization may precede CI; the grant binds the reviewed candidate and records pending checks truthfully. A pending, failed, missing or stale check cannot authorize execution. Retain an exact-only grant only for its exact binding and lease. A separately explicit bounded clean-advancement grant may remain valid through a verified mechanical lineage under the current-candidate contract, with no extension of expiry, scope, dependencies or authority. Never reinterpret a legacy exact-only grant. CI-completion wakeups must revalidate all gates without an owner relay. Reuse the existing trusted grant mechanism; recheck grant immediately before merge submission. Cancellation prevents future submission, not an already accepted/in-flight native operation; reconcile actual outcome. No blanket approval of arbitrary future source.
- **Eligibility (owner decision 2026-12-05):** Default to eligibility for ordinary reviewed production source, new files, resources, tests, documentation and declarative product/pack content within approved scope. Use centrally defined risk rules and reviewed local exceptions, not per-file opt-in lists. Exclude sensitive control-plane changes (workflows/actions, AGENTS/governance, permissions/protection/settings, trusted integration/release/build verification tooling, credentials and distribution controls), destructive operations and unsupported evidence from routine execution; classify mixed PRs by highest risk. Local risk overrides must be narrow, justified, recorded and periodically reconsidered. Unknown path classification or ambiguous evidence holds. A file name alone never proves authority or safety. Compare complete changed paths including renames, modes, deletes and file/directory collisions. Same-file overlap is a review signal, not an automatic veto: a native clean merge may proceed when the integrator has reviewed semantic compatibility of the relevant changes and the exact resulting candidate passes required CI. Actual Git conflicts, ambiguous or changed feature intent, unresolved dependencies and semantic conflicts remain engineering exceptions. Deterministic generated-file reconciliation may be automated only under separately reviewed invariants preserving intended selections and provenance; no speculative semantic repair.
- **Current candidate and serial queue (owner decision 2026-12-06, #48/#103):** The observed repeated agent-driven refreshes justify ending the earlier deferral of automatic stale advancement, derived CI association and evaluation of native merge queues. Multiple independently reviewed ordinary PRs may be ready and explicitly authorized at the same time, including while CI is pending. One protected integration transaction per target at a time: choose a dependency-ready PR after the preceding merge, synchronize to the latest target, verify fresh exact required CI and execute/read back before choosing the next. A target advance alone is not a new human approval requirement. Reuse the existing queue, exact grants and receipt ledger. Initial supported clean-advance authorization permits one mechanical advance to the then-current target (which may contain multiple intervening merges), not arbitrary future source or an unlimited sequence. Require authenticated unexpired revocable grant explicitly allowing advancement; unchanged reviewed feature delta, ancestry, scope, dependencies, policy and actual native candidate; complete changed-path/mode and overlap proof; no known substantive failure; protected non-force feature update, exact derived CI and verified lineage before merge. Any overlap that cannot be proven semantically safe, changed intent, conflict, expired/revoked grant, unsupported native check association, unexpected target movement during the reserved transaction, or uncertain write is an actionable hold for the accountable writer/integrator. Same-file changes remain eligible for ordinary exact-current integration after semantic review, but native conflict-free merge alone does not prove unchanged intent. Failed tests return to the engineer. Continue independent eligible work without bypassing dependencies. No direct protected target writes, force pushes, merge on stale CI, broad credentials or reduced native protections. #48 owns implementation/hosted acceptance; #103 coordinates reviewed consumer adoption. Keep exact-current automation available until the compatible advancement route is verified.
- **Native enforcement:** Use the normal protected PR merge API with expected head SHA, strict up-to-date required checks, verified current prospective candidate, immediate live head/base/eligibility/grant recheck, and post-merge tree/ancestry/PR disposition readback. The owner accepts GitHub's native enforcement and its residual check-to-merge race rather than requiring a separately proven atomic expected-base compare-and-swap. Do not claim exact-base atomicity. If base or head is observed to move, refresh or stop; native rejection is not permission to bypass. No direct protected-ref writes, force pushes or bypass actors. If post-merge evidence disagrees, halt the target and escalate; never silently revert or repeat.
- **Configuration:** Establish a reviewed repository-local baseline of actual GitHub protection/settings before enabling the executor. GitHub is the enforcement authority; document required target/check identities, strict freshness, review requirements and bypass/force/deletion restrictions with owner-authorized live readback. Use a single authoritative trusted local configuration for each policy datum; derive and validate legacy projections deterministically instead of hand-maintaining duplicated path/QA/risk policy. Keep live settings and the verified nonsecret mirror distinct from policy. Reconcile authorized settings changes before resuming automation. Verify on installation, settings changes, detected drift or incident, using available ordinary runner observations; lack of privileged bypass-actor visibility on every routine run alone is not a blocker once the baseline is verified. Known drift, missing mandatory native checks or unverified baseline stops affected execution. Never add administrative credentials to candidate CI.
- **Simple persistence:** Serialize per target using repository-native workflow concurrency and one designated writer. Use existing GitHub PR, grant, run/check and issue/ledger records for durable state and recovery. Record a bounded attempt/checkpoint before submission and actual merge outcome afterward; on interruption or uncertain write, read actual PR/ref/ancestry and existing receipt before proceeding; unresolved ambiguity goes to integrator, no blind replay. No external database, hosted transactional store, special Git journal branch, independent high-water anchor or custom distributed transaction infrastructure required for this pilot. Keep existing historical tooling; reuse only what demonstrably helps. Use trusted default-branch controller/config, pinned tooling, isolated least-privilege repository write job, read-only candidate execution and no candidate secrets.
- **Rollout:** [Standards #48](https://github.com/heatwaveqc/Tyr-Development-Standards/issues/48) owns shared executor implementation and historical acceptance; [#103](https://github.com/heatwaveqc/Tyr-Development-Standards/issues/103) coordinates production deployment. Prioritize default production eligibility, exact-current integration, ordinary CI/queue and reusable QA/config. Shared pilot acceptance graduates to production defaults; verify actual local identity, protection, CI and authority with existing evidence and real authorized work, not repeated fixtures. Representative positive operation and meaningful negative/recovery checks suffice in proportion to risk. Keep narrow manual overlap/unsupported exceptions where necessary. Measure automatic merges / all routine reviewed authorized integrations, including policy-blocked routine candidates; record estimated capability separately from observed rate. The previous exact-current deployment remains accepted; clean queue advancement is now an active improvement, not a reason to disable existing production integration. Use real approved queued work and meaningful negative/recovery checks, not an arbitrary sample-size hurdle.
- **QA by profile:** Define reviewed reusable profiles for ordinary Java/code, declarative content, native mod compatibility, client/UI, persistence, pack/config and documentation/tests as appropriate. Derive applicable obligations from trusted profile rules plus reviewed feature-specific additions in the handoff; combine profiles for mixed scope. No per-acceptance-issue configuration edit for ordinary work. Preserve native mandatory checks and explicit runtime acceptance obligations; missing/unknown/contradictory profile or uncovered risk holds for integrator review. A candidate cannot reduce its own required coverage. QA records remain distinct from authorization and release.
- **Migration:** Existing pinned exact-path/overlap/QA-map installations remain executable under their reviewed narrower contract until compatible implementation and local adoption are verified. Do not bypass old tooling, broaden grants by configuration tricks, or interpret this policy as immediate activation or a new privilege grant. Record avoidable legacy holds as migration debt, not permanent policy. Resolve stricter local gates with their owner; coordinate safe transaction boundaries.
- No blanket ecosystem enablement. Consumer adoption requires reviewed immutable tooling, verified local baseline and explicit local authority. Existing advisory/publisher mechanisms and stricter local restrictions stay until adopted. No new design, full assembly, boot, package, release, dependency pin change or destructive ref action is implied.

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
useful work.

Owner decision 2026-12-04 (#48): for integration/queue consolidation and nightly maintenance, prefer relevant event-driven execution, an authenticated bounded agent/operator refresh command when supported, manual dispatch, and independent daily routine reconciliation. An on-demand observation is never authority to merge, advance, build, release, delete, or change settings. Retain tighter schedules for active QA or time-sensitive controls (grant revocation retains its 30-minute fallback); change installed cadence only through reviewed adoption after acceptance. Use existing trusted default-branch, immutable tooling, concurrency and exact evidence gates. Duplicate read-only observations may coalesce or repeat harmlessly; do not introduce a write-capable replay ledger solely to deduplicate observations. Deduplicate actual attempted integration snapshots using the existing execution contract. Metadata-only changes on non-default branches may need a trusted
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

Record intervention reason, elapsed wait where measurable, responsible role, disposition and whether the intervention caught a real issue. Separate actual conflicts/semantic defects, scope or authority holds, stale synchronization, legacy path exclusions, QA mapping, CI infrastructure failures and unknowns. Measure owner clicks separately from integrator exceptions. Review recurring high-friction gates against observed benefit; prefer simplification or automated evidence over another mandatory manual step.

## Controller hold evidence and recovery (#103)

A hold is a decision to stop, not a diagnosis of failed tests or an instruction to redo CI. Read the selected invocation's bounded diagnostic, run/attempt, candidate binding and receipt identities. The controller reports fixed stages and locally authored details; it must not emit raw API responses, exception text, grant bodies or ledger comments. At repeated-evidence mismatches compare the listed evidence classes and the before/after candidate and receipt projections; a missing projection means unverified evidence, not unchanged evidence. Ledger mismatches identify attempted-record and consumed-grant changes with counts. An unchanged count alone does not prove unchanged records. A hold can occur even with unchanged Git SHAs. A reason not classified more narrowly is unknown, not a proven transient failure.

- Observation/eligibility or precheckpoint hold: no merge attempt is implied. Confirm the actual ledger/grant state and current target/head/CI; a single fresh authenticated read-only observation is appropriate for an unexplained or potentially transient inconsistency. Continue normally only when the new evidence and existing grant remain valid, current and unconsumed. Do not rerun otherwise valid CI solely because the controller held.
- Postcheckpoint hold: check the exact durable attempt/readback. A verified `not-submitted` record establishes that the merge request was not made, but its grant is consumed under the existing contract. Re-evaluate and use a fresh authorized grant if another native submission is warranted. An unresolved checkpoint or uncertain native response is not permission to retry, revoke away the record, or merge manually; reconcile the actual native outcome first.
- If repeated observation or execution holds prevent progress, the designated writer may use the existing protected manual integration route only after resolving competing grants/attempts and independently verifying all mandatory current candidate, CI, review, dependency and authority evidence. Record what was verified, which diagnostic stage/class failed, and the disposition in the existing ledger/#103 metrics. Do not lower gates, invent an eligibility result, or require an owner relay for ordinary delegated work. If evidence remains ambiguous, hold the affected transaction and continue independent authorized work.

For older immutable callers that omit the diagnostic, use the same conservative recovery rules; do not assume a missing reason is a specific failure. Adopt the reviewed compatible diagnostic pin at a safe transaction boundary. No new workflow, permissions, automatic write retry or mandatory extra CI is introduced.
