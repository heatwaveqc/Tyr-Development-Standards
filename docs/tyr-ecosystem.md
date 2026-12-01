# Tyr ecosystem foundation and migration ledger

Snapshot: 2026-12-01. This is a coordination record, not a release authorization or replacement for local contracts. The Library Extraction Test below remains proposed.

## Repository ownership

- Tyr-Development-Standards: engineering policy, profiles, reusable development workflows; existing library donor retained pending reviewed handoff.
- Tyr-Library: versioned shared Java/Minecraft infrastructure, narrow contracts and optional adapters.
- Tyr-Progression: reusable progression engine; pack-specific Paths, trees and balance remain in packs. Migration managed separately by owner direction; do not claim or disrupt its workstream.
- Tyr-Economy: reusable economic services and provider integrations; pack-specific prices, currencies, shops and EMC policy stay in packs. Standalone refactor deferred by owner.
- Tyr-Utilities: independent configurable worldgen, gameplay and compatibility utilities, starting with Safe Spawn and existing fluid-picker correction. Mechanisms here; pack rules in packs.
- Tyr-Prefab: standalone native Prefab catalog addon; pack-authored houses/content in packs.
- Traders-Vengeance, Garden-of-Friendship: standalone products.
- Dreadlands, Creatures-of-the-Night: initialized, no independent implementation identified in surveyed integrated baseline. Tyr-Horror: separate concept-stage repository; no migration inferred.
- Too-Much-Magic-Modpack, Too-Much-Tech-Modpack, Too-Much-Chaos: pack-specific content, integration, artifact pins and acceptance.

Standards govern through immutable pins. Library never depends on products. Products consume reviewed library artifacts where needed. Packs consume immutable product artifacts. No floating dependencies, competing active implementations or circular dependencies.

## Completed historical source imports

All six imports used the pinned shared extraction workflow from standards 7532e7608a8a71a5082a192dcaeec9c5d3e896ac, with successful runs and independent exact tree/mode/blob and final merge ancestry verification. Donors remain intact. These are source snapshots, not standalone build/release or consumer acceptance.

| Product | Donor revision / directory | Files | Destination merge / tracking |
|---|---|---:|---|
| Garden-of-Friendship | TMM 354c612e11a706def43da05fb01bc5908407a551 / compat/friendship-garden | 27 | [#3](https://github.com/heatwaveqc/Garden-of-Friendship/pull/3), cda6908ef4d4d2d47ed583d0d557fbda24211ca1 |
| Tyr-Library | Standards 7a1f038f891c387f261d2ccf3abae81ebbf0fa70 / libraries/tyr-library | 19 | [#3](https://github.com/heatwaveqc/Tyr-Library/pull/3), a763198f9dad8b42e474b21838662b20bda7ddad |
| Traders-Vengeance | TMM 354c612e11a706def43da05fb01bc5908407a551 / compat/traders-vengeance | 84 | [#3](https://github.com/heatwaveqc/Traders-Vengeance/pull/3), a059b2eb47c5ed62b608b25c66a4ebd249c6629a |
| Tyr-Prefab | TMM 1ed1fd865dfd4f5dc5af460331d933ff7aaf3ccc / compat/tyr-prefab | 24 | [#3](https://github.com/heatwaveqc/Tyr-Prefab/pull/3), d73d5737aa603b540b1185915704daa933a565b2 |
| Tyr-Utilities | TMM 1ed1fd865dfd4f5dc5af460331d933ff7aaf3ccc / compat/worldgen | 26 | [#3](https://github.com/heatwaveqc/Tyr-Utilities/pull/3), a47680df00d855523266aa0e5ee8e8d67425e1ac |
| Tyr-Economy | TMM 34e223065135ec236dcd3239118ae5614937f046 / compat/economy | 268 | [#3](https://github.com/heatwaveqc/Tyr-Economy/pull/3), 5532555413e0f725e3f041ee3d01445ac08f7825 |

Total 448 donor files. Transformations and MXP are historical directories superseded by Progression (TMM #468 and unified engine cutover); no independent migration.

## Remaining work and proposed next transaction

All six main branches contain build.gradle, but only one-time import workflows; no standalone compile/test workflow installed. Existing standards library workflow provides a baseline (Java 21, Gradle 8.14.3, test jar). Propose one read-only reusable module CI workflow and thin pinned callers, no new scheduled agents, game launches, publication or consumer changes. Verify actual prospective merge checkout and exact test results, no skipped or empty success; retain reports and immutable evidence. Keep dependency-specific checks within the owning module.

| Product | Initial standalone CI approach | Additional acceptance |
|---|---|---|
| Garden | test jar | donor README/governance update, gameplay QA |
| Library | test jar; pinned JEI/EMI compile-only dependencies | license/distribution review, source-home correction, optional viewer matrix |
| Traders | test jar | asset distribution review and B/C acceptance |
| Prefab | test jar; existing checksum-verified Prefab 1.0.9 download | Python conversion tests, separate pack-specific anchors/tools |
| Utilities | check jar (includes offlineChecks and default native control) | optional Tectonic/Infinity Cave exact-provider controls; generalize defaults and independent modules |
| Economy | blocked until exact hash-verified provider dependency acquisition supplied; 31 named jars plus any required transitives | reconcile TMM #845 #890 #954 #965 with existing writers; standalone policy/provider refactor deferred by owner |

Next: review reusable CI scope, pilot Library or Garden, adopt remaining compatible modules, record exact results. Economy requires separate dependency preflight; do not manufacture green CI by skipping compile. After verified module checks, update AGENTS/README ownership states and retire one-time launchers via reviewed changes (no ref deletion implied). Restore accurate donor references and workstream handoffs before switching ownership; use versioned artifacts, exact source/digest/pins, explicit consumer integration and rollback, and approved runtime/release gates. Do not duplicate active implementation across donors/destinations. Progression migration is outside this transaction.

## Proposed Library Extraction Test
Complement the existing Extension Test: can at least two actual products reuse a mechanism without copying it, depending on one another, or importing unrelated services? Demonstrate real consumer requirements, dependency direction, a narrow versioned contract, independently testable behavior, lifecycle and failure isolation, compatibility and a concrete migration/rollback path. Prefer a small module with two demonstrated consumers; do not extract merely similar code or speculative frameworks. Record evidence and exceptions. This is a proposed universal engineering rule, not yet an adopted standard.


## Governance
Owner delegated destination integration authority over new product repositories on 2026-12-01; local AGENTS files record it. This does not grant donor or central policy merge authority, release, destructive-action or full build authorization. Preserve existing workstream ownership and acceptance evidence. Use GitHub issues/PRs as canonical records, shared pinned routes, exact SHA and dependency links. Status label administration remains unverified; use exact textual fallback until reconciled. No new scheduled agents or branch protections implied.
