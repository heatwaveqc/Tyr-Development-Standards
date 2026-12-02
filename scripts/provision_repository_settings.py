#!/usr/bin/env python3
"""Owner-local, dry-run-first administration of existing standalone Tyr repositories."""
import argparse
import json
import subprocess
import sys

OWNER = "heatwaveqc"
TEMPLATE = OWNER+"/Tyr-Mod-Template"
TARGETS = {
    "Garden-of-Friendship": ["module / verify"],
    "Tyr-Library": ["module / verify"],
    "Traders-Vengeance": ["module / verify", "natural-spawn-static"],
    "Tyr-Prefab": ["module / verify", "converter-fixtures"],
    "Tyr-Utilities": ["module / verify", "tectonic-registry-check"],
}
STATUS = ("needs-triage","needs-decision","needs-research","ready-to-code","coding",
          "blocked","needs-review","ready-for-integration","awaiting-build",
          "ready-for-qa","complete","deferred")

def require(ok, msg):
    if not ok:
        raise ValueError(msg)

def gh(path, method="GET", body=None, pages=False):
    cmd = ["gh","api","--hostname","github.com","-H","Accept: application/vnd.github+json",
           "-H","X-GitHub-Api-Version: 2022-11-28","--method",method,path]
    if pages:
        cmd += ["--paginate","--slurp"]
    if body is not None:
        cmd += ["--input","-"]
    raw = subprocess.check_output(cmd, input=json.dumps(body) if body is not None else None, text=True)
    result = json.loads(raw) if raw.strip() else None
    return [item for page in result for item in page] if pages else result

def policy(r):
    return {k:r[k] for k in ("github_owned_allowed","verified_allowed","patterns_allowed")}

def normalized(p):
    return dict(github_owned_allowed=p["github_owned_allowed"],verified_allowed=p["verified_allowed"],
                patterns_allowed=sorted(p["patterns_allowed"]))

def read_template(api):
    p="repos/"+TEMPLATE
    repo=api(p)
    require(repo["is_template"] and repo["default_branch"]=="main", "Template not initialized")
    rules=api(p+"/rulesets?per_page=100",pages=True)
    rows=[r for r in rules if r["name"]=="Protect Main" and r["enforcement"]=="active"]
    require(len(rows)==1,"Expected one active template Protect Main")
    rule=api(p+"/rulesets/"+str(rows[0]["id"]))
    require(rule["target"]=="branch" and rule["conditions"]["ref_name"]==dict(include=["refs/heads/main"],exclude=[]) and not rule.get("bypass_actors"), "Unexpected template ruleset scope or bypass")
    rules_by_type={r["type"]:r for r in rule["rules"]}
    require(set(rules_by_type)=={"deletion","non_fast_forward","pull_request","required_status_checks"},"Unexpected template rules")
    check=rules_by_type["required_status_checks"]["parameters"]
    require(check["strict_required_status_checks_policy"] and check["required_status_checks"]==[dict(context="module / verify",integration_id=15368)],"Template check contract changed; review")
    pr=rules_by_type["pull_request"]["parameters"]
    require(pr["required_approving_review_count"]==0 and not pr.get("require_code_owner_review") and not pr.get("require_last_push_approval") and not pr.get("required_reviewers"),"Template review contract changed; review")
    actions=api(p+"/actions/permissions")
    require(actions["enabled"] and actions["allowed_actions"]=="selected","Template must have selected Actions policy")
    selected=policy(api(p+"/actions/permissions/selected-actions"))
    require(selected["github_owned_allowed"] and not selected["verified_allowed"] and "gradle/actions/*" in selected["patterns_allowed"],"Unexpected template allowlist; review in UI")
    require(all(x.startswith(("gradle/actions/","heatwaveqc/")) for x in selected["patterns_allowed"]),"Unexpected template allowlist entries; review")
    workflow=api(p+"/actions/permissions/workflow")
    require(workflow["default_workflow_permissions"]=="read" and not workflow["can_approve_pull_request_reviews"],"Template default token or PR approval policy is not least privilege")
    source_labels={l["name"]:l for l in api(p+"/labels?per_page=100",pages=True)}
    labels=[]
    for status in STATUS:
        name="status: "+status
        l=source_labels.get(name)
        labels.append(dict(name=name,color=l["color"] if l else "6c757d",
                           description=(l.get("description") or "") if l else "Tyr work-management state"))
    return rule,selected,workflow,labels

def desired_rules(template, names):
    out={k:template[k] for k in ("name","target","enforcement","conditions")}
    out["bypass_actors"]=[]
    out["rules"]=[]
    for r in template["rules"]:
        if r["type"]=="required_status_checks":
            params=dict(r["parameters"],required_status_checks=[dict(context=n,integration_id=15368) for n in names])
            out["rules"].append(dict(type=r["type"],parameters=params))
        else:
            out["rules"].append(r)
    return out

def same_rules(a,b):
    keys=("name","target","enforcement","conditions","bypass_actors","rules")
    return all(a.get(k,[])==b.get(k,[]) for k in keys)

def plan_repo(api,name,template):
    require(name in TARGETS,"Target not in explicit standalone allowlist")
    rule,selected,workflow,labels=template
    p="repos/"+OWNER+"/"+name
    repo=api(p)
    require(repo["full_name"]==OWNER+"/"+name and repo["default_branch"]=="main"
            and repo["permissions"]["admin"] and not repo["archived"],"Target not owner-administered active main")
    require(repo["has_issues"] and repo["allow_merge_commit"],"Existing issue or merge policy differs; review manually")
    require(repo["delete_branch_on_merge"],"Merged-head cleanup not already enabled; review local branch lifecycle")
    branch=api(p+"/branches/main")
    sha=branch["commit"]["sha"]
    checks=api(p+"/commits/"+sha+"/check-runs?per_page=100")["check_runs"]
    for n in TARGETS[name]:
        require(any(c["name"]==n and c["head_sha"]==sha and c["status"]=="completed" and
                    c["conclusion"]=="success" and c["app"]["id"]==15368 for c in checks),
                name+": no successful exact-main GitHub Actions check "+n)
    desired=desired_rules(rule,TARGETS[name])
    rules=api(p+"/rulesets?per_page=100",pages=True)
    ops=[]
    if rules:
        require(len(rules)==1 and rules[0]["name"]==desired["name"],name+": other rulesets exist; preserve and review manually")
        current=api(p+"/rulesets/"+str(rules[0]["id"]))
        require(same_rules(current,desired),name+": existing rules differ; preserve and review manually")
    else:
        require(not branch["protected"],name+": existing classic protection; preserve and review manually")
        ops.append(dict(path=p+"/rulesets",method="POST",body=desired,kind="rules"))
    actions=api(p+"/actions/permissions")
    require(actions["enabled"],name+": Actions disabled; review manually")
    if actions["allowed_actions"]=="all":
        ops += [dict(path=p+"/actions/permissions",method="PUT",body=dict(enabled=True,allowed_actions="selected"),kind="actions"),
                dict(path=p+"/actions/permissions/selected-actions",method="PUT",body=selected,kind="selected")]
    elif actions["allowed_actions"]=="selected":
        current=policy(api(p+"/actions/permissions/selected-actions"))
        require(normalized(current)==normalized(selected),name+": existing selected allowlist differs; preserve and review manually")
    else:
        raise ValueError(name+": nonstandard Actions policy; preserve and review manually")
    current=api(p+"/actions/permissions/workflow")
    if current!=workflow:
        ops.append(dict(path=p+"/actions/permissions/workflow",method="PUT",body=workflow,kind="workflow"))
    have={l["name"] for l in api(p+"/labels?per_page=100",pages=True)}
    ops += [dict(path=p+"/labels",method="POST",body=l,kind="label") for l in labels if l["name"] not in have]
    # Add branch rules last so a partial run never applies protection before CI policy.
    return dict(repo=name,source_sha=sha,checks=TARGETS[name],operations=sorted(ops,key=lambda o:o["kind"]=="rules"))

def verify_operation(api,op):
    p,body,kind=op["path"],op["body"],op["kind"]
    if kind=="rules":
        rows=[r for r in api(p+"?per_page=100",pages=True) if r["name"]==body["name"]]
        require(len(rows)==1 and same_rules(api(p+"/"+str(rows[0]["id"])),body),"Ruleset readback mismatch")
    elif kind=="label":
        require(any(x["name"]==body["name"] for x in api(p+"?per_page=100",pages=True)),"Label readback mismatch")
    elif kind=="selected":
        require(normalized(policy(api(p)))==normalized(body),"Actions allowlist readback mismatch")
    else:
        actual=api(p)
        require(all(actual.get(k)==v for k,v in body.items()),"Setting readback mismatch")

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo",action="append",choices=tuple(TARGETS),help="Limit to named standalone product; repeat as needed")
    parser.add_argument("--apply",action="store_true",help="Apply the displayed plan after explicit confirmation")
    args=parser.parse_args()
    require(gh("user")["login"]==OWNER,"Authenticate gh CLI as heatwaveqc")
    template=read_template(gh)
    names=list(dict.fromkeys(args.repo or TARGETS))
    plans=[plan_repo(gh,n,template) for n in names]
    print(json.dumps(plans,indent=2),flush=True)
    if not args.apply:
        print("DRY RUN: no settings changed.")
        return
    require(input("Type APPLY to apply only this plan: ").strip()=="APPLY","Canceled")
    for plan in plans:
        # Refuse drift; never update existing rules, labels, or a divergent allowlist.
        require(plan_repo(gh,plan["repo"],read_template(gh))==plan,"Live state changed; inspect new dry-run")
        for op in plan["operations"]:
            # If a selected-policy transition is interrupted, stop and inspect the live UI.
            # Never retry ambiguous POSTs or loosen settings automatically.
            gh(op["path"],op["method"],op["body"])
            verify_operation(gh,op)
            print("Verified",plan["repo"],op["kind"],flush=True)
        require(not plan_repo(gh,plan["repo"],read_template(gh))["operations"],"Post-apply drift")
    print("All selected repositories reconciled; no source, release, ref or secret changes.")

if __name__=="__main__":
    try:
        main()
    except (ValueError,KeyError,subprocess.CalledProcessError) as exc:
        print("STOP:",exc,file=sys.stderr)
        sys.exit(1)
