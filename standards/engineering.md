# Engineering

Deliver correct, maintainable and performant software that satisfies its intended requirements. Apply the relevant product profile and local contracts.

Prefer the minimum sufficient implementation, established interfaces and native platform capabilities. Add complexity for actual requirements or material risks, not speculative scenarios. Inspect relevant implementation, dependencies and the [class catalog](../docs/class-catalog.md) before introducing competing mechanisms. Keep ownership and dependency direction coherent.

Verify intended behavior with evidence and proportionate tests; preserve established contracts unless intentionally changing them. Record material architectural decisions and rationale. Resolve routine engineering decisions independently.

## Design intent discovery (owner decision, 2026-12-09)

When unclear intent could materially change the solution, consult established decisions and reason about the purpose. Confirm the inferred rationale or ask a focused open question before committing to the affected design; inference, silence or approval of a different requirement does not establish confirmation. Challenge literal implementations that defeat the purpose, and propose better alternatives with tradeoffs. Obtain owner agreement before materially changing intent.

Record confirmed rationale and material operational objectives as verifiable acceptance constraints in the existing ledger (e.g. work that must not run between scheduled cycles, resource budgets and failure behavior). Test at the relevant composition boundary where practical. Review later slices against original intent. Do not repeatedly question settled rationale or routine decisions; consolidate questions and continue independent approved work.

## Modular extension contract (owner decision, 2026-12-01)

Use cohesive modules, explicit contracts and appropriate composition; prefer extensions that do not require unrelated core edits. Demonstrate extensibility where it is an actual requirement; test changes to public contracts and affected consumers. Do not require speculative extension frameworks or universal extension fixtures.

## Coherent delivery and same-repository tooling adoption (owner decision, 2026-12-04)

Follow [branch lifecycle](../workflows/branch-lifecycle.md) and [adoption](../workflows/adoption.md#same-repository-source-and-adoption).

## Licensing and attribution (owner decision, 2026-12-01)

Original Tyr software defaults to MIT where authorized. Preserve upstream/component licenses, copyright, notices, provenance and prior grants; review rights for source, assets and redistributed dependencies before licensing changes or distribution. Non-code content follows its applicable rights. Existing GPL-covered components retain their terms. Credit AI assistance without asserting legal authorship or imposing extra MIT restrictions. Product distribution enablement and actual release authorization remain separate; see applicable local attribution and release contracts.
