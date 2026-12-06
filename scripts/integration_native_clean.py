#!/usr/bin/env python3
"""Clean singleton integration under the revised #48/#65 native contract.

No installation or opt-in is supplied by this module. GitHub remains the
merge authority; expected head is not an expected-base CAS.
"""
import argparse
import json
import os
import re
import integration_production as production
import subprocess
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import quote
from urllib.request import Request, HTTPRedirectHandler, build_opener

import authorized_integration_executor as existing
import integration_control_grant as grants
import integration_native_result as native
import integration_ordinary_receipt as ordinary
import integration_policy
import repository_settings_mirror as settings_mirror
import integration_queue as queue
import integration_advance_controller as advancement
import sys
from integration_shadow_report import read_native_log
from integration_grant_revocation import same_comment, native_bot_record

MARKER = "tyr-native-integration:v1 "
REPO = ordinary.REPO
TARGET = "main"
TYPES = {"deletion", "non_fast_forward", "pull_request", "required_status_checks"}
MAX_RECORDS = 1000
PILOT_LEDGER_WRITER = 41898282
PILOT_LEDGER_APP = 15368

def require(ok, reason):
    if not ok:
        raise ValueError(reason)

def ident(n):
    return type(n) is int and n > 0

def utc():
    return datetime.now(timezone.utc)

def normalized_rules(rules):
    require(isinstance(rules, list) and len(rules) == len(TYPES), "unexpected native rules")
    result = []
    for rule in rules:
        require(isinstance(rule, dict) and rule.get("type") in TYPES
                and isinstance(rule.get("parameters", {}), dict), "unknown native rule")
        result.append({"type": rule["type"], "parameters": rule.get("parameters", {})})
    require({x["type"] for x in result} == TYPES, "incomplete native rules")
    return sorted(result, key=lambda x:x["type"])

def verify_baseline_shape(b,*,profile=None):
    repo=profile.repository if profile else REPO
    context=profile.context if profile else ordinary.CONTEXT
    app=profile.app_id if profile else ordinary.APP_ID
    fields = {"ruleset_id","verified_at","evidence","no_bypass","rules"}
    require(isinstance(b, dict) and fields <= set(b) <= fields | {"merge_setting_receipt"}
            and ident(b["ruleset_id"]) and b["no_bypass"] is True
             and isinstance(b["evidence"],str) and b["evidence"].startswith(
                "https://github.com/"+repo+"/issues/") and len(b["evidence"])<=500,
            "owner-verified settings baseline missing")
    if "merge_setting_receipt" in b:
        receipt=b["merge_setting_receipt"]
        settings_mirror.validate_entry("repository.allow_merge_commit",receipt,repo)
        require(receipt["value"] is True,"verified merge setting is not affirmative")
    grants.stamp(b["verified_at"])
    rules = {r["type"]:r["parameters"] for r in normalized_rules(b["rules"])}
    require(rules["deletion"]=={} and rules["non_fast_forward"]=={},
            "ref protection baseline mismatch")
    p = rules["pull_request"]
    require(set(p)<= {"required_approving_review_count","dismiss_stale_reviews_on_push",
                     "require_code_owner_review","require_last_push_approval",
                     "required_review_thread_resolution","allowed_merge_methods",
                     "required_reviewers","require_extra_approval_for_unattributed_changes"}
            and type(p.get("required_approving_review_count")) is int
            and p["required_approving_review_count"]==0
            and all(p.get(k) is False for k in ("require_code_owner_review",
                      "require_last_push_approval","required_review_thread_resolution"))
            and type(p.get("dismiss_stale_reviews_on_push")) is bool
            and p.get("required_reviewers",[])==[]
            and type(p.get("require_extra_approval_for_unattributed_changes",False)) is bool
            and "merge" in p.get("allowed_merge_methods",[]),
            "unsupported native review or merge baseline")
    c = rules["required_status_checks"]
    require(set(c)=={"strict_required_status_checks_policy","do_not_enforce_on_create",
                    "required_status_checks"}
            and c["strict_required_status_checks_policy"] is True
            and c["do_not_enforce_on_create"] is False
            and (sorted(grants.canonical(x) for x in c["required_status_checks"])==
                 sorted(grants.canonical(x) for x in profile.required_checks)
                 if profile and isinstance(c["required_status_checks"],list)
                 else not profile and c["required_status_checks"]==[{"context":context,
                                                                     "integration_id":app}]),
            "strict app-bound required context baseline mismatch")
    return normalized_rules(b["rules"])

def validate_config(cfg, policy,*,profile=None):
    repo=profile.repository if profile else REPO
    target=profile.target if profile else TARGET
    default=profile.default_branch if profile else TARGET
    fields = {"schema","mode","repository","target","tooling_sha","caller",
              "candidate_workflow_blob","integrator_ids","authorization",
              "baseline","ledger"}
    require(isinstance(cfg,dict) and fields <= set(cfg) <= fields | {"allow_clean_advance","native_profile","allowed_paths","production_policy"} and type(cfg.get("allow_clean_advance",False)) is bool
            and type(cfg["schema"]) is int
            and cfg["schema"] in (1,2) and cfg["mode"] in ("shadow","native")
            and cfg["repository"]==policy["repository"]==repo
            and cfg["target"]==target and policy["default_branch"]==default
            and target in policy["targets"] and ("native_profile" in cfg)==(profile is not None), "unsupported native singleton config")
    for k in ("tooling_sha","candidate_workflow_blob"):
        ordinary.sha(cfg[k])
    require(isinstance(cfg["caller"],str) and re.fullmatch(r"[A-Za-z0-9_.-]+\.ya?ml",cfg["caller"]),
            "invalid trusted caller")
    require(existing.unique_ids(cfg["integrator_ids"]), "invalid integrator allowlist")
    grants.validate_config(cfg["authorization"])
    require(cfg["authorization"]["mode"]=="issue-comment", "trusted issue grant required")
    if production.enabled(cfg):
        production.validate(cfg)
        require("allowed_paths" not in cfg,"production uses central risk rules")
    else:
        require("production_policy" not in cfg,"legacy config cannot declare production policy")
        require(isinstance(cfg["allowed_paths"],list) and bool(cfg["allowed_paths"])
                and all(isinstance(p,str) and p and not p.startswith("/") and
                        not any(x in p for x in ("*","?","[","\\"))
                        and all(x not in ("",".","..") for x in p.split("/"))
                        for p in cfg["allowed_paths"])
                and len(set(cfg["allowed_paths"]))==len(cfg["allowed_paths"]), "invalid path scope")
    verify_baseline_shape(cfg["baseline"],profile=profile)
    l=cfg["ledger"]
    require(isinstance(l,dict) and set(l)=={"issue_number","issue_id","writer_id","app_ids"}
            and all(ident(l[k]) for k in ("issue_number","issue_id","writer_id"))
            and l["issue_number"]==policy["ledger_issue"]
            and isinstance(l["app_ids"],list) and bool(l["app_ids"])
            and all(x is None or ident(x) for x in l["app_ids"])
            and len(set(l["app_ids"]))==len(l["app_ids"]), "invalid existing ledger config")
    if profile:
        require(cfg.get("allow_clean_advance") is False
                and cfg["candidate_workflow_blob"]==profile.workflow_blob
                and l["writer_id"]==PILOT_LEDGER_WRITER and l["app_ids"]==[PILOT_LEDGER_APP]
                and l["issue_number"]==cfg["authorization"]["issue_number"]
                and l["issue_id"]==cfg["authorization"]["issue_id"]!=6771650296
                and PILOT_LEDGER_WRITER not in cfg["integrator_ids"],
                "consumer native authority mismatch")
        if not production.enabled(cfg):
            require(all(p!="docs/repository-settings.md" and
                        not any(p==prefix or p.startswith(prefix) for prefix in existing.RESTRICTED)
                        for p in cfg["allowed_paths"]),
                    "consumer control/infrastructure paths excluded")
    return cfg

def config_from_mirror(cfg,policy,markdown=None,*,profile=None):
    """Load canonical reviewed receipt into ephemeral config, not a second setting.

    Caller must verify Markdown is committed in trusted default-branch checkout.
    Full receipt participates in existing policy/grant digest. Legacy callers
    without the mirror still require literal live true.
    """
    require(isinstance(cfg,dict) and isinstance(cfg.get("baseline"),dict)
            and "merge_setting_receipt" not in cfg["baseline"]
            and "allow_merge_commit" not in cfg["baseline"],
            "merge setting must come from canonical Markdown")
    effective=dict(cfg,baseline=dict(cfg["baseline"]))
    if markdown is not None:
        receipt=settings_mirror.lookup(markdown,profile.repository if profile else REPO,"repository.allow_merge_commit")
        receipt.pop("source")
        effective["baseline"]["merge_setting_receipt"]=receipt
    return validate_config(effective,policy,profile=profile)

def baseline(api,cfg,*,profile=None):
    """Check ordinary visible enforcement against owner-reviewed baseline.

    Missing administrative bypass fields are not assumed empty. Native
    enforcement is trusted under the explicit reviewed local baseline.
    """
    repo_name=profile.repository if profile else REPO
    target=profile.target if profile else TARGET
    default=profile.default_branch if profile else TARGET
    if profile:
        profile.verify_api(api)
    b=cfg["baseline"]
    expected=verify_baseline_shape(b,profile=profile)
    repo=api.get("")
    branch=api.get("/branches/"+quote(target,safe=""))
    require(repo.get("full_name")==repo_name and repo.get("default_branch")==default
            # Get a repository may omit merge settings for a read-only
            # token. Only an explicit reviewed affirmative baseline covers
            # omission. A present false/null/non-bool always contradicts it.
            and (repo.get("allow_merge_commit") is True or
                 ("allow_merge_commit" not in repo and b.get("merge_setting_receipt",{}).get("value") is True))
            and branch.get("name")==target
            and branch.get("protected") is True
            and branch.get("protection",{}).get("enabled") is False,
            "known repository/protection drift")
    rules=list(api.pages("/rules/branches/"+quote(target,safe="")))
    require(all(x.get("ruleset_id")==b["ruleset_id"] and
                x.get("ruleset_source_type")=="Repository" and x.get("ruleset_source")==repo_name
                for x in rules) and normalized_rules(rules)==expected,
            "effective native rules differ from reviewed baseline")
    # Ordinary access may redact bypass_actors. Observe contradictions if
    # visible; no privileged token or admin endpoint access requirement.
    try:
        detail=api.get("/rulesets/"+str(b["ruleset_id"]))
    except HTTPError as exc:
        if exc.code not in (403,404):
            raise
        detail=None
    if detail is not None:
        require(detail.get("id")==b["ruleset_id"] and detail.get("enforcement")=="active"
                and detail.get("conditions")=={"ref_name":{"include":["refs/heads/"+target],"exclude":[]}}
                and normalized_rules(detail["rules"])==expected
                and ("bypass_actors" not in detail or detail["bypass_actors"]==[])
                and ("current_user_can_bypass" not in detail or detail["current_user_can_bypass"]=="never"),
                "visible native settings contradict verified baseline")
    return existing.digest(b)

def paths(files):
    require(isinstance(files,list) and len(files)<3000, "incomplete path inventory")
    result=set()
    names=set()
    for f in files:
        require(isinstance(f,dict) and f.get("status") in
                ("added","removed","modified","renamed","copied","changed"),
                "unknown file change")
        name=f.get("filename")
        require(isinstance(name,str) and name and name not in names, "ambiguous changed path")
        names.add(name)
        keys=("filename","previous_filename") if f["status"] in ("renamed","copied") else ("filename",)
        for key in keys:
            p=f.get(key)
            require(isinstance(p,str) and p and not p.startswith("/")
                    and all(x not in ("",".","..") for x in p.split("/")), "invalid changed path")
            result.add(p)
        require("previous_filename" not in f or "previous_filename" in keys,
                "ambiguous rename source")
    return sorted(result)

def overlaps(a,b):
    return any(x==y or x.startswith(y+"/") or y.startswith(x+"/") for x in a for y in b)

def pr_paths(api,pr):
    files=list(api.pages("/pulls/"+str(pr["number"])+"/files"))
    require(type(pr.get("changed_files")) is int and len(files)==pr["changed_files"],
            "incomplete PR file inventory")
    return paths(files)

def baseline_changes(api,head,base):
    """Complete net target delta from merge base; ambiguous/large comparisons hold."""
    comparison=api.get("/compare/"+head+"..."+base+"?per_page=100")
    require(comparison["base_commit"]["sha"]==head, "comparison head mismatch")
    ancestor=ordinary.sha(comparison["merge_base_commit"]["sha"])
    ahead=comparison["ahead_by"]
    behind=comparison["behind_by"]
    require(type(ahead) is int and type(behind) is int and 0<=ahead<100 and behind>=0
            and comparison["total_commits"]==ahead and len(comparison["commits"])==ahead
            and comparison["status"] in ("ahead","behind","identical","diverged")
            and (ahead==0 and ancestor==base or ahead>0 and comparison["commits"][-1]["sha"]==base),
            "target comparison incomplete or inconsistent")
    files=comparison["files"]
    require(len(files)<300, "target changed paths possibly truncated")
    result=set(paths(files))
    # Include paths changed then reverted on the intervening first/other
    # parent history; a net diff alone could hide collisions.
    for commit in comparison["commits"]:
        revision=ordinary.sha(commit["sha"])
        detail=api.get("/commits/"+revision+"?per_page=100")
        require(detail["sha"]==revision and len(detail["files"])<100,
                "intervening commit file inventory incomplete")
        result.update(paths(detail["files"]))
    return sorted(result),ancestor

def eligible(api,row,policy,cfg,handoff_check=None,*,negative_observation=False,observe_only=False,profile=None):
    target=profile.target if profile else TARGET
    if production.enabled(cfg):
        production.validate_paths(row,cfg)
        production.validate_modes(api,row)
    else:
        existing.validate_paths(row,cfg["allowed_paths"])
    pr=(existing.live_candidate(api,row,policy,handoff_check) if handoff_check is not None
        else existing.live_candidate(api,row,policy))
    own=pr_paths(api,pr)
    require(own==row["paths"], "reviewed path set changed")
    pulls=list(api.pages("/pulls?state=open&sort=created&direction=asc"))
    require(len(pulls)<1000 and all(ident(p.get("number")) for p in pulls)
            and len({p["number"] for p in pulls})==len(pulls),"ambiguous open PR inventory")
    found=False
    for p in pulls:
        if p["base"]["ref"]!=target:
            continue
        n=p["number"]
        if n==row["pr"]:
            found=True
            require(p["head"]["sha"]==row["head"], "selected PR changed")
            continue
        other=api.get("/pulls/"+str(n))
        require(other["state"]=="open" and other["base"]["ref"]==target
                and other["head"]["sha"]==p["head"]["sha"],"queued PR changed")
        other_paths=pr_paths(api,other)
        if not production.enabled(cfg):
            require(not overlaps(own,other_paths), "overlapping queued paths")
    require(found,"selected PR absent from open inventory")
    changed,ancestor=baseline_changes(api,row["head"],row["candidate"]["base"])
    if not production.enabled(cfg):
        require(not overlaps(own,changed),"overlapping intervening target changes")
    # Initial pilot does not rewrite/advance the reviewed head. An explicit
    # mechanical refresh grant and native reconciliation are a later slice.
    require(ancestor==row["candidate"]["base"],"clean baseline advance requires refresh/review")
    require(pr.get("mergeable_state") == "clean" or
            (negative_observation and (cfg["mode"]=="shadow" or observe_only) and
             pr.get("mergeable_state") in ("blocked","unstable")),
            "native mergeability requires attention")
    return pr

def evaluate(api,row,policy,cfg,read_log,clock=utc,*,grant_binding=None,handoff_check=None,allow_dispatch=False,observe_only=False,profile=None):
    scope={"profile":profile} if profile else {}
    repo=profile.repository if profile else REPO
    result={"pr":row["pr"],"state":"blocked"}
    stage="candidate-handoff"
    try:
        require(row.get("candidate") and row.get("handoff"),"missing current candidate/handoff")
        stage="eligibility"
        if cfg["mode"]=="shadow" or observe_only:
            pr=eligible(api,row,policy,cfg,handoff_check,negative_observation=True,
                        **({"observe_only":True} if observe_only else {}),**scope)
        else:
            pr=eligible(api,row,policy,cfg,handoff_check,**scope) if handoff_check else eligible(api,row,policy,cfg,**scope)
        stage="snapshot"
        snapshot=existing.binding(repo,row,existing.digest({"integration":policy,"executor":cfg}))
        result["snapshot"]=snapshot
        if (cfg["mode"]=="shadow" or observe_only) and pr.get("mergeable_state") in ("blocked","unstable"):
            # Read-only diagnostic, never a merge candidate. Do not require a
            # merge grant merely to explain a verified negative check.
            stage="protection"
            baseline(api,cfg,**scope)
            stage="required-ci"
            # An exact binding is useful before CI completes. Inventory checks
            # are only a diagnostic hint, never a positive receipt. Keep the
            # negative-failure proof path for completed non-success checks.
            if observe_only:
                checks = row.get("head_checks", []) + row.get("candidate_checks", [])
                if not any(c.get("status") == "completed" and
                           c.get("conclusion") not in ("success", "neutral", "skipped")
                           for c in checks) and (not checks or any(
                               c.get("status") != "completed" for c in checks)):
                    result["reason"]="CI pending or not yet visible; binding only"
                    return result
            if profile:
                ordinary.observe_bundle_failure(api,row,profile=profile,read_log=read_log)
            else:
                ordinary.observe_failure(api,row,workflow_blob=cfg["candidate_workflow_blob"],read_log=read_log)
            result["reason"]="required CI failed (verified exact candidate)"
            return result
        require(pr.get("mergeable_state")=="clean","native mergeability requires attention")
        expected=grant_binding if grant_binding is not None else snapshot
        stage="authorization"
        auth=existing.authorization(api,pr,expected,cfg,clock())
        stage="protection"
        protection=baseline(api,cfg,**scope)
        stage="required-ci"
        if profile:
            require(not allow_dispatch and grant_binding is None,"consumer advancement disabled")
            receipt=ordinary.observe_bundle(api,row,profile=profile,read_log=read_log)
        else:
            receipt=ordinary.observe(api,row,workflow_blob=cfg["candidate_workflow_blob"],read_log=read_log,
                                     **({"allow_dispatch":True} if allow_dispatch else {}))
        # Required native head check is bound by the ordinary receipt. Failed
        # or pending extra head checks are exceptions, not auto-repair tasks.
        stage="head-ci"
        checks=queue.latest_checks(list(api.pages("/commits/"+row["head"]+"/check-runs?filter=all","check_runs")))
        require(bool(checks) and all(c["status"]=="completed" and c["conclusion"] in
                                    ("success","neutral","skipped") for c in checks),
                "other head CI pending or failed")
        stage="eligibility-recheck"
        require((eligible(api,row,policy,cfg,handoff_check,**scope) if handoff_check else eligible(api,row,policy,cfg,**scope)),
                "candidate, baseline or authorization changed")
        stage="protection-recheck"
        require(baseline(api,cfg,**scope)==protection,"candidate, baseline or authorization changed")
        stage="authorization-recheck"
        require(existing.authorization(api,pr,expected,cfg,clock())==auth,"candidate, baseline or authorization changed")
        result.update(state="shadow-pass",authorization=auth,receipt=receipt,baseline=protection)
    except (ValueError,KeyError,TypeError,AttributeError,RuntimeError,OSError,subprocess.TimeoutExpired) as exc:
        result["reason"]=str(exc) if isinstance(exc,(existing.Stop,ordinary.ReceiptStop)) else "eligibility/evidence hold: "+type(exc).__name__
        # Only locally generated diagnostic strings; never output arbitrary API prose.
        if type(exc) is ValueError:
            result["reason"]=str(exc)[:200] if str(exc) in SAFE_REASONS else "eligibility/evidence hold: ValueError"
        result["diagnostic"]={"stage":stage}
        if str(exc) in DIAGNOSTIC_DETAILS:
            result["diagnostic"]["detail"]=str(exc)
        if profile and isinstance(exc,ordinary.ReceiptStop):
            result["reason_code"]="ci"
    if profile and result["state"]!="shadow-pass":
        result.setdefault("reason_code",consumer_reason(result.get("reason")))
    return result

def consumer_reason(reason):
    # Fixed classifications only; never expose raw errors or API prose.
    if reason=="missing or invalid authenticated control authorization":
        return "authorization"
    if reason in ("overlapping queued paths","overlapping intervening target changes",
                  "overlapping open PR paths"):
        return "file-overlap"
    if reason in ("clean baseline advance requires refresh/review","base or prospective commit moved",
                  "target moved during inventory; no exact candidate",
                  "base snapshot stale; no verified current prospective merge"):
        return "stale"
    if reason in ("unapproved or incomplete changed paths","infrastructure paths excluded from pilot",
                  "sensitive production change requires integrator","incomplete production path evidence"):
        return "path-scope"
    if reason in ("effective native rules differ from reviewed baseline","known repository/protection drift",
                  "visible native settings contradict verified baseline"):
        return "protection"
    if reason=="dependency not merged into target":
        return "dependency"
    if reason in ("native mergeability requires attention","mergeability false or pending; no exact candidate"):
        return "native-mergeability"
    if reason=="explicit QA obligations missing":
        return "qa"
    if reason=="grant already attempted":
        return "consumed"
    if reason in ("other head CI pending or failed","required CI failed (verified exact candidate)",
                  "CI pending or not yet visible; binding only"):
        return "ci"
    return "evidence-hold"

CONSUMER_REASON_CODES=frozenset({"authorization","file-overlap","stale","path-scope",
                                "protection","dependency","native-mergeability","qa","consumed",
                                "ci","evidence-hold"})

SAFE_REASONS={"sensitive production change requires integrator","incomplete production path evidence",
              "incomplete production tree evidence","unsupported production file mode","overlapping queued paths","overlapping intervening target changes",
              "clean baseline advance requires refresh/review","native mergeability requires attention",
              "other head CI pending or failed","CI pending or not yet visible; binding only",
              "effective native rules differ from reviewed baseline",
              "visible native settings contradict verified baseline","known repository/protection drift",
              "missing current candidate/handoff","candidate, baseline or authorization changed"}

# Fixed locally authored diagnostics only; never serialize exception/API prose,
# comment bodies, authorization payloads or full ledger records.
DIAGNOSTIC_STAGES=frozenset({"candidate-handoff","eligibility","snapshot","authorization",
    "protection","required-ci","head-ci","eligibility-recheck","protection-recheck",
    "authorization-recheck","precheckpoint-evidence","precheckpoint-ledger",
    "postcheckpoint-trust","postcheckpoint-evidence","postcheckpoint-ledger",
    "last-live-authorization","native-response-uncertain","unresolved-attempt"})
DIAGNOSTIC_DETAILS=SAFE_REASONS | {
    "incomplete PR file inventory","reviewed path set changed","ambiguous open PR inventory",
    "selected PR changed","queued PR changed","selected PR absent from open inventory",
    "comparison head mismatch","target comparison incomplete or inconsistent",
    "target changed paths possibly truncated","intervening commit file inventory incomplete",
    "missing or invalid authenticated control authorization","ordinary CI PR base moved",
    "ordinary CI candidate parents moved","ordinary CI candidate changed",
    "ordinary CI scope or workflow changed","ordinary CI workflow is not the reviewed revision",
    "ordinary CI run inventory incomplete","ordinary CI run scope mismatch",
    "ambiguous native CI inventory","no fresh ordinary CI run",
    "latest ordinary CI run pending, failed or changed","ordinary CI run PR identity mismatch",
    "consumer CI complete required job inventory mismatch","nonrequired job did not match reviewed skipped state",
    "ordinary CI job inventory mismatch","ordinary CI job identity or result mismatch",
    "ordinary CI steps missing or reordered","consumer CI step not successful","mandatory step skipped",
    "native required check missing","native required check does not match newest exact CI job",
    "module wrapper log unavailable","module wrapper success dependency proof missing or ambiguous",
    "ordinary CI exact checkout log unavailable","ordinary CI exact pre-test candidate identity missing or ambiguous",
    "ordinary receipt set changed during observation","ordinary receipt set candidate moved",
    "ordinary receipt snapshot mismatch","ordinary receipt reviewed gate mismatch",
    "attempt checkpoint changed","grant revoked"}
DIAGNOSTIC_FIELDS=("state","snapshot","receipt","baseline","authorization","reason","reason_code","diagnostic")

def evidence_difference(before,after,stage):
    changed=[k for k in DIAGNOSTIC_FIELDS if before.get(k)!=after.get(k)]
    if any(before.get(k)!=after.get(k) or (k in before)!=(k in after)
           for k in set(before)|set(after) if k not in DIAGNOSTIC_FIELDS):
        changed.append("other")
    return {"stage":stage,"changed":changed or ["other"],"before":before,"after":after}

def ledger_difference(before,after):
    attempts,consumed=before
    current,used=after
    return {"stage":"precheckpoint-ledger",
            "changed":[k for k,changed in (("attempt-records",attempts!=current),
                        ("consumed-grants",consumed!=used)) if changed],
            "counts_before":[len(attempts),len(consumed)],
            "counts_after":[len(current),len(used)]}

def ledger_identity(api,cfg):
    l=cfg["ledger"]
    return grants.issue_identity(api,{"issue_number":l["issue_number"],"issue_id":l["issue_id"]},api.root)

def event_body(event):
    return MARKER+grants.canonical(event)

NATIVE_LEDGER_STAGES=frozenset({"ledger-parse","ledger-inventory","ledger-post",
                               "ledger-post-validation","ledger-direct-readback",
                               "ledger-readback-validation","output-projection"})

class NativeLedgerStop(ValueError):
    """A fixed diagnostic code, never raw exception or API prose."""
    def __init__(self,stage):
        if stage not in NATIVE_LEDGER_STAGES:
            raise ValueError("unknown ledger stage")
        self.stage=stage
        super().__init__(stage)

def ledger_stage(stage,call):
    try:
        return call()
    except NativeLedgerStop:
        raise
    except (ValueError,KeyError,TypeError,AttributeError,RuntimeError,OSError,subprocess.SubprocessError):
        raise NativeLedgerStop(stage) from None

def parse_event(comment,cfg,api,*,profile=None):
    return ledger_stage("ledger-parse",lambda:_parse_event(comment,cfg,api,profile=profile))

def _parse_event(comment,cfg,api,*,profile=None):
    l=cfg["ledger"]
    scope={"root":profile.root,"issue_number":l["issue_number"]} if profile else {}
    require(ident(comment.get("id")) and (comment.get("user") or {}).get("id")==l["writer_id"]
            and (comment.get("author_association") in ("OWNER","MEMBER","COLLABORATOR","NONE")
                 or (l["writer_id"]==PILOT_LEDGER_WRITER and native_bot_record(comment,**scope)))
            and comment.get("issue_url")==api.root+"/issues/"+str(l["issue_number"])
            and comment.get("url")==api.root+"/issues/comments/"+str(comment["id"])
            and comment.get("created_at")==comment.get("updated_at")
            and "performed_via_github_app" in comment,"untrusted or edited attempt record")
    app=comment["performed_via_github_app"]
    require(app is None or (isinstance(app,dict) and ident(app.get("id"))),
            "untrusted attempt writer transport")
    require((None if app is None else app["id"]) in l["app_ids"],"untrusted attempt writer transport")
    if l["writer_id"]==PILOT_LEDGER_WRITER:
        require(native_bot_record(comment,**scope) and isinstance(app,dict)
                and app["id"]==PILOT_LEDGER_APP,"untrusted native pilot ledger identity")
    grants.stamp(comment["created_at"])
    body=comment["body"]
    require(len(body)<=16000 and body.startswith(MARKER),"invalid attempt record")
    event=json.loads(body[len(MARKER):],object_pairs_hook=grants.unique)
    require(event_body(event)==body,"noncanonical attempt record")
    return event

def records(api,cfg,*,profile=None):
    return ledger_stage("ledger-inventory",lambda:_records(api,cfg,profile=profile))

def _records(api,cfg,*,profile=None):
    repo=profile.repository if profile else REPO
    target=profile.target if profile else TARGET
    count=ledger_identity(api,cfg)
    comments=list(api.pages("/issues/"+str(cfg["ledger"]["issue_number"])+"/comments"))
    require(count==len(comments)<=MAX_RECORDS and len({c["id"] for c in comments})==len(comments)
            and ledger_identity(api,cfg)==count,"ledger inventory unstable")
    attempts={}
    consumed=set()
    for comment in sorted(comments,key=lambda c:c["id"]):
        if not (comment.get("body") or "").startswith(MARKER):
            continue
        # Untrusted ordinary comments cannot manufacture an attempt, but a
        # malformed record by the configured writer must hold execution.
        if (comment.get("user") or {}).get("id")!=cfg["ledger"]["writer_id"]:
            continue
        e=parse_event(comment,cfg,api,profile=profile)
        if e.get("kind") in advancement.KINDS:
            require(not profile,"consumer advancement record not authorized")
            continue
        k=e["key"]
        require(isinstance(k,str) and re.fullmatch(r"[0-9a-f]{64}",k),"invalid attempt key")
        if e["kind"]=="before":
            require(set(e)-{"advance_key"}=={"kind","key","grant_id","snapshot","receipt","run_id","run_attempt","qa","authorization","acceptance"}
                    and ident(e["grant_id"]) and ident(e["run_id"]) and ident(e["run_attempt"])
                    and k==existing.digest({"grant_id":e["grant_id"],"snapshot":e["snapshot"]})
                    and k not in attempts and e["grant_id"] not in consumed
                    and isinstance(e["qa"],list) and len(e["qa"])<=50
                    and all(isinstance(x,str) and 0<len(x)<=500 for x in e["qa"]),
                    "ambiguous or repeated attempt record")
            native.check_snapshot(e["snapshot"],repo,target)
            if profile:
                ordinary.validate_bundle(e["receipt"],e["snapshot"],profile=profile,historical=True)
            else:
                ordinary.validate_receipt(e["receipt"],e["snapshot"])
            require(e["authorization"]["review_id"]==e["grant_id"]
                    and isinstance(e["acceptance"],str) and re.fullmatch(r"#[1-9]\d*",e["acceptance"]),
                    "attempt grant or acceptance mismatch")
            grants.validate_record(e["authorization"])
            if "advance_key" in e:
                require(not profile,"consumer advancement record not authorized")
                ar=advancement.records(api,cfg,sys.modules[__name__])[0]
                advancement.verify_merge_link(ar[e["advance_key"]],e["snapshot"],e["authorization"])
            else:
                require(e["authorization"]["binding"]==e["snapshot"],"exact grant binding changed")
            consumed.add(e["grant_id"])
            attempts[k]={"before":e,"after":None}
        else:
            require(e["kind"]=="after" and set(e)=={"kind","key","state","result"}
                    and k in attempts and attempts[k]["after"] is None
                    and e["state"] in ("integrated","rejected","not-submitted"),
                    "invalid attempt disposition")
            attempts[k]["after"]=e
    return attempts,consumed

def append(writer,api,cfg,event,*,profile=None):
    scope={"root":profile.root,"issue_number":cfg["ledger"]["issue_number"]} if profile else {}
    # One POST only. Never repeat a write to resolve uncertain evidence.
    comment=ledger_stage("ledger-post",lambda:writer.record(cfg["ledger"]["issue_number"],event_body(event)))
    ledger_stage("ledger-post-validation",lambda:require(_parse_event(comment,cfg,api,profile=profile)==event,
                                                         "attempt write readback mismatch"))
    live=ledger_stage("ledger-direct-readback",lambda:api.get("/issues/comments/"+str(comment["id"])))
    ledger_stage("ledger-readback-validation",lambda:require(_parse_event(live,cfg,api,profile=profile)==event
                 and same_comment(live,comment,**scope),"attempt record not durably observed"))

def missing_candidate_decision(api,row,*,profile=None):
    """Advisory only: no exact candidate means no grant, receipt or merge."""
    target=profile.target if profile else TARGET
    repo=profile.repository if profile else REPO
    if (row.get("target")!=target or row.get("draft") is not False
            or queue.READY not in row.get("labels",[]) or not row.get("handoff")
            or row.get("candidate")):
        return None
    n=row.get("pr")
    if not ident(n):
        return None
    pr=api.get("/pulls/"+str(n))
    if ((pr.get("head",{}).get("repo") or {}).get("full_name")!=repo
            or (pr.get("base",{}).get("repo") or {}).get("full_name")!=repo
            or pr.get("base",{}).get("ref")!=target):
        return None
    result={"pr":n,"state":"blocked","reason":"no verified current prospective merge"}
    if (pr.get("number")!=n or pr.get("state")!="open" or pr.get("draft") is not False
            or pr.get("head",{}).get("sha")!=row.get("head")
            or queue.READY not in {label["name"] for label in pr.get("labels",[])}
            or not queue.handoff_matches(pr,row["handoff"])):
        result["reason"]="PR changed during inventory; no exact candidate"
        return result
    current=api.get("/git/ref/heads/"+quote(target,safe="/"))["object"]["sha"]
    base=pr["base"].get("sha")
    if not all(isinstance(x,str) and re.fullmatch(r"[0-9a-f]{40}",x)
               for x in (current,base,row.get("base_sha"))):
        return result
    if current!=row["base_sha"]:
        result["reason"]="target moved during inventory; no exact candidate"
    elif base!=current:
        result["reason"]="base snapshot stale; no verified current prospective merge"
    elif pr.get("mergeable") is not True:
        result["reason"]="mergeability false or pending; no exact candidate"
    return result

def run_once(api,policy,cfg,read_log,*,qa,run_id,run_attempt,writer=None,trust=None,clock=utc,observe_only=False,profile=None):
    """One transaction per invocation. Native caller must serialize target.

    An interrupted before-record holds the target until reconciled; it never
    permits another submission. No Git journal, force push, or admin token.
    """
    scope={"profile":profile} if profile else {}
    repo=profile.repository if profile else REPO
    target=profile.target if profile else TARGET
    validate_config(cfg,policy,**scope)
    require(api.root=="https://api.github.com/repos/"+repo,"repository mismatch")
    if profile:
        profile.verify_api(api)
    require(not observe_only or writer is None,"read-only observation cannot have a writer")
    enabled=cfg["mode"]=="native" and not observe_only
    require(not enabled or (writer is not None and callable(trust) and ident(run_id)
                            and ident(run_attempt)), "native caller not locally opted in")
    attempts,consumed=records(api,cfg,**scope)
    pending=[a["before"] for a in attempts.values() if a["after"] is None]
    if pending:
        if len(pending)!=1:
            return {"state":"hold","reason":"multiple unresolved attempts"}
        before=pending[0]
        result=native.acquire(api,before["snapshot"],repository=repo,target=target)
        if result["state"]=="integrated" and enabled:
            trust()
            append(writer,api,cfg,{"kind":"after","key":before["key"],"state":"integrated","result":result},**scope)
        return {"state":"reconciled" if result["state"]=="integrated" else "hold",
                "result":result,"retry_allowed":False,"snapshot":before["snapshot"],
                "receipt":before["receipt"]}
    # Disabling advancement does not erase an unresolved existing attempt.
    ar={} if profile else advancement.records(api,cfg,sys.modules[__name__])[0]
    active_advance=any(v["stop"] is None and v["before"]["authorization"]["review_id"] not in consumed
                       for v in ar.values())
    if active_advance and not cfg.get("allow_clean_advance",False):
        return {"state":"hold","reason":"unresolved advancement; configuration disabled"}
    if cfg.get("allow_clean_advance",False):
        advanced=advancement.cycle(api,policy,cfg,sys.modules[__name__],read_log,qa=qa,
                                   run_id=run_id,run_attempt=run_attempt,writer=writer,trust=trust,
                                   clock=clock,attempts=attempts,consumed=consumed,
                                   **({"observe_only":True} if observe_only else {}))
        if advanced is not None:
            return advanced
    inventory=queue.inventory(api,[target])
    outcomes=[]
    for row in inventory["rows"]:
        if row["target"]!=target:
            continue
        if not row.get("candidate"):
            if not enabled or profile:
                diagnostic=missing_candidate_decision(api,row,**scope)
                if diagnostic is not None:
                    if profile:
                        diagnostic["reason_code"]=consumer_reason(diagnostic.get("reason"))
                    outcomes.append(diagnostic)
            continue
        result=evaluate(api,row,policy,cfg,read_log,clock,
                        **({"observe_only":True} if observe_only else {}),**scope)
        outcomes.append(result)
        if result["state"]!="shadow-pass":
            continue
        auth=result["authorization"]
        if auth["review_id"] in consumed:
            result.update(state="blocked",reason="grant already attempted")
            if profile:
                result["reason_code"]="consumed"
            continue
        issue=row["handoff"]["acceptance"]
        obligations=production.obligations(row,cfg) if production.enabled(cfg) else qa.get(issue)
        if not isinstance(obligations,list) or len(obligations)>50 or not all(
                isinstance(x,str) and 0<len(x)<=500 for x in obligations):
            result.update(state="blocked",reason="explicit QA obligations missing")
            if profile:
                result["reason_code"]="qa"
            continue
        if not enabled:
            continue
        def recheck():
            return evaluate(api,row,policy,cfg,read_log,clock,**scope)
        def last():
            pr=existing.live_candidate(api,row,policy)
            require(existing.authorization(api,pr,result["snapshot"],cfg,clock())==auth,"grant revoked")
        return submit(api,policy,cfg,row,result,obligations,run_id,run_attempt,
                      writer,trust,attempts,consumed,recheck,last,**scope)
    return {"state":"shadow" if not enabled else "idle","results":outcomes}

def submit(api,policy,cfg,row,result,obligations,run_id,run_attempt,
           writer,trust,attempts,consumed,recheck,last,*,advance_key=None,profile=None):
    """Shared exact-current/derived native merge submission and readback."""
    scope={"profile":profile} if profile else {}
    repo=profile.repository if profile else REPO
    target=profile.target if profile else TARGET
    require(not profile or advance_key is None,"consumer advancement disabled")
    trust()
    # Re-read all evidence and the existing attempt inventory before
    # recording intent. No subsequent run blindly replays this record.
    auth=result["authorization"]
    issue=row["handoff"]["acceptance"]
    repeated=recheck()
    if repeated!=result:
        return {"state":"hold","reason":"changed evidence before checkpoint",
                "diagnostic":evidence_difference(result,repeated,"precheckpoint-evidence")}
    current_records=records(api,cfg,**scope)
    if current_records!=(attempts,consumed):
        return {"state":"hold","reason":"changed evidence before checkpoint",
                "diagnostic":ledger_difference((attempts,consumed),current_records)}
    snapshot=result["snapshot"]
    if profile:
        ordinary.validate_bundle(result["receipt"],snapshot,profile=profile)
    key=existing.digest({"grant_id":auth["review_id"],"snapshot":snapshot})
    before={"kind":"before","key":key,"grant_id":auth["review_id"],"snapshot":snapshot,
            "receipt":result["receipt"],"run_id":run_id,"run_attempt":run_attempt,"qa":obligations,
            "authorization":auth,"acceptance":issue}
    if advance_key is not None:
        before["advance_key"]=advance_key
    append(writer,api,cfg,before,**scope)
    diagnostic={"stage":"postcheckpoint-trust"}
    try:
        trust()
        diagnostic={"stage":"postcheckpoint-evidence"}
        repeated=recheck()
        if repeated!=result:
            diagnostic=evidence_difference(result,repeated,"postcheckpoint-evidence")
        require(repeated==result,"evidence moved")
        diagnostic={"stage":"postcheckpoint-ledger"}
        current,used=records(api,cfg,**scope)
        require(current.get(key)=={"before":before,"after":None} and
                len([x for x in current.values() if x["after"] is None])==1
                and auth["review_id"] in used,"attempt checkpoint changed")
        # Last live identity and grant recheck, immediately before native
        # submission. Owner accepts residual check-to-merge race.
        diagnostic={"stage":"last-live-authorization"}
        last()
    except (ValueError,KeyError,TypeError,RuntimeError,OSError) as exc:
        if str(exc) in DIAGNOSTIC_DETAILS:
            diagnostic["detail"]=str(exc)
        append(writer,api,cfg,{"kind":"after","key":key,"state":"not-submitted",
                               "result":{"reason":"last evidence recheck failed"}},**scope)
        return {"state":"hold","reason":"last evidence recheck failed","diagnostic":diagnostic}
    try:
        response=writer.merge(row["pr"],row["head"])
    except HTTPError as exc:
        if exc.code in (405,409,422):
            result=native.acquire(api,snapshot,repository=repo,target=target)
            if result["state"]=="open-unresolved":
                append(writer,api,cfg,{"kind":"after","key":key,"state":"rejected","result":result},**scope)
                return {"state":"rejected","result":result,"retry_allowed":False}
        return {"state":"hold","reason":"native response uncertain","retry_allowed":False,
                "diagnostic":{"stage":"native-response-uncertain"}}
    except (ValueError,RuntimeError,OSError):
        return {"state":"hold","reason":"native response uncertain","retry_allowed":False,
                "diagnostic":{"stage":"native-response-uncertain"}}
    result=native.acquire(api,snapshot,repository=repo,target=target)
    if (response.get("merged") is True and result["state"]=="integrated"
            and response.get("sha")==result["merge_commit"]):
        append(writer,api,cfg,{"kind":"after","key":key,"state":"integrated","result":result},**scope)
        return {"state":"integrated","result":result,"retry_allowed":False,
                "snapshot":snapshot,"receipt":before["receipt"]}
    return {"state":"hold","result":result,"retry_allowed":False}

class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs):
        return None

class NativeWriter:
    """Bounded repository-local native PR/CI/ledger operations, no ref API."""
    def __init__(self,api,*,profile=None,issue_number=None):
        require(api.root==(profile.root if profile else "https://api.github.com/repos/"+REPO),"writer repository mismatch")
        if profile:
            require(ident(issue_number),"local writer issue required")
            profile.verify_api(api)
        self.profile=profile
        self.issue_number=issue_number
        self.api=api
        self.opener=build_opener(NoRedirect())
    def request(self,path,method,payload):
        headers=dict(self.api.headers,**{"Content-Type":"application/json"})
        req=Request(self.api.root+path,headers=headers,
                    data=json.dumps(payload).encode(),method=method)
        with self.opener.open(req,timeout=30) as response:
            data=response.read()
            return json.loads(data) if data else {}
    def record(self,issue,body):
        require(ident(issue) and body.startswith(MARKER) and
                (not self.profile or issue==self.issue_number),"invalid record request")
        return self.request("/issues/"+str(issue)+"/comments","POST",{"body":body})
    def update_feature(self,pr,head):
        require(not self.profile,"consumer advancement disabled")
        require(ident(pr),"invalid feature PR")
        return self.request("/pulls/"+str(pr)+"/update-branch","PUT",
                            {"expected_head_sha":ordinary.sha(head)})
    def dispatch_ci(self,branch,snapshot):
        require(not self.profile,"consumer advancement disabled")
        native.check_snapshot(snapshot,REPO,TARGET)
        require(re.fullmatch(r"(?:feature|fix)/[A-Za-z0-9][A-Za-z0-9._/-]{0,149}",branch),
                "invalid isolated feature ref")
        return self.request("/actions/workflows/"+ordinary.WORKFLOW+"/dispatches","POST",
                            {"ref":branch,"inputs":{"pr":str(snapshot["pr"]),**{
                                k:snapshot[k] for k in ("head","base","candidate","tree")}}})
    def merge(self,pr,head):
        require(ident(pr),"invalid native PR")
        return self.request("/pulls/"+str(pr)+"/merge","PUT",
                            {"sha":ordinary.sha(head),"merge_method":"merge"})

# Schedule payload is not a normal webhook. The native run and workflow
# metadata are authoritative for this trigger, not a fabricated sender.
SCHEDULE = "17,47 * * * *"
TRUST_CODES = frozenset({
    "trust-context","trust-live-main","trust-trigger","trust-payload",
    "trust-webhook-repository","trust-webhook-sender","trust-ci-completion",
    "trust-schedule-context","trust-schedule-repository","trust-schedule-workflow",
    "trust-schedule-run","trust-schedule-actor","trust-schedule-payload",
    "trust-schedule-readback",
    "trust-refresh-mode","trust-refresh-event","trust-refresh-replay",
    "trust-refresh-issue","trust-refresh-comment","trust-refresh-actor",
    "trust-refresh-transport","trust-refresh-command","trust-refresh-lease",
    "trust-refresh-readback",
})

class TrustStop(ValueError):
    def __init__(self,code):
        super().__init__(code if code in TRUST_CODES else "trust-context")

def trust_require(ok,code):
    if not ok:
        raise TrustStop(code)

def context_id(env,key):
    raw=env.get(key)
    trust_require(isinstance(raw,str) and re.fullmatch(r"[1-9][0-9]{0,19}",raw),
                  "trust-schedule-context")
    return int(raw)

def scheduled_trust(api,cfg,env,event,*,profile=None,schedule=SCHEDULE):
    repo_name=profile.repository if profile else REPO
    default=profile.default_branch if profile else TARGET
    rid=context_id(env,"GITHUB_RUN_ID")
    attempt=context_id(env,"GITHUB_RUN_ATTEMPT")
    repo_id=context_id(env,"GITHUB_REPOSITORY_ID")
    actor_id=context_id(env,"GITHUB_ACTOR_ID")
    actor=env.get("GITHUB_ACTOR")
    triggering=env.get("GITHUB_TRIGGERING_ACTOR")
    trust_require(isinstance(actor,str) and bool(actor) and isinstance(triggering,str)
                  and bool(triggering),"trust-schedule-context")
    path=".github/workflows/"+cfg["caller"]
    try:
        repo=api.get("")
        workflow=api.get("/actions/workflows/"+cfg["caller"])
        run=api.get("/actions/runs/"+str(rid))
    except (OSError,ValueError,KeyError,TypeError,RuntimeError):
        raise TrustStop("trust-schedule-readback") from None
    def same_repo(value):
        return (isinstance(value,dict) and value.get("full_name")==repo_name
                and ident(value.get("id")) and value["id"]==repo_id)
    trust_require(same_repo(repo) and repo.get("default_branch")==default,
                  "trust-schedule-repository")
    trust_require(isinstance(workflow,dict) and ident(workflow.get("id"))
                  and workflow.get("path")==path and workflow.get("state")=="active",
                  "trust-schedule-workflow")
    trust_require(isinstance(run,dict) and ident(run.get("id")) and run["id"]==rid
                  and ident(run.get("run_attempt")) and run["run_attempt"]==attempt
                  and run.get("event")=="schedule" and run.get("head_branch")==default
                  and run.get("head_sha")==env.get("GITHUB_SHA")
                  and run.get("path")==path and run.get("workflow_id")==workflow["id"]
                  and run.get("status")=="in_progress"
                  and same_repo(run.get("repository")) and same_repo(run.get("head_repository")),
                  "trust-schedule-run")
    native_actor=run.get("actor")
    native_trigger=run.get("triggering_actor")
    trust_require(isinstance(native_actor,dict) and ident(native_actor.get("id"))
                  and native_actor["id"]==actor_id and native_actor.get("login")==actor
                  and isinstance(native_trigger,dict) and ident(native_trigger.get("id"))
                  and native_trigger.get("login")==triggering
                  and (triggering!=actor or native_trigger["id"]==actor_id),
                  "trust-schedule-actor")
    # GitHub lists schedule webhook payload as N/A. Absence is allowed;
    # if fields are actually present, they must not contradict native data.
    if "schedule" in event:
        trust_require(event["schedule"]==schedule,"trust-schedule-payload")
    if "repository" in event:
        payload=event["repository"]
        trust_require(isinstance(payload,dict)
                      and payload.get("full_name")==repo_name
                      and ("id" not in payload or (ident(payload["id"]) and payload["id"]==repo_id))
                      and ("default_branch" not in payload or payload["default_branch"]==default),
                      "trust-schedule-payload")
    if "sender" in event:
        sender=event["sender"]
        trust_require(isinstance(sender,dict) and ident(sender.get("id"))
                      and sender["id"]==actor_id and sender.get("login")==actor,
                      "trust-schedule-payload")
    for key,want in (("ref","refs/heads/"+default),("sha",env.get("GITHUB_SHA")),
                     ("after",env.get("GITHUB_SHA")),("event","schedule")):
        trust_require(key not in event or event[key]==want,"trust-schedule-payload")
    trust_require("workflow_run" not in event,"trust-schedule-payload")

REFRESH_MARKER = "tyr-integration-refresh:v1 "
EXECUTE_MARKER = "tyr-integration-execute:v1 "
REFRESH_LEASE = timedelta(hours=2)

def refresh_comment(row,cfg,cid,now,*,execute=False,profile=None):
    repo=profile.repository if profile else REPO
    marker=EXECUTE_MARKER if execute else REFRESH_MARKER
    intent="execute" if execute else "observe"
    control=cfg["authorization"]
    root="https://api.github.com/repos/"+repo
    trust_require(isinstance(row,dict) and ident(row.get("id")) and row["id"]==cid
                  and row.get("issue_url")==root+"/issues/"+str(control["issue_number"])
                  and row.get("url")==root+"/issues/comments/"+str(cid),
                  "trust-refresh-comment")
    user=row.get("user")
    trust_require(isinstance(user,dict) and ident(user.get("id"))
                  and user["id"] in cfg["integrator_ids"] and user.get("type")=="User"
                  and isinstance(user.get("login"),str) and bool(user["login"])
                  and row.get("author_association") in grants.ASSOCIATIONS,
                  "trust-refresh-actor")
    trust_require("performed_via_github_app" in row,"trust-refresh-transport")
    app=row["performed_via_github_app"]
    trust_require(app is None or (isinstance(app,dict) and ident(app.get("id"))),
                  "trust-refresh-transport")
    app_id=None if app is None else app["id"]
    trust_require(app_id in control["allowed_app_ids"],"trust-refresh-transport")
    body=row.get("body")
    trust_require(isinstance(body,str) and len(body)<=1000 and body.startswith(marker),
                  "trust-refresh-command")
    try:
        cmd=json.loads(body[len(marker):],object_pairs_hook=grants.unique)
    except (ValueError,TypeError):
        raise TrustStop("trust-refresh-command") from None
    trust_require(isinstance(cmd,dict) and set(cmd)=={"intent","repository","issue_id","expires"}
                  and cmd["intent"]==intent and cmd["repository"]==repo
                  and ident(cmd["issue_id"]) and cmd["issue_id"]==control["issue_id"],
                  "trust-refresh-command")
    try:
        created=grants.stamp(row.get("created_at"))
        expires=grants.stamp(cmd["expires"])
    except (ValueError,TypeError):
        raise TrustStop("trust-refresh-lease") from None
    trust_require(row.get("created_at")==row.get("updated_at")
                  and created<=now<expires<=created+REFRESH_LEASE,"trust-refresh-lease")
    return (cid,row["issue_url"],row["url"],body,row["created_at"],row["updated_at"],
            user["id"],user["type"],user["login"],row["author_association"],app_id)

def refresh_trust(api,cfg,env,event,clock,*,observe_only=False,profile=None):
    repo=profile.repository if profile else REPO
    default=profile.default_branch if profile else TARGET
    # Read-only wakeups never enter the native writer. Execute is a distinct
    # request for a cycle, not a grant, and still requires local opt-in.
    execute=cfg["mode"]=="native" and not observe_only
    if execute:
        trust_require(env.get("TYR_NATIVE_INTEGRATION_ENABLED")=="true"
                      and isinstance(event.get("comment"),dict)
                      and isinstance(event["comment"].get("body"),str)
                      and event["comment"]["body"].startswith(EXECUTE_MARKER),
                      "trust-refresh-mode")
    else:
        trust_require(env.get("TYR_NATIVE_INTEGRATION_ENABLED")!="true","trust-refresh-mode")
    trust_require(env.get("GITHUB_RUN_ATTEMPT")=="1","trust-refresh-replay")
    control=cfg["authorization"]
    trust_require(control.get("mode")=="issue-comment" and api.root=="https://api.github.com/repos/"+repo,
                  "trust-refresh-issue")
    issue=event.get("issue")
    comment=event.get("comment")
    trust_require(event.get("action")=="created" and isinstance(issue,dict)
                  and isinstance(comment,dict) and ident(comment.get("id")),
                  "trust-refresh-event")
    trust_require(ident(issue.get("number")) and issue["number"]==control["issue_number"]
                  and ident(issue.get("id")) and issue["id"]==control["issue_id"]
                  and "pull_request" not in issue,"trust-refresh-issue")
    cid=comment["id"]
    try:
        grants.issue_identity(api,control,api.root)
        live=api.get("/issues/comments/"+str(cid))
        evidence=refresh_comment(live,cfg,cid,clock(),execute=execute,**({"profile":profile} if profile else {}))
        # The webhook selects the exact created command. Native fields, not
        # optional event decoration, determine actor/transport authorization.
        trust_require(comment.get("body")==evidence[3]
                      and comment.get("created_at")==evidence[4]
                      and comment.get("updated_at")==evidence[5],
                      "trust-refresh-event")
        sender=event["sender"]
        user=comment.get("user")
        trust_require(isinstance(user,dict) and ident(user.get("id"))
                      and user["id"]==evidence[6] and user.get("type")==evidence[7]
                      and user.get("login")==evidence[8]
                      and sender.get("id")==evidence[6] and sender.get("login")==evidence[8],
                      "trust-refresh-actor")
        if "performed_via_github_app" in comment:
            app=comment["performed_via_github_app"]
            trust_require((app is None and evidence[10] is None)
                          or (isinstance(app,dict) and ident(app.get("id")) and app["id"]==evidence[10]),
                          "trust-refresh-transport")
        again=refresh_comment(api.get("/issues/comments/"+str(cid)),cfg,cid,clock(),execute=execute,**({"profile":profile} if profile else {}))
        trust_require(again==evidence,"trust-refresh-comment")
        grants.issue_identity(api,control,api.root)
    except TrustStop:
        raise
    except (ValueError,TypeError,KeyError,AttributeError,OSError,RuntimeError):
        raise TrustStop("trust-refresh-readback") from None
    trust_require(api.get("/git/ref/heads/"+quote(default,safe="/"))["object"]["sha"]==env["GITHUB_SHA"],
                  "trust-live-main")
    return cid

def trusted(api,cfg,env,event,*,clock=utc,observe_only=False,profile=None,schedule=SCHEDULE):
    repo_name=profile.repository if profile else REPO
    default=profile.default_branch if profile else TARGET
    scope={"profile":profile} if profile else {}
    if production.enabled(cfg) and profile is None:
        schedule="17 7 * * *"
    trust_require(env.get("GITHUB_REPOSITORY")==repo_name and env.get("GITHUB_REF")=="refs/heads/"+default
                  and env.get("GITHUB_WORKFLOW_REF")==repo_name+"/.github/workflows/"+cfg["caller"]+"@refs/heads/"+default
                  and isinstance(env.get("GITHUB_SHA"),str)
                  and re.fullmatch(r"[0-9a-f]{40}",env["GITHUB_SHA"]),
                  "trust-context")
    trust_require(api.get("/git/ref/heads/"+quote(default,safe="/"))["object"]["sha"]==env["GITHUB_SHA"],
                  "trust-live-main")
    kind=env.get("GITHUB_EVENT_NAME")
    trust_require(kind in ("schedule","workflow_dispatch","workflow_run","issue_comment"),"trust-trigger")
    trust_require(isinstance(event,dict),"trust-payload")
    if kind=="schedule":
        scheduled_trust(api,cfg,env,event,**(dict(scope,schedule=schedule) if profile or production.enabled(cfg) else {}))
        # Recheck main after the metadata reads.
        trust_require(api.get("/git/ref/heads/"+quote(default,safe="/"))["object"]["sha"]==env["GITHUB_SHA"],
                      "trust-live-main")
        return
    repo=event.get("repository")
    sender=event.get("sender")
    trust_require(isinstance(repo,dict) and repo.get("full_name")==repo_name
                  and repo.get("default_branch")==default,"trust-webhook-repository")
    trust_require(isinstance(sender,dict) and ident(sender.get("id"))
                  and sender.get("login")==env.get("GITHUB_ACTOR"),"trust-webhook-sender")
    if kind=="issue_comment":
        return refresh_trust(api,cfg,env,event,clock,observe_only=observe_only,**scope)
    if profile:
        trust_require(profile.repository_matches(repo),"trust-webhook-repository")
    if kind=="workflow_run":
        run=event.get("workflow_run",{})
        trust_require(isinstance(run,dict) and event.get("action")=="completed"
                and run.get("status")=="completed"
                and run.get("event") in (("pull_request",) if profile else ("pull_request","workflow_dispatch"))
                and isinstance(run.get("path"),str) and run["path"].split("@")[0] in ({".github/workflows/"+g.workflow for g in profile.gates} if profile else {ordinary.PATH})
                and isinstance(run.get("head_repository"),dict)
                and run["head_repository"].get("full_name")==repo_name,
                "trust-ci-completion")
        if profile:
            trust_require(profile.repository_matches(run.get("head_repository"))
                          and any(run.get("workflow_id")==g.workflow_id and run["path"].split("@")[0]==".github/workflows/"+g.workflow for g in profile.gates),
                          "trust-ci-completion")

def native_opt_in(cfg,env,*,profile=None):
    """The reviewed local pilot is exact-current only, with literal job opt-in."""
    enabled=env.get("TYR_NATIVE_INTEGRATION_ENABLED")=="true"
    require((cfg["mode"]=="native")==enabled,"native mode/opt-in mismatch")
    if enabled and profile:
        require(cfg["repository"]==profile.repository and cfg["target"]==profile.target
                and cfg["allow_clean_advance"] is False
                and cfg["caller"]=="native-clean"+("-"+env["TYR_PROFILE_KEY"] if env.get("TYR_PROFILE_KEY") else "")+".yml",
                "consumer native scope mismatch")
    elif enabled:
        require(cfg["ledger"]=={"issue_number":48,"issue_id":6771650296,
                                "writer_id":PILOT_LEDGER_WRITER,"app_ids":[PILOT_LEDGER_APP]}
                and cfg["integrator_ids"]==[22598785]
                and cfg["authorization"]=={"mode":"issue-comment","issue_number":48,
                                          "issue_id":6771650296,"allowed_app_ids":[None,1144995]}
                and (production.enabled(cfg) or cfg["allowed_paths"]==["docs/integration-shadow-pilot.md"])
                and cfg["caller"]=="native-clean.yml" and cfg.get("allow_clean_advance") is False,
                "native pilot scope/identity mismatch")
    return enabled

NATIVE_STATES=frozenset({"idle","shadow","hold","integrated","rejected","reconciled",
                         "awaiting-advance","advance-observed","advance-stopped",
                         "awaiting-fresh-ci","shadow-advance","shadow-derived","shadow-derived-pass"})
RESULT_STATES=frozenset({"integrated","divergent","closed-unmerged","moved",
                        "open-unresolved","unavailable","blocked","shadow-pass"})
RECEIPT_IDS=("run_id","run_attempt","job_id","check_run_id","check_suite_id","workflow_id","app_id")

def bounded_output(result,run_id,run_attempt,*,profile=None):
    """Project only validated, bounded decision/evidence fields; no grant prose."""
    state=result.get("state") if isinstance(result,dict) else None
    out={"state":state if isinstance(state,str) and state in NATIVE_STATES else "hold",
         "run_id":run_id,"run_attempt":run_attempt}
    def hashes(source,destination,names):
        for key in names:
            value=source.get(key)
            if isinstance(value,str) and re.fullmatch(r"[0-9a-f]{40}",value):
                destination[key]=value
    def diagnostic(value,*,comparison=False):
        if not isinstance(value,dict) or not isinstance(value.get("stage"),str) or value["stage"] not in DIAGNOSTIC_STAGES:
            return None
        projected={"stage":value["stage"]}
        if isinstance(value.get("detail"),str) and value["detail"] in DIAGNOSTIC_DETAILS:
            projected["detail"]=value["detail"]
        changed=value.get("changed")
        allowed=set(DIAGNOSTIC_FIELDS)|{"other","attempt-records","consumed-grants"}
        if isinstance(changed,list) and len(changed)<=len(allowed) and all(
                isinstance(k,str) and k in allowed for k in changed):
            projected["changed"]=changed
        for k in ("counts_before","counts_after"):
            counts=value.get(k)
            if isinstance(counts,list) and len(counts)==2 and all(type(n) is int and 0<=n<=MAX_RECORDS for n in counts):
                projected[k]=counts
        if comparison:
            for k in ("before","after"):
                if isinstance(value.get(k),dict):
                    projected[k]=row(value[k],include_diagnostic=False)
                    baseline_digest=value[k].get("baseline")
                    if isinstance(baseline_digest,str) and re.fullmatch(r"[0-9a-f]{64}",baseline_digest):
                        projected[k]["baseline_digest"]=baseline_digest
                    auth=value[k].get("authorization")
                    if isinstance(auth,dict) and ident(auth.get("review_id")):
                        projected[k]["grant_id"]=auth["review_id"]
                    nested=diagnostic(value[k].get("diagnostic"))
                    if nested:
                        projected[k]["diagnostic"]=nested
        return projected
    def row(value,*,include_diagnostic=True):
        if not isinstance(value,dict):
            return {}
        status=value.get("state")
        projected={"state":status if isinstance(status,str) and status in RESULT_STATES else "hold"}
        for k in ("pr","merged_by_id"):
            if ident(value.get(k)):
                projected[k]=value[k]
        hashes(value,projected,("head","base","candidate","tree","merge_commit",
                               "actual_tree","observed_head","target_tip"))
        parents=value.get("actual_parents")
        if isinstance(parents,list) and len(parents)==2 and all(
                isinstance(p,str) and re.fullmatch(r"[0-9a-f]{40}",p) for p in parents):
            projected["actual_parents"]=parents
        if type(value.get("target_contains_merge")) is bool:
            projected["target_contains_merge"]=value["target_contains_merge"]
        snap=value.get("snapshot")
        if isinstance(snap,dict):
            try:
                native.check_snapshot(snap,profile.repository if profile else REPO,profile.target if profile else TARGET)
                projected["snapshot"]={k:snap[k] for k in
                    ("repository","target","pr","head","base","candidate","tree","scope","paths","policy")}
                receipt=value.get("receipt")
                if isinstance(receipt,dict):
                    def project_receipt(item):
                        evidence={k:item[k] for k in RECEIPT_IDS if ident(item.get(k))}
                        hashes(item,evidence,("workflow_blob","head","base","candidate","tree"))
                        return evidence
                    if profile:
                        historical=value is result and result.get("state") in ("hold","reconciled")
                        ordinary.validate_bundle(receipt,snap,profile=profile,historical=historical)
                        projected["receipt"]={"kind":"ordinary-pr-set",
                                              "receipts":[project_receipt(item) for item in receipt["receipts"]]}
                    else:
                        receipt=ordinary.validate_receipt(receipt,snap)
                        projected["receipt"]=project_receipt(receipt)
            except (ValueError,KeyError,TypeError,AttributeError):
                projected["state"]="hold"
        if profile and isinstance(value.get("reason_code"),str) and value["reason_code"] in CONSUMER_REASON_CODES:
            projected["reason_code"]=value["reason_code"]
        if include_diagnostic:
            detail=diagnostic(value.get("diagnostic"))
            if detail:
                projected["diagnostic"]=detail
        reason=value.get("reason")
        if isinstance(reason,str) and reason in SAFE_REASONS | {"no current grant","grant already attempted",
                "explicit QA obligations missing","required CI failed (verified exact candidate)"}:
            projected["reason"]=reason
        return projected
    if isinstance(result,dict):
        detail=diagnostic(result.get("diagnostic"),comparison=True)
        if detail:
            out["diagnostic"]=detail
        hashes(result,out,("head",))
        key=result.get("key")
        if isinstance(key,str) and re.fullmatch(r"[0-9a-f]{64}",key):
            out["key"]=key
        if result.get("retry_allowed") is False:
            out["retry_allowed"]=False
        if ident(result.get("ci_placeholder_run_id")):
            out["ci_placeholder_run_id"]=result["ci_placeholder_run_id"]
        if isinstance(result.get("result"),dict):
            out["result"]=row(result["result"])
        if isinstance(result.get("snapshot"),dict):
            evidence=row(result)
            # Top-level transaction results have a different state enum; a
            # missing or invalid required receipt must never project green.
            if profile and ("snapshot" not in evidence or "receipt" not in evidence):
                out["state"]="hold"
            for k in ("snapshot","receipt"):
                if k in evidence:
                    out[k]=evidence[k]
        if isinstance(result.get("results"),list):
            out["results"]=[row(v) for v in result["results"][:100]]
            out["truncated"]=len(result["results"])>100
    return out

def main():
    p=argparse.ArgumentParser()
    for name in ("policy","executor","qa","output"):
        p.add_argument("--"+name,required=True)
    p.add_argument("--settings-mirror",help="Trusted local docs/repository-settings.md")
    args=p.parse_args()
    env=os.environ
    try:
        revision=ordinary.sha(env["GITHUB_SHA"])
        for path in (args.policy,args.executor,args.qa):
            existing.verify_trusted_input(path,revision)
        policy=integration_policy.load(args.policy)
        markdown=None
        if args.settings_mirror:
            existing.verify_trusted_input(args.settings_mirror,revision)
            markdown=Path(args.settings_mirror).read_text(encoding="utf-8")
        cfg=config_from_mirror(json.loads(Path(args.executor).read_text()),policy,markdown)
        pin=subprocess.check_output(["git","-C",str(Path(__file__).resolve().parent),
                                     "rev-parse","HEAD"],text=True,timeout=15).strip()
        require(pin==cfg["tooling_sha"],"tooling revision not pinned")
        enabled=native_opt_in(cfg,env)
        require(not enabled or markdown is not None,"native pilot requires settings mirror")
        token=env["GITHUB_TOKEN"]
        api=queue.API(REPO,token)
        event=json.loads(Path(env["GITHUB_EVENT_PATH"]).read_text())
        def trust():
            native_opt_in(cfg,env)
            wakeup=trusted(api,cfg,env,event)
            if wakeup is not None:
                print("Tyr native execute: authenticated comment "+str(wakeup))
        trust()
        if enabled:
            baseline(api,cfg)
        def read_log(jid):
            return read_native_log(REPO,token,jid,ordinary.MAX_LOG)
        run_id=context_id(env,"GITHUB_RUN_ID")
        run_attempt=context_id(env,"GITHUB_RUN_ATTEMPT")
        result=run_once(api,policy,cfg,read_log,qa=json.loads(Path(args.qa).read_text()),
                        run_id=run_id,run_attempt=run_attempt,
                        writer=NativeWriter(api) if enabled else None,trust=trust)
        projected=ledger_stage("output-projection",lambda:bounded_output(result,run_id,run_attempt))
        line=json.dumps(projected,sort_keys=True,separators=(",",":"))
        Path(args.output).write_text(line+"\n",encoding="utf-8")
        print("Tyr native decision: "+line)
        return 1 if projected["state"] in ("hold","rejected") else 0
    except NativeLedgerStop as exc:
        print("Tyr native decision: HOLD "+exc.stage)
        return 1
    except (ValueError,KeyError,TypeError,AttributeError,RuntimeError,OSError,subprocess.SubprocessError):
        # No raw API response, command body, grant, token, or exception traceback.
        print("Tyr native decision: HOLD startup-or-controller-evidence")
        return 1

if __name__=="__main__":
    sys.exit(main())
