#!/usr/bin/env python3
"""Read ordinary PR CI checkout logs; exact evidence, never approval or merge."""
import re
import subprocess
from urllib.parse import quote
import report_integration_status as status

MAX_LOG=8*1024*1024

def checkout_matches(log, candidate, base, head):
    """Require actual checkout line AND full SHA emitted by actions/checkout."""
    if not isinstance(log,bytes) or len(log)>MAX_LOG: return False
    text=log.decode("utf-8",errors="replace")
    # The first actual checkout identity must match; never accept a later
    # test command printing a fabricated checkout message.
    checkout=re.search(r"HEAD is now at ([0-9a-f]{7,40}) ([^\r\n]*)",text)
    if not checkout or not candidate.startswith(checkout.group(1)) or checkout.group(2).strip()!="Merge "+head+" into "+base:
        return False
    lines=text[checkout.end():].splitlines()
    for i,line in enumerate(lines[:-1]):
        if "[command]" in line and "git log -1 --format=%H" in line:
            return bool(re.fullmatch(r"(?:\d{4}-\d\d-\d\dT[0-9:.]+Z\s+)?"+candidate,lines[i+1].strip()))
    return False

def exact_candidate(pr,bases,api,repo):
    if pr.get("state")!="open" or pr.get("draft") or pr.get("mergeable") is not True:
        raise ValueError("PR not currently reviewable")
    target=pr["base"]["ref"]
    if target not in bases or (pr["head"].get("repo") or {}).get("full_name")!=repo:
        raise ValueError("unsupported PR")
    n=status.integer(pr["number"])
    base=status.sha(bases[target]); head=status.sha(pr["head"]["sha"]); candidate=status.sha(pr["merge_commit_sha"])
    c=api("/git/commits/"+candidate)
    if [p["sha"] for p in c["parents"]]!=[base,head]: raise ValueError("prospective parents stale")
    return {"pr":n,"target":target,"base":base,"head":head,"candidate":candidate,"tree":status.sha(c["tree"]["sha"])}

def check_run(run, snap, api):
    rid=status.integer(run["id"]); attempt=status.integer(run["run_attempt"])
    if run.get("status")!="completed" or run.get("conclusion")!="success":
        return None
    jobs=api(f"/actions/runs/{rid}/attempts/{attempt}/jobs?per_page=100")["jobs"]
    if not jobs or len(jobs)>=100: return None
    good=[]; skipped=[]
    for j in jobs:
        name=j["name"]
        if j.get("conclusion")=="skipped": skipped.append(name); continue
        if j.get("conclusion")!="success": return None
        raw=api("/actions/jobs/"+str(status.integer(j["id"]))+"/logs",binary=True)
        if not checkout_matches(raw,snap["candidate"],snap["base"],snap["head"]):
            return None
        good.append(name)
    if not good or len(set(good+skipped))!=len(good+skipped): return None
    return {"run":rid,"attempt":attempt,"jobs":good,"skipped":skipped}

def workflow_blob(path,ref,api):
    return status.sha(api("/contents/.github/workflows/"+path+"?ref="+ref)["sha"])

def observe(pr,bases,api,*,repo,policies):
    snap=exact_candidate(pr,bases,api,repo)
    policy=policies.get(snap["target"],{})
    workflows=policy.get("workflows",{})
    n=snap["pr"]; head=snap["head"]
    files=api(f"/pulls/{n}/files?per_page=100")
    paths={f["filename"] for f in files}
    scoped=(0<len(files)<3000 and len(files)==pr.get("changed_files",len(files)) and (policy.get("scope")=="production-v1" or
            paths<=set(policy.get("paths",[])) and all(f["status"]=="modified" for f in files)))
    runs=api("/actions/runs?event=pull_request&head_sha="+head+"&per_page=100")["workflow_runs"]
    # Newest attempt for each workflow; do not silently substitute old successes.
    latest={}
    for run in sorted(runs,key=lambda x:status.integer(x["id"]),reverse=True):
        path=(run.get("path") or "").split("@")[0]
        if not re.fullmatch(r"\.github/workflows/[a-zA-Z0-9_.-]+\.ya?ml",path): continue
        if run.get("event")!="pull_request" or run.get("head_sha")!=head or (run.get("head_repository") or {}).get("full_name")!=repo: continue
        latest.setdefault(path.rsplit("/",1)[1],run)
    observations={}
    # Limit log requests; unknown workflows are not inferred successful.
    for path in list(workflows)+[p for p in sorted(latest) if p not in workflows][:6]:
        run=latest.get(path)
        if not run: continue
        try:
            # A PR that changes the workflow cannot self-certify with it.
            if workflow_blob(path,snap["base"],api)!=workflow_blob(path,snap["candidate"],api): continue
            entry=check_run(run,snap,api)
            if entry: observations[path]=entry
        except (ValueError,KeyError,TypeError,RuntimeError,OSError,subprocess.TimeoutExpired):
            continue
    # Require exact known jobs and no unknown/missing required workflow.
    covered=bool(workflows) and scoped and set(workflows)<=observations.keys() and all(
        workflow_blob(p,snap["base"],api)==workflows[p]["blob"] for p in workflows
    ) and all(
        set(observations[p]["jobs"])==set(w["jobs"]) and set(observations[p]["skipped"])<=set(w["allowed_skipped"])
        for p,w in workflows.items()
    )
    # Fail closed if any reported extra PR workflow is pending, failed, or
    # not corroborated; never use this as branch protection/approval evidence.
    covered=covered and len(runs)<100 and all(
        run.get("conclusion")=="success" and p in observations for p,run in latest.items()
    )
    live=api(f"/pulls/{n}")
    live_base=api("/git/ref/heads/"+snap["target"])["object"]["sha"]
    fresh=exact_candidate(live,{snap["target"]:live_base},api,repo)==snap if live_base==snap["base"] else False
    return dict(snap,observations=observations,known_coverage=bool(covered and fresh),fresh=fresh)

def summary(bases,api,*,repo,policies):
    lines=["","## Ordinary PR checkout evidence","Exact prospective checkout logs and workflow/job outcomes; not merge authorization."]
    pulls=api("/pulls?state=open&per_page=100")
    ready=[p for p in pulls if p.get("base",{}).get("ref") in bases and not p.get("draft") and
           "status: ready-for-integration" in {l["name"] for l in p.get("labels",[])}]
    for p in ready[:8]:
        n=status.integer(p["number"])
        try:
            # List endpoint may omit computed mergeability.
            e=observe(api(f"/pulls/{n}"),bases,api,repo=repo,policies=policies)
            lines.append(f"- #{n}: {'current' if e['fresh'] else 'STALE'}; {'known reviewed coverage' if e['known_coverage'] else 'partial / review required'}; {len(e['observations'])} exact workflows")
            lines.append(f"  - base {e['base']}, head {e['head']}, candidate {e['candidate']}, tree {e['tree']}")
            for path,x in e["observations"].items():
                lines.append(f"  - {path}: run {x['run']} attempt {x['attempt']}; {len(x['jobs'])} exact successful jobs")
        except (ValueError,KeyError,TypeError,RuntimeError,OSError,subprocess.TimeoutExpired):
            lines.append(f"- #{n}: exact current checkout evidence unavailable; review or rerun.")
    if len(ready)>8 or len(pulls)>=100: lines.append("Bounded preview; additional PRs may exist.")
    if not ready: lines.append("No ready-labelled PRs in this live preview.")
    return lines
