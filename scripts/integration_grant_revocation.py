#!/usr/bin/env python3
"""Exact authenticated grant deletion, separate from merge/Shadow authority."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import time
from datetime import datetime, timedelta, timezone
from urllib.error import HTTPError
from urllib.request import Request, HTTPRedirectHandler, build_opener

import integration_control_grant as grants
import integration_native_result as native
import integration_queue as queue

REPO="heatwaveqc/Tyr-Development-Standards"
ROOT="https://api.github.com/repos/"+REPO
ISSUE=48
ISSUE_ID=6771650296
CALLER="grant-revocation.yml"
MARKER="tyr-integration-revoke:v1 "
ATTEMPT="tyr-integration-revoke-attempt:v1 "
LEASE=timedelta(hours=2)
BOT_ID=41898282
BOT_APP_IDS=(None,15368)
HASH=re.compile(r"[0-9a-f]{64}")
SHA=re.compile(r"[0-9a-f]{40}")
REQUEST_FIELDS={"intent","repository","issue_number","issue_id","grant_id","grant_digest","expires"}
ATTEMPT_FIELDS={"request_id","request_digest","grant_id","grant_digest","requester_id","repository","issue_id"}

def require(ok,reason):
    if not ok:
        raise ValueError(reason)

def ident(n):
    return type(n) is int and 0<n<2**63

def digest(body):
    require(isinstance(body,str),"body missing")
    return hashlib.sha256(body.encode("utf-8")).hexdigest()

def hash_value(value):
    return isinstance(value,str) and HASH.fullmatch(value) is not None

def utc():
    return datetime.now(timezone.utc)

def parse(body,marker,fields,limit):
    require(isinstance(body,str) and len(body)<=limit and body.startswith(marker),"not a bounded command")
    data=json.loads(body[len(marker):],object_pairs_hook=grants.unique,
                    parse_constant=lambda _:require(False,"invalid JSON constant"))
    require(isinstance(data,dict) and set(data)==fields,"invalid command fields")
    return data

def config(raw,*,profile=None):
    repo=profile.repository if profile else REPO
    target=profile.target if profile else "main"
    require(raw.get("repository")==repo and raw.get("target")==target,"invalid repository config")
    c=grants.validate_config(raw["authorization"])
    ids=raw["integrator_ids"]
    require(c["mode"]=="issue-comment" and (profile is not None or (c["issue_number"]==ISSUE and c["issue_id"]==ISSUE_ID))
            and isinstance(ids,list) and 0<len(ids)<=50 and all(ident(i) for i in ids)
            and len(set(ids))==len(ids),"invalid revocation authority")
    if profile:
        require(raw.get("allow_clean_advance") is False and BOT_ID not in ids
                and raw["ledger"]["issue_number"]==c["issue_number"]
                and raw["ledger"]["issue_id"]==c["issue_id"]!=ISSUE_ID,"consumer revocation authority mismatch")
    return c,ids

def location(row,*,root=ROOT,issue_number=ISSUE):
    cid=row.get("id")
    require(ident(cid) and row.get("issue_url")==root+"/issues/"+str(issue_number)
            and row.get("url")==root+"/issues/comments/"+str(cid),"comment source mismatch")
    require(row.get("created_at")==row.get("updated_at"),"edited comment")
    return grants.stamp(row.get("created_at"))

def app_id(row):
    require("performed_via_github_app" in row,"transport missing")
    app=row["performed_via_github_app"]
    require(app is None or isinstance(app,dict) and ident(app.get("id")),"invalid transport")
    return None if app is None else app["id"]

def native_bot_record(row, *, root=ROOT, issue_number=ISSUE):
    """Only the exact hosted bot's unedited local transaction records."""
    if not isinstance(row,dict):
        return False
    user=row.get("user")
    app=row.get("performed_via_github_app")
    body=row.get("body")
    if not (isinstance(user,dict) and type(user.get("id")) is int and user["id"]==BOT_ID
            and user.get("login")=="github-actions[bot]" and user.get("type")=="Bot"
            and isinstance(app,dict) and type(app.get("id")) is int and app["id"]==15368
            and row.get("author_association") in ("NONE","CONTRIBUTOR")
            and isinstance(body,str) and body.startswith(("tyr-native-integration:v1 ",ATTEMPT))):
        return False
    try:
        cid=row.get("id")
        require(ident(cid) and row.get("issue_url")==root+"/issues/"+str(issue_number)
                and row.get("url")==root+"/issues/comments/"+str(cid)
                and row.get("created_at")==row.get("updated_at"),"comment source or edit mismatch")
        grants.stamp(row.get("created_at"))
    except (ValueError,KeyError,TypeError,AttributeError):
        return False
    return True

def comment_evidence(row, *, root=ROOT, issue_number=ISSUE):
    """Compare stable native identity and exact command bytes, not API decoration.

    Preserve missing vs null vs malformed transport, typed IDs, and all
    security-critical fields. Validation of request/target/checkpoint authority
    remains separate. For ordinary comments preserve the same evidence and
    inventory membership without imposing grant-specific author requirements.
    """
    require(isinstance(row,dict),"invalid comment evidence")
    evidence={k:row[k] for k in ("id","issue_url","url","body","created_at",
                                "updated_at","author_association") if k in row}
    for key,fields in (("user",("id","type","login")),
                       ("performed_via_github_app",("id",))):
        if key in row:
            value=row[key]
            evidence[key]=({k:value[k] for k in fields if k in value}
                           if isinstance(value,dict) else value)
    # GitHub recalculates association after this bot makes a contribution.
    # All other evidence stays exact; unrelated comments remain strict.
    if native_bot_record(row,root=root,issue_number=issue_number):
        evidence["author_association"]="NONE"
    # Canonical JSON distinguishes literal booleans from numeric IDs. Keep
    # the full raw body (not normalized JSON) in this in-memory comparison.
    return grants.canonical(evidence)

def same_comment(left,right,*,root=ROOT,issue_number=ISSUE):
    return comment_evidence(left,root=root,issue_number=issue_number)==comment_evidence(right,root=root,issue_number=issue_number)

def same_inventory(left,right,**scope):
    return set(left)==set(right) and all(same_comment(left[k],right[k],**scope) for k in left)

FAILURES=(ValueError,TypeError,KeyError,AttributeError,OSError,RuntimeError)

class StageStop(ValueError):
    """Only fixed local stage codes; never carry response bodies."""
    def __init__(self,stage):
        super().__init__("revocation observation held")
        self.stage=stage

def observe(stage,fn):
    try:
        return fn()
    except FAILURES:
        raise StageStop(stage) from None

def request(row,cfg,ids,now,*,profile=None):
    repo=profile.repository if profile else REPO
    issue=cfg["issue_number"] if profile else ISSUE
    issue_id=cfg["issue_id"] if profile else ISSUE_ID
    scope={"root":profile.root,"issue_number":issue} if profile else {}
    issued=location(row,**scope)
    user=row.get("user") or {}
    require(ident(user.get("id")) and user["id"] in ids and user.get("type")=="User"
            and row.get("author_association") in grants.ASSOCIATIONS
            and app_id(row) in cfg["allowed_app_ids"],"unauthorized requester")
    data=parse(row.get("body"),MARKER,REQUEST_FIELDS,2000)
    require(data["intent"]=="revoke" and data["repository"]==repo
            and type(data["issue_number"]) is int and data["issue_number"]==issue
            and type(data["issue_id"]) is int and data["issue_id"]==issue_id
            and ident(data["grant_id"]) and data["grant_id"]<row["id"]
            and hash_value(data["grant_digest"]),"invalid revocation target")
    expiry=grants.stamp(data["expires"])
    require(issued<=now<expiry<=issued+LEASE,"expired or invalid revocation request")
    return {"request_id":row["id"],"request_digest":digest(row["body"]),
            "grant_id":data["grant_id"],"grant_digest":data["grant_digest"],
            "requester_id":user["id"],"repository":repo,"issue_id":issue_id}

def target(row,attempt,cfg,ids,now,*,profile=None):
    repo=profile.repository if profile else REPO
    branch=profile.target if profile else "main"
    root=profile.root if profile else ROOT
    require(row.get("id")==attempt["grant_id"] and digest(row.get("body"))==attempt["grant_digest"],
            "target grant digest mismatch")
    data=parse(row["body"],grants.MARKER,{"intent","binding","expires","review"},grants.MAX_COMMAND)
    binding=data["binding"]
    require(isinstance(binding,dict),"grant binding missing")
    native.check_snapshot({k:v for k,v in binding.items() if k!="advance"},repo,branch)
    if "advance" in binding:
        require(not profile,"consumer advancement not authorized")
        a=binding["advance"]
        require(isinstance(a,dict) and set(a)=={"mode","branch","delta","max_advances"}
                and a["mode"]=="one-clean-target-advance" and type(a["max_advances"]) is int
                and a["max_advances"]==1 and isinstance(a["branch"],str)
                and re.fullmatch(r"(?:feature|fix)/[A-Za-z0-9][A-Za-z0-9._/-]{0,149}",a["branch"])
                and hash_value(a["delta"]),"invalid advancement grant")
    # Existing native control verifier authenticates original grant's scope,
    # author, transport, unedited body, review, and unexpired lease.
    return grants.comment_grant(row,binding,cfg,ids,now,root)

def checkpoint_data(row,*,profile=None,cfg=None):
    repo=profile.repository if profile else REPO
    issue_id=cfg["issue_id"] if profile else ISSUE_ID
    scope={"root":profile.root,"issue_number":cfg["issue_number"]} if profile else {}
    user=row.get("user") or {}
    if user.get("id")!=BOT_ID:
        return None
    if not isinstance(row.get("body"),str) or not row["body"].startswith(ATTEMPT):
        return None
    location(row,**scope)
    require((not profile or native_bot_record(row,**scope)) and user.get("login")=="github-actions[bot]" and user.get("type")=="Bot"
            and app_id(row) in BOT_APP_IDS,"untrusted revocation checkpoint")
    value=parse(row["body"],ATTEMPT,ATTEMPT_FIELDS,2000)
    require(value["repository"]==repo and type(value["issue_id"]) is int and value["issue_id"]==issue_id
            and all(ident(value[k]) for k in ("request_id","grant_id","requester_id"))
            and value["grant_id"]<value["request_id"]<row["id"]
            and all(hash_value(value[k]) for k in ("request_digest","grant_digest")),
            "invalid revocation checkpoint")
    return value

def inventory(api,cfg,*,profile=None):
    root=profile.root if profile else ROOT
    issue=cfg["issue_number"] if profile else ISSUE
    require(api.root==root,"repository mismatch")
    count=observe("inventory-identity-before",lambda:grants.issue_identity(api,cfg,root))
    rows=observe("inventory-pagination",lambda:list(api.pages("/issues/"+str(issue)+"/comments")))
    if not (len(rows)<=grants.MAX_COMMENTS
            and all(isinstance(c,dict) and ident(c.get("id")) for c in rows)
            and len({c["id"] for c in rows})==len(rows)):
        raise StageStop("inventory-invalid-membership")
    if len(rows)!=count:
        raise StageStop("inventory-count-mismatch")
    after=observe("inventory-identity-after",lambda:grants.issue_identity(api,cfg,root))
    if after!=count:
        raise StageStop("inventory-count-changed")
    return {c["id"]:c for c in rows}

def direct(api,cid):
    require(ident(cid),"invalid comment ID")
    return api.get("/issues/comments/"+str(cid))

ABSENCE_DELAYS=(0,2,4)

def require_direct_absence(api,cid,stage):
    try:
        direct(api,cid)
    except HTTPError as exc:
        if exc.code==404:
            return
        # Numeric native status only, never echo response details.
        code=exc.code
        raise StageStop(stage+"-http-"+str(code) if type(code) is int and 100<=code<=599
                        else stage+"-unavailable") from None
    except FAILURES:
        raise StageStop(stage+"-unavailable") from None
    raise StageStop(stage+"-visible")

def absence_once(api,cfg,cid,receipt,*,profile=None):
    scope={"profile":profile} if profile else {}
    comparison={"root":profile.root,"issue_number":cfg["issue_number"]} if profile else {}
    # Direct and complete list views can converge at different times.
    # Require two complete, count-bracketed matching inventories between
    # independent direct 404s. A 404 by itself is never evidence of success.
    require_direct_absence(api,cid,"absence-direct")
    first=inventory(api,cfg,**scope)
    if cid in first:
        raise StageStop("absence-target-listed")
    second=inventory(api,cfg,**scope)
    if cid in second:
        raise StageStop("absence-target-listed")
    if not same_inventory(first,second,**comparison):
        raise StageStop("absence-inventory-changed")
    if receipt is not None:
        key=receipt["id"]
        if key not in second or not same_comment(second[key],receipt,**comparison):
            raise StageStop("absence-checkpoint-missing-or-changed")
    require_direct_absence(api,cid,"absence-final-direct")

def reconcile_absence(api,cfg,cid,attempt,*,success,hold,receipt=None,pause=time.sleep,profile=None):
    # Retry only GETs, within a small fixed budget. No writer is reachable
    # from this function, including when the DELETE outcome was ambiguous.
    stage="absence-observation-unavailable"
    for number,delay in enumerate(ABSENCE_DELAYS,1):
        if delay:
            pause(delay)
        try:
            absence_once(api,cfg,cid,receipt,**({"profile":profile} if profile else {}))
            return dict(result(success,attempt),readback_attempts=number)
        except StageStop as exc:
            stage=exc.stage
        except FAILURES:
            stage="absence-observation-unavailable"
    return dict(result(hold,attempt),stage=stage,readback_attempts=len(ABSENCE_DELAYS))

def result(state,attempt=None):
    out={"state":state}
    if attempt is not None:
        out.update(attempt)
    return out

def run_once(api,writer,raw,trust,*,clock=utc,request_id=None,pause=time.sleep,profile=None):
    scope={"profile":profile} if profile else {}
    cfg,ids=observe("control-config",lambda:config(raw,**scope))
    comparison={"root":profile.root,"issue_number":cfg["issue_number"]} if profile else {}
    checkpoint_scope=dict(scope,cfg=cfg) if profile else {}
    observe("initial-trust",trust)
    rows=observe("initial-inventory",lambda:inventory(api,cfg,**scope))
    attempts={}
    def read_attempts():
        for row in rows.values():
            a=checkpoint_data(row,**checkpoint_scope)
            if a is not None:
                require(a["grant_id"] not in attempts,"duplicate revocation checkpoint")
                attempts[a["grant_id"]]=row
    observe("attempt-inventory",read_attempts)
    last={"state":"idle"}
    for rid,row in sorted(rows.items()):
        if request_id is not None and rid!=request_id:
            continue
        if not isinstance(row.get("body"),str) or not row["body"].startswith(MARKER):
            continue
        try:
            a=request(row,cfg,ids,clock(),**scope)
        except (ValueError,TypeError,KeyError,AttributeError):
            last={"state":"invalid-or-expired-request","request_id":rid}
            continue
        cid=a["grant_id"]
        if cid not in rows:
            last=reconcile_absence(api,cfg,cid,a,success="absent-confirmed",
                                   hold="hold-absence-unknown",receipt=attempts.get(cid),pause=pause,**scope)
            continue
        if cid in attempts:
            # Even a fresh request cannot blindly retry a prior ambiguous
            # deletion. Integrator must reconcile native state manually.
            last=result("hold-prior-attempt",a)
            continue
        grant=rows[cid]
        try:
            target(grant,a,cfg,ids,clock(),**scope)
        except (ValueError,TypeError,KeyError,AttributeError):
            last=result("hold-invalid-target",a)
            continue
        # Before durable attempt, verify both exact native comments, complete
        # inventory and current trusted main. No mutation on mismatch.
        stage="pre-attempt-trust"
        try:
            trust()
            stage="pre-attempt-inventory"
            require(same_inventory(inventory(api,cfg,**scope),rows,**comparison),"inventory changed")
            stage="pre-attempt-request"
            live_req=direct(api,rid)
            require(same_comment(live_req,row,**comparison) and request(live_req,cfg,ids,clock(),**scope)==a,
                    "request changed")
            stage="pre-attempt-target"
            live_grant=direct(api,cid)
            require(same_comment(live_grant,grant,**comparison),"target changed")
            target(live_grant,a,cfg,ids,clock(),**scope)
        except FAILURES:
            return dict(result("hold-pre-attempt",a),stage=stage)
        # A lost/invalid checkpoint response never permits DELETE in this run.
        # A persisted checkpoint blocks subsequent attempts on the same grant.
        stage="checkpoint-create"
        try:
            receipt=writer.checkpoint(a)
            stage="checkpoint-identity"
            require(checkpoint_data(receipt,**checkpoint_scope)==a,"checkpoint identity mismatch")
            stage="checkpoint-readback"
            live_receipt=direct(api,receipt["id"])
            require(same_comment(live_receipt,receipt,**comparison) and checkpoint_data(live_receipt,**checkpoint_scope)==a,
                    "checkpoint readback mismatch")
            stage="checkpoint-inventory"
            current=inventory(api,cfg,**scope)
            require(receipt["id"] not in rows and set(current)==set(rows)|{receipt["id"]}
                    and same_comment(current[receipt["id"]],receipt,**comparison)
                    and all(same_comment(current[k],v,**comparison) for k,v in rows.items()),
                    "checkpoint inventory changed")
            stage="pre-delete-trust"
            trust()
            stage="pre-delete-request"
            live_req=direct(api,rid)
            require(same_comment(live_req,row,**comparison) and request(live_req,cfg,ids,clock(),**scope)==a,
                    "request changed after checkpoint")
            stage="pre-delete-target"
            live_grant=direct(api,cid)
            require(same_comment(live_grant,grant,**comparison),"target changed after checkpoint")
            target(live_grant,a,cfg,ids,clock(),**scope)
        except FAILURES:
            return dict(result("hold-checkpoint-or-input-uncertain",a),stage=stage)
        # Native API has no conditional-body DELETE guarantee. The exact
        # native target ID and immediate recheck are the bounded guard.
        try:
            writer.delete_grant(cid)
        except (ValueError,OSError,RuntimeError):
            return reconcile_absence(api,cfg,cid,a,success="absent-confirmed-after-uncertain-delete",
                                     hold="hold-delete-uncertain",receipt=receipt,pause=pause,**scope)
        return reconcile_absence(api,cfg,cid,a,success="revoked",
                                 hold="hold-delete-readback",receipt=receipt,pause=pause,**scope)
    return last

class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs):
        return None

class API(queue.API):
    def __init__(self,token,*,profile=None,issue_number=ISSUE):
        require(ident(issue_number),"invalid local issue")
        super().__init__(profile.repository if profile else REPO,token)
        self.issue_path="/issues/"+str(issue_number)
        self.default_ref="/git/ref/heads/"+(profile.default_branch if profile else "main")
        self.opener=build_opener(NoRedirect())
    def exchange(self,path,method="GET",payload=None,want=200):
        # Only these exact repository-local native routes exist.
        require((method=="GET" and (path in (self.issue_path,self.default_ref)
                    or re.fullmatch(r"/issues/comments/[1-9][0-9]*",path)
                    or re.fullmatch(re.escape(self.issue_path)+r"/comments\?per_page=100&page=[1-9][0-9]*",path)))
                or (method=="POST" and path==self.issue_path+"/comments")
                or (method=="DELETE" and re.fullmatch(r"/issues/comments/[1-9][0-9]*",path)),
                "unapproved native route")
        data=None if payload is None else json.dumps(payload).encode("utf-8")
        headers=dict(self.headers,**{"Content-Type":"application/json"})
        with self.opener.open(Request(self.root+path,data=data,headers=headers,method=method),timeout=30) as resp:
            require(resp.status==want,"unexpected native status")
            raw=resp.read(4*1024*1024+1)
            require(len(raw)<=4*1024*1024,"native response exceeds bound")
            return json.loads(raw) if raw else None
    def get(self,path):
        return self.exchange(path)
    def checkpoint(self,a):
        require(set(a)==ATTEMPT_FIELDS,"invalid checkpoint")
        return self.exchange(self.issue_path+"/comments","POST",
                             {"body":ATTEMPT+grants.canonical(a)},201)
    def delete_grant(self,cid):
        require(ident(cid),"invalid grant ID")
        return self.exchange("/issues/comments/"+str(cid),"DELETE",want=204)

def trusted(api,env):
    sha=env.get("GITHUB_SHA")
    require(env.get("GITHUB_REPOSITORY")==REPO and env.get("GITHUB_REF")=="refs/heads/main"
            and env.get("GITHUB_WORKFLOW_REF")==REPO+"/.github/workflows/"+CALLER+"@refs/heads/main"
            and env.get("GITHUB_EVENT_NAME") in ("issue_comment","schedule","workflow_dispatch")
            and isinstance(sha,str) and SHA.fullmatch(sha)
            and api.get("/git/ref/heads/main")["object"]["sha"]==sha,"untrusted default branch caller")

def rev(root):
    return subprocess.check_output(["git","-C",str(root),"rev-parse","HEAD"],text=True,timeout=15).strip()

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--local",required=True,type=Path)
    p.add_argument("--tooling-sha",required=True)
    args=p.parse_args()
    local=args.local.resolve()
    tooling=Path(__file__).resolve().parents[1]
    require(SHA.fullmatch(args.tooling_sha) and rev(tooling)==args.tooling_sha
            and rev(local)==os.environ["GITHUB_SHA"],"untrusted checkout")
    path=".github/native-clean.json"
    raw=(local/path).read_bytes()
    require(raw==subprocess.check_output(["git","-C",str(local),"show",os.environ["GITHUB_SHA"]+":"+path],
                                        timeout=15),"uncommitted control config")
    api=API(os.environ["GITHUB_TOKEN"])
    event=json.loads(Path(os.environ["GITHUB_EVENT_PATH"]).read_text())
    rid=None
    if os.environ["GITHUB_EVENT_NAME"]=="issue_comment":
        require(event.get("action")=="created" and event.get("issue",{}).get("number")==ISSUE
                and event["issue"].get("id")==ISSUE_ID and "pull_request" not in event["issue"]
                and event.get("repository",{}).get("full_name")==REPO,
                "wrong comment event")
        rid=event.get("comment",{}).get("id")
        require(ident(rid),"invalid event comment ID")
    # Payload selects a request only; actual authority is read from native API.
    out=run_once(api,api,json.loads(raw),lambda:trusted(api,os.environ),request_id=rid)
    line="Tyr grant revocation: "+grants.canonical(out)
    print(line)
    with open(os.environ["GITHUB_STEP_SUMMARY"],"a",encoding="utf-8") as f:
        f.write(line+"\n")
    return 1 if out["state"].startswith("hold") else 0

if __name__=="__main__":
    try:
        raise SystemExit(main())
    except StageStop as exc:
        # Stage codes are supplied only by the fixed observation call sites.
        print("Tyr grant revocation: HOLD stage="+exc.stage)
        raise SystemExit(1)
    except (ValueError,KeyError,TypeError,AttributeError,OSError,RuntimeError,subprocess.SubprocessError):
        # Never echo raw comment content, credentials or HTTP response bodies.
        print("Tyr grant revocation: HOLD stage=caller-setup-or-output")
        raise SystemExit(1)
