import importlib.util
import json
from pathlib import Path
import unittest
from unittest.mock import Mock

ROOT=Path(__file__).resolve().parents[1]
SPEC=importlib.util.spec_from_file_location("shadow_report",ROOT/"scripts/integration_shadow_report.py")
shadow=importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(shadow)

class ShadowInstallationTests(unittest.TestCase):
    def test_pins_and_no_write_permissions(self):
        cfg=json.loads((ROOT/".github/native-clean.json").read_text())
        policy=json.loads((ROOT/".github/integration-policy.json").read_text())
        caller=(ROOT/".github/workflows/native-clean.yml").read_text()
        self.assertEqual(cfg["mode"],"shadow")
        self.assertFalse(cfg["allow_clean_advance"])
        self.assertEqual(cfg["allowed_paths"],["docs/integration-shadow-pilot.md"])
        self.assertEqual(cfg["ledger"]["issue_number"],policy["ledger_issue"])
        self.assertIn("ref: '"+cfg["tooling_sha"]+"'",caller)
        self.assertEqual(cfg["candidate_workflow_blob"],
                         policy["ordinary_policy"]["main"]["workflows"]["standards-gate.yml"]["blob"])
        self.assertNotIn(": write",caller)
        self.assertNotIn("write-all",caller)
        self.assertNotIn("secrets.",caller)
        self.assertEqual(caller.count("persist-credentials: false"),2)
        self.assertIn("cancel-in-progress: false",caller)
        self.assertEqual(json.loads((ROOT/".github/integration-qa.json").read_text()),{"#48":[]})
    def test_diagnostic_failure_is_sanitized(self):
        rows=[]
        self.assertIsNone(shadow.summary_probe(rows,"Access",Mock(side_effect=ValueError("secret"))))
        self.assertEqual(rows,[("Access","HOLD")])
        self.assertNotIn("secret",shadow.report(rows,None))
    def test_summary_does_not_echo_untrusted_fields(self):
        value={"state":"shadow","results":[{"pr":1,"state":"blocked","head":"a"*40,
               "reason":"<script>bad</script>","authorization":{"review":"private prose"}},
               {"pr":2,"state":"shadow-pass","head":"b"*40,"reason":"verified"},
               {"pr":"bad","state":"shadow-pass","head":"x"}]}
        out=shadow.report([("Access","PASS")],value)
        self.assertIn("shadow-pass",out)
        self.assertIn("See controller evidence",out)
        self.assertNotIn("<script>",out)
        self.assertNotIn("private prose",out)
    def test_empty_and_unexpected_states(self):
        self.assertIn("No exact ready candidate",shadow.report([],{"state":"shadow","results":[]}))
        self.assertIn("unexpected",shadow.report([],{"state":"native-secret"}))
