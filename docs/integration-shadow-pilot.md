# Tyr Shadow — hosted pilot fixture

This documentation-only change is the representative candidate for the read-only Tyr Shadow acceptance test in [#48](https://github.com/heatwaveqc/Tyr-Development-Standards/issues/48).

The [third hosted startup smoke test](https://github.com/heatwaveqc/Tyr-Development-Standards/actions/runs/47199140801) passed all five diagnostics on Standards main `3ecd15a853ad38c51ad7dc5b079ea29a12a1201b`. The hosted runner verified effective native protections and used the canonical settings mirror for an omitted repository merge setting.

The next acceptance step is evaluation of this exact documentation-only candidate with missing, valid and revoked authorization. Shadow must remain read-only. A green diagnostic or this document does not grant merge authority. Actual native merge acceptance requires separately reviewed local opt-in and verified outcome evidence in #48.

## Exact-current native acceptance — 2026-12-04

The first protected native merge, [#90](https://github.com/heatwaveqc/Tyr-Development-Standards/pull/90), completed on main `e441d07868b17a5cbdea24fbbeb6f213bb203d7c` with the exact reviewed tree and parents, and authenticated before/after checkpoints. The controller exited red when GitHub's derived bot association changed. [#101](https://github.com/heatwaveqc/Tyr-Development-Standards/pull/101) corrected that validation; the [hosted replay](https://github.com/heatwaveqc/Tyr-Development-Standards/actions/runs/47427385616) passed on `4a4b36966b9d964176f0070d11c2c33cb31c0ede` without creating another transaction or consuming another grant. The original grant was revoked.

This bounded documentation update is the final end-to-end fixture for the corrected exact-current executor. Acceptance requires ordinary current-base required CI, a missing-grant hold, fresh exact authorization, native protected merge, authenticated before/after records matching the actual merged tree and ancestry, a green controller decision, and no duplicate writes on replay. No automatic branch advancement, settings change, new credentials, or manual merge of this fixture. Record actual results separately in #48; this document is not a grant or a claim that the final test has passed.
