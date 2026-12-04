#!/usr/bin/env python3
"""Read-only local Shadow caller: bounded diagnostics, then the pinned evaluator."""
import argparse
import json
import os
from pathlib import Path
import re
import subprocess
import sys
from urllib.error import HTTPError

# Historical exact ordinary PR job, not a live candidate or authority.
HISTORICAL_JOB = 144520699791
HISTORICAL_RUN = 47181216545
HISTORICAL = {
    "candidate": "9c979ffb5dafb8d99b3b44202abb299bcd2bcc07",
    "base": "bc738c68de1424cf3d1f2e03b1979886b325c4f6",
    "head": "0158d78f8bfb53e3b515a50a7c904854d9c927ec",
    "tree": "6412271b537c39a2cb1002664887c4ea861c7cc8",
}
SHA = re.compile(r"[0-9a-f]{40}")

def require(ok, reason):
    if not ok:
        raise ValueError(reason)

def revision(path):
    return subprocess.check_output(["git","-C",str(path),"rev-parse","HEAD"],
                                   text=True,timeout=15).strip()

class ProbeHold(ValueError):
    """Only locally generated diagnostic codes, never arbitrary API prose."""

def read_native_log(repo, token, jid, max_log,*,profile=None):
    require(repo==(profile.repository if profile else "heatwaveqc/Tyr-Development-Standards") and type(jid) is int and jid>0,
            "invalid native job identity")
    try:
        raw=subprocess.check_output(
            ["gh","api","--allow-escape-sequences",f"repos/{repo}/actions/jobs/{jid}/logs"],
            env=dict(os.environ,GH_TOKEN=token),stderr=subprocess.DEVNULL,timeout=60)
    except subprocess.TimeoutExpired:
        raise ProbeHold("job-log-timeout") from None
    except (OSError,subprocess.CalledProcessError):
        raise ProbeHold("job-log-transport-failed") from None
    require(isinstance(raw,bytes),"invalid job log bytes")
    if len(raw)>max_log:
        raise ProbeHold("job-log-size-limit")
    return raw

def flag(value):
    return "yes" if value else "no"

def merge_setting(repo):
    if "allow_merge_commit" not in repo:
        return "absent"
    value=repo["allow_merge_commit"]
    if value is True:
        return "true"
    if value is False:
        return "false"
    return "other"

def shape_rules(rows,expected,ruleset_id,repo,effective):
    """Bounded known-field presence/equality only; do not echo API values."""
    if not isinstance(rows,list):
        return "list=no"
    known=("deletion","non_fast_forward","pull_request","required_status_checks")
    result=["count="+str(min(len(rows),101)),"list=yes"]
    if not all(isinstance(r,dict) for r in rows):
        return " ".join(result+["objects=no"])
    result.append("known-types="+flag(all(r.get("type") in known for r in rows)))
    result.append("type-set-match="+flag(len(rows)==4 and
                  all(sum(r.get("type")==k for r in rows)==1 for k in known)))
    if effective:
        for field,want in (("ruleset_id",ruleset_id),("ruleset_source_type","Repository"),
                           ("ruleset_source",repo)):
            result.append(field+"-present="+flag(all(field in r for r in rows)))
            result.append(field+"-match="+flag(all(r.get(field)==want for r in rows)))
    for k in known:
        matches=[r for r in rows if r.get("type")==k]
        if len(matches)!=1:
            continue
        p=matches[0].get("parameters",{})
        want=expected[k]
        result.append(k+"-params-match="+flag(p==want))
        if isinstance(p,dict):
            result.append(k+"-extra-fields="+str(min(len(set(p)-set(want)),101)))
            # Only keys from the reviewed trusted baseline may be named.
            for field in sorted(want):
                if field not in p:
                    result.append(k+"-missing-"+field)
                elif p[field]!=want[field]:
                    result.append(k+"-different-"+field)
        else:
            result.append(k+"-params-object=no")
    return " ".join(result)

class ProtectionTrace:
    """Trace the actual pinned baseline validator's reads, not another gate."""
    def __init__(self,api,cfg):
        self.api=api
        self.root=api.root
        self.repo=cfg["repository"]
        self.b=cfg["baseline"]
        self.expected={r["type"]:r.get("parameters",{}) for r in self.b["rules"]}
        self.stage="baseline-config"
        self.events=[]
    def get(self,path):
        stages={"":"repository","/branches/main":"branch",
                "/rulesets/"+str(self.b["ruleset_id"]):"ruleset-detail"}
        self.stage=stages[path]
        try:
            value=self.api.get(path)
        except HTTPError as exc:
            self.events.append(self.stage+" http="+str(exc.code if 100<=exc.code<=599 else 0))
            raise
        if not isinstance(value,dict):
            self.events.append(self.stage+" object=no")
        elif self.stage=="repository":
            self.events.append("repository identity-match="+flag(value.get("full_name")==self.repo)
                               +" default-main="+flag(value.get("default_branch")=="main")
                               +" allow_merge_commit="+merge_setting(value)
                               +" baseline-merge-attested="+flag(self.b.get("merge_setting_receipt",{}).get("value") is True))
        elif self.stage=="branch":
            protection=value.get("protection")
            self.events.append("branch name-main="+flag(value.get("name")=="main")
                               +" protected="+flag(value.get("protected") is True)
                               +" classic-disabled="+flag(isinstance(protection,dict) and
                                                            protection.get("enabled") is False))
        else:
            self.events.append("ruleset-detail id-match="+flag(value.get("id")==self.b["ruleset_id"])
                               +" active="+flag(value.get("enforcement")=="active")
                               +" conditions-match="+flag(value.get("conditions")=={
                                   "ref_name":{"include":["refs/heads/main"],"exclude":[]}})
                               +" bypass-visible="+flag("bypass_actors" in value)
                               +" visible-bypass-empty="+flag(value.get("bypass_actors")==[])
                               +" caller-bypass-visible="+flag("current_user_can_bypass" in value)
                               +" visible-caller-never="+flag(value.get("current_user_can_bypass")=="never")
                               +" "+shape_rules(value.get("rules"),self.expected,self.b["ruleset_id"],
                                                  self.repo,False))
        return value
    def pages(self,path,key=None):
        require(path=="/rules/branches/main" and key is None,"unexpected baseline request")
        self.stage="effective-rules"
        try:
            rows=list(self.api.pages(path))
        except HTTPError as exc:
            self.events.append(self.stage+" http="+str(exc.code if 100<=exc.code<=599 else 0))
            raise
        self.events.append(self.stage+" "+shape_rules(rows,self.expected,self.b["ruleset_id"],
                                                       self.repo,True))
        return iter(rows)

def protection_diagnostic(api,cfg,baseline,emit=print):
    trace=ProtectionTrace(api,cfg)
    try:
        return baseline(trace,cfg)
    except HTTPError as exc:
        code=exc.code if 100<=exc.code<=599 else 0
        raise ProbeHold(trace.stage+"-http-"+str(code)) from None
    except (ValueError,KeyError,TypeError,RuntimeError,OSError,AttributeError):
        # Pinned baseline checks repository and branch together; stage is the
        # last observed read, structural flags identify which condition differs.
        raise ProbeHold(trace.stage+"-validation-hold") from None
    finally:
        for line in trace.events:
            emit("Shadow protection: "+line)

def summary_probe(rows, label, operation):
    try:
        result = operation()
        rows.append((label,"PASS"))
        return result
    except ProbeHold as exc:
        code=str(exc)
        if not re.fullmatch(r"(?:baseline-config|repository|branch|effective-rules|ruleset-detail)-(?:http-[0-9]{1,3}|validation-hold)|job-log-(?:timeout|transport-failed|size-limit)|trust-(?:context|live-main|trigger|payload|webhook-repository|webhook-sender|ci-completion|schedule-(?:context|repository|workflow|run|actor|payload|readback)|refresh-(?:mode|event|replay|issue|comment|actor|transport|command|lease|readback))",code):
            code="diagnostic-hold"
        rows.append((label,"HOLD: "+code))
        return None
    except (ValueError,KeyError,TypeError,RuntimeError,OSError,AttributeError,subprocess.SubprocessError):
        # No raw response, exception text, token, PR body, grant prose or logs.
        rows.append((label,"HOLD: observation-failed"))
        return None

def exact_snapshot(row):
    snap=row.get("snapshot")
    if not isinstance(snap,dict):
        return "unverified"
    if (type(snap.get("pr")) is not int or snap["pr"]!=row["pr"]
            or snap.get("repository")!="heatwaveqc/Tyr-Development-Standards"
            or snap.get("target")!="main"
            or any(not isinstance(snap.get(k),str) or not SHA.fullmatch(snap[k])
                   for k in ("head","base","candidate","tree"))
            or any(not isinstance(snap.get(k),str) or not re.fullmatch(r"[0-9a-f]{64}",snap[k])
                   for k in ("scope","paths","policy"))
            or ("head" in row and row["head"]!=snap["head"])):
        return "invalid snapshot"
    fields=("repository","target","pr","head","base","candidate","tree","scope","paths","policy")
    if set(snap)!=set(fields):
        return "invalid snapshot"
    return {key:snap[key] for key in fields}

def exact_head(row):
    snap=exact_snapshot(row)
    return snap["head"] if isinstance(snap,dict) else snap

def decisions(result):
    """Single sanitized projection for both summary and connector-visible logs."""
    if not isinstance(result,dict) or result.get("state")!="shadow":
        return []
    rows=result.get("results",[])
    if not isinstance(rows,list):
        return []
    out=[]
    for row in rows[:100]:
        if not isinstance(row,dict):
            continue
        n=row.get("pr")
        if type(n) is not int or not 0<n<2**53:
            continue
        snap=exact_snapshot(row)
        reason=row.get("reason","")
        # Existing evaluator reports bounded locally generated reasons. Restrict
        # characters and length; never copy authorization, review or logs.
        if not isinstance(reason,str) or len(reason)>200 or not re.fullmatch(r"[A-Za-z0-9 .,:;()/_-]*",reason):
            reason="See controller evidence"
        decision=row.get("state")
        out.append({"pr":n,"head":snap["head"] if isinstance(snap,dict) else snap,
                    "decision":decision if decision in ("shadow-pass","blocked") else "hold",
                    "reason":reason,
                    "snapshot":snap if isinstance(snap,dict) else None})
    return out

def decision_lines(result):
    return ["Tyr Shadow decision: "+json.dumps(row,sort_keys=True,separators=(",",":"))
            for row in decisions(result)]

def advance_projection(result):
    """Validate and project an advisory proof, never an executable grant.

    The trusted pinned controller already performs the native Git and live
    authorization checks. This boundary checks cross-field consistency and
    emits only enumerated values, bounded IDs and validated hashes.
    """
    if not isinstance(result,dict) or result.get("state")!="shadow-advance":
        return None
    try:
        import authorized_integration_executor as existing
        import integration_clean_advance as advance
        import integration_control_grant as grants
        import integration_ordinary_receipt as ordinary
        plan=result["plan"]
        require(isinstance(plan,dict) and set(plan)=={
            "authorization","handoff","proof","receipt","qa","queue_evidence"},"invalid plan")
        auth=plan["authorization"]
        grants.validate_record(auth)
        require(all(type(auth[k]) is int and 0<auth[k]<2**53
                    for k in ("review_id","integrator_id")),"invalid authority identity")
        binding=auth["binding"]
        require(isinstance(binding,dict),"invalid binding")
        original={k:v for k,v in binding.items() if k!="advance"}
        pr=original["pr"]
        require(type(pr) is int and 0<pr<2**53,"invalid PR")
        snap=exact_snapshot({"pr":pr,"snapshot":original})
        require(isinstance(snap,dict),"invalid original binding")
        clause=binding["advance"]
        require(isinstance(clause,dict) and set(clause)=={"mode","branch","delta","max_advances"}
                and clause["mode"]==advance.PROFILE
                and type(clause["max_advances"]) is int and clause["max_advances"]==1
                and isinstance(clause["branch"],str)
                and re.fullmatch(r"(?:feature|fix)/[A-Za-z0-9][A-Za-z0-9._/-]{0,149}",clause["branch"])
                and isinstance(clause["delta"],str)
                and re.fullmatch(r"[0-9a-f]{64}",clause["delta"]),"invalid advance clause")
        proof=plan["proof"]
        require(isinstance(proof,dict) and set(proof)=={
            "schema","binding","base","head","tree","parents","target_paths",
            "feature_delta","fresh_ci_required"}
                and type(proof["schema"]) is int and proof["schema"]==1
                and grants.canonical(proof["binding"])==grants.canonical(binding)
                and proof["head"]==snap["head"] and proof["feature_delta"]==clause["delta"]
                and proof["fresh_ci_required"] is True
                and all(isinstance(proof[k],str) and SHA.fullmatch(proof[k]) for k in ("base","tree"))
                and proof["base"]!=snap["base"] and proof["base"]!=snap["head"]
                and proof["parents"]==[snap["head"],proof["base"]],"invalid proof binding")
        touched=proof["target_paths"]
        require(isinstance(touched,list) and len(touched)<=advance.MAX_PATHS
                and all(isinstance(p,str) and 0<len(p)<=4096 for p in touched)
                and touched==sorted(set(touched)),"invalid target path inventory")
        qe=plan["queue_evidence"]
        require(isinstance(qe,dict) and set(qe)=={"paths_digest","path_count"}
                and type(qe["path_count"]) is int and 0<=qe["path_count"]<2**53
                and isinstance(qe["paths_digest"],str)
                and re.fullmatch(r"[0-9a-f]{64}",qe["paths_digest"]),"invalid queue evidence")
        handoff=plan["handoff"]
        require(isinstance(handoff,dict) and handoff["head"]==snap["head"]
                and handoff["target"]=="main" and existing.digest(handoff)==snap["scope"],
                "invalid handoff binding")
        receipt=ordinary.validate_receipt(plan["receipt"],snap)
        receipt_ids=("run_id","run_attempt","job_id","check_run_id","check_suite_id","workflow_id","app_id")
        require(all(type(receipt[k]) is int and 0<receipt[k]<2**53 for k in receipt_ids),
                "invalid receipt identity")
        require(isinstance(plan["qa"],list) and len(plan["qa"])<=50
                and all(isinstance(x,str) and 0<len(x)<=500 for x in plan["qa"]),"invalid QA")
        return {"decision":"shadow-advance","original":snap,
                "advance":{"mode":advance.PROFILE,"max_advances":1,"delta":clause["delta"],
                           "branch_digest":existing.digest(clause["branch"]),
                           "binding_digest":existing.digest(binding)},
                "grant_id":auth["review_id"],"integrator_id":auth["integrator_id"],
                "command_digest":auth["control"]["command_digest"],
                "proof":{"base":proof["base"],"head":proof["head"],"tree":proof["tree"],
                         "parents":proof["parents"],"feature_delta":proof["feature_delta"],
                         "target_paths_digest":existing.digest(touched),"target_path_count":len(touched),
                         "queued_paths_digest":qe["paths_digest"],"queued_path_count":qe["path_count"],
                         "fresh_ci_required":True},
                "original_ci":{**{k:receipt[k] for k in receipt_ids},
                               "workflow_blob":receipt["workflow_blob"]}}
    except (ValueError,KeyError,TypeError,AttributeError,RuntimeError):
        return None

def advance_lines(result):
    if not isinstance(result,dict) or result.get("state")!="shadow-advance":
        return []
    projected=advance_projection(result)
    if projected is None:
        return ["Tyr Shadow advance: HOLD invalid-or-unavailable-plan"]
    return ["Tyr Shadow advance: "+json.dumps(projected,sort_keys=True,separators=(",",":"))]

def observation_ok(rows,result):
    return (all(state=="PASS" for _,state in rows) and isinstance(result,dict)
            and (result.get("state")=="shadow" or advance_projection(result) is not None))

def report(rows, result):
    out=["# Tyr Shadow — read-only observation","","No merge, ref, dispatch or issue write capability.",
         "", "| Diagnostic | Result |","|---|---|"]
    out.extend("| "+name+" | "+state+" |" for name,state in rows)
    if result is None:
        out.extend(["","Controller did not complete; inspect diagnostics."])
        return "\n".join(out)+"\n"
    state=result.get("state")
    allowed={"shadow","shadow-advance","shadow-derived","shadow-derived-pass","hold",
             "reconciled","advance-stopped","awaiting-fresh-ci"}
    out.extend(["","Controller state: "+(state if state in allowed else "unexpected")])
    if state not in allowed:
        return "\n".join(out)+"\n"
    if state=="shadow":
        projected=decisions(result)
        out.extend(["","| PR | Exact head | Decision | Reason |","|---|---|---|---|"])
        for row in projected:
            out.append(f"| #{row['pr']} | {row['head']} | {row['decision']} | {row['reason']} |")
        if not projected:
            out.append("| — | — | No exact ready candidate | — |")
        out.extend(["","Exact candidate bindings:",""])
        out.extend("- "+line for line in decision_lines(result))
    if state=="shadow-advance":
        out.extend(["","Read-only advancement plan (not merge or update acceptance):",""])
        out.extend("- "+line for line in advance_lines(result))
    return "\n".join(out)+"\n"

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--local",type=Path,required=True)
    p.add_argument("--tooling",type=Path,required=True)
    args=p.parse_args()
    local=args.local.resolve()
    tooling=args.tooling.resolve()
    rev=os.environ["GITHUB_SHA"]
    require(SHA.fullmatch(rev) and revision(local)==rev,"trusted checkout required")
    cfg_path=local/".github/native-clean.json"
    policy_path=local/".github/integration-policy.json"
    qa_path=local/".github/integration-qa.json"
    mirror_path=local/"docs/repository-settings.md"
    # Check local committed bytes before loading either config or code.
    for path in (cfg_path,policy_path,qa_path,mirror_path,Path(__file__).resolve()):
        rel=path.relative_to(local).as_posix()
        committed=subprocess.check_output(["git","-C",str(local),"show",rev+":"+rel],timeout=15)
        require(path.read_bytes()==committed,"uncommitted caller input")
    cfg=json.loads(cfg_path.read_text())
    require(cfg["mode"] in ("shadow","native") and os.environ.get("TYR_NATIVE_INTEGRATION_ENABLED")!="true",
            "Shadow must never receive native opt-in")
    require(SHA.fullmatch(cfg["tooling_sha"]) and revision(tooling)==cfg["tooling_sha"],
            "unreviewed tooling checkout")
    sys.path.insert(0,str(tooling/"scripts"))
    import integration_native_clean as clean
    import integration_policy
    import integration_ordinary_receipt as ordinary
    import integration_control_grant as grants
    import integration_queue as queue
    policy=integration_policy.load(policy_path)
    cfg=clean.config_from_mirror(cfg,policy,mirror_path.read_text(encoding="utf-8"))
    qa=json.loads(qa_path.read_text())
    token=os.environ["GITHUB_TOKEN"]
    api=queue.API(clean.REPO,token)
    event=json.loads(Path(os.environ["GITHUB_EVENT_PATH"]).read_text())
    rows=[]
    def trust():
        try:
            refresh_id=clean.trusted(api,cfg,os.environ,event,observe_only=True)
            if refresh_id is not None:
                print("Tyr Shadow refresh: authenticated comment "+str(refresh_id)+"; read-only observation")
        except clean.TrustStop as exc:
            raise ProbeHold(str(exc)) from None
        return True
    def read_log(jid):
        return read_native_log(clean.REPO,token,jid,ordinary.MAX_LOG)
    def ledger():
        clean.records(api,cfg)
        grants.issue_identity(api,cfg["authorization"],api.root)
        return True
    def historical_log():
        job=api.get("/actions/jobs/"+str(HISTORICAL_JOB))
        require(job.get("id")==HISTORICAL_JOB and job.get("run_id")==HISTORICAL_RUN
                and job.get("name")==ordinary.CONTEXT and job.get("status")=="completed"
                and job.get("conclusion")=="success","historical job identity changed")
        ordinary.log_proof(read_log(HISTORICAL_JOB),HISTORICAL)
        return True
    def observe():
        if os.environ["GITHUB_EVENT_NAME"]=="issue_comment":
            # A queued request may expire or main may move during startup probes.
            trust()
        return clean.run_once(api,policy,cfg,read_log,qa=qa,
                              run_id=int(os.environ["GITHUB_RUN_ID"]),
                              run_attempt=int(os.environ["GITHUB_RUN_ATTEMPT"]),observe_only=True)
    result=None
    if summary_probe(rows,"Trusted default-branch caller",trust):
        summary_probe(rows,"Ordinary live protection vs reviewed baseline",lambda:protection_diagnostic(api,cfg,clean.baseline))
        summary_probe(rows,"Existing issue/grant ledger read",ledger)
        summary_probe(rows,"Historical native job log exact identity (not live CI)",historical_log)
        result=summary_probe(rows,"Read-only controller evaluation",observe)
    with open(os.environ["GITHUB_STEP_SUMMARY"],"a",encoding="utf-8") as f:
        f.write(report(rows,result))
    for label,state in rows:
        print("Tyr Shadow diagnostic: "+label+" — "+state)
    for line in decision_lines(result)+advance_lines(result):
        print(line)
    print("Controller execution is not positive candidate acceptance.")
    return 0 if observation_ok(rows,result) else 1

if __name__=="__main__":
    sys.exit(main())
