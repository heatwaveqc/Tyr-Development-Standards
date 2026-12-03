import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
import integration_clean_advance as m

class AdvanceTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.work=Path(self.temp.name)/"work"
        self.store=Path(self.temp.name)/"store.git"
        self.work.mkdir()
        self.g("init","-q","-b","main")
        self.g("config","user.name","fixture")
        self.g("config","user.email","fixture@example.invalid")
        self.write("feature.txt","original\n")
        self.write("target.txt","original\n")
        self.write("remove.txt","remove\n")
        self.g("add",".");self.g("commit","-qm","base")
        self.base=self.g("rev-parse","HEAD")
        self.g("checkout","-qb","feature/test")
        self.write("feature.txt","reviewed\n")
        self.g("rm","-q","remove.txt")
        self.write("new.txt","new\n")
        self.g("add",".");self.g("commit","-qm","feature")
        self.head=self.g("rev-parse","HEAD")
        tree=self.g("rev-parse","HEAD^{tree}")
        candidate=self.g("commit-tree",tree,"-p",self.base,"-p",self.head,"-m","candidate")
        self.g("update-ref","refs/heads/integration/candidate/test",candidate)
        self.g("checkout","-q","main")
        self.write("target.txt","advanced\n")
        self.g("add",".");self.g("commit","-qm","target")
        self.new=self.g("rev-parse","HEAD")
        self.clone()
        self.allowed=["feature.txt","remove.txt","new.txt"]
        self.snapshot={"repository":"owner/repo","target":"main","pr":5,
            "head":self.head,"base":self.base,"candidate":candidate,"tree":tree,
            "scope":"1"*64,"paths":m.digest(sorted(self.allowed)),"policy":"2"*64}
        self.binding=m.grant_binding(self.store,self.snapshot,"feature/test",self.allowed)
    def g(self,*args):
        return subprocess.check_output(["git","-C",str(self.work),*args],stderr=subprocess.PIPE,text=True).strip()
    def write(self,path,content):
        p=self.work/path
        p.parent.mkdir(parents=True,exist_ok=True)
        p.write_text(content)
    def clone(self):
        if self.store.exists():
            self.g("push",str(self.store),"main","feature/test")
        else:
            subprocess.run(["git","clone","-q","--bare",str(self.work),str(self.store)],check=True)
    def prepare(self,base=None,queued=None):
        return m.prepare(self.store,self.binding,base or self.new,self.allowed,queued or [])
    def advance(self,path,value):
        self.write(path,value)
        self.g("add",".");self.g("commit","-qm","advance")
        self.new=self.g("rev-parse","HEAD")
        self.clone()
    def test_clean_native_tree_and_exact_delta(self):
        before=m.git(self.store,"show-ref")
        proof=self.prepare()
        derived=m.create_object(self.store,proof,self.allowed,[])
        result=m.verify_derived(self.store,proof,derived,self.allowed,[])
        self.assertTrue(result["fresh_ci_required"])
        self.assertEqual(result["original_head"],self.head)
        self.assertEqual(m.raw_delta(self.store,self.new,derived),m.raw_delta(self.store,self.base,self.head))
        self.assertEqual(m.git(self.store,"show-ref"),before)
    def test_same_file_even_clean_edits_stop(self):
        self.advance("feature.txt","original\nother line\n")
        with self.assertRaisesRegex(ValueError,"overlapping intervening"):
            self.prepare()
    def test_reverted_target_edit_still_overlaps(self):
        self.advance("feature.txt","temporary\n")
        self.advance("feature.txt","original\n")
        with self.assertRaisesRegex(ValueError,"overlapping intervening"):
            self.prepare()
    def test_queued_rename_or_directory_overlap(self):
        for path in ("new.txt","new.txt/child","remove.txt"):
            with self.assertRaisesRegex(ValueError,"overlapping queued"):
                self.prepare(queued=[path])
    def test_changed_mode_is_part_of_delta(self):
        self.g("checkout","-q","feature/test")
        self.g("update-index","--chmod=+x","feature.txt")
        self.g("commit","-qm","mode change")
        self.clone()
        changed=self.g("rev-parse","HEAD")
        delta=m.raw_delta(self.store,self.base,changed)
        self.assertEqual(delta["feature.txt"][1],"100755")
        self.assertNotEqual(m.digest(delta),self.binding["advance"]["delta"])
    def test_original_head_and_reviewed_paths_bound(self):
        with self.assertRaises(ValueError):
            m.grant_binding(self.store,dict(self.snapshot,paths="0"*64),"feature/test",self.allowed)
        with self.assertRaises(ValueError):
            m.grant_binding(self.store,self.snapshot,"main",self.allowed)
        with self.assertRaises(ValueError):
            m.grant_binding(self.store,self.snapshot,"feature/test",["new.txt"])
    def test_explicit_grant_reuses_existing_authentication(self):
        with patch.object(m.control,"authorization",return_value={"review_id":1}) as auth:
            self.assertEqual(m.authorize(None,self.binding,{},[42],None),{"review_id":1})
            self.assertEqual(auth.call_args.args[1],self.binding)
            with self.assertRaises(ValueError):
                m.authorize(None,self.snapshot,{},[42],None)
        modified=dict(self.binding,advance=dict(self.binding["advance"],max_advances=2))
        with self.assertRaises(ValueError):
            m.prepare(self.store,modified,self.new,self.allowed,[])
    def test_target_must_advance_from_original_base(self):
        for base in (self.base,self.head):
            with self.assertRaises(ValueError):
                self.prepare(base=base)
    def test_derived_identity_rejects_arbitrary_or_changed_commit(self):
        proof=self.prepare()
        with self.assertRaises(ValueError):
            m.verify_derived(self.store,proof,self.head,self.allowed,[])
        with self.assertRaises(ValueError):
            m.create_object(self.store,dict(proof,tree="0"*40),self.allowed,[])
    def test_recheck_queued_overlap_on_derived_head(self):
        proof=self.prepare()
        derived=m.create_object(self.store,proof,self.allowed,[])
        with self.assertRaises(ValueError):
            m.verify_derived(self.store,proof,derived,self.allowed,["new.txt"])
    def test_custom_merge_driver_refused(self):
        subprocess.run(["git","--git-dir="+str(self.store),"config","merge.bad.driver","false"],check=True)
        with self.assertRaisesRegex(ValueError,"untrusted local Git configuration"):
            self.prepare()
    def test_file_directory_collision(self):
        self.advance("new.txt/child","directory collision\n")
        with self.assertRaisesRegex(ValueError,"overlapping intervening"):
            self.prepare()

if __name__=="__main__":
    unittest.main()
