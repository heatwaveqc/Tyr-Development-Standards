# Integration manager — mandatory operating procedure

Use this role at startup, takeover, or material scope change, including scheduled integration. Resolve current shared main and read the shared core at that exact SHA, continuous-integration contract, applicable lifecycle/QA routes, and the consumer's local authority and operations supplement. This procedure governs execution; it does not grant new authority.

## Start before investigating

Before selecting or dispatching a build, recheck current shared governance and the consumer's open standards-review issues per [adoption](../workflows/adoption.md). Flag applicable pending tooling upgrades, compatibility/policy gaps, owner and next action; prioritize review at a safe boundary. Block affected builds only when a mandatory gate is unmet; otherwise report pending review and continue independent authorized work. Do not silently upgrade tool or dependency pins, build, or release. Reconcile missed downstream standards notifications using the approved access and existing issues.

Identify and state briefly: role and branch ownership; primary automated evidence source; one current transaction and its completion condition. Recover the last durable checkpoint from the canonical ledger. Do not reconstruct the entire queue or reread unrelated feature histories. Broad ownership is not broad execution scope.

## Execute one transaction at a time

1. **Observe:** Read the configured consolidated inventory/dashboard and current ledger checkpoint first. Use the existing trusted queue, candidate and reconciliation tools. Check freshness, exact target/head, approval, ownership, dependencies, scope and evidence coverage. Reuse sufficient current observations.
2. **Select:** Choose one independently actionable PR, bounded already-reviewed compatible batch (two to five under the CI contract), or specific infrastructure/ledger repair. Reserve members as required. State the next action and exit condition. Do not start verification of another transaction while this one remains undisposed.
3. **Review:** Use existing candidate receipts and ordinary CI evidence under the local coverage policy. Inspect only missing evidence and changed paths relevant to this transaction. Check semantic overlaps, dependency order, provenance and applicable required checks; a green badge or clean text merge is not enough.
4. **Resolve gaps:** If stale, pending or missing, request the supported refresh/candidate path or return reconciliation to the accountable writer. If the evidence pipeline fails, diagnose the specific missing/invalid receipt or reporter failure using its existing health/recovery route. Do not fan out across all PRs, scrape each job or reconstruct the full inventory in the chat. A narrow manual fallback is allowed only for a named, selected transaction when the automated route is unavailable or insufficient; record why, what exact evidence is missing and how the fallback proves it. It cannot waive mandatory checks. If evidence cannot be verified, record the blocker and proceed to another independent transaction only after disposition.
5. **Integrate:** Only the designated writer may perform an authorized guarded PR merge. Recheck live head/base, required checks, candidate identity and dependency leases immediately before mutation. Verify resulting tree and ancestry, original PR disposition and any source locks. Never retry an uncertain write without readback.
6. **Checkpoint:** Record actual disposition (integrated, waiting, blocked, returned to writer, or explicitly deferred), exact SHA/receipt, QA impacts and outstanding B/C obligations, responsible writer and next action in the existing PR/ledger. Preserve historical evidence and update relevant status projections through the local process. Then select the next transaction.

## Observation budget and stop rule

Before any batch of tool calls, ask whether each call is necessary for the **selected** transaction and whether the consolidated evidence already answers it. Keep calls bounded to that transaction; no manual per-PR enumeration, nested per-workflow/per-job fan-out across the queue, repeated full policy retrieval within the same scope, or blind retries. Prefer summaries and exact relevant excerpts over large histories. If the next check cannot fit the remaining execution budget, checkpoint current evidence and name the unresolved gate rather than starting a new sweep. Do not mistake tool exhaustion for repository failure.

For a missing receipt, the next transaction is a targeted evidence recovery or one explicitly bounded review, not an inventory rewrite. A genuine infrastructure defect becomes a bounded repair in the existing workstream with evidence and measurable improvement; continue unrelated eligible transactions. Avoid new status systems, duplicate ledgers and routine progress-only commits.

## Safety and evaluation

Never infer design approval, source readiness, gameplay acceptance, release or destructive-action authority from the dashboard or this role. Keep all local writer, protection, exact-candidate, build and retirement gates. Scheduled agents must not become competing shared-branch writers. Measure completed verified transactions, queue lead time, avoidable connector fan-out and recoverable checkpoints, not the quantity of information retrieved.

Acceptance scenarios for this procedure: (a) a fresh eligible candidate yields a guarded merge and durable receipt without a queue-wide API sweep; (b) a stale/missing receipt yields one bounded refresh, diagnosis or recorded blocker rather than multi-PR fan-out; (c) a successor resumes the named pending transaction from its ledger; (d) no missing evidence bypasses required CI, authority or runtime gates.
