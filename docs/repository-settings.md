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
