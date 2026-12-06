import json
from pathlib import Path
import os
import subprocess
import sys
import tempfile
import unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
import reconcile_feature_branch as r
import native_packwiz_merge as m
import reconcile_packwiz_locks as locks

class FeatureRepairTests(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        old=os.getcwd()
        os.chdir(temp.name)
        self.addCleanup(os.chdir,old)
        self.g("init","-b","main")
        self.g("config","user.name","Fixture")
        self.g("config","user.email","fixture@example.invalid")
        Path("a").write_text("a\n")
        Path("b").write_text("b\n")
        self.lock()
        self.g("add",".")
        self.g("commit","-m","base")
        self.root=self.g("rev-parse","HEAD")
        self.g("checkout","-b","feature/repair")
        Path("a").write_text("changed\n")
        self.g("commit","-am","stale locks")
        self.head=self.g("rev-parse","HEAD")
        self.g("checkout","-b","integration",self.root)
        Path("b").write_text("upstream\n")
        self.lock()
        self.g("commit","-am","upstream")
        self.base=self.g("rev-parse","HEAD")
        self.out=Path(temp.name).parent / ("receipt-"+Path(temp.name).name)
        self.out.mkdir()
        self.addCleanup(lambda: __import__("shutil").rmtree(self.out))
        self.repo="example/pack"
        self.branch="feature/repair"
        self.env={"GITHUB_REPOSITORY":self.repo,"GITHUB_EVENT_NAME":"issue_comment","GITHUB_REF":"refs/heads/main","TYR_TARGETS":'["integration"]',"TYR_PACKWIZ_TARGETS":'["integration"]',"TYR_WRITERS":'["owner"]',"TYR_PHASE":"preview","TYR_TOOLING_REF":"1"*40,"GITHUB_RUN_ID":"1","GITHUB_RUN_ATTEMPT":"1"}
        self.event={"repository":{"full_name":self.repo,"default_branch":"main"},"issue":{"number":12,"pull_request":{ "url":"fixture"}},"comment":{"user":{"login":"owner"},"author_association":"OWNER","body":""},"sender":{"login":"owner"}}
        self.remote=self.head
        self.pushes=[]
    def g(self,*a):
        return subprocess.check_output(["git",*a],text=True,stderr=subprocess.DEVNULL).strip()
    def lock(self):
        index=locks.render_index({"a":{},"b":{}},lambda p:Path(p).read_bytes())
        Path("index.toml").write_bytes(index)
        Path("pack.toml").write_text('name = "fixture"\n[index]\nfile = "index.toml"\nhash-format = "sha256"\nhash = "'+locks.digest(index)+'"\n')
    def read(self,path):
        if path=="/pulls/12":
            return {"state":"open","draft":True,"head":{"ref":self.branch,"sha":self.remote,"repo":{"full_name":self.repo}},"base":{"ref":"integration","sha":self.base,"repo":{"full_name":self.repo}}}
        if path=="/git/ref/heads/"+self.branch: return {"object":{"sha":self.remote}}
        if path=="/git/ref/heads/integration": return {"object":{"sha":self.base}}
        raise AssertionError(path)
    def push(self,repo,branch,old,new):
        self.assertEqual((repo,branch,old),(self.repo,self.branch,self.remote))
        self.assertEqual(self.g("rev-parse",new+"^"),old)
        self.pushes.append(new)
        self.remote=new
    def invoke(self,mode="refresh",tree=None):
        phase="apply" if tree else "preview"
        self.env["TYR_PHASE"]=phase
        self.event["comment"]["body"]=" ".join(["/feature-reconcile",phase,mode,self.remote,self.base]+([tree] if tree else []))
        return r.run(self.env,self.event,self.read,self.push,self.out)
    def test_draft_refresh_preview_apply_then_reconcile(self):
        p=self.invoke()
        self.assertFalse(p["published"])
        self.assertEqual(p["changed_paths"],["index.toml","pack.toml"])
        self.assertEqual(self.remote,self.head)
        self.assertEqual(m.snapshot(p["tree"],{})[0],{"a":{},"b":{}})
        a=self.invoke(tree=p["tree"])
        self.assertTrue(a["published"])
        p=self.invoke("reconcile")
        self.assertEqual(p["parents"],[self.remote,self.base])
        self.assertEqual(m.snapshot(p["tree"],{})[0],{"a":{},"b":{}})
        a=self.invoke("reconcile",p["tree"])
        self.assertTrue(a["published"])
        self.assertEqual(self.g("rev-parse",a["candidate"]+"^2"),self.base)
        self.assertEqual(len(self.pushes),2)
    def test_wrong_tree_refused(self):
        with self.assertRaisesRegex(ValueError,"reviewed tree mismatch"):
            self.invoke(tree="0"*40)
        self.assertFalse(self.pushes)
    def test_invalid_parent_requires_refresh(self):
        with self.assertRaisesRegex(ValueError,"invalid parent indexed bytes"):
            self.invoke("reconcile")
        self.assertFalse(self.pushes)
    def test_unauthorized_writer_refused(self):
        self.event["comment"]["user"]["login"]="other"
        with self.assertRaisesRegex(ValueError,"writer not authorized"):
            self.invoke()
    def test_stale_head_refused(self):
        self.event["comment"]["body"]="/feature-reconcile preview refresh "+"0"*40+" "+self.base
        with self.assertRaisesRegex(ValueError,"PR lease moved"):
            r.run(self.env,self.event,self.read,self.push,self.out)
    def test_stale_pr_base_metadata_allows_live_target(self):
        def read(path):
            p=self.read(path)
            if path=="/pulls/12":
                p["base"]["sha"]=self.root
            return p
        self.event["comment"]["body"]="/feature-reconcile preview refresh "+self.remote+" "+self.base
        result=r.run(self.env,self.event,read,self.push,self.out)
        self.assertEqual(result["base"],self.base)
        self.assertFalse(result["published"])
        self.assertFalse(self.pushes)
    def test_live_target_moved_despite_matching_pr_metadata(self):
        def read(path):
            if path=="/git/ref/heads/integration":
                return {"object":{"sha":self.root}}
            return self.read(path)
        self.event["comment"]["body"]="/feature-reconcile preview refresh "+self.remote+" "+self.base
        with self.assertRaisesRegex(ValueError,"remote lease moved"):
            r.run(self.env,self.event,read,self.push,self.out)
        self.assertFalse(self.pushes)
    def test_shared_or_foreign_head_refused(self):
        for branch,repo in [("main",self.repo),("feature/repair","other/pack")]:
            def read(path):
                p=self.read(path)
                if path=="/pulls/12":
                    p["head"]["ref"]=branch
                    p["head"]["repo"]["full_name"]=repo
                return p
            self.event["comment"]["body"]="/feature-reconcile preview refresh "+self.remote+" "+self.base
            with self.assertRaises(ValueError):
                r.run(self.env,self.event,read,self.push,self.out)
        self.assertFalse(self.pushes)
    def test_exact_experiment_requires_local_allowlist(self):
        self.branch="experiment/provider-refresh"
        with self.assertRaisesRegex(ValueError,"unapproved feature or target"):
            self.invoke()
        self.env["TYR_EXPERIMENT_REFS"]='["experiment/other"]'
        with self.assertRaisesRegex(ValueError,"unapproved feature or target"):
            self.invoke()
        self.env["TYR_EXPERIMENT_REFS"]='["experiment/provider-refresh"]'
        p=self.invoke()
        self.assertFalse(p["published"])
        self.assertEqual(p["changed_paths"],["index.toml","pack.toml"])
        a=self.invoke(tree=p["tree"])
        self.assertTrue(a["published"])
        self.assertEqual(len(self.pushes),1)
    def test_experiment_policy_rejects_wildcard_and_shared_target(self):
        for invalid in ('["experiment/*"]','["main"]','["experiment/a","experiment/a"]','"experiment/a"'):
            self.env["TYR_EXPERIMENT_REFS"]=invalid
            with self.assertRaisesRegex(ValueError,"invalid exact experiment ref policy"):
                self.invoke()
        self.env["TYR_TARGETS"]='["integration","experiment/shared"]'
        self.env["TYR_EXPERIMENT_REFS"]='["experiment/shared"]'
        with self.assertRaisesRegex(ValueError,"invalid exact experiment ref policy"):
            self.invoke()
        self.assertFalse(self.pushes)
    def test_refresh_noop(self):
        p=self.invoke()
        self.invoke(tree=p["tree"])
        p=self.invoke()
        a=self.invoke(tree=p["tree"])
        self.assertTrue(a["no_change"])
        self.assertFalse(a["published"])
        self.assertEqual(len(self.pushes),1)
    def test_missing_indexed_path_refused(self):
        self.g("checkout","feature/repair")
        self.g("rm","b")
        self.g("commit","-m","delete indexed file")
        self.remote=self.g("rev-parse","HEAD")
        with self.assertRaisesRegex(ValueError,"missing or not regular"):
            self.invoke()

if __name__=="__main__": unittest.main()
