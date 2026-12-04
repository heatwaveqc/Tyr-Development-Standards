import json
from pathlib import Path
import re
import unittest

ROOT=Path(__file__).resolve().parents[1]

class RevocationInstallationTests(unittest.TestCase):
    def test_narrow_separate_caller(self):
        wf=(ROOT/".github/workflows/grant-revocation.yml").read_text()
        shadow=(ROOT/".github/workflows/native-clean.yml").read_text()
        cfg=json.loads((ROOT/".github/native-clean.json").read_text())
        self.assertEqual(cfg["repository"],"heatwaveqc/Tyr-Development-Standards")
        self.assertEqual(cfg["authorization"]["issue_number"],48)
        self.assertEqual(cfg["authorization"]["issue_id"],6771650296)
        self.assertIn("permissions: {}",wf)
        self.assertEqual(re.findall(r"^\s+(\w[\w-]*): write$",wf,re.M),["issues"])
        self.assertIn("contents: read",wf)
        self.assertNotIn("write-all",wf)
        self.assertNotIn("secrets.",wf)
        self.assertNotIn("pull_request_target:",wf)
        self.assertNotIn("issues: write",shadow.split("  native:\n",1)[0])
        self.assertIn("group: tyr-native-integration-main",wf)
        self.assertIn("group: tyr-native-integration-main",shadow)
        self.assertIn("cancel-in-progress: false",wf)
        self.assertIn("github.ref == 'refs/heads/main'",wf)
        self.assertIn("github.event.issue.number == 48",wf)
        self.assertIn("github.event.issue.id == 6771650296",wf)
        self.assertIn("!github.event.issue.pull_request",wf)
        self.assertIn("types: [created]",wf)
        self.assertIn("workflow_dispatch:",wf)
        self.assertIn("schedule:",wf)
        self.assertEqual(wf.count("persist-credentials: false"),2)
        pin=re.search(r"ref: '([0-9a-f]{40})'",wf).group(1)
        self.assertIn("--tooling-sha "+pin,wf)
        self.assertIn("tooling/scripts/integration_grant_revocation.py --local local",wf)

    def test_only_eligible_jobs_share_serialization(self):
        # Both native/observation jobs and revocation must serialize only
        # after their mutually exclusive eligibility filters.
        for name, job, command in (
            ("native-clean.yml", "shadow", "refresh"),
            ("native-clean.yml", "native", "execute"),
            ("grant-revocation.yml", "revoke", "revoke"),
        ):
            with self.subTest(caller=name,job=job):
                wf=(ROOT/".github/workflows"/name).read_text()
                self.assertNotRegex(wf, r"(?m)^concurrency:")
                section=re.search(r"(?ms)^  "+job+r":\n(.*?)(?=^  [a-z-]+:\n|\Z)",wf).group(1)
                self.assertEqual(re.findall(r"(?m)^ +concurrency:$",section),
                                 ["    concurrency:"])
                self.assertEqual(re.findall(r"(?m)^ +group: (.+)$",section),
                                 ["tyr-native-integration-main"])
                self.assertEqual(re.findall(r"(?m)^ +cancel-in-progress: (.+)$",section),
                                 ["false"])
                guard=re.search(r"(?ms)^    if: >-\n(.*?)(?=^    [a-z-]+:)",section).group(1)
                for clause in (
                    "github.repository == 'heatwaveqc/Tyr-Development-Standards'",
                    "github.ref == 'refs/heads/main'",
                    "github.event.issue.number == 48",
                    "github.event.issue.id == 6771650296",
                    "!github.event.issue.pull_request",
                    "startsWith(github.event.comment.body, 'tyr-integration-"+command+":v1 ')",
                ):
                    self.assertIn(clause,guard)
                if job=="shadow":
                    self.assertIn("github.event_name == 'issue_comment'",guard)
                    self.assertNotIn("tyr-integration-execute:v1 ",guard)
                else:
                    self.assertIn("github.event_name != 'issue_comment'",guard)
                    self.assertNotIn("tyr-integration-refresh:v1 ",guard)
                if job=="native":
                    self.assertIn("github.event_name != 'workflow_run'",guard)
                    self.assertIn("github.event.workflow_run.head_repository.full_name == github.repository",guard)
                    self.assertIn("github.event.workflow_run.event == 'pull_request'",guard)
                    self.assertIn("github.event.workflow_run.event == 'workflow_dispatch'",guard)

if __name__=="__main__":
    unittest.main()
