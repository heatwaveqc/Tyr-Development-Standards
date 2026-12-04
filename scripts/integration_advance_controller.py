#!/usr/bin/env python3
"""Compose one clean advancement with the existing native singleton executor.

No separate journal or independent authority. Native update-branch is an
expected-head operation; verify its actual derived commit before fresh CI.
"""
from contextlib import contextmanager
import json
import os
from pathlib import Path
import subprocess
import tempfile
from urllib.parse import quote

import integration_clean_advance as proof
import integration_control_grant as grants
import integration_native_result as native
import integration_ordinary_receipt as ordinary
import authorized_integration_executor as existing
import integration_queue as queue

KINDS={"advance-before","advance-observed","advance-ci","advance-stop"}

def require(ok,reason):
    if not ok:
        raise ValueError(reason)

def original(binding):
    return {k:v for k,v in binding.items() if k!="advance"}

def key_for(auth):
    return existing.digest({"grant_id":auth["review_id"],"binding":auth["binding"]})

@contextmanager
def objects(binding,base,derived=None):
    """Public repo only; isolated bare objects, no candidate checkout or hooks."""
    require(binding["repository"]==ordinary.REPO,"unsupported repository")
    with tempfile.TemporaryDirectory(prefix="tyr-advance-") as tmp:
        root=Path(tmp)/"objects.git"
        env={k:v for k,v in os.environ.items() if not k.startswith("GIT_")}
        env.update(GIT_CONFIG_NOSYSTEM="1",GIT_CONFIG_GLOBAL=os.devnull,GIT_TERMINAL_PROMPT="0")
        subprocess.run(["git","init","--bare","--template=",str(root)],env=env,
                       stdout=subprocess.PIPE,stderr=subprocess.PIPE,check=True,timeout=30)
        revisions={proof.sha(binding[k]) for k in ("head","base","candidate")}
        revisions.add(proof.sha(base))
        if derived is not None:
            revisions.add(proof.sha(derived))
        proof.git(root,"fetch","--no-tags","--no-recurse-submodules","--no-write-fetch-head",
                  "https://github.com/"+ordinary.REPO+".git",*sorted(revisions))
        proof.check_store(root)
        yield root

def comments(api,cfg,clean):
    count=clean.ledger_identity(api,cfg)
    rows=list(api.pages("/issues/"+str(cfg["ledger"]["issue_number"])+"/comments"))
    require(len(rows)==count<=clean.MAX_RECORDS and len({c["id"] for c in rows})==len(rows)
            and clean.ledger_identity(api,cfg)==count,"advance ledger inventory unstable")
    for row in sorted(rows,key=lambda c:c["id"]):
        if (row.get("body") or "").startswith(clean.MARKER) and (
                row.get("user") or {}).get("id")==cfg["ledger"]["writer_id"]:
            event=clean.parse_event(row,cfg,api)
            if event.get("kind") in KINDS:
                yield event

def records(api,cfg,clean):
    records={}
    used=set()
    for e in comments(api,cfg,clean):
        key=e["key"]
        if e["kind"]=="advance-before":
            require(set(e)=={"kind","key","authorization","handoff","proof","receipt","qa",
                             "run_id","run_attempt"} and key==key_for(e["authorization"])
                    and key not in records and clean.ident(e["run_id"]) and clean.ident(e["run_attempt"]),
                    "invalid or repeated advancement record")
            a=e["authorization"]
            grants.validate_record(a)
            require(clean.ident(a["review_id"]) and a["review_id"] not in used
                    and a["binding"]==e["proof"]["binding"],"advance authority replay or mismatch")
            b=original(a["binding"])
            native.check_snapshot(b,ordinary.REPO,"main")
            require(e["handoff"]["head"]==b["head"] and existing.digest(e["handoff"])==b["scope"]
                    and e["proof"]["head"]==b["head"] and e["proof"]["parents"]==[b["head"],e["proof"]["base"]]
                    and e["proof"]["feature_delta"]==a["binding"]["advance"]["delta"]
                    and e["proof"]["fresh_ci_required"] is True
                    and isinstance(e["qa"],list) and len(e["qa"])<=50
                    and all(isinstance(x,str) and 0<len(x)<=500 for x in e["qa"]),
                    "invalid advancement provenance")
            proof.sha(e["proof"]["base"]);proof.sha(e["proof"]["tree"])
            ordinary.validate_receipt(e["receipt"],b)
            used.add(a["review_id"])
            records[key]={"before":e,"observed":None,"ci":None,"stop":None}
        else:
            require(key in records and records[key]["stop"] is None,"orphan advancement disposition")
            row=records[key]
            if e["kind"]=="advance-observed":
                require(set(e)=={"kind","key","head"} and row["observed"] is None,
                        "ambiguous derived head")
                proof.sha(e["head"])
                row["observed"]=e
            elif e["kind"]=="advance-ci":
                require(set(e)=={"kind","key","snapshot","run_id","run_attempt"}
                        and row["observed"] is not None and row["ci"] is None
                        and clean.ident(e["run_id"]) and clean.ident(e["run_attempt"]),
                        "ambiguous fresh CI dispatch")
                native.check_snapshot(e["snapshot"],ordinary.REPO,"main")
                verify_merge_link(row,e["snapshot"],row["before"]["authorization"])
                row["ci"]=e
            else:
                require(set(e)=={"kind","key","reason"} and row["observed"] is not None
                        and e["reason"] in ("failed-ci","authorization-ended","target-moved"),
                        "invalid advancement stop")
                row["stop"]=e
    return records,used

def verify_merge_link(record,snapshot,auth):
    b=record["before"]
    original_binding=original(b["authorization"]["binding"])
    require(record["observed"] is not None and record["stop"] is None
            and auth==b["authorization"]
            and snapshot["head"]==record["observed"]["head"]
            and snapshot["base"]==b["proof"]["base"]
            and snapshot["tree"]==b["proof"]["tree"]
            and all(snapshot[k]==original_binding[k] for k in
                    ("repository","target","pr","paths","policy"))
            and snapshot["scope"]==existing.digest(dict(b["handoff"],head=snapshot["head"])),
            "merge is not the authorized derived snapshot")

def append(clean,writer,api,cfg,event):
    require(len(clean.event_body(event))<=16000,"advance record exceeds issue bound")
    clean.append(writer,api,cfg,event)

def pr_state(api,binding,head):
    pr=api.get("/pulls/"+str(binding["pr"]))
    branch=binding["advance"]["branch"]
    require(pr["number"]==binding["pr"] and pr["state"]=="open" and pr["draft"] is False
            and pr["base"]["ref"]=="main" and pr["head"]["ref"]==branch
            and all((pr[k].get("repo") or {}).get("full_name")==ordinary.REPO for k in ("head","base"))
            and pr["head"]["sha"]==head
            and queue.READY in {x["name"] for x in pr["labels"]}
            and api.get("/git/ref/heads/"+quote(branch,safe="/"))["object"]["sha"]==head,
            "feature PR/ref moved or not eligible")
    return pr

def original_handoff(pr,binding):
    # Never overwrite human PR prose. Validate its exact original machine
    # handoff; a verified advancement receipt supplies the derived head.
    shadow=dict(pr,head=dict(pr["head"],sha=binding["head"]))
    handoff=queue.handoff(shadow)
    require(existing.digest(handoff)==binding["scope"],"reviewed handoff changed")
    return handoff

def queue_paths(api,pr,clean,cfg):
    own=clean.pr_paths(api,pr)
    existing.validate_paths({"paths":own,"paths_incomplete":False},cfg["allowed_paths"])
    pulls=list(api.pages("/pulls?state=open&sort=created&direction=asc"))
    require(len(pulls)<1000 and len({p["number"] for p in pulls})==len(pulls),
            "incomplete queued inventory")
    others=set()
    seen=False
    for p in pulls:
        if p["base"]["ref"]!="main":
            continue
        if p["number"]==pr["number"]:
            require(p["head"]["sha"]==pr["head"]["sha"],"selected PR changed")
            seen=True
            continue
        live=api.get("/pulls/"+str(p["number"]))
        require(live["state"]=="open" and live["base"]["ref"]=="main"
                and live["head"]["sha"]==p["head"]["sha"],"queued PR changed")
        others.update(clean.pr_paths(api,live))
    require(seen and not proof.overlap(own,others),"queued path overlap or selected PR absent")
    return own,sorted(others)

def dependencies(api,handoff):
    for n in handoff["depends_on"]:
        d=api.get("/pulls/"+str(n))
        require(d.get("merged") is True and d["base"]["ref"]=="main"
                and (d["base"].get("repo") or {}).get("full_name")==ordinary.REPO,
                "dependency not merged into target")

def target(api):
    return proof.sha(api.get("/git/ref/heads/main")["object"]["sha"])

def historical_receipt(api,binding,paths,cfg,read_log):
    snap=dict(original(binding),paths=paths)
    wid=ordinary.workflow(api,snap,cfg["candidate_workflow_blob"])
    run=ordinary.latest_run(api,snap,wid)
    jid=ordinary.job(api,snap,run)
    cid=ordinary.check(api,snap,run,jid)
    ordinary.log_proof(read_log(jid),snap)
    require(ordinary.latest_run(api,snap,wid)==run and ordinary.job(api,snap,run)==jid
            and ordinary.check(api,snap,run,jid)==cid,"original CI evidence changed")
    receipt={"kind":"ordinary-pr","run_id":run["id"],"run_attempt":run["run_attempt"],
             "job_id":jid,"check_run_id":cid,"check_suite_id":run["check_suite_id"],
             "workflow_id":wid,"workflow_blob":cfg["candidate_workflow_blob"],
             "context":ordinary.CONTEXT,"app_id":ordinary.APP_ID,
             **{k:snap[k] for k in ("head","base","candidate","tree")}}
    return ordinary.validate_receipt(receipt,snap)

def check_authority(api,binding,cfg,clock):
    return proof.authorize(api,binding,cfg["authorization"],cfg["integrator_ids"],clock())

def plan(api,policy,cfg,clean,binding,read_log,qa,clock,*,observe_only=False):
    b=original(binding)
    native.check_snapshot(b,ordinary.REPO,"main")
    require(b["policy"]==existing.digest({"integration":policy,"executor":cfg}),
            "reviewed policy changed")
    a=check_authority(api,binding,cfg,clock)
    pr=pr_state(api,binding,b["head"])
    handoff=original_handoff(pr,b)
    dependencies(api,handoff)
    require(pr.get("mergeable") is True and pr.get("mergeable_state")=="behind",
            "feature is not a clean stale PR")
    base=target(api)
    own,queued=queue_paths(api,pr,clean,cfg)
    require(existing.digest(own)==b["paths"],"reviewed paths changed")
    clean.baseline(api,cfg)
    old=historical_receipt(api,binding,own,cfg,read_log)
    checks=queue.latest_checks(list(api.pages("/commits/"+b["head"]+"/check-runs?filter=all","check_runs")))
    require(bool(checks) and all(c["status"]=="completed" and c["conclusion"] in
                ("success","neutral","skipped") for c in checks),"original CI pending or failed")
    with objects(binding,base) as store:
        p=proof.prepare(store,binding,base,cfg["allowed_paths"],queued)
    obligations=qa.get(handoff["acceptance"])
    require(isinstance(obligations,list) and len(obligations)<=50 and
            all(isinstance(x,str) and 0<len(x)<=500 for x in obligations),"explicit QA missing")
    require(target(api)==base and pr_state(api,binding,b["head"])==pr
            and check_authority(api,binding,cfg,clock)==a,"advance evidence moved")
    planned={"authorization":a,"handoff":handoff,"proof":p,"receipt":old,"qa":obligations}
    if cfg["mode"]=="shadow" or observe_only:
        # Report the exact queue inventory used by the proof, without
        # publishing any raw paths. No change to native checkpoint schema.
        require(queue_paths(api,pr,clean,cfg)==(own,queued)
                and target(api)==base and pr_state(api,binding,b["head"])==pr
                and check_authority(api,binding,cfg,clock)==a,"shadow advance evidence moved")
        planned["queue_evidence"]={"paths_digest":existing.digest(queued),"path_count":len(queued)}
    return planned

def discover(api,cfg,clean,policy,used,clock):
    auth_cfg=cfg["authorization"]
    root=api.root
    count=grants.issue_identity(api,auth_cfg,root)
    comments=list(api.pages("/issues/"+str(auth_cfg["issue_number"])+"/comments"))
    require(len(comments)==count and len({c["id"] for c in comments})==len(comments)
            and grants.issue_identity(api,auth_cfg,root)==count,"grant inventory changed")
    candidates=[]
    for row in comments:
        try:
            if row["id"] in used or not (row.get("body") or "").startswith(grants.MARKER):
                continue
            body=json.loads(row["body"][len(grants.MARKER):],object_pairs_hook=grants.unique)
            binding=body["binding"]
            if "advance" not in binding:
                continue
            b=original(binding)
            native.check_snapshot(b,ordinary.REPO,"main")
            if b["policy"]!=existing.digest({"integration":policy,"executor":cfg}):
                continue
            a=check_authority(api,binding,cfg,clock)
            if a["review_id"]==row["id"]:
                candidates.append(binding)
        except (ValueError,KeyError,TypeError,AttributeError):
            continue
    # Multiple differently bound grants for the same PR are ambiguous.
    counts={b["pr"]:sum(x["pr"]==b["pr"] for x in candidates) for b in candidates}
    return [b for b in candidates if counts[b["pr"]]==1]

def derived_row(api,policy,cfg,clean,record):
    before=record["before"]
    binding=before["authorization"]["binding"]
    p=before["proof"]
    require(target(api)==p["base"],"target moved after advancement")
    pr=api.get("/pulls/"+str(binding["pr"]))
    head=proof.sha(pr["head"]["sha"])
    pr=pr_state(api,binding,head)
    require(head!=binding["head"],"native update not yet observed")
    own,queued=queue_paths(api,pr,clean,cfg)
    require(existing.digest(own)==binding["paths"],"derived path scope changed")
    h=original_handoff(pr,binding)
    require(h==before["handoff"],"original handoff changed")
    dependencies(api,h)
    clean.baseline(api,cfg)
    with objects(binding,p["base"],head) as store:
        proof.verify_derived(store,p,head,cfg["allowed_paths"],queued)
    if record["observed"] is not None:
        require(record["observed"]["head"]==head,"derived feature head moved")
    require(target(api)==p["base"] and pr_state(api,binding,head)==pr,
            "derived PR or target changed during proof")
    candidate=proof.sha(pr["merge_commit_sha"])
    c=api.get("/git/commits/"+candidate)
    require(pr.get("mergeable") is True and c["sha"]==candidate
            and c["tree"]["sha"]==p["tree"] and [x["sha"] for x in c["parents"]]==[p["base"],head],
            "fresh prospective merge not yet available")
    row={"pr":pr["number"],"head":head,"target":"main","paths":own,
         "branch":binding["advance"]["branch"],"handoff":dict(h,head=head),
         "candidate":{"sha":candidate,"base":p["base"],"head":head,"tree":p["tree"]}}
    return row

def handoff_checker(record):
    b=record["before"]
    def check(pr,derived):
        try:
            return original_handoff(pr,b["authorization"]["binding"])==b["handoff"] and (
                dict(b["handoff"],head=pr["head"]["sha"])==derived)
        except (ValueError,KeyError,TypeError):
            return False
    return check

def cycle(api,policy,cfg,clean,read_log,*,qa,run_id,run_attempt,writer,trust,clock,attempts,consumed,observe_only=False):
    require(not observe_only or writer is None,"read-only advance cannot have a writer")
    enabled=cfg["mode"]=="native" and not observe_only
    rows,used=records(api,cfg,clean)
    active=[(k,v) for k,v in rows.items() if v["stop"] is None and
            v["before"]["authorization"]["review_id"] not in consumed]
    if len(active)>1:
        return {"state":"hold","reason":"multiple pending advances"}
    if not active:
        for binding in discover(api,cfg,clean,policy,used|consumed,clock):
            try:
                planned=plan(api,policy,cfg,clean,binding,read_log,qa,clock,
                             **({"observe_only":True} if observe_only else {}))
            except (ValueError,KeyError,TypeError,OSError,RuntimeError,subprocess.SubprocessError):
                continue
            if not enabled:
                return {"state":"shadow-advance","plan":planned}
            trust()
            require(plan(api,policy,cfg,clean,binding,read_log,qa,clock)==planned
                    and records(api,cfg,clean)==(rows,used)
                    and clean.records(api,cfg)==(attempts,consumed),"advance changed before checkpoint")
            key=key_for(planned["authorization"])
            before={"kind":"advance-before","key":key,**planned,
                    "run_id":run_id,"run_attempt":run_attempt}
            append(clean,writer,api,cfg,before)
            # Any exception or lost response after recording is a hold, not a
            # retry. Native update-branch accepts expected_head_sha only.
            try:
                trust()
                require(plan(api,policy,cfg,clean,binding,read_log,qa,clock)==planned
                        and records(api,cfg,clean)[0][key]["before"]==before,
                        "advance evidence moved")
                writer.update_feature(binding["pr"],binding["head"])
            except (ValueError,KeyError,TypeError,OSError,RuntimeError,subprocess.SubprocessError):
                return {"state":"hold","reason":"feature update unresolved","retry_allowed":False}
            return {"state":"awaiting-advance","key":key,"retry_allowed":False}
        return None
    key,record=active[0]
    a=record["before"]["authorization"]
    binding=a["binding"]
    try:
        row=derived_row(api,policy,cfg,clean,record)
    except (ValueError,KeyError,TypeError,OSError,RuntimeError,subprocess.SubprocessError):
        # Before an exact observed derived head, movement is ambiguous.
        if record["observed"] is not None and target(api)!=record["before"]["proof"]["base"] and enabled:
            trust()
            append(clean,writer,api,cfg,{"kind":"advance-stop","key":key,"reason":"target-moved"})
            return {"state":"advance-stopped","reason":"target moved; renewed review required"}
        return {"state":"hold","reason":"awaiting verified derived head/candidate","retry_allowed":False}
    if record["observed"] is None:
        if not enabled:
            return {"state":"shadow-derived","row":row}
        trust()
        append(clean,writer,api,cfg,{"kind":"advance-observed","key":key,"head":row["head"]})
        return {"state":"advance-observed","head":row["head"]}
    try:
        require(check_authority(api,binding,cfg,clock)==a,"original grant changed")
    except ValueError:
        if enabled:
            trust()
            append(clean,writer,api,cfg,{"kind":"advance-stop","key":key,"reason":"authorization-ended"})
        return {"state":"advance-stopped","reason":"original grant no longer valid"}
    snapshot=existing.binding(ordinary.REPO,row,existing.digest({"integration":policy,"executor":cfg}))
    verify_merge_link(record,snapshot,a)
    snap=dict(snapshot,paths=row["paths"],branch=row["branch"])
    wid=ordinary.workflow(api,snap,cfg["candidate_workflow_blob"])
    def dispatch_evidence():
        # Recheck the actual current candidate, immutable gate and complete
        # PR/dispatch inventory. Only an empty inventory or the exact
        # single never-started bot placeholder permits dispatch.
        require(derived_row(api,policy,cfg,clean,record)==row and
                check_authority(api,binding,cfg,clock)==a and
                ordinary.workflow(api,snap,cfg["candidate_workflow_blob"])==wid,
                "advance changed before CI")
        current=ordinary.run_inventory(api,snap,wid,allow_dispatch=True)
        if not current:
            return {"kind":"empty"}
        evidence=ordinary.approval_placeholder(api,snap,wid,current)
        require(ordinary.run_inventory(api,snap,wid,allow_dispatch=True)==current,
                "CI inventory changed during placeholder readback")
        return {"kind":"bot-approval-placeholder",**evidence}
    runs=ordinary.run_inventory(api,snap,wid,allow_dispatch=True)
    newest=max(runs,key=lambda r:r["id"]) if runs else None
    if not runs or (newest.get("status")=="completed" and newest.get("conclusion")=="action_required"):
        try:
            evidence=dispatch_evidence()
            # Initial inventory and verified direct readback must identify
            # the same placeholder; never substitute disappearance or a new run.
            require((not runs and evidence["kind"]=="empty") or
                    (len(runs)==1 and evidence["kind"]=="bot-approval-placeholder"
                     and evidence["run_id"]==newest["id"]),
                    "fresh CI inventory changed")
        except (ValueError,KeyError,TypeError,AttributeError,OSError,RuntimeError,subprocess.SubprocessError):
            return {"state":"hold","reason":"unverified CI approval placeholder or inventory",
                    "retry_allowed":False}
        waiting={"state":"awaiting-fresh-ci","retry_allowed":False}
        if evidence["kind"]=="bot-approval-placeholder":
            waiting["ci_placeholder_run_id"]=evidence["run_id"]
        if not enabled or record["ci"] is not None:
            return waiting
        trust()
        require(dispatch_evidence()==evidence and records(api,cfg,clean)==(rows,used)
                and clean.records(api,cfg)==(attempts,consumed),"advance changed before CI")
        intent={"kind":"advance-ci","key":key,"snapshot":snapshot,
                "run_id":run_id,"run_attempt":run_attempt}
        append(clean,writer,api,cfg,intent)
        try:
            trust()
            require(records(api,cfg,clean)[0].get(key)==dict(record,ci=intent)
                    and clean.records(api,cfg)==(attempts,consumed),"CI intent changed")
            # A real run or any changed/ambiguous placeholder appearing after
            # the durable intent suppresses dispatch. Never retry that intent.
            if dispatch_evidence()==evidence:
                writer.dispatch_ci(row["branch"],snapshot)
            else:
                return {"state":"hold","reason":"fresh CI inventory changed","retry_allowed":False}
        except (ValueError,KeyError,TypeError,AttributeError,OSError,RuntimeError,subprocess.SubprocessError):
            return {"state":"hold","reason":"fresh CI dispatch unresolved","retry_allowed":False}
        return waiting
    if newest.get("status")!="completed":
        return {"state":"awaiting-fresh-ci"}
    if newest.get("conclusion")!="success":
        if enabled:
            trust()
            append(clean,writer,api,cfg,{"kind":"advance-stop","key":key,"reason":"failed-ci"})
        return {"state":"advance-stopped","reason":"fresh CI failed; no automatic retry"}
    checker=handoff_checker(record)
    def evaluate():
        require(records(api,cfg,clean)[0].get(key)==record and
                derived_row(api,policy,cfg,clean,record)==row,"derived evidence changed")
        return clean.evaluate(api,row,policy,cfg,read_log,clock,
                              grant_binding=binding,handoff_check=checker,allow_dispatch=True)
    def last():
        require(derived_row(api,policy,cfg,clean,record)==row and
                check_authority(api,binding,cfg,clock)==a,"derived lease or grant changed")
    result=evaluate()
    if result["state"]!="shadow-pass" or result.get("authorization")!=a:
        return {"state":"hold","reason":"fresh exact CI or authorization not verified","result":result}
    if not enabled:
        return {"state":"shadow-derived-pass","result":result}
    return clean.submit(api,policy,cfg,row,result,record["before"]["qa"],run_id,run_attempt,
                        writer,trust,attempts,consumed,evaluate,last,advance_key=key)
