#!/usr/bin/env python3
"""Pure singleton transaction ledger reducer; no I/O or authority to merge.

Persist events in the existing canonical integration ledger via a future
authenticated, lease-guarded adapter. A reducer check is NOT atomic storage.
"""
import hashlib
import json
import re
from datetime import datetime, timezone

import integration_control_grant as control_grant
import integration_ordinary_receipt as ordinary_receipt

MARKER = "tyr-integration-transaction:v1 "
SHA = re.compile(r"[0-9a-f]{40}")
HASH = re.compile(r"[0-9a-f]{64}")
REF = re.compile(r"[A-Za-z0-9][A-Za-z0-9._/-]{0,149}")
REPO = re.compile(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+")
ACTIVE = {"reserved", "attempting", "uncertain"}
TERMINAL = {"integrated", "cancelled", "halted", "rejected"}
KINDS = {"reserve", "begin", "uncertain", "cancel", "reject", "integrate", "halt"}

def require(value, message):
    if not value:
        raise ValueError(message)

def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(",", ":"),
                                     ensure_ascii=True).encode()).hexdigest()

def matches(value, pattern):
    return isinstance(value, str) and pattern.fullmatch(value) is not None

def ident(value):
    return type(value) is int and value > 0

def stamp(value):
    require(isinstance(value, str) and re.fullmatch(
        r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ", value), "invalid event time")
    return datetime.strptime(value, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)

def exact_fields(value, fields):
    require(isinstance(value, dict) and set(value) == set(fields), "unexpected fields")

def validate_binding(binding):
    exact_fields(binding, ("repository", "target", "pr", "head", "base",
                           "candidate", "tree", "scope", "paths", "policy"))
    require(matches(binding["repository"], REPO) and matches(binding["target"], REF)
            and ident(binding["pr"]), "invalid scope")
    require(all(matches(binding[k], SHA) for k in ("head", "base", "candidate", "tree"))
            and all(matches(binding[k], HASH) for k in ("scope", "paths", "policy")),
            "invalid snapshot digest")

def reservation(auth, snapshot, receipt, acceptance, qa):
    """Convert verified evidence to a reservation proposal, NOT authorization.

    Authentication, live authorization and receipt verification are external
    preconditions. The reservation cannot substitute for those rechecks.
    """
    validate_binding(snapshot)
    require(isinstance(auth, dict), "invalid authorization record")
    keys = {"review_id", "integrator_id", "binding", "expires"}
    require(set(auth) in (keys, keys | {"control"}), "unexpected authorization fields")
    if "control" in auth:
        control_grant.validate_record(auth)
    require(auth["binding"] == snapshot and ident(auth["review_id"])
            and ident(auth["integrator_id"]), "authorization/snapshot mismatch")
    stamp(auth["expires"])
    if isinstance(receipt, dict) and receipt.get("kind") == "ordinary-pr":
        ordinary_receipt.validate_receipt(receipt, snapshot)
    else:
        exact_fields(receipt, ("run_id", "run_attempt", "artifact_id"))
        require(all(ident(n) for n in receipt.values()), "invalid receipt identity")
    require(isinstance(acceptance, str) and re.fullmatch(r"#[1-9]\d*", acceptance),
            "canonical acceptance issue required")
    require(isinstance(qa, list) and len(qa) <= 50 and
            all(isinstance(x, str) and 0 < len(x) <= 500 for x in qa)
            and len(set(qa)) == len(qa), "invalid QA obligations")
    return {"authorization": auth, "snapshot": snapshot, "receipt": receipt,
            "acceptance": acceptance, "qa": qa}

def validate_reservation(value):
    exact_fields(value, ("authorization", "snapshot", "receipt", "acceptance", "qa"))
    return reservation(value["authorization"], value["snapshot"], value["receipt"],
                       value["acceptance"], value["qa"])

def transaction_id(value):
    # Same reviewed head/base/candidate and authorization, even with a new
    # artifact/run attempt, cannot silently acquire a new write transaction.
    return digest({"authorization": value["authorization"], "snapshot": value["snapshot"]})

def target_key(value):
    s = value["snapshot"]
    return (s["repository"], s["target"])

def verified_result(value, observation):
    """Check a trusted observation of a native merge's actual Git objects.

    Caller must independently obtain the PR, merge commit and live target
    ancestry from GitHub. Never accept these assertions from a PR artifact.
    An exact merge can have been performed manually; actor is not inferred.
    """
    exact_fields(observation, ("repository", "target", "pr", "head", "merged",
                               "merge_commit", "tree", "parents", "target_tip",
                               "target_contains_merge", "actor"))
    s = value["snapshot"]
    require(all(observation[k] == s[k] for k in ("repository", "target", "pr", "head", "tree"))
            and observation["merged"] is True
            and observation["parents"] == [s["base"], s["head"]]
            and matches(observation["merge_commit"], SHA)
            and matches(observation["target_tip"], SHA)
            and observation["target_contains_merge"] is True
            and observation["actor"] in ("manual", "executor", "unknown"),
            "actual merge does not match reviewed tree/ancestry/disposition")
    return observation

def fold(events, repository, target):
    """Replay one target's complete, ordered authenticated ledger projection.

    Each event chains the previous event hash. Conflicting, missing, reordered
    or duplicate records fail closed. The adapter must fetch all pages, verify
    trusted writer IDs, protect against edits/deletions, and compare-and-append
    atomically or fail closed; GitHub issue comments alone are not a CAS.
    """
    require(matches(repository, REPO) and matches(target, REF), "invalid ledger target")
    records = {}
    previous = "0" * 64
    last_time = None
    active = None
    used_reviews = set()
    used_snapshots = set()
    for seq, event in enumerate(events, 1):
        exact_fields(event, ("schema", "seq", "previous", "time", "kind", "tx", "payload"))
        require(type(event["schema"]) is int and event["schema"] == 1 and
                type(event["seq"]) is int and event["seq"] == seq and
                event["previous"] == previous and matches(event["tx"], HASH)
                and event["kind"] in KINDS, "invalid event chain")
        now = stamp(event["time"])
        require(last_time is None or now >= last_time, "event time regressed")
        last_time = now
        kind, tx, payload = event["kind"], event["tx"], event["payload"]
        if kind == "reserve":
            value = validate_reservation(payload)
            require(target_key(value) == (repository, target) and transaction_id(value) == tx,
                    "reservation target or transaction mismatch")
            auth = value["authorization"]
            snapshot_key = digest(value["snapshot"])
            require(active is None and tx not in records and auth["review_id"] not in used_reviews
                    and snapshot_key not in used_snapshots, "reservation conflict or replay")
            require(now < stamp(auth["expires"]), "expired reservation")
            if "control" in auth:
                require(stamp(auth["control"]["created_at"]) <= now, "control grant not yet issued")
            records[tx] = {"state": "reserved", "reservation": value, "last": event}
            used_reviews.add(auth["review_id"])
            used_snapshots.add(snapshot_key)
            active = tx
        else:
            require(active == tx and tx in records, "no active matching reservation")
            record = records[tx]
            state, value = record["state"], record["reservation"]
            if kind == "begin":
                exact_fields(payload, ("receipt",))
                require(state == "reserved" and now < stamp(value["authorization"]["expires"])
                        and payload["receipt"] == value["receipt"], "invalid begin/replay/expired evidence")
                # The write adapter MUST durably persist this BEFORE issuing a
                # request. Crash after begin means unknown, never retry.
                state = "attempting"
            elif kind == "uncertain":
                exact_fields(payload, ("reason",))
                require(state == "attempting" and payload["reason"] in
                        {"timeout", "interrupted", "ambiguous-response", "readback-unavailable"},
                        "invalid uncertainty")
                state = "uncertain"
            elif kind == "cancel":
                exact_fields(payload, ("reason",))
                require(state == "reserved" and payload["reason"] in
                        {"revoked", "expired", "cancelled", "base-moved", "head-moved", "policy-changed"},
                        "cannot cancel a potentially issued request")
                state = "cancelled"
            elif kind == "reject":
                exact_fields(payload, ("reason",))
                require(state == "attempting" and payload["reason"] in
                        {"native-protection-rejected", "definitive-no-write"},
                        "uncertain requests cannot be treated as rejected")
                # Only a verified definitive native rejection qualifies.
                state = "rejected"
            elif kind == "integrate":
                require(state in ACTIVE, "invalid integration disposition")
                verified_result(value, payload)
                state = "integrated"
            elif kind == "halt":
                exact_fields(payload, ("reason",))
                require(state == "reserved" and payload["reason"] in
                        {"scope-changed", "dependency-failed", "overlap", "protection-unknown",
                         "manual-divergence", "evidence-invalid"}, "unsafe halt")
                state = "halted"
            record.update(state=state, last=event)
            if state in TERMINAL:
                active = None
        previous = digest(event)
    return {"repository": repository, "target": target, "sequence": len(events),
            "previous": previous, "active": active, "records": records}

def propose(events, repository, target, kind, tx, payload, now, expected):
    """Propose next event under exact ledger-head lease; does not persist."""
    current = fold(events, repository, target)
    require(current["previous"] == expected, "ledger lease changed")
    event = {"schema": 1, "seq": current["sequence"] + 1, "previous": expected,
             "time": now, "kind": kind, "tx": tx, "payload": payload}
    fold([*events, event], repository, target)
    return event

def recovery(view):
    """Never authorize a retry; distinguish fresh reservation from lost result."""
    tx = view["active"]
    if tx is None:
        return {"action": "idle"}
    state = view["records"][tx]["state"]
    if state == "reserved":
        return {"action": "reverify-before-begin", "tx": tx}
    return {"action": "reconcile-native-result-no-retry", "tx": tx}

def encode(event):
    return MARKER + json.dumps(event, sort_keys=True, separators=(",", ":"), ensure_ascii=True)

def decode(body):
    require(isinstance(body, str) and body.startswith(MARKER) and len(body) <= 60000,
            "not a bounded transaction event")
    def unique(pairs):
        out = {}
        for k, v in pairs:
            require(k not in out, "duplicate JSON key")
            out[k] = v
        return out
    event = json.loads(body[len(MARKER):], object_pairs_hook=unique)
    require(encode(event) == body, "noncanonical event encoding")
    return event
