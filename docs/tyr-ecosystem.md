# Tyr ecosystem foundation and migration ledger

Snapshot: 2026-12-01. This is a coordination record, not a release authorization or replacement for local contracts. The Library Extraction Test below remains proposed.

## Repository ownership

- Tyr-Development-Standards: engineering policy, profiles, reusable development workflows; existing library donor retained for installed baselines; Tyr-Library is the canonical independent development destination under owner-approved governance.
- Tyr-Library: versioned shared Java/Minecraft infrastructure, narrow contracts and optional adapters.
- Tyr-Progression: reusable progression engine; pack-specific Paths, trees and balance remain in packs. Migration managed separately by owner direction; do not claim or disrupt its workstream.
- Tyr-Economy: reusable economic services and provider integrations; pack-specific prices, currencies, shops and EMC policy stay in packs. Standalone refactor managed by the Economy workstream.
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

## Standalone CI infrastructure (owner-approved, 2026-12-01)

Shared workflow [.github/workflows/standalone-module-ci.yml](https://github.com/heatwaveqc/Tyr-Development-Standards/blob/a7d47e9fabad6511c7e1958d24a6c1c1f7a18d22/.github/workflows/standalone-module-ci.yml) merged via [#19](https://github.com/heatwaveqc/Tyr-Development-Standards/pull/19) at 31b5e2b1e5b0e436daf557dcebdf2098fd16d5c1. Track [#18](https://github.com/heatwaveqc/Tyr-Development-Standards/issues/18). All five compatible repositories now have PR/main/manual read-only CI and no one-time extraction caller on main. Java 21; preserve original Gradle 8.14.3 (Library) or 9.2.1 (other four); exact prospective checkout, check jar, nonempty passing JUnit, native JAR identity/metadata/notices, SHA-256 provenance and test XML/receipt artifact (30-day retention, no binary upload). Actual PR candidate checks passed in all five; exact merge trees and ordered ancestry verified. Artifact metadata verified via API; binary receipt content not retrieved independently. No branch protection enforcement claimed.

| Product | Merged CI PR | Candidate run | First main run (snapshot) |
|---|---|---|---|
| Garden | [#5](https://github.com/heatwaveqc/Garden-of-Friendship/pull/5) | [46748979880](https://github.com/heatwaveqc/Garden-of-Friendship/actions/runs/46748979880) PASS | [46749667584](https://github.com/heatwaveqc/Garden-of-Friendship/actions/runs/46749667584) PASS |
| Library | [#7](https://github.com/heatwaveqc/Tyr-Library/pull/7) | [46749178360](https://github.com/heatwaveqc/Tyr-Library/actions/runs/46749178360) PASS | [46749875323](https://github.com/heatwaveqc/Tyr-Library/actions/runs/46749875323) PASS |
| Traders | [#5](https://github.com/heatwaveqc/Traders-Vengeance/pull/5) | [46749209066](https://github.com/heatwaveqc/Traders-Vengeance/actions/runs/46749209066) PASS | [46749886997](https://github.com/heatwaveqc/Traders-Vengeance/actions/runs/46749886997) PASS |
| Prefab | [#5](https://github.com/heatwaveqc/Tyr-Prefab/pull/5) | [46749377612](https://github.com/heatwaveqc/Tyr-Prefab/actions/runs/46749377612) PASS | [46749965391](https://github.com/heatwaveqc/Tyr-Prefab/actions/runs/46749965391) PASS |
| Utilities | [#5](https://github.com/heatwaveqc/Tyr-Utilities/pull/5) | [46749436559](https://github.com/heatwaveqc/Tyr-Utilities/actions/runs/46749436559) PASS | [46750064296](https://github.com/heatwaveqc/Tyr-Utilities/actions/runs/46750064296) PASS |

Retained product-specific checks: Trader natural-spawn Mixin, summon exemption and goal deduplication; Prefab pinned native dependency and isolated nbtlib conversion fixtures (full TMM catalog generation remains pack-side); Utilities offline checks and exact SHA512-pinned Tectonic/Lithostitched/Infinity Cave registry/mixin controls. Library ownership documentation is in [#5](https://github.com/heatwaveqc/Tyr-Library/pull/5), now under owner-delegated ecosystem integration manager ownership; merge after fresh candidate checks.

Economy CI remains a separate dependency gate. Imported build.gradle requires `-PtmmCompileModsDir` with 31 named JARs plus provider closure; existing `tools/fetch_compile_classpath.py` expects donor Packwiz pack.toml/index.toml/mods paths and verifies hashes. Candidate approach: reuse exact frozen donor locks in a read-only isolated preflight, no bundled upstream JARs or mutable pins, then verify actual compile and tests. Reconcile ownership/extraction via [Tyr-Economy #4](https://github.com/heatwaveqc/Tyr-Economy/issues/4), retain existing TMM PR writers. No CI-green claim or refactor initiated.

Next: shared artifact and release infrastructure; Economy and Progression remain with their respective writers, and TMM consumer integration remains with its integration manager. Before any consumer cutover, review licenses/assets, adopt versioned artifacts with immutable provenance and rollback pins, generalize pack-specific content and obtain runtime/release approval. No donor retirement, gameplay acceptance, source cutover or binary distribution implied. Progression is separately managed.

## Proposed Library Extraction Test
Complement the existing Extension Test: can at least two actual products reuse a mechanism without copying it, depending on one another, or importing unrelated services? Demonstrate real consumer requirements, dependency direction, a narrow versioned contract, independently testable behavior, lifecycle and failure isolation, compatibility and a concrete migration/rollback path. Prefer a small module with two demonstrated consumers; do not extract merely similar code or speculative frameworks. Record evidence and exceptions. This is a proposed universal engineering rule, not yet an adopted standard.


## Governance
Owner delegated destination integration authority over new product repositories on 2026-12-01; local AGENTS files record it. Specific central governance and infrastructure merges authorized by the owner on 2026-12-01; no general donor, publication, destructive-action or full build authorization. Preserve existing workstream ownership and acceptance evidence. Use GitHub issues/PRs as canonical records, shared pinned routes, exact SHA and dependency links. Status label administration remains unverified; use exact textual fallback until reconciled. No new scheduled agents or branch protections implied.
