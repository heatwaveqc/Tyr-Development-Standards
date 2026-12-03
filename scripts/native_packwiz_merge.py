#!/usr/bin/env python3
"""Object-only native Packwiz merge. Never check out or execute member code."""
import hashlib
import os
from pathlib import Path
import re
import subprocess
import tempfile
import tomllib
import reconcile_packwiz_locks as locks

OID=re.compile(rb"[0-9a-f]{40}")
ROOT=Path.cwd()

def git(*args,input=None,env=None,check=True):
    p=subprocess.run(["git",*args],input=input,stdout=subprocess.PIPE,stderr=subprocess.PIPE,env=env,timeout=120)
    if check and p.returncode: raise ValueError("git "+args[0]+": "+p.stderr.decode(errors="replace")[:2000])
    return p

def merge_tree(left,right):
    p=git("merge-tree","--write-tree","--name-only","-z",left,right,check=False)
    fields=p.stdout.split(b"\0")
    if p.returncode not in (0,1) or not OID.fullmatch(fields[0]):
        raise ValueError("native merge-tree failed: "+p.stderr.decode(errors="replace")[:2000])
    tree=fields[0].decode()
    if p.returncode==0:
        return tree, []
    # Git -z format: tree, conflicted paths, empty separator, then
    # structured informational records: path count, paths, type, message.
    try: sep=fields.index(b"",1)
    except ValueError: raise ValueError("unrecognized native conflict format")
    names={x.decode("utf-8") for x in fields[1:sep]}
    if not names or names-locks.LOCKS:
        raise ValueError("non-lock conflict: "+", ".join(sorted(names)))
    i=sep+1; witnessed=set()
    while i<len(fields)-1:
        if not fields[i].isdigit(): raise ValueError("unrecognized conflict record")
        n=int(fields[i]); i+=1
        if n<=0 or i+n+2>len(fields)-1: raise ValueError("invalid conflict record")
        paths={x.decode("utf-8") for x in fields[i:i+n]};i+=n
        kind=fields[i];i+=2
        # Only ordinary same-file content conflicts may be relocked.
        # Reject rename/delete, file/directory, mode, and unknown conflicts.
        if kind==b"Auto-merging": continue
        if kind!=b"CONFLICT (contents)" or len(paths)!=1 or paths-locks.LOCKS:
            raise ValueError("unsupported conflict: "+kind.decode(errors="replace"))
        witnessed.update(paths)
    if witnessed!=names or fields[-1]!=b"": raise ValueError("incomplete conflict evidence")
    return tree,sorted(names)

def tree_entries(ref):
    rows={}
    for row in git("ls-tree","-r","-z",ref).stdout.split(b"\0"):
        if not row: continue
        header,path=row.split(b"\t",1)
        mode,kind,oid=header.split()
        name=path.decode("utf-8")
        rows[name]=(mode,kind,oid)
    return rows

def regular(rows,path):
    row=rows.get(path)
    if not row or row[0] not in (b"100644",b"100755") or row[1]!=b"blob" or not OID.fullmatch(row[2]):
        raise ValueError("indexed path is missing or not regular: "+path)
    return row[2]

def blobs(rows,paths,cache):
    # Read only immutable object bytes. Never honor .gitattributes filters.
    ids={regular(rows,p) for p in paths}
    missing=sorted(ids-cache.keys())
    # Bounded batches avoid huge command lines; retain digests rather than bytes.
    for start in range(0,len(missing),64):
        batch=missing[start:start+64]
        raw=git("cat-file","--batch",input=b"\n".join(batch)+b"\n").stdout
        pos=0
        for expected in batch:
            end=raw.index(b"\n",pos)
            oid,kind,size=raw[pos:end].split()
            n=int(size);pos=end+1
            if oid!=expected or kind!=b"blob" or n<0 or pos+n>=len(raw) or raw[pos+n]!=10:
                raise ValueError("unexpected cat-file response")
            cache[oid]=hashlib.sha256(raw[pos:pos+n]).hexdigest()
            pos+=n+1
        if pos!=len(raw): raise ValueError("trailing cat-file response")
    return {p:cache[regular(rows,p)] for p in paths}

def snapshot(ref,cache):
    rows=tree_entries(ref)
    index=git("cat-file","blob",regular(rows,"index.toml").decode()).stdout
    pack=git("cat-file","blob",regular(rows,"pack.toml").decode()).stdout
    entries=locks.read_index(index)
    if locks.read_pack(pack)["index"]["hash"]!=locks.digest(index):
        raise ValueError("invalid parent pack/index chain: "+ref)
    expected={r["file"]:r["hash"] for r in tomllib.loads(index.decode())["files"]}
    actual=blobs(rows,entries,cache)
    if actual!=expected:
        bad=sorted(p for p in actual if actual[p]!=expected[p])
        raise ValueError("invalid parent indexed bytes: "+ref+" "+", ".join(bad[:10]))
    return entries,pack

def relock(left,right):
    common=git("merge-base","--all",left,right).stdout.splitlines()
    if len(common)!=1 or not OID.fullmatch(common[0]): raise ValueError("ambiguous merge base")
    ancestor=common[0].decode()
    tree,conflicts=merge_tree(left,right)
    cache={}
    a,ap=snapshot(ancestor,cache)
    l,lp=snapshot(left,cache)
    r,rp=snapshot(right,cache)
    entries=locks.merge_index(a,l,r)
    pack=locks.merge_pack(ap,lp,rp)
    result, report = render_locks(tree, entries, pack, cache)
    return result, {**report, "merge_base":ancestor,"lock_conflicts":conflicts,
                    "added_vs_left":sorted(set(entries)-set(l)),
                    "removed_vs_left":sorted(set(l)-set(entries))}


def refresh(ref):
    """Repair digests on an explicitly reviewed tree, never change intent."""
    rows=tree_entries(ref)
    index=git("cat-file","blob",regular(rows,"index.toml").decode()).stdout
    pack=git("cat-file","blob",regular(rows,"pack.toml").decode()).stdout
    entries=locks.read_index(index)
    locks.read_pack(pack)
    return render_locks(ref,entries,pack,{})


def render_locks(tree,entries,pack,cache):
    rows=tree_entries(tree)
    hashes=blobs(rows,entries,cache)
    # Reuse canonical index formatting without loading every blob twice.
    lines=['hash-format = "sha256"','']
    import json
    for path,meta in sorted(entries.items()):
        lines+=["[[files]]","file = "+json.dumps(locks.valid_path(path),ensure_ascii=False),'hash = "'+hashes[path]+'"']
        lines += [k+" = "+str(meta[k]).lower() for k in sorted(meta)]
        lines.append("")
    index=("\n".join(lines)+"\n").encode()
    if locks.read_index(index)!=entries: raise ValueError("index intent changed")
    newpack=locks.render_pack(pack,index)
    # Private temporary index; original working tree/index/ref untouched.
    with tempfile.TemporaryDirectory(prefix="tmm-packwiz-") as tmp:
        env=dict(os.environ,GIT_INDEX_FILE=str(Path(tmp)/"index"))
        git("read-tree",tree,env=env)
        for name,data in (("index.toml",index),("pack.toml",newpack)):
            regular(rows,name)
            oid=git("hash-object","-w","--stdin",input=data).stdout.strip().decode()
            git("update-index","--cacheinfo",rows[name][0].decode(),oid,name,env=env)
        result=git("write-tree",env=env).stdout.strip().decode()
    changed=git("diff","--name-only","-z",tree,result).stdout.decode().split("\0")
    if set(changed)-{""}-locks.LOCKS: raise ValueError("relock modified non-lock paths")
    verified,_=snapshot(result,cache)
    if verified!=entries: raise ValueError("final tree verification failed")
    return result,{"index_sha256":locks.digest(index),"indexed_files":len(entries),
                   "changed_locks":sorted(set(changed)-{""})}
