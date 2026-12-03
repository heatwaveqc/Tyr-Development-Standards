#!/usr/bin/env python3
"""Authenticated issue-comment control-plane grants; never a merge capability."""
import hashlib
import json
import re
from datetime import datetime, timedelta, timezone

MARKER = "tyr-integration-control:v1 "
MAX_LEASE = timedelta(hours=24)
MAX_COMMENTS = 1000
MAX_COMMAND = 12000
MODES = {"critical-second-pass", "fresh-context", "independent-review"}
ASSOCIATIONS = {"OWNER", "MEMBER", "COLLABORATOR"}

def require(ok, reason):
    if not ok:
        raise ValueError(reason)

def ident(n):
    return type(n) is int and n > 0

def fields(obj, keys):
    require(isinstance(obj, dict) and set(obj) == set(keys), "invalid control fields")

def stamp(value):
    require(isinstance(value, str) and re.fullmatch(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ", value),
            "invalid control timestamp")
    return datetime.strptime(value, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)

def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True,
                      allow_nan=False)

def unique(pairs):
    out = {}
    for k, v in pairs:
        require(k not in out, "duplicate control command field")
        out[k] = v
    return out

def validate_config(value):
    require(isinstance(value, dict), "invalid authorization mode")
    mode = value.get("mode")
    if mode == "native-review":
        fields(value, ("mode",))
    elif mode == "issue-comment":
        fields(value, ("mode", "issue_number", "issue_id", "allowed_app_ids"))
        require(ident(value["issue_number"]) and ident(value["issue_id"]),
                "invalid pinned control issue")
        apps = value["allowed_app_ids"]
        require(isinstance(apps, list) and bool(apps)
                and all(a is None or ident(a) for a in apps)
                and len(set(apps)) == len(apps), "invalid approved comment transports")
    else:
        raise ValueError("unsupported authorization mode")
    return value

def validate_review(review):
    fields(review, ("mode", "scope", "checks", "exceptions"))
    require(isinstance(review["mode"], str) and review["mode"] in MODES,
            "critical review mode missing")
    require(isinstance(review["scope"], str) and 0 < len(review["scope"].strip()) <= 1500
            and len(review["scope"]) <= 1500, "reviewed scope/diff missing")
    for key in ("checks", "exceptions"):
        values = review[key]
        require(isinstance(values, list) and len(values) <= 20
                and all(isinstance(v, str) and 0 < len(v.strip()) and len(v) <= 500 for v in values),
                "invalid critical review evidence")
    require(bool(review["checks"]), "review checks missing (pending checks must be explicit)")
    return review

def validate_record(auth):
    """Validate the persisted control evidence shape, not its live authority."""
    control = auth["control"]
    fields(control, ("source", "issue_number", "issue_id", "app_id", "created_at",
                     "review", "command_digest"))
    require(control["source"] == "issue-comment" and ident(control["issue_number"])
            and ident(control["issue_id"])
            and (control["app_id"] is None or ident(control["app_id"])),
            "invalid control source")
    require(isinstance(control["command_digest"], str)
            and re.fullmatch(r"[0-9a-f]{64}", control["command_digest"]),
            "invalid command digest")
    created, expires = stamp(control["created_at"]), stamp(auth["expires"])
    require(created < expires <= created + MAX_LEASE, "invalid control grant lease")
    validate_review(control["review"])
    return control

def issue_identity(api, cfg, root):
    number = cfg["issue_number"]
    issue = api.get("/issues/" + str(number))
    require(issue.get("number") == number and type(issue.get("number")) is int
            and issue.get("id") == cfg["issue_id"] and type(issue.get("id")) is int
            and issue.get("repository_url") == root
            and issue.get("url") == root + "/issues/" + str(number)
            and issue.get("state") == "open" and "pull_request" not in issue,
            "approved control issue unavailable or changed")
    count = issue.get("comments")
    require(type(count) is int and 0 <= count <= MAX_COMMENTS,
            "control issue comment inventory incomplete or exceeds bound")
    return count

def comment_grant(comment, expected, cfg, integrators, now, root):
    """Return a valid live grant or raise; source and actor come from API fields."""
    cid = comment.get("id")
    uid = (comment.get("user") or {}).get("id")
    require(ident(cid) and ident(uid) and uid in integrators
            and (comment.get("user") or {}).get("type") == "User"
            and comment.get("author_association") in ASSOCIATIONS,
            "unauthorized control actor")
    require(comment.get("issue_url") == root + "/issues/" + str(cfg["issue_number"])
            and comment.get("url") == root + "/issues/comments/" + str(cid),
            "control command source mismatch")
    require("performed_via_github_app" in comment, "comment transport evidence missing")
    app = comment.get("performed_via_github_app")
    require(app is None or (isinstance(app, dict) and ident(app.get("id"))),
            "unknown comment transport")
    app_id = app["id"] if app is not None else None
    require(app_id in cfg["allowed_app_ids"], "unapproved comment transport")
    # Revoke the original grant by editing it (including replacing its body
    # with a revocation note) or deleting it. No removable tombstone can
    # resurrect an otherwise still-live grant. Never restore/edit a grant:
    # issue a new command instead. GitHub timestamps have second granularity.
    created = comment.get("created_at")
    require(created == comment.get("updated_at"), "edited control grant revoked")
    issued = stamp(created)
    body = comment.get("body")
    require(isinstance(body, str) and len(body) <= MAX_COMMAND and body.startswith(MARKER),
            "not a bounded explicit control command")
    grant = json.loads(body[len(MARKER):], object_pairs_hook=unique)
    fields(grant, ("intent", "binding", "expires", "review"))
    require(grant["intent"] == "merge"
            and canonical(grant["binding"]) == canonical(expected),
            "control grant scope or intent mismatch")
    review = validate_review(grant["review"])
    expires = stamp(grant["expires"])
    require(issued <= now < expires <= issued + MAX_LEASE, "expired or invalid control grant")
    result = {"review_id": cid, "integrator_id": uid, "binding": expected,
              "expires": grant["expires"],
              "control": {"source": "issue-comment", "issue_number": cfg["issue_number"],
                          "issue_id": cfg["issue_id"], "app_id": app_id, "created_at": created,
                          "review": review,
                          "command_digest": hashlib.sha256(body.encode("utf-8")).hexdigest()}}
    validate_record(result)
    return result

def authorization(api, expected, cfg, integrators, now):
    """Read the complete configured issue, then independently reread its grant.

    No event payload, PR body, PR comment, source handoff or candidate artifact
    can create authority. A same-account author is explicitly permitted.
    """
    validate_config(cfg)
    require(cfg["mode"] == "issue-comment", "incorrect control authorization mode")
    root = "https://api.github.com/repos/" + expected["repository"]
    require(api.root == root, "control API repository mismatch")
    require(isinstance(now, datetime) and now.utcoffset() == timedelta(0),
            "trusted UTC clock required")
    count = issue_identity(api, cfg, root)
    rows = list(api.pages("/issues/" + str(cfg["issue_number"]) + "/comments"))
    require(len(rows) == count and len(rows) <= MAX_COMMENTS
            and all(isinstance(c, dict) and ident(c.get("id")) for c in rows)
            and len({c["id"] for c in rows}) == len(rows),
            "control issue comment inventory incomplete or ambiguous")
    grants = []
    for row in rows:
        try:
            grants.append(comment_grant(row, expected, cfg, integrators, now, root))
        except (ValueError, TypeError, KeyError, AttributeError):
            continue
    require(len(grants) == 1, "missing, revoked, expired or ambiguous control authorization")
    grant = grants[0]
    live = api.get("/issues/comments/" + str(grant["review_id"]))
    require(comment_grant(live, expected, cfg, integrators, now, root) == grant
            and issue_identity(api, cfg, root) == count,
            "control authorization changed during read")
    return grant
