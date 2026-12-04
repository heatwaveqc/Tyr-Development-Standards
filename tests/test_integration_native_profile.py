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
         "native_profile":{"repository_id":123456,"workflow":"module-ci.yml",
                           "workflow_id":10,"context":CONTEXT,"app_id":15368,
                           "required_steps":list(STEPS),"identity_format":"module-commit-v1"}}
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
            bad["native_profile"][field]=value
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

if __name__=="__main__":
    unittest.main()
