# Singleton transaction ledger — phase 1 (#48)

This independent source slice defines pure transaction transitions and restart reconciliation for the existing canonical ledger. It does not implement storage, permission to merge, a new inventory, a live workflow, or a GitHub write endpoint. The separate shadow executor PR #50 supplies validated authorization/snapshot/receipt evidence; no shadow PASS can issue a write.

## Persistence and trust boundary

The adapter must use the existing canonical integration ledger (not a dashboard or a new competing issue). Each canonical event has schema, target-bound reservation, sequence, previous event digest, UTC time and transition. Only a reviewed trusted repository-local identity may append; verify all pages, writer identity and original unedited event bytes. A hash chain detects internal discontinuity but cannot detect a truncated tail without an independently durable high-water mark. Before any write, atomically reserve the target, validate the exact ledger head and durably record begin. The pure proposal lease is NOT a GitHub CAS; issue comments, workflow concurrency and pre-read alone do not prove cross-writer serialization. A storage adapter and safe native merge protocol remain separately reviewed prerequisites.

Reservation binds independent authorization, exact head/base/candidate/tree, scope/path/policy fingerprints, exact CI run/attempt/artifact, acceptance issue and outstanding QA. No same review or exact snapshot replay; a fresh review for an identical snapshot is deliberately blocked until a separate reviewed retry policy exists. Receipt change cannot renew a consumed grant. Reserve and begin are distinct from merge authority; check authorization, evidence, live base and protection again before begin and before native write under an independently enforced atomic guard.

| State | Allowed next event | Recovery |
| --- | --- | --- |
| reserved | begin, cancel, halt, exact observed integration | Reverify all live prerequisites before begin |
| attempting | uncertain, definitive rejection, exact observed integration | Reconcile native result; never issue again |
| uncertain | exact observed integration | Hold target; no retry or release on ambiguous result |
| integrated / cancelled / halted / rejected | none | Terminal, retain evidence and QA |

A crash after persisted begin is potentially a sent request even if the network call never ran. Open PR alone does not prove no request is in flight. Unknown outcomes block subsequent target transactions. A definitive native rejection must be independently verified; ambiguous responses are not rejections. Exact observed integration requires actual PR merged disposition, original head, resulting commit ordered parents and reviewed tree, plus verified ancestry of the live target. Record manual or unknown actor rather than claiming executor success. Divergence remains held for explicit review; no automatic rollback. Preserve QA and original acceptance issue; a merge does not complete runtime QA.

## Verification and remaining gates

Existing integration queue regression CI runs pure tests for replay, reservations, stale ledger leases, cancellation/expiry, failed/uncertain request and restart, manual merge, mismatched tree/ancestry, and canonical chain integrity. Tests mock trusted observations, not hosted GitHub enforcement. Do not activate before #50 independent review, #51 live protection, authenticated durable storage with high-water and atomic reservation, protected exact-base write, native result acquisition and hosted negative/positive pilot. No production merge, release, branch deletion or later phase is included.
