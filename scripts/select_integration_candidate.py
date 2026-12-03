#!/usr/bin/env python3
"""Select at most one current exact quick-CI snapshot. Never mutates GitHub."""
import argparse
import json
import os
import re
import subprocess
from pathlib import Path
from urllib.request import Request, urlopen
from urllib.parse import quote

SHA=re.compile(r"[0-9a-f]{40}")
TARGETS=()
POLICY={}
from integration_policy import load
ADVISORY={"shared paths require semantic review","independent review and exact-candidate required checks"}

def api(path):
    repo=os.environ["GITHUB_REPOSITORY"]
    req=Request("https://api.github.com/repos/"+repo+path,headers={"Authorization":"Bearer "+os.environ["GITHUB_TOKEN"],"Accept":"application/vnd.github+json","X-GitHub-Api-Version":"2022-11-28","User-Agent":"tmm-candidate-selector"})
    with urlopen(req,timeout=30) as r: return json.load(r)

def sha(s):
    if not isinstance(s,str) or not SHA.fullmatch(s): raise ValueError("invalid SHA")
    return s

def current_base(target):
    if target not in TARGETS: raise ValueError("unsupported target")
    return sha(api("/git/ref/heads/"+quote(target,safe="/"))["object"]["sha"])

def snapshot(target,number):
    base=current_base(target)
    if number:
        pr=api("/pulls/"+str(number))
        repo=pr.get("head",{}).get("repo") or {}
        if pr["state"]!="open" or pr["draft"] or repo.get("full_name")!=os.environ["GITHUB_REPOSITORY"] or pr["base"]["ref"]!=target:
            raise ValueError("not an open non-draft same-repository PR for this target")
        if pr.get("mergeable") is not True: raise ValueError("mergeability unknown or false")
        head=sha(pr["head"]["sha"]); candidate=sha(pr["merge_commit_sha"])
        c=api("/git/commits/"+candidate)
        if [p["sha"] for p in c["parents"]]!=[base,head]:
            raise ValueError("prospective merge stale; wait for GitHub recomputation")
        ref=f"refs/pull/{number}/merge"
    else:
        head=base; candidate=base
        c=api("/git/commits/"+candidate); ref=base
    tree=sha(c["tree"]["sha"])
    key="candidate-"+target.replace("/","-")+"-"+base+"-"+head
    return {"target":target,"pr":number,"base":base,"head":head,"candidate":candidate,"tree":tree,"ref":ref,"key":key}

def attempted(key):
    # Only a deduplication hint, never proof of success or a merge gate.
    result=api("/actions/artifacts?name="+quote(key,safe="")+"&per_page=100")
    matches=[a for a in result["artifacts"] if a.get("name")==key and not a.get("expired")]
    if matches:
        # Trace existing attempts without claiming that any receipt passed.
        evidence=[{"artifact_id":a.get("id"),"run_id":(a.get("workflow_run") or {}).get("id")}
                  for a in matches[:10]]
        print("Skip attempted snapshot "+key+": "+json.dumps(evidence)+" (not proof of PASS)")
    return bool(matches)

def ordinary_covers(s):
    # Existing ordinary PR CI may already cover the supplemental quick checks.
    # Only the explicitly pinned Monk configuration policy is eligible; all
    # other candidates retain the existing supplemental runner.
    if not s["pr"] or s.get("target") not in POLICY.get("ordinary_policy",{}):
        return False
    try:
        from ordinary_pr_evidence import observe
        from report_integration_status import api as native_api
        import report_integration_status as status
        status.REPO=POLICY["repository"]
        pr=native_api("/pulls/"+str(s["pr"]))
        e=observe(pr,{s["target"]:s["base"]},native_api,repo=POLICY["repository"],policies=POLICY["ordinary_policy"])
        return e["known_coverage"] and all(e[k]==s[k] for k in ("head","base","candidate","tree"))
    except (ValueError,KeyError,TypeError,RuntimeError,OSError,subprocess.TimeoutExpired):
        return False

def pick(data):
    if data.get("schema")!=1 or data.get("read_only") is not True:
        raise ValueError("bad inventory")
    # First verify the accumulated subsystem and pack baseline once per tip.
    for target in TARGETS:
        s=snapshot(target,0)
        if not attempted(s["key"]): return s
    # Then one exact, handoff-ready candidate in oldest-PR order.
    for row in data["rows"]:
        target=row.get("target")
        if target not in TARGETS or row.get("draft") or not row.get("handoff") or not row.get("candidate"):
            continue
        if set(row.get("reasons",[]))-ADVISORY:
            if type(row.get("pr")) is int: print(f"Skip #{row['pr']}: inventory blockers")
            continue
        n=row["pr"]
        if type(n) is not int or n<=0: continue
        try: s=snapshot(target,n)
        except ValueError as e:
            print(f"Skip #{n}: {e}"); continue
        if s["base"]!=row["candidate"]["base"] or s["head"]!=row["head"] or s["candidate"]!=row["candidate"]["sha"]:
            print(f"Skip #{n}: inventory snapshot changed")
            continue
        if attempted(s["key"]): continue
        if ordinary_covers(s):
            print(f"Skip #{n}: approved ordinary coverage")
            continue
        return s
    return None

def comment_snapshot(event, env):
    """Explicit read-only retry; bypass only automatic attempt/coverage dedup."""
    repo=POLICY["repository"]
    default=POLICY["default_branch"]
    comment=event.get("comment") or {}
    user=(comment.get("user") or {}).get("login")
    issue=event.get("issue") or {}
    if (env.get("GITHUB_EVENT_NAME")!="issue_comment"
        or env.get("GITHUB_REPOSITORY")!=repo
        or env.get("GITHUB_REF")!="refs/heads/"+default
        or (event.get("repository") or {}).get("full_name")!=repo
        or (event.get("repository") or {}).get("default_branch")!=default
        or event.get("action")!="created"
        or not issue.get("pull_request")
        or user not in POLICY["publishers"]
        or (event.get("sender") or {}).get("login")!=user
        or env.get("GITHUB_ACTOR")!=user
        or comment.get("author_association") not in ("OWNER","MEMBER","COLLABORATOR")):
        raise ValueError("unauthorized candidate comment")
    body=comment.get("body")
    m=re.fullmatch(r"/integration-check ([0-9a-f]{40}) ([0-9a-f]{40})",body) if isinstance(body,str) else None
    if not m: raise ValueError("expected /integration-check HEAD_SHA BASE_SHA")
    n=issue.get("number")
    if type(n) is not int or not 0<n<=2**31-1: raise ValueError("invalid PR number")
    pr=api("/pulls/"+str(n))
    target=pr["base"]["ref"]
    if target not in TARGETS: raise ValueError("unsupported target")
    # A second read in snapshot verifies the real merge and ordered parents.
    s=snapshot(target,n)
    if s["head"]!=m[1] or s["base"]!=m[2]:
        raise ValueError("requested exact head/base lease moved")
    print(f"Explicit quick-check request for #{n}; automatic dedup bypassed")
    return s

def main():
    p=argparse.ArgumentParser()
    mode=p.add_mutually_exclusive_group()
    mode.add_argument("--inventory",type=Path)
    mode.add_argument("--comment",action="store_true")
    p.add_argument("--policy",required=True,type=Path)
    p.add_argument("--target")
    p.add_argument("--pr",type=int,default=0)
    args=p.parse_args()
    global TARGETS,POLICY
    POLICY=load(args.policy)
    if POLICY["repository"]!=os.environ.get("GITHUB_REPOSITORY"): raise ValueError("repository mismatch")
    TARGETS=POLICY["candidate_targets"]
    if args.pr<0 or args.pr>2**31-1: raise ValueError("invalid PR number")
    if args.comment:
        if args.target is not None or args.pr: raise ValueError("comment mode derives PR and target from event")
        s=comment_snapshot(json.loads(Path(os.environ["GITHUB_EVENT_PATH"]).read_text()),os.environ)
    else:
        s=pick(json.loads(args.inventory.read_text())) if args.inventory else snapshot(args.target,args.pr)
    with open(os.environ["GITHUB_OUTPUT"],"a",encoding="utf-8") as f:
        f.write("found="+("true" if s else "false")+"\n")
        if s:
            for k,v in s.items(): f.write(f"{k}={v}\n")
    print(json.dumps(s,indent=2) if s else "No unattempted exact candidate")
if __name__=="__main__": main()
