import contextlib
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
import prepare_integration_candidate as m

class GitCandidateTests(unittest.TestCase):
    def test_native_batch_and_reconcile(self):
        with tempfile.TemporaryDirectory() as tmp, contextlib.chdir(tmp):
            g=lambda *a:m.git(*a).stdout.strip()
            g("init","-b","main",targets={"dev/progression"});g("config","user.name","Fixture");g("config","user.email","fixture@example.invalid")
            Path("base.txt").write_text("base");g("add",".");g("commit","-m","base")
            base=g("rev-parse","HEAD")
            g("update-ref","refs/remotes/origin/dev/progression",base)
            g("checkout","-b","feature/a",targets={"dev/progression"});Path("a.bin").write_bytes(b"\x00\x01");g("add",".");g("commit","-m","a");a=g("rev-parse","HEAD")
            g("checkout","-b","feature/b",base);Path("b.txt").write_text("b");g("add",".");g("commit","-m","b");b=g("rev-parse","HEAD")
            g("checkout","main")
            out=m.prepare("dev/progression",base,[(1,a),(2,b)],"batch","integration/candidate/test",targets={"dev/progression"})
            self.assertTrue(m.ancestor(a,out["candidate"]))
            self.assertTrue(m.ancestor(b,out["candidate"]))
            self.assertEqual(g("show",out["candidate"]+":b.txt"),"b")
            self.assertEqual(g("rev-parse","HEAD"),base)
            self.assertEqual(g("branch","--list","integration/candidate/test",targets={"dev/progression"}),"")
            self.assertEqual(g("status","--porcelain"),"")
            # Binary objects survive native tree construction.
            self.assertEqual(g("rev-parse",a+":a.bin"),g("rev-parse",out["candidate"]+":a.bin"))
            g("update-ref","refs/remotes/origin/dev/progression",b)
            rec=m.prepare("dev/progression",b,[(1,a)],"reconcile","feature/a",targets={"dev/progression"})
            self.assertEqual(rec["members"][0]["parents"],[a,b])
            self.assertEqual(g("rev-parse","feature/a",targets={"dev/progression"}),a)
            with self.assertRaises(ValueError):m.prepare("dev/progression",base,[(1,a)],"reconcile","feature/a",targets={"dev/progression"})
            with self.assertRaises(ValueError):m.prepare("dev/progression",b,[(1,a)],"reconcile","main")
    def test_conflict(self):
        with tempfile.TemporaryDirectory() as tmp, contextlib.chdir(tmp):
            g=lambda *a:m.git(*a).stdout.strip()
            g("init","-b","main");g("config","user.name","Fixture");g("config","user.email","fixture@example.invalid")
            Path("x").write_text("base");g("add",".");g("commit","-m","base");base=g("rev-parse","HEAD")
            g("checkout","-b","feature/a",targets={"dev/progression"});Path("x").write_text("a");g("commit","-am","a");a=g("rev-parse","HEAD")
            g("checkout","main");Path("x").write_text("b");g("commit","-am","b");b=g("rev-parse","HEAD")
            g("update-ref","refs/remotes/origin/dev/progression",b)
            with self.assertRaisesRegex(ValueError,"non-clean merge"):m.prepare("dev/progression",b,[(1,a)],"reconcile","feature/a",targets={"dev/progression"})
            self.assertEqual(g("rev-parse","feature/a",targets={"dev/progression"}),a)
            self.assertEqual(g("status","--porcelain"),"")

if __name__=="__main__":unittest.main()
