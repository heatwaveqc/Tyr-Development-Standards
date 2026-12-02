#!/usr/bin/env python3
"""Owner-local release safeguards; never stage, publish, or enable distribution by default."""
import argparse
import json
import subprocess
import sys
from provision_repository_settings import OWNER, TARGETS, gh, require

ENV = "tyr-release"
VAR = "TYR_RELEASE_ENABLED"
BRANCH_POLICY = dict(protected_branches=False, custom_branch_policies=True)

def immutable_status(path):
    # GitHub documents 404 for disabled immutable releases. A 404 may also
    # mask missing admin permission; only a subsequent 200 proves enablement.
    result = subprocess.run(["gh", "api", "--hostname", "github.com", "-H",
        "Accept: application/vnd.github+json", "-H",
        "X-GitHub-Api-Version: 2026-03-10", "--method", "GET", path],
        capture_output=True, text=True)
    if result.returncode:
        if "HTTP 404" in result.stderr:
            return False
        raise ValueError("Cannot read immutability: "+result.stderr.strip())
    require(json.loads(result.stdout).get("enabled") is True, "Unexpected immutable release response")
    return True

def collection(api, path, key):
    r = api(path+"?per_page=100")
    require(r["total_count"] == len(r[key]), "Unexpected pagination; inspect manually: "+path)
    return r[key]

def plan(api, immutable, name, enable=False, rights_issue=None):
    require(name in TARGETS, "Only established standalone products are in scope")
    p = "repos/"+OWNER+"/"+name
    repo = api(p)
    require(repo["full_name"] == OWNER+"/"+name and repo["default_branch"]=="main"
            and repo["permissions"]["admin"] and not repo["archived"]
            and not repo["is_template"], "Target must be active owner-administered standalone main")
    sha=api(p+"/branches/main")["commit"]["sha"]
    require(isinstance(sha,str) and len(sha)==40,"Unexpected main SHA")
    for filename in ("release.yml","module-dispatch.yml"):
        api(p+"/contents/.github/workflows/"+filename+"?ref="+sha)
    imm=immutable(p+"/immutable-releases")
    envs=collection(api,p+"/environments","environments")
    matches=[x for x in envs if x["name"]==ENV]
    require(len(matches)<=1,"Ambiguous environment")
    ep=p+"/environments/"+ENV
    ops=[]
    if not imm:
        ops.append(dict(kind="immutable",path=p+"/immutable-releases",method="PUT",body=None))
    if not matches:
        ops.append(dict(kind="environment",path=ep,method="PUT",
                        body=dict(deployment_branch_policy=BRANCH_POLICY)))
        policies=[]
    else:
        e=api(ep)
        require(e.get("deployment_branch_policy")==BRANCH_POLICY,
                name+": existing environment policy differs; preserve it and review manually")
        policies=collection(api,ep+"/deployment-branch-policies","branch_policies")
    require(not policies or (len(policies)==1 and policies[0]["name"]=="main" and
            policies[0].get("type")=="branch"),name+": conflicting or unverifiable existing branch/tag policy; review manually")
    if not policies:
        ops.append(dict(kind="main_policy",path=ep+"/deployment-branch-policies",method="POST",
                        body=dict(name="main",type="branch")))
    variables=collection(api,p+"/actions/variables","variables")
    existing=[v for v in variables if v["name"]==VAR]
    require(len(existing)<=1,"Ambiguous variable")
    value=existing[0]["value"] if existing else None
    require(value in (None,"false","true"),name+": unexpected enablement value; review manually")
    if enable:
        require(isinstance(rights_issue,int) and rights_issue>0,"Provide the local rights-review issue")
        issue=api(p+"/issues/"+str(rights_issue))
        require(issue.get("pull_request") is None and issue["number"]==rights_issue,"Expected a local review issue")
        # Owner must attest the exact source is rights-cleared; an issue alone is not approval.
        checks=api(p+"/commits/"+sha+"/check-runs?per_page=100")["check_runs"]
        for check in TARGETS[name]:
            require(any(c["name"]==check and c["head_sha"]==sha and
                        c["status"]=="completed" and c["conclusion"]=="success" and
                        c["app"]["id"]==15368 for c in checks),"Missing exact-main check: "+check)
        if value!="true":
            ops.append(dict(kind="enable",path=p+"/actions/variables"+("/"+VAR if existing else ""),
                            method="PATCH" if existing else "POST",body=dict(name=VAR,value="true")))
    return dict(repo=name,source_sha=sha,immutability="enabled" if imm else "disabled_or_unverified_404",
                environment="main-only" if policies else "needs configuration",
                release_enabled=value,rights_issue=rights_issue if enable else None,operations=ops)

def verify(api, immutable, op):
    p=op["path"]
    if op["kind"]=="immutable":
        require(immutable(p),"Immutability not verified")
    elif op["kind"]=="environment":
        require(api(p).get("deployment_branch_policy")==BRANCH_POLICY,"Environment policy mismatch")
    elif op["kind"]=="main_policy":
        r=collection(api,p,"branch_policies")
        require(len(r)==1 and r[0]["name"]=="main" and r[0].get("type")=="branch","Main-only policy mismatch")
    elif op["kind"]=="enable":
        require(api(p if p.endswith("/"+VAR) else p+"/"+VAR)["value"]=="true","Enablement readback failed")
    else:
        raise ValueError("Unknown operation")

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo",action="append",choices=tuple(TARGETS))
    parser.add_argument("--apply",action="store_true")
    parser.add_argument("--enable-release",action="store_true",
                        help="One named product only, after owner rights review of exact main")
    parser.add_argument("--rights-issue",type=int,help="Local issue documenting distribution-rights review")
    args=parser.parse_args()
    require(gh("user")["login"]==OWNER,"Authenticate gh as heatwaveqc")
    names=list(dict.fromkeys(args.repo or TARGETS))
    require(not args.enable_release or (args.repo and len(names)==1 and args.rights_issue),
            "Enablement requires exactly one explicit --repo and --rights-issue")
    require(args.enable_release or args.rights_issue is None,"Rights issue is for explicit enablement")
    plans=[plan(gh,immutable_status,n,args.enable_release,args.rights_issue) for n in names]
    print(json.dumps(plans,indent=2),flush=True)
    if not args.apply:
        print("DRY RUN: no changes.")
        return
    require(input("Type APPLY to configure these release safeguards: ").strip()=="APPLY","Canceled")
    if args.enable_release:
        q=plans[0]
        confirmation=f"RIGHTS CLEARED {q['repo']} {q['source_sha']}"
        require(input("Confirm distribution rights for exact source by typing "+confirmation+": ").strip()==confirmation,
                "Distribution not enabled")
    for q in plans:
        n=q["repo"]
        require(plan(gh,immutable_status,n,args.enable_release,args.rights_issue)==q,"Live state changed; re-plan")
        for op in q["operations"]:
            if op["kind"]=="enable":
                fresh=plan(gh,immutable_status,n,True,args.rights_issue)
                require(fresh["source_sha"]==q["source_sha"] and fresh["immutability"]=="enabled" and
                        fresh["environment"]=="main-only" and fresh["operations"]==[op],
                        "Release guards or reviewed source changed; stop")
            # Immutability uses a documented PUT with no body; all others use shared gh.
            if op["kind"]=="immutable":
                subprocess.run(["gh","api","--hostname","github.com","-H","Accept: application/vnd.github+json",
                    "-H","X-GitHub-Api-Version: 2026-03-10","--method","PUT",op["path"]],check=True)
            else:
                gh(op["path"],op["method"],op["body"])
            verify(gh,immutable_status,op)
            print("Verified",n,op["kind"],flush=True)
        require(not plan(gh,immutable_status,n,args.enable_release,args.rights_issue)["operations"],"Final readback differs")
    print("Release settings reconciled. No build, dispatch, draft, tag or publication performed.")

if __name__=="__main__":
    try:
        main()
    except (ValueError,KeyError,subprocess.CalledProcessError) as exc:
        print("STOP:",exc,file=sys.stderr)
        sys.exit(1)
