# Minecraft registry index — interchange standard v1

Owner direction 2026-11-29. Applies to every adopting Minecraft pack (not specific to TMM, TMT or TMC). This is an evidence/index contract, not authorization to build, launch Minecraft, change gameplay or install an exporter.

## Purpose and authority

Reuse existing registry capture and audit infrastructure. A survey describes one exact installed snapshot and its effective configuration, not the desired mod manifest. Preserve raw observations, make cross-mod queries cheap, and expose small text files usable through remote repository connectors. The normalized SQLite database is the lossless query layer; generated JSON projections are the portable discovery layer. Never make hand-edited projections independent sources of truth. Provider-specific interpretation can be extended without changing the common identity model.

## Layout

Use `registry/` at the consuming repository root, or a documented local equivalent whose location is linked from its AGENTS.md. Keep one current published index manifest and immutable previous snapshot locators. Suggested logical layout:

```
registry/
  manifest.json
  registry.sqlite                  # may be external artifact, see below
  by_mod/<namespace>/manifest.json
  by_mod/<namespace>/<registry-kind>-0001.json
  by_capability/<capability>/manifest.json
  by_capability/<capability>/0001.json
  diffs/<previous-snapshot>--<current-snapshot>/manifest.json
  README.md
```

Small one-shard namespaces/capabilities may use the same directory layout. Manifest is the entry point and lists exact relative paths, record counts, coverage, byte lengths and SHA-256 for every published shard or artifact; nested manifests may carry detailed shard listings. Do not require reading a single monolithic catalog to discover shards. Cap UTF-8 JSON shards at 100 KiB (target <=64 KiB) and 250 records, whichever occurs first. Split verbose record payloads into separately indexed fragments; do not truncate evidence silently. Deterministic lexical ordering by registry kind, canonical ID, variant key, then stable evidence ID; stable shard names within a snapshot. Use UTF-8, LF and reproducible JSON serialization. Keep only compact generated projections in Git if raw data size or licensing warrants external storage. Link raw SQLite and source capture by immutable accessible artifact locator, bytes/hash and retention; do not rely on an expiring artifact as the only surviving evidence. Do not commit distributed mod binaries, private save/player data, full logs, secrets or absolute machine paths.

## Snapshot manifest (required fields)

- schema_version (integer 1), snapshot_id (unique immutable string), pack_id, capture_time_utc (ISO 8601), source_commit (full SHA or null with reason), installed_build_id, minecraft_version, loader/version, java_version, mappings where applicable.
- capture_method and exporter revision; exact installed artifact inventory with mod IDs, versions, SHA-256 (or recorded available hash algorithm/digest and reason), side, and file basename; one JAR may own multiple mod IDs/namespaces, and namespace is not a reliable owning-mod inference.
- effective config/datapack/resource fingerprints and order where available; missing inputs explicitly recorded. Distinguish installed from selected/pinned-only; never report pins as runtime presence.
- previous_snapshot_id/locator or null, per-domain/provider coverage counts and state (complete, partial, not_available, not_applicable), known omissions, artifact and index directory descriptors, schema compatibility. An unavailable field is null with evidence/coverage reason, not false or zero.

## Normalized query layer

SQLite tables (names are normative logical interfaces; implementation may add normalized tables/views):
- snapshots(snapshot_id PK, metadata_json); artifacts(snapshot_id, artifact_id, hashes, version, side); artifact_mods(snapshot_id, artifact_id, mod_id, namespace where known).
- entries(snapshot_id, registry_kind, registry_id, variant_key, owner_mod_id nullable, display_name nullable, properties_json, evidence_state); unique composite identity (snapshot_id, registry_kind, registry_id, variant_key). Use empty variant_key for base entry; component-dependent variants get stable canonical component fingerprint, never pretend every possible variant was enumerated.
- tags(snapshot_id, registry_kind, tag_id, entry_id, effective_membership, evidence_id); preserve resolved members and raw/nested/optional definitions separately.
- relations(snapshot_id, source identity, relation_kind, target identity or external reference, properties_json, evidence_id), e.g. recipe ingredient/output, loot reference, material, slot, attribute, provider ownership.
- evidence(evidence_id PK, snapshot_id, kind, artifact_id nullable, source_locator, symbol/path, source_revision/hash, detail_json); entry_evidence and relation_evidence linking observations/claims.
- capabilities(snapshot_id, capability_id, entry identity or provider_id, classification, evidence_id, details_json). Classifications: positive, negative, unknown, not_applicable. Negative requires a defined examined scope; do not confuse omitted row with negative.

Use primary/foreign keys, indexes for registry_id, registry_kind, mod/namespace, tags and capability lookups. Canonical JSON fields store full native components and unmodeled attributes without dropping unknown types; use explicit units, numbers and booleans. Record source claims at field level where mixed evidence matters. Keep raw capture or lossless references for values that cannot be represented directly. Include a schema migration/version note for incompatible changes; never silently reinterpret old files.

## JSON projections

Every shard envelope includes schema_version, snapshot_id, index_kind (mod or capability), index_id, shard_number, record_count, records. Common record shape: registry_kind, id (namespaced canonical registry ID), variant_key, owner_mod_id (nullable), display_name (nullable), properties (typed JSON), evidence_state, evidence (one or more compact locators, or explicit unknown reason). Capability rows also include capability_id, classification, rationale, scope and optional provider_id for non-item observations. For provider-only claims, registry_kind/id may be null, but provider_id must be present. Include compact references to expanded evidence if needed. Never invent IDs from localized names.

Evidence states: runtime_observed (existing exact build export), effective_data (resolved loaded data/config evidence), pinned_binary (exact hash-verified JAR static evidence), pinned_source (matching revision with verified version association), source_candidate (unverified match), inferred, unknown. Record capture/source identity and scope on every claim; source-only evidence is not gameplay acceptance. Distinguish negative evidence from unknown. Projection records must resolve back to normalized identities and evidence or explicit unknown reason.

## Required coverage targets

Capture items/blocks, tags, default components (including damageability/max durability, food, equipment slot, modifiers, tool/armor material or tier where proven), enchantments and attributes, entities, fluids, damage types, effects, biomes, dimensions and structures, recipes, loot tables and their references, Curios or equivalent slots where installed. Capture registry values and relevant effective datapack overrides where available. Data availability differs by loader/version: partial coverage is valid when explicit. Native behavior not represented in registries (e.g. Luck consumption, spell resource semantics, custom item wear) requires separately identified source/bytecode analysis, not fabricated from names or recipes.

Baseline capability indexes, when applicable: gold_equipment, netherite_equipment, damageable_items, armor_materials, tool_tiers, food_properties, curio_slots, enchantments, attributes, entity_types, damage_types, fluids, structures, luck_consumers. Extend with namespaced pack-specific capability IDs as needed; shared categories remain pack-neutral. Material classification requires native tier/material/verified component or equivalent evidence; a gold ingredient, label or texture alone is not proof. Luck classification requires an actual consumer/formula or effective table using Luck, not merely a passed context or a named enchantment. Classify custom resource stores separately from durability. Do not grant gameplay eligibility just because the index lists a capability.

## Refresh and verification

Generate from the most recent authorized existing capture; if offline inputs are incomplete, publish explicitly partial evidence. Refresh after each newly available authorized test build, not by independently starting a game/build. Use incremental processing where useful, but invalidate affected analyses on artifact/config/data/exporter change. Produce added/removed/changed entry and capability diffs against prior compatible snapshot; distinguish coverage loss from removal, and incompatible schemas from meaningful changes. Stage outputs atomically and only advance the current manifest after validation; preserve previous snapshot locators. A build may have an unavailable index, explicitly recorded rather than silently pointing at older data.

Acceptance: repeat generation from identical inputs yields equal logical records and deterministic JSON checksums; SQLite integrity/foreign-key checks pass; manifest checksums/counts/paths and shard limits verify; JSON row identities/evidence reconcile to SQLite; round-trip sample records incl component variants, nested tags, missing/unknown and positive/negative capabilities; diff fixtures cover added/removed/changed/coverage loss. Record exact inputs, commands/results and limitations. No Minecraft launch or full pack assembly required for these checks. Implement reusable pipeline and document invocation/query examples through normal reviewed PRs. Repository-specific QA and release gates still apply.

## Agent consumption

Start at consuming repo's registry/manifest.json (or local documented locator). Check snapshot/build match and coverage before relying on absence. Read only the matching mod/capability manifest and selected shards; local agents can query SQLite instead. Cite snapshot plus evidence paths. If index is missing or stale, inspect exact primary evidence or record the gap; do not request a fresh game launch by default. Reuse indexes for research, QA, compatibility, progression, recipes, economy and quests. Evidence and design approval remain separate.

## Private research warehouse and Type A test handoff (owner decision 2026-11-29)

For every Tyr Minecraft pack, use its designated private Google Drive folder as the shared binary research warehouse, not Git history and not a single local agent's filesystem. The QA/Codex operator is the data producer; all authorized development agents should be able to retrieve and query the evidence independently.

- **Pinned JAR retrieval (owner direction 2026-12-05):** Inspect the designated pack's private Drive folder directly using its known folder ID/locator; enumerate its contents, following pagination and relevant subfolders or inventory locators. A failed global or folder-filtered filename search is not evidence that an artifact is absent. Verify direct folder contents and the requested artifact's exact pin (including available size/hash evidence) before requesting a replacement from the owner. If direct enumeration or download is unavailable or incomplete, report the access/retrieval limitation separately from confirmed absence; do not infer absence or substitute an unverified JAR.
- At **every Codex Type A test cycle for a pack**, reconcile the actual tested/installed JAR inventory against that pack's Drive warehouse, including first-party modules and third-party dependencies. Upload missing or changed JARs using exact installed bytes, retain unchanged matching files without reupload, verify names, byte lengths and SHA-256, and publish a build-specific inventory with Drive locators. Record any stale/missing/failed/oversize artifacts explicitly; never claim a pin alone proves installation. Do not delete older snapshot evidence or change sharing permissions. Use existing private pack folder mappings, or obtain/record the correct owner-approved destination if unavailable. Never mix pack inventories.
- Use a ZIP (or equivalent lossless compression) containing the full SQLite database for each newly generated or refreshed authorized capture. Keep the raw database locally if useful; publish the compressed snapshot to the same pack's private Drive warehouse. Preserve build ID, capture timestamp, schema, archive and uncompressed size/hash, and immutable snapshot locator in the manifest. On every Type A cycle verify that the current registry snapshot matches the tested build or clearly mark it stale/partial; do not start a new game or build simply to refresh it. When unchanged, reuse the verified snapshot. Advance the current pointer only after successful validation.
- Private owner Drive storage does not require stripping ordinary mod resource/config evidence solely for public redistribution concerns. Never upload credentials, tokens, private player/save data or unrelated personal information; inspect evidence scope and honor licensing and existing sharing restrictions. Do not put raw archives, mod JARs or full SQLite files in Git. Git retains compact indexes, schemas, scripts, manifests/locators, findings and review history. Keep Drive access private; do not create public links or expose authentication credentials to CI.
- Research agents: resolve the exact snapshot from the repository manifest, retrieve the ZIP through the authenticated Drive connector, materialize in the temporary execution environment, verify archive contents and uncompressed digest, open SQLite read-only and run scoped SQL. Cite build and source/evidence identity. Connector download limits apply per file (observed 256 MiB on 2026-11-29); use lossless split archives with ordered part hashes if necessary and verify reconstruction. If retrieval fails, use compact indexes or request narrowly scoped evidence; report missing coverage, not negatives.
- Pilot evidence: TMM build `2fb5d1cf11fb7c6e2ccaec5824c36698888ef956`; 573,648,896-byte SQLite, SHA-256 `e4567509b4485080d858a6a602334303ec973526b653dab830d6540fe4087798`; uncompressed download rejected HTTP 413, 137,673,782-byte ZIP retrieved successfully into the execution environment, verified digest and read-only SQL query on `dragonsurvival:treasure_end`; 120,067 runtime rows. This validates the access path, not future capture completeness or GitHub Actions access.

Codex records the warehouse refresh/verification outcome in the Type A report even when the test itself does not require a new runtime capture. No new test/build authorization, automatic game launch, public distribution, or cross-pack credential access follows from this instruction.
