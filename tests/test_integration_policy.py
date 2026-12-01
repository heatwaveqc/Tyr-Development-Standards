import copy
import json
from pathlib import Path
import sys
import tempfile
import unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
import integration_policy as p

class PolicyTests(unittest.TestCase):
    def setUp(self):
        self.example=json.loads((Path(__file__).resolve().parents[1]/"templates/integration-policy.example.json").read_text())
    def load(self,x):
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/"policy.json";path.write_text(json.dumps(x));return p.load(path)
    def test_example(self):
        self.assertEqual(self.load(self.example),self.example)
        self.assertEqual(self.example["ordinary_policy"],{})
        self.assertEqual(self.example["packwiz_targets"],[])
    def test_refuse_unapproved_and_colliding_targets(self):
        for k,v in [("candidate_targets",["unknown"]),("packwiz_targets",["main"]),("dashboard_issue",124),("publishers",["*"]),("repository","https://wrong.example"),("default_branch","../main")]:
            x=copy.deepcopy(self.example);x[k]=v
            if k=="default_branch":
                # Regex requires leading alphanumeric; check other ref cases separately.
                pass
            with self.assertRaises(ValueError):self.load(x)
    def test_receipt_scope(self):
        x=copy.deepcopy(self.example);x["receipt_policy"]["develop"]["fields"]=["checks"]
        with self.assertRaises(ValueError):self.load(x)
    def test_ordinary_scope(self):
        x=copy.deepcopy(self.example);x["ordinary_policy"]={"develop":{"paths":["config.json"],"workflows":{"ci.yml":{"blob":"a"*40,"jobs":["test"],"allowed_skipped":["test"]}}}}
        with self.assertRaises(ValueError):self.load(x)
        x["ordinary_policy"]["develop"]["workflows"]["ci.yml"]["allowed_skipped"]=[]
        self.assertEqual(self.load(x),x)
if __name__=="__main__":unittest.main()
