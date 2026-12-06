"""Consumer-profile and exact ordinary CI tests; no network or writes."""
import copy
import sys
import unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))

import integration_native_profile as profile
import integration_ordinary_receipt as receipt
import test_integration_ordinary_receipt as fixtures

REPO="heatwaveqc/Tyr-Library"
TARGET="main"
BLOB="e"*40
STEPS=["Checkout exact candidate","Verify checkout and toolchain selection",
       "Compile, run module checks, build local JAR",
       "Verify tests, JAR metadata and record artifact provenance"]
CONTEXT="module / verify"

def config(repository=REPO,target=TARGET):
    raw={"repository":repository,"target":target,"caller":"native-clean.yml",
         "allow_clean_advance":False,"candidate_workflow_blob":BLOB,
         "allowed_paths":["docs/example.md"],
         "native_profile":{"repository_id":123456,"gates":[{"workflow":"module-ci.yml",
                           "workflow_id":10,"workflow_blob":BLOB,"context":CONTEXT,"app_id":15368,
                           "required_steps":list(STEPS),"identity_format":"module-commit-v1"}]}}
    policy={"repository":repository,"default_branch":"main","targets":[target],
            "candidate_targets":[target],"ordinary_policy":{
                target:{"paths":["docs/example.md"],"workflows":{
                    "module-ci.yml":{"blob":BLOB,"jobs":[CONTEXT],"allowed_skipped":[]}}}}}
    env={"GITHUB_REPOSITORY":repository,"GITHUB_REPOSITORY_ID":"123456",
         "GITHUB_REF":"refs/heads/main","GITHUB_WORKFLOW_REF":
         repository+"/.github/workflows/native-clean.yml@refs/heads/main"}
    return raw,policy,env

class ProfileTests(unittest.TestCase):
    def test_exact_consumer_profile_and_nondefault_target(self):
        for repo,target in ((REPO,"main"),("heatwaveqc/Too-Much-Magic-Modpack","test/full-integration")):
            p=profile.load(*config(repo,target))
            self.assertEqual(p.repository,repo)
            self.assertEqual(p.target,target)
            self.assertEqual(p.default_branch,"main")
            self.assertEqual(p.context,CONTEXT)
            self.assertEqual(p.path,".github/workflows/module-ci.yml")
            with self.assertRaises(AttributeError):
                p.repository="other/repo"

    def test_scope_cannot_escape_owner_inventory(self):
        for repo in ("other/Tyr-Library","heatwaveqc/Down-In-Hell",
                     "heatwaveqc/Tyr-Mod-Template","heatwaveqc/Tyr-Development-Standards"):
            with self.subTest(repo=repo),self.assertRaises(ValueError):
                profile.load(*config(repo))

    def test_cross_repo_target_and_caller_mismatch(self):
        raw,policy,env=config()
        for field,value in (("GITHUB_REPOSITORY","heatwaveqc/Tyr-Economy"),
                            ("GITHUB_REPOSITORY_ID","123457"),
                            ("GITHUB_REF","refs/heads/feature/test"),
                            ("GITHUB_WORKFLOW_REF",REPO+"/.github/workflows/other.yml@refs/heads/main")):
            with self.subTest(field=field),self.assertRaises(ValueError):
                profile.load(raw,policy,dict(env,**{field:value}))
        for target in ("../main","main//test","main.lock","test/.."):
            with self.subTest(target=target),self.assertRaises(ValueError):
                profile.load(*config(REPO,target))

    def test_gate_and_advance_mismatch(self):
        raw,policy,env=config()
        for field,value in (("app_id",1144995),("workflow","../module-ci.yml"),
                            ("workflow_id",False),("context","other"),
                            ("required_steps",["a","b","a"]),("identity_format","arbitrary"),
                            ("repository_id",True)):
            bad=copy.deepcopy(raw)
            if field=="repository_id":
                bad["native_profile"][field]=value
            else:
                bad["native_profile"]["gates"][0][field]=value
            with self.subTest(field=field),self.assertRaises(ValueError):
                profile.load(bad,policy,env)
        for value in (True,None,0):
            with self.subTest(value=value),self.assertRaises(ValueError):
                profile.load(dict(raw,allow_clean_advance=value),policy,env)
        bad=copy.deepcopy(policy)
        bad["ordinary_policy"]["main"]["workflows"]["module-ci.yml"]["allowed_skipped"]=[CONTEXT]
        with self.assertRaises(ValueError):
            profile.load(raw,bad,env)

class ConsumerReceiptTests(unittest.TestCase):
    def setUp(self):
        # Reuse the canonical native API fixture, replacing only its reviewed
        # identity, local target, ordinary workflow and observed step contract.
        f=fixtures.OrdinaryReceiptTests()
        f.setUp()
        self.f=f
        self.profile=profile.load(*config())
        self.repo={"id":123456,"full_name":REPO}
        f.api.root=self.profile.root
        f.responses[""]=dict(self.repo,default_branch="main")
        for side in ("head","base"):
            f.pr[side]["repo"]=copy.deepcopy(self.repo)
        f.run.update(path=self.profile.path,repository=copy.deepcopy(self.repo),
                     head_repository=copy.deepcopy(self.repo))
        f.workflow["path"]=self.profile.path
        f.responses["/actions/workflows/module-ci.yml"]=f.workflow
        self.run_path="/actions/workflows/module-ci.yml/runs?event=pull_request&head_sha="+f.head+"&per_page=100"
        f.responses[self.run_path]=f.runs
        for ref in (f.base,f.head,f.candidate):
            f.responses["/contents/"+self.profile.path+"?ref="+ref]={"sha":BLOB}
        f.job.update(name=CONTEXT,check_run_url=f.api.root+"/check-runs/40",
                     steps=[{"name":n,"number":i,"status":"completed","conclusion":"success"}
                            for i,n in enumerate(STEPS,1)])
        f.check.update(name=CONTEXT,details_url="https://github.com/"+REPO+"/actions/runs/20/job/40")
        f.log=(f"HEAD is now at {f.candidate[:7]} Merge {f.head} into {f.base}\n"
               f"[command]git log -1 --format=%H\n{f.candidate}\n"
               f"commit={f.candidate} tree={f.tree} parents={f.base} {f.head}\n").encode()

    def observe(self,**kw):
        return receipt.observe(self.f.api,self.f.row,workflow_blob=BLOB,
                               read_log=lambda jid:self.f.log,profile=self.profile,**kw)

    def test_consumer_exact_native_check_and_persisted_receipt(self):
        got=self.observe()
        self.assertEqual(got["context"],CONTEXT)
        self.assertEqual(got["workflow_id"],10)
        snap=receipt.live(self.f.api,self.f.row,profile=self.profile)
        self.assertEqual(receipt.validate_receipt(got,snap,profile=self.profile),got)
        with self.assertRaises(receipt.ReceiptStop):
            receipt.validate_receipt(got,snap)
        with self.assertRaises(receipt.ReceiptStop):
            self.observe(allow_dispatch=True)

    def test_cross_repo_native_identity_and_gate_mismatch(self):
        f=self.f
        for obj,key,value in ((f.pr["head"]["repo"],"id",999),(f.run["repository"],"id",999),
                              (f.run["head_repository"],"full_name","heatwaveqc/Tyr-Economy"),
                              (f.workflow,"id",11),(f.check,"app",{"id":999}),
                              (f.check,"details_url","https://github.com/other/repo/actions/runs/20/job/40"),
                              (f.pr["base"],"sha","f"*40)):
            old=obj[key]
            obj[key]=value
            with self.subTest(key=key),self.assertRaises(ValueError):
                self.observe()
            obj[key]=old
        f.responses[""]["id"]=999
        with self.assertRaises(ValueError):
            self.observe()

    def test_consumer_missing_skipped_or_wrong_identity_holds(self):
        f=self.f
        original=copy.deepcopy(f.job["steps"])
        for state in ("skipped","failure","neutral"):
            f.job["steps"][-1]["conclusion"]=state
            with self.subTest(state=state),self.assertRaises(receipt.ReceiptStop):
                self.observe()
        f.job["steps"]=original[:-1]
        with self.assertRaises(receipt.ReceiptStop):
            self.observe()
        f.job["steps"]=original
        old=f.log
        f.log=old.replace(f.tree.encode(),b"f"*40)
        with self.assertRaises(receipt.ReceiptStop):
            self.observe()
        f.log=old+old.splitlines()[-1]+b"\n"
        with self.assertRaises(receipt.ReceiptStop):
            self.observe()

class ConsumerControllerTests(unittest.TestCase):
    def setUp(self):
        import integration_native_clean as clean
        import test_integration_native_clean as fixtures
        self.clean=clean
        self.fixtures=fixtures
        raw,policy,env=config()
        policy["ledger_issue"]=12
        self.profile=profile.load(raw,policy,env)
        self.policy=policy
        cfg=fixtures.configuration("native")
        cfg.update(raw)
        cfg["authorization"]={"mode":"issue-comment","issue_number":12,"issue_id":8765432,
                              "allowed_app_ids":[None]}
        cfg["ledger"]={"issue_number":12,"issue_id":8765432,"writer_id":41898282,
                       "app_ids":[15368]}
        cfg["baseline"]["evidence"]="https://github.com/"+REPO+"/issues/12#issuecomment-100"
        cfg["baseline"]["rules"][-1]["parameters"]["required_status_checks"]=[
            {"context":CONTEXT,"integration_id":15368}]
        self.cfg=cfg
        self.api=fixtures.API()
        self.api.root=self.profile.root
        self.api.responses={"":{"full_name":REPO,"id":123456,"default_branch":"main"},
                            "/issues/12":{"number":12,"id":8765432,"repository_url":self.api.root,
                                          "url":self.api.root+"/issues/12","state":"open","comments":0},
                            "/issues/12/comments":[]}
        self.row=copy.deepcopy(fixtures.ROW)
        snap=dict(fixtures.SNAP,repository=REPO)
        auth=copy.deepcopy(fixtures.AUTH)
        auth["binding"]=snap
        auth["control"].update(issue_number=12,issue_id=8765432)
        self.result=dict(copy.deepcopy(fixtures.PASS),snapshot=snap,authorization=auth,
                         receipt={"kind":"ordinary-pr-set","receipts":[
                             dict(fixtures.RECEIPT,context=CONTEXT,workflow_blob=BLOB)]})
        self.merges=[]
        class Writer:
            def record(inner,issue,body):
                if issue!=12:
                    raise AssertionError("wrong issue")
                rows=self.api.responses["/issues/12/comments"]
                cid=1000+len(rows)
                comment={"id":cid,"user":{"id":41898282,"login":"github-actions[bot]","type":"Bot"},
                         "author_association":"NONE" if not rows else "CONTRIBUTOR",
                         "performed_via_github_app":{"id":15368},
                         "issue_url":self.api.root+"/issues/12","url":self.api.root+"/issues/comments/"+str(cid),
                         "created_at":"2026-12-04T19:00:00Z","updated_at":"2026-12-04T19:00:00Z","body":body}
                rows.append(dict(comment,author_association="CONTRIBUTOR"))
                self.api.responses["/issues/12"]["comments"]+=1
                self.api.responses["/issues/comments/"+str(cid)]=rows[-1]
                return comment
            def merge(inner,pr,head):
                self.merges.append((pr,head))
                return {"merged":True,"sha":"f"*40}
        self.writer=Writer()

    def run_once(self,**kw):
        return self.clean.run_once(self.api,self.policy,self.cfg,lambda _:b"",qa={"#48":[]},
                                   run_id=70,run_attempt=1,writer=self.writer,trust=lambda:None,
                                   profile=self.profile,**kw)

    def test_consumer_exact_merge_and_replay_same_engine(self):
        from unittest.mock import patch
        m=self.clean
        with patch.object(m.queue,"inventory",return_value={"rows":[self.row]}), \
             patch.object(m,"evaluate",return_value=self.result), \
             patch.object(m.existing,"live_candidate",return_value={}), \
             patch.object(m.existing,"authorization",return_value=self.result["authorization"]), \
             patch.object(m.native,"acquire",return_value={"state":"integrated","merge_commit":"f"*40}) as read, \
             patch.object(m.advancement,"cycle",side_effect=AssertionError("advance")):
            self.assertEqual(self.run_once()["state"],"integrated")
            self.assertEqual(read.call_args.kwargs,{"repository":REPO,"target":"main"})
            self.assertEqual(self.run_once()["results"][0]["reason"],"grant already attempted")
        self.assertEqual(len(self.merges),1)
        attempts,consumed=m.records(self.api,self.cfg,profile=self.profile)
        self.assertEqual(consumed,{123})
        self.assertEqual(next(iter(attempts.values()))["after"]["state"],"integrated")
        self.assertEqual(len(self.api.responses["/issues/12/comments"]),2)

    def test_consumer_config_mismatch_and_advance_routes_stop(self):
        from unittest.mock import patch
        m=self.clean
        self.assertEqual(m.validate_config(self.cfg,self.policy,profile=self.profile),self.cfg)
        for key,value in (("allow_clean_advance",True),
                          ("ledger",dict(self.cfg["ledger"],issue_id=6771650296)),
                          ("ledger",dict(self.cfg["ledger"],writer_id=42)),
                          ("ledger",dict(self.cfg["ledger"],issue_number=48))):
            with self.subTest(key=key),self.assertRaises(ValueError):
                m.validate_config(dict(self.cfg,**{key:value}),self.policy,profile=self.profile)
        w=m.NativeWriter(self.api,profile=self.profile,issue_number=12)
        with patch.object(w,"request") as send:
            with self.assertRaises(ValueError):
                w.update_feature(9,self.row["head"])
            with self.assertRaises(ValueError):
                w.dispatch_ci("feature/test",self.result["snapshot"])
            with self.assertRaises(ValueError):
                w.record(48,m.MARKER+"{}")
            send.assert_not_called()

AUX="natural-spawn-static"
AUX_STEPS=["Run actions/checkout@v4",
           "Preserve natural spawn-only rules, summon exemption and goal deduplication"]

def multi_config(*,separate=False):
    raw,policy,env=config()
    gate=dict(raw["native_profile"]["gates"][0],context=AUX,required_steps=AUX_STEPS,
              identity_format="checkout-v1")
    if separate:
        gate.update(workflow="static-ci.yml",workflow_id=11,workflow_blob="f"*40)
    raw["native_profile"]["gates"].append(gate)
    workflows=policy["ordinary_policy"]["main"]["workflows"]
    if separate:
        workflows["static-ci.yml"]={"blob":"f"*40,"jobs":[AUX],"allowed_skipped":[]}
    else:
        workflows["module-ci.yml"]["jobs"].append(AUX)
    return raw,policy,env

class RequiredGateSetTests(unittest.TestCase):
    def setUp(self):
        # Compose the exact existing single-job fixture rather than inheriting
        # TestCase and accidentally rerunning all singleton tests.
        base=ConsumerReceiptTests()
        base.setUp()
        self.f=base.f
        self.repo=base.repo
        self.raw,self.policy,self.env=multi_config()
        self.profile=profile.load(self.raw,self.policy,self.env)
        f=self.f
        self.aux_job=dict(f.job,id=41,name=AUX,check_run_url=f.api.root+"/check-runs/41",
                          steps=[{"name":n,"number":i,"status":"completed","conclusion":"success"}
                                 for i,n in enumerate(AUX_STEPS,1)])
        self.aux_check=dict(f.check,id=41,name=AUX,details_url="https://github.com/"+REPO+"/actions/runs/20/job/41")
        f.jobs["jobs"].append(self.aux_job)
        f.jobs["total_count"]=2
        f.checks.append(self.aux_check)
        self.aux_log=b"\n".join(f.log.splitlines()[:3])+b"\n"
        self.calls=[]

    def read_log(self,jid):
        self.calls.append(jid)
        if jid==40:
            return self.f.log
        if jid==41:
            return self.aux_log
        raise AssertionError("wrong log requested")

    def observe(self,**kw):
        return receipt.observe_bundle(self.f.api,self.f.row,profile=self.profile,
                                      read_log=kw.get("read_log",self.read_log))

    def test_two_jobs_one_workflow_both_required_and_persisted(self):
        got=self.observe()
        self.assertEqual(self.calls,[40,41])
        self.assertEqual([x["context"] for x in got["receipts"]],[CONTEXT,AUX])
        self.assertEqual({x["run_id"] for x in got["receipts"]},{20})
        snap=receipt.live(self.f.api,self.f.row,profile=self.profile)
        self.assertEqual(receipt.validate_bundle(got,snap,profile=self.profile),got)
        for items in (got["receipts"][:1],list(reversed(got["receipts"])),
                      [got["receipts"][0],got["receipts"][0]],
                      [got["receipts"][0],dict(got["receipts"][1],run_attempt=2)],
                      [got["receipts"][0],dict(got["receipts"][1],tree="f"*40)]):
            with self.subTest(items=items),self.assertRaises(receipt.ReceiptStop):
                receipt.validate_bundle(dict(got,receipts=items),snap,profile=self.profile)

    def test_missing_extra_duplicate_failed_and_skipped_jobs_hold(self):
        f=self.f
        for jobs,count in (([f.job],1),([f.job,self.aux_job],3),
                           ([f.job,self.aux_job,dict(self.aux_job,id=42)],3),
                           ([f.job,dict(self.aux_job,id=40)],2),
                           ([f.job,dict(self.aux_job,name="unknown")],2),
                           ([f.job,dict(self.aux_job,conclusion="failure")],2),
                           ([f.job,dict(self.aux_job,conclusion="skipped")],2)):
            f.jobs.update(jobs=jobs,total_count=count)
            with self.subTest(count=count,jobs=jobs),self.assertRaises(receipt.ReceiptStop):
                self.observe()
        f.jobs.update(jobs=[f.job,self.aux_job],total_count=2)
        for field,value in (("run_attempt",2),("head_sha","f"*40),("run_id",21)):
            old=self.aux_job[field]
            self.aux_job[field]=value
            with self.subTest(field=field),self.assertRaises(receipt.ReceiptStop):
                self.observe()
            self.aux_job[field]=old

    def test_missing_wrong_app_or_stale_aux_checkout_holds(self):
        f=self.f
        for key,value in (("app",{"id":1144995}),("head_sha","f"*40),("check_suite",{"id":99})):
            old=self.aux_check[key]
            self.aux_check[key]=value
            with self.subTest(key=key),self.assertRaises(receipt.ReceiptStop):
                self.observe()
            self.aux_check[key]=old
        self.aux_log=self.aux_log.replace(f.candidate.encode(),b"f"*40)
        with self.assertRaises(receipt.ReceiptStop):
            self.observe()

    def test_recheck_detects_newer_primary_check_while_reading_aux(self):
        def read(jid):
            if jid==41:
                self.f.checks.append(dict(self.f.check,id=90))
            return self.read_log(jid)
        with self.assertRaises(receipt.ReceiptStop):
            self.observe(read_log=read)

    def test_config_rejects_omitted_gate_conflicting_workflow_and_duplicate_context(self):
        for field,value in (("context",CONTEXT),("workflow_id",11),("workflow_blob","f"*40),
                            ("app_id",1144995),("required_steps",["test","checkout"])):
            bad=copy.deepcopy(self.raw)
            bad["native_profile"]["gates"][1][field]=value
            with self.subTest(field=field),self.assertRaises(ValueError):
                profile.load(bad,self.policy,self.env)
        bad=copy.deepcopy(self.raw)
        bad["native_profile"]["gates"].pop()
        with self.assertRaises(ValueError):
            profile.load(bad,self.policy,self.env)

    def test_two_workflows_require_distinct_exact_receipts(self):
        raw,policy,env=multi_config(separate=True)
        self.profile=profile.load(raw,policy,env)
        f=self.f
        # The two gates have independent native workflow/run/suite IDs.
        f.jobs.update(jobs=[f.job],total_count=1)
        secondary=dict(f.run,id=21,workflow_id=11,path=".github/workflows/static-ci.yml",check_suite_id=31)
        self.aux_job["run_id"]=21
        self.aux_check.update(check_suite={"id":31},
                              details_url="https://github.com/"+REPO+"/actions/runs/21/job/41")
        f.responses["/actions/workflows/static-ci.yml"]={"id":11,"path":".github/workflows/static-ci.yml","state":"active"}
        f.responses["/actions/workflows/static-ci.yml/runs?event=pull_request&head_sha="+f.head+"&per_page=100"]={
            "total_count":1,"workflow_runs":[secondary]}
        f.responses["/actions/runs/21"]=secondary
        f.responses["/actions/runs/21/attempts/1/jobs?per_page=100"]={"total_count":1,"jobs":[self.aux_job]}
        for sha in (f.base,f.head,f.candidate):
            f.responses["/contents/.github/workflows/static-ci.yml?ref="+sha]={"sha":"f"*40}
        got=self.observe()
        self.assertEqual([item["run_id"] for item in got["receipts"]],[20,21])
        f.responses["/contents/.github/workflows/static-ci.yml?ref="+f.head]["sha"]="e"*40
        with self.assertRaises(receipt.ReceiptStop):
            self.observe()

    def test_singleton_uses_same_receipt_set_without_auxiliary_gate(self):
        single=ConsumerReceiptTests()
        single.setUp()
        got=receipt.observe_bundle(single.f.api,single.f.row,profile=single.profile,
                                   read_log=lambda jid:single.f.log)
        self.assertEqual(len(got["receipts"]),1)
        self.assertEqual(got["receipts"][0]["context"],CONTEXT)

class RequiredGateControllerTests(unittest.TestCase):
    def test_baseline_matches_all_required_contexts_and_submit_refuses_partial(self):
        from unittest.mock import patch
        base=ConsumerControllerTests()
        base.setUp()
        raw,policy,env=multi_config()
        policy["ledger_issue"]=12
        p=profile.load(raw,policy,env)
        cfg=base.cfg
        cfg.update(raw)
        checks=cfg["baseline"]["rules"][-1]["parameters"]["required_status_checks"]
        checks.append({"context":AUX,"integration_id":15368})
        m=base.clean
        self.assertEqual(m.validate_config(cfg,policy,profile=p),cfg)
        for wrong in (checks[:1],checks+[checks[0]],
                      [checks[0],dict(checks[1],integration_id=1144995)]):
            bad=copy.deepcopy(cfg)
            bad["baseline"]["rules"][-1]["parameters"]["required_status_checks"]=wrong
            with self.assertRaises(ValueError):
                m.validate_config(bad,policy,profile=p)
        base.profile=p
        base.policy=policy
        with patch.object(m.queue,"inventory",return_value={"rows":[base.row]}), \
             patch.object(m,"evaluate",return_value=base.result):
            with self.assertRaises(receipt.ReceiptStop):
                base.run_once()
        self.assertEqual(base.merges,[])
        self.assertEqual(base.api.responses["/issues/12/comments"],[])

    def test_complete_multi_gate_merge_replay_and_bounded_output(self):
        from unittest.mock import patch
        base=ConsumerControllerTests()
        base.setUp()
        raw,policy,env=multi_config()
        policy["ledger_issue"]=12
        p=profile.load(raw,policy,env)
        base.cfg.update(raw)
        base.cfg["baseline"]["rules"][-1]["parameters"]["required_status_checks"].append(
            {"context":AUX,"integration_id":15368})
        base.profile=p
        base.policy=policy
        first=base.result["receipt"]["receipts"][0]
        base.result["receipt"]["receipts"].append(dict(first,context=AUX,job_id=41,check_run_id=41))
        m=base.clean
        with patch.object(m.queue,"inventory",return_value={"rows":[base.row]}), \
             patch.object(m,"evaluate",return_value=base.result), \
             patch.object(m.existing,"live_candidate",return_value={}), \
             patch.object(m.existing,"authorization",return_value=base.result["authorization"]), \
             patch.object(m.native,"acquire",return_value={"state":"integrated","merge_commit":"f"*40}):
            result=base.run_once()
            self.assertEqual(result["state"],"integrated")
            self.assertEqual(base.run_once()["results"][0]["reason"],"grant already attempted")
        out=m.bounded_output(result,70,1,profile=p)
        self.assertEqual(out["state"],"integrated")
        self.assertEqual([x["job_id"] for x in out["receipt"]["receipts"]],[40,41])
        self.assertEqual(len(base.merges),1)
        self.assertEqual(len(base.api.responses["/issues/12/comments"]),2)
        bad=copy.deepcopy(result)
        bad["receipt"]["receipts"][1]["candidate"]="f"*40
        self.assertEqual(m.bounded_output(bad,70,1,profile=p)["state"],"hold")
        partial=copy.deepcopy(result)
        partial["receipt"]["receipts"].pop()
        self.assertEqual(m.bounded_output(partial,70,1,profile=p)["state"],"hold")
        # A genuine old completed receipt remains readable after a gate is
        # added, but cannot project as a fresh accepted merge.
        partial["state"]="reconciled"
        self.assertEqual(m.bounded_output(partial,70,1,profile=p)["state"],"reconciled")


def wrapper_config():
    raw,policy,env=config()
    module=raw["native_profile"]["gates"][0]
    module["required"]=False
    raw["native_profile"]["gates"].append(dict(
        module,context="compile-and-test",required=True,
        identity_format="module-success-wrapper-v1",
        required_steps=["Require successful shared module verification"]))
    policy["ordinary_policy"]["main"]["workflows"]["module-ci.yml"]["jobs"].append("compile-and-test")
    return raw,policy,env


class RequiredModuleWrapperTests(unittest.TestCase):
    def setUp(self):
        base=RequiredGateSetTests()
        base.setUp()
        self.f=base.f
        self.raw,self.policy,self.env=wrapper_config()
        self.profile=profile.load(self.raw,self.policy,self.env)
        base.aux_job.update(name="compile-and-test",steps=[
            {"name":name,"number":i,"status":"completed","conclusion":"success"}
            for i,name in enumerate(("Set up job","Require successful shared module verification",
                                     "Complete job"),1)])
        base.aux_check["name"]="compile-and-test"
        self.wrapper_job=base.aux_job
        self.wrapper_check=base.aux_check
        # Shape observed in the actual Progression wrapper job 145571674667.
        self.wrapper_log=(
            '2026-12-05T06:07:18.2963080Z ##[group]Run test "$MODULE_RESULT" = success\n'
            '2026-12-05T06:07:18.2964005Z \x1b[36;1mtest "$MODULE_RESULT" = success\x1b[0m\n'
            '2026-12-05T06:07:18.3380313Z   MODULE_RESULT: success\n').encode()

    def observe(self):
        return receipt.observe_bundle(self.f.api,self.f.row,profile=self.profile,
            read_log=lambda jid:self.f.log if jid==40 else self.wrapper_log)

    def test_required_wrapper_and_module_evidence_both_observed(self):
        self.assertEqual(self.profile.required_checks,[{"context":"compile-and-test","integration_id":15368}])
        self.assertEqual(self.profile.workflow_contexts,{CONTEXT,"compile-and-test"})
        got=self.observe()
        self.assertEqual([x["context"] for x in got["receipts"]],[CONTEXT,"compile-and-test"])
        self.assertEqual({x["run_id"] for x in got["receipts"]},{20})
        snap=receipt.live(self.f.api,self.f.row,profile=self.profile)
        for items in (got["receipts"][:1],got["receipts"][1:],
                      [got["receipts"][0],dict(got["receipts"][1],run_attempt=2)],
                      [got["receipts"][0],dict(got["receipts"][1],check_suite_id=999)]):
            with self.subTest(items=items),self.assertRaises(receipt.ReceiptStop):
                receipt.validate_bundle(dict(got,receipts=items),snap,profile=self.profile)

    def test_invalid_evidence_only_and_unpaired_wrapper_fail_closed(self):
        for mutate in (
            lambda gates:gates.pop(0),
            lambda gates:gates.pop(),
            lambda gates:gates[0].update(required=True),
            lambda gates:gates[1].update(required=False),
            lambda gates:gates[0].update(required=0),
            lambda gates:gates[0].update(required_steps=STEPS[:3]),
            lambda gates:gates[1].update(workflow_id=11),
            lambda gates:gates[1].update(required_steps=["Arbitrary success"]),
            lambda gates:gates[1].update(identity_format="checkout-v1"),
        ):
            bad=copy.deepcopy(self.raw)
            mutate(bad["native_profile"]["gates"])
            with self.subTest(gates=bad["native_profile"]["gates"]),self.assertRaises(ValueError):
                profile.load(bad,self.policy,self.env)

    def test_wrapper_success_log_and_exact_native_jobs_are_mandatory(self):
        old=self.wrapper_log
        for log in (b"",old.replace(b"MODULE_RESULT: success",b"MODULE_RESULT: failure"),
                    old.replace(b'= success',b'= skipped'),
                    old+old.splitlines()[-1]+b"\n"):
            self.wrapper_log=log
            with self.subTest(log=log),self.assertRaises(receipt.ReceiptStop):
                self.observe()
        self.wrapper_log=old
        for obj,field,value in ((self.f.job,"conclusion","failure"),
                                (self.wrapper_job,"conclusion","skipped"),
                                (self.wrapper_check,"check_suite",{"id":99}),
                                (self.wrapper_job,"run_attempt",2),
                                (self.wrapper_check,"app",{"id":999})):
            previous=obj[field]
            obj[field]=value
            with self.subTest(field=field,value=value),self.assertRaises(receipt.ReceiptStop):
                self.observe()
            obj[field]=previous
        self.f.log=self.f.log.replace(self.f.tree.encode(),b"f"*40)
        with self.assertRaises(receipt.ReceiptStop):
            self.observe()

    def test_native_baseline_keeps_wrapper_enforced_and_requires_both_receipts(self):
        base=ConsumerControllerTests()
        base.setUp()
        base.cfg.update(self.raw)
        self.policy["ledger_issue"]=12
        rules=base.cfg["baseline"]["rules"][-1]["parameters"]
        rules["required_status_checks"]=self.profile.required_checks
        self.assertEqual(base.clean.validate_config(base.cfg,self.policy,profile=self.profile),base.cfg)
        for checks in ([],[{"context":CONTEXT,"integration_id":15368}],
                       self.profile.required_checks+[{"context":CONTEXT,"integration_id":15368}]):
            bad=copy.deepcopy(base.cfg)
            bad["baseline"]["rules"][-1]["parameters"]["required_status_checks"]=checks
            with self.subTest(checks=checks),self.assertRaises(ValueError):
                base.clean.validate_config(bad,self.policy,profile=self.profile)

class ScopeAwareModuleTests(unittest.TestCase):
    def scoped(self, wrapper=False):
        raw,policy,env=wrapper_config() if wrapper else config()
        g=raw["native_profile"]["gates"][0]
        g.update(identity_format=profile.SCOPE_FORMAT,required_steps=list(profile.SCOPE_COMMON),
                 allowed_skipped_steps=list(profile.SCOPE_MARKDOWN+profile.SCOPE_FULL+profile.SCOPE_POST))
        return raw,policy,env

    def test_scoped_profile_and_wrapper(self):
        for wrapper in (False,True):
            args=self.scoped(wrapper)
            p=profile.load(*args)
            self.assertEqual(p.identity_format,profile.SCOPE_FORMAT)
            for field,value in (("required_steps",list(profile.SCOPE_COMMON[:2])),
                                ("allowed_skipped_steps",[]),("context","unreviewed")):
                bad=copy.deepcopy(args)
                bad[0]["native_profile"]["gates"][0][field]=value
                with self.subTest(field=field),self.assertRaises(ValueError):
                    profile.load(*bad)

    def states(self, markdown):
        inventory=profile.SCOPE_COMMON+profile.SCOPE_MARKDOWN+profile.SCOPE_FULL
        return {n:dict(number=i,status="completed",conclusion=
                    "success" if n in profile.SCOPE_COMMON or
                    (n in profile.SCOPE_MARKDOWN)==markdown else "skipped")
                for i,n in enumerate(inventory,1)}

    def test_complete_exclusive_lanes(self):
        for markdown in (False,True):
            good=self.states(markdown)
            receipt.scoped_module_steps(good,profile.SCOPE_COMMON,"success")
            for step in profile.SCOPE_MARKDOWN+profile.SCOPE_FULL+profile.SCOPE_COMMON:
                bad=copy.deepcopy(good)
                bad[step]["conclusion"]="skipped" if bad[step]["conclusion"]=="success" else "success"
                with self.subTest(markdown=markdown,step=step),self.assertRaises(receipt.ReceiptStop):
                    receipt.scoped_module_steps(bad,profile.SCOPE_COMMON,"success")
            for step in profile.SCOPE_MARKDOWN+profile.SCOPE_FULL:
                bad=copy.deepcopy(good)
                del bad[step]
                with self.assertRaises(receipt.ReceiptStop):
                    receipt.scoped_module_steps(bad,profile.SCOPE_COMMON,"success")

    def test_three_complete_exclusive_lanes(self):
        inventory=profile.SCOPE_COMMON+profile.SCOPE_MARKDOWN+profile.SCOPE_FULL+profile.SCOPE_RESOURCE
        for lane in ("markdown","full","resource"):
            active=set(profile.SCOPE_COMMON)
            active.update(profile.SCOPE_MARKDOWN if lane=="markdown" else profile.SCOPE_FULL if lane=="full" else profile.SCOPE_FULL[:4]+profile.SCOPE_RESOURCE)
            good={n:dict(number=i,status="completed",conclusion="success" if n in active else "skipped") for i,n in enumerate(inventory,1)}
            receipt.scoped_module_steps(good,profile.SCOPE_COMMON,"success",resource=True)
            raw,policy,env=self.scoped()
            g=raw["native_profile"]["gates"][0]
            g.update(identity_format=profile.RESOURCE_SCOPE_FORMAT,allowed_skipped_steps=list(profile.SCOPE_MARKDOWN+profile.SCOPE_FULL+profile.SCOPE_RESOURCE+profile.SCOPE_POST))
            base=ConsumerReceiptTests()
            base.setUp()
            base.profile=profile.load(raw,policy,env)
            base.f.job["steps"]=[dict(s,name=n) for n,s in good.items()]
            self.assertEqual(base.observe()["context"],CONTEXT)
            for step in inventory:
                bad=copy.deepcopy(good)
                bad[step]["conclusion"]="skipped" if step in active else "success"
                with self.subTest(lane=lane,step=step),self.assertRaises(receipt.ReceiptStop):
                    receipt.scoped_module_steps(bad,profile.SCOPE_COMMON,"success",resource=True)
            for step in profile.SCOPE_RESOURCE:
                bad=copy.deepcopy(good)
                del bad[step]
                with self.assertRaises(receipt.ReceiptStop):
                    receipt.scoped_module_steps(bad,profile.SCOPE_COMMON,"success",resource=True)

    def test_exact_receipt_for_both_lanes(self):
        for markdown in (False,True):
            base=ConsumerReceiptTests()
            base.setUp()
            base.profile=profile.load(*self.scoped())
            base.f.job["steps"]=[dict(s,name=n) for n,s in self.states(markdown).items()]
            got=base.observe()
            self.assertEqual(got["context"],CONTEXT)

if __name__=="__main__":
    unittest.main()
