#!/usr/bin/env python3
"""Phase 1 singleton shadow executor. No GitHub write API or merge capability.

Use configured authenticated control-plane grants or optional native reviews.
Reuse inventory and structured candidate receipts. Unknown enforcement stops.
"""
import argparse
import hashlib
import json
import os
import re
import subprocess
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import quote

import integration_queue as queue
import integration_policy
import integration_control_grant as control_grant
import integration_ruleset_protection as ruleset_protection
import report_integration_status as status

MARKER = "tyr-integration-merge:v1 "
MAX_LEASE = timedelta(hours=24)
SHA = re.compile(r"[0-9a-f]{40}")
HEX = re.compile(r"[0-9a-f]{64}")
TRUSTED_ASSOCIATIONS = {"OWNER", "MEMBER", "COLLABORATOR"}
# Pilot excludes workflow/policy/executor and protection-setting changes.
RESTRICTED = (".github/", "AGENTS.md", "workflows/", "roles/",
              "standards/", "templates/integration-", "scripts/integration_",
              "scripts/authorized_integration_executor.py",
              "scripts/provision_", "scripts/report_integration_status.py",
              "scripts/select_integration_candidate.py",
              "scripts/prepare_integration_candidate.py",
              "scripts/publish_integration_candidate.py",
              "scripts/ordinary_pr_evidence.py",
              "scripts/reconcile_feature_branch.py")

class Stop(ValueError):
    """An expected safety stop, not permission to retry a write."""

def require(ok, message):
    if not ok:
        raise Stop(message)

def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(",", ":"),
                                     ensure_ascii=True).encode()).hexdigest()

def time(value):
    require(isinstance(value, str) and re.fullmatch(
        r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ", value), "invalid UTC timestamp")
    return datetime.strptime(value, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)

def unique_ids(values):
    return (isinstance(values, list) and bool(values)
            and all(type(v) is int and v > 0 for v in values)
            and len(set(values)) == len(values))

def config(path, policy):
    c = json.loads(Path(path).read_text(encoding="utf-8"))
    required = {
        "schema", "mode", "repository", "target", "integrator_ids",
        "tooling_sha", "candidate_workflow_blob", "protection_digest",
        "allowed_paths"}
    require(isinstance(c, dict) and required <= set(c) <= required | {"authorization", "protection_kind"},
            "invalid executor configuration")
    # Missing authorization is legacy native-review mode only; never fall
    # back from an explicit issue-comment mode to a different authority.
    authorization_mode = control_grant.validate_config(c.get("authorization", {"mode": "native-review"}))["mode"]
    kind = c.get("protection_kind", "classic")
    require(kind in ("classic", "ruleset-only"), "unknown native protection profile")
    require(kind != "ruleset-only" or authorization_mode == "issue-comment",
            "ruleset-only pilot requires issue-comment authorization")
    require(type(c["schema"]) is int and c["schema"] == 1 and c["mode"] == "shadow",
            "only shadow mode implemented")
    require(c["repository"] == policy["repository"] and
            c["target"] in policy["candidate_targets"] and
            c["target"] == policy["default_branch"], "unsupported pilot repository/target")
    require(unique_ids(c["integrator_ids"]), "invalid delegated integration actor allowlist")
    require(all(isinstance(c[k], str) and SHA.fullmatch(c[k])
                for k in ("tooling_sha", "candidate_workflow_blob")), "invalid immutable pin")
    require(isinstance(c["protection_digest"], str) and HEX.fullmatch(c["protection_digest"]),
            "invalid reviewed protection digest")
    paths = c["allowed_paths"]
    require(isinstance(paths, list) and bool(paths) and
            all(isinstance(p, str) and p and not p.startswith("/") and
                ".." not in p.split("/") and not any(x in p for x in ("*", "?", "[", "\\")) for p in paths)
            and len(set(paths)) == len(paths), "invalid exact-path allowlist")
    return c

def binding(repo, row, policy_digest):
    candidate = row["candidate"]
    return {"repository": repo, "target": row["target"], "pr": row["pr"],
            "head": row["head"], "base": candidate["base"],
            "candidate": candidate["sha"], "tree": candidate["tree"],
            "scope": digest(row["handoff"]), "paths": digest(row["paths"]),
            "policy": policy_digest}

def review_authorization(pr, reviews, contributors, expected, integrators, now):
    """Exactly one live independent, unexpired, explicit APPROVED review.

    A dismissal, edited/missing command, or later decisive review invalidates
    the grant. A comment, label, inventory row or ordinary approval cannot grant it.
    """
    latest = {}
    for review in reviews:
        uid = (review.get("user") or {}).get("id")
        if uid not in integrators or review.get("state") not in {
                "APPROVED", "CHANGES_REQUESTED", "DISMISSED"}:
            continue
        rid = status.integer(review.get("id"))
        if uid not in latest or rid > latest[uid]["id"]:
            latest[uid] = review
    authorized = []
    for uid, review in latest.items():
        body = review.get("body") or ""
        if review.get("state") != "APPROVED" or not isinstance(body, str) or not body.startswith(MARKER):
            continue
        try:
            require(uid != (pr.get("user") or {}).get("id") and uid not in contributors,
                    "self authorization")
            require(review.get("author_association") in TRUSTED_ASSOCIATIONS,
                    "reviewer association not trusted")
            require(review.get("commit_id") == expected["head"], "review head moved")
            grant = json.loads(body[len(MARKER):])
            require(isinstance(grant, dict) and set(grant) == {"binding", "expires", "intent"},
                    "invalid grant")
            require(grant["intent"] == "merge" and grant["binding"] == expected,
                    "grant scope or policy changed")
            submitted = time(review.get("submitted_at"))
            expires = time(grant["expires"])
            require(submitted <= now < expires <= submitted + MAX_LEASE, "expired or invalid lease")
            authorized.append({"review_id": review["id"], "integrator_id": uid,
                               "expires": grant["expires"], "binding": expected})
        except (ValueError, TypeError, KeyError):
            continue
    require(len(authorized) == 1, "missing, revoked, expired, self-issued or ambiguous authorization")
    return authorized[0]

def live_candidate(api, row, policy):
    """Recheck the same inventory snapshot using actual Git objects and PR."""
    n = row["pr"]
    pr = api.get(f"/pulls/{n}")
    repo = policy["repository"]
    require(pr.get("state") == "open" and pr.get("draft") is False and
            (pr["head"].get("repo") or {}).get("full_name") == repo and
            (pr["base"].get("repo") or {}).get("full_name") == repo and
            pr["base"]["ref"] == row["target"] and pr["head"]["sha"] == row["head"] and
            pr.get("mergeable") is True and queue.handoff_matches(pr, row["handoff"]) and
            queue.READY in {label["name"] for label in pr.get("labels", [])},
            "PR head, target, handoff, or eligibility changed")
    base = api.get("/git/ref/heads/" + quote(row["target"], safe="/"))["object"]["sha"]
    c = row["candidate"]
    require(base == c["base"] and pr.get("merge_commit_sha") == c["sha"],
            "base or prospective commit moved")
    commit = api.get("/git/commits/" + status.sha(c["sha"]))
    require(commit["tree"]["sha"] == c["tree"] and
            [p["sha"] for p in commit["parents"]] == [base, row["head"]],
            "candidate tree/ordered parents mismatch")
    files = list(api.pages(f"/pulls/{n}/files"))
    paths = sorted({f[k] for f in files for k in ("filename", "previous_filename") if f.get(k)})
    require(len(files) < 3000 and len(files) == pr.get("changed_files") and
            paths == row["paths"], "paths changed or incomplete")
    for dep in row["handoff"]["depends_on"]:
        d = api.get(f"/pulls/{dep}")
        require(d.get("merged") is True and d["base"]["ref"] == row["target"],
                "dependency not merged into target")
    return pr

def contributor_ids(api, pr):
    commits = list(api.pages(f"/pulls/{pr['number']}/commits"))
    require(0 < len(commits) < 250 and len(commits) == pr.get("commits"),
            "contributor inventory incomplete")
    ids = set()
    for c in commits:
        # Unknown authors/committers cannot prove independence in this pilot.
        for key in ("author", "committer"):
            uid = (c.get(key) or {}).get("id")
            require(type(uid) is int and uid > 0, "unknown contributor identity")
            ids.add(uid)
    return ids

def validate_paths(row, allowed):
    require(not row.get("paths_incomplete") and bool(row.get("paths")) and
            set(row["paths"]) <= set(allowed), "unapproved or incomplete changed paths")
    require(not any(path == prefix or path.startswith(prefix)
                    for path in row["paths"] for prefix in RESTRICTED),
            "infrastructure paths excluded from pilot")
    require(not row.get("collisions"), "overlapping open PR paths")

def receipt_for(api, row, policy, cfg):
    """Newest exact-snapshot attempt only; never fall back to older green."""
    c = row["candidate"]
    name = "candidate-" + row["target"].replace("/", "-") + "-" + c["base"] + "-" + row["head"]
    artifacts = list(api.pages("/actions/artifacts?name=" + quote(name, safe=""), "artifacts"))
    exact = [a for a in artifacts if a.get("name") == name]
    require(bool(exact), "waiting for exact candidate receipt")
    def run_id(a):
        return status.integer((a.get("workflow_run") or {}).get("id"))
    newest = max(run_id(a) for a in exact)
    matching = [a for a in exact if run_id(a) == newest]
    require(len(matching) == 1 and not matching[0].get("expired"),
            "ambiguous or expired latest receipt")
    workflow = policy["candidate_workflow"]
    workflow_info = api.get("/actions/workflows/" + workflow)
    require(workflow_info.get("state") == "active" and
            workflow_info.get("path") == ".github/workflows/" + workflow,
            "candidate workflow not active or recognized")
    # The first pilot is deliberately conservative: a newer run with no
    # exact receipt could be a failed/aborted attempt at this snapshot.
    # Do not resurrect an older green result, even if the newer run may
    # have selected unrelated work. Later phases can classify that evidence.
    latest = api.get("/actions/workflows/" + workflow + "/runs?branch=" +
                     quote(policy["default_branch"], safe="") + "&per_page=1")["workflow_runs"]
    require(len(latest) == 1 and latest[0].get("id") == newest,
            "newer or unclassified candidate run; no older PASS substitution")
    run = api.get(f"/actions/runs/{newest}")
    path = ".github/workflows/" + workflow
    require(run.get("id") == newest and run.get("workflow_id") == workflow_info.get("id") and
            run.get("path", "").split("@")[0] == path and
            run.get("head_branch") == policy["default_branch"] and
            (run.get("head_repository") or {}).get("full_name") == policy["repository"] and
            (run.get("repository") or {}).get("full_name") == policy["repository"] and
            run.get("event") in {"workflow_run", "schedule", "workflow_dispatch", "issue_comment"} and
            run.get("status") == "completed" and run.get("conclusion") == "success",
            "candidate workflow/run untrusted, pending or failed")
    for ref in (status.sha(run["head_sha"]), c["base"]):
        blob = api.get("/contents/" + path + "?ref=" + ref)
        require(blob.get("sha") == cfg["candidate_workflow_blob"],
                "candidate workflow revision changed")
    evidence = status.validated_receipt(run, {row["target"]: c["base"]})
    data = evidence["data"]
    require(evidence["artifact_id"] == matching[0]["id"] and evidence["green"] and evidence["fresh"]
            and data["pr"] == str(row["pr"]) and data["target"] == row["target"] and
            data["head"] == row["head"] and data["base"] == c["base"] and
            data["candidate"] == c["sha"] and data["tree"] == c["tree"],
            "candidate receipt not verified/current")
    return {"artifact_id": evidence["artifact_id"], "run_id": newest,
            "run_attempt": status.integer(run["run_attempt"])}

def protection(api, row, cfg):
    """Observe actual protection; inability to read either source is a stop.

    No observation here asserts atomic native base/authorization enforcement.
    An independently proven write adapter is deliberately not implemented.
    """
    kind = cfg.get("protection_kind", "classic")
    require(kind in ("classic", "ruleset-only"), "unknown native protection profile")
    if kind == "ruleset-only":
        try:
            return ruleset_protection.observe(api, row, cfg)
        except ruleset_protection.ProtectionStop as exc:
            raise Stop(str(exc)) from exc
    target = quote(row["target"], safe="")
    branch = api.get("/branches/" + target)
    require(branch.get("protected") is True, "branch not protected")
    legacy = api.get("/branches/" + target + "/protection")
    rules = list(api.pages("/rules/branches/" + target))
    checks = legacy.get("required_status_checks") or {}
    review = legacy.get("required_pull_request_reviews") or {}
    require(checks.get("strict") is True
            and (legacy.get("enforce_admins") or {}).get("enabled") is True,
            "strict required checks/admin enforcement not observed")
    mode = cfg.get("authorization", {"mode": "native-review"})["mode"]
    if mode == "native-review":
        require(review.get("required_approving_review_count", 0) > 0,
                "native review enforcement not observed")
    else:
        # A local zero-review native policy is legitimate. Where native
        # approvals are required, issue-comment mode cannot establish their
        # satisfaction; use the existing native-review mode for now.
        require(type(review.get("required_approving_review_count", 0)) is int
                and review.get("required_approving_review_count", 0) == 0
                and review.get("require_code_owner_reviews", False) is False
                and review.get("require_last_push_approval", False) is False,
                "local native review requirement needs native-review mode")
    required = {(x["context"], x.get("app_id")) for x in checks.get("checks", [])}
    require({x[0] for x in required} == set(checks.get("contexts", [])),
            "legacy required context identity unknown")
    for rule in rules:
        if rule.get("type") == "pull_request" and mode == "issue-comment":
            p = rule["parameters"]
            require(type(p.get("required_approving_review_count")) is int
                    and p["required_approving_review_count"] == 0
                    and p.get("require_code_owner_review", False) is False
                    and p.get("require_last_push_approval", False) is False,
                    "local ruleset native review requirement needs native-review mode")
        if rule.get("type") == "required_status_checks":
            p = rule["parameters"]
            require(p.get("strict_required_status_checks_policy") is True,
                    "non-strict ruleset check policy")
            required.update((x["context"], x.get("integration_id"))
                            for x in p["required_status_checks"])
    require(bool(required) and all(type(app) is int and app > 0 for _, app in required),
            "required check app identity unknown")
    observed = digest({"legacy": legacy, "rules": rules})
    require(observed == cfg["protection_digest"], "reviewed protection changed")
    runs = list(api.pages("/commits/" + row["candidate"]["sha"] + "/check-runs", "check_runs"))
    latest = {}
    for run in runs:
        k = (run["name"], (run.get("app") or {}).get("id"))
        if k not in latest or run["id"] > latest[k]["id"]:
            latest[k] = run
    require(all(k in latest and latest[k].get("status") == "completed"
                and latest[k].get("conclusion") == "success" for k in required),
            "actual required candidate check missing, pending, skipped or failed")
    return {"digest": observed, "contexts": sorted([list(k) for k in required])}

def authorization(api, pr, expected, cfg, now):
    mode = cfg.get("authorization", {"mode": "native-review"})
    control_grant.validate_config(mode)
    if mode["mode"] == "issue-comment":
        try:
            return control_grant.authorization(api, expected, mode, cfg["integrator_ids"], now)
        except ValueError as exc:
            raise Stop("missing or invalid authenticated control authorization") from exc
    reviews = list(api.pages(f"/pulls/{pr['number']}/reviews"))
    return review_authorization(pr, reviews, contributor_ids(api, pr), expected,
                                cfg["integrator_ids"], now)

def evaluate(api, row, policy, cfg, now, clock=None):
    """Evaluate one snapshot without side effects; no write path is present."""
    result = {"pr": row["pr"], "target": row["target"], "head": row["head"],
              "state": "blocked", "write_enabled": False}
    clock = clock or (lambda: datetime.now(timezone.utc))
    try:
        require(row.get("candidate") and row.get("handoff"), "no current exact candidate/handoff")
        validate_paths(row, cfg["allowed_paths"])
        expected = binding(policy["repository"], row, digest({"integration": policy, "executor": cfg}))
        pr = live_candidate(api, row, policy)
        # A reviewer needs the exact binding before authorizing. This is
        # only a proposed scope, not a grant or a PASS.
        result["snapshot"] = expected
        auth = authorization(api, pr, expected, cfg, now)
        result["authorization"] = auth
        evidence = receipt_for(api, row, policy, cfg)
        result["receipt"] = evidence
        result["protection"] = protection(api, row, cfg)
        # Recheck live identities and revocation after evidence collection.
        pr = live_candidate(api, row, policy)
        require(authorization(api, pr, expected, cfg, clock()) == auth,
                "authorization changed during reconciliation")
        require(protection(api, row, cfg) == result["protection"],
                "protection changed during reconciliation")
        require(receipt_for(api, row, policy, cfg) == evidence,
                "receipt changed during reconciliation")
        result["key"] = digest({"authorization": auth, "snapshot": expected, "receipt": evidence})
        result["state"] = "shadow-pass"
        result["reason"] = "no independently proven atomic protected merge adapter; writes disabled"
    except (ValueError, KeyError, TypeError, RuntimeError, OSError, subprocess.TimeoutExpired) as exc:
        # Do not echo external response text or untrusted PR prose.
        result["reason"] = str(exc) if isinstance(exc, Stop) else "unavailable or invalid live evidence (" + type(exc).__name__ + ")"
    return result

def trusted_context(api, policy, cfg, env, event):
    repo = policy["repository"]
    default = policy["default_branch"]
    live = api.get("")
    require(env.get("GITHUB_REPOSITORY") == repo and
            env.get("GITHUB_REF") == "refs/heads/" + default and
            live.get("full_name") == repo and live.get("default_branch") == default and
            event.get("repository", {}).get("full_name") == repo and
            event.get("repository", {}).get("default_branch") == default and
            type(event.get("sender", {}).get("id")) is int and
            event["sender"].get("login") == env.get("GITHUB_ACTOR"), "untrusted execution context")
    require(env.get("GITHUB_SHA") == api.get("/git/ref/heads/" + default)["object"]["sha"],
            "controller default branch changed")
    kind = env.get("GITHUB_EVENT_NAME")
    require(kind in {"schedule", "workflow_dispatch", "workflow_run", "pull_request_review"},
            "unsupported trigger")
    if kind == "workflow_run":
        run = event.get("workflow_run") or {}
        require(event.get("action") == "completed" and run.get("status") == "completed"
                and (run.get("head_repository") or {}).get("full_name") == repo and
                run.get("head_branch") == default and
                run.get("path", "").split("@")[0] == ".github/workflows/" + policy["candidate_workflow"],
                "untrusted completion event")
    if kind == "pull_request_review":
        # This event normally uses the PR ref, so it is intentionally not
        # accepted by the default-branch guard. Schedule discovers new grants.
        raise Stop("review event requires separate trusted default-branch routing")

def verify_trusted_input(path, revision):
    """Require committed bytes from the current trusted default-branch checkout."""
    path = Path(path).resolve()
    root = Path(subprocess.check_output(
        ["git", "-C", str(path.parent), "rev-parse", "--show-toplevel"],
        text=True).strip()).resolve()
    rel = path.relative_to(root).as_posix()
    actual = subprocess.check_output(
        ["git", "-C", str(root), "rev-parse", "HEAD"], text=True).strip()
    require(actual == revision, "configuration checkout is not current default branch")
    committed = subprocess.check_output(["git", "-C", str(root), "show", revision + ":" + rel])
    require(path.read_bytes() == committed, "configuration differs from trusted committed bytes")

def main():
    p = argparse.ArgumentParser()
    p.add_argument("--policy", required=True)
    p.add_argument("--executor", required=True)
    p.add_argument("--output", type=Path, required=True)
    args = p.parse_args()
    # The template pins the tooling separately from the reviewed local config.
    revision = status.sha(os.environ["GITHUB_SHA"])
    verify_trusted_input(args.policy, revision)
    verify_trusted_input(args.executor, revision)
    policy = integration_policy.load(args.policy)
    cfg = config(args.executor, policy)
    require(os.environ.get("GITHUB_REPOSITORY") == policy["repository"], "repository mismatch")
    revision = subprocess.check_output(["git", "-C", str(Path(__file__).resolve().parent),
                                        "rev-parse", "HEAD"], text=True).strip()
    require(revision == cfg["tooling_sha"], "tooling checkout not pinned")
    api = queue.API(policy["repository"], os.environ["GITHUB_TOKEN"])
    trusted_context(api, policy, cfg, os.environ, json.loads(Path(os.environ["GITHUB_EVENT_PATH"]).read_text()))
    status.REPO = policy["repository"]
    status.DEFAULT_BRANCH = policy["default_branch"]
    status.CANDIDATE_TARGETS = policy["candidate_targets"]
    status.RECEIPT_POLICY = policy["receipt_policy"]
    inventory = queue.inventory(api, [cfg["target"]])
    results = []
    for row in inventory["rows"]:
        if row["target"] != cfg["target"] or not row.get("candidate"):
            continue
        results.append(evaluate(api, row, policy, cfg, datetime.now(timezone.utc)))
    # No transaction reservation or write yet. Multiple eligible grants stop
    # the singleton; a stable key identifies repeat observations.
    eligible = [r for r in results if r["state"] == "shadow-pass"]
    if len(eligible) > 1:
        for r in eligible:
            r["state"] = "blocked"
            r["reason"] = "multiple singleton authorizations; reconcile reservation"
    output = {"schema": 1, "read_only": True, "results": results}
    args.output.write_text(json.dumps(output, indent=2) + "\n", encoding="utf-8")
    for r in results:
        print(f"#{r['pr']}: {r['state']} — {r['reason']}")

if __name__ == "__main__":
    main()
