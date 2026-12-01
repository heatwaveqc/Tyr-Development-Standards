# Tyr ecosystem foundation

Status: repository bootstrap established 2026-12-01; migration and engineering policy extensions proposed for review. This document does not grant new authority.

## Repository ownership
- Tyr-Development-Standards: engineering policy, adoption templates, profiles and reusable development workflows; existing libraries/tyr-library implementation remains canonical temporarily.
- Tyr-Library: versioned shared Java/Minecraft production infrastructure, independently usable narrow modules, optional provider adapters, tests and public contracts.
- Tyr-Progression: reusable declarative progression engine; TMM-specific paths, skill trees and balance remain in pack repositories.
- Dreadlands, Traders-Vengeance, Garden-of-Friendship, Creatures-of-the-Night: standalone product repositories; confirm current source and scope through survey. Tyr-Horror is an existing repository; relationship unresolved. Tyr-Economy proposed but not visible in inventory.
- Too-Much-Magic-Modpack, Too-Much-Tech-Modpack, Too-Much-Chaos: pack-specific recipes, quests, balance, configuration, integration, artifact pins and pack acceptance.

Dependency direction: standards govern all consumers via immutable pins; production library must never depend on product mods; products consume reviewed library releases where needed; packs consume immutable product artifacts. No floating branch dependencies, duplicate active implementations or circular dependencies. Product-specific behavior stays with the product.

## Sequence and gates
1. Finish current Progression refactor (TMM PR #983 and related acceptance); current donor workstream remains authoritative.
2. In parallel, survey actual first-party source, ownership, dependencies, duplication, licenses, state formats, tests and potential consumers. Record exact donor revisions and open work; do not presume services are shared.
3. Propose library module boundaries and migration plan for the existing standards-hosted implementation (including discovery/JEI/EMI adapters from PR #9); preserve provenance and avoid a competing implementation.
4. Migrate the existing library through reviewed history-preserving transfer, scoped CI and independently verified immutable artifacts; update standards discoverability references only after the destination is established. Adopt in actual consumers via reviewed dependency PRs. Extract further services only after evidence and owner-approved scope.
5. Migrate product mods incrementally, with one writer, preserved history and licenses, registry IDs and save/network compatibility, tests and an explicit donor freeze/cutover/rollback plan. Keep existing pack source authoritative until verified transition.
6. Establish independent release pipelines and pack integration using exact artifact version, source commit, digest, dependency matrix, acceptance evidence and rollback pin. No publication, full pack build, or runtime smoke without applicable authorization.

## Proposed Library Extraction Test
Complement the existing Extension Test: can at least two actual products reuse a mechanism without copying it, depending on one another, or importing unrelated services? Demonstrate real consumer requirements, dependency direction, a narrow versioned contract, independently testable behavior, lifecycle and failure isolation, compatibility and a concrete migration/rollback path. Prefer a small module with two demonstrated consumers; do not extract merely similar code or speculative frameworks. Record evidence and exceptions. This is a proposed universal engineering rule, not yet an adopted standard.

## Governance
Use existing shared work-management, branch lifecycle, integration and QA routes; each product's pinned AGENTS.md declares local authority. GitHub issues/PRs are canonical work records. Cross-repository handoffs link exact source/destination issue, PR, revision, owner, dependency order, tests and remaining QA. Do not infer authority from project membership or repository creation. No new scheduled agents or branch protections implied by this document.
