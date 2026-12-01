import contextlib
import hashlib
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import tomllib
import unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
import native_packwiz_merge as m
import reconcile_packwiz_locks as locks
import prepare_integration_candidate as helper

class NativePackwizTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        old=os.getcwd()
        os.chdir(self.tmp.name)
        self.addCleanup(os.chdir,old)
        self.g("init","-b","main");self.g("config","user.name","Fixture");self.g("config","user.email","fixture@example.invalid")
        Path("a").write_bytes(b"a\n");Path("b").write_bytes(b"b\n")
        self.lock({"a":{},"b":{}})
        self.g("add",".");self.g("commit","-m","base");self.base=self.g("rev-parse","HEAD")
    def g(self,*a):return subprocess.check_output(["git",*a],text=True,stderr=subprocess.DEVNULL).strip()
    def lock(self,entries):
        data=locks.render_index(entries,lambda p:Path(p).read_bytes())
        Path("index.toml").write_bytes(data)
        Path("pack.toml").write_text('name = "fixture"\n[index]\nfile = "index.toml"\nhash-format = "sha256"\nhash = "'+locks.digest(data)+'"\n')
    def branch(self,name,change):
        self.g("checkout","-b",name,self.base);change();self.g("add","-A");self.g("commit","-m",name);return self.g("rev-parse","HEAD")
    def pair(self):
        def left():
            Path("a").write_bytes(b"changed a\n");Path("c").write_bytes(b"\x00\x01");self.lock({"a":{},"b":{},"c":{"metafile":True}})
        def right():
            Path("b").unlink();Path("d").write_bytes(b"d\n");self.lock({"a":{},"d":{"preserve":True}})
        return self.branch("left",left),self.branch("right",right)
    def test_real_lock_conflicts(self):
        l,r=self.pair()
        before=self.g("rev-parse","HEAD")
        tree,report=m.relock(l,r)
        self.assertIn("pack.toml",report["lock_conflicts"])
        self.assertEqual(m.snapshot(tree,{})[0],{"a":{},"c":{"metafile":True},"d":{"preserve":True}})
        self.assertEqual(report["added_vs_left"],["d"]);self.assertEqual(report["removed_vs_left"],["b"])
        self.assertEqual(self.g("rev-parse","HEAD"),before);self.assertEqual(self.g("status","--porcelain"),"")
        self.assertEqual(self.g("rev-parse",tree+":c"),self.g("rev-parse",l+":c"))
        self.assertEqual(tree,m.relock(r,l)[0])
    def test_actual_source_conflict(self):
        def change(value):
            Path("a").write_text(value);self.lock({"a":{},"b":{}})
        l=self.branch("left",lambda:change("left\n"));r=self.branch("right",lambda:change("right\n"))
        with self.assertRaisesRegex(ValueError,"non-lock conflict"):m.relock(l,r)
    def test_semantic_metadata_conflict(self):
        l=self.branch("left",lambda:self.lock({"a":{"preserve":True},"b":{}}))
        r=self.branch("right",lambda:self.lock({"a":{"metafile":True},"b":{}}))
        with self.assertRaisesRegex(ValueError,"semantic conflict"):m.relock(l,r)
    def test_invalid_parent_bytes(self):
        l=self.branch("left",lambda:Path("a").write_text("bad\n"))
        r=self.branch("right",lambda:Path("unindexed").write_text("new\n"))
        with self.assertRaisesRegex(ValueError,"invalid parent indexed bytes"):m.relock(l,r)
    def test_pack_setting_conflict(self):
        def edit(value):
            p=Path("pack.toml");p.write_text(p.read_text().replace('"fixture"','"'+value+'"'))
        l=self.branch("left",lambda:edit("left"));r=self.branch("right",lambda:edit("right"))
        with self.assertRaisesRegex(ValueError,"semantic conflict"):m.relock(l,r)
    def test_helper_route(self):
        l,r=self.pair()
        self.g("update-ref","refs/remotes/origin/test/full-integration",l)
        self.g("branch","feature/relock",r)
        result=helper.prepare("test/full-integration",l,[(12,r)],"reconcile","feature/relock",targets={"test/full-integration"},packwiz_targets={"test/full-integration"})
        self.assertIn("packwiz",result["members"][0])
        self.assertEqual(m.snapshot(result["candidate"],{})[0],{"a":{},"c":{"metafile":True},"d":{"preserve":True}})
        self.assertEqual(self.g("rev-parse","feature/relock"),r)
        self.assertEqual(self.g("status","--porcelain"),"")

if __name__=="__main__":unittest.main()
