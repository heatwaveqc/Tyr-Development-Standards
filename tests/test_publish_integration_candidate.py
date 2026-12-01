import json
import sys
import unittest
from unittest.mock import patch
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
import publish_integration_candidate as p
class PublicationTests(unittest.TestCase):
    def setUp(self):
        fixture=patch.multiple(p,REPO="owner/repo",TARGETS=["dev/progression"]);fixture.start();self.addCleanup(fixture.stop)
        self.b="a"*40; self.h="b"*40
        self.pairs=[(972,self.h)]
        self.x={"schema":1,"head":self.h,"target":"dev/progression","writer":"reviewer","depends_on":[1],"acceptance":"#2","scope":"reviewed"}
        self.pr={"number":972,"state":"open","draft":False,"base":{"ref":"dev/progression"},"head":{"sha":self.h,"repo":{"full_name":p.REPO}},"labels":[{"name":p.READY}]}
        self.pr["body"]="<!-- tyr-integration\n"+json.dumps(self.x)+"\n-->"
    def api(self,path):
        if path.startswith("/git/ref/"):return {"object":{"sha":self.b}}
        if path=="/pulls/972":return self.pr
        if path=="/pulls/1":return {"merged":True}
        raise AssertionError(path)
    def test_parse(self):
        cmd="/integration-publish dev/progression "+self.b+" 972:"+self.h
        self.assertEqual(p.parse(cmd),("dev/progression",self.b,self.pairs))
        for bad in (cmd+" 972:"+self.h,cmd.replace("dev/progression","main"),cmd+" --force",cmd.replace(self.h,"HEAD")):
            with self.assertRaises(ValueError):p.parse(bad)
        self.assertTrue(p.branch_name("dev/progression",self.b,self.pairs).startswith("integration/candidate/dev-progression-"))
    def test_leases(self):
        self.assertTrue(p.check_live("dev/progression",self.b,self.pairs,self.api))
        self.pr["draft"]=True
        with self.assertRaises(ValueError):p.check_live("dev/progression",self.b,self.pairs,self.api)
        self.assertTrue(p.check_live("dev/progression",self.b,self.pairs,self.api,rehearsal=True))
        self.pr["draft"]=False
        self.pr["labels"]=[]
        with self.assertRaises(ValueError):p.check_live("dev/progression",self.b,self.pairs,self.api)
        self.pr["head"]["sha"]="e"*40
        with self.assertRaises(ValueError):p.check_live("dev/progression",self.b,self.pairs,self.api,rehearsal=True)
    def test_dependency(self):
        def api(path):
            return {"merged":False} if path=="/pulls/1" else self.api(path)
        with self.assertRaisesRegex(ValueError,"unmerged dependency"):p.check_live("dev/progression",self.b,self.pairs,api)
if __name__=="__main__":unittest.main()
