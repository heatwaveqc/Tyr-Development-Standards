#!/usr/bin/env python3
"""One explicitly authorized clean target advance; isolated Git proof only.

No network, ref mutation, CI dispatch, handoff edit or merge submission.
The controller must authenticate the grant, recheck live PR/refs, serialize,
record the attempt and obtain fresh exact CI before native integration.
"""
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess

import integration_control_grant as control
import integration_native_result as native
from prepare_integration_candidate import SAFE_BRANCH, SHA

MAX_COMMITS = 100
MAX_PATHS = 2000
MAX_OUTPUT = 8 * 1024 * 1024
PROFILE = "one-clean-target-advance"

def require(ok, reason):
    if not ok:
        raise ValueError(reason)

def digest(value):
    return hashlib.sha256(control.canonical(value).encode("ascii")).hexdigest()

def sha(value):
    require(isinstance(value,str) and SHA.fullmatch(value),"invalid exact object identity")
    return value

def git(store,*args,input=None):
    # Explicit bare object database, no worktree, hooks, external merge
    # drivers or caller-supplied Git environment/config. Caller creates and
    # populates a fresh trusted bare store, never a candidate checkout.
    env={k:v for k,v in os.environ.items() if not k.startswith("GIT_")}
    env.update(GIT_CONFIG_NOSYSTEM="1",GIT_CONFIG_GLOBAL=os.devnull,
               GIT_TERMINAL_PROMPT="0",GIT_NO_REPLACE_OBJECTS="1",
               GIT_AUTHOR_NAME="Tyr integration",GIT_AUTHOR_EMAIL="integration@users.noreply.github.com",
               GIT_COMMITTER_NAME="Tyr integration",GIT_COMMITTER_EMAIL="integration@users.noreply.github.com")
    command=["git","--git-dir="+str(Path(store).resolve()),"-c","core.hooksPath="+os.devnull,
             "-c","core.attributesFile="+os.devnull,"-c","core.quotePath=false",*args]
    p=subprocess.run(command,input=input,stdout=subprocess.PIPE,stderr=subprocess.PIPE,
                     env=env,timeout=60)
    require(p.returncode==0 and len(p.stdout)<=MAX_OUTPUT,"native Git proof failed: "+args[0])
    return p.stdout

def text(store,*args):
    return git(store,*args).decode("ascii").strip()

def check_store(store):
    require(text(store,"rev-parse","--is-bare-repository")=="true"
            and text(store,"rev-parse","--show-object-format")=="sha1"
            and text(store,"rev-parse","--is-shallow-repository")=="false",
            "fresh complete bare SHA1 store required")
    # No custom local merge drivers, filters, aliases, includes or promisor
    # remote. A default bare repository may have core and remote settings;
    # require explicitly reviewed configuration rather than running a driver.
    config=git(store,"config","--local","--no-includes","--null","--list")
    keys=[x.split(b"\n",1)[0].lower() for x in config.split(b"\0") if x]
    require(all(k in (b"core.repositoryformatversion",b"core.filemode",b"core.bare",
                      b"core.logallrefupdates",b"core.ignorecase",b"core.precomposeunicode",
                      b"core.symlinks") or
                re.fullmatch(rb"remote\.[a-z0-9_.-]+\.(url|fetch)",k) for k in keys),
            "untrusted local Git configuration")
    root=Path(store).resolve()
    require(not (root/"info/grafts").exists() and not (root/"info/attributes").exists()
            and not (root/"objects/info/alternates").exists(),
            "unsupported alternate Git history or attributes")

def commit_info(store,oid):
    sha(oid)
    require(text(store,"rev-parse","--verify",oid+"^{commit}")==oid,"not exact Git commit")
    p=text(store,"rev-list","--parents","-n","1",oid).split()
    require(p[0]==oid,"commit identity mismatch")
    return {"tree":sha(text(store,"rev-parse",oid+"^{tree}")),
            "parents":[sha(x) for x in p[1:]]}

def raw_delta(store,left,right):
    """Exact net file change, including blob object IDs and mode bits.

    Disable rename detection: rename becomes explicit old-path removal and
    new-path addition. No patch text or similarity heuristic determines
    equality. Gitlinks are not supported in this narrow pilot.
    """
    sha(left); sha(right)
    data=git(store,"diff","--raw","-z","--no-renames","--no-abbrev",
             "--no-ext-diff","--no-textconv","--ignore-submodules=none",left,right,"--")
    require(not data or data.endswith(b"\0"),"incomplete native delta")
    parts=data.split(b"\0")[:-1]
    require(len(parts)%2==0 and len(parts)//2<=MAX_PATHS,"delta exceeds bounded coverage")
    rows={}
    for i in range(0,len(parts),2):
        meta=parts[i].decode("ascii")
        path=parts[i+1].decode("utf-8",errors="strict")
        match=re.fullmatch(r":([0-7]{6}) ([0-7]{6}) ([0-9a-f]{40}) ([0-9a-f]{40}) ([ADMT])",meta)
        require(match is not None and path and not path.startswith("/")
                and all(x not in ("",".","..") for x in path.split("/"))
                and path not in rows,"ambiguous native delta")
        oldmode,newmode,oldoid,newoid,status=match.groups()
        require(oldmode in ("000000","100644","100755","120000")
                and newmode in ("000000","100644","100755","120000"),
                "unsupported file mode or gitlink")
        rows[path]=[oldmode,newmode,oldoid,newoid,status]
    return rows

def overlap(a,b):
    return any(x==y or x.startswith(y+"/") or y.startswith(x+"/") for x in a for y in b)

def reviewed_delta(store,snapshot,branch,allowed_paths):
    native.check_snapshot(snapshot,snapshot["repository"],snapshot["target"])
    require(isinstance(branch,str) and SAFE_BRANCH.fullmatch(branch)
            and branch.startswith(("feature/","fix/"))
            and branch!=snapshot["target"],"isolated feature branch required")
    git(store,"check-ref-format","refs/heads/"+branch)
    head,base=snapshot["head"],snapshot["base"]
    c=commit_info(store,snapshot["candidate"])
    require(c["parents"]==[base,head] and c["tree"]==snapshot["tree"]
            and c["tree"]==commit_info(store,head)["tree"],
            "reviewed candidate not exact clean original feature")
    require(text(store,"merge-base","--all",base,head)==base,
            "reviewed base is not ancestor of reviewed head")
    delta=raw_delta(store,base,head)
    require(bool(delta) and set(delta)<=set(allowed_paths)
            and digest(sorted(delta))==snapshot["paths"],
            "reviewed feature paths or scope changed")
    return delta

def grant_binding(store,snapshot,branch,allowed_paths):
    """Exact original binding plus an explicit, non-legacy one-advance clause."""
    check_store(store)
    delta=reviewed_delta(store,snapshot,branch,allowed_paths)
    return dict(snapshot,advance={"mode":PROFILE,"branch":branch,
                                  "delta":digest(delta),"max_advances":1})

def authorize(api,binding,cfg,integrator_ids,now):
    require(isinstance(binding.get("advance"),dict)
            and set(binding["advance"])=={"mode","branch","delta","max_advances"}
            and binding["advance"]["mode"]==PROFILE
            and type(binding["advance"]["max_advances"]) is int
            and binding["advance"]["max_advances"]==1,"explicit one-advance grant required")
    # Existing trusted issue-comment reader authenticates the entire binding,
    # including advance. An exact-only legacy grant cannot match this form.
    return control.authorization(api,binding,cfg,integrator_ids,now)

def prepare(store,binding,new_base,allowed_paths,queued_paths):
    """Prepare a local object/tree proof without creating or advancing any ref."""
    check_store(store)
    require(isinstance(binding,dict) and "advance" in binding,"advance scope absent")
    original={k:v for k,v in binding.items() if k!="advance"}
    branch=binding["advance"]["branch"]
    require(grant_binding(store,original,branch,allowed_paths)==binding,
            "reviewed advance binding mismatch")
    base,head=original["base"],original["head"]
    sha(new_base)
    require(new_base!=base and text(store,"merge-base","--all",base,new_base)==base
            and text(store,"merge-base","--all",head,new_base)==base,
            "target did not advance independently from reviewed base")
    delta=reviewed_delta(store,original,branch,allowed_paths)
    require(isinstance(queued_paths,list) and all(isinstance(p,str) and p for p in queued_paths)
            and not overlap(delta,queued_paths),"overlapping queued paths")
    commits=text(store,"rev-list","--max-count="+str(MAX_COMMITS+1),base+".."+new_base).splitlines()
    require(0<len(commits)<=MAX_COMMITS,"intervening target history exceeds bound")
    touched=set(raw_delta(store,base,new_base))
    # Include edits subsequently reverted, and all merge-parent differences.
    for oid in commits:
        for parent in commit_info(store,oid)["parents"]:
            touched.update(raw_delta(store,parent,oid))
        require(len(touched)<=MAX_PATHS,"intervening path inventory exceeds bound")
    require(not overlap(delta,touched),"overlapping intervening target changes")
    # Native merge-tree, with no worktree or user-configured merge drivers.
    output=git(store,"merge-tree","--write-tree",head,new_base).decode("ascii").splitlines()
    require(len(output)==1,"native Git reported additional merge information")
    tree=sha(output[0])
    require(text(store,"cat-file","-t",tree)=="tree","native merge tree unavailable")
    require(raw_delta(store,new_base,tree)==delta,
            "mechanical merge changed reviewed feature blob/mode delta")
    return {"schema":1,"binding":binding,"base":new_base,"head":head,"tree":tree,
            "parents":[head,new_base],"target_paths":sorted(touched),
            "feature_delta":digest(delta),"fresh_ci_required":True}

def create_object(store,proof,allowed_paths,queued_paths):
    """Create the derived commit in the isolated object store; no ref update."""
    require(prepare(store,proof["binding"],proof["base"],allowed_paths,queued_paths)==proof,
            "advance proof changed")
    message=("Tyr mechanical clean target advance\n\nReviewed head "+proof["head"]+
             "\nTarget base "+proof["base"]+"\nReviewed delta "+proof["feature_delta"]+"\n")
    args=["commit-tree",proof["tree"],"-p",proof["head"],"-p",proof["base"]]
    derived=sha(git(store,*args,input=message.encode("ascii")).decode("ascii").strip())
    verify_derived(store,proof,derived,allowed_paths,queued_paths)
    return derived

def verify_derived(store,proof,derived,allowed_paths,queued_paths):
    """Recompute original proof, require exact derived parents/tree/delta."""
    require(prepare(store,proof["binding"],proof["base"],allowed_paths,queued_paths)==proof,
            "advance proof stale or changed")
    actual=commit_info(store,derived)
    require(actual=={"tree":proof["tree"],"parents":proof["parents"]},
            "derived head ancestry/tree differs from reviewed advance")
    require(digest(raw_delta(store,proof["base"],derived))==proof["feature_delta"],
            "derived head feature delta changed")
    return {"head":derived,"base":proof["base"],"tree":proof["tree"],
            "original_head":proof["head"],"fresh_ci_required":True}
