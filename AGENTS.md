# Shared core v1
Read this once per session, the consumer's local instructions, and only applicable routes below. Re-read when revision or scope changes.
- Inspect live issues, PRs, branches, code and ownership before writing. Continue existing work after chat replacement; one coherent workstream, one live PR, one writer.
- Owner controls new design, scope, destructive actions and release authorization. Execute settled requirements within delegated authority.
- Prefer stable, simple, data-driven implementations and automated checks. Preserve unrelated changes, data, secrets and compatibility.
- Separate source readiness, integration, runtime acceptance and release. Report actual evidence, not inferred success.
- Minecraft modpack build requests: check whether the target repository's GitHub Actions `CURSEFORGE_API_KEY` secret is configured (presence/authentication status only). If missing, remind the owner to add it in Settings → Secrets and variables → Actions; if unverified, say so and use a safe credential-presence/authentication preflight. Never request the key in chat, log it, commit it, or send it to unapproved hosts. Report provider-dependent build blockers; the secret does not authorize a build or bypass local approval gates.
- For any rolling build download, a successful build is not publication success. Follow the QA route: require independent publication reconciliation and verify the actual fixed URL against the exact authorized artifact before reporting it updated.
- Maintain canonical work ledger and finish lifecycle. Local contracts define concrete authority and stricter gates. Resolve conflicts before affected mutations.

| Task | Read |
|---|---|
| Coding or research | standards/engineering.md |
| Branch/PR/merge/cleanup | workflows/branch-lifecycle.md |
| Integration queue or source handoff | workflows/continuous-integration.md |
| Planning or handoff | workflows/work-management.md |
| Testing or release | workflows/qa.md |
| Minecraft work | profiles/minecraft.md |
| Adoption | workflows/adoption.md |
