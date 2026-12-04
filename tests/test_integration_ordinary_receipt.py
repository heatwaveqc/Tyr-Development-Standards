import copy
import sys
import unittest
from pathlib import Path

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
import integration_ordinary_receipt as m
import integration_transaction as tx

class API:
    def __init__(self,responses):
        self.root="https://api.github.com/repos/"+m.REPO
        self.responses=responses
    def get(self,path):
        value=self.responses[path]
        if isinstance(value,Exception):
            raise value
        return copy.deepcopy(value)
    def pages(self,path,key=None):
        return self.get(path)

class OrdinaryReceiptTests(unittest.TestCase):
    def setUp(self):
        self.base,self.head,self.candidate,self.tree,self.blob=("a"*40,"b"*40,"c"*40,"d"*40,"e"*40)
        self.row={"pr":7,"target":"main","head":self.head,"candidate":{
            "base":self.base,"sha":self.candidate,"tree":self.tree},"paths":["docs/example.md"]}
        repo={"full_name":m.REPO}
        self.pr={"number":7,"state":"open","draft":False,"mergeable":True,
                 "base":{"repo":repo,"ref":"main","sha":self.base},
                 "head":{"repo":repo,"sha":self.head},"merge_commit_sha":self.candidate,"changed_files":1}
        self.ref={"object":{"sha":self.base}}
        self.commit={"sha":self.candidate,"tree":{"sha":self.tree},
                     "parents":[{"sha":self.base},{"sha":self.head}]}
        self.files=[{"filename":"docs/example.md","status":"modified"}]
        self.workflow={"id":10,"path":m.PATH,"state":"active"}
        self.run={"id":20,"workflow_id":10,"path":m.PATH,"event":"pull_request",
                  "head_sha":self.head,"repository":repo,"head_repository":repo,
                  "status":"completed","conclusion":"success","run_attempt":1,
                  "check_suite_id":30,"pull_requests":[]}
        self.runs={"total_count":1,"workflow_runs":[self.run]}
        steps=[{"name":n,"number":i,"status":"completed",
                "conclusion":"skipped" if n in m.LIBRARY_STEPS else "success"}
               for i,n in enumerate((*m.CORE_STEPS,*m.LIBRARY_STEPS,m.FINAL_STEP),1)]
        self.job={"id":40,"run_id":20,"run_attempt":1,"head_sha":self.head,
                  "name":m.CONTEXT,"status":"completed","conclusion":"success",
                  "check_run_url":"https://api.github.com/repos/"+m.REPO+"/check-runs/40",
                  "steps":steps}
        self.jobs={"total_count":1,"jobs":[self.job]}
        self.check={"id":40,"name":m.CONTEXT,"app":{"id":m.APP_ID},
                    "head_sha":self.head,"check_suite":{"id":30},
                    "details_url":f"https://github.com/{m.REPO}/actions/runs/20/job/40",
                    "status":"completed","conclusion":"success"}
        self.checks=[self.check]
        self.run_path="/actions/workflows/"+m.WORKFLOW+"/runs?event=pull_request&head_sha="+self.head+"&per_page=100"
        self.check_path="/commits/"+self.head+"/check-runs?filter=all"
        self.job_path="/actions/runs/20/attempts/1/jobs?per_page=100"
        self.responses={"/pulls/7":self.pr,"/git/ref/heads/main":self.ref,
                        "/git/commits/"+self.candidate:self.commit,"/pulls/7/files":self.files,
                        "/actions/workflows/"+m.WORKFLOW:self.workflow,
                        self.run_path:self.runs,"/actions/runs/20":self.run,
                        self.job_path:self.jobs,self.check_path:self.checks}
        for ref in (self.base,self.head,self.candidate):
            self.responses["/contents/"+m.PATH+"?ref="+ref]={"sha":self.blob}
        self.api=API(self.responses)
        self.log=(f"HEAD is now at {self.candidate[:7]} Merge {self.head} into {self.base}\n"
                  f"[command]git log -1 --format=%H\n{self.candidate}\n"
                  f"candidate={self.candidate} base={self.base} head={self.head} tree={self.tree}\n").encode()
    def observe(self):
        return m.observe(self.api,self.row,workflow_blob=self.blob,read_log=lambda jid:self.log)
    def blocked(self):
        with self.assertRaises(m.ReceiptStop):
            self.observe()
    def placeholder_fixture(self):
        branch="feature/test"
        repo={"full_name":m.REPO,"id":1469500330}
        actor={"id":41898282,"login":"github-actions[bot]","type":"Bot"}
        self.pr.update(id=5652034259)
        self.pr["head"].update(ref=branch,repo=repo)
        self.pr["base"].update(repo=repo)
        self.row["branch"]=branch
        self.run.update(conclusion="action_required",head_branch=branch,
                        actor=actor,triggering_actor=copy.deepcopy(actor),
                        repository=repo,head_repository=repo,
                        head_commit={"id":self.head,"tree_id":self.tree},
                        pull_requests=[{"id":self.pr["id"],"number":7,
                                        "head":{"ref":branch,"sha":self.head,"repo":{"id":repo["id"]}},
                                        "base":{"ref":"main","sha":self.base,"repo":{"id":repo["id"]}}}])
        self.responses[""]=dict(repo,default_branch="main")
        self.responses[self.job_path]={"total_count":0,"jobs":[]}
        self.responses["/actions/runs/20/jobs?per_page=100"]={"total_count":0,"jobs":[]}
        for sha in (self.head,self.candidate):
            self.responses["/commits/"+sha+"/check-runs?filter=all&per_page=100"]={
                "total_count":0,"check_runs":[]}
        snap=m.live(self.api,self.row)
        snap["branch"]=branch
        return snap

    def test_exact_never_started_bot_placeholder_is_not_ci_receipt(self):
        snap=self.placeholder_fixture()
        result=m.approval_placeholder(self.api,snap,10,[self.run])
        self.assertEqual(result,{"run_id":20,"check_suite_id":30,"head":self.head,
                                 "base":self.base,"candidate":self.candidate,"tree":self.tree})
        self.blocked()

    def test_placeholder_refuses_other_actor_run_or_candidate(self):
        snap=self.placeholder_fixture()
        for key,value in (("actor",{"id":22598785,"login":"heatwaveqc","type":"User"}),
                          ("triggering_actor",{"id":41898282,"login":"wrong","type":"Bot"}),
                          ("event","workflow_dispatch"),("run_attempt",2),
                          ("conclusion","failure"),("status","queued"),
                          ("head_branch","feature/other"),("pull_requests",[]),
                          ("head_commit",{"id":self.head,"tree_id":"f"*40})):
            with self.subTest(key=key):
                old=self.run[key]
                self.run[key]=value
                with self.assertRaises(m.ReceiptStop):
                    m.approval_placeholder(self.api,snap,10,[self.run])
                self.run[key]=old
        with self.assertRaises(m.ReceiptStop):
            m.approval_placeholder(self.api,snap,10,[self.run,dict(self.run,id=21)])
        with self.assertRaises(m.ReceiptStop):
            m.approval_placeholder(self.api,snap,10,[dict(self.run,check_suite_id=99)])
        self.pr["merge_commit_sha"]="f"*40
        with self.assertRaises(m.ReceiptStop):
            m.approval_placeholder(self.api,snap,10,[self.run])

    def test_placeholder_refuses_any_jobs_or_checks_or_ambiguous_counts(self):
        snap=self.placeholder_fixture()
        for path,key in ((self.job_path,"jobs"),("/actions/runs/20/jobs?per_page=100","jobs"),
                         ("/commits/"+self.head+"/check-runs?filter=all&per_page=100","check_runs"),
                         ("/commits/"+self.candidate+"/check-runs?filter=all&per_page=100","check_runs")):
            for data in ({"total_count":1,key:[{"id":99}]},{"total_count":1,key:[]},
                         {"total_count":False,key:[]}, {"total_count":0,key:[{"id":99}]}):
                with self.subTest(path=path,data=data):
                    self.responses[path]=data
                    with self.assertRaises(m.ReceiptStop):
                        m.approval_placeholder(self.api,snap,10,[self.run])
            self.responses[path]={"total_count":0,key:[]}

    def test_native_head_check_exact_candidate_receipt(self):
        receipt=self.observe()
        self.assertEqual(receipt["kind"],"ordinary-pr")
        self.assertEqual(receipt["job_id"],40)
        self.assertEqual(receipt["candidate"],self.candidate)
        self.assertEqual(receipt["head"],self.head)
        self.assertNotIn("artifact_id",receipt)
    def test_changed_base_or_parents(self):
        self.ref["object"]["sha"]="f"*40
        self.blocked()
        self.ref["object"]["sha"]=self.base
        self.commit["parents"].reverse()
        self.blocked()
    def test_workflow_blob_changed(self):
        self.responses["/contents/"+m.PATH+"?ref="+self.candidate]["sha"]="f"*40
        self.blocked()
    def test_latest_run_failed_never_fallback(self):
        self.runs["workflow_runs"].append(dict(self.run,id=21,conclusion="failure"))
        self.runs["total_count"]=2
        self.responses["/actions/runs/21"]=self.runs["workflow_runs"][-1]
        self.blocked()
    def test_missing_or_truncated_run_inventory(self):
        self.runs["total_count"]=2
        self.blocked()
    def test_run_pr_binding_when_available(self):
        self.run["pull_requests"]=[{"number":8,"head":{"sha":self.head},"base":{"sha":self.base}}]
        self.blocked()
        self.run["pull_requests"][0]["number"]=7
        self.assertEqual(self.observe()["run_id"],20)
    def test_attempt_job_and_suite_identity(self):
        for obj,key,value in ((self.job,"run_attempt",2),(self.job,"head_sha",self.candidate),
                              (self.check,"check_suite",{"id":99}),(self.check,"app",{"id":999}),
                              (self.check,"details_url","https://github.com/other/repo")):
            old=obj[key]
            obj[key]=value
            self.blocked()
            obj[key]=old
    def test_required_step_failed_or_skipped(self):
        step=self.job["steps"][0]
        for result in ("failure","skipped","cancelled"):
            step["conclusion"]=result
            self.blocked()
        step["conclusion"]="success"
        self.job["steps"].pop()
        self.blocked()
    def test_library_path_requires_gradle(self):
        self.files[0]["filename"]="libraries/tyr-library/src/A.java"
        self.row["paths"]=[self.files[0]["filename"]]
        self.blocked()
        for s in self.job["steps"]:
            if s["name"] in m.LIBRARY_STEPS:
                s["conclusion"]="success"
        self.assertEqual(self.observe()["kind"],"ordinary-pr")
    def test_checkout_and_tree_log_required(self):
        original=self.log
        self.log=original.replace(self.candidate.encode(),self.head.encode())
        self.blocked()
        self.log=original.replace(self.tree.encode(),b"f"*40)
        self.blocked()
        self.log=original+original.splitlines()[-1]+b"\n"
        self.blocked()
    def test_newer_native_check_blocks(self):
        self.checks.append(dict(self.check,id=41,status="queued",conclusion=None))
        self.blocked()
    def test_recheck_detects_moved_job(self):
        original=self.api.get
        count=0
        def get(path):
            nonlocal count
            value=original(path)
            if path==self.job_path:
                count+=1
                if count==2:
                    value["jobs"][0]["conclusion"]="cancelled"
            return value
        self.api.get=get
        self.blocked()
    def test_dispatch_run_native_association_and_exact_log_marker(self):
        self.row["branch"]="feature/test"
        self.pr["head"]["ref"]="feature/test"
        path=self.run_path.replace("event=pull_request","event=workflow_dispatch")
        dispatch=dict(self.run,id=21,event="workflow_dispatch",head_branch="feature/test")
        self.responses[path]={"total_count":1,"workflow_runs":[dispatch]}
        self.responses["/actions/runs/21"]=dispatch
        self.responses["/actions/runs/21/attempts/1/jobs?per_page=100"]=self.jobs
        self.job["run_id"]=21
        self.check["details_url"]=f"https://github.com/{m.REPO}/actions/runs/21/job/40"
        self.log+=b"dispatch-pr=7\n"
        def observe():
            return m.observe(self.api,self.row,workflow_blob=self.blob,read_log=lambda jid:self.log,
                             allow_dispatch=True)
        self.assertEqual(observe()["run_id"],21)
        self.log=self.log.replace(b"dispatch-pr=7",b"dispatch-pr=8")
        with self.assertRaises(m.ReceiptStop):
            observe()
        self.log=self.log.replace(b"dispatch-pr=8",b"dispatch-pr=7")
        dispatch["head_branch"]="feature/other"
        with self.assertRaises(m.ReceiptStop):
            observe()
        dispatch["head_branch"]="feature/test"
        dispatch["conclusion"]="failure"
        with self.assertRaises(m.ReceiptStop):
            observe()

    def failure(self):
        return m.observe_failure(self.api,self.row,workflow_blob=self.blob,read_log=lambda _:self.log)
    def set_failure(self):
        self.run["conclusion"]=self.job["conclusion"]=self.check["conclusion"]="failure"
        self.job["steps"][4]["conclusion"]="failure"
        for step in self.job["steps"][5:]:
            step["conclusion"]="skipped"
    def test_exact_negative_evidence_is_not_positive_receipt(self):
        self.set_failure()
        failure=self.failure()
        self.assertEqual(failure["kind"],"ordinary-pr-failure")
        self.assertEqual(failure["candidate"],self.candidate)
        self.blocked()
        with self.assertRaises(m.ReceiptStop):
            m.validate_receipt(failure,{"repository":m.REPO,"target":"main"})
    def test_negative_evidence_rejects_wrong_checkout_check_or_step(self):
        self.set_failure()
        for obj,key,value in ((self.job["steps"][1],"conclusion","failure"),
                              (self.job["steps"][4],"conclusion","skipped"),
                              (self.check,"conclusion","success"),
                              (self.check,"app",{"id":999}),
                              (self.run,"conclusion","cancelled")):
            old=obj[key]
            obj[key]=value
            with self.assertRaises(m.ReceiptStop):
                self.failure()
            obj[key]=old
        self.log=self.log.replace(self.tree.encode(),b"f"*40)
        with self.assertRaises(m.ReceiptStop):
            self.failure()
    def test_negative_evidence_rejects_newer_run(self):
        self.set_failure()
        self.runs["workflow_runs"].append(dict(self.run,id=21,conclusion="success"))
        self.runs["total_count"]=2
        self.responses["/actions/runs/21"]=self.runs["workflow_runs"][-1]
        with self.assertRaises(m.ReceiptStop):
            self.failure()

    def test_reducer_receipt_binding_and_legacy_contract(self):
        receipt=self.observe()
        snap={"repository":m.REPO,"target":"main","pr":7,"head":self.head,
              "base":self.base,"candidate":self.candidate,"tree":self.tree,
              "scope":"1"*64,"paths":"2"*64,"policy":"3"*64}
        auth={"review_id":5,"integrator_id":42,"binding":snap,"expires":"2026-12-03T18:00:00Z"}
        value=tx.reservation(auth,snap,receipt,"#48",[])
        self.assertEqual(value["receipt"],receipt)
        ident=tx.transaction_id(value)
        now="2026-12-03T16:00:00Z"
        event=tx.propose([],m.REPO,"main","reserve",ident,value,now,"0"*64)
        view=tx.fold([event],m.REPO,"main")
        self.assertEqual(view["records"][ident]["reservation"]["receipt"],receipt)
        for key in ("head","base","candidate","tree"):
            with self.assertRaises(ValueError):
                tx.reservation(auth,snap,dict(receipt,**{key:"f"*40}),"#48",[])
        legacy={"run_id":1,"run_attempt":1,"artifact_id":2}
        self.assertEqual(tx.reservation(auth,snap,legacy,"#48",[])["receipt"],legacy)

if __name__=="__main__":
    unittest.main()
