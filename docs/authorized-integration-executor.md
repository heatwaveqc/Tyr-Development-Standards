# Authorized singleton executor (phase 1 shadow foundation)

Issue #48. No merge API, write credential, branch mutation, release or installed caller is included. This is a deliberately restricted first slice; a green shadow result is **not** merge authorization or a claim of native atomic enforcement.

## Inputs and authorization

Reuse the existing integration policy, queue inventory, handoff, and exact-candidate receipts. A separate trusted executor configuration pins one default-branch target, immutable tooling revision, reviewed candidate workflow blob, effective protection digest, exact permitted paths and independent GitHub reviewer numeric IDs. Keep it in a reviewed default-branch checkout. The integrator reviews a specific candidate and submits a native APPROVED review, with this exact body (one line):

    tyr-integration-merge:v1 {"intent":"merge","binding":{...},"expires":"YYYY-MM-DDTHH:MM:SSZ"}

The binding is the output of binding(repository, inventory_row, digest({"integration":integration_policy,"executor":executor_config})); it includes exact repository, PR, target, head, base, candidate, tree and hashes of scope/handoff, paths and policies. The lease cannot exceed 24 hours from review submission. Preparation/check commands are not merge grants. A normal approval is not a grant. The native reviewer must be distinct from PR author and attributable commit contributors and on the independently configured ID allowlist. Dismiss the review, edit its body to remove the command, or submit a later CHANGES_REQUESTED review to revoke it. Ambiguous grants stop. This conservative choice may make single-account repositories unable to pilot until genuinely independent identities are established; do not relax it to fit an account.

## Shadow behavior

Use existing queue inventory, select exact current singleton snapshots, re-read PR/paths/handoff/dependencies and ordered parents, check approved review and expiry, then independently retrieve the newest exact-snapshot candidate receipt and verify run/attempt/workflow blob, artifact and actual job steps through the existing structured receipt validator. Require native strict required contexts tied to app identity, reviewed live protection fingerprint, and successful candidate check runs. Missing legacy protection access or ruleset information stops. Repeat freshness and authorization observations after evidence collection; output JSON with stable authorization/snapshot/run dedup key. No write, reservation, status promotion or retries. A repeated shadow observation is harmless. Multiple eligible grants stop the singleton.

## Next gates (not implemented/accepted here)

- Separately review a Standards-only shadow caller/config. Run on trusted candidate completion, independent schedule and manual dispatch; use read-only Actions, contents, pulls, checks permissions, immutable tooling checkout, no candidate execution or secrets. Validate real event delivery and missed-event recovery. Obtain live reviewed protection data without widening candidate permissions.
- Prove an atomic protected write mechanism that binds the exact reviewed base/head/candidate and live authorization, including races and revocation. GitHub head-only merge plus strict up-to-date checks does not alone prove the same tested base if a new base becomes an ancestor of the unchanged head. No direct target ref writes or bypass. Until proven, stay shadow-only.
- Implement persistent reservation/attempt journal within the existing ledger, guarded write adapter, uncertain-write reconciliation, verified resulting tree/ordered ancestry and PR disposition, QA obligations and objective ledger transitions. Test cancellation, restart, race, native rejection, replay and hosted merge; measure manual interactions avoided. No active opt-in or phases 2–3 before independent acceptance.
