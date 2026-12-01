import os
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
import select_integration_candidate as c

class CandidateTests(unittest.TestCase):
    def setUp(self):
        fixture=patch.object(c,"TARGETS",["dev/progression"]);fixture.start();self.addCleanup(fixture.stop)
        self.base="a"*40;self.head="b"*40;self.merge="c"*40;self.tree="d"*40
        self.repo="owner/repo"
        self.pr={"state":"open","draft":False,"mergeable":True,"head":{"sha":self.head,"repo":{"full_name":self.repo}},"base":{"ref":"dev/progression"},"merge_commit_sha":self.merge}
    def mock_api(self,path):
        if "/git/ref/heads/" in path: return {"object":{"sha":self.base}}
        if "/pulls/" in path: return self.pr
        if "/git/commits/" in path: return {"parents":[{"sha":self.base},{"sha":self.head}],"tree":{"sha":self.tree}}
        raise AssertionError(path)
    def test_exact_snapshot(self):
        with patch.dict(os.environ,GITHUB_REPOSITORY=self.repo),patch.object(c,"api",side_effect=self.mock_api):
            s=c.snapshot("dev/progression",12)
            self.assertEqual((s["base"],s["head"],s["candidate"],s["tree"],s["ref"]),(self.base,self.head,self.merge,self.tree,"refs/pull/12/merge"))
            self.assertEqual(c.snapshot("dev/progression",0)["candidate"],self.base)
            self.pr["draft"]=True
            with self.assertRaises(ValueError): c.snapshot("dev/progression",12)
            self.pr["draft"]=False;self.pr["mergeable"]=None
            with self.assertRaises(ValueError): c.snapshot("dev/progression",12)
            self.pr["mergeable"]=True;self.pr["head"]["repo"]["full_name"]="fork/repo"
            with self.assertRaises(ValueError): c.snapshot("dev/progression",12)
    def test_stale_merge(self):
        def stale(path):
            if "/git/commits/" in path:
                return {"parents":[{"sha":"e"*40},{"sha":self.head}],"tree":{"sha":self.tree}}
            return self.mock_api(path)
        with patch.dict(os.environ,GITHUB_REPOSITORY=self.repo),patch.object(c,"api",side_effect=stale):
            with self.assertRaisesRegex(ValueError,"stale"): c.snapshot("dev/progression",12)
    def test_automatic_selection(self):
        baseline={"target":"dev/progression","key":"baseline"}
        proposal={"base":self.base,"head":self.head,"candidate":self.merge,"key":"new"}
        row={"pr":12,"target":"dev/progression","draft":False,"handoff":{},"head":self.head,"candidate":{"base":self.base,"sha":self.merge},"reasons":[]}
        data={"schema":1,"read_only":True,"rows":[row]}
        def snapshot(target,n):
            return proposal if n else baseline
        with patch.object(c,"snapshot",side_effect=snapshot),patch.object(c,"attempted",side_effect=lambda key:key=="baseline"),patch.object(c,"ordinary_covers",return_value=False):
            self.assertIsNone(c.pick(data))
            row["handoff"]={"schema":1}
            self.assertEqual(c.pick(data),proposal)
            with patch.object(c,"ordinary_covers",return_value=True):
                self.assertIsNone(c.pick(data))
            row["reasons"]=["dependency not merged"]
            self.assertIsNone(c.pick(data))
            row["reasons"]=["shared paths require semantic review"]
            self.assertEqual(c.pick(data),proposal)
            row["candidate"]["base"]="e"*40
            self.assertIsNone(c.pick(data))
if __name__=="__main__":unittest.main()
