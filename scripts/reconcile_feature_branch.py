#!/usr/bin/env python3
"""Exact single-feature repair; preview is read-only, apply is a reviewed FF lease."""
import argparse
import json
import os
from pathlib import Path
import re
import subprocess
import sys

import native_packwiz_merge as packwiz
import prepare_integration_candidate as helper

REPO = re.compile(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+")
SHA = helper.SHA
LOGIN = re.compile(r"[A-Za-z0-9][A-Za-z0-9-]{0,38}")
FEATURE = re.compile(r"(?:feature|fix)/[A-Za-z0-9][A-Za-z0-9._/-]{0,149}")
EXPERIMENT = re.compile(r"experiment/[A-Za-z0-9][A-Za-z0-9._/-]{0,149}")


def require(ok, why):
    if not ok:
        raise ValueError(why)


def config(env):
    repo=env["GITHUB_REPOSITORY"]
    require(REPO.fullmatch(repo),"invalid repository")
    targets=json.loads(env["TYR_TARGETS"])
    packs=json.loads(env["TYR_PACKWIZ_TARGETS"])
    writers=json.loads(env["TYR_WRITERS"])
    experiments=json.loads(env.get("TYR_EXPERIMENT_REFS","[]"))
    require(isinstance(targets,list) and bool(targets) and all(isinstance(x,str) and helper.REF.fullmatch(x) for x in targets) and len(set(targets))==len(targets),"invalid target policy")
    require(isinstance(packs,list) and all(isinstance(x,str) for x in packs) and len(set(packs))==len(packs) and set(packs)<=set(targets),"invalid Packwiz target policy")
    require(isinstance(writers,list) and bool(writers) and all(isinstance(x,str) and LOGIN.fullmatch(x) for x in writers) and len(set(writers))==len(writers),"invalid writer policy")
    require(isinstance(experiments,list) and all(isinstance(x,str) and EXPERIMENT.fullmatch(x) and x not in targets for x in experiments) and len(set(experiments))==len(experiments),"invalid exact experiment ref policy")
    return repo,targets,packs,writers,experiments


def command(event, env, writers):
    c=event["comment"]
    default=event["repository"]["default_branch"]
    require(env["GITHUB_EVENT_NAME"]=="issue_comment" and env["GITHUB_REF"]=="refs/heads/"+default and event["repository"]["full_name"]==env["GITHUB_REPOSITORY"] and event["issue"].get("pull_request"),"default-branch PR comment required")
    require(c["user"]["login"] in writers and c["author_association"] in ("OWNER","MEMBER","COLLABORATOR") and event["sender"]["login"]==c["user"]["login"],"writer not authorized")
    p=c["body"].split()
    require(len(p) in (5,6) and p[0]=="/feature-reconcile" and p[1] in ("preview","apply") and p[2] in ("refresh","reconcile"),"invalid repair command")
    apply=p[1]=="apply"
    require((apply and len(p)==6) or (not apply and len(p)==5),"apply requires exact reviewed tree")
    require(all(SHA.fullmatch(x) for x in p[3:]),"full lowercase object SHAs required")
    require(env["TYR_PHASE"]==p[1],"wrong workflow permission phase")
    n=event["issue"]["number"]
    require(type(n) is int and n>0,"invalid PR number")
    return n,p[2],p[3],p[4],p[5] if apply else None


def live(read, repo, n, head, base, targets, default, experiments=()):
    p=read("/pulls/"+str(n))
    h,b=p["head"],p["base"]
    branch,target=h["ref"],b["ref"]
    require(p["state"]=="open" and h["repo"]["full_name"]==repo and b["repo"]["full_name"]==repo,"open same-repository PR required")
    require((FEATURE.fullmatch(branch) or branch in experiments) and branch not in targets and branch!=default and target in targets and target!=branch,"unapproved feature or target")
    require(helper.git("check-ref-format","refs/heads/"+branch,check=False).returncode==0,"invalid feature ref")
    # PR base.sha can lag the live target ref for stale/conflicting PRs.
    # Base repository/name remain checked above; the exact live target ref
    # below is the authoritative lease. Keep the PR head identity check too.
    require(h["sha"]==head,"PR lease moved")
    require(read("/git/ref/heads/"+branch)["object"]["sha"]==head and read("/git/ref/heads/"+target)["object"]["sha"]==base,"remote lease moved")
    return branch,target


def tree_for(mode, head, base, pack):
    helper.oid(head)
    helper.oid(base)
    require(helper.git("rev-parse","--show-object-format").stdout.strip()=="sha1","unsupported object format")
    if mode=="refresh":
        require(pack,"refresh only supported on opted-in Packwiz targets")
        tree,info=packwiz.refresh(head)
        parents=[head]
    elif mode=="reconcile":
        # Avoid empty/meaningless merge commits and stale lock parents.
        require(not helper.ancestor(base,head),"target already included; refresh if needed")
        if pack:
            tree,info=packwiz.relock(head,base)
        else:
            tree,info=helper.clean_tree(head,base),None
        parents=[head,base]
    else:
        raise ValueError("unsupported repair mode")
    paths=helper.git("diff","--no-ext-diff","--no-textconv","--name-only","-z",head,tree).stdout.split("\0")
    paths=sorted(set(paths)-{""})
    require(not any(p.startswith(".github/workflows/") or p==".github/workflows" for p in paths),"workflow changes require separate review route")
    if mode=="refresh":
        require(set(paths)<=packwiz.locks.LOCKS,"refresh changed non-lock source")
    return tree,parents,info,paths


def run(env, event, read, push, out):
    repo,targets,packs,writers,experiments=config(env)
    n,mode,head,base,expected=command(event,env,writers)
    default=event["repository"]["default_branch"]
    branch,target=live(read,repo,n,head,base,targets,default,experiments)
    before=helper.tip("HEAD")
    require(not helper.git("status","--porcelain").stdout.strip(),"dirty trusted checkout")
    tree,parents,info,paths=tree_for(mode,head,base,target in packs)
    require(helper.tip("HEAD")==before and not helper.git("status","--porcelain").stdout.strip(),"unexpected checkout change")
    report={"schema":1,"repository":repo,"pr":n,"mode":mode,"phase":env["TYR_PHASE"],"branch":branch,"target":target,"head":head,"base":base,"tree":tree,"parents":parents,"changed_paths":paths,"packwiz":info,"run_id":env["GITHUB_RUN_ID"],"run_attempt":env["GITHUB_RUN_ATTEMPT"],"tooling_ref":env["TYR_TOOLING_REF"],"published":False,"requires_review_and_ci":True}
    # Full review diff is an artifact, never interpreted as shell or instructions.
    patch=packwiz.git("diff","--no-ext-diff","--no-textconv","--binary",head,tree).stdout
    require(len(patch)<=20_000_000,"review diff exceeds bounded artifact size")
    (out/"review.patch").write_bytes(patch)
    def save():
        (out/"receipt.json").write_text(json.dumps(report,indent=2)+"\n")
    save()
    require(live(read,repo,n,head,base,targets,default,experiments)==(branch,target),"PR identity moved")
    if expected is not None:
        require(tree==expected,"reviewed tree mismatch")
        if mode=="refresh" and not paths:
            report["no_change"]=True
        else:
            args=["commit-tree",tree]
            for parent in parents:
                args+=["-p",parent]
            commit=helper.oid(helper.git(*args,input=f"feature: {mode} PR #{n}\n\nBase {base}\nHead {head}\nReviewed tree {tree}\n").stdout.strip())
            require(helper.ancestor(head,commit),"not fast-forward")
            require(live(read,repo,n,head,base,targets,default,experiments)==(branch,target),"PR identity moved before push")
            report["candidate"]=commit
            save()
            push(repo,branch,head,commit)
            require(read("/git/ref/heads/"+branch)["object"]["sha"]==commit,"published ref mismatch")
            report["published"]=True
            save()
            try:
                require(live(read,repo,n,commit,base,targets,default,experiments)==(branch,target),"PR identity moved after push")
            except (ValueError,KeyError,TypeError,subprocess.SubprocessError):
                report["stale_after_publish"]=True
                save()
                raise
    save()
    print(json.dumps(report,indent=2))
    return report


def main():
    env=os.environ
    event=json.loads(Path(env["GITHUB_EVENT_PATH"]).read_text())
    repo=env["GITHUB_REPOSITORY"]
    def read(path):
        return json.loads(subprocess.check_output(["gh","api","repos/"+repo+path],timeout=60))
    def push(repo,branch,head,commit):
        ref="refs/heads/"+branch
        # Exact old SHA lease plus explicit ancestry check; no history rewrite.
        subprocess.run(["git","-c","credential.helper=","-c","credential.helper=!gh auth git-credential","-c","core.hooksPath=/dev/null","push","--force-with-lease="+ref+":"+head,"https://github.com/"+repo+".git",commit+":"+ref],check=True,timeout=120)
    helper.git("config","user.name","Tyr feature reconciliation")
    helper.git("config","user.email","feature-reconciliation@users.noreply.github.com")
    out=Path(env["RUNNER_TEMP"])/"feature-reconciliation"
    out.mkdir(exist_ok=True)
    run(env,event,read,push,out)


if __name__=="__main__":
    try:
        main()
    except (ValueError,KeyError,TypeError,OSError,subprocess.SubprocessError) as exc:
        print("REFUSED:",exc,file=sys.stderr)
        sys.exit(1)
