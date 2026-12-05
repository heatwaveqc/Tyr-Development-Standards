#!/usr/bin/env python3
"""Trusted default-branch entrypoint for repository-local integration.

Reuse the accepted native transaction and revocation implementations. The
reusable workflow checks out only the caller's committed configuration and
immutable Standards tooling, never candidate executable code.
"""
import argparse
import json
import os
from pathlib import Path
import subprocess
import sys

import authorized_integration_executor as existing
import integration_control_grant as grants
import integration_grant_revocation as revocation
import integration_native_clean as clean
import integration_native_profile as profiles
import integration_ordinary_receipt as ordinary
import integration_policy
import integration_production as production
import integration_target as targets
import integration_queue as queue
import repository_settings_mirror as mirror
from integration_shadow_report import read_native_log

DAILY="17 7 * * *"
REVOCATION="5,35 * * * *"
OPERATIONS=("observe","execute","revoke")
INPUTS=(".github/native-clean.json",".github/integration-policy.json",
        ".github/integration-qa.json","docs/repository-settings.md",
        ".github/workflows/native-clean.yml")

def require(ok,reason):
    if not ok:
        raise ValueError(reason)

def revision(path):
    return subprocess.check_output(["git","-C",str(path),"rev-parse","HEAD"],
                                   text=True,timeout=15).strip()

def local_inputs(local,tooling,pin,env):
    """Read verified committed inputs, not caller-supplied paths or PR content."""
    inputs=targets.paths(env.get("TYR_PROFILE_KEY", ""),env["GITHUB_REPOSITORY"])
    current=ordinary.sha(env["GITHUB_SHA"])
    ordinary.sha(pin)
    require(revision(local)==current and revision(tooling)==pin,
            "untrusted checkout")
    existing.verify_trusted_input(local/inputs[0],current)
    preliminary=mirror.decode((local/inputs[0]).read_text(encoding="utf-8"))
    names=tuple(n for n in inputs if not (production.enabled(preliminary) and n==inputs[2]))
    for name in names:
        p=local/name
        require(p.resolve().is_relative_to(local.resolve()),"untrusted local path")
        existing.verify_trusted_input(p,current)
    raw=mirror.decode((local/inputs[0]).read_text(encoding="utf-8"))
    require(raw["tooling_sha"]==pin and raw["caller"]==Path(inputs[4]).name,
            "tooling/caller pin mismatch")
    policy=integration_policy.load(local/inputs[1])
    if env.get("TYR_PROFILE_KEY"):
        require(raw["target"]==targets.KEYS[env["TYR_PROFILE_KEY"]] and raw.get("production_policy",{}).get("kind")=="pack","target profile mismatch")
    profile=profiles.load(raw,policy,env)
    text=(local/inputs[3]).read_text(encoding="utf-8")
    cfg=clean.config_from_mirror(raw,policy,text,profile=profile)
    qa={} if production.enabled(cfg) else mirror.decode((local/inputs[2]).read_text(encoding="utf-8"))
    require(isinstance(qa,dict),"invalid QA map")
    return raw,policy,profile,cfg,qa,text

def operation_enabled(operation,cfg,env,text,profile):
    require(operation in OPERATIONS,"unknown operation")
    if operation=="execute":
        # Config, literal job opt-in, and independently mirrored live variable
        # must agree. Revocation remains possible even when native is disabled.
        require(env.get("TYR_NATIVE_INTEGRATION_ENABLED")=="true" and cfg["mode"]=="native",
                "native local opt-in disabled")
        receipt=mirror.lookup(text,profile.repository,
                             "actions.variable.TYR_NATIVE_INTEGRATION_ENABLED",observed="true")
        require(receipt["value"]=="true","native variable not reviewed")
        clean.native_opt_in(cfg,env,profile=profile)
    else:
        require(env.get("TYR_NATIVE_INTEGRATION_ENABLED")!="true","write opt-in in nonexecute job")

def revoke_event(api,cfg,profile,env,event,clock):
    """Select exactly one authenticated, unedited revoke command on comment wakeup."""
    kind=env["GITHUB_EVENT_NAME"]
    if kind!="issue_comment":
        require(kind in ("schedule","workflow_dispatch"),"wrong revoke trigger")
        return None
    require(env.get("GITHUB_RUN_ATTEMPT")=="1","revoke comment replay")
    issue=event.get("issue",{})
    comment=event.get("comment",{})
    control=cfg["authorization"]
    require(event.get("action")=="created" and issue.get("number")==control["issue_number"]
            and issue.get("id")==control["issue_id"] and "pull_request" not in issue
            and profiles.ident(comment.get("id")),"wrong revoke event")
    cid=comment["id"]
    grants.issue_identity(api,control,profile.root)
    live=api.get("/issues/comments/"+str(cid))
    authority=revocation.request(live,control,cfg["integrator_ids"],clock(),profile=profile)
    require(authority["request_id"]==cid and comment.get("body")==live["body"]
            and comment.get("created_at")==live["created_at"]
            and comment.get("updated_at")==live["updated_at"]
            and event.get("sender",{}).get("id")==authority["requester_id"]
            and comment.get("user",{}).get("id")==authority["requester_id"],
            "revoke event authority mismatch")
    require(revocation.same_comment(api.get("/issues/comments/"+str(cid)),live,
                                    root=profile.root,issue_number=control["issue_number"]),
            "revoke request changed")
    return cid

def trust(api,cfg,profile,env,event,operation,*,clock=clean.utc):
    """Recheck native caller, current default branch and operation-specific wakeup."""
    profile.verify_api(api)
    require(isinstance(event,dict),"invalid event")
    kind=env["GITHUB_EVENT_NAME"]
    if kind=="issue_comment" and operation=="revoke":
        require(profile.repository_matches(event.get("repository")) and
                event["repository"].get("default_branch")==profile.default_branch
                and event.get("sender",{}).get("login")==env.get("GITHUB_ACTOR"),
                "wrong revoke caller")
        # The shared profile was loaded against env; explicitly recheck
        # default branch here as the revoke marker is not a refresh marker.
        require(api.get("/git/ref/heads/"+profile.default_branch)["object"]["sha"]==env["GITHUB_SHA"],
                "default branch moved")
        cid=revoke_event(api,cfg,profile,env,event,clock)
        require(api.get("/git/ref/heads/"+profile.default_branch)["object"]["sha"]==env["GITHUB_SHA"],
                "default branch moved")
        return cid
    if kind=="workflow_dispatch":
        require(event.get("inputs",{}).get("operation")==operation,"wrong manual operation")
    if kind=="workflow_run":
        require(operation in ("execute","observe"),"wrong CI completion operation")
    if kind=="schedule":
        require(operation in ("execute","revoke","observe"),"wrong schedule operation")
    if kind=="issue_comment":
        require(profile.repository_matches(event.get("repository")),"wrong comment repository")
    return clean.trusted(api,cfg,env,event,clock=clock,observe_only=operation!="execute",
                         profile=profile,schedule=REVOCATION if operation=="revoke" else DAILY)

def run(api,raw,policy,profile,cfg,qa,env,event,operation,*,read_log,revoker=None,writer_factory=None):
    """Perform one bounded local operation. Read-only cannot construct a writer."""
    def trusted():
        return trust(api,cfg,profile,env,event,operation)
    cid=trusted()
    if operation=="revoke":
        require(revoker is not None and writer_factory is None,"invalid revoke capability")
        return revocation.run_once(revoker,revoker,raw,trusted,request_id=cid,profile=profile)
    require(revoker is None,"revocation capability outside revoke")
    clean.baseline(api,cfg,profile=profile)
    clean.records(api,cfg,profile=profile)
    grants.issue_identity(api,cfg["authorization"],profile.root)
    writer=None
    if operation=="execute":
        require(writer_factory is not None,"missing merge capability")
        writer=writer_factory()
    else:
        require(operation=="observe" and writer_factory is None,"invalid observe capability")
    return clean.run_once(api,policy,cfg,read_log,qa=qa,
                          run_id=clean.context_id(env,"GITHUB_RUN_ID"),
                          run_attempt=clean.context_id(env,"GITHUB_RUN_ATTEMPT"),
                          writer=writer,trust=trusted,observe_only=operation=="observe",profile=profile)

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--local",type=Path,required=True)
    p.add_argument("--tooling-sha",required=True)
    p.add_argument("--operation",choices=OPERATIONS,required=True)
    args=p.parse_args()
    env=os.environ
    operation=args.operation
    try:
        raw,policy,profile,cfg,qa,text=local_inputs(args.local.resolve(),Path(__file__).resolve().parents[1],
                                                    args.tooling_sha,env)
        operation_enabled(operation,cfg,env,text,profile)
        api=queue.API(profile.repository,env["GITHUB_TOKEN"])
        event=mirror.decode(Path(env["GITHUB_EVENT_PATH"]).read_text(encoding="utf-8"))
        # Only the appropriate job has a writer, after trusted startup.
        revoker=revocation.API(env["GITHUB_TOKEN"],profile=profile,issue_number=cfg["ledger"]["issue_number"]) if operation=="revoke" else None
        factory=(lambda:clean.NativeWriter(api,profile=profile,issue_number=cfg["ledger"]["issue_number"])) if operation=="execute" else None
        out=run(api,raw,policy,profile,cfg,qa,env,event,operation,
                read_log=lambda jid:read_native_log(profile.repository,env["GITHUB_TOKEN"],jid,ordinary.MAX_LOG,profile=profile),
                revoker=revoker,writer_factory=factory)
        if operation!="revoke":
            out=clean.bounded_output(out,clean.context_id(env,"GITHUB_RUN_ID"),
                                     clean.context_id(env,"GITHUB_RUN_ATTEMPT"),profile=profile)
        else:
            # Revocation's existing output contains only bounded IDs, digests
            # and fixed state/stage codes; no raw grant or comment prose.
            require(isinstance(out,dict) and isinstance(out.get("state"),str),"invalid revoke result")
        if operation=="execute" and env.get("GITHUB_OUTPUT"):
            merged=(out.get("result") or {}).get("merge_commit") if out.get("state")=="integrated" else None
            if merged is not None:
                ordinary.sha(merged)
                with open(env["GITHUB_OUTPUT"],"a",encoding="utf-8") as outputs:
                    outputs.write("main_sha="+merged+"\n")
        line="Tyr local "+operation+": "+grants.canonical(out)
        print(line)
        with open(env["GITHUB_STEP_SUMMARY"],"a",encoding="utf-8") as f:
            f.write(line+"\n")
        return 1 if out["state"] in ("hold","rejected") or out["state"].startswith("hold-") else 0
    except (clean.NativeLedgerStop,clean.TrustStop,revocation.StageStop) as exc:
        code=getattr(exc,"stage",str(exc))
        print("Tyr local HOLD stage="+code)
        return 1
    except (ValueError,KeyError,TypeError,AttributeError,RuntimeError,OSError,subprocess.SubprocessError):
        print("Tyr local HOLD stage=caller-setup-or-evidence")
        return 1

if __name__=="__main__":
    sys.exit(main())
