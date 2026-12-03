#!/usr/bin/env python3
"""Publish bounded CI observations to one administrative issue, never mutate refs."""
import argparse
import io
import json
import os
import re
import subprocess
import zipfile
from datetime import datetime, timezone
from integration_policy import load

REPO=None
ISSUE=None
LEDGER=None
MARKER="<!-- tyr-integration-status:v1 -->"
TARGETS=()
CANDIDATE_TARGETS=()
DEFAULT_BRANCH=None
QUEUE=None
CANDIDATE=None
RECEIPT_POLICY={}
ORDINARY_POLICY={}
SHA=re.compile(r"[0-9a-f]{40}")
STAMP=re.compile(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ")
STATES={"completed","queued","in_progress","requested","waiting","pending","success","failure","cancelled","skipped","neutral","timed_out","action_required","stale","startup_failure"}
REASONS={"draft","not ready-labelled","missing/stale handoff","dependency not merged","base snapshot stale","mergeability false or pending","no head checks returned","head checks pending/failed","no verified current prospective merge","shared paths require semantic review","PR changed during inventory","changed path inventory truncated","independent review and exact-candidate required checks","stacked or outside configured target"}
MAX_ZIP=4*1024*1024
MAX_JSON=12*1024*1024

def integer(v):
    if type(v) is not int or v<=0: raise ValueError("invalid numeric identifier")
    return v

def sha(v):
    if not isinstance(v,str) or not SHA.fullmatch(v): raise ValueError("invalid SHA")
    return v

def state(v):
    return v if isinstance(v,str) and v in STATES else "unknown"

def timestamp(v):
    return v if isinstance(v,str) and STAMP.fullmatch(v) else "unknown"

def api(path, body=None, binary=False):
    if os.environ.get("GITHUB_REPOSITORY")!=REPO:
        raise ValueError("unexpected repository")
    args=["gh","api","repos/"+REPO+path]
    data=None
    if body is not None:
        args += ["--method","PATCH","--input","-"]
        data=json.dumps(body).encode()
    p=subprocess.run(args,input=data,stdout=subprocess.PIPE,stderr=subprocess.PIPE,timeout=90)
    if p.returncode:
        raise RuntimeError("GitHub API request failed: "+path.split("?")[0])
    return p.stdout if binary else json.loads(p.stdout)

def runs(workflow):
    data=api("/actions/workflows/"+workflow+"/runs?branch="+DEFAULT_BRANCH+"&per_page=20")
    return sorted((r for r in data["workflow_runs"]
                   if r.get("head_branch")==DEFAULT_BRANCH and r.get("path","").split("@")[0]==".github/workflows/"+workflow
                   and (r.get("head_repository") or {}).get("full_name")==REPO),
                  key=lambda r:integer(r["id"]),reverse=True)

def artifacts(run):
    return api("/actions/runs/"+str(integer(run["id"]))+"/artifacts?per_page=100")["artifacts"]

def read_zip(raw,filename):
    if len(raw)>MAX_ZIP: raise ValueError("artifact too large")
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        entries=z.infolist()
        if len(entries)!=1 or entries[0].filename!=filename or entries[0].is_dir() or entries[0].file_size>MAX_JSON:
            raise ValueError("unexpected artifact layout")
        with z.open(entries[0]) as f:
            data=f.read(MAX_JSON+1)
        if len(data)>MAX_JSON: raise ValueError("artifact JSON too large")
        result=json.loads(data)
        if not isinstance(result,dict): raise ValueError("invalid artifact JSON")
        return result

def artifact_json(artifact,filename):
    if artifact.get("expired") or not 0<artifact.get("size_in_bytes",0)<=MAX_ZIP:
        raise ValueError("artifact expired or too large")
    raw=api("/actions/artifacts/"+str(integer(artifact["id"]))+"/zip",binary=True)
    return read_zip(raw,filename)

def live_bases():
    return {t:sha(api("/git/ref/heads/"+t)["object"]["sha"]) for t in TARGETS}

def run_line(run):
    if not run: return "No matching run found in recent history."
    n=integer(run["id"]); attempt=integer(run["run_attempt"])
    return f"[Run {n}](https://github.com/{REPO}/actions/runs/{n}/attempts/{attempt}) · attempt {attempt} · **{state(run.get('status'))}/{state(run.get('conclusion'))}** · updated {timestamp(run.get('updated_at'))}"

def queue_report(run, bases):
    matches=[a for a in artifacts(run) if a.get("name")=="integration-queue" and not a.get("expired")]
    if len(matches)!=1: raise ValueError("missing or ambiguous queue artifact")
    data=artifact_json(matches[0],"integration-queue.json")
    if data.get("schema")!=1 or data.get("read_only") is not True or not isinstance(data.get("rows"),list):
        raise ValueError("invalid queue schema")
    snap={t:sha(data["bases"][t]) for t in TARGETS}
    rows=data["rows"]
    if len(rows)>5000: raise ValueError("queue unexpectedly large")
    lines=[f"Inventory artifact {integer(matches[0]['id'])}; {len(rows)} open PRs in snapshot.",
           "Current base comparison: "+", ".join(t+" "+("matches" if snap[t]==bases[t] else "STALE") for t in TARGETS)+".",
           "", "| Target | Open | Draft | Ready-labelled with handoff | Missing/stale handoff |",
           "|---|---:|---:|---:|---:|"]
    actionable=[]
    for t in TARGETS:
        group=[r for r in rows if r.get("target")==t]
        ready=[r for r in group if not r.get("draft") and isinstance(r.get("handoff"),dict) and "status: ready-for-integration" in r.get("labels",[])]
        lines.append(f"| {t} | {len(group)} | {sum(r.get('draft') is True for r in group)} | {len(ready)} | {sum(not r.get('handoff') for r in group)} |")
        for r in ready:
            n=integer(r["pr"]); h=sha(r["head"])
            reasons=[x for x in r.get("reasons",[]) if isinstance(x,str) and x in REASONS]
            if len(reasons)!=len(r.get("reasons",[])): reasons.append("unrecognized evidence; review")
            if snap[t]!=bases[t]: reasons.append("inventory base stale")
            checks=r.get("head_checks",[])
            ok=sum(c.get("status")=="completed" and c.get("conclusion")=="success" for c in checks)
            actionable.append(f"- #{n} ({t}, {h}): {ok}/{len(checks)} successful head checks; "+("; ".join(reasons) or "review required"))
    lines+=["",f"Other or stacked targets: {sum(r.get('target') not in TARGETS for r in rows)}.", "", "### Handoff-ready entries (snapshot, not merge authorization)"]
    lines+=actionable[:80] or ["None in this snapshot."]
    if len(actionable)>80: lines.append(f"{len(actionable)-80} additional entries in the queue artifact.")
    return lines

def current_receipt(data,bases):
    target=data["target"]
    if target not in CANDIDATE_TARGETS: raise ValueError("invalid candidate target")
    b,h,c,t=(sha(data[k]) for k in ("base","head","candidate","tree"))
    raw=data["pr"]
    if not isinstance(raw,str) or not re.fullmatch(r"0|[1-9][0-9]{0,9}",raw): raise ValueError("invalid PR")
    n=int(raw)
    if b!=bases[target]: return False
    if n==0: return b==h==c
    pr=api("/pulls/"+str(n))
    return (pr.get("state")=="open" and pr.get("draft") is False
            and pr["base"]["ref"]==target and pr["head"]["sha"]==h
            and pr.get("merge_commit_sha")==c and pr.get("mergeable") is True)

def validated_receipt(run,bases):
    matches=[a for a in artifacts(run) if isinstance(a.get("name"),str) and re.fullmatch(r"candidate-[A-Za-z0-9._-]+-[0-9a-f]{40}-[0-9a-f]{40}",a["name"]) and not a.get("expired")]
    if len(matches)!=1: raise ValueError("missing/ambiguous candidate receipt")
    data=artifact_json(matches[0],"candidate.json")
    if data.get("schema")!=1 or data.get("run_id")!=str(integer(run["id"])) or data.get("run_attempt")!=str(integer(run["run_attempt"])):
        raise ValueError("receipt run/attempt mismatch")
    target=data["target"]
    if target not in CANDIDATE_TARGETS: raise ValueError("invalid candidate target")
    for k in ("base","head","candidate","tree"): sha(data[k])
    expected="candidate-"+target.replace("/","-")+"-"+data["base"]+"-"+data["head"]
    if matches[0]["name"]!=expected: raise ValueError("receipt name mismatch")
    fresh=current_receipt(data,bases)
    commit=api("/git/commits/"+data["candidate"])
    if commit["tree"]["sha"]!=data["tree"]: raise ValueError("candidate tree mismatch")
    if data["pr"]!="0" and [p["sha"] for p in commit["parents"]]!=[data["base"],data["head"]]:
        raise ValueError("candidate parent mismatch")
    if data["pr"]=="0" and not data["base"]==data["head"]==data["candidate"]:
        raise ValueError("baseline identity mismatch")
    jobs=api("/actions/runs/"+str(integer(run["id"]))+"/attempts/"+str(integer(run["run_attempt"]))+"/jobs?per_page=100")["jobs"]
    policy=RECEIPT_POLICY[target]
    quick=[j for j in jobs if j.get("name")==policy["job"]]
    required_steps=set(policy["steps"])
    step_pass=(len(quick)==1 and quick[0].get("conclusion")=="success" and required_steps<={s["name"] for s in quick[0].get("steps",[]) if s.get("conclusion")=="success"})
    needed=policy["fields"]
    green=(step_pass and run.get("conclusion")=="success" and data.get("result")=="success" and all(data.get(k)=="success" for k in needed))
    return {"data":data,"artifact_id":integer(matches[0]["id"]),"green":green,"fresh":fresh}

def receipt(run,bases):
    evidence=validated_receipt(run,bases)
    data=evidence["data"]; needed=RECEIPT_POLICY[data["target"]]["fields"]
    target=data["target"]; green=evidence["green"]; fresh=evidence["fresh"]
    status=("PASS" if green else "NOT PASS")+(" / current" if fresh else " / STALE")
    steps=", ".join(k+"="+state(data.get(k)) for k in needed)
    label="baseline" if data["pr"]=="0" else "#"+data["pr"]
    return [f"- {label} · {target} · **{status}** · artifact {evidence['artifact_id']}",
            f"  - base {data['base']}, head {data['head']}",
            f"  - candidate {data['candidate']}, tree {data['tree']}",
            f"  - {steps}"]

def collect():
    bases=live_bases(); q=runs(QUEUE); c=runs(CANDIDATE)
    lines=[MARKER,"# Integration queue status","",
           "Administrative snapshot; generated "+datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")+". This is not a merge authorization, gameplay result, or build request. Canonical work ledger: #"+str(LEDGER)+".","",
           "## Current branch tips"]+[f"- {t}: {h}" for t,h in bases.items()]
    lines+=["","## Queue executions","Latest: "+run_line(q[0] if q else None)]
    last=next((r for r in q if r.get("status")=="completed"),None)
    if last: lines.append("Latest completed: "+run_line(last))
    good=next((r for r in q if r.get("status")=="completed" and r.get("conclusion")=="success"),None)
    if good:
        lines+=["","Inventory source: "+run_line(good)]
        if good["id"]!=q[0]["id"]: lines.append("**Older successful inventory; latest run may be pending or failed.**")
        try: lines+=queue_report(good,bases)
        except (ValueError,KeyError,TypeError,RuntimeError,OSError,zipfile.BadZipFile,subprocess.TimeoutExpired) as e:
            lines.append("Inventory artifact unavailable or invalid; no queue evidence claimed ("+type(e).__name__+").")
    else: lines.append("No successful queue inventory in the recent run window.")
    lines+=["","## Candidate executions","Latest: "+run_line(c[0] if c else None),""]
    for r in c[:12]:
        lines.append(run_line(r))
        if r.get("status")=="completed":
            try: lines+=receipt(r,bases)
            except (ValueError,KeyError,TypeError,RuntimeError,OSError,zipfile.BadZipFile,subprocess.TimeoutExpired):
                lines.append("- No validated candidate receipt (selection-only, canceled, expired, failed before upload, or invalid artifact). No PASS inferred.")
        lines.append("")
    if not c: lines.append("No candidate run found in the recent window.")
    # Import lazily to keep the existing read-only API helper reusable.
    from ordinary_pr_evidence import summary as ordinary_summary
    try: lines+=ordinary_summary(bases,api,repo=REPO,policies=ORDINARY_POLICY)
    except (ValueError,KeyError,TypeError,RuntimeError,OSError,subprocess.TimeoutExpired):
        lines+=["","Ordinary PR checkout evidence unavailable; do not infer PASS."]
    lines+=["## Evidence limits","The queue artifact is a historical snapshot. Candidate receipts are supplemental quick-check evidence; consult linked Actions jobs and all applicable required checks. Recheck head/base/tree before any merge. No assembly, server boot, package, publication, branch change or auto-merge is performed by this reporter. If this dashboard stops updating, inspect the status reporter workflow itself."]
    if bases!=live_bases(): lines.append("**Branch tips changed during collection; recheck freshness before using this snapshot.**")
    body="\n".join(lines)+"\n"
    if len(body.encode())>60000: raise ValueError("dashboard exceeds safe issue size")
    return body

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--policy",required=True)
    p.add_argument("--publish",action="store_true")
    args=p.parse_args()
    global REPO,ISSUE,LEDGER,TARGETS,CANDIDATE_TARGETS,DEFAULT_BRANCH,QUEUE,CANDIDATE,RECEIPT_POLICY,ORDINARY_POLICY
    policy=load(args.policy)
    REPO=policy["repository"];ISSUE=policy["dashboard_issue"];LEDGER=policy["ledger_issue"]
    TARGETS=policy["targets"];CANDIDATE_TARGETS=policy["candidate_targets"];DEFAULT_BRANCH=policy["default_branch"]
    QUEUE=policy["queue_workflow"];CANDIDATE=policy["candidate_workflow"];RECEIPT_POLICY=policy["receipt_policy"];ORDINARY_POLICY=policy["ordinary_policy"]
    if args.publish and (os.environ.get("GITHUB_REF")!="refs/heads/"+DEFAULT_BRANCH or os.environ.get("GITHUB_EVENT_NAME") not in ("schedule","workflow_dispatch","workflow_run","push")):
        raise ValueError("trusted default branch reporting event required")
    body=collect()
    if args.publish:
        issue=api("/issues/"+str(ISSUE))
        if issue.get("number")!=ISSUE or issue.get("state")!="open" or issue.get("pull_request") or not (issue.get("body") or "").startswith(MARKER):
            raise ValueError("dashboard destination guard failed")
        result=api("/issues/"+str(ISSUE),body={"body":body})
        if result.get("body")!=body: raise RuntimeError("dashboard write readback mismatch")
    print(body)
    if os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(os.environ["GITHUB_STEP_SUMMARY"],"a",encoding="utf-8") as f:f.write(body)

if __name__=="__main__": main()
