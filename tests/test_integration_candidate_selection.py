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
    def comment_fixture(self):
        event={"action":"created","repository":{"full_name":self.repo,"default_branch":"main"},
               "issue":{"number":12,"pull_request":{ "url":"https://example.invalid/pull/12"}},
               "comment":{"user":{"login":"owner"},"author_association":"OWNER",
                          "body":f"/integration-check {self.head} {self.base}"},
               "sender":{"login":"owner"}}
        env={"GITHUB_EVENT_NAME":"issue_comment","GITHUB_REPOSITORY":self.repo,
             "GITHUB_REF":"refs/heads/main","GITHUB_ACTOR":"owner"}
        policy={"repository":self.repo,"default_branch":"main","publishers":["owner"]}
        return event,env,policy
    def test_comment_exact_retry(self):
        event,env,policy=self.comment_fixture()
        with patch.dict(os.environ,env),patch.object(c,"POLICY",policy),patch.object(c,"api",side_effect=self.mock_api),patch.object(c,"attempted",side_effect=AssertionError("dedup consulted")),patch.object(c,"ordinary_covers",side_effect=AssertionError("coverage consulted")):
            self.assertEqual(c.comment_snapshot(event,env)["tree"],self.tree)
    def test_comment_authentication(self):
        from copy import deepcopy
        event,env,policy=self.comment_fixture()
        variants=[]
        for path,value in [(("comment","author_association"),"NONE"),(("comment","user","login"),"stranger"),(("sender","login"),"stranger"),(("repository","full_name"),"fork/repo"),(("repository","default_branch"),"other"),(("issue","pull_request"),None),(("action",),"edited"),(("issue","number"),True)]:
            changed=deepcopy(event);cursor=changed
            for k in path[:-1]: cursor=cursor[k]
            cursor[path[-1]]=value;variants.append((changed,env))
        variants.extend((event,{**env,k:v}) for k,v in [("GITHUB_REF","refs/heads/other"),("GITHUB_ACTOR","stranger"),("GITHUB_EVENT_NAME","pull_request"),("GITHUB_REPOSITORY","other/repo")])
        with patch.object(c,"POLICY",policy),patch.object(c,"api",side_effect=AssertionError("unauthorized API call")):
            for e,v in variants:
                with self.subTest(e=e,v=v),self.assertRaises(ValueError): c.comment_snapshot(e,v)
    def test_comment_exact_leases_and_grammar(self):
        event,env,policy=self.comment_fixture()
        with patch.dict(os.environ,env),patch.object(c,"POLICY",policy),patch.object(c,"api",side_effect=self.mock_api):
            for body in [f"/integration-check {'e'*40} {self.base}",f"/integration-check {self.head} {'e'*40}","/integration-check 12",f"/integration-check {self.head} {self.base}\nextra",f"/integration-check {self.head} {self.base};"]:
                event["comment"]["body"]=body
                with self.subTest(body=body),self.assertRaises(ValueError): c.comment_snapshot(event,env)
    def test_comment_pr_eligibility(self):
        from copy import deepcopy
        event,env,policy=self.comment_fixture()
        original=deepcopy(self.pr)
        with patch.dict(os.environ,env),patch.object(c,"POLICY",policy),patch.object(c,"api",side_effect=self.mock_api):
            for changes in [{"draft":True},{"state":"closed"},{"mergeable":False},{"base":{"ref":"other"}},{"head":{"sha":self.head,"repo":{"full_name":"fork/repo"}}}]:
                self.pr={**original,**changes}
                with self.subTest(changes=changes),self.assertRaises(ValueError): c.comment_snapshot(event,env)
    def test_attempt_diagnostics(self):
        import io
        from contextlib import redirect_stdout
        stream=io.StringIO()
        artifacts={"artifacts":[{"name":"wanted","id":7,"expired":False,"workflow_run":{"id":21}},{"name":"wanted","id":8,"expired":True,"workflow_run":{"id":22}}]}
        with patch.object(c,"api",return_value=artifacts),redirect_stdout(stream):
            self.assertTrue(c.attempted("wanted"))
            self.assertFalse(c.attempted("other"))
        self.assertIn('"artifact_id": 7',stream.getvalue())
        self.assertIn('"run_id": 21',stream.getvalue())
        self.assertNotIn('"artifact_id": 8',stream.getvalue())
        self.assertIn("not proof of PASS",stream.getvalue())

if __name__=="__main__":unittest.main()

