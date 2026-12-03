import copy
import sys
import unittest
from pathlib import Path
from urllib.error import HTTPError

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import integration_native_result as m

class API:
    def __init__(self, repo, responses):
        self.root = "https://api.github.com/repos/" + repo
        self.responses = responses
        self.calls = []
    def get(self, path):
        self.calls.append(path)
        value = self.responses[path]
        if isinstance(value, list):
            value = value.pop(0)
        if isinstance(value, Exception):
            raise value
        return copy.deepcopy(value)

class NativeResultTests(unittest.TestCase):
    def setUp(self):
        self.repo, self.target, self.pr = "owner/repo", "main", 7
        self.base, self.head, self.candidate, self.tree = ("a"*40, "b"*40, "c"*40, "d"*40)
        self.merge, self.tip = "e"*40, "f"*40
        self.snapshot = {"repository": self.repo, "target": self.target, "pr": self.pr,
                         "base": self.base, "head": self.head, "candidate": self.candidate,
                         "tree": self.tree, "scope": "1"*64, "paths": "2"*64, "policy": "3"*64}
        repo = {"full_name": self.repo, "id": 12}
        self.pull = {"number": self.pr, "base": {"repo": repo, "ref": self.target},
                     "head": {"repo": repo, "sha": self.head}, "merged": True,
                     "state": "closed", "merged_at": "2026-12-03T16:00:00Z",
                     "merge_commit_sha": self.merge, "merged_by": {"id": 42}}
        self.commit = {"sha": self.merge, "tree": {"sha": self.tree},
                       "parents": [{"sha": self.base}, {"sha": self.head}]}
        self.ref = {"ref": "refs/heads/main", "object": {"type": "commit", "sha": self.tip}}
        self.comparison = {"base_commit": {"sha": self.merge},
                           "merge_base_commit": {"sha": self.merge},
                           "status": "ahead", "ahead_by": 3, "behind_by": 0}
        self.compare_path = "/compare/" + self.merge + "..." + self.tip
        self.responses = {"": repo, "/pulls/7": self.pull, "/git/ref/heads/main": self.ref,
                          "/git/commits/" + self.merge: self.commit,
                          self.compare_path: self.comparison}
        self.api = API(self.repo, self.responses)

    def acquire(self, snapshot=None):
        return m.acquire(self.api, snapshot or self.snapshot,
                         repository=self.repo, target=self.target)

    def assert_held(self, result, state):
        self.assertEqual(result["state"], state)
        self.assertFalse(result["retry_allowed"])
        self.assertNotIn("observation", result)

    def unmerged(self, state="open"):
        self.pull.update(state=state, merged=False, merged_at=None,
                         merge_commit_sha=self.candidate, merged_by=None)

    def test_exact_native_result_with_advanced_target(self):
        result = self.acquire()
        self.assertEqual(result["state"], "integrated")
        self.assertFalse(result["retry_allowed"])
        self.assertEqual(result["observation"], {
            "repository": self.repo, "target": self.target, "pr": self.pr,
            "head": self.head, "merged": True, "merge_commit": self.merge,
            "tree": self.tree, "parents": [self.base, self.head],
            "target_tip": self.tip, "target_contains_merge": True, "actor": "unknown"})
        self.assertEqual(result["merged_by_id"], 42)
        self.assertNotEqual(self.candidate, result["merge_commit"])
        self.assertEqual(self.api.calls.count("/pulls/7"), 2)

    def test_native_merge_at_target_tip(self):
        self.ref["object"]["sha"] = self.merge
        self.assertEqual(self.acquire()["state"], "integrated")
        self.assertNotIn(self.compare_path, self.api.calls)

    def test_open_prospective_merge_is_not_actual_result(self):
        self.unmerged()
        self.ref["object"]["sha"] = self.base
        self.assert_held(self.acquire(), "open-unresolved")
        self.assertFalse(any(p.startswith("/git/commits/") for p in self.api.calls))

    def test_closed_unmerged_never_allows_retry(self):
        self.unmerged("closed")
        self.assert_held(self.acquire(), "closed-unmerged")

    def test_open_head_or_base_move_holds(self):
        self.unmerged()
        self.assert_held(self.acquire(), "moved")
        self.ref["object"]["sha"] = self.base
        self.pull["head"]["sha"] = "9"*40
        self.assert_held(self.acquire(), "moved")

    def test_wrong_tree_and_ordered_parents_and_squash(self):
        original = copy.deepcopy(self.commit)
        for change in ({"tree": {"sha": "9"*40}},
                       {"parents": [{"sha": self.head}, {"sha": self.base}]},
                       {"parents": [{"sha": self.base}]}):
            self.responses["/git/commits/" + self.merge] = dict(original, **change)
            with self.subTest(change=change):
                self.assert_held(self.acquire(), "divergent")

    def test_rebased_or_rewritten_target(self):
        self.comparison.update(status="diverged", ahead_by=2, behind_by=1,
                               merge_base_commit={"sha": self.base})
        self.assert_held(self.acquire(), "divergent")
        self.comparison.update(status="behind", ahead_by=0, behind_by=1,
                               merge_base_commit={"sha": self.tip})
        self.assert_held(self.acquire(), "divergent")

    def test_wrong_pr_repo_target_or_object(self):
        cases = [
            ("/pulls/7", dict(self.pull, number=8)),
            ("/pulls/7", dict(self.pull, base=dict(self.pull["base"], ref="develop"))),
            ("/pulls/7", dict(self.pull, head=dict(self.pull["head"], repo=None))),
            ("/git/commits/" + self.merge, dict(self.commit, sha="9"*40)),
            ("", {"full_name": "owner/other", "id": 12}),
        ]
        for path, value in cases:
            old = self.responses[path]
            self.responses[path] = value
            with self.subTest(path=path):
                self.assert_held(self.acquire(), "unavailable")
            self.responses[path] = old

    def test_merged_different_head_never_integrates(self):
        self.pull["head"]["sha"] = "9"*40
        self.assert_held(self.acquire(), "divergent")

    def test_inconsistent_comparison_never_integrates(self):
        original = copy.deepcopy(self.comparison)
        for change in ({"behind_by": 1}, {"ahead_by": True},
                       {"status": "identical"}, {"base_commit": {"sha": self.base}},
                       {"merge_base_commit": {"sha": self.base}}):
            self.responses[self.compare_path] = dict(original, **change)
            with self.subTest(change=change):
                self.assert_held(self.acquire(), "unavailable")

    def test_pr_moves_during_read(self):
        other = dict(self.pull, merged=False, merged_at=None, state="open")
        self.responses["/pulls/7"] = [self.pull, other]
        self.assert_held(self.acquire(), "unavailable")

    def test_base_moves_during_read(self):
        other = copy.deepcopy(self.ref)
        other["object"]["sha"] = "9"*40
        self.responses["/git/ref/heads/main"] = [self.ref, other]
        self.assert_held(self.acquire(), "unavailable")

    def test_api_errors_and_missing_evidence_hold(self):
        for path in ("/pulls/7", "/git/ref/heads/main", "/git/commits/" + self.merge,
                     self.compare_path):
            old = self.responses[path]
            self.responses[path] = HTTPError("https://api.github.com/", 404, "missing", None, None)
            with self.subTest(path=path):
                self.assert_held(self.acquire(), "unavailable")
            self.responses[path] = old

    def test_invalid_binding_no_api_calls(self):
        for change in ({"pr": True}, {"head": "not-sha"}, {"scope": "unknown"},
                       {"target": "develop"}, {"repository": "owner/other"}):
            with self.subTest(change=change):
                self.assert_held(self.acquire(dict(self.snapshot, **change)), "unavailable")
        self.assertEqual(self.api.calls, [])

    def test_inconsistent_pr_state(self):
        self.pull["state"] = "open"
        self.assert_held(self.acquire(), "unavailable")

if __name__ == "__main__":
    unittest.main()
