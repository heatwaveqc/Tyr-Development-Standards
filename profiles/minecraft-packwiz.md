# Minecraft Packwiz integration

Apply the general [integration contract](../workflows/continuous-integration.md) and
[Minecraft QA profile](minecraft.md). Distinguish pack intent (pins, manifests,
indexed membership and metadata, ownership) from generated digests. A clean
text merge can still produce an invalid index chain.

## Reviewed lock reconciliation

Use the trusted scripts from the pinned Tyr revision. For an isolated existing
feature checkout with a two-parent merge in progress, resolve actual source
conflicts and stage reviewed canonical bytes first. Run
`python3 /trusted/scripts/reconcile_packwiz_locks.py --merge` to preview and
repeat with `--apply` to write only index.toml and pack.toml. Stage those two
files, inspect the resulting delta, and run the consumer's source validator
and preflight. `--refresh` recomputes a reviewed existing index; it does not
discover files. Do not use either operation to choose mod pins, restore
removed files, add all files in a directory or select manifest ownership.

For native candidate construction, explicitly opt in the approved pack target
with `--packwiz-target` (or policy packwiz_targets). At every member merge,
even a clean text merge, native_packwiz_merge.py verifies parent and final
index chains and all indexed blob bytes, merges membership and non-hash
metadata with actual ancestry, and regenerates deterministic hashes. A private
temporary Git index changes only the two generated locks; no member checkout,
execution, mod download or assembly. Only ordinary lock content conflicts
are eligible. Reject ambiguous ancestry, source/rename/delete/mode conflicts,
invalid parent hashes, missing/nonregular indexed paths, incompatible index
schema or competing semantic settings. Current adapter supports SHA-1 Git
object IDs and Packwiz SHA-256 index hashes, not arbitrary lockfile formats.
Inspect membership deltas and exact index digest from candidate receipts.

Module catalogs, frozen source/provenance and pin ownership are semantic
inputs. Normal consumer preflight, exact-pin checks and required module
tests remain mandatory. Separately authorize assembly, boot, launcher
packaging, gameplay acceptance and publication; source-ready is not runtime-ready.

## Evidence

TMM implemented and tested the worktree and object-only helpers in PRs #974
and #986. The latter verified 846 indexed files in a live conflict rehearsal
and native publication; batch #987 integrated two repairs with 849 indexed
entries and 22/22 source workflows. This demonstrates the mechanism, not
acceptance of another consumer's pack. The second member introduced an offline
CI workflow, and therefore used a separately reviewed connector publication
route. Preserve the same restricted publisher boundary in other projects.

## Connector-only feature repair

The optional [existing feature PR remote repair](../workflows/github-integration-tooling.md#existing-feature-pr-remote-repair)
workflow supports a single draft or non-draft feature. A native object-only
refresh accepts stale digest values but validates both lock schemas, every
indexed regular blob and the complete repaired chain; it never selects new
membership. A subsequent reconcile retains strict valid-parent checks. Local
checkout connectivity is not a prerequisite. Review the exact tree and
receipt; ordinary source/CI and authorization boundaries remain unchanged.
