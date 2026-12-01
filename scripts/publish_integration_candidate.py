#!/usr/bin/env python3
"""Create-only remote integration candidate publication. Never merge or run PR code."""
import argparse
import hashlib
import json
import os
import re
import subprocess
from pathlib import Path
import prepare_integration_candidate as helper
from integration_policy import load
from integration_queue import handoff

REPO=None
DASHBOARD=None
PUBLISHERS=()
DEFAULT_BRANCH=None
PACKWIZ_TARGETS=()
READY="status: ready-for-integration"
BLOCK=re.compile(r"<!--\s*tyr-integration\s*\n(.*?)\n\s*-->",re.S)
SHA=re.compile(r"[0-9a-f]{40}")
TARGETS=()

def parse(command):
    parts=command.split()
    if len(parts)<4 or len(parts)>8 or parts[0]!="/integration-publish" or parts[1] not in TARGETS or not SHA.fullmatch(parts[2]):
        raise ValueError("invalid publication command")
    pairs=[]
    for item in parts[3:]:
        if not re.fullmatch(r"[1-9][0-9]{0,8}:[0-9a-f]{40}",item): raise ValueError("invalid member")
        n,h=item.split(":");pairs.append((int(n),h))
    if not 1<=len(pairs)<=5 or len({n for n,h in pairs})!=len(pairs) or len({h for n,h in pairs})!=len(pairs):
        raise ValueError("duplicate or excessive members")
    return parts[1],parts[2],pairs

def branch_name(target,base,pairs):
    key=hashlib.sha256(json.dumps([target,base,pairs],separators=(",",":")).encode()).hexdigest()[:16]
    return "integration/candidate/"+target.replace("/","-")+"-"+key

def api(path):
    return json.loads(subprocess.check_output(["gh","api","repos/"+REPO+path],timeout=60))

def check_live(target,base,pairs,read=api,rehearsal=False):
    if read("/git/ref/heads/"+target)["object"]["sha"]!=base:
        raise ValueError("target advanced")
    for n,h in pairs:
        p=read("/pulls/"+str(n))
        if p["state"]!="open" or (p["draft"] and not rehearsal) or p["base"]["ref"]!=target or p["head"]["sha"]!=h or (p["head"].get("repo") or {}).get("full_name")!=REPO:
            raise ValueError("member not current/open/same-repo: "+str(n))
        if rehearsal: continue  # identity leases only; no publication authority
        if READY not in {l["name"] for l in p.get("labels",[])}:
            raise ValueError("member lacks ready label: "+str(n))
        deps=handoff(p)["depends_on"]
        for d in deps:
            if not read("/pulls/"+str(d))["merged"]: raise ValueError("unmerged dependency "+str(d))
        # Every member must have completed source work; final combined checks
        # remain separately required on the actual candidate PR.
    return True

def reject_workflows(base,candidate):
    # GitHub's workflow write permission is intentionally not required.
    paths=helper.git("diff","--name-only","-z",base,candidate).stdout.split("\0")
    if any(p.startswith(".github/workflows/") for p in paths): raise ValueError("workflow changes need a separate reviewed publication route")

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--policy",required=True,type=Path)
    p.add_argument("--preview",help="Read-only exact publication command for rehearsal")
    args=p.parse_args()
    global REPO,DASHBOARD,PUBLISHERS,DEFAULT_BRANCH,TARGETS,PACKWIZ_TARGETS
    policy=load(args.policy)
    REPO=policy["repository"];DASHBOARD=policy["dashboard_issue"];PUBLISHERS=policy["publishers"]
    DEFAULT_BRANCH=policy["default_branch"];TARGETS=policy["candidate_targets"];PACKWIZ_TARGETS=policy["packwiz_targets"]
    e=os.environ
    if e.get("GITHUB_REPOSITORY")!=REPO: raise ValueError("wrong repository")
    event=json.loads(Path(e["GITHUB_EVENT_PATH"]).read_text())
    if args.preview:
        if e["GITHUB_EVENT_NAME"] not in ("pull_request","workflow_dispatch"): raise ValueError("read-only rehearsal event required")
        command=args.preview
    else:
        comment=event["comment"]
        if e["GITHUB_EVENT_NAME"]!="issue_comment" or e["GITHUB_REF"]!="refs/heads/"+DEFAULT_BRANCH or event["issue"]["number"]!=DASHBOARD or event["issue"].get("pull_request") or comment["user"]["login"] not in PUBLISHERS or comment["author_association"] not in ("OWNER","MEMBER","COLLABORATOR") or event["sender"]["login"]!=comment["user"]["login"]:
            raise ValueError("owner dashboard publication command required")
        command=comment["body"]
    target,base,pairs=parse(command)
    branch=branch_name(target,base,pairs)
    check_live(target,base,pairs,rehearsal=bool(args.preview))
    if helper.tip("refs/remotes/origin/"+target)!=base: raise ValueError("fetched target stale")
    helper.git("config","user.name","TMM integration candidate")
    helper.git("config","user.email","integration-candidate@users.noreply.github.com")
    before=helper.tip("HEAD")
    if helper.git("status","--porcelain").stdout.strip(): raise ValueError("dirty trusted checkout")
    if len(pairs)==1:
        # Reconcile an isolated LOCAL ref at the original head. Never touch
        # the actual remote feature branch; publish under the candidate prefix.
        local="feature/native-publication-local"
        helper.git("update-ref","refs/heads/"+local,pairs[0][1],"0"*40)
        result=helper.prepare(target,base,pairs,"reconcile",local,targets=TARGETS,packwiz_targets=PACKWIZ_TARGETS)
    else:
        result=helper.prepare(target,base,pairs,"batch",branch,targets=TARGETS,packwiz_targets=PACKWIZ_TARGETS)
    result["branch"]=branch
    candidate=result["candidate"]
    reject_workflows(base,candidate)
    if helper.tip("HEAD")!=before or helper.git("status","--porcelain").stdout.strip(): raise ValueError("unexpected checkout change")
    check_live(target,base,pairs,rehearsal=bool(args.preview))
    result.update(run_id=e["GITHUB_RUN_ID"],run_attempt=e["GITHUB_RUN_ATTEMPT"],published=False)
    out=Path(e["RUNNER_TEMP"])/"publication.json"
    if not args.preview:
        ref="refs/heads/"+branch
        # Empty lease is CREATE ONLY; never overwrite even an existing
        # candidate ref. No arbitrary remote, shared ref, deletion or PR write.
        url="https://github.com/"+REPO+".git"
        helper.git("-c","credential.helper=","-c","credential.helper=!gh auth git-credential","push","--force-with-lease="+ref+":",url,candidate+":"+ref)
        if api("/git/ref/heads/"+branch)["object"]["sha"]!=candidate: raise ValueError("published ref readback mismatch")
        result["published"]=True
        try: check_live(target,base,pairs)
        except ValueError: result["stale_after_publish"]=True
    out.write_text(json.dumps(result,indent=2)+"\n")
    print(json.dumps(result,indent=2))
    if result.get("stale_after_publish"): raise ValueError("published isolated candidate became stale; do not open or merge PR")

if __name__=="__main__": main()
