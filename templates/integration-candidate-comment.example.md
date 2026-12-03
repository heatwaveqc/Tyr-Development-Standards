# Example: opt-in exact candidate comment recovery

This is a consumer wiring guide, not an installed workflow. Adopt the shared
selector, its imports and tests at one reviewed immutable Standards revision.
Keep existing manual and automatic triggers, permissions and quick job.
Use trusted default-branch workflow and policy only; do not check out a PR
in the selection job. Confirm the local `publishers` allowlist is appropriate
for routine quick-check requests before opt-in.

Add to the existing workflow's `on` mapping:

```yaml
  issue_comment:
    types: [created]
```

Extend (do not replace) the selection job's existing event guard with:

```yaml
(github.event_name == 'issue_comment' && github.ref == 'refs/heads/main' && github.event.issue.pull_request && startsWith(github.event.comment.body, '/integration-check '))
```

Replace `main` if the consumer uses another trusted default branch. The
Python selector independently enforces the exact sender, event and SHA leases.
Keep `contents: read`, `pull-requests: read`, `actions: read`; no write
permissions, secrets, or persisted credentials. Preserve existing inventory
download guards and broaden only the selection step's event guard to permit
the comment. In the existing selection shell, before the manual branch,
add (using the real trusted policy path):

```bash
elif [[ "$EVENT" == issue_comment ]]; then
  python3 -B scripts/select_integration_candidate.py --policy path/to/trusted-policy.json --comment
```

Do not interpolate comment text into shell source; the selector reads the
event file. Use the same output fields and unchanged quick job, exact
checkout and freshness verification, and receipt upload. A refused comment
must fail the selection job and not run quick CI. A retry is deliberate
read-only verification, not build permission or merge authorization.
For consumer-specific legacy scripts, reconcile against the shared policy
and coverage rules; do not overwrite bespoke checks. Test valid and denied
commands, stale leases, actual receipt identity and no write/assembly before
claiming live adoption. Verify the new workflow revision through normal CI.
