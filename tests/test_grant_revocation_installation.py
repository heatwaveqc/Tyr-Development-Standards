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
        self.assertNotIn("issues: write",shadow)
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

if __name__=="__main__":
    unittest.main()
