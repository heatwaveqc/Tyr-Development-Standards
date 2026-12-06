# GitHub integration adoption

These are reusable implementations, not a universal grant of authority.
Adopt through a reviewed consumer PR with an immutable Tyr revision and
consumer-owned workflow wiring. Read [continuous integration](continuous-integration.md),
[adoption](adoption.md), and local authority first. TMM's live deployment
is a proven reference, not a default configuration for other repositories.

## Components

| Component | Purpose |
|---|---|
| integration-inventory.yml + integration_queue.py | Reusable read-only queue (existing pinned workflow) |
| select_integration_candidate.py | Exact baseline/PR snapshot selection; attempt deduplication |
| ordinary_pr_evidence.py | Corroborate ordinary prospective checkout logs and reviewed coverage |
| report_integration_status.py | Bounded issue dashboard with current/stale receipts |
| prepare_integration_candidate.py | Native Git singleton reconciliation and 2–5 member batch |
| publish_integration_candidate.py | Explicitly authorized create-only remote publication |
| reconcile_packwiz_locks.py + native_packwiz_merge.py | Optional Minecraft lock reconciliation |
| feature-reconciliation.yml + reconcile_feature_branch.py | Single existing feature PR preview and exact-tree guarded repair |

Copy the needed scripts from a single verified immutable revision, including
their imports and tests; record provenance and keep consumer wiring separate.
Use Python 3.12+, modern Git supporting merge-tree --write-tree/-z, and gh CLI
for native GitHub API calls. Do not execute candidate-controlled tooling in
a write-capable job. Treat repository policy files as reviewed trusted inputs,
never read from a candidate or issue body. No external service or credential
beyond explicitly scoped GitHub permissions is required for these mechanics.

## Configuration

Start with templates/integration-policy.example.json. Replace every example
repository, issue, publisher, branch, job name, step and coverage value.
The dashboard issue must be created separately with first line
`<!-- tyr-integration-status:v1 -->`; preserve the canonical ledger separately.
For an existing TMM installation, migrate its marker intentionally rather
than overwrite an unrelated issue. Receipt policy must match actual local
runner job/step names and successful fields. Candidate targets are a subset
of inventory targets. Packwiz targets default to none. Ordinary dedup policy
defaults to empty: opt in only after reviewing exact modified paths, actual
workflow blob hashes and job names (including permitted skipped jobs).
Unknown, changed, incomplete or stale coverage must retain supplemental CI.
Do not mistake a receipt for a complete list of branch-required contexts.

## Consumer workflow wiring

- Queue: call the existing reusable inventory from a pinned revision, with
  read-only contents/pulls/checks; schedule and manual dispatch plus narrow
  meaningful completion signals. Coalesce at the inventory job; require
  actual inventory artifact before downstream selection. Avoid skipped runs
  competing for useful concurrency. Retain fallback schedule.
- Candidate checks: trusted selection invokes
  `python3 -B scripts/select_integration_candidate.py --policy <trusted-policy> --inventory <queue-json>`.
  Pass exact snapshot to a separate read-only job without persisted credentials,
  provider secrets or privileged caches; checkout exact ref, verify SHA/tree
  and parents, run local applicable quick checks, recheck live identities,
  upload candidate.json with schema 1, target, pr (string, 0 for baseline),
  base/head/candidate/tree, run_id/run_attempt (strings), result and configured
  outcome fields. Name artifact candidate-TARGETSLUG-BASE-HEAD. Record failures.
  Use independent baseline checks even where ordinary PR evidence suffices.
- Status: trusted default-branch job invokes
  `python3 -B scripts/report_integration_status.py --policy <trusted-policy> --publish`.
  Actions/contents/pulls read, issues write only for reporter; read-only
  preview omits --publish. Schedule independently and after selected actual
  queue/candidate runs. A bounded dashboard is not exhaustive; consult linked
  runs and live required checks. No branch write.
- Publication: start from templates/integration-publication.example.yml
  (not an installed workflow). Trigger only exact authorized issue command
  on fixed dashboard. Use trusted default-branch checkout, full history,
  no persisted credentials, fixed trusted policy, contents write and pulls
  read, no PR code execution. CLI verifies sender allowlist and association,
  issue/repo/default branch, ready handoffs and merged dependencies. Create-only
  isolated candidate push, no remote feature/shared branch update.
  Read-only rehearsal uses --preview with explicit exact command, no write
  token. Verify receipt, then separately open normal candidate PR and test it.
  The publication mechanism itself performs no merge or deletion. A separate authorized executor requires reviewed opt-in under the [execution contract](continuous-integration.md#authorized-integration-execution-owner-decision-2026-12-03). Workflow changes require distinct review.
- Subsystem metadata signal (optional): install a no-checkout, read-only
  listener on each relevant permanent branch after reviewed adoption; use
  default-branch workflow_run filter for trusted source and meaningful events.
  Do not assume default-branch listener sees other branches' events.

## Native local operation

Fetch/review the target and exact member heads; provide all shared target
allowlist entries to the helper, and select the intended target. Example:

    python3 -B scripts/prepare_integration_candidate.py batch --target develop --allowed-target develop --base FULL_BASE_SHA --branch integration/candidate/reviewed-batch --member 12:FULL_HEAD_SHA --member 13:FULL_HEAD_SHA

Use reconcile for one member and an isolated existing local feature branch.
Preview is default; --write-local uses a local lease only. Never infer
authorization from tool success. Validate the actual candidate, review
scope/dependencies, and use normal protected PR merge with expected head.
Consumer-specific required checks, build/release and retirement rules stay local.

## Validation and limits

Regression suites exercise native Git binary/ancestry/conflict preservation,
Packwiz parent/final verification, exact evidence, selection and publication
leases. TMM's live rehearsal #982 and actual publication #984/#985 proved
the native execution path; #981 and #987 proved batch integration. Shared
ports are generalized and require each consumer's live read-only preview,
then separately authorized publication/CI acceptance. No cross-repo
deployment or merge authority is implied. [Standards #48](https://github.com/heatwaveqc/Tyr-Development-Standards/issues/48) tracks the separate phased authorized executor implementation; this inventory/publication tooling remains unchanged until reviewed adoption. The initial queue is advisory, not
a ruleset evaluator; check full required contexts and protections manually
until local enforcement is verified. Event-burst behavior, coverage policy,
receipt freshness and real trigger delivery must be observed in operation.

## Existing feature PR remote repair

Install the thin caller in `templates/integration-feature-reconciliation.example.yml`
on the consumer default branch. Pin both the reusable workflow and tooling_ref
to the same reviewed full standards SHA. Configure explicit shared targets,
Packwiz opt-ins, and locally delegated writer logins. Use separate read-only
preview and contents-write apply jobs; do not grant write permission to preview.
This optional route is distinct from create-only integration candidate publication.

Optional `experiment_refs` is a default-empty JSON array of exact `experiment/` branch names approved in the consumer's trusted caller. No wildcard or arbitrary shared-ref exception is supported; targets and the default branch remain forbidden destinations. Configure identical values for preview and apply and remove the exception when its workstream is complete. All existing owner, PR identity, lease, review and lock-only refresh checks remain mandatory.

On the existing open same-repository feature/fix or explicitly listed experimental PR (drafts included), an
authorized feature writer comments:

    /feature-reconcile preview refresh HEAD_SHA BASE_SHA
    /feature-reconcile preview reconcile HEAD_SHA BASE_SHA

Use the current target branch ref SHA, not potentially stale PR base.sha metadata.
The live feature and target refs remain exact leases before and after apply.
Refresh repairs the exact existing Packwiz index and pack hashes, even when
the head has stale digests. Membership and non-hash settings are unchanged.
Reconcile requires valid lock parents and a unique merge base, merges the
target into the feature using native Git, and rejects non-lock or semantic
conflicts. If necessary refresh first, then use its new exact head.
The preview supplies exact tree, parents, changed paths, Packwiz receipt,
and bounded binary review diff in an Actions artifact. Review actual scope
and source diff before applying; the receipt is not CI or integration approval.

    /feature-reconcile apply refresh HEAD_SHA BASE_SHA REVIEWED_TREE_SHA
    /feature-reconcile apply reconcile HEAD_SHA BASE_SHA REVIEWED_TREE_SHA

Apply rebuilds the exact tree from trusted code; refuses mismatched review,
moving refs, unknown writer, cross-repo heads, shared destination, or workflow
changes relative to the feature head. A no-op refresh leaves the ref unchanged.
Only an ancestry-verified fast-forward of the existing feature ref under an
exact old-SHA lease is allowed. Verify ref readback and fresh base; a race after
push is reported, never silently retried or rolled back. No PR status changes,
shared merge, ref creation/deletion, provider downloads, assembly or builds.
Normal source validators and exact prospective CI remain separate and mandatory;
token pushes may not trigger them, so use the local approved quick-CI route.
Local contracts govern writer authority and require a reviewed preview before
an apply command. The preview and apply jobs never check out or execute PR code.

## Explicit exact-candidate quick-check recovery (#44)

Routine verification is not owner build authorization. Consumers may opt in
to the selector's `--comment` mode through their reviewed default-branch
candidate workflow. On an existing open non-draft same-repository PR, a
locally delegated identity (the trusted policy's `publishers` allowlist)
comments exactly:

    /integration-check HEAD_SHA BASE_SHA

Both arguments are full lowercase SHA-1 identities. The selector checks the
actual created PR-comment event, repository/default branch, sender and actor
identity, association and configured allowlist; derives PR number and target
from the live PR; checks target, mergeability, prospective ordered parents
and exact requested head/base. It never accepts a target, ref, PR number,
shell command or alternate workflow from comment text. This path deliberately
bypasses automatic attempt and ordinary-coverage dedup only. It must feed
the same read-only exact-candidate quick job with all existing identity,
scope, freshness, receipt and required-check safeguards. No branch write,
assembly, boot, release or merge is authorized.

For consumer wiring see `templates/integration-candidate-comment.example.md`.
The automatic selector retains attempt dedup, reporting bounded matching
artifact/run IDs for attempted snapshots (not PASS), approved ordinary
coverage, inventory blockers and moved snapshots. Do not blindly rerun
failed semantic checks: use the recorded attempt, identify the specific
failure, and retry an unchanged snapshot only for missing/inaccessible
evidence or justified infrastructure recovery. An explicit retry can run
against an existing attempt key; its receipt must still be independently
verified. Existing dashboard window and receipt validation remain unchanged.
