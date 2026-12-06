# Agent bootstrap
Shared repository: heatwaveqc/Tyr-Development-Standards
Governance ref: main (resolve full SHA at session startup)
Profile: REPLACE_WITH_PROFILE_OR_NONE

Resolve current shared main SHA at startup; read AGENTS.md and applicable routes at that exact snapshot plus local instructions. Recheck before mutations/build decisions, scope changes and handoff; reload at a safe transaction boundary. Follow workflows/adoption.md for downstream review. If unavailable stop affected mutations. Keep executable tooling and software artifact pins immutable.

Resolve this repository's current `main` SHA and read its root AGENTS.md and normative local routes there, even when developing on another branch. General policy belongs in Standards; keep only local contracts, domain policy and stricter gates here. Non-main instruction copies are non-authoritative; correct stale copies during ordinary reconciliation. Proposed instruction changes require reviewed PRs to main and are not active until merged. Recheck both main snapshots at safe boundaries; stop affected mutations if either is unavailable. No dedicated pointer-identity audit is required.

Read the local `docs/repository-settings.md` for mirrored nonsecret settings that ordinary readers cannot access; authorized settings administrators (including Codex) reconcile it after actual readback under the shared repository-settings contract. Do not copy secret values or override live contradictions.

## Local contract
- Purpose and scope:
- Local design/instruction paths:
- Writers and integration authority:
- Permanent branches and targets:
- Quick checks:
- Build/runtime/release authorization:
- Owner-approved exceptions:

## Product integration onboarding

For an explicitly authorized real Minecraft product, use the current [shared production installation contract](https://github.com/heatwaveqc/Tyr-Development-Standards/blob/main/docs/integration-consumer-installation.md), verified local numeric identities/protection and reviewed immutable tooling. Schema2 defaults ordinary reviewed new/existing files to central risk and QA profiles; do not start with fixture-only allowlists or per-issue QA maps. Configure local control/ledger, exact mandatory gates, thin caller and current settings mirror through a reviewed PR before activation. For an owner-approved activated product, explicitly record the accountable coding agent's ordinary own-scope integration delegation under #103 (critical review, synchronized handoff and trusted binding, bounded grant even while CI is pending, exact successful CI before protected execution/readback and serialized target coordination); keep sensitive scope and exceptions with the integrator. Do not inherit authority from this neutral template. This neutral bootstrap supplies no product identity, grant, native opt-in, release enablement or inherited authority.
