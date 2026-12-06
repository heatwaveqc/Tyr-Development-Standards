# Repository-local native integration (#103)

Shared exact-current implementation for the 13 first-party Minecraft products
listed in issue #103. The existing Standards #48 pilot is preserved at its
accepted immutable pin. No new App, PAT, cross-repository write access or
external service. Non-Minecraft repositories and the neutral template are
not activation targets.

## Schema 2 production installation (current)

Use `schema: 2` and `production_policy: {"schema": 1, "kind": "module", "excluded_paths": []}` in the trusted native config (kind `pack` for TMM, `standards` for the self-consumer). Remove `allowed_paths`; use `scope: production-v1` instead of `paths` in the generated ordinary coverage policy. All existing/new ordinary product paths, modifications, renames and deletions are eligible after technical review and an exact bounded authenticated grant. Central `integration_production.py` owns sensitive-path and QA classification. No per-file or per-issue infrastructure edits. Narrow local exclusions cannot exclude all source/config/build inputs. Candidate text cannot authorize itself or waive native checks.

QA combines applicable trusted profiles plus optional bounded handoff `qa` additions. The schema-2 consumer does not require a static integration-qa.json. Generator `--qa` may receive `{}` as a compatibility input; it emits that legacy file only for schema 1. Native Git tree evidence rejects symlinks, gitlinks, unsupported modes and incomplete inventory. Same-file queued changes are not categorical holds: exact current candidate CI and the integrator's bound semantic review remain mandatory. Actual native conflicts/stale candidates still hold.

`native_profile.nonrequired_skipped` may declare reviewed *nonrequired* skipped job names by workflow (TMM verify.yml: loader-server and modded-server). Full actual job inventory and skipped status are corroborated. Such a job cannot also be a required gate; successful/failed/unexpected smoke execution holds. No required context or game-boot guard is weakened.

Use the same existing generator and thin trusted callers at the reviewed immutable production source pin recorded in #103. Legacy schema 1 remains supported; do not silently widen old grants. Grant policy digest changes require fresh grants. Owner decision 2026-12-06 (#48/#103): clean queued target advancement is now an active rollout objective, not deferred policy. Retain `allow_clean_advance: false` only on installed profiles without compatible verified implementation/native CI association; this is a technical limitation, not a permanent prohibition. Reuse existing proof/controller code and authenticated explicit advancement grants; enable via reviewed local adoption only after hosted native required-check acceptance, with the minimum necessary authorized permissions. Do not substitute dispatch-only green where GitHub does not recognize the required context, introduce credentials to work around native enforcement, or silently change existing grants. Exact-current production merges continue during transition.

## Legacy production eligibility transition (owner decision 2026-12-05)

The [continuous integration contract](../workflows/continuous-integration.md) requires risk-based default eligibility. The schema 1 exact-file, static QA-map, disjoint-only and advancement-disabled instructions below describe the currently pinned legacy implementation, not the desired production policy. Retain its enforced limits until #48 implements and verifies the compatible shared replacement and #103 coordinates immutable local adoption. Do not edit path lists or flags to simulate unsupported behavior, relax actual required contexts, or add credentials to work around CI. New production adoption should prioritize the replacement profile as soon as verified; retain existing exact-current automation during transition.

Replacement acceptance: ordinary existing and newly created production paths are eligible without infrastructure edits; sensitive control paths remain excluded; clean same-file changes with documented semantic compatibility and exact CI are supported; actual conflicts and ambiguous paths hold; mechanical advancement preserves bounded authorization and proves current required CI; reusable QA profiles plus feature-specific additions retain coverage; one authoritative source produces any required legacy config projections; bounded known-infrastructure retry never retries uncertain writes or failed tests. Record regression tests, hosted native acceptance and immutable pin per consumer. Distinguish temporary legacy exclusions from genuine risk exceptions.

## Installation inputs and owners

Start from current local AGENTS and live Standards governance. The local
integrator owns source adoption and exact review; Codex/authorized admin
owns settings inventory, any authorized configuration changes and verified
readback. Do not copy Standards #48 or any sibling issue ID. Verify the local
native repository numeric ID, default branch, intended integration target,
control issue number and numeric ID, actual workflow file/ID/blob, exact
required contexts and app IDs, and ordered required steps from successful
ordinary PR runs. Check reusable workflow visibility/Actions allowlist.
Retain stricter local gates. Unsupported protection shapes remain manual.

- Local `.github/native-clean.json`: schema 1; mode initially `shadow`;
  repository/target, tooling_sha, caller `native-clean.yml`, candidate_workflow_blob
  (first gate's blob), allowed_paths (explicit exact approved file paths,
  not glob/prefix grants), integrator_ids, authorization, baseline, ledger
  and literal `allow_clean_advance: false`. Use local issue-comment
  authorization and the same local issue number/ID in ledger and policy.
  Ledger writer is github-actions[bot] numeric ID 41898282 with app 15368.
  Set approved human integrator IDs and permitted comment transport IDs
  from live local authority, never from a guessed identity. Use actual
  ruleset ID, verified UTC timestamp, local evidence link, no_bypass true
  and exact four rule definitions (deletion/non-fast-forward/PR/required
  status checks); native protections must match live readback. No automatic
  merge of .github, AGENTS, infrastructure or settings mirror changes.
- Additional `native_profile` object: `repository_id` and nonempty
  `gates` array (maximum 16). Each gate has workflow filename, workflow_id,
  workflow_blob, context, app_id (15368), required_steps (ordered real
  hosted job names), identity_format. Use `module-commit-v1` for the
  existing standalone module gate's exact commit/tree/parents log;
  `checkout-v1` for reviewed auxiliary checkout/test jobs (first step
  actual checkout, exact checkout commit log plus native parents/tree);
  `candidate-v1` for existing gates emitting candidate/base/head/tree.
  Unknown gate forms require reviewed support, never a guessed equivalent.
  Multiple required jobs in one workflow share exact workflow/run/attempt/
  suite; separate workflows each supply their own exact native receipt.
  All must bind the same head/base/candidate/tree.
- Local integration policy: preserve the existing schema; target must be
  in targets and candidate_targets; ledger_issue is local, distinct from
  dashboard_issue. ordinary_policy[target].paths must equal allowed_paths;
  workflows maps each gate filename to reviewed blob, ordered jobs and
  empty allowed_skipped. Other local policy fields remain required.
- Local `.github/integration-qa.json` maps each acceptance issue key
  (e.g. "#12") to a bounded explicit array of QA obligations (empty only
  when reviewed not applicable). Missing obligations block automatic merge.
- Local `docs/repository-settings.md`: canonical verified nonsecret
  mirror; include `repository.allow_merge_commit` literal true with
  administrator evidence. Repository Actions variable
  `TYR_NATIVE_INTEGRATION_ENABLED`: unset or string "false" during Shadow;
  string "true" only for reviewed native activation, and mirror exact live
  readback under `actions.variable.TYR_NATIVE_INTEGRATION_ENABLED`.
  No secrets or release settings are needed or modified. Native mode,
  runtime variable and reviewed mirror must agree. Revocation remains
  possible after merge opt-in is disabled.

### Existing required module success wrapper

Some adopted module callers still enforce the native `compile-and-test`
context, a one-step `needs: module` wrapper over the exact candidate
`module / verify` job. Preserve the actual protected context rather than
rename or weaken it to fit the controller. In this specific reviewed
composition, declare two gates in the same immutable `module-ci.yml`
workflow: the real `module / verify` gate with `identity_format:
module-commit-v1` and explicit JSON boolean `required: false`; the
`compile-and-test` gate with `identity_format: module-success-wrapper-v1`,
`required: true`, and `required_steps: ["Require successful shared module verification"]`.
Both use the same workflow ID/blob and Actions app. Review the exact
caller source: wrapper uses `needs: module`, `if: always()`, and
`MODULE_RESULT: ${{ needs.module.result }}` to run
`test "$MODULE_RESULT" = success`. The actual module job must retain
checkout, toolchain selection, compilation, tests, artifact provenance and
its reviewed ordered steps. The native ruleset baseline contains only the
actual required check (wrapper); ordinary policy jobs contains both.
An evidence-only module is mandatory, never skipped/optional. No other
evidence-only or wrapper shape is accepted. Both jobs must have successful
native checks bound to the same run, attempt, suite, immutable workflow and
exact candidate; actual module log must establish checkout and commit/tree/
parents, wrapper log must corroborate the command and successful dependency
result. Neither receipt alone can authorize a merge. Any change in actual
required rules, job shape, pin or permissions requires reviewed
reconciliation. The default for all other gates remains `required: true`.

## Deterministic generation

For every consumer workflow edit or pin adoption, reconcile the actual candidate Git workflow blob, `native-clean*.json` primary and every native gate workflow blob, and the matching `integration-policy*.json` ordinary-policy workflow blob in one PR. Run the existing pinned generator against the exact proposed configuration and policy before protected integration; its profile validation rejects stale projections even when ordinary build CI is green. Compare each generated binding with the actual candidate workflow blob from Git (the generator does not inspect the consumer tree). Record the validation/readback in the PR, then require a successful authenticated read-only controller observation after integration before issuing any new grant. This uses the existing generator and controller, not a new workflow or authority gate. Cache rollout #116 missed the policy projection in all seven standalone consumers; the existing fail-closed behavior was correct.

Set `REVIEWED_TOOLING_SHA` to the exact correction source SHA recorded in #103, and check out that immutable revision. From that checkout, supply local
reviewed config, full policy, QA map, settings Markdown and workflow names
JSON (filename -> actual Actions workflow display name). The generator
validates and writes only a NEW output directory; no GitHub API calls,
settings mutations, branch writes, builds or dispatches:

```sh
python3 scripts/provision_native_integration.py \
  --config local-native.json --policy local-policy.json --qa local-qa.json \
  --settings-mirror local-settings.md --workflow-names workflow-names.json \
  --tooling-sha "$REVIEWED_TOOLING_SHA" --output staged-native
```

Historical initial adoption source: cdcb79e1dbd68929de0bd49c0c6af2f55e9be8f4 (superseded for consumer startup by the operation-specific correction under #103). Use the exact reviewed correction source SHA from the rollout ledger for new installations and upgrades; use that same SHA for the generator, all three reusable entry points, and config tooling_sha. The three single-job workflows are reusable-native-observe.yml (read-only), reusable-native-execute.yml (bounded native execution), and reusable-native-revoke.yml (revocation only). Each caller grants only its corresponding job permissions. No common write ceiling and no arbitrary operation input in the reusable entry points. The trusted pre-tooling guard checks the committed operation-to-workflow mapping and all three immutable pins before checkout. Preserve the #48 pilot and existing local required checks. Compare
generated .github files with the consumer's existing files; integrate
through its normal protected review. Do not overwrite unrelated queue,
release, build or publication workflows. The generated caller binds local
repository/default branch/issue IDs and workflow names to the immutable
shared workflow and tooling SHA. Each reusable workflow verifies committed
caller/config pins before checking out executable tooling. The three
entry points have distinct permissions: observe read-only; execute contents,
pull-requests and issues write plus actions/checks read; revoke issues
write plus contents/actions read. No actions write or branch advancement.
Only repository-local token, no secrets: inherit. One shared job
concurrency group per repository (one configured target), cancel false;
schedules are best effort, not a FIFO guarantee.

## Triggers and acceptance

Daily fallback 07:17 UTC; ordinary same-repo PR CI completion, authenticated
control issue refresh/execute comment and manual workflow_dispatch operation
observe/execute/revoke. Revocation fallback at minutes 5 and 35 UTC.
Mode and variable disabled route daily/CI observations to read-only.
Wakeups are not grants. Use the existing exact grant, refresh/execute and
revocation command schemas in integration-native-clean.md and substitute
actual repository/target/issue IDs. Binding digest includes effective
configuration and reviewed mirror receipt; obtain from observed exact
snapshot and fresh independent review. No permission to reuse prior grant,
retry an ambiguous write, or advance stale head. For changed gate/settings
policy, revoke/resolve any prior attempt first. Exact file allowlist and
collision checks still apply; new files outside the reviewed list are
manual exceptions until explicit local scope review. No automatic scope
expansion.

Per-repository normal installation verification (not another extended pilot):
1. Admin documents actual local settings and authority, checks reusable
   workflow accessibility; local integrator installs shadow config/caller
   with immutable pin and disabled variable, via protected review.
2. Read-only startup/protection/ledger and actual ordinary candidate receipts
   verified; missing-grant and stale/failure holds observed. No writer.
3. Review harmless exact-current fixture; integrate reviewed native-mode
   config and verified true variable/mirror in coordinated local adoption.
   Fresh exact grant and ordinary PR CI for fixture; verify native protected
   merge, exact tree/ordered parents, authenticated before/after, green
   controller output. Record actual hosted run and artifact-independent
   native result; no gameplay build or publication.
4. Replay proves no duplicate write; revoke exact grant and independently
   verify direct 404 and complete matching inventory. Preserve historical
   records and remove no unrelated comments. If any step holds, record
   exact cause and local owner/next action in existing standards-review issue.
5. Record immutable pin, settings readback, runtime acceptance and measure
   stale/path-scope/overlap/CI/authorization/QA interventions separately.
   Do not claim the 80% target or successful rollout merely from unit tests.
   Library is the priority early adopter; other eligible repositories can
   install independently. Bootstrap/concept repos without reviewed gates
   or local authority stay inactive. Template onboarding points to this
   generator, not an activated or inherited consumer identity.

No source-side tests can establish reusable-workflow visibility,
hosted runner context, live effective rules or local grant authentication
in an uninstalled repository. Those remain explicit downstream acceptance
gates. Existing #48 cadence/closure belongs to Standards integrator.

## Initial observed standalone gate inventory

These are observed workflow blobs and job identities from successful hosted runs at the time of #103 coding, not substitutes for installation-time live readback. Library first: module-ci.yml workflow 437549996, blob fd36ed323e9c96966c667895b7948a31c64629aa, run 47025918101, context module / verify. Traders workflow 437550155/blob f95d93f159184c16839b8bdbe73bc2ecc797e337/run 47018505133 adds natural-spawn-static; Prefab workflow 437550894/blob 6763d78cf33d2bb713c76b0a91f14fc7c85e725c/run 46808120157 adds converter-fixtures; Utilities workflow 437551179/blob 3b425e92bf7fd09c4c7350b384f2e44cf77601f5/run 47013452489 adds tectonic-registry-check. Actual Traders PR #11 run 47016619614/job143947563461 corroborates auxiliary full candidate checkout logs. Use actual local workflow job step names and latest reviewed blob/ID. Do not assume current effective required checks from successful jobs alone.

## Multiple permanent TMM targets

TMM may install trusted `native-clean-main`, `native-clean-integration`, `native-clean-progression` and `native-clean-art` callers on default main. The literal reviewed `profile_key` selects only matching suffixed native config and integration policy files; it cannot select arbitrary paths or repositories. Target bindings are main, test/full-integration, dev/progression and dev/art respectively. The generator validates kind pack, exact target, local numeric identities and target-specific ledger/baseline. Each target has a distinct serialization group. Default callers in standalone modules remain unchanged.

A gate may enumerate `allowed_skipped_steps` for named reviewed conditional steps that do not apply to the target. These names cannot overlap mandatory required steps. Actual run/job/step inventory and immutable workflow blob remain verified; an undeclared skipped step or any skipped mandatory step holds. This permits existing dormant smoke/infrastructure branches without weakening ordinary quick checks or authorizing a game boot.

Module main-CI recovery supports additional mandatory auxiliary workflows: it dispatches only the pinned module-ci workflow after authenticated integration, while native merge receipts still require every configured protection gate. It never launches auxiliary game/pack jobs.

### Change-aware standalone module evidence (#129)

Only callers pinning the reviewed change-aware reusable module workflow may use `module-scope-v1` for the existing `module / verify` job (including the evidence-only job behind the required wrapper). The exact required ordered steps are `Checkout exact candidate`, `Verify checkout and toolchain selection`, and `Classify exact candidate and verify full baseline`. The exact allowed-skipped step inventory is defined by `SCOPE_MARKDOWN + SCOPE_FULL + SCOPE_POST` in `scripts/integration_native_profile.py`; the controller corroborates that either the complete full lane or the complete Markdown receipt lane ran successfully, and the other lane was skipped. All common steps, exact Git identity, job inventory, native success, workflow binding, and authorization remain mandatory. Partial/both/skipped/missing lanes fail closed. Other gates retain their original step contract. Update both the trusted native caller's tooling pin and config, and the candidate workflow blob projections, release/dispatch CI pin and local docs, in the same adoption PR; preserve release full-main evidence and explicit sensitive authorization. Do not repin or weaken unrelated pack gates.

### Resource scope v2 (#129)

Resource-aware callers use `module-scope-v2` for the existing module job. Required steps remain SCOPE_COMMON; allowed-skipped inventory is SCOPE_MARKDOWN + SCOPE_FULL + SCOPE_RESOURCE + SCOPE_POST. Exactly one complete lane must succeed: Markdown; full (setup/build/diagnostics/full archive evidence); resource (setup/build/diagnostics/resource evidence). The other lane-specific receipt steps must be skipped. Legacy module-scope-v1 remains supported with its original pinned workflow. Adopt the compatible release and dispatch verifier that rejects resource evidence for staging. Preserve independent native gates and sensitive authorization.
