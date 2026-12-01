import contextlib
import io
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
import reconcile_packwiz_locks as m

def pack(index,version="1"):
    return ('name = "Fixture"\nversion = "'+version+'"\n\n[index]\nfile = "index.toml"\nhash-format = "sha256"\nhash = "'+m.digest(index)+'"\n\n[versions]\nminecraft = "1.21.1"\n').encode()

class LockTests(unittest.TestCase):
    def test_semantic_conflicts(self):
        self.assertEqual(m.merge_index({"a":{}},{"a":{},"b":{}},{"c":{}}),{"b":{},"c":{}})
        with self.assertRaises(ValueError): m.merge_index({"a":{}},{},{"a":{"metafile":True}})
        with self.assertRaises(ValueError): m.merge_pack(pack(b"a"),pack(b"b","2"),pack(b"c","3"))
    def test_index_roundtrip_and_pack(self):
        idx=m.render_index({"a":{},"mods/b.pw.toml":{"metafile":True}},lambda _:b"new")
        self.assertEqual(m.read_index(idx),{"a":{},"mods/b.pw.toml":{"metafile":True}})
        p=m.render_pack(pack(b"old"),idx)
        self.assertEqual(m.read_pack(p)["index"]["hash"],m.digest(idx))
        self.assertEqual(m.pack_intent(p),m.pack_intent(pack(b"old")))
        for name in ("../evil","/absolute","a/../x","a\\b","index.toml"):
            with self.assertRaises(ValueError): m.valid_path(name)
    def test_real_conflicting_locks(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp).resolve()
            def git(*args):
                return m.git(root,*args)
            def commit(msg):
                git("add","-A");git("commit","-m",msg)
            def relock(paths):
                idx=m.render_index({x:{} for x in paths},lambda x:(root/x).read_bytes())
                (root/"index.toml").write_bytes(idx)
                (root/"pack.toml").write_bytes(pack(idx))
            git("init","-b","main");git("config","user.name","test");git("config","user.email","test@example.invalid")
            (root/"a").write_bytes(b"a");(root/"b").write_bytes(b"b")
            relock(["a","b"]);commit("base")
            git("checkout","-b","feature")
            (root/"a").write_bytes(b"new a");(root/"c").write_bytes(b"c")
            relock(["a","b","c"]);commit("feature")
            git("checkout","main");(root/"b").write_bytes(b"new b")
            (root/"d").write_bytes(b"d");relock(["a","b","d"]);commit("main")
            result=subprocess.run(["git","merge","--no-commit","feature"],cwd=root,capture_output=True)
            self.assertNotEqual(result.returncode,0)
            before=(root/"index.toml").read_bytes()
            (root/"untracked").write_bytes(b"not approved")
            with contextlib.redirect_stdout(io.StringIO()):
                candidate=m.prepare(root,True)
            self.assertEqual((root/"index.toml").read_bytes(),before)
            self.assertEqual(set(m.read_index(candidate["index.toml"])),{"a","b","c","d"})
            self.assertNotIn("untracked",m.read_index(candidate["index.toml"]))
            m.write_locks(root,candidate)
            git("add","index.toml","pack.toml")
            self.assertFalse(git("diff","--name-only","--diff-filter=U").strip())
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(candidate,m.prepare(root,False))
            (root/"a").write_bytes(b"not reviewed")
            with self.assertRaises(ValueError): m.prepare(root,False)

if __name__=="__main__": unittest.main()
