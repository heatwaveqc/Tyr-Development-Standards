import copy
import sys
import unittest
from unittest.mock import patch
import tempfile
import json
from pathlib import Path
from urllib.error import HTTPError

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import integration_ruleset_protection as m
import authorized_integration_executor as executor

class API:
    def __init__(self, repository, responses):
        self.root = "https://api.github.com/repos/" + repository
        self.responses = responses
        self.calls = []
    def get(self, path):
        self.calls.append(path)
        value = self.responses[path]
        if isinstance(value, Exception):
            raise value
        return copy.deepcopy(value)
    def pages(self, path, key=None):
        self.calls.append(path)
        value = self.responses[path]
        if isinstance(value, Exception):
            raise value
        return copy.deepcopy(value)

class RulesetTests(unittest.TestCase):
    def setUp(self):
        self.repo, self.target, self.candidate = "owner/repo", "main", "a"*40
        self.rid = 28670522
        self.rules = [
            {"type": "deletion"},
            {"type": "non_fast_forward"},
            {"type": "pull_request", "parameters": {
                "required_approving_review_count": 0, "dismiss_stale_reviews_on_push": False,
                "require_code_owner_review": False, "require_last_push_approval": False,
                "required_review_thread_resolution": False, "allowed_merge_methods": ["merge"]}},
            {"type": "required_status_checks", "parameters": {
                "strict_required_status_checks_policy": True, "do_not_enforce_on_create": False,
                "required_status_checks": [{"context": "standards-required", "integration_id": 15368}]}}]
        self.effective = [dict(r, ruleset_id=self.rid, ruleset_source_type="Repository",
                               ruleset_source=self.repo) for r in self.rules]
        self.detail = {"id": self.rid, "source_type": "Repository", "source": self.repo,
                       "target": "branch", "enforcement": "active", "bypass_actors": [],
                       "current_user_can_bypass": "never",
                       "conditions": {"ref_name": {"include": ["refs/heads/main"], "exclude": []}},
                       "rules": copy.deepcopy(self.rules)}
        self.branch = {"name": "main", "protected": True, "protection": {"enabled": False}}
        self.native_repo = {"full_name": self.repo, "id": 9, "default_branch": "main",
                            "allow_merge_commit": True}
        self.check = {"id": 4, "head_sha": self.candidate, "name": "standards-required",
                      "app": {"id": 15368}, "status": "completed", "conclusion": "success"}
        self.checks = [self.check]
        self.path = "/commits/" + self.candidate + "/check-runs?filter=all"
        self.responses = {"": self.native_repo, "/branches/main": self.branch,
                          "/rules/branches/main": self.effective,
                          "/rulesets/" + str(self.rid): self.detail, self.path: self.checks}
        self.api = API(self.repo, self.responses)
        self.row = {"target": "main", "candidate": {"sha": self.candidate}}
        self.cfg = {"repository": self.repo, "target": "main",
                    "authorization": {"mode": "issue-comment"},
                    "protection_digest": m.digest(self.policy())}

    def policy(self):
        return m.read_policy(self.api, self.repo, self.target, "issue-comment")

    def observe(self):
        return m.observe(self.api, self.row, self.cfg)

    def sync_rule(self, typ, **params):
        for rules in (self.effective, self.detail["rules"]):
            next(r for r in rules if r["type"] == typ)["parameters"].update(params)

    def test_exact_ruleset_only_policy_and_app_checks(self):
        result = self.observe()
        self.assertEqual(result["contexts"], [["standards-required",15368]])
        self.assertEqual(result["checks"], [["standards-required",15368,4]])
        self.assertFalse(result["atomic_merge_proven"])
        self.assertNotIn("/branches/main/protection", self.api.calls)

    def test_canonical_rule_order(self):
        self.effective.reverse()
        self.detail["rules"].reverse()
        self.assertEqual(self.observe()["digest"], self.cfg["protection_digest"])

    def test_missing_bypass_visibility_and_bypass_actors(self):
        del self.detail["bypass_actors"]
        with self.assertRaisesRegex(m.ProtectionStop, "bypass"):
            self.observe()
        self.detail["bypass_actors"] = [{"actor_type": "RepositoryRole", "actor_id": 5}]
        with self.assertRaisesRegex(m.ProtectionStop, "bypass"):
            self.observe()
        self.detail["bypass_actors"] = []
        self.detail["current_user_can_bypass"] = "always"
        with self.assertRaisesRegex(m.ProtectionStop, "bypass"):
            self.observe()

    def test_unprotected_mixed_or_unknown_classic(self):
        for branch in ({"name": "main", "protected": False, "protection": {"enabled": False}},
                       {"name": "main", "protected": True, "protection": {"enabled": True}},
                       {"name": "main", "protected": True}):
            self.responses["/branches/main"] = branch
            with self.assertRaises(m.ProtectionStop):
                self.observe()

    def test_inactive_inherited_and_nonexact_rules(self):
        original = copy.deepcopy(self.detail)
        for change in ({"enforcement": "evaluate"}, {"source_type": "Organization"},
                       {"conditions": {"ref_name": {"include": ["~DEFAULT_BRANCH"], "exclude": []}}},
                       {"source": "owner/other"}, {"target": "tag"}):
            self.detail.clear()
            self.detail.update(original, **change)
            with self.assertRaises(m.ProtectionStop):
                self.observe()

    def test_effective_rule_missing_extra_or_mismatched_source(self):
        original = copy.deepcopy(self.effective)
        for rules in (original[:-1], original + [{"type":"update"}],
                      [dict(original[0], ruleset_id=99), *original[1:]],
                      [dict(original[0], ruleset_source_type="Organization"), *original[1:]]):
            self.responses["/rules/branches/main"] = rules
            with self.assertRaises(m.ProtectionStop):
                self.observe()
        self.responses["/rules/branches/main"] = original
        self.detail["rules"] = self.detail["rules"][:-1]
        with self.assertRaises(m.ProtectionStop):
            self.observe()

    def test_zero_review_compatible_but_stricter_local_requirements_stop(self):
        for key, value in (("required_approving_review_count",1),
                           ("require_code_owner_review",True),("require_last_push_approval",True),
                           ("required_review_thread_resolution",True),
                           ("allowed_merge_methods",["squash"])):
            original = copy.deepcopy(self.effective)
            old = copy.deepcopy(self.detail["rules"])
            self.sync_rule("pull_request", **{key:value})
            with self.assertRaises(m.ProtectionStop):
                self.policy()
            self.effective[:] = original
            self.detail["rules"] = old
        with self.assertRaises(m.ProtectionStop):
            m.read_policy(self.api, self.repo, self.target, "native-review")

    def test_non_strict_or_unbound_required_check_stops(self):
        self.sync_rule("required_status_checks", strict_required_status_checks_policy=False)
        with self.assertRaises(m.ProtectionStop):
            self.policy()
        self.sync_rule("required_status_checks", strict_required_status_checks_policy=True,
                       do_not_enforce_on_create=True)
        with self.assertRaises(m.ProtectionStop):
            self.policy()
        self.sync_rule("required_status_checks", do_not_enforce_on_create=False,
                       required_status_checks=[{"context":"standards-required","integration_id":None}])
        with self.assertRaises(m.ProtectionStop):
            self.policy()

    def test_required_check_wrong_app_or_sha(self):
        self.check["app"]["id"] = 999
        with self.assertRaises(m.ProtectionStop):
            self.observe()
        self.check["app"]["id"] = 15368
        self.check["head_sha"] = "b"*40
        with self.assertRaises(m.ProtectionStop):
            self.observe()

    def test_newest_required_check_must_pass(self):
        for state, conclusion in (("queued",None),("completed","failure"),
                                  ("completed","cancelled"),("completed","skipped")):
            self.checks[:] = [self.check, dict(self.check, id=5, status=state, conclusion=conclusion)]
            with self.assertRaises(m.ProtectionStop):
                self.observe()
        self.checks[:] = [self.check, dict(self.check,id=5)]
        self.assertEqual(self.observe()["checks"], [["standards-required",15368,5]])

    def test_policy_digest_changes(self):
        self.sync_rule("pull_request", dismiss_stale_reviews_on_push=True)
        with self.assertRaisesRegex(m.ProtectionStop, "reviewed protection changed"):
            self.observe()

    def test_live_policy_change_during_read(self):
        original = self.api.get
        count = 0
        def get(path):
            nonlocal count
            value = original(path)
            if path.startswith("/rulesets/"):
                count += 1
                if count == 2:
                    value["bypass_actors"] = [{"actor_type":"RepositoryRole"}]
            return value
        self.api.get = get
        with self.assertRaises(m.ProtectionStop):
            self.observe()

    def test_check_run_changes_during_read(self):
        original = self.api.pages
        count = 0
        def pages(path, key=None):
            nonlocal count
            value = original(path,key)
            if path == self.path:
                count += 1
                if count == 2:
                    value[0]["id"] = 5
            return value
        self.api.pages = pages
        with self.assertRaisesRegex(m.ProtectionStop, "evidence changed"):
            self.observe()

    def test_executor_explicit_dispatch_never_falls_back(self):
        self.cfg["protection_kind"] = "ruleset-only"
        result = executor.protection(self.api, self.row, self.cfg)
        self.assertEqual(result["kind"], "ruleset-only")
        self.detail.pop("bypass_actors")
        with self.assertRaises(executor.Stop):
            executor.protection(self.api, self.row, self.cfg)
        self.assertNotIn("/branches/main/protection", self.api.calls)
        self.cfg["protection_kind"] = "unknown"
        with self.assertRaises(executor.Stop):
            executor.protection(self.api, self.row, self.cfg)

    def test_config_requires_explicit_compatible_mode(self):
        cfg = dict(self.cfg, schema=1, mode="shadow", protection_kind="ruleset-only",
                   integrator_ids=[42], tooling_sha="1"*40,
                   candidate_workflow_blob="2"*40, allowed_paths=["docs/example.md"],
                   authorization={"mode":"issue-comment","issue_number":48,
                                  "issue_id":123456,"allowed_app_ids":[None]})
        policy = {"repository": self.repo, "default_branch": "main", "candidate_targets":["main"]}
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "executor.json"
            p.write_text(json.dumps(cfg))
            self.assertEqual(executor.config(p, policy)["protection_kind"], "ruleset-only")
            cfg["authorization"] = {"mode":"native-review"}
            p.write_text(json.dumps(cfg))
            with self.assertRaises(executor.Stop):
                executor.config(p, policy)

    def test_access_denial_is_not_no_protection(self):
        for path in ("/branches/main", "/rules/branches/main", "/rulesets/" + str(self.rid)):
            old = self.responses[path]
            self.responses[path] = HTTPError("https://api.github.com/",404,"not visible",None,None)
            with self.assertRaises(HTTPError):
                self.observe()
            self.responses[path] = old

if __name__ == "__main__":
    unittest.main()
