import copy
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
import integration_advance_controller as a
import integration_native_clean as clean
import integration_ordinary_receipt as ordinary
from test_integration_native_clean import API,Writer,configuration,POLICY,SNAP,AUTH,RECEIPT,ROW

class AdvanceWriter(Writer):
    def __init__(self,api):
        super().__init__(api)
        self.updates=[]
        self.dispatches=[]
        self.update_error=None
        self.dispatch_error=None
    def update_feature(self,pr,head):
        self.updates.append((pr,head))
        if self.update_error:
            raise self.update_error
    def dispatch_ci(self,branch,snapshot):
        self.dispatches.append((branch,copy.deepcopy(snapshot)))
        if self.dispatch_error:
            raise self.dispatch_error

class AdvanceControllerTests(unittest.TestCase):
    def setUp(self):
        self.api=API()
        self.cfg=configuration("native")
        self.cfg["allow_clean_advance"]=True
        self.api.responses={"/issues/48":{"number":48,"id":100,"repository_url":self.api.root,
            "url":self.api.root+"/issues/48","state":"open","comments":0},"/issues/48/comments":[]}
        self.writer=AdvanceWriter(self.api)
        self.handoff={"schema":1,"head":SNAP["head"],"target":"main","writer":"feature",
                      "depends_on":[],"acceptance":"#48","scope":"docs"}
        self.original=dict(SNAP,scope=clean.existing.digest(self.handoff),
                           paths=clean.existing.digest(ROW["paths"]),
                           policy=clean.existing.digest({"integration":POLICY,"executor":self.cfg}))
        self.binding=dict(self.original,advance={"mode":"one-clean-target-advance","branch":"feature/test",
                                                 "delta":"6"*64,"max_advances":1})
        self.auth=copy.deepcopy(AUTH)
        self.auth["binding"]=self.binding
        self.new_base,self.new_tree,self.new_head,self.candidate=("7"*40,"8"*40,"9"*40,"a"*40)
        self.proof={"schema":1,"binding":self.binding,"base":self.new_base,"head":SNAP["head"],
                    "tree":self.new_tree,"parents":[SNAP["head"],self.new_base],
                    "target_paths":["docs/other.md"],"feature_delta":"6"*64,"fresh_ci_required":True}
        self.plan={"authorization":self.auth,"handoff":self.handoff,"proof":self.proof,
                   "receipt":copy.deepcopy(RECEIPT),"qa":[]}
        self.row=dict(ROW,head=self.new_head,branch="feature/test",
                      handoff=dict(self.handoff,head=self.new_head),
                      candidate={"sha":self.candidate,"base":self.new_base,
                                 "head":self.new_head,"tree":self.new_tree})
        self.snap=dict(self.original,head=self.new_head,base=self.new_base,candidate=self.candidate,
                       tree=self.new_tree,scope=clean.existing.digest(self.row["handoff"]))
        self.fresh=dict(RECEIPT,head=self.new_head,base=self.new_base,candidate=self.candidate,
                        tree=self.new_tree,run_id=21,job_id=41,check_run_id=41)
        self.result={"pr":9,"state":"shadow-pass","snapshot":self.snap,"receipt":self.fresh,
                     "authorization":self.auth,"baseline":"5"*64}
        self.key=a.key_for(self.auth)
        for name,value in (("discover",[self.binding]),("plan",self.plan),
                           ("check_authority",self.auth),("derived_row",self.row),
                           ("target",self.new_base)):
            p=patch.object(a,name,return_value=value)
            setattr(self,name,p.start())
            self.addCleanup(p.stop)
        for obj,name,value in ((ordinary,"workflow",10),(ordinary,"run_inventory",[]),
                              (clean,"evaluate",self.result)):
            p=patch.object(obj,name,return_value=value)
            setattr(self,name,p.start());self.addCleanup(p.stop)
    def run_once(self):
        return clean.run_once(self.api,POLICY,self.cfg,lambda _:b"",qa={"#48":[]},
                              run_id=70,run_attempt=1,writer=self.writer,trust=lambda:None)
    def observed(self):
        self.assertEqual(self.run_once()["state"],"awaiting-advance")
        self.assertEqual(self.run_once()["state"],"advance-observed")
    def test_native_config_read_only_advance_never_writes(self):
        self.plan.return_value=dict(self.plan.return_value,
                                    queue_evidence={"paths_digest":"1"*64,"path_count":0})
        result=clean.run_once(self.api,POLICY,self.cfg,lambda _:b"",qa={"#48":[]},
                              run_id=70,run_attempt=1,observe_only=True)
        self.assertEqual(result["state"],"shadow-advance")
        self.assertTrue(self.plan.call_args.kwargs["observe_only"])
        self.assertEqual(self.api.responses["/issues/48/comments"],[])
        self.assertEqual(self.writer.updates,[])
        self.assertEqual(self.writer.dispatches,[])
        self.assertEqual(self.writer.calls,[])

    def test_one_advance_dispatch_and_exact_merge(self):
        self.observed()
        self.assertEqual(self.writer.updates,[(9,SNAP["head"])])
        self.assertEqual(self.run_once()["state"],"awaiting-fresh-ci")
        self.assertEqual(self.writer.dispatches,[("feature/test",self.snap)])
        self.assertEqual(self.run_once()["state"],"awaiting-fresh-ci")
        self.assertEqual(len(self.writer.dispatches),1)
        self.run_inventory.return_value=[{"id":21,"status":"completed","conclusion":"success"}]
        with patch.object(clean.native,"acquire",return_value={"state":"integrated","merge_commit":"f"*40}):
            self.assertEqual(self.run_once()["state"],"integrated")
        self.assertEqual(self.writer.calls,[(9,self.new_head)])
        attempts,consumed=clean.records(self.api,self.cfg)
        self.assertEqual(consumed,{123})
        before=next(iter(attempts.values()))["before"]
        self.assertEqual(before["advance_key"],self.key)
        self.assertEqual(before["authorization"],self.auth)
        self.assertEqual(before["receipt"],self.fresh)
        # No second update even if grant discovery were to return the same
        # original command: real discover excludes used IDs.
        self.discover.return_value=[]
        with patch.object(clean.queue,"inventory",return_value={"rows":[]}):
            self.assertEqual(self.run_once()["state"],"idle")
        self.assertEqual(len(self.writer.updates),1)
    def test_shadow_does_not_update_or_write(self):
        self.cfg["mode"]="shadow"
        self.assertEqual(self.run_once()["state"],"shadow-advance")
        self.assertEqual(self.writer.updates,[])
        self.assertEqual(self.writer.dispatches,[])
        self.assertEqual(self.writer.calls,[])
        self.assertEqual(self.api.responses["/issues/48/comments"],[])
    def test_uncertain_update_not_reissued(self):
        self.writer.update_error=OSError("lost response")
        self.assertEqual(self.run_once()["state"],"hold")
        self.derived_row.side_effect=ValueError("still old head")
        self.assertEqual(self.run_once()["state"],"hold")
        self.assertEqual(len(self.writer.updates),1)
        self.derived_row.side_effect=None
        self.assertEqual(self.run_once()["state"],"advance-observed")
    def test_failed_ci_stops_without_retry(self):
        self.observed()
        self.run_inventory.return_value=[{"id":22,"status":"completed","conclusion":"failure"}]
        self.assertEqual(self.run_once()["state"],"advance-stopped")
        self.assertEqual(self.writer.calls,[])
        self.assertEqual(self.writer.dispatches,[])
        self.assertEqual(a.records(self.api,self.cfg,clean)[0][self.key]["stop"]["reason"],"failed-ci")
    def test_revoked_grant_after_observation_stops(self):
        self.observed()
        self.check_authority.side_effect=ValueError("revoked")
        self.assertEqual(self.run_once()["state"],"advance-stopped")
        self.assertEqual(self.writer.dispatches,[])
        self.assertEqual(self.writer.calls,[])
    def test_target_moved_after_observation_requires_review(self):
        self.observed()
        self.target.return_value="b"*40
        self.derived_row.side_effect=ValueError("target moved")
        self.assertEqual(self.run_once()["state"],"advance-stopped")
        self.assertEqual(self.writer.calls,[])
    def test_lost_dispatch_response_never_dispatches_again(self):
        self.observed()
        self.writer.dispatch_error=OSError("lost")
        self.assertEqual(self.run_once()["state"],"hold")
        self.assertEqual(self.run_once()["state"],"awaiting-fresh-ci")
        self.assertEqual(len(self.writer.dispatches),1)
    def test_native_pr_ci_already_pending_avoids_dispatch(self):
        self.observed()
        self.run_inventory.return_value=[{"id":21,"status":"queued","conclusion":None}]
        self.assertEqual(self.run_once()["state"],"awaiting-fresh-ci")
        self.assertEqual(self.writer.dispatches,[])
    def placeholder(self):
        self.run_inventory.return_value=[{"id":22,"status":"completed","conclusion":"action_required"}]
        evidence={"run_id":22,"check_suite_id":30,"head":self.new_head,
                  "base":self.new_base,"candidate":self.candidate,"tree":self.new_tree}
        return patch.object(ordinary,"approval_placeholder",return_value=evidence)

    def test_verified_placeholder_dispatches_once_then_exact_ci_can_merge(self):
        self.observed()
        with self.placeholder():
            result=self.run_once()
            self.assertEqual(result["state"],"awaiting-fresh-ci")
            self.assertEqual(result["ci_placeholder_run_id"],22)
            self.assertEqual(self.writer.dispatches,[("feature/test",self.snap)])
            self.assertEqual(self.run_once()["state"],"awaiting-fresh-ci")
            self.assertEqual(len(self.writer.dispatches),1)
        self.run_inventory.return_value=[{"id":22,"status":"completed","conclusion":"action_required"},
                                         {"id":23,"status":"completed","conclusion":"success"}]
        with patch.object(clean.native,"acquire",return_value={"state":"integrated","merge_commit":"f"*40}):
            self.assertEqual(self.run_once()["state"],"integrated")
        self.assertEqual(len(self.writer.calls),1)

    def test_unverified_placeholder_holds_without_dispatch_or_merge(self):
        self.observed()
        with self.placeholder() as proof:
            proof.side_effect=ordinary.ReceiptStop("unverified")
            self.assertEqual(self.run_once()["state"],"hold")
        self.assertEqual(self.writer.dispatches,[])
        self.assertEqual(self.writer.calls,[])
        self.assertIsNone(a.records(self.api,self.cfg,clean)[0][self.key]["ci"])

    def test_changed_placeholder_after_checkpoint_never_dispatches_or_retries(self):
        self.observed()
        with self.placeholder() as proof:
            evidence=proof.return_value
            proof.side_effect=[evidence,evidence,ordinary.ReceiptStop("job appeared")]
            self.assertEqual(self.run_once()["state"],"hold")
        self.assertIsNotNone(a.records(self.api,self.cfg,clean)[0][self.key]["ci"])
        with self.placeholder():
            self.assertEqual(self.run_once()["state"],"awaiting-fresh-ci")
        self.assertEqual(self.writer.dispatches,[])
        self.assertEqual(self.writer.calls,[])

    def test_placeholder_with_other_run_does_not_dispatch(self):
        self.observed()
        with self.placeholder():
            self.run_inventory.return_value.append({"id":21,"status":"queued","conclusion":None})
            self.assertEqual(self.run_once()["state"],"hold")
        self.assertEqual(self.writer.dispatches,[])

    def test_stale_green_never_merges(self):
        self.observed()
        self.run_inventory.return_value=[{"id":21,"status":"completed","conclusion":"success"}]
        self.evaluate.return_value={"state":"blocked","reason":"exact receipt mismatch"}
        self.assertEqual(self.run_once()["state"],"hold")
        self.assertEqual(self.writer.calls,[])
    def test_derived_record_must_match_exact_scope(self):
        self.observed()
        record=a.records(self.api,self.cfg,clean)[0][self.key]
        for key in ("head","base","tree","scope","paths","policy"):
            with self.assertRaises(ValueError):
                a.verify_merge_link(record,dict(self.snap,**{key:"f"*len(self.snap[key])}),self.auth)
    def test_disabled_config_holds_existing_update(self):
        self.assertEqual(self.run_once()["state"],"awaiting-advance")
        self.cfg["allow_clean_advance"]=False
        self.assertEqual(self.run_once()["state"],"hold")
        self.assertEqual(len(self.writer.updates),1)
    def test_disabled_config_preserves_terminal_records_and_skips_advancement(self):
        self.observed()
        self.check_authority.side_effect=ValueError("revoked")
        self.assertEqual(self.run_once()["state"],"advance-stopped")
        before=copy.deepcopy(self.api.responses["/issues/48/comments"])
        self.cfg["allow_clean_advance"]=False
        with patch.object(a,"cycle",side_effect=AssertionError("advance disabled")) as cycle, \
             patch.object(clean.queue,"inventory",return_value={"rows":[]}):
            self.assertEqual(self.run_once()["state"],"idle")
        cycle.assert_not_called()
        self.assertEqual(self.api.responses["/issues/48/comments"],before)
        self.assertEqual(a.records(self.api,self.cfg,clean)[0][self.key]["stop"]["reason"],"authorization-ended")
        self.assertEqual(len(self.writer.updates),1)
        self.assertEqual(self.writer.dispatches,[])
        self.assertEqual(self.writer.calls,[])

    def test_native_routes_and_exact_payloads(self):
        w=clean.NativeWriter(self.api)
        with patch.object(w,"request") as send:
            w.update_feature(9,SNAP["head"])
            send.assert_called_once_with("/pulls/9/update-branch","PUT",{"expected_head_sha":SNAP["head"]})
            send.reset_mock()
            w.dispatch_ci("feature/test",self.snap)
            self.assertEqual(send.call_args.args[0],"/actions/workflows/standards-gate.yml/dispatches")
            self.assertEqual(send.call_args.args[2]["inputs"]["candidate"],self.candidate)
            with self.assertRaises(ValueError):
                w.dispatch_ci("main",self.snap)

if __name__=="__main__":
    unittest.main()
