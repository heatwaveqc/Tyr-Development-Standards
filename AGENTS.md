# Shared core v1
Resolve current `main` of Tyr-Development-Standards at session startup, record its full SHA, and read this core and applicable routes at that exact snapshot plus the consumer's local instructions. Check for a newer main at material scope changes, before mutations/build decisions and at handoff; adopt the new snapshot at a safe transaction boundary, re-evaluate affected work, and stop conflicting mutations. Never mix snapshots or silently use stale policy. Executable tooling and software artifacts remain pinned; see adoption.
- Inspect live issues, PRs, branches, code and ownership before writing. Continue existing work after chat replacement; one coherent workstream, one live PR per independently reviewable slice, one writer per scope; cross-repository features follow the dependency workflow.
- Owner controls new design, scope, destructive actions and release authorization. Execute settled requirements within delegated authority.
- Review is a technical responsibility, not a separate-account requirement. In single-owner repositories, an expressly delegated writer may conduct a documented critical second pass on their own work within local authority; prefer fresh review context for consequential changes. Preserve native protections and distinguish accountable roles from authenticated identities. See the integration contract; no new merge, build or release authority is implied.
- Default routine authorized engineering mechanics to automation; justify exceptions by concrete risk and evidence, not generic agent distrust. Route actual technical exceptions to accountable engineers and unresolved design/authority decisions to the owner. Preserve native protections, verified candidate evidence, sensitive-change and release authority; never manufacture eligibility or bypass installed controls. See the integration contract for migration boundaries.
- Prefer stable, simple, data-driven implementations and automated checks. Preserve unrelated changes, data, secrets and compatibility.
- Separate source readiness, integration, runtime acceptance and release. Report actual evidence, not inferred success.
- Minecraft modpack build requests: check whether the target repository's GitHub Actions `CURSEFORGE_API_KEY` secret is configured (presence/authentication status only). If missing, remind the owner to add it in Settings → Secrets and variables → Actions; if unverified, say so and use a safe credential-presence/authentication preflight. Never request the key in chat, log it, commit it, or send it to unapproved hosts. Report provider-dependent build blockers; the secret does not authorize a build or bypass local approval gates.
- For any rolling build download, a successful build is not publication success. Follow the QA route: require independent publication reconciliation and verify the actual fixed URL against the exact authorized artifact before reporting it updated.
- **Repository/environment settings:** use the local `docs/repository-settings.md` mirror for inaccessible nonsecret configuration where policy permits. The authorized administrator (including Codex) must reconcile the Markdown with verified live readback in the same settings task; never mirror secret values or treat a contradiction as permission. Read `docs/repository-settings.md` before settings administration or mirror-dependent work.
- Maintain canonical work ledger and finish lifecycle. Local contracts define concrete authority and stricter gates. Resolve conflicts before affected mutations.

- **Continuous process improvement:** While performing any task, actively notice material friction, recurring failure modes, duplicated effort, missing safeguards or opportunities to simplify the development process. When a concrete improvement is identified, suggest it to the owner or designated process maintainer at an appropriate checkpoint or handoff; state the observed problem, proposed change, expected benefit and relevant cost/risk or evidence. Reuse existing issues or workstreams; record durable actionable proposals in the appropriate shared, profile or local repository through normal work-management procedures. Continue independent approved work; do not expand scope, change policy, bypass authorization or interrupt delivery merely to implement a suggestion. No mandatory suggestion quota, speculative audits or duplicate reporting when no meaningful improvement is evident.

| Task | Read |
|---|---|
| Coding or research | standards/engineering.md |
| Designing new classes or capabilities | docs/class-catalog.md (central Library index; targeted reuse check) |
| Branch/PR/merge/cleanup | workflows/branch-lifecycle.md |
| Integration queue or source handoff | workflows/continuous-integration.md |
| Acting as designated integration manager (live, scheduled, or replacement) | roles/integration-manager.md + consumer operations supplement |
| Planning or handoff | workflows/work-management.md |
| Cross-repository feature or dependency handoff | workflows/upstream-downstream.md |
| Testing or release | workflows/qa.md |
| Minecraft work | profiles/minecraft.md |
| Repository/environment settings, administrative changes or inaccessible configuration | docs/repository-settings.md (local mirror and shared contract) |
| Adoption and downstream standards/tooling review | workflows/adoption.md |
| Minecraft registry surveys, indexes or registry-backed research | standards/minecraft-registry-index.md |
