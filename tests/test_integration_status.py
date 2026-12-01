import io
import json
import sys
import unittest
from pathlib import Path
from unittest.mock import patch
import zipfile

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
import report_integration_status as m

class StatusTests(unittest.TestCase):
    def setUp(self):
        policy={"job":"quick","steps":["Verify the exact checkout and prospective parents","Repository metadata and quest checks","Reject stale candidate evidence","Combined Progression source/module checks"],"fields":["identity","metadata","freshness","progression"]}
        fixture=patch.multiple(m,REPO="owner/repo",TARGETS=["dev/progression"],CANDIDATE_TARGETS=["dev/progression"],RECEIPT_POLICY={"dev/progression":policy},LEDGER=2)
        fixture.start();self.addCleanup(fixture.stop)
        self.base="a"*40; self.head="b"*40; self.merge="c"*40; self.tree="d"*40
        self.bases={t:self.base for t in m.TARGETS}
        self.run={"id":12,"run_attempt":2,"conclusion":"success","status":"completed"}
        self.data={"schema":1,"run_id":"12","run_attempt":"2","target":"dev/progression","pr":"973",
                   "base":self.base,"head":self.head,"candidate":self.merge,"tree":self.tree,
                   "result":"success","identity":"success","metadata":"success","freshness":"success","progression":"success"}
        self.artifact={"id":13,"name":"candidate-dev-progression-"+self.base+"-"+self.head}
    def test_zip_strict(self):
        def zipped(name):
            buf=io.BytesIO()
            with zipfile.ZipFile(buf,"w") as z:z.writestr(name,'{"schema":1}')
            return buf.getvalue()
        self.assertEqual(m.read_zip(zipped("candidate.json"),"candidate.json"),{"schema":1})
        with self.assertRaises(ValueError):m.read_zip(zipped("../candidate.json"),"candidate.json")
    def mock_api(self,path):
        if path.startswith("/pulls/"):
            return {"state":"open","draft":False,"base":{"ref":"dev/progression"},"head":{"sha":self.head},"mergeable":True,"merge_commit_sha":self.merge}
        if path.startswith("/git/commits/"):
            return {"tree":{"sha":self.tree},"parents":[{"sha":self.base},{"sha":self.head}]}
        if "/jobs?" in path:
            return {"jobs":[{"name":"quick","conclusion":"success","steps":[{"name":n,"conclusion":"success"} for n in (
                "Verify the exact checkout and prospective parents","Repository metadata and quest checks","Reject stale candidate evidence","Combined Progression source/module checks")]}]}
        raise AssertionError(path)
    def test_receipt(self):
        with patch.object(m,"api",side_effect=self.mock_api),patch.object(m,"artifacts",return_value=[self.artifact]),patch.object(m,"artifact_json",return_value=self.data):
            self.assertIn("PASS / current","\n".join(m.receipt(self.run,self.bases)))
            self.bases["dev/progression"]="e"*40
            self.assertIn("PASS / STALE","\n".join(m.receipt(self.run,self.bases)))
            self.run["conclusion"]="failure"
            self.assertIn("NOT PASS / STALE","\n".join(m.receipt(self.run,self.bases)))
            self.data["run_attempt"]="1"
            with self.assertRaises(ValueError):m.receipt(self.run,self.bases)
    def test_job_corroboration(self):
        def bad(path):
            if "/jobs?" in path:return {"jobs":[]}
            return self.mock_api(path)
        with patch.object(m,"api",side_effect=bad),patch.object(m,"artifacts",return_value=[self.artifact]),patch.object(m,"artifact_json",return_value=self.data):
            self.assertIn("NOT PASS / current","\n".join(m.receipt(self.run,self.bases)))
    def test_older_queue_not_hidden(self):
        q=[dict(self.run,id=14,conclusion="failure"),self.run]
        with patch.object(m,"live_bases",return_value=self.bases),patch.object(m,"runs",side_effect=[q,[]]),patch.object(m,"queue_report",return_value=["snapshot"]),patch("ordinary_pr_evidence.summary",return_value=[]):
            out=m.collect()
            self.assertIn("Older successful inventory",out)
            self.assertIn("completed/failure",out)
    def test_queue_does_not_render_untrusted_prose(self):
        data={"schema":1,"read_only":True,"bases":self.bases,"rows":[{"pr":3,"target":"dev/progression","head":self.head,"draft":False,"handoff":{"scope":"untrusted"},"labels":["status: ready-for-integration"],"reasons":["@everyone untrusted","head checks pending/failed"],"head_checks":[]}]}
        with patch.object(m,"artifacts",return_value=[{"id":1,"name":"integration-queue"}]),patch.object(m,"artifact_json",return_value=data):
            text="\n".join(m.queue_report(self.run,self.bases))
            self.assertNotIn("untrusted",text)
            self.assertIn("unrecognized evidence",text)
            self.assertIn("#3",text)

if __name__=="__main__":unittest.main()
