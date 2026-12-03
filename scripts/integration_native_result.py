#!/usr/bin/env python3
"""Read-only native merge result acquisition for the singleton transaction ledger.

No retry, merge, ref mutation, authorization or ledger mutation is implemented.
A native observation is not an atomic write guard. Consume only an exact
integrated observation in the transaction reducer, after trusted acquisition.
"""
import re
from urllib.parse import quote
from urllib.error import URLError

from integration_queue import SHA, API

REPO = re.compile(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+")
REF = re.compile(r"[A-Za-z0-9][A-Za-z0-9._/-]{0,149}")
HASH = re.compile(r"[0-9a-f]{64}")
BINDING_FIELDS = {"repository", "target", "pr", "head", "base",
                  "candidate", "tree", "scope", "paths", "policy"}

class InvalidObservation(ValueError):
    pass

def require(value, reason):
    if not value:
        raise InvalidObservation(reason)

def matches(value, pattern):
    return isinstance(value, str) and pattern.fullmatch(value) is not None

def sha(value):
    require(matches(value, SHA), "invalid-native-sha")
    return value

def positive_id(value):
    return type(value) is int and value > 0

def check_snapshot(snapshot, repository, target):
    require(isinstance(snapshot, dict) and set(snapshot) == BINDING_FIELDS,
            "invalid-reserved-binding")
    require(matches(repository, REPO) and matches(target, REF) and
            not any(part in ("", ".", "..") for part in target.split("/")) and
            ".." not in target and not target.endswith(".lock") and
            snapshot["repository"] == repository and snapshot["target"] == target and
            positive_id(snapshot["pr"]), "invalid-reserved-target")
    for key in ("head", "base", "candidate", "tree"):
        sha(snapshot[key])
    require(all(matches(snapshot[k], HASH) for k in ("scope", "paths", "policy")),
            "invalid-reserved-fingerprint")

def repository_identity(api, repository):
    native = api.get("")
    require(native.get("full_name") == repository and positive_id(native.get("id")),
            "native-repository-mismatch")
    return native["id"]

def branch_tip(api, target):
    ref = api.get("/git/ref/heads/" + quote(target, safe="/"))
    require(ref.get("ref") == "refs/heads/" + target and
            ref["object"].get("type") == "commit", "native-target-mismatch")
    return sha(ref["object"].get("sha"))

def pr_identity(api, n, repository, repo_id, target):
    pr = api.get("/pulls/" + str(n))
    require(pr.get("number") == n and type(pr.get("number")) is int,
            "native-pr-mismatch")
    # Fail closed if source repo is missing rather than infer its identity.
    for side in ("base", "head"):
        repo = pr[side].get("repo") or {}
        require(repo.get("full_name") == repository and repo.get("id") == repo_id,
                "native-pr-repository-mismatch")
    require(pr["base"].get("ref") == target, "native-pr-target-moved")
    merged = pr.get("merged")
    state = pr.get("state")
    require(type(merged) is bool and state in {"open", "closed"} and
            (not merged or state == "closed") and
            (bool(pr.get("merged_at")) == merged), "native-pr-disposition-inconsistent")
    actor = (pr.get("merged_by") or {}).get("id")
    return {"head": sha(pr["head"].get("sha")), "state": state, "merged": merged,
            "merge_commit": sha(pr.get("merge_commit_sha")) if merged else None,
            "merged_at": pr.get("merged_at"),
            "merged_by_id": actor if positive_id(actor) else None}

def commit_object(api, revision):
    data = api.get("/git/commits/" + revision)
    require(data.get("sha") == revision, "native-commit-mismatch")
    parents = data.get("parents")
    require(isinstance(parents, list), "native-parents-unavailable")
    return {"tree": sha(data["tree"].get("sha")),
            "parents": [sha(p.get("sha")) for p in parents]}

def contains_merge(api, merge, tip):
    if merge == tip:
        return True
    # Ask GitHub about immutable Git object identities, never moving names.
    # Do not infer ancestry from a partial commits list or file diff.
    comparison = api.get("/compare/" + merge + "..." + tip)
    require(comparison["base_commit"].get("sha") == merge,
            "native-comparison-base-mismatch")
    ancestor = sha(comparison["merge_base_commit"].get("sha"))
    ahead, behind = comparison.get("ahead_by"), comparison.get("behind_by")
    state = comparison.get("status")
    require(type(ahead) is int and ahead >= 0 and type(behind) is int and behind >= 0
            and state in {"ahead", "behind", "diverged", "identical"},
            "native-comparison-incomplete")
    if state == "ahead":
        require(ahead > 0 and behind == 0 and ancestor == merge,
                "native-comparison-inconsistent")
        return True
    # Distinct immutable SHA identities cannot be identical.
    require(state != "identical", "native-comparison-inconsistent")
    if state == "behind":
        require(ahead == 0 and behind > 0 and ancestor == tip,
                "native-comparison-inconsistent")
    else:
        require(ahead > 0 and behind > 0 and ancestor not in {merge, tip},
                "native-comparison-inconsistent")
    return False

def acquire(api, snapshot, *, repository, target):
    """Read exact native result, using trusted repository-local GET-only API.

    Return an explicit observation only for a stable exact integrated result.
    Every other disposition holds the reservation. Even an open PR or closed
    unmerged PR cannot prove that an earlier request never took effect.
    """
    result = {"schema": 1, "state": "unavailable", "retry_allowed": False}
    try:
        check_snapshot(snapshot, repository, target)
        # Bind the trusted caller and native API to the same repository.
        require(api.root == "https://api.github.com/repos/" + repository,
                "native-api-repository-mismatch")
        repo_id = repository_identity(api, repository)
        n = snapshot["pr"]
        first = pr_identity(api, n, repository, repo_id, target)
        tip = branch_tip(api, target)
        native = None
        included = False
        if first["merged"]:
            native = commit_object(api, first["merge_commit"])
            included = contains_merge(api, first["merge_commit"], tip)
        # Any observed movement is unknown, not a reason to reissue a merge.
        require(pr_identity(api, n, repository, repo_id, target) == first and
                branch_tip(api, target) == tip and
                repository_identity(api, repository) == repo_id,
                "native-result-changed-during-read")
        result.update(pr=n, target_tip=tip, observed_head=first["head"])
        if first["merged"]:
            result.update(merge_commit=first["merge_commit"], actual_tree=native["tree"],
                          actual_parents=native["parents"], target_contains_merge=included,
                          merged_by_id=first["merged_by_id"])
            if (first["head"] != snapshot["head"] or native["tree"] != snapshot["tree"]
                    or native["parents"] != [snapshot["base"], snapshot["head"]]
                    or not included):
                result.update(state="divergent", reason="native-merge-not-reviewed-result")
                return result
            # Keep attribution unknown: a user/app ID alone cannot distinguish
            # this attempt from a concurrent manual writer or another process.
            result.update(state="integrated", reason="exact-native-result-observed",
                          observation={"repository": repository, "target": target,
                                       "pr": n, "head": first["head"], "merged": True,
                                       "merge_commit": first["merge_commit"], "tree": native["tree"],
                                       "parents": native["parents"], "target_tip": tip,
                                       "target_contains_merge": True, "actor": "unknown"})
            return result
        if first["state"] == "closed":
            result.update(state="closed-unmerged", reason="native-pr-closed-no-merge-proof")
        elif first["head"] != snapshot["head"] or tip != snapshot["base"]:
            result.update(state="moved", reason="native-head-or-base-moved")
        else:
            result.update(state="open-unresolved", reason="native-pr-open-no-merge-proof")
        return result
    except InvalidObservation as exc:
        result["reason"] = str(exc)
    except (ValueError, KeyError, TypeError, AttributeError, RuntimeError, OSError, URLError):
        result["reason"] = "native-result-unavailable-or-invalid"
    return result

def observe(repository, target, snapshot, token):
    """Convenience entrypoint using the existing read-only inventory API."""
    return acquire(API(repository, token), snapshot, repository=repository, target=target)
