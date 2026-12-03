import copy
import sys
import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import authorized_integration_executor as m

class ExecutorTests(unittest.TestCase):
    def setUp(self):
        self.now = datetime(2026, 12, 3, 16, tzinfo=timezone.utc)
        self.repo = "owner/repo"
        self.policy = {"repository": self.repo}
        self.cfg = {"allowed_paths": ["docs/example.md"], "integrator_ids": [42]}
        self.row = {"pr": 7, "target": "main", "head": "b"*40,
                    "candidate": {"base": "a"*40, "sha": "c"*40, "tree": "d"*40},
                    "handoff": {"scope": "reviewed", "depends_on": []},
                    "paths": ["docs/example.md"], "collisions": {}}
        self.pr = {"number": 7, "user": {"id": 10}}
        self.binding = m.binding(self.repo, self.row, m.digest({"integration": self.policy, "executor": self.cfg}))
        self.grant = {"intent": "merge", "binding": self.binding, "expires": "2026-12-03T18:00:00Z"}
        self.review = {"id": 25, "user": {"id": 42}, "state": "APPROVED",
                       "author_association": "OWNER", "commit_id": self.row["head"],
                       "submitted_at": "2026-12-03T15:00:00Z",
                       "body": m.MARKER + m.json.dumps(self.grant)}
        self.auth = {"review_id": 25, "integrator_id": 42, "binding": self.binding,
                     "expires": self.grant["expires"]}
        self.receipt = {"run_id": 1, "run_attempt": 2, "artifact_id": 3}
        self.protection = {"digest": "e"*64, "contexts": [["unit", 123]]}

    def authorize(self, reviews=None, contributors=None, now=None, expected=None):
        return m.review_authorization(self.pr, [self.review] if reviews is None else reviews,
                                      {10} if contributors is None else contributors,
                                      expected or self.binding, [42], now or self.now)

    def test_authenticated_explicit_review(self):
        self.assertEqual(self.authorize(), self.auth)

    def test_non_authorizations(self):
        for change in ({"body": "looks good"}, {"state": "COMMENTED"},
                       {"state": "DISMISSED"}, {"commit_id": "e"*40},
                       {"author_association": "NONE"}, {"user": {"id": 10}}):
            with self.subTest(change=change), self.assertRaises(m.Stop):
                self.authorize([dict(self.review, **change)])
        with self.assertRaises(m.Stop):
            self.authorize(contributors={10,42})
        self.pr["user"]["id"] = 42
        with self.assertRaises(m.Stop):
            self.authorize()

    def test_revocation_and_expiry(self):
        with self.assertRaises(m.Stop):
            self.authorize([self.review, dict(self.review, id=26, state="CHANGES_REQUESTED")])
        with self.assertRaises(m.Stop):
            self.authorize(now=datetime(2026,12,3,18,tzinfo=timezone.utc))
        bad = dict(self.grant, expires="2026-12-05T18:00:00Z")
        with self.assertRaises(m.Stop):
            self.authorize([dict(self.review, body=m.MARKER + m.json.dumps(bad))])

    def test_exact_binding(self):
        for field in ("head","base","candidate","tree","scope","paths","policy","target","pr","repository"):
            with self.subTest(field=field), self.assertRaises(m.Stop):
                self.authorize(expected=dict(self.binding, **{field: "moved"}))
        with self.assertRaises(m.Stop):
            self.authorize([dict(self.review, body=m.MARKER + m.json.dumps(dict(self.grant, intent="test")))])

    def test_path_scope_and_overlap(self):
        for change in ({"paths": ["other"]}, {"paths_incomplete": True},
                       {"collisions": {"docs/example.md": [8]}}):
            with self.subTest(change=change), self.assertRaises(m.Stop):
                m.validate_paths(dict(self.row, **change), self.cfg["allowed_paths"])
        with self.assertRaises(m.Stop):
            m.validate_paths(dict(self.row, paths=[".github/workflows/test.yml"]), [".github/workflows/test.yml"])

    def evaluate(self, **overrides):
        mocks = dict(live_candidate=self.pr, authorization=self.auth,
                     receipt_for=self.receipt, protection=self.protection)
        mocks.update(overrides)
        with patch.multiple(m, **{name: unittest.mock.Mock(side_effect=value)
                                  if isinstance(value, (list, Exception)) else unittest.mock.Mock(return_value=value)
                                  for name, value in mocks.items()}):
            return m.evaluate(None, self.row, self.policy, self.cfg, self.now, clock=lambda: self.now)

    def test_green_is_shadow_only_and_replay_key_stable(self):
        a = self.evaluate()
        self.assertEqual(a["state"], "shadow-pass")
        self.assertFalse(a["write_enabled"])
        self.assertEqual(a["key"], self.evaluate()["key"])
        b = self.evaluate(receipt_for=dict(self.receipt, run_attempt=3))
        self.assertNotEqual(a["key"], b["key"])

    def test_pending_failed_and_unknown_protection(self):
        for field in ("receipt_for", "protection", "authorization"):
            with self.subTest(field=field):
                a = self.evaluate(**{field: m.Stop("missing evidence")})
                self.assertEqual(a["state"], "blocked")
                self.assertFalse(a["write_enabled"])

    def test_unapproved_snapshot_still_available_for_review(self):
        result = self.evaluate(authorization=m.Stop("no grant"))
        self.assertEqual(result["state"], "blocked")
        self.assertEqual(result["snapshot"], self.binding)
        self.assertNotIn("authorization", result)

    def test_race_and_revoke_before_shadow_disposition(self):
        cases = {"live_candidate": [self.pr, m.Stop("base moved")],
                 "authorization": [self.auth, m.Stop("revoked")],
                 "receipt_for": [self.receipt, dict(self.receipt, run_attempt=3)],
                 "protection": [self.protection, dict(self.protection, digest="f"*64)]}
        for field, value in cases.items():
            with self.subTest(field=field):
                self.assertEqual(self.evaluate(**{field: value})["state"], "blocked")

if __name__ == "__main__":
    unittest.main()
