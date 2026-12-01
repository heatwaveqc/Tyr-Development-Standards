#!/usr/bin/env python3
"""Reconcile generated Packwiz locks without changing installed-file intent.

Run from a canonical-LF consumer checkout. Default is a dry run. The only
writes with --apply are index.toml and pack.toml. Never stages/commits/fetches,
adds unindexed files, resolves actual content conflicts, downloads or builds.
"""
from __future__ import annotations
import argparse
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import re
import subprocess
import sys
import tempfile
import tomllib

LOCKS = {"index.toml", "pack.toml"}
SHA256 = re.compile(r"[0-9a-f]{64}")
ABSENT = object()

def digest(data):
    return hashlib.sha256(data).hexdigest()

def git(root, *args):
    p = subprocess.run(["git", *args], cwd=root, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    if p.returncode:
        raise ValueError("git "+ " ".join(args)+": "+p.stderr.decode(errors="replace").strip())
    return p.stdout

def valid_path(name):
    if not isinstance(name,str) or not name or "\\" in name or any(ord(c)<32 for c in name):
        raise ValueError("unsafe index path")
    p=PurePosixPath(name)
    if p.is_absolute() or ".." in p.parts or str(p)!=name or name in LOCKS or name.startswith(".git/") or name==".git":
        raise ValueError("unsafe index path: "+name)
    return name

def read_index(data):
    d=tomllib.loads(data.decode("utf-8"))
    if set(d)!={"hash-format","files"} or d["hash-format"]!="sha256" or not isinstance(d["files"],list):
        raise ValueError("unsupported Packwiz index schema; review explicitly")
    result={}
    for row in d["files"]:
        if not {"file","hash"}<=set(row) or not set(row)<={"file","hash","metafile","preserve"}:
            raise ValueError("unsupported index entry; review explicitly")
        name=valid_path(row["file"])
        if name in result or not isinstance(row["hash"],str) or not SHA256.fullmatch(row["hash"]):
            raise ValueError("duplicate/invalid index entry: "+name)
        meta={k:v for k,v in row.items() if k not in ("file","hash")}
        if any(type(v) is not bool for v in meta.values()):
            raise ValueError("non-boolean index metadata: "+name)
        result[name]=meta
    return result

def read_pack(data):
    d=tomllib.loads(data.decode("utf-8"))
    index=d.get("index",{})
    if set(index)!={"file","hash-format","hash"} or index["file"]!="index.toml" or index["hash-format"]!="sha256" or not isinstance(index["hash"],str) or not SHA256.fullmatch(index["hash"]):
        raise ValueError("unsupported pack index metadata")
    return d

def pack_intent(data):
    d=read_pack(data)
    del d["index"]["hash"]
    return d

def three_way(base, left, right, label):
    if left==right: return left
    if left==base: return right
    if right==base: return left
    raise ValueError("semantic conflict (not a generated hash): "+label)

def merge_index(base,left,right):
    out={}
    for path in sorted(set(base)|set(left)|set(right)):
        value=three_way(base.get(path,ABSENT),left.get(path,ABSENT),right.get(path,ABSENT),path)
        if value is not ABSENT: out[path]=value
    return out

def merge_pack(base,left,right):
    a,b,c=map(pack_intent,(base,left,right))
    selected=three_way(a,b,c,"pack.toml non-hash values")
    return left if selected==b else right

def staged_files(root):
    rows={}
    for row in git(root,"ls-files","--stage","-z").split(b"\0"):
        if not row: continue
        head,path=row.split(b"\t",1)
        mode,sha,stage=head.decode("ascii").split()
        name=path.decode("utf-8")
        if stage=="0": rows[name]=(mode,sha)
    return rows

def indexed_bytes(root,path,staged):
    if path not in staged:
        raise ValueError("indexed path is missing or not staged/tracked: "+path)
    mode,sha=staged[path]
    if mode not in ("100644","100755"):
        raise ValueError("indexed path is not a regular Git file: "+path)
    p=root/path
    if not p.is_file() or p.is_symlink() or p.resolve()!=p:
        raise ValueError("indexed path missing or resolves through a link: "+path)
    data=p.read_bytes()
    # Verify exact canonical working bytes, not git's filtered/EOL-converted bytes.
    actual=hashlib.sha1(b"blob "+str(len(data)).encode()+b"\0"+data).hexdigest()
    if actual!=sha:
        raise ValueError("stage reviewed canonical bytes first: "+path)
    return data

def render_index(entries,read):
    rows=['hash-format = "sha256"','']
    for path,meta in sorted(entries.items()):
        valid_path(path)
        rows += ["[[files]]","file = "+json.dumps(path,ensure_ascii=False),'hash = "'+digest(read(path))+'"']
        for key in sorted(meta):
            rows.append(key+" = "+str(meta[key]).lower())
        rows.append("")
    return ("\n".join(rows)+"\n").encode("utf-8")

def render_pack(data,index):
    text=data.decode("utf-8")
    # Preserve all non-hash settings and comments. Edit only [index].hash.
    parts=re.split(r"(?m)^(?=\[[^\n]+\]\s*$)",text)
    found=0
    for i,part in enumerate(parts):
        if part.splitlines() and part.splitlines()[0].strip()=="[index]":
            parts[i],count=re.subn(r'(?m)^(\s*hash\s*=\s*)"[0-9a-f]{64}"(\s*(?:#[^\n]*)?)$',lambda m:m[1]+'"'+digest(index)+'"'+m[2],part)
            found+=count
    if found!=1: raise ValueError("cannot uniquely locate [index].hash")
    result="".join(parts).encode()
    if pack_intent(result)!=pack_intent(data) or read_pack(result)["index"]["hash"]!=digest(index):
        raise ValueError("unexpected pack rewrite")
    return result

def snapshot(root,ref):
    index=git(root,"show",ref+":index.toml")
    pack=git(root,"show",ref+":pack.toml")
    entries=read_index(index)
    if read_pack(pack)["index"]["hash"]!=digest(index):
        raise ValueError("parent pack/index lock chain already invalid: "+ref)
    return entries,pack

def prepare(root,merge):
    if git(root,"rev-parse","--show-object-format").strip()!=b"sha1":
        raise ValueError("unsupported Git object format")
    conflicts=set(git(root,"diff","--name-only","--diff-filter=U","-z").decode().split("\0"))-{""}
    if conflicts-LOCKS or (conflicts and not merge):
        raise ValueError("resolve non-generated conflicts first: "+", ".join(sorted(conflicts-LOCKS or conflicts)))
    unstaged=set(git(root,"diff","--name-only","-z").decode().split("\0"))-{""}
    if unstaged-LOCKS:
        raise ValueError("stage reviewed source changes first: "+", ".join(sorted(unstaged-LOCKS)))
    staged=staged_files(root)
    if merge:
        head=git(root,"rev-parse","HEAD").decode().strip()
        merge_path=Path(git(root,"rev-parse","--git-path","MERGE_HEAD").decode().strip())
        if not merge_path.is_absolute(): merge_path=root/merge_path
        if not merge_path.is_file(): raise ValueError("--merge requires an in-progress two-parent git merge")
        parents=merge_path.read_text().splitlines()
        if len(parents)!=1: raise ValueError("octopus merges are not supported")
        other=parents[0]
        common=git(root,"merge-base","--all",head,other).decode().splitlines()
        if len(common)!=1: raise ValueError("ambiguous merge base; review manually")
        ancestor=common[0]
        base,bp=snapshot(root,ancestor)
        left,lp=snapshot(root,head)
        right,rp=snapshot(root,other)
        entries=merge_index(base,left,right)
        pack=merge_pack(bp,lp,rp)
        added=sorted(set(entries)-set(left))
        removed=sorted(set(left)-set(entries))
        print("Merge parents:",head,other,"base:",ancestor)
    else:
        if not LOCKS<=staged.keys(): raise ValueError("both lockfiles must be tracked")
        entries=read_index((root/"index.toml").read_bytes())
        pack=(root/"pack.toml").read_bytes()
        added,removed=[],[]
    index=render_index(entries,lambda p:indexed_bytes(root,p,staged))
    newpack=render_pack(pack,index)
    if read_index(index)!=entries: raise ValueError("rendered index changed intent")
    print(f"Indexed files: {len(entries)}; add to index: {added}; remove from index: {removed}")
    print("Index SHA256:",digest(index))
    return {"index.toml":index,"pack.toml":newpack}

def write_locks(root,outputs):
    # Prepare both files before either rename. Git remains the recovery source if interrupted.
    temps=[]
    try:
        for name,data in outputs.items():
            p=root/name
            if not p.is_file() or p.is_symlink() or p.resolve()!=p:
                raise ValueError("lock is not a regular file: "+name)
            with tempfile.NamedTemporaryFile(dir=root,prefix=".relock-",delete=False) as f:
                temps.append((Path(f.name),p))
                f.write(data); f.flush(); os.fsync(f.fileno())
            os.chmod(temps[-1][0],p.stat().st_mode & 0o777)
        for source,dest in temps: os.replace(source,dest)
    finally:
        for source,_ in temps: source.unlink(missing_ok=True)

def main():
    p=argparse.ArgumentParser(description=__doc__)
    mode=p.add_mutually_exclusive_group(required=True)
    mode.add_argument("--merge",action="store_true")
    mode.add_argument("--refresh",action="store_true")
    p.add_argument("--apply",action="store_true",help="write only the two generated lockfiles")
    args=p.parse_args()
    root=Path(git(Path.cwd(),"rev-parse","--show-toplevel").decode().strip()).resolve()
    outputs=prepare(root,args.merge)
    changed=[n for n,data in outputs.items() if not (root/n).is_file() or (root/n).read_bytes()!=data]
    print("Changed locks:",changed or "none")
    if args.apply:
        write_locks(root,outputs)
        print("Wrote locks only; review diff, stage both and run normal validators before committing.")
    else: print("DRY RUN: no file writes.")

if __name__=="__main__":
    try: main()
    except (ValueError,OSError,KeyError,TypeError,tomllib.TOMLDecodeError) as e:
        print("REFUSED:",e,file=sys.stderr); sys.exit(1)
