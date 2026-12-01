#!/usr/bin/env python3
"""Local, review-only Git reconciliation and batch-candidate construction.

No fetch, push, checkout, merge of shared refs, deletion, PR mutation or build.
Default previews merge trees; --write-local creates/advances only an explicitly
named isolated local branch using compare-and-swap. Caller verifies live remote
leases, approved scope and dependencies separately before pushing or merging.
"""
import argparse
import json
import re
import subprocess
import sys

SHA=re.compile(r"[0-9a-f]{40}")
REF=re.compile(r"[A-Za-z0-9][A-Za-z0-9._/-]{0,149}")
SAFE_BRANCH=re.compile(r"(?:feature|fix|integration/candidate)/[A-Za-z0-9][A-Za-z0-9._/-]{0,149}")

def git(*args, check=True, input=None):
    p=subprocess.run(["git",*args],text=True,input=input,stdout=subprocess.PIPE,stderr=subprocess.PIPE)
    if check and p.returncode: raise ValueError("git "+args[0]+": "+p.stderr.strip())
    return p

def oid(value):
    if not SHA.fullmatch(value): raise ValueError("expected full lowercase SHA")
    actual=git("rev-parse","--verify",value+"^{commit}").stdout.strip()
    if actual!=value: raise ValueError("not exact commit")
    return actual

def tip(ref):
    return git("rev-parse","--verify",ref).stdout.strip()

def ancestor(a,b):
    p=git("merge-base","--is-ancestor",a,b,check=False)
    if p.returncode not in (0,1): raise ValueError("ancestry check failed")
    return p.returncode==0

def clean_tree(left,right):
    # Git's native merge machinery preserves modes, binary blobs and renames.
    p=git("merge-tree","--write-tree",left,right,check=False)
    if p.returncode:
        raise ValueError("non-clean merge; resolve manually on a feature branch:\n"+p.stdout[:6000]+"\n"+p.stderr[:1000])
    tree=p.stdout.splitlines()[0].strip()
    if not SHA.fullmatch(tree) or git("cat-file","-t",tree).stdout.strip()!="tree":
        raise ValueError("unexpected merge tree")
    return tree

def commit(tree,left,right,message):
    return oid(git("commit-tree",tree,"-p",left,"-p",right,input=message+"\n").stdout.strip())

def validate_branch(branch):
    if not SAFE_BRANCH.fullmatch(branch) or git("check-ref-format","refs/heads/"+branch,check=False).returncode:
        raise ValueError("isolated feature/fix/integration/candidate branch required")
    # Updating a checked-out branch bypasses the working index. Refuse even
    # if another linked worktree owns it.
    if "branch refs/heads/"+branch in git("worktree","list","--porcelain").stdout.splitlines():
        raise ValueError("destination checked out; use another worktree/branch")

def changed(base,head):
    return git("diff","--name-status",base,head).stdout.splitlines()

def prepare(target,base,entries,mode,branch,*,targets,packwiz_targets=()):
    if not targets or target not in targets or not set(packwiz_targets)<=set(targets): raise ValueError("unsupported target")
    if not REF.fullmatch(target) or git("check-ref-format","refs/heads/"+target,check=False).returncode: raise ValueError("invalid target")
    if branch in targets: raise ValueError("destination is a shared target")
    if git("rev-parse","--show-object-format").stdout.strip()!="sha1": raise ValueError("unsupported object format")
    base=oid(base)
    if tip("refs/remotes/origin/"+target)!=base:
        raise ValueError("local origin target does not match expected base; fetch/review first")
    validate_branch(branch)
    if not entries or len(entries)>5 or len({n for n,h in entries})!=len(entries) or len({h for n,h in entries})!=len(entries):
        raise ValueError("one to five distinct PR/head pairs required")
    if mode=="reconcile" and len(entries)!=1: raise ValueError("reconcile requires one PR")
    if mode=="batch" and (len(entries)<2 or not branch.startswith("integration/candidate/")):
        raise ValueError("batch requires two to five PRs and integration/candidate branch")
    current=base; steps=[]
    for n,h in entries:
        if type(n) is not int or n<=0: raise ValueError("invalid PR number")
        h=oid(h)
        if ancestor(h,current): raise ValueError("member already included or stacked duplicate; review order")
        if mode=="reconcile":
            if tip("refs/heads/"+branch)!=h: raise ValueError("local feature lease mismatch")
            left,right=h,base
        else:
            left,right=current,h
        relock=None
        if target in packwiz_targets:
            from native_packwiz_merge import relock as merge_locks
            tree,relock=merge_locks(left,right)
        else:
            tree=clean_tree(left,right)
        # A local object is necessary to feed each next native merge; no ref
        # is moved during preview. Unreferenced preview objects are ordinary Git GC candidates.
        successor=commit(tree,left,right,f"integration: {mode} PR #{n}\n\nTarget {target}\nBase {base}\nFeature {h}")
        steps.append({"pr":n,"head":h,"parents":[left,right],"tree":tree,"commit":successor})
        if relock is not None: steps[-1]["packwiz"]=relock
        current=successor
    if not ancestor(base,current) or any(not ancestor(h,current) for n,h in entries):
        raise ValueError("candidate lost ancestry")
    return {"schema":1,"mode":mode,"target":target,"base":base,"branch":branch,
            "members":steps,"candidate":current,"tree":steps[-1]["tree"],
            "changed_paths":changed(base,current),"requires_review_and_ci":True}

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("mode",choices=["reconcile","batch"])
    p.add_argument("--target",required=True)
    p.add_argument("--allowed-target",action="append",required=True,help="Explicit consumer policy target; repeat for all shared targets")
    p.add_argument("--packwiz-target",action="append",default=[],help="Opt in to Packwiz reconciliation on this approved target")
    p.add_argument("--base",required=True)
    p.add_argument("--branch",required=True)
    p.add_argument("--member",action="append",required=True,help="PR_NUMBER:FULL_SHA, in reviewed dependency order")
    p.add_argument("--write-local",action="store_true")
    args=p.parse_args()
    entries=[]
    for item in args.member:
        n,h=item.split(":",1)
        entries.append((int(n),h))
    result=prepare(args.target,args.base,entries,args.mode,args.branch,targets=set(args.allowed_target),packwiz_targets=set(args.packwiz_target))
    if args.write_local:
        if tip("refs/remotes/origin/"+args.target)!=args.base: raise ValueError("local base moved")
        validate_branch(args.branch)
        expected=entries[0][1] if args.mode=="reconcile" else "0"*40
        git("update-ref","refs/heads/"+args.branch,result["candidate"],expected)
        if tip("refs/heads/"+args.branch)!=result["candidate"]: raise ValueError("ref readback failed")
    result["local_ref_written"]=args.write_local
    print(json.dumps(result,indent=2))

if __name__=="__main__":
    try: main()
    except (ValueError,OSError,IndexError) as e:
        print("REFUSED:",e,file=sys.stderr);sys.exit(1)
