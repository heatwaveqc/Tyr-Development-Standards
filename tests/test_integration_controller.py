import copy
import json
import sys
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import integration_controller as c
import integration_transaction as tx
import integration_transaction_storage as storage
import authorized_integration_executor as executor
import test_integration_transaction_storage as fixture
import test_integration_native_result as native_fixture

class ControllerTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.git = fixture.git
        self.repo, self.target = "owner/repo", "main"
        self.remote = self.root / "remote.git"
        fixture.StorageTests.init(self, self.remote)
        self.git(self.remote, "config", "receive.denyNonFastForwards", "true")
        self.git(self.remote, "config", "receive.denyDeletes", "true")
        blob = self.git(self.remote, "hash-object", "-w", "--stdin",
                        data=storage.canonical(storage.marker(self.repo, self.target, 48)))
        tree = self.git(self.remote, "mktree",
                        data=f"100644 blob {blob}\tledger.json\n".encode())
        self.genesis = self.git(self.remote, "commit-tree", tree, data=b"genesis\n")
        self.journal = self.client("first")
        self.git(self.remote, "update-ref", self.journal.ref, self.genesis)
        self.git(self.remote, "update-ref", "refs/heads/main", self.genesis)
        self.now = datetime(2026, 12, 3, 16, tzinfo=timezone.utc)
        self.policy = {"repository": self.repo, "default_branch": self.target,
                       "candidate_targets": [self.target]}
        self.cfg = {"mode": "shadow", "repository": self.repo, "target": self.target,
                    "allowed_paths": ["docs/example.md"], "integrator_ids": [42]}
        self.row = {"pr": 7, "target": self.target, "head": "b"*40,
                    "candidate": {"base": "a"*40, "sha": "c"*40, "tree": "d"*40},
                    "handoff": {"scope": "reviewed", "depends_on": [], "acceptance": "#48"},
                    "paths": ["docs/example.md"], "collisions": {}}
        self.binding = executor.binding(self.repo, self.row,
                         executor.digest({"integration": self.policy, "executor": self.cfg}))
        self.grant = {"intent": "merge", "binding": self.binding,
                      "expires": "2026-12-03T18:00:00Z"}
        self.review = {"id": 25, "user": {"id": 42}, "state": "APPROVED",
                       "author_association": "OWNER", "commit_id": self.row["head"],
                       "submitted_at": "2026-12-03T15:00:00Z",
                       "body": executor.MARKER + json.dumps(self.grant)}
        self.receipt = {"run_id": 1, "run_attempt": 2, "artifact_id": 3}
        self.protection = {"digest": "e"*64, "contexts": [["unit", 123]]}
        self.qa = {"#48": ["runtime QA outstanding"]}
        # Actual native verifier exercised against its existing API fixture.
        self.native = native_fixture.NativeResultTests()
        self.native.setUp()
        self.api = self.native.api
        self.native.unmerged()
        self.native.ref["object"]["sha"] = self.binding["base"]
        self.pr = {"number": 7, "user": {"id": 10}}
        self.api.pages = lambda path, *args: [self.review]
        self.rows = [self.row]
        self.start = self.journal.read().tip

    def client(self, name, anchor=None):
        local = self.root / (name + ".git")
        fixture.StorageTests.init(self, local)
        journal = storage.GitJournal(repository=self.repo, target=self.target,
                  ledger_issue=48, genesis=self.genesis, anchor=anchor or self.genesis,
                  git_dir=local, reducer=tx, guard=lambda **kw: True)
        # Isolated fixture only; no hosted enforcement claimed.
        journal.remote = str(self.remote)
        return journal

    def cycle(self, journal=None, **changes):
        mock = {"live_candidate": self.pr, "contributor_ids": {10},
                "receipt_for": self.receipt, "protection": self.protection}
        mock.update(changes)
        with patch.object(c.queue, "inventory", return_value={"rows": self.rows}), \
             patch.multiple(executor, **{name: unittest.mock.Mock(side_effect=value)
                            if isinstance(value, Exception) else unittest.mock.Mock(return_value=value)
                            for name, value in mock.items()}):
            return c.cycle(self.api, journal or self.journal, self.policy, self.cfg,
                           self.qa, clock=lambda: self.now)

    def persist(self, result, journal=None):
        # Fixture-only append of a proposal using the real storage and reducer.
        journal = journal or self.journal
        p = result["proposal"]
        e = p["event"]
        receipt = journal.append(expected_tip=p["expected_tip"], kind=e["kind"], tx=e["tx"],
                                 payload=e["payload"], now=e["time"])
        self.assertEqual(receipt["state"], "committed", receipt)
        return receipt["tip"]

    def reserve(self):
        result = self.cycle()
        self.assertEqual(result["state"], "shadow-reserve", result)
        self.assertFalse(result["write_enabled"])
        self.assertEqual(self.journal.read().tip, self.start)
        self.persist(result)
        return result["transaction"]

    def begin_fixture(self):
        ident = self.reserve()
        result = self.journal.append(expected_tip=self.journal.read().tip, kind="begin",
                   tx=ident, payload={"receipt": self.receipt}, now=c.timestamp(self.now))
        self.assertEqual(result["state"], "committed", result)
        return ident

    def merged(self):
        self.native.pull.update(state="closed", merged=True,
                     merged_at="2026-12-03T16:00:00Z",
                     merge_commit_sha=self.native.merge, merged_by={"id": 42})
        self.native.ref["object"]["sha"] = self.native.merge

    def test_actual_storage_reducer_authorization_reservation_restart(self):
        ident = self.reserve()
        tip = self.journal.read().tip
        restart = self.client("restart", tip)
        result = self.cycle(restart)
        self.assertEqual(result["state"], "shadow-ready", result)
        self.assertEqual(result["transaction"], ident)
        self.assertNotIn("proposal", result)
        self.assertEqual(restart.read().tip, tip)
        self.assertEqual(restart.read().view["records"][ident]["reservation"]["qa"], self.qa["#48"])
        self.assertEqual(self.git(self.remote, "rev-parse", "refs/heads/main"), self.genesis)

    def test_revoked_or_changed_receipt_holds_reserved(self):
        self.reserve()
        self.assertEqual(self.cycle(receipt_for=dict(self.receipt, run_attempt=3))["state"], "held")
        self.review["state"] = "DISMISSED"
        result = self.cycle()
        self.assertEqual(result["state"], "held")
        self.assertNotIn("proposal", result)

    def test_attempt_restart_open_pr_never_retries_or_selects(self):
        ident = self.begin_fixture()
        restart = self.client("restart", self.journal.read().tip)
        with patch.object(c.queue, "inventory", side_effect=AssertionError("must recover first")):
            result = c.cycle(self.api, restart, self.policy, self.cfg, self.qa,
                             clock=lambda: self.now)
        self.assertEqual(result["state"], "held")
        self.assertEqual(result["transaction"], ident)
        self.assertFalse(result["retry_allowed"])
        self.assertNotIn("proposal", result)

    def test_exact_result_reconciles_uncertain_and_preserves_qa(self):
        ident = self.begin_fixture()
        receipt = self.journal.append(expected_tip=self.journal.read().tip, kind="uncertain",
                          tx=ident, payload={"reason": "timeout"}, now=c.timestamp(self.now))
        self.assertEqual(receipt["state"], "committed")
        restart = self.client("restart", receipt["tip"])
        self.merged()
        result = self.cycle(restart)
        self.assertEqual(result["state"], "shadow-reconcile", result)
        self.assertEqual(result["qa"], self.qa["#48"])
        self.assertEqual(result["proposal"]["event"]["payload"]["actor"], "unknown")
        self.persist(result, restart)
        record = restart.read().view["records"][ident]
        self.assertEqual(record["state"], "integrated")
        self.assertEqual(record["reservation"]["qa"], self.qa["#48"])
        self.assertIsNone(restart.read().view["active"])
        self.assertEqual(self.cycle(restart)["state"], "blocked") # consumed grant

    def test_manual_exact_merge_before_begin(self):
        ident = self.reserve()
        self.merged()
        result = self.cycle()
        self.assertEqual(result["state"], "shadow-reconcile")
        self.persist(result)
        self.assertEqual(self.journal.read().view["records"][ident]["state"], "integrated")

    def test_divergent_actual_result_holds(self):
        self.begin_fixture()
        self.merged()
        self.native.commit["tree"]["sha"] = "9"*40
        result = self.cycle()
        self.assertEqual(result["state"], "held")
        self.assertNotIn("proposal", result)

    def test_expiry_only_cancels_unattempted_reservation(self):
        ident = self.reserve()
        self.now = datetime(2026, 12, 3, 18, tzinfo=timezone.utc)
        result = self.cycle()
        self.assertEqual(result["state"], "shadow-cancel")
        self.persist(result)
        self.assertEqual(self.journal.read().view["records"][ident]["state"], "cancelled")

    def test_expiry_cannot_cancel_attempt(self):
        self.begin_fixture()
        self.now = datetime(2026, 12, 3, 18, tzinfo=timezone.utc)
        result = self.cycle()
        self.assertEqual(result["state"], "held")
        self.assertNotIn("proposal", result)

    def test_pending_unapproved_multiple_and_missing_qa(self):
        self.assertEqual(self.cycle(receipt_for=executor.Stop("pending"))["state"], "idle")
        self.assertEqual(self.cycle(contributor_ids={10,42})["state"], "idle")
        self.rows = [self.row, self.row]
        self.assertEqual(self.cycle()["state"], "held")
        self.rows = [self.row]
        self.qa = {}
        self.assertEqual(self.cycle()["state"], "blocked")
        self.assertEqual(self.journal.read().tip, self.start)

    def test_storage_lease_change_blocks_proposal(self):
        original = self.journal.read
        def read():
            result = original()
            if not hasattr(self, "raced"):
                self.raced = True
                return result
            return storage.Snapshot("9"*40, result.commits, result.events, result.view)
        with patch.object(self.journal, "read", side_effect=read):
            result = self.cycle()
        self.assertEqual(result["state"], "blocked")
        self.assertNotIn("proposal", result)
        self.assertEqual(original().tip, self.start)

    def test_native_observation_change_blocks_reconciliation(self):
        self.begin_fixture()
        self.merged()
        original = c.native.acquire
        counter = 0
        def acquire(*args, **kwargs):
            nonlocal counter
            counter += 1
            result = original(*args, **kwargs)
            if counter == 2:
                result["state"] = "unavailable"
            return result
        with patch.object(c.native, "acquire", side_effect=acquire):
            result = self.cycle()
        self.assertEqual(result["state"], "held")
        self.assertNotIn("proposal", result)

    def test_shadow_only_and_guard_failure(self):
        self.cfg["mode"] = "write"
        self.assertEqual(self.cycle()["state"], "blocked")
        self.cfg["mode"] = "shadow"
        self.journal.guard = lambda **kw: False
        self.assertEqual(self.cycle()["state"], "blocked")

if __name__ == "__main__":
    unittest.main()
