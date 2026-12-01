import unittest
from unittest.mock import patch
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
import ordinary_pr_evidence as m

class EvidenceTests(unittest.TestCase):
    def setUp(self):
        self.target="develop";self.repo="owner/repo"
        self.paths=["config/game.json"]
        self.workflows={"ci.yml":{"blob":"a"*40,"jobs":["test"],"allowed_skipped":["release"]}}
        self.policies={self.target:{"paths":self.paths,"workflows":self.workflows}}
        self.base="a"*40;self.head="b"*40;self.candidate="c"*40;self.tree="d"*40
        self.log=(f"2026-12-01T15:00:00.0Z HEAD is now at {self.candidate[:7]} Merge {self.head} into {self.base}\n"
                  f"2026-12-01T15:00:00.1Z [command]/usr/bin/git log -1 --format=%H\n"
                  f"2026-12-01T15:00:00.2Z {self.candidate}\n").encode()
        self.pr={"number":42,"state":"open","draft":False,"mergeable":True,
                 "base":{"ref":self.target},"head":{"sha":self.head,"repo":{"full_name":self.repo}},"merge_commit_sha":self.candidate}
    def test_checkout(self):
        self.assertTrue(m.checkout_matches(self.log,self.candidate,self.base,self.head))
        self.assertFalse(m.checkout_matches(self.log,self.candidate,"e"*40,self.head))
        self.assertFalse(m.checkout_matches(self.log.splitlines()[0],self.candidate,self.base,self.head))
        self.assertFalse(m.checkout_matches(b"cache="+self.candidate.encode(),self.candidate,self.base,self.head))
    def test_exact_candidate(self):
        def api(path):return {"tree":{"sha":self.tree},"parents":[{"sha":self.base},{"sha":self.head}]}
        self.assertEqual(m.exact_candidate(self.pr,{self.target:self.base},api,self.repo)["tree"],self.tree)
        with self.assertRaises(ValueError):m.exact_candidate(self.pr,{self.target:"e"*40},api,self.repo)
    def test_run_outcomes(self):
        snap={"base":self.base,"head":self.head,"candidate":self.candidate}
        run={"id":1,"run_attempt":2,"status":"completed","conclusion":"success"}
        jobs=[{"id":3,"name":"compile-and-test","conclusion":"success"}]
        def api(path,binary=False):
            return self.log if binary else {"jobs":jobs}
        self.assertEqual(m.check_run(run,snap,api)["jobs"],["compile-and-test"])
        jobs.append({"id":4,"name":"other","conclusion":"failure"})
        self.assertIsNone(m.check_run(run,snap,api))
    def test_full_scope(self):
        runs=[{"id":i+10,"run_attempt":1,"path":".github/workflows/"+p,"event":"pull_request","head_sha":self.head,
               "head_repository":{"full_name":self.repo},"status":"completed","conclusion":"success"} for i,p in enumerate(self.workflows)]
        lookup={r["id"]:p for r,p in zip(runs,self.workflows)}
        def api(path,binary=False):
            if path.startswith("/git/commits/"):return {"tree":{"sha":self.tree},"parents":[{"sha":self.base},{"sha":self.head}]}
            if path.startswith("/pulls/42/files"):return [{"filename":p,"status":"modified"} for p in self.paths]
            if path=="/pulls/42":return self.pr
            if path.startswith("/git/ref/heads/"):return {"object":{"sha":self.base}}
            if path.startswith("/actions/runs?"):return {"workflow_runs":runs}
            if path.startswith("/contents/"):
                p=path.split("/")[-1].split("?")[0]
                return {"sha":self.workflows[p]["blob"]}
            raise AssertionError(path)
        def checked(run,snap,api):
            p=lookup[run["id"]];return {"run":run["id"],"attempt":1,"jobs":self.workflows[p]["jobs"],"skipped":self.workflows[p]["allowed_skipped"]}
        with patch.object(m,"check_run",side_effect=checked):
            self.assertTrue(m.observe(self.pr,{self.target:self.base},api,repo=self.repo,policies=self.policies)["known_coverage"])
            runs[0]["conclusion"]="failure"
            self.assertFalse(m.observe(self.pr,{self.target:self.base},api,repo=self.repo,policies=self.policies)["known_coverage"])

if __name__=="__main__":unittest.main()
