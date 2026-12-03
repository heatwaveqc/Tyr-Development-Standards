import sys
import unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
import integration_queue as q
import json

class QueueTest(unittest.TestCase):
    def setUp(self):
        self.h={"schema":1,"head":"a"*40,"target":"dev/progression","writer":"engine","depends_on":[2],"acceptance":"#4","scope":"source repair"}
        self.pr={"number":3,"head":{"sha":"a"*40},"base":{"ref":"dev/progression","sha":"b"*40},"draft":False,"mergeable":True,"labels":[{"name":q.READY}]}
        self.pr["body"]="<!-- tyr-integration\n"+json.dumps(self.h)+"\n-->"
    def test_handoff(self):
        self.assertEqual(q.handoff(self.pr),self.h)
        for key,value in [("head","c"*40),("target","main"),("depends_on",[3]),("depends_on",[2,2]),("depends_on",[True]),("schema",True)]:
            bad=dict(self.h,**{key:value})
            with self.assertRaises(ValueError):
                q.handoff(dict(self.pr,body="<!-- tyr-integration\n"+json.dumps(bad)+"\n-->"))
        with self.assertRaises(ValueError): q.handoff(dict(self.pr,body=self.pr["body"]*2))
    def test_gate(self):
        green=[{"status":"completed","conclusion":"success"}]
        self.assertEqual(q.disposition(self.pr,self.h,[{"merged":True}],green,"b"*40,True,{}),[])
        reasons=q.disposition(dict(self.pr,draft=True),None,[{"merged":False}],[],"c"*40,None,{"x":[2]})
        self.assertEqual(len(reasons),7)
        self.assertIn("head checks pending/failed",q.disposition(self.pr,self.h,[],[{"status":"completed","conclusion":"failure"}],"b"*40,True,{}))
    def test_latest(self):
        rows=[dict(id=i,name="compile",app={"id":7},status="completed",conclusion=c) for i,c in [(1,"failure"),(2,"success")]]
        self.assertEqual(q.latest_checks(rows)[0]["conclusion"],"success")


# Phase 1 transaction journal tests run in the existing integration queue
# regression suite until the always-running Standards gate is adopted.
import integration_transaction as tx

class TransactionTests(unittest.TestCase):
    def setUp(self):
        self.repo, self.target = "owner/repo", "main"
        self.now = "2026-12-03T16:00:00Z"
        self.snapshot = {"repository": self.repo, "target": self.target, "pr": 7,
                         "head": "b"*40, "base": "a"*40, "candidate": "c"*40,
                         "tree": "d"*40, "scope": "e"*64, "paths": "f"*64, "policy": "1"*64}
        self.auth = {"review_id": 25, "integrator_id": 42, "binding": self.snapshot,
                     "expires": "2026-12-03T18:00:00Z"}
        self.receipt = {"run_id": 10, "run_attempt": 1, "artifact_id": 99}
        self.value = tx.reservation(self.auth, self.snapshot, self.receipt, "#48", ["runtime pending"])
        self.id = tx.transaction_id(self.value)
        self.events = []

    def view(self):
        return tx.fold(self.events, self.repo, self.target)

    def append(self, kind, payload, ident=None, now=None, expected=None):
        event = tx.propose(self.events, self.repo, self.target, kind, ident or self.id,
                           payload, now or self.now, expected or self.view()["previous"])
        self.events.append(event)
        return event

    def reserve(self):
        return self.append("reserve", self.value)

    def begin(self):
        return self.append("begin", {"receipt": self.receipt})

    def observed(self):
        return {"repository": self.repo, "target": self.target, "pr": 7,
                "head": self.snapshot["head"], "merged": True, "merge_commit": "2"*40,
                "tree": self.snapshot["tree"], "parents": ["a"*40, "b"*40],
                "target_tip": "3"*40, "target_contains_merge": True, "actor": "unknown"}

    def test_reservation_and_restart(self):
        self.reserve()
        self.assertEqual(tx.recovery(self.view())["action"], "reverify-before-begin")
        self.begin()
        self.assertEqual(tx.recovery(self.view())["action"], "reconcile-native-result-no-retry")
        restored = [tx.decode(tx.encode(e)) for e in self.events]
        self.assertEqual(tx.fold(restored, self.repo, self.target), self.view())
        with self.assertRaises(ValueError):
            self.begin()

    def test_uncertain_never_retries_or_releases(self):
        self.reserve()
        self.begin()
        self.append("uncertain", {"reason": "timeout"})
        for kind, payload in (("begin", {"receipt": self.receipt}),
                              ("cancel", {"reason": "revoked"}),
                              ("reject", {"reason": "definitive-no-write"}),
                              ("halt", {"reason": "manual-divergence"}),
                              ("reserve", self.value)):
            with self.subTest(kind=kind), self.assertRaises(ValueError):
                self.append(kind, payload)
        self.assertEqual(self.view()["active"], self.id)

    def test_actual_native_merge_and_qa(self):
        self.reserve()
        self.begin()
        self.append("uncertain", {"reason": "interrupted"})
        self.append("integrate", self.observed())
        view = self.view()
        self.assertIsNone(view["active"])
        self.assertEqual(view["records"][self.id]["state"], "integrated")
        self.assertEqual(view["records"][self.id]["reservation"]["qa"], ["runtime pending"])
        self.assertEqual(view["records"][self.id]["last"]["payload"]["actor"], "unknown")
        with self.assertRaises(ValueError):
            self.reserve()

    def test_manual_writer_exact_result_before_begin(self):
        self.reserve()
        self.append("integrate", dict(self.observed(), actor="manual"))
        self.assertEqual(self.view()["records"][self.id]["state"], "integrated")

    def test_divergent_manual_or_executor_results_stop(self):
        self.reserve()
        self.begin()
        for change in ({"tree": "9"*40}, {"parents": ["b"*40, "a"*40]},
                       {"merged": False}, {"target_contains_merge": False},
                       {"head": "9"*40}, {"target": "develop"}, {"pr": 8}):
            with self.subTest(change=change), self.assertRaises(ValueError):
                self.append("integrate", dict(self.observed(), **change))
        self.assertEqual(self.view()["active"], self.id)

    def test_cancel_expiry_and_native_rejection(self):
        self.reserve()
        with self.assertRaises(ValueError):
            self.append("begin", {"receipt": self.receipt}, now="2026-12-03T18:00:00Z")
        self.append("cancel", {"reason": "expired"}, now="2026-12-03T18:00:00Z")
        self.assertIsNone(self.view()["active"])
        self.events = []
        self.reserve()
        self.begin()
        self.append("reject", {"reason": "native-protection-rejected"})
        self.assertEqual(self.view()["records"][self.id]["state"], "rejected")
        with self.assertRaises(ValueError):
            self.reserve()

    def test_conflicting_reservations_and_stale_lease(self):
        self.reserve()
        other = dict(self.snapshot, pr=8, head="9"*40)
        value = tx.reservation(dict(self.auth, review_id=26, binding=other), other,
                               self.receipt, "#48", [])
        with self.assertRaises(ValueError):
            self.append("reserve", value, ident=tx.transaction_id(value))
        with self.assertRaises(ValueError):
            self.append("begin", {"receipt": self.receipt}, expected="0"*64)

    def test_changed_receipt_does_not_create_new_transaction(self):
        self.reserve()
        self.append("cancel", {"reason": "revoked"})
        other = tx.reservation(self.auth, self.snapshot, dict(self.receipt, run_attempt=2), "#48", [])
        self.assertEqual(tx.transaction_id(other), self.id)
        with self.assertRaises(ValueError):
            self.append("reserve", other)

    def test_chain_tamper_and_duplicates(self):
        first = self.reserve()
        second = self.begin()
        for events in ([second], [first, first], [first, dict(second, previous="9"*64)],
                       [first, dict(second, time="2026-12-03T15:00:00Z")]):
            with self.subTest(events=events), self.assertRaises(ValueError):
                tx.fold(events, self.repo, self.target)
        with self.assertRaises(ValueError):
            tx.decode(tx.MARKER + '{"schema":1,"schema":1}')


if __name__=="__main__": unittest.main()
