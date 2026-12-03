#!/usr/bin/env python3
"""One read-only phase-1 controller cycle composed from integrated components.

A proposal is diagnostic, not an append command or permission to merge.
No production caller, storage mutation, begin issuance or merge endpoint.
"""
from datetime import datetime, timezone
import subprocess

import authorized_integration_executor as executor
import integration_native_result as native
import integration_transaction as tx
import integration_transaction_storage as storage
import integration_queue as queue

def utc_now():
    return datetime.now(timezone.utc)

def timestamp(now):
    if not isinstance(now, datetime) or now.utcoffset() != timezone.utc.utcoffset(now):
        raise ValueError("trusted UTC clock required")
    return now.strftime("%Y-%m-%dT%H:%M:%SZ")

def base_result():
    return {"schema": 1, "read_only": True, "write_enabled": False,
            "retry_allowed": False, "state": "blocked"}

def stable(journal, before):
    after = journal.read()
    if (after.tip != before.tip or after.commits != before.commits
            or after.events != before.events or after.view != before.view):
        raise ValueError("journal changed during controller cycle")

def proposal(journal, before, kind, ident, payload, now):
    stable(journal, before)
    event = tx.propose(list(before.events), before.view["repository"],
                       before.view["target"], kind, ident, payload,
                       timestamp(now), before.view["previous"])
    return {"expected_tip": before.tip, "event": event}

def evidence(api, policy, cfg, clock, pr=None):
    data = queue.inventory(api, [cfg["target"]])
    rows = [row for row in data["rows"] if row["target"] == cfg["target"]
            and row.get("candidate") and (pr is None or row["pr"] == pr)]
    return [(row, executor.evaluate(api, row, policy, cfg, clock(), clock=clock))
            for row in rows]

def reservation(row, evaluated, qa_by_issue):
    # QA is an explicit trusted input, never inferred from a feature PR's
    # prose, a green check, or an empty/default value.
    issue = row["handoff"]["acceptance"]
    if issue not in qa_by_issue:
        raise ValueError("acceptance QA obligations not supplied")
    return tx.reservation(evaluated["authorization"], evaluated["snapshot"],
                          evaluated["receipt"], issue, qa_by_issue[issue])

def recover(api, journal, before, policy, cfg, qa_by_issue, clock, out):
    ident = before.view["active"]
    record = before.view["records"][ident]
    saved = record["reservation"]
    state = record["state"]
    snap = saved["snapshot"]
    out.update(transaction=ident, transaction_state=state,
               recovery=tx.recovery(before.view), acceptance=saved["acceptance"],
               qa=saved["qa"])
    observed = native.acquire(api, snap, repository=policy["repository"],
                              target=cfg["target"])
    out["native"] = observed
    if observed["state"] == "integrated":
        # Verify the actual native result again after checking the journal lease.
        # A later caller must revalidate again before any real append.
        stable(journal, before)
        again = native.acquire(api, snap, repository=policy["repository"],
                               target=cfg["target"])
        if again != observed:
            out.update(state="held", reason="native result changed during reconciliation")
            return out
        out["proposal"] = proposal(journal, before, "integrate", ident,
                                   observed["observation"], clock())
        out.update(state="shadow-reconcile", reason="exact native integration; proposal only")
        return out
    if state in {"attempting", "uncertain"}:
        # An open, closed-unmerged or moved PR does not establish that an
        # in-flight request was never sent. Do not release or begin again.
        out.update(state="held", reason="potentially issued request; reconcile without retry")
        return out
    if observed["state"] != "open-unresolved":
        out.update(state="held", reason="reserved native result requires review")
        return out
    if clock() >= tx.stamp(saved["authorization"]["expires"]):
        out["proposal"] = proposal(journal, before, "cancel", ident,
                                   {"reason": "expired"}, clock())
        out.update(state="shadow-cancel", reason="unattempted reservation expired; proposal only")
        return out
    pairs = evidence(api, policy, cfg, clock, pr=snap["pr"])
    if len(pairs) != 1 or pairs[0][1]["state"] != "shadow-pass":
        out.update(state="held", reason="reserved candidate authorization or evidence no longer verified")
        return out
    row, evaluated = pairs[0]
    if reservation(row, evaluated, qa_by_issue) != saved:
        out.update(state="held", reason="reserved authorization, evidence or acceptance changed")
        return out
    stable(journal, before)
    if clock() >= tx.stamp(saved["authorization"]["expires"]):
        out.update(state="held", reason="authorization expired during revalidation")
        return out
    # Deliberately no begin proposal: only a future independently proven
    # protected write controller may issue and persist begin before a write.
    out.update(state="shadow-ready", reason="reservation reverified; begin and merge disabled")
    return out

def cycle(api, journal, policy, cfg, qa_by_issue, *, clock=utc_now):
    """Read trusted inputs and plan at most one transaction transition.

    Caller must verify trusted default-branch configuration and immutable
    tooling before invocation. This is not an installed workflow entrypoint.
    Never accepts a dashboard, supplied PASS result or arbitrary event as input.
    """
    out = base_result()
    try:
        if (cfg["mode"] != "shadow" or cfg["repository"] != policy["repository"]
                or cfg["target"] != policy["default_branch"]
                or cfg["target"] not in policy["candidate_targets"]
                or api.root != "https://api.github.com/repos/" + policy["repository"]
                or not isinstance(journal, storage.GitJournal)
                or journal.reducer is not tx
                or journal.identity != storage.marker(policy["repository"], cfg["target"],
                                                       journal.identity["ledger_issue"])
                or not isinstance(qa_by_issue, dict)):
            raise ValueError("invalid controller scope")
        timestamp(clock())
        before = journal.read()
        out["journal_tip"] = before.tip
        if before.view["active"] is not None:
            # Recovery is prior to inventory; never select another PR while a
            # reservation or potentially issued native request holds this target.
            return recover(api, journal, before, policy, cfg, qa_by_issue, clock, out)
        pairs = evidence(api, policy, cfg, clock)
        out["evaluations"] = [evaluated for _, evaluated in pairs]
        eligible = [(row, ev) for row, ev in pairs if ev["state"] == "shadow-pass"]
        if len(eligible) != 1:
            out.update(state="idle" if not eligible else "held",
                       reason="no verified grant" if not eligible else "multiple verified grants")
            return out
        row, ev = eligible[0]
        value = reservation(row, ev, qa_by_issue)
        ident = tx.transaction_id(value)
        # Actual reducer rejects consumed review IDs and snapshot replay even
        # if a later receipt or authorization is presented.
        out["proposal"] = proposal(journal, before, "reserve", ident, value, clock())
        out.update(state="shadow-reserve", transaction=ident,
                   acceptance=value["acceptance"], qa=value["qa"],
                   reason="verified singleton reservation proposal only")
    except (ValueError, KeyError, TypeError, AttributeError, RuntimeError,
            OSError, subprocess.TimeoutExpired):
        # Never expose untrusted API text, credentials or arbitrary PR prose.
        out.pop("proposal", None)
        out.update(state="blocked", reason="controller evidence, scope or journal lease invalid")
    return out
