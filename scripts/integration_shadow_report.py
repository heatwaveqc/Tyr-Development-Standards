#!/usr/bin/env python3
"""Read-only local Shadow caller: bounded diagnostics, then the pinned evaluator."""
import argparse
import json
import os
from pathlib import Path
import re
import subprocess
import sys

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

def summary_probe(rows, label, operation):
    try:
        result = operation()
        rows.append((label,"PASS"))
        return result
    except (ValueError,KeyError,TypeError,RuntimeError,OSError,AttributeError,subprocess.SubprocessError):
        # No raw response, exception text, token, PR body, grant prose or logs.
        rows.append((label,"HOLD"))
        return None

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
        decisions=result.get("results",[])
        out.extend(["","| PR | Exact head | Decision | Reason |","|---|---|---|---|"])
        for row in decisions[:100]:
            n=row.get("pr")
            head=row.get("head")
            decision=row.get("state")
            if type(n) is not int or n<=0:
                continue
            # Reasons come from the local evaluator; limit to plain safe text.
            reason=row.get("reason","")
            if not isinstance(reason,str) or len(reason)>200 or not re.fullmatch(r"[A-Za-z0-9 .,:;()/_-]*",reason):
                reason="See controller evidence"
            out.append(f"| #{n} | {head if isinstance(head,str) and SHA.fullmatch(head) else 'unavailable'} | "
                       f"{decision if decision in ('shadow-pass','blocked') else 'hold'} | {reason} |")
        if not decisions:
            out.append("| — | — | No exact ready candidate | — |")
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
    # Check local committed bytes before loading either config or code.
    for path in (cfg_path,policy_path,qa_path,Path(__file__).resolve()):
        rel=path.relative_to(local).as_posix()
        committed=subprocess.check_output(["git","-C",str(local),"show",rev+":"+rel],timeout=15)
        require(path.read_bytes()==committed,"uncommitted caller input")
    cfg=json.loads(cfg_path.read_text())
    require(cfg["mode"]=="shadow" and os.environ.get("TYR_NATIVE_INTEGRATION_ENABLED")!="true",
            "Shadow must never enter native mode")
    require(SHA.fullmatch(cfg["tooling_sha"]) and revision(tooling)==cfg["tooling_sha"],
            "unreviewed tooling checkout")
    sys.path.insert(0,str(tooling/"scripts"))
    import integration_native_clean as clean
    import integration_policy
    import integration_ordinary_receipt as ordinary
    import integration_control_grant as grants
    import integration_queue as queue
    policy=integration_policy.load(policy_path)
    clean.validate_config(cfg,policy)
    qa=json.loads(qa_path.read_text())
    token=os.environ["GITHUB_TOKEN"]
    api=queue.API(clean.REPO,token)
    event=json.loads(Path(os.environ["GITHUB_EVENT_PATH"]).read_text())
    rows=[]
    def trust():
        clean.trusted(api,cfg,os.environ,event)
        return True
    def read_log(jid):
        require(clean.ident(jid),"invalid job ID")
        raw=subprocess.check_output(["gh","api",f"repos/{clean.REPO}/actions/jobs/{jid}/logs"],
                                    env=dict(os.environ,GH_TOKEN=token),timeout=60)
        require(len(raw)<=ordinary.MAX_LOG,"job log exceeds bound")
        return raw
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
        return clean.run_once(api,policy,cfg,read_log,qa=qa,
                              run_id=int(os.environ["GITHUB_RUN_ID"]),
                              run_attempt=int(os.environ["GITHUB_RUN_ATTEMPT"]))
    result=None
    if summary_probe(rows,"Trusted default-branch caller",trust):
        summary_probe(rows,"Ordinary live protection vs reviewed baseline",lambda:clean.baseline(api,cfg))
        summary_probe(rows,"Existing issue/grant ledger read",ledger)
        summary_probe(rows,"Historical native job log exact identity (not live CI)",historical_log)
        result=summary_probe(rows,"Read-only controller evaluation",observe)
    with open(os.environ["GITHUB_STEP_SUMMARY"],"a",encoding="utf-8") as f:
        f.write(report(rows,result))
    print("Tyr Shadow diagnostics:",", ".join(state for _,state in rows))
    return 0 if all(state=="PASS" for _,state in rows) and result is not None else 1

if __name__=="__main__":
    sys.exit(main())
