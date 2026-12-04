# Dependency survey — Python foundation (#94)

This is discovery tooling, not an update manager or build gate authorization.
Use a trusted immutable Standards checkout, Python 3.11+, and an exact consumer
checkout. Read only; commands write JSON to stdout. Keep output outside the
consumer checkout and attach it to the normal QA/maintenance records.

    python scripts/dependency_survey.py inventory --format packwiz --root /checkout --source-sha EXACT_SHA > /tmp/inventory.json
    python scripts/dependency_survey.py survey /tmp/inventory.json > /tmp/report.json
    python scripts/dependency_survey.py summary /tmp/report.json
    python scripts/dependency_survey.py preflight /tmp/inventory.json /tmp/report.json --max-age-hours 72

The final command checks coverage and age only; the example window is not a
policy decision. The CLI verifies the supplied source SHA against Git HEAD and
rejects changed tracked files. For TMM, pass
`--first-party-manifest manifest/first-party-runtime.json` to the inventory
command to include source-built modules and selected immutable release assets.
The Packwiz adapter verifies index and indexed metafile hashes. File name is the
exact pinned file identity, not an inferred semantic version. The npm v2/v3
adapter inventories direct/transitive lock occurrences without executing npm.
An adapter is a callable taking one dependency and target, returning a
normalized observation. Adding an ecosystem requires no core dispatcher edits
for programmatic callers. The CLI currently registers two inventory formats
and Modrinth/CurseForge/GitHub release metadata providers. Modrinth uses bounded
bulk hash requests and validates returned identities; absent current hashes or
ambiguous results fail explicitly. CurseForge uses CURSEFORGE_API_KEY only for
the fixed HTTPS API host; redirects are disabled. GitHub optionally uses
DEPENDENCY_SURVEY_GITHUB_TOKEN for its fixed API host, requires the pinned asset
digest, and checks later asset metadata without downloading files. GitHub
release metadata does not establish target platform compatibility. See official
[Modrinth bulk API](https://docs.modrinth.com/api/operations/getlatestversionsfromhashes/)
and [CurseForge API](https://docs.curseforge.com/rest-api/).

Discovery compares publication time after verifying the exact current file.
A later release for the requested game/loader/channel is a candidate, not proof
of a semantic upgrade, side compatibility, ABI, security or license suitability.
Do not automatically apply it. Only stable releases are searched by default.
Per-pin explicit holds remain visible. Unknown providers and bad lookups remain
failed; no successful overall coverage claim if any unresolved inventory gaps.

Current limits: arbitrary custom providers and non-mod Packwiz metafiles,
npm live discovery, advisory feeds, reviewed hold/channel policy inputs,
embedded dependency census, complete side verification, and a hosted
workflow/consumer QA closure trigger are follow-up work in #94. The optional
additional inventory JSON adds explicit occurrences and gaps, but never
silently clears declared gaps. No existing TMM policy changed.
