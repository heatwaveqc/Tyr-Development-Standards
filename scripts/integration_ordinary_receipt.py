#!/usr/bin/env python3
"""Read-only Standards ordinary PR CI receipt and native check association.

A receipt is evidence, not authorization, protection or atomic base enforcement.
No candidate artifact is trusted and no artifact ID is fabricated.
"""
import re
from urllib.parse import quote
from ordinary_pr_evidence import checkout_matches, MAX_LOG

REPO = "heatwaveqc/Tyr-Development-Standards"
WORKFLOW = "standards-gate.yml"
PATH = ".github/workflows/" + WORKFLOW
CONTEXT = "standards-required"
APP_ID = 15368
SHA = re.compile(r"[0-9a-f]{40}")
CORE_STEPS = (
    "Checkout exact GitHub candidate",
    "Verify exact checkout and identify Library changes",
    "Set up Python",
    "Set up Java",
    "Integration and lifecycle regression suites",
    "Shared tooling, provisioning, release and catalog regression suites",
    "Verify embedded reusable source matches canonical script",
    "Compile Python tooling",
)
LIBRARY_STEPS = ("Set up Gradle for changed legacy Library paths",
                 "Compile and test changed legacy Library")
FINAL_STEP = "Confirm applicable validation completed"
RECEIPT_FIELDS = {"kind", "run_id", "run_attempt", "job_id", "check_run_id",
                  "check_suite_id", "workflow_id", "workflow_blob", "context", "app_id",
                  "head", "base", "candidate", "tree"}

class ReceiptStop(ValueError):
    pass

def require(ok, reason):
    if not ok:
        raise ReceiptStop(reason)

def positive(n):
    return type(n) is int and n > 0

def sha(value):
    require(isinstance(value, str) and SHA.fullmatch(value), "invalid CI object SHA")
    return value

def validate_receipt(receipt, snapshot, *, profile=None,historical=False):
    """Validate persisted identity and exact snapshot binding, not live evidence."""
    require(isinstance(receipt, dict) and set(receipt) == RECEIPT_FIELDS
            and receipt["kind"] == "ordinary-pr"
            and snapshot["repository"] == (profile.repository if profile else REPO)
            and snapshot["target"] == (profile.target if profile else "main")
            and (isinstance(receipt["context"],str) and 0<len(receipt["context"])<=200
                 if profile and historical else receipt["context"] == (profile.context if profile else CONTEXT))
            and receipt["app_id"] == (profile.app_id if profile else APP_ID),
            "invalid ordinary receipt profile")
    require(all(positive(receipt[k]) for k in ("run_id", "run_attempt", "job_id",
                        "check_run_id", "check_suite_id", "workflow_id", "app_id"))
            and receipt["job_id"] == receipt["check_run_id"], "invalid native CI identity")
    sha(receipt["workflow_blob"])
    if profile and not historical:
        require(receipt["workflow_id"]==profile.workflow_id and receipt["workflow_blob"]==profile.workflow_blob,
                "ordinary receipt reviewed gate mismatch")
    for k in ("head", "base", "candidate", "tree"):
        require(sha(receipt[k]) == snapshot[k], "ordinary receipt snapshot mismatch")
    return receipt

def live(api, row, *, profile=None):
    repo=profile.repository if profile else REPO
    target=profile.target if profile else "main"
    path=profile.path if profile else PATH
    n = row["pr"]
    require(positive(n) and row["target"] == target, "unsupported ordinary CI target")
    pr = api.get("/pulls/" + str(n))
    require(pr.get("number") == n and pr.get("state") == "open" and pr.get("draft") is False
            and pr.get("mergeable") is True and pr["base"]["ref"] == target
            and all((profile.repository_matches(pr[k].get("repo")) if profile else
                     (pr[k].get("repo") or {}).get("full_name") == repo) for k in ("base","head"))
            and pr["head"]["sha"] == row["head"], "ordinary CI PR scope moved")
    base = sha(api.get("/git/ref/heads/"+quote(target,safe="/"))["object"]["sha"])
    if profile:
        require(pr["base"]["sha"]==base,"ordinary CI PR base moved")
    candidate = sha(pr["merge_commit_sha"])
    commit = api.get("/git/commits/" + candidate)
    require(commit.get("sha") == candidate and
            [p["sha"] for p in commit["parents"]] == [base, sha(row["head"])],
            "ordinary CI candidate parents moved")
    tree = sha(commit["tree"]["sha"])
    require(row["candidate"] == {"base": base, "sha": candidate, "tree": tree}
            or all(row["candidate"].get(k) == v for k,v in
                   {"base":base,"sha":candidate,"tree":tree}.items()),
            "ordinary CI candidate changed")
    files = list(api.pages("/pulls/" + str(n) + "/files"))
    paths = sorted({f[k] for f in files for k in ("filename","previous_filename") if f.get(k)})
    require(0 < len(files) < 3000 and len(files) == pr["changed_files"]
            and paths == row["paths"] and not row.get("paths_incomplete")
            and not (set(paths)&({".github/workflows/"+g.workflow for g in profile.gates} if profile else {path})),
            "ordinary CI scope or workflow changed")
    return {"repository": repo, "target": target, "pr": n, "head": row["head"],
            "base": base, "candidate": candidate, "tree": tree, "paths": paths}

def workflow(api, snap, blob, *, profile=None):
    filename=profile.workflow if profile else WORKFLOW
    path=profile.path if profile else PATH
    info = api.get("/actions/workflows/" + filename)
    require(positive(info.get("id")) and info.get("path") == path
            and (not profile or (info["id"]==profile.workflow_id and blob==profile.workflow_blob))
            and info.get("state") == "active", "ordinary CI workflow unknown")
    for ref in (snap["base"], snap["head"], snap["candidate"]):
        require(api.get("/contents/" + path + "?ref=" + ref).get("sha") == blob,
                "ordinary CI workflow is not the reviewed revision")
    return info["id"]

def run_inventory(api,snap,wid,*,allow_dispatch=False,profile=None):
    require(not profile or not allow_dispatch,"consumer dispatch is not ordinary PR evidence")
    filename=profile.workflow if profile else WORKFLOW
    workflow_path=profile.path if profile else PATH
    rows=[]
    for event in (("pull_request","workflow_dispatch") if allow_dispatch else ("pull_request",)):
        path="/actions/workflows/"+filename+"/runs?event="+event+"&head_sha="+snap["head"]
        data=api.get(path+"&per_page=100")
        batch=data["workflow_runs"]
        require(isinstance(batch,list) and len(batch)<100
                and type(data.get("total_count")) is int and data["total_count"]==len(batch)
                and all(positive(r.get("id")) for r in batch),
                "ordinary CI run inventory incomplete")
        for r in batch:
            require(r.get("workflow_id")==wid and r.get("path","").split("@")[0]==workflow_path
                    and r.get("event")==event and r.get("head_sha")==snap["head"]
                    and all((profile.repository_matches(r.get(k)) if profile else
                              (r.get(k) or {}).get("full_name")==REPO) for k in ("repository","head_repository"))
                    and (event!="workflow_dispatch" or r.get("head_branch")==snap.get("branch")),
                    "ordinary CI run scope mismatch")
        rows.extend(batch)
    require(len({r["id"] for r in rows})==len(rows),"ambiguous native CI inventory")
    return rows

def approval_placeholder(api,snap,wid,runs):
    """Prove one never-started native bot PR run, NOT successful CI.

    The only alternative to an empty inventory eligible for the existing
    exact read-only dispatch. Never approve a run, skip tests, or treat this
    as a receipt. Unknown, human, retried or partially executed runs hold.
    """
    require(api.root=="https://api.github.com/repos/"+REPO and len(runs)==1,
            "approval placeholder inventory ambiguous")
    item=runs[0]
    rid=item.get("id")
    require(positive(rid),"invalid approval placeholder identity")
    run=api.get("/actions/runs/"+str(rid))
    fields=("id","workflow_id","path","event","head_sha","head_branch",
            "status","conclusion","run_attempt","check_suite_id",
            "actor","triggering_actor","pull_requests","head_commit")
    require(all(k in run and k in item and run[k]==item[k] for k in fields)
            and run["id"]==rid and run["workflow_id"]==wid and run["path"]==PATH
            and run["event"]=="pull_request" and run["head_sha"]==snap["head"]
            and run["head_branch"]==snap["branch"] and run["status"]=="completed"
            and run["conclusion"]=="action_required"
            and type(run["run_attempt"]) is int and run["run_attempt"]==1
            and positive(run["check_suite_id"]),
            "approval placeholder run mismatch")
    for k in ("actor","triggering_actor"):
        actor=run[k]
        require(isinstance(actor,dict) and actor.get("id")==41898282
                and actor.get("login")=="github-actions[bot]" and actor.get("type")=="Bot",
                "approval placeholder is not native Actions bot")
    repo=api.get("")
    require(repo.get("full_name")==REPO and positive(repo.get("id"))
            and repo.get("default_branch")=="main","approval placeholder repository mismatch")
    for source in (item,run):
        require(all(isinstance(source.get(k),dict) and source[k].get("full_name")==REPO
                    and source[k].get("id")==repo["id"] for k in ("repository","head_repository")),
                "approval placeholder repository mismatch")
    pr=api.get("/pulls/"+str(snap["pr"]))
    require(positive(pr.get("id")) and pr.get("number")==snap["pr"]
            and pr.get("state")=="open" and pr.get("draft") is False
            and pr.get("mergeable") is True and pr.get("merge_commit_sha")==snap["candidate"]
            and pr["head"]["sha"]==snap["head"] and pr["head"]["ref"]==snap["branch"]
            and pr["base"]["sha"]==snap["base"] and pr["base"]["ref"]=="main"
            and all((pr[k].get("repo") or {}).get("id")==repo["id"]
                    and (pr[k].get("repo") or {}).get("full_name")==REPO for k in ("head","base")),
            "approval placeholder current PR mismatch")
    prs=run["pull_requests"]
    require(isinstance(prs,list) and len(prs)==1 and prs[0].get("id")==pr["id"]
            and prs[0].get("number")==snap["pr"]
            and all(prs[0][k]["sha"]==snap[k] and prs[0][k]["ref"]==pr[k]["ref"]
                    and prs[0][k]["repo"]["id"]==repo["id"] for k in ("head","base")),
            "approval placeholder PR binding mismatch")
    commit=run["head_commit"]
    require(isinstance(commit,dict) and commit.get("id")==snap["head"]
            and commit.get("tree_id")==snap["tree"],
            "approval placeholder derived tree mismatch")
    for path,key in ((f"/actions/runs/{rid}/attempts/1/jobs?per_page=100","jobs"),
                     (f"/actions/runs/{rid}/jobs?per_page=100","jobs"),
                     ("/commits/"+snap["head"]+"/check-runs?filter=all&per_page=100","check_runs"),
                     ("/commits/"+snap["candidate"]+"/check-runs?filter=all&per_page=100","check_runs")):
        data=api.get(path)
        require(type(data.get("total_count")) is int and data["total_count"]==0
                and data.get(key)==[],"approval placeholder has jobs or checks")
    return {"run_id":rid,"check_suite_id":run["check_suite_id"],
            "head":snap["head"],"base":snap["base"],"candidate":snap["candidate"],"tree":snap["tree"]}

def latest_run(api,snap,wid,*,allow_dispatch=False,conclusion="success",profile=None):
    require(conclusion in ("success","failure"),"invalid CI observation conclusion")
    rows=run_inventory(api,snap,wid,allow_dispatch=allow_dispatch,profile=profile)
    require(bool(rows),"no fresh ordinary CI run")
    newest = max(rows, key=lambda r:r["id"])
    run = api.get("/actions/runs/" + str(newest["id"]))
    keys = ("id","workflow_id","path","event","head_sha","status","conclusion",
            "run_attempt","check_suite_id")
    if newest["event"]=="workflow_dispatch":
        keys+=("head_branch",)
    require(all(run.get(k) == newest.get(k) for k in keys)
            and all((profile.repository_matches(run.get(k)) if profile else
                     (run.get(k) or {}).get("full_name") == REPO) for k in ("repository","head_repository"))
            and run.get("status") == "completed" and run.get("conclusion") == conclusion
            and positive(run.get("run_attempt")) and positive(run.get("check_suite_id")),
            "latest ordinary CI run pending, failed or changed")
    # GitHub may return an empty pull_requests array on a real PR run.
    # When populated, require it to identify this exact PR and parents.
    prs = run.get("pull_requests")
    require(isinstance(prs,list) and (not prs or
            (len(prs)==1 and prs[0].get("number")==snap["pr"] and
             prs[0]["head"]["sha"]==snap["head"] and prs[0]["base"]["sha"]==snap["base"])),
            "ordinary CI run PR identity mismatch")
    return {k:run[k] for k in keys}

def scoped_module_steps(names, expected, conclusion, resource=False):
    """Require the pinned workflow's complete, mutually exclusive lane."""
    from integration_native_profile import SCOPE_COMMON, SCOPE_MARKDOWN, SCOPE_FULL, SCOPE_RESOURCE
    require(tuple(expected)==SCOPE_COMMON,"scoped module common steps mismatch")
    extra=SCOPE_RESOURCE if resource else ()
    inventory=SCOPE_COMMON+SCOPE_MARKDOWN+SCOPE_FULL+extra
    require(all(n in names for n in inventory) and
            [names[n]["number"] for n in inventory]==sorted(names[n]["number"] for n in inventory),
            "scoped module lane inventory missing or reordered")
    def state(n):
        return names[n].get("conclusion") if names[n].get("status")=="completed" else None
    require(all(state(n)=="success" for n in SCOPE_COMMON[:2]),
            "scoped module checkout/identity failed")
    if conclusion=="failure":
        require(any(state(n)=="failure" for n in inventory[2:]),
                "scoped module failed validation not observed")
        return
    require(state(SCOPE_COMMON[2])=="success","scoped module classifier unsuccessful")
    markdown=all(state(n)=="success" for n in SCOPE_MARKDOWN) and all(state(n)=="skipped" for n in SCOPE_FULL)
    full=all(state(n)=="skipped" for n in SCOPE_MARKDOWN) and all(state(n)=="success" for n in SCOPE_FULL)
    markdown=markdown and all(state(n)=="skipped" for n in extra)
    full=full and all(state(n)=="skipped" for n in extra)
    resource_lane=resource and all(state(n)=="skipped" for n in SCOPE_MARKDOWN+SCOPE_FULL[4:]) and all(state(n)=="success" for n in SCOPE_FULL[:4]+extra)
    require(sum((markdown,full,resource_lane))==1,"scoped module must complete exactly one entire validation lane")

def job(api, snap, run, *, conclusion="success",profile=None):
    require(conclusion in ("success","failure"),"invalid CI job observation conclusion")
    rid, attempt = run["id"], run["run_attempt"]
    result = api.get(f"/actions/runs/{rid}/attempts/{attempt}/jobs?per_page=100")
    jobs = result["jobs"]
    if profile:
        expected_jobs=profile.workflow_contexts | profile.workflow_skipped
        require(isinstance(jobs,list) and type(result.get("total_count")) is int
                and result["total_count"]==len(jobs)==len(expected_jobs)
                and all(isinstance(j,dict) and positive(j.get("id")) and isinstance(j.get("name"),str)
                        for j in jobs)
                and len({j["id"] for j in jobs})==len(jobs)
                and {j["name"] for j in jobs}==expected_jobs,
                "consumer CI complete required job inventory mismatch")
        for extra in jobs:
            if extra["name"] in profile.workflow_skipped:
                require(extra.get("run_id")==rid and extra.get("run_attempt")==attempt
                        and extra.get("head_sha")==snap["head"]
                        and extra.get("status")=="completed" and extra.get("conclusion")=="skipped",
                        "nonrequired job did not match reviewed skipped state")
        j=next(j for j in jobs if j["name"]==profile.context)
    else:
        require(result.get("total_count") == 1 and len(jobs)==1, "ordinary CI job inventory mismatch")
        j = jobs[0]
    jid = j.get("id")
    require(positive(jid) and j.get("run_id")==rid and j.get("run_attempt")==attempt
            and j.get("head_sha")==snap["head"] and j.get("name")== (profile.context if profile else CONTEXT)
            and j.get("status")=="completed" and j.get("conclusion")==conclusion
            and j.get("check_run_url")==api.root+"/check-runs/"+str(jid),
            "ordinary CI job identity or result mismatch")
    steps = j.get("steps")
    require(isinstance(steps,list) and all(isinstance(s,dict) and positive(s.get("number"))
                    and isinstance(s.get("name"),str) for s in steps)
            and len({s["number"] for s in steps})==len(steps)
            and len({s["name"] for s in steps})==len(steps), "ordinary CI steps ambiguous")
    names = {s["name"]:s for s in steps}
    expected = profile.required_steps if profile else (*CORE_STEPS,*LIBRARY_STEPS,FINAL_STEP)
    require(all(name in names for name in expected)
            and [names[n]["number"] for n in expected]==sorted(names[n]["number"] for n in expected),
            "ordinary CI steps missing or reordered")
    if profile:
        if profile.identity_format in ("module-scope-v1","module-scope-v2"):
            scoped_module_steps(names,expected,conclusion,resource=profile.identity_format=="module-scope-v2")
        if profile.identity_format=="module-success-wrapper-v1":
            require(conclusion=="success" and tuple(s["name"] for s in steps)==(
                "Set up job",*profile.required_steps,"Complete job"),
                "module wrapper step inventory mismatch")
        # Consumer gates explicitly enumerate mandatory ordered steps. Never
        # substitute a skipped/pending test or allow dispatch evidence.
        if conclusion=="failure" and profile.identity_format not in ("module-scope-v1","module-scope-v2"):
            prefix=1 if profile.identity_format=="checkout-v1" else 2
            require(all(names[name].get("status")=="completed" and names[name].get("conclusion")=="success"
                        for name in expected[:prefix]) and any(names[name].get("status")=="completed"
                        and names[name].get("conclusion")=="failure" for name in expected[prefix:]),
                    "consumer exact failed validation not observed")
        elif conclusion=="success":
            require(all(s.get("status")=="completed" and (s.get("conclusion")=="success"
                        or s.get("conclusion")=="skipped" and s["name"] in profile.allowed_skipped_steps) for s in steps),
                    "consumer CI step not successful")
            require(all(names[n].get("conclusion")=="success" for n in expected),"mandatory step skipped")
        return jid
    changed = any(p.startswith("libraries/tyr-library/") or p=="libraries/tyr-library"
                  or p==".github/workflows/tyr-library.yml" for p in snap["paths"])
    if conclusion=="failure":
        # Negative evidence only: checkout and identity must have succeeded;
        # require a genuinely failed applicable validation step, not a canceled
        # run, missing checkout, or unrelated failure after tests.
        require(all(names[name].get("status")=="completed" and names[name].get("conclusion")=="success"
                    for name in CORE_STEPS[:2]),"failed CI exact checkout steps unverified")
        applicable=(*CORE_STEPS[2:],*(LIBRARY_STEPS if changed else ()),FINAL_STEP)
        require(any(names[name].get("status")=="completed" and names[name].get("conclusion")=="failure"
                    for name in applicable),"no failed applicable validation step")
        return jid
    for name in expected:
        want = "skipped" if name in LIBRARY_STEPS and not changed else "success"
        require(names[name].get("status")=="completed" and names[name].get("conclusion")==want,
                "ordinary CI applicable step not completed successfully")
    require(all(s.get("status")=="completed" and
                s.get("conclusion") in ({"skipped"} if s["name"] in LIBRARY_STEPS and not changed
                                        else {"success"}) for s in steps),
            "ordinary CI unexpected unsuccessful step")
    return jid

def check(api,snap,run,jid,*,conclusion="success",profile=None):
    context=profile.context if profile else CONTEXT
    app=profile.app_id if profile else APP_ID
    repo=profile.repository if profile else REPO
    require(conclusion in ("success","failure"),"invalid native check observation conclusion")
    rows = list(api.pages("/commits/"+snap["head"]+"/check-runs?filter=all","check_runs"))
    require(len(rows)<=1000 and all(positive(r.get("id")) for r in rows)
            and len({r["id"] for r in rows})==len(rows),"ordinary check inventory ambiguous")
    matches=[r for r in rows if r.get("name")==context and (r.get("app") or {}).get("id")==app]
    require(bool(matches),"native required check missing")
    c=max(matches,key=lambda r:r["id"])
    require(c["id"]==jid and c.get("head_sha")==snap["head"]
            and (c.get("check_suite") or {}).get("id")==run["check_suite_id"]
            and c.get("details_url")==f"https://github.com/{repo}/actions/runs/{run['id']}/job/{jid}"
            and c.get("status")=="completed" and c.get("conclusion")==conclusion,
            "native required check does not match newest exact CI job")
    return c["id"]

def log_proof(raw,snap,*,dispatch=False,profile=None):
    require(not profile or not dispatch,"consumer dispatch not ordinary CI")
    if profile and profile.identity_format=="module-success-wrapper-v1":
        # The reviewed workflow blob and the real module's checkout receipt
        # establish candidate identity. The wrapper contributes its distinct
        # required native check and a corroborated successful dependency
        # result. Both must appear in the same exact receipt bundle.
        require(isinstance(raw,bytes) and len(raw)<=MAX_LOG,
                "module wrapper log unavailable")
        lines=[re.sub(r"^\d{4}-\d\d-\d\dT[0-9:.]+Z\s+","",
                      re.sub(r"\x1b\[[0-9;]*m","",line)).strip()
               for line in raw.decode("utf-8",errors="replace").splitlines()]
        command='test "$MODULE_RESULT" = success'
        require([line for line in lines if line.startswith("##[group]Run test ")]==
                    ["##[group]Run "+command]
                and [line for line in lines if line.startswith("test ")]==[command]
                and [line for line in lines if line.startswith("MODULE_RESULT:")]==["MODULE_RESULT: success"],
                "module wrapper success dependency proof missing or ambiguous")
        return
    # Reuse the established checkout parser, then corroborate the trusted
    # gate's own pre-test identity line. Neither logs nor job success alone
    # establish the checked object.
    require(isinstance(raw,bytes) and len(raw)<=MAX_LOG and
            checkout_matches(raw,snap["candidate"],snap["base"],snap["head"]),
            "ordinary CI exact checkout log unavailable")
    if profile and profile.identity_format=="checkout-v1":
        # Reviewed native auxiliary jobs use actions/checkout with the exact
        # candidate ref. The checkout parser proves the full immutable commit;
        # live() independently verifies its ordered parents and tree.
        return
    identity = f"candidate={snap['candidate']} base={snap['base']} head={snap['head']} tree={snap['tree']}"
    lines=raw.decode("utf-8",errors="replace").splitlines()
    markers=[re.sub(r"^\d{4}-\d\d-\d\dT[0-9:.]+Z\s+","",line).strip()
             for line in lines]
    if profile and profile.identity_format in ("module-commit-v1","module-scope-v1","module-scope-v2"):
        identity=f"commit={snap['candidate']} tree={snap['tree']} parents={snap['base']} {snap['head']}"
        found=[line for line in markers if line.startswith("commit=")]
    else:
        found=[line for line in markers if line.startswith("candidate=")]
    require(found==[identity],"ordinary CI exact pre-test candidate identity missing or ambiguous")
    if dispatch:
        require([line for line in markers if line.startswith("dispatch-pr=")]==[f"dispatch-pr={snap['pr']}"],
                "dispatch PR identity missing or ambiguous")

def observe(api,row,*,workflow_blob,read_log,allow_dispatch=False,profile=None):
    """Acquire one native-job receipt using reviewed config and GET-only APIs.

    read_log(job_id) must fetch actual native Actions job logs with the
    trusted controller's repository-scoped read permission, not a PR artifact.
    """
    require(api.root==(profile.root if profile else "https://api.github.com/repos/"+REPO) and callable(read_log),
            "ordinary receipt API scope invalid")
    if profile:
        require(not allow_dispatch,"consumer dispatch is not ordinary PR evidence")
        profile.verify_api(api)
    blob=sha(workflow_blob)
    snap=live(api,row,profile=profile)
    if allow_dispatch:
        require(isinstance(row.get("branch"),str) and api.get("/pulls/"+str(row["pr"]))["head"]["ref"]==row["branch"],
                "dispatch feature branch changed")
        snap["branch"]=row["branch"]
    wid=workflow(api,snap,blob,profile=profile)
    run=latest_run(api,snap,wid,allow_dispatch=allow_dispatch,profile=profile)
    jid=job(api,snap,run,profile=profile)
    cid=check(api,snap,run,jid,profile=profile)
    log_proof(read_log(jid),snap,dispatch=run["event"]=="workflow_dispatch",profile=profile)
    require(live(api,row,profile=profile)=={k:v for k,v in snap.items() if k!="branch"}
            and (not allow_dispatch or api.get("/pulls/"+str(row["pr"]))["head"]["ref"]==snap["branch"])
            and workflow(api,snap,blob,profile=profile)==wid
            and latest_run(api,snap,wid,allow_dispatch=allow_dispatch,profile=profile)==run and job(api,snap,run,profile=profile)==jid
            and check(api,snap,run,jid,profile=profile)==cid,"ordinary CI evidence changed during observation")
    receipt={"kind":"ordinary-pr","run_id":run["id"],"run_attempt":run["run_attempt"],
             "job_id":jid,"check_run_id":cid,"check_suite_id":run["check_suite_id"],
             "workflow_id":wid,"workflow_blob":blob,"context":profile.context if profile else CONTEXT,"app_id":profile.app_id if profile else APP_ID,
             **{k:snap[k] for k in ("head","base","candidate","tree")}}
    return validate_receipt(receipt,snap,profile=profile)

def observe_failure(api,row,*,workflow_blob,read_log,profile=None):
    """Exact negative evidence only. Cannot be passed to validate_receipt."""
    require(not profile or profile.identity_format!="module-success-wrapper-v1",
            "module wrapper failure alone is not exact candidate validation")
    require(api.root==(profile.root if profile else "https://api.github.com/repos/"+REPO) and callable(read_log),
            "ordinary failure API scope invalid")
    if profile:
        profile.verify_api(api)
    blob=sha(workflow_blob)
    snap=live(api,row,profile=profile)
    wid=workflow(api,snap,blob,profile=profile)
    run=latest_run(api,snap,wid,conclusion="failure",profile=profile)
    jid=job(api,snap,run,conclusion="failure",profile=profile)
    cid=check(api,snap,run,jid,conclusion="failure",profile=profile)
    log_proof(read_log(jid),snap,profile=profile)
    require(live(api,row,profile=profile)==snap and workflow(api,snap,blob,profile=profile)==wid
            and latest_run(api,snap,wid,conclusion="failure",profile=profile)==run
            and job(api,snap,run,conclusion="failure",profile=profile)==jid
            and check(api,snap,run,jid,conclusion="failure",profile=profile)==cid,
            "failed ordinary CI evidence changed during observation")
    return {"kind":"ordinary-pr-failure","run_id":run["id"],"run_attempt":run["run_attempt"],
            "job_id":jid,"check_run_id":cid,"check_suite_id":run["check_suite_id"],
            "workflow_id":wid,"workflow_blob":blob,"context":profile.context if profile else CONTEXT,"app_id":profile.app_id if profile else APP_ID,
            **{k:snap[k] for k in ("head","base","candidate","tree")}}


def validate_bundle(bundle,snapshot,*,profile,historical=False):
    """Validate the complete consumer receipt set, not a single green check.

    Historical authenticated ledger evidence is shape-checked, not reinterpreted
    against later gate revisions. Only a current bundle can authorize new work.
    """
    from integration_native_profile import MAX_GATES
    require(profile is not None and isinstance(bundle,dict)
            and set(bundle)=={"kind","receipts"} and bundle["kind"]=="ordinary-pr-set"
            and isinstance(bundle["receipts"],list) and 1<=len(bundle["receipts"])<=MAX_GATES,
            "invalid ordinary receipt set")
    items=bundle["receipts"]
    profiles=profile.gate_profiles()
    if not historical:
        require(len(items)==len(profiles),"incomplete ordinary receipt set")
    seen=set()
    job_ids=set()
    runs={}
    for i,item in enumerate(items):
        validate_receipt(item,snapshot,profile=profile if historical else profiles[i],historical=historical)
        context=item["context"]
        require(context not in seen and item["job_id"] not in job_ids,"duplicate ordinary receipt")
        seen.add(context)
        job_ids.add(item["job_id"])
        identity=(item["workflow_blob"],item["run_id"],item["run_attempt"],item["check_suite_id"])
        require(runs.setdefault(item["workflow_id"],identity)==identity,
                "required jobs from different workflow runs or attempts")
    return bundle

def observe_bundle(api,row,*,profile,read_log):
    """Acquire every required context and recheck the whole set before return."""
    require(profile is not None,"consumer profile required")
    profiles=profile.gate_profiles()
    initial=live(api,row,profile=profile)
    items=[observe(api,row,workflow_blob=p.workflow_blob,read_log=read_log,profile=p)
           for p in profiles]
    bundle=validate_bundle({"kind":"ordinary-pr-set","receipts":items},initial,profile=profile)
    # The singleton observe path already rechecks all its evidence. For a set,
    # recheck every run/check together after the final log fetch. No job may
    # silently move to a newer attempt while another job is being inspected.
    if len(profiles)>1:
        for p,item in zip(profiles,items):
            wid=workflow(api,initial,p.workflow_blob,profile=p)
            run=latest_run(api,initial,wid,profile=p)
            jid=job(api,initial,run,profile=p)
            require(wid==item["workflow_id"] and run["id"]==item["run_id"]
                    and run["run_attempt"]==item["run_attempt"]
                    and run["check_suite_id"]==item["check_suite_id"]
                    and jid==item["job_id"] and check(api,initial,run,jid,profile=p)==item["check_run_id"],
                    "ordinary receipt set changed during observation")
        require(live(api,row,profile=profile)==initial,"ordinary receipt set candidate moved")
    return bundle

def observe_bundle_failure(api,row,*,profile,read_log):
    """Report exact failed validation only if a required context proves it."""
    for p in profile.gate_profiles():
        try:
            return observe_failure(api,row,workflow_blob=p.workflow_blob,read_log=read_log,profile=p)
        except ReceiptStop:
            continue
    raise ReceiptStop("no exact failed required CI observed")
