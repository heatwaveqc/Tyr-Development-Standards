#!/usr/bin/env python3
"""Explicit consumer policy, loaded only from an independently trusted checkout."""
import json
import re
from pathlib import Path

REF=re.compile(r"[A-Za-z0-9][A-Za-z0-9._/-]{0,149}")
SHA=re.compile(r"[0-9a-f]{40}")
FILE=re.compile(r"[A-Za-z0-9_.-]+\.ya?ml")
LOGIN=re.compile(r"[A-Za-z0-9][A-Za-z0-9-]{0,38}")
REPO=re.compile(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+")

def require(ok,label):
    if not ok: raise ValueError("invalid consumer policy: "+label)

def unique_strings(xs,pattern=None):
    return isinstance(xs,list) and bool(xs) and all(isinstance(x,str) and x and (pattern is None or pattern.fullmatch(x)) for x in xs) and len(set(xs))==len(xs)

def load(path):
    p=json.loads(Path(path).read_text(encoding="utf-8"))
    require(isinstance(p,dict) and set(p)=={"schema","repository","default_branch","targets","candidate_targets","packwiz_targets","dashboard_issue","ledger_issue","publishers","queue_workflow","candidate_workflow","receipt_policy","ordinary_policy"},"fields")
    require(type(p["schema"]) is int and p["schema"]==1,"schema")
    require(isinstance(p["repository"],str) and REPO.fullmatch(p["repository"]),"repository")
    require(isinstance(p["default_branch"],str) and REF.fullmatch(p["default_branch"]),"default branch")
    require(unique_strings(p["targets"],REF),"targets")
    require(unique_strings(p["candidate_targets"],REF) and set(p["candidate_targets"])<=set(p["targets"]),"candidate targets")
    require(isinstance(p["packwiz_targets"],list) and (not p["packwiz_targets"] or unique_strings(p["packwiz_targets"],REF)) and set(p["packwiz_targets"])<=set(p["candidate_targets"]),"packwiz targets")
    require(len({x.replace("/","-") for x in p["candidate_targets"]})==len(p["candidate_targets"]),"candidate artifact target collisions")
    require(all(type(p[k]) is int and p[k]>0 for k in ("dashboard_issue","ledger_issue")) and p["dashboard_issue"]!=p["ledger_issue"],"issue destinations")
    require(unique_strings(p["publishers"],LOGIN),"publisher identities")
    require(all(isinstance(p[k],str) and FILE.fullmatch(p[k]) for k in ("queue_workflow","candidate_workflow")) and p["queue_workflow"]!=p["candidate_workflow"],"workflow paths")
    q=p["receipt_policy"]
    require(isinstance(q,dict) and set(q)==set(p["candidate_targets"]),"receipt targets")
    for v in q.values():
        require(isinstance(v,dict) and set(v)=={"job","steps","fields"} and isinstance(v["job"],str) and v["job"] and unique_strings(v["steps"]) and unique_strings(v["fields"]) and {"identity","freshness"}<=set(v["fields"]),"receipt checks")
    q=p["ordinary_policy"]
    require(isinstance(q,dict) and set(q)<=set(p["candidate_targets"]),"ordinary policy targets")
    for v in q.values():
        require(isinstance(v,dict) and (set(v)=={"paths","workflows"} and unique_strings(v["paths"]) or set(v)=={"scope","workflows"} and v["scope"]=="production-v1") and isinstance(v["workflows"],dict) and v["workflows"],"ordinary scope")
        for name,w in v["workflows"].items():
            require(FILE.fullmatch(name) and isinstance(w,dict) and set(w)=={"blob","jobs","allowed_skipped"} and isinstance(w["blob"],str) and SHA.fullmatch(w["blob"]) and unique_strings(w["jobs"]) and isinstance(w["allowed_skipped"],list) and (not w["allowed_skipped"] or unique_strings(w["allowed_skipped"])) and not set(w["jobs"])&set(w["allowed_skipped"]),"ordinary workflow coverage")
    return p
