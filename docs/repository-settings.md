# Existing standalone repository settings

Owner-local administration only. The connector and ordinary Actions token cannot safely perform repository administrator settings changes. Use GitHub CLI authenticated locally as heatwaveqc; never send tokens to a chat or put them in workflow secrets for this task.

From a checked-out Development Standards repository:
```powershell
python scripts/provision_repository_settings.py
python scripts/provision_repository_settings.py --apply
```

The first command is read-only. The second re-plans, prints exact operations and requires typing APPLY. Use repeated `--repo Tyr-Library` / `--repo Tyr-Utilities` etc. to limit the batch. The explicit allowlist contains Garden, Library, Traders, Prefab and Utilities; no modpack, Economy, Progression, concepts, template or standards changes. Reads the live owner-configured template's Protect Main and Actions policy, adds actual product-specific always-run checks from successful exact-main GitHub Actions evidence, creates missing standard status labels (using template colors if present; neutral fallback otherwise), preserves existing labels. Does not change auto-delete (already enabled), merge policy, release settings, immutability, license, environments, variables, refs, source, permissions of individual workflows or user credentials.

Fails closed on changed template policy, absent required green checks, other/classic rules or divergent selected Actions policy; never overwrite existing rules. Existing matching configurations are no-ops. It intentionally uses separate API calls, not an atomic transaction: an interrupted Actions policy change may require owner review in Settings > Actions > General, and a failed create-only operation requires readback, not blind retries. Inspect actual state after an error. No automatic release, retry, deletion or rollback that would weaken security. Owner must verify that existing local branches/PRs and dependencies permit these settings before applying.

GitHub API reference: https://docs.github.com/en/rest/repos/rules , https://docs.github.com/en/rest/actions/permissions , https://docs.github.com/en/rest/issues/labels .


## Release safeguards (separate from general settings)

Run the companion owner-local script to audit or provision the five existing standalone mods:

```powershell
python scripts/provision_release_settings.py
python scripts/provision_release_settings.py --apply
```

This enables release immutability and creates a missing main-only `tyr-release` deployment environment/branch rule. A new environment has no extra reviewer requirement; existing environment protection rules are preserved, and conflicting branch/tag policies stop for manual review. The immutable-release GET documents 404 for disabled; lack of admin access can also mask state, so the script verifies a successful enabled readback after PUT. It never interprets a denied request as successful configuration. Only established standalone products are included; template, modpacks (including mutable rolling channels), active migrations and concept repos remain excluded. No parallel administrative edits during execution.

The default run does **not** create or change `TYR_RELEASE_ENABLED`. Once the owner has established standing product distribution clearance in a product issue and the exact current source is covered (including reviewed material rights deltas), opt in **one product at a time**, e.g.:

```powershell
python scripts/provision_release_settings.py --repo Tyr-Library --enable-release --rights-issue 11
python scripts/provision_release_settings.py --repo Tyr-Library --enable-release --rights-issue 11 --apply
```

The example does not assert Library issue #11 is complete. The script requires explicit owner attestation of the displayed source SHA, exact green main checks, live main-only environment and immutable-release readback before initial opt-in. This is a one-time administrative safeguard, not recurring per-version rights approval; standing clearance and targeted rights-delta review follow [module releases](module-releases.md#standing-distribution-clearance-owner-decision-2026-12-02). It does not adjudicate copyright or substitute for documented rights clearance. Ordinary security provisioning never enables distribution. Existing true/false values are preserved unless individually authorized. No draft stage or public release is performed; all exact per-version release gates continue to apply.

The script uses GitHub's documented repository immutable-release, deployment environment/branch policy and Actions variable endpoints. All operations are owner-local; no new PAT/secret in CI. If administrative permissions are missing or a partial apply stops, inspect the live settings and repeat the read-only plan before another authorized apply.

## Integration executor configuration baseline (owner decision 2026-12-03)

For each opted-in target, document the actual owner-verified GitHub repository configuration in the existing local settings/authority document or reviewed executor config: target and ruleset/branch protection identity, active enforcement, strict required status contexts and their trusted app/workflow identity, required reviews, no unapproved bypass, non-fast-forward/deletion restrictions, verification date and evidence source. GitHub remains the enforcement authority. An authorized settings change must update/reconcile that baseline and affected executor config before automatic integration resumes. Verify at installation, change, detected inconsistency or incident; use ordinary runner observations where available. Do not require admin-level ruleset visibility on every routine transaction or inject administrative tokens; a missing or contradicted baseline, known drift or absent required check stops automation. No permission/settings change is authorized by this documentation. See the [authorized integration contract](../workflows/continuous-integration.md#authorized-integration-execution-owner-decision-2026-12-03).
