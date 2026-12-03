import copy
import json
import sys
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch, Mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import integration_control_grant as grant
import authorized_integration_executor as executor
import integration_transaction as tx

class ControlAPI:
    def __init__(self, repo, issue, comments):
        self.root = "https://api.github.com/repos/" + repo
        self.issue = issue
        self.comments = comments
        self.calls = []
    def get(self, path):
        self.calls.append(path)
        if path == "/issues/48":
            return copy.deepcopy(self.issue)
        if path.startswith("/issues/comments/"):
            n = int(path.rsplit("/", 1)[1])
            return copy.deepcopy(next(c for c in self.comments if c["id"] == n))
        raise AssertionError(path)
    def pages(self, path, *args):
        self.calls.append(path)
        if path != "/issues/48/comments":
            raise AssertionError(path)
        return copy.deepcopy(self.comments)

class ControlGrantTests(unittest.TestCase):
    def setUp(self):
        self.repo = "owner/repo"
        self.now = datetime(2026, 12, 3, 16, tzinfo=timezone.utc)
        self.policy = {"repository": self.repo, "default_branch": "main",
                       "candidate_targets": ["main"]}
        self.control = {"mode": "issue-comment", "issue_number": 48,
                        "issue_id": 456, "allowed_app_ids": [None, 123]}
        self.cfg = {"schema": 1, "mode": "shadow", "repository": self.repo,
                    "target": "main", "integrator_ids": [42],
                    "tooling_sha": "1"*40, "candidate_workflow_blob": "2"*40,
                    "protection_digest": "3"*64, "allowed_paths": ["docs/example.md"],
                    "authorization": self.control}
        self.row = {"pr": 7, "target": "main", "head": "b"*40,
                    "candidate": {"base": "a"*40, "sha": "c"*40, "tree": "d"*40},
                    "handoff": {"acceptance": "#48", "scope": "reviewed", "depends_on": []},
                    "paths": ["docs/example.md"], "collisions": {}}
        self.binding = executor.binding(self.repo, self.row,
                         executor.digest({"integration": self.policy, "executor": self.cfg}))
        self.review = {"mode": "critical-second-pass", "scope": "Reviewed the exact feature diff",
                       "checks": ["Read source; candidate CI pending"], "exceptions": []}
        self.command = {"intent": "merge", "binding": self.binding,
                        "expires": "2026-12-03T18:00:00Z", "review": self.review}
        self.root = "https://api.github.com/repos/" + self.repo
        self.issue = {"id": 456, "number": 48, "repository_url": self.root,
                      "url": self.root + "/issues/48", "state": "open", "comments": 1}
        self.comment = {"id": 99, "user": {"id": 42, "type": "User"},
                        "author_association": "OWNER", "issue_url": self.issue["url"],
                        "url": self.root + "/issues/comments/99",
                        "created_at": "2026-12-03T15:00:00Z",
                        "updated_at": "2026-12-03T15:00:00Z",
                        "performed_via_github_app": {"id": 123},
                        "body": grant.MARKER + json.dumps(self.command)}
        self.api = ControlAPI(self.repo, self.issue, [self.comment])
        self.pr = {"number": 7, "user": {"id": 42}}
        self.receipt = {"run_id": 10, "run_attempt": 1, "artifact_id": 20}
        self.protection = {"digest": "3"*64, "contexts": [["unit", 123]]}

    def auth(self, now=None):
        return executor.authorization(self.api, self.pr, self.binding,
                                      self.cfg, now or self.now)

    def evaluate(self):
        with patch.multiple(executor, live_candidate=Mock(return_value=self.pr),
                            contributor_ids=Mock(return_value={42}),
                            receipt_for=Mock(return_value=self.receipt),
                            protection=Mock(return_value=self.protection)):
            return executor.evaluate(self.api, self.row, self.policy, self.cfg,
                                     self.now, clock=lambda: self.now)

    def reset(self):
        self.comment["body"] = grant.MARKER + json.dumps(self.command)

    def test_sole_account_author_contributor_and_integrator(self):
        result = self.evaluate()
        self.assertEqual(result["state"], "shadow-pass", result)
        self.assertFalse(result["write_enabled"])
        auth = result["authorization"]
        self.assertEqual(auth["integrator_id"], self.pr["user"]["id"])
        self.assertEqual(auth["control"]["review"], self.review)
        self.assertEqual(auth["control"]["app_id"], 123)
        self.assertEqual(auth["review_id"], 99)
        self.assertNotIn("/pulls/7/reviews", self.api.calls)
        self.assertNotIn("/pulls/7/commits", self.api.calls)
        self.assertEqual(self.api.calls.count("/issues/comments/99"), 2)

    def test_direct_owner_and_delegated_actor(self):
        self.comment["performed_via_github_app"] = None
        self.assertIsNone(self.auth()["control"]["app_id"])
        self.comment["user"]["id"] = 43
        self.comment["author_association"] = "COLLABORATOR"
        self.cfg["integrator_ids"] = [42, 43]
        self.assertEqual(self.auth()["integrator_id"], 43)

    def test_actor_transport_and_wrong_channel_rejected(self):
        original = copy.deepcopy(self.comment)
        for change in ({"user": {"id": 77, "type": "User"}},
                       {"user": {"id": 42, "type": "Bot"}},
                       {"author_association": "NONE"},
                       {"performed_via_github_app": {"id": 999}},
                       {"performed_via_github_app": {"id": True}},
                       {"issue_url": self.root + "/issues/7"},
                       {"url": self.root + "/issues/comments/100"}):
            self.comment.clear()
            self.comment.update(original, **change)
            with self.subTest(change=change), self.assertRaises(executor.Stop):
                self.auth()

    def test_issue_identity_and_inventory_rejected(self):
        original = copy.deepcopy(self.issue)
        for change in ({"id": 999}, {"number": 7}, {"state": "closed"},
                       {"pull_request": {}}, {"comments": 2}, {"comments": 1001},
                       {"repository_url": "https://api.github.com/repos/owner/other"}):
            self.issue.clear()
            self.issue.update(original, **change)
            with self.subTest(change=change), self.assertRaises(executor.Stop):
                self.auth()

    def test_arbitrary_prose_and_missing_critical_review(self):
        for body in ("approve and merge please", executor.MARKER + json.dumps(self.command),
                     grant.MARKER + json.dumps({k:v for k,v in self.command.items() if k != "review"}),
                     grant.MARKER + json.dumps(dict(self.command, review=dict(self.review, checks=[]))),
                     grant.MARKER + json.dumps(dict(self.command, review=dict(self.review, mode="none"))),
                     grant.MARKER + json.dumps(dict(self.command, review=dict(self.review, scope=" "))),
                     grant.MARKER + '{"intent":"merge","intent":"test"}'):
            self.comment["body"] = body
            with self.subTest(body=body), self.assertRaises(executor.Stop):
                self.auth()

    def test_scope_intent_and_policy_binding(self):
        for key in self.binding:
            self.comment["body"] = grant.MARKER + json.dumps(
                dict(self.command, binding=dict(self.binding, **{key: "moved"})))
            with self.subTest(key=key), self.assertRaises(executor.Stop):
                self.auth()
        self.comment["body"] = grant.MARKER + json.dumps(dict(self.command, intent="test"))
        with self.assertRaises(executor.Stop):
            self.auth()

    def test_expiry_future_creation_and_lease_limit(self):
        with self.assertRaises(executor.Stop):
            self.auth(datetime(2026,12,3,18,tzinfo=timezone.utc))
        with self.assertRaises(executor.Stop):
            self.auth(datetime(2026,12,3,14,tzinfo=timezone.utc))
        self.command["expires"] = "2026-12-05T18:00:00Z"
        self.reset()
        with self.assertRaises(executor.Stop):
            self.auth()

    def test_revocation_by_edit_or_delete(self):
        self.assertEqual(self.auth()["review_id"], 99)
        self.comment["updated_at"] = "2026-12-03T15:01:00Z"
        with self.assertRaises(executor.Stop):
            self.auth()
        self.comment["updated_at"] = self.comment["created_at"]
        self.comment["body"] = "revoked"
        with self.assertRaises(executor.Stop):
            self.auth()
        self.api.comments.clear()
        self.issue["comments"] = 0
        with self.assertRaises(executor.Stop):
            self.auth()

    def test_multiple_valid_grants_and_duplicate_inventory(self):
        self.api.comments.append(dict(self.comment, id=100,
                                 url=self.root + "/issues/comments/100"))
        self.issue["comments"] = 2
        with self.assertRaises(executor.Stop):
            self.auth()
        self.api.comments[1] = self.comment
        with self.assertRaises(executor.Stop):
            self.auth()

    def test_reread_detects_command_edit_even_same_timestamp(self):
        original = self.api.get
        def get(path):
            result = original(path)
            if path == "/issues/comments/99":
                result["body"] = grant.MARKER + json.dumps(
                    dict(self.command, review=dict(self.review, scope="different")))
            return result
        self.api.get = get
        with self.assertRaises(executor.Stop):
            self.auth()

    def test_revoked_during_evaluation(self):
        def receipt(*args):
            self.comment["body"] = "revoked"
            return self.receipt
        with patch.multiple(executor, live_candidate=Mock(return_value=self.pr),
                            receipt_for=Mock(side_effect=receipt),
                            protection=Mock(return_value=self.protection)):
            result = executor.evaluate(self.api, self.row, self.policy, self.cfg,
                                       self.now, clock=lambda: self.now)
        self.assertEqual(result["state"], "blocked")
        self.assertFalse(result["write_enabled"])

    def test_reducer_persists_review_and_rejects_grant_replay(self):
        auth = self.auth()
        value = tx.reservation(auth, self.binding, self.receipt, "#48", [])
        ident = tx.transaction_id(value)
        start = tx.fold([], self.repo, "main")
        now = "2026-12-03T16:00:00Z"
        reserve = tx.propose([], self.repo, "main", "reserve", ident, value, now, start["previous"])
        view = tx.fold([reserve], self.repo, "main")
        cancel = tx.propose([reserve], self.repo, "main", "cancel", ident,
                            {"reason": "revoked"}, now, view["previous"])
        view = tx.fold([reserve, cancel], self.repo, "main")
        self.assertEqual(view["records"][ident]["reservation"]["authorization"]["control"]["review"], self.review)
        with self.assertRaises(ValueError):
            tx.propose([reserve, cancel], self.repo, "main", "reserve", ident, value, now, view["previous"])
        changed = copy.deepcopy(auth)
        changed["control"]["review"]["scope"] = "different review"
        value2 = tx.reservation(changed, self.binding, self.receipt, "#48", [])
        with self.assertRaises(ValueError):
            tx.propose([reserve, cancel], self.repo, "main", "reserve", tx.transaction_id(value2),
                       value2, now, view["previous"])
        invalid = copy.deepcopy(auth)
        invalid["control"]["review"]["checks"] = []
        with self.assertRaises(ValueError):
            tx.reservation(invalid, self.binding, self.receipt, "#48", [])

    def test_missing_transport_evidence_rejected(self):
        del self.comment["performed_via_github_app"]
        with self.assertRaises(executor.Stop):
            self.auth()

    def test_zero_native_review_policy_is_not_an_authorization_blocker(self):
        legacy = {"required_status_checks": {"strict": True, "contexts": ["unit"],
                     "checks": [{"context": "unit", "app_id": 123}]},
                  "required_pull_request_reviews": {"required_approving_review_count": 0},
                  "enforce_admins": {"enabled": True}}
        rules = [{"type": "pull_request", "parameters": {"required_approving_review_count": 0}}]
        checks = [{"id": 1, "name": "unit", "app": {"id": 123},
                   "status": "completed", "conclusion": "success"}]
        api = Mock()
        api.get.side_effect = lambda path: {"protected": True} if path == "/branches/main" else legacy
        api.pages.side_effect = lambda path, *args: rules if path == "/rules/branches/main" else checks
        def observe():
            self.cfg["protection_digest"] = executor.digest({"legacy": legacy, "rules": rules})
            return executor.protection(api, self.row, self.cfg)
        self.assertEqual(observe()["contexts"], [["unit", 123]])
        checks[0]["conclusion"] = "failure"
        with self.assertRaises(executor.Stop):
            observe()
        checks[0]["conclusion"] = "success"
        legacy["required_status_checks"]["strict"] = False
        with self.assertRaises(executor.Stop):
            observe()
        legacy["required_status_checks"]["strict"] = True
        legacy["required_pull_request_reviews"]["required_approving_review_count"] = 1
        with self.assertRaises(executor.Stop):
            observe()
        legacy["required_pull_request_reviews"]["required_approving_review_count"] = 0
        rules[0]["parameters"]["required_approving_review_count"] = 1
        with self.assertRaises(executor.Stop):
            observe()
        rules[0]["parameters"]["required_approving_review_count"] = 0
        self.cfg["authorization"] = {"mode": "native-review"}
        with self.assertRaises(executor.Stop):
            observe()

    def test_config_explicit_mode_and_legacy_native(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "executor.json"
            for control in (self.control, {"mode": "native-review"}):
                path.write_text(json.dumps(dict(self.cfg, authorization=control)))
                self.assertEqual(executor.config(path, self.policy)["authorization"], control)
            old = dict(self.cfg)
            del old["authorization"]
            path.write_text(json.dumps(old))
            self.assertNotIn("authorization", executor.config(path, self.policy))
            for control in ({"mode": "fallback"}, {"mode": "issue-comment", "issue_number": 48},
                            dict(self.control, allowed_app_ids=[True])):
                path.write_text(json.dumps(dict(self.cfg, authorization=control)))
                with self.assertRaises(ValueError):
                    executor.config(path, self.policy)

if __name__ == "__main__":
    unittest.main()
