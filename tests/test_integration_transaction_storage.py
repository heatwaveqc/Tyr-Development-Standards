import copy
import hashlib
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import integration_transaction_storage as m

def git(directory, *args, data=None):
    return subprocess.run(["git", "--git-dir", str(directory), *args],
                          input=data, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                          check=True).stdout.strip().decode("ascii")

class ReducerFixture:
    """Minimal storage interface fixture; actual domain reducer is PR #53."""
    @staticmethod
    def fold(events, repository, target):
        previous = "0"*64
        for n, event in enumerate(events, 1):
            if event["seq"] != n or event["previous"] != previous:
                raise ValueError("event chain invalid")
            previous = hashlib.sha256(m.canonical(event)).hexdigest()
        return {"previous": previous, "count": len(events)}
    @classmethod
    def propose(cls, events, repository, target, kind, tx, payload, now, expected):
        if cls.fold(events, repository, target)["previous"] != expected:
            raise ValueError("stale event chain")
        return {"seq": len(events)+1, "previous": expected, "kind": kind,
                "tx": tx, "payload": payload, "time": now}

class StorageTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.repo, self.target = "owner/repo", "main"
        self.remote = self.root / "remote.git"
        self.init(self.remote)
        git(self.remote, "config", "receive.denyNonFastForwards", "true")
        git(self.remote, "config", "receive.denyDeletes", "true")
        blob = git(self.remote, "hash-object", "-w", "--stdin",
                   data=m.canonical(m.marker(self.repo, self.target, 48)))
        tree = git(self.remote, "mktree",
                   data=f"100644 blob {blob}\tledger.json\n".encode())
        self.genesis = git(self.remote, "commit-tree", tree, data=b"genesis\n")
        self.store = self.client("first")
        git(self.remote, "update-ref", self.store.ref, self.genesis)
        # A real target ref must stay untouched by journal operations.
        git(self.remote, "update-ref", "refs/heads/main", self.genesis)

    def init(self, path):
        subprocess.run(["git", "init", "--bare", str(path)], check=True,
                       stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        git(path, "config", "user.name", "Test fixture")
        git(path, "config", "user.email", "fixture@example.invalid")

    def guard(self, **args):
        return (args["identity"] == m.marker(self.repo, self.target, 48)
                and git(self.remote, "config", "receive.denyNonFastForwards") == "true"
                and git(self.remote, "config", "receive.denyDeletes") == "true")

    def client(self, name, anchor=None, guard=None):
        local = self.root / (name + ".git")
        self.init(local)
        store = m.GitJournal(repository=self.repo, target=self.target,
                             ledger_issue=48, genesis=self.genesis,
                             anchor=anchor or self.genesis, git_dir=local,
                             reducer=ReducerFixture, guard=guard or self.guard)
        # Fixture transport only. Production constructor derives HTTPS URL.
        store.remote = str(self.remote)
        return store

    def append(self, store=None, expected=None, kind="reserve"):
        store = store or self.store
        return store.append(expected_tip=expected or store.read().tip, kind=kind,
                            tx="a"*64, payload={"receipt": 7},
                            now="2026-12-03T16:00:00Z")

    def test_durable_restart_and_exact_readback(self):
        first = self.append()
        self.assertEqual(first["state"], "committed")
        self.assertTrue(first["write_confirmed"])
        restart = self.client("restart", anchor=first["tip"])
        read = restart.read()
        self.assertEqual(read.commits, (self.genesis, first["tip"]))
        self.assertEqual(read.events[0]["kind"], "reserve")
        second = self.append(restart, kind="begin")
        self.assertEqual(second["state"], "committed")
        self.assertEqual(len(self.store.read().events), 2)
        self.assertEqual(git(self.remote, "rev-parse", "refs/heads/main"), self.genesis)

    def test_stale_lease_and_missing_enforcement(self):
        self.assertEqual(self.append()["state"], "committed")
        self.assertEqual(self.append(expected=self.genesis)["state"], "blocked")
        blocked = self.client("denied", guard=lambda **kw: False)
        result = self.append(blocked, expected=self.genesis)
        self.assertEqual(result["state"], "blocked")
        self.assertFalse(result["write_confirmed"])

    def test_competing_sibling_push_cannot_overwrite(self):
        other = self.client("other")
        original = self.store._push
        winner = {}
        def race(candidate):
            winner.update(self.append(other, expected=self.genesis, kind="other"))
            original(candidate)
        self.store._push = race
        result = self.append(expected=self.genesis)
        self.assertEqual(winner["state"], "committed")
        self.assertEqual(result["state"], "uncertain")
        self.assertFalse(result["retry_allowed"])
        self.assertEqual(self.store.read().tip, winner["tip"])
        self.assertEqual(len(self.store.read().events), 1)

    def test_identical_concurrent_events_have_distinct_write_candidates(self):
        other = self.client("identical")
        original = self.store._push
        winner = {}
        def race(candidate):
            winner.update(self.append(other, expected=self.genesis))
            self.assertNotEqual(candidate, winner["candidate"])
            original(candidate)
        self.store._push = race
        result = self.append(expected=self.genesis)
        self.assertEqual(winner["state"], "committed")
        self.assertEqual(result["state"], "uncertain")
        self.assertFalse(result["write_confirmed"])
        self.assertEqual(len(self.store.read().events), 1)

    def test_up_to_date_response_cannot_confirm_write(self):
        first = self.append()
        with self.assertRaisesRegex(m.StorageStop, "did not confirm"):
            self.store._push(first["candidate"])

    def test_response_lost_after_native_append(self):
        original = self.store._push
        def lost(candidate):
            original(candidate)
            raise subprocess.TimeoutExpired("git push", 90)
        self.store._push = lost
        result = self.append()
        self.assertEqual(result["state"], "uncertain")
        self.assertFalse(result["write_confirmed"])
        restarted = self.client("restart", anchor=result["candidate"])
        self.assertEqual(restarted.read().tip, result["candidate"])
        self.assertEqual(len(restarted.read().events), 1)

    def test_successful_push_but_readback_moves(self):
        other = self.client("other")
        original = self.store._push
        def race(candidate):
            original(candidate)
            self.assertEqual(self.append(other, kind="later")["state"], "committed")
        self.store._push = race
        result = self.append()
        self.assertEqual(result["state"], "uncertain")
        self.assertFalse(result["write_confirmed"])
        self.assertIn(result["candidate"], self.store.read().commits)
        self.assertEqual(len(self.store.read().events), 2)

    def test_anchor_detects_rewind(self):
        first = self.append()
        self.assertEqual(first["state"], "committed")
        restarted = self.client("restart", anchor=first["tip"])
        # Simulate a misconfigured or compromised administrative writer.
        # update-ref here is local fixture setup, not production adapter code.
        git(self.remote, "update-ref", self.store.ref, self.genesis)
        with self.assertRaisesRegex(m.StorageStop, "rolled back"):
            restarted.read()

    def test_missing_ref_not_created(self):
        git(self.remote, "update-ref", "-d", self.store.ref)
        result = self.append(expected=self.genesis)
        self.assertEqual(result["state"], "blocked")
        self.assertEqual(git(self.remote, "for-each-ref", self.store.ref), "")

    def test_wrong_genesis_marker_and_noncanonical_event(self):
        first = self.append()
        self.assertEqual(first["state"], "committed")
        wrong = self.client("wrong")
        wrong.identity = m.marker(self.repo, self.target, 49)
        wrong.guard = lambda **kw: True
        with self.assertRaisesRegex(m.StorageStop, "marker mismatch"):
            wrong.read()
        with self.assertRaises(m.StorageStop):
            m.parse(b'{"a":1,"a":2}\n')
        with self.assertRaises(m.StorageStop):
            m.parse(b'{ "a": 1 }\n')

    def test_malformed_history_does_not_pass(self):
        read = self.store.read()
        marker_blob = git(self.remote, "hash-object", "-w", "--stdin",
                          data=m.canonical(m.marker(self.repo, self.target, 48)))
        event_blob = git(self.remote, "hash-object", "-w", "--stdin",
                         data=m.canonical({"seq": 2, "previous": "0"*64}))
        tree = git(self.remote, "mktree",
                   data=(f"100644 blob {event_blob}\tevent.json\n"
                         f"100644 blob {marker_blob}\tledger.json\n").encode())
        bad = git(self.remote, "commit-tree", tree, "-p", read.tip, data=b"bad\n")
        git(self.remote, "update-ref", self.store.ref, bad)
        with self.assertRaises(ValueError):
            self.store.read()

    def test_multi_parent_history_rejected(self):
        tree = git(self.remote, "rev-parse", self.genesis + "^{tree}")
        sibling = git(self.remote, "commit-tree", tree, "-p", self.genesis, data=b"other\n")
        merge = git(self.remote, "commit-tree", tree, "-p", self.genesis,
                    "-p", sibling, data=b"merge\n")
        git(self.remote, "update-ref", self.store.ref, merge)
        with self.assertRaisesRegex(m.StorageStop, "single-parent"):
            self.store.read()

    def test_enforcement_lost_before_push(self):
        stages = []
        def guard(**kw):
            stages.append(kw["stage"])
            return kw["stage"] != "before-push"
        denied = self.client("lost", guard=guard)
        result = self.append(denied, expected=self.genesis)
        self.assertEqual(result["state"], "blocked")
        self.assertIn("before-push", stages)
        self.assertEqual(self.store.read().tip, self.genesis)

if __name__ == "__main__":
    unittest.main()
