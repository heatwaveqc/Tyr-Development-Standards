import sys
import unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
import integration_queue as q
import json

class QueueTest(unittest.TestCase):
    def setUp(self):
        self.h={"schema":1,"head":"a"*40,"target":"dev/progression","writer":"engine","depends_on":[2],"acceptance":"#4","scope":"source repair"}
        self.pr={"number":3,"head":{"sha":"a"*40},"base":{"ref":"dev/progression","sha":"b"*40},"draft":False,"mergeable":True,"labels":[{"name":q.READY}]}
        self.pr["body"]="<!-- tyr-integration\n"+json.dumps(self.h)+"\n-->"
    def test_handoff(self):
        self.assertEqual(q.handoff(self.pr),self.h)
        for key,value in [("head","c"*40),("target","main"),("depends_on",[3]),("depends_on",[2,2]),("depends_on",[True]),("schema",True)]:
            bad=dict(self.h,**{key:value})
            with self.assertRaises(ValueError):
                q.handoff(dict(self.pr,body="<!-- tyr-integration\n"+json.dumps(bad)+"\n-->"))
        with self.assertRaises(ValueError): q.handoff(dict(self.pr,body=self.pr["body"]*2))
    def test_gate(self):
        green=[{"status":"completed","conclusion":"success"}]
        self.assertEqual(q.disposition(self.pr,self.h,[{"merged":True}],green,"b"*40,True,{}),[])
        reasons=q.disposition(dict(self.pr,draft=True),None,[{"merged":False}],[],"c"*40,None,{"x":[2]})
        self.assertEqual(len(reasons),7)
        self.assertIn("head checks pending/failed",q.disposition(self.pr,self.h,[],[{"status":"completed","conclusion":"failure"}],"b"*40,True,{}))
    def test_latest(self):
        rows=[dict(id=i,name="compile",app={"id":7},status="completed",conclusion=c) for i,c in [(1,"failure"),(2,"success")]]
        self.assertEqual(q.latest_checks(rows)[0]["conclusion"],"success")

if __name__=="__main__": unittest.main()
