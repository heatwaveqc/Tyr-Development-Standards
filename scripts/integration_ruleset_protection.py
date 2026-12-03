#!/usr/bin/env python3
"""Strict read-only observer for the Standards-local ruleset-only pilot.

An effective rules response is not proof of no bypass. Require full visible
ruleset detail and corroboration. Never infer atomic merge enforcement.
"""
import hashlib
import json
import re
from urllib.parse import quote

SHA = re.compile(r"[0-9a-f]{40}")
DIGEST = re.compile(r"[0-9a-f]{64}")
REPO = re.compile(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+")
REF = re.compile(r"[A-Za-z0-9][A-Za-z0-9._/-]{0,149}")
TYPES = {"deletion", "non_fast_forward", "pull_request", "required_status_checks"}

class ProtectionStop(ValueError):
    pass

def require(ok, message):
    if not ok:
        raise ProtectionStop(message)

def positive(n):
    return type(n) is int and n > 0

def matches(value, pattern):
    return isinstance(value, str) and pattern.fullmatch(value) is not None

def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True,
                      allow_nan=False)

def digest(value):
    return hashlib.sha256(canonical(value).encode("ascii")).hexdigest()

def rule_record(rule):
    require(isinstance(rule, dict) and rule.get("type") in TYPES,
            "unsupported effective protection rule")
    params = rule.get("parameters", {})
    require(isinstance(params, dict), "unknown rule parameters")
    return {"type": rule["type"], "parameters": params}

def sorted_rules(rules):
    result = sorted([rule_record(r) for r in rules], key=canonical)
    require(len({r["type"] for r in result}) == len(result),
            "duplicate or ambiguous protection rule")
    return result

def contexts(params):
    require(set(params) <= {"strict_required_status_checks_policy", "do_not_enforce_on_create",
                           "required_status_checks"}
            and params.get("strict_required_status_checks_policy") is True
            and params.get("do_not_enforce_on_create") is False,
            "strict required checks not fully enforced")
    checks = params.get("required_status_checks")
    require(isinstance(checks, list) and bool(checks), "no required check contexts")
    result = []
    for item in checks:
        require(isinstance(item, dict) and set(item) == {"context", "integration_id"}
                and isinstance(item["context"], str) and item["context"].strip()
                and positive(item["integration_id"]), "unknown required check app identity")
        result.append([item["context"], item["integration_id"]])
    require(len({x[0] for x in result}) == len(result), "ambiguous required contexts")
    return sorted(result)

def review_compatible(params, authorization_mode):
    # This narrow pilot is the actual single-account local policy. Retain
    # stricter classic/native-review support in the existing observer; do not
    # claim evidence for native approvals or conversation resolution here.
    require(authorization_mode == "issue-comment", "ruleset native-review mode not supported here")
    allowed = {"required_approving_review_count", "dismiss_stale_reviews_on_push",
               "require_code_owner_review", "require_last_push_approval",
               "required_review_thread_resolution", "allowed_merge_methods"}
    require(set(params) <= allowed and
            type(params.get("required_approving_review_count")) is int and
            params["required_approving_review_count"] == 0 and
            all(params.get(k) is False for k in ("require_code_owner_review",
                      "require_last_push_approval", "required_review_thread_resolution")) and
            type(params.get("dismiss_stale_reviews_on_push")) is bool,
            "native review requirements unsupported or incomplete")
    if "allowed_merge_methods" in params:
        methods = params["allowed_merge_methods"]
        require(isinstance(methods, list) and "merge" in methods
                and all(m in {"merge", "squash", "rebase"} for m in methods)
                and len(methods) == len(set(methods)), "merge commits not allowed")

def read_policy(api, repository, target, authorization_mode):
    """Return reviewed-policy material only if actual narrow native rules agree.

    Mixed/classic, inherited, wildcard and multi-ruleset policies are not
    accepted by this new observer. No 404 is treated as absence.
    """
    require(matches(repository, REPO) and matches(target, REF)
            and ".." not in target and all(x and x != "." and not x.endswith(".lock")
                                         for x in target.split("/"))
            and api.root == "https://api.github.com/repos/" + repository,
            "repository or target scope invalid")
    repo = api.get("")
    require(repo.get("full_name") == repository and positive(repo.get("id"))
            and repo.get("default_branch") == target and repo.get("allow_merge_commit") is True,
            "native repository or merge method mismatch")
    encoded = quote(target, safe="")
    branch = api.get("/branches/" + encoded)
    require(branch.get("name") == target and branch.get("protected") is True
            and branch.get("protection", {}).get("enabled") is False,
            "ruleset-only branch protection not positively established")
    effective = list(api.pages("/rules/branches/" + encoded))
    require(len(effective) == len(TYPES) and all(isinstance(r, dict) for r in effective),
            "unexpected or incomplete effective rules")
    ids = {r.get("ruleset_id") for r in effective}
    require(len(ids) == 1 and all(positive(n) for n in ids)
            and all(r.get("ruleset_source_type") == "Repository"
                    and r.get("ruleset_source") == repository for r in effective),
            "unknown, inherited or multiple rulesets")
    rid = next(iter(ids))
    detail = api.get("/rulesets/" + str(rid))
    require(detail.get("id") == rid and type(detail.get("id")) is int
            and detail.get("source_type") == "Repository" and detail.get("source") == repository
            and detail.get("target") == "branch" and detail.get("enforcement") == "active",
            "active repository ruleset not corroborated")
    # GitHub can omit bypass_actors for tokens without ruleset write access.
    # Missing visibility is not an empty list and never warrants a wider
    # candidate token. No assertion of permissions or absence by default.
    require(detail.get("bypass_actors") == [] and
            detail.get("current_user_can_bypass", "never") == "never",
            "ruleset bypass actors hidden or present")
    require(detail.get("conditions") == {"ref_name": {
                    "include": ["refs/heads/" + target], "exclude": []}},
            "ruleset target conditions not exact")
    rules = sorted_rules(effective)
    require(isinstance(detail.get("rules"), list) and sorted_rules(detail["rules"]) == rules
            and {r["type"] for r in rules} == TYPES,
            "effective rules and native ruleset detail differ")
    by_type = {r["type"]: r["parameters"] for r in rules}
    require(by_type["deletion"] == {} and by_type["non_fast_forward"] == {},
            "unsupported ref protection parameters")
    review_compatible(by_type["pull_request"], authorization_mode)
    required = contexts(by_type["required_status_checks"])
    return {"schema": 1, "kind": "ruleset-only", "repository": repository,
            "repository_id": repo["id"], "target": target, "ruleset_id": rid,
            "conditions": detail["conditions"], "rules": rules,
            "bypass_actors": [], "contexts": required, "authorization_mode": authorization_mode}

def required_checks(api, candidate, required):
    require(matches(candidate, SHA), "invalid exact candidate")
    # filter=all is necessary: GitHub's default latest filter can hide other
    # attempts; no older PASS is substituted for the newest app/context run.
    rows = list(api.pages("/commits/" + candidate + "/check-runs?filter=all", "check_runs"))
    require(len(rows) <= 1000 and all(isinstance(r, dict) and positive(r.get("id"))
                                      for r in rows)
            and len({r["id"] for r in rows}) == len(rows), "check inventory ambiguous")
    latest = {}
    for row in rows:
        app = row.get("app") or {}
        key = (row.get("name"), app.get("id"))
        if key in [tuple(x) for x in required]:
            require(row.get("head_sha") == candidate, "required check not on exact candidate")
            if key not in latest or row["id"] > latest[key]["id"]:
                latest[key] = row
    require(all(tuple(key) in latest and latest[tuple(key)].get("status") == "completed"
                and latest[tuple(key)].get("conclusion") == "success" for key in required),
            "actual required candidate check missing, pending, skipped or failed")
    return sorted([[k[0], k[1], v["id"]] for k, v in latest.items()])

def observe(api, row, cfg):
    """Drop-in future shadow observation; no target write or authorization.

    cfg is trusted committed configuration; protection_digest is the reviewed
    canonical read_policy digest, never supplied by a candidate or dashboard.
    """
    repository, target = cfg["repository"], cfg["target"]
    mode = cfg["authorization"]["mode"]
    require(row["target"] == target and matches(cfg["protection_digest"], DIGEST),
            "protection scope or digest invalid")
    first = read_policy(api, repository, target, mode)
    observed = digest(first)
    require(observed == cfg["protection_digest"], "reviewed protection changed")
    candidate = row["candidate"]["sha"]
    checks = required_checks(api, candidate, first["contexts"])
    require(read_policy(api, repository, target, mode) == first,
            "native protection changed during observation")
    require(required_checks(api, candidate, first["contexts"]) == checks,
            "required check evidence changed during observation")
    return {"digest": observed, "contexts": first["contexts"], "checks": checks,
            "kind": "ruleset-only", "atomic_merge_proven": False}
