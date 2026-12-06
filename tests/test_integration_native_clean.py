import copy
import json
import sys
import unittest
from pathlib import Path
from unittest.mock import patch
from urllib.error import HTTPError
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
import integration_native_clean as m
import integration_ordinary_receipt as ordinary

class API:
    def __init__(self):
        self.root="https://api.github.com/repos/"+m.REPO
        self.responses={}
    def get(self,path):
        value=self.responses[path]
        if isinstance(value,Exception):
            raise value
        return copy.deepcopy(value)
    def pages(self,path,key=None):
        value=self.get(path)
        return value[key] if key else value

def configuration(mode="shadow"):
    return {"schema":1,"mode":mode,"repository":m.REPO,"target":"main",
        "tooling_sha":"1"*40,"candidate_workflow_blob":"2"*40,"caller":"native-clean.yml",
        "allowed_paths":["docs/example.md"],"integrator_ids":[42],
        "authorization":{"mode":"issue-comment","issue_number":48,"issue_id":100,"allowed_app_ids":[None]},
        "baseline":{"ruleset_id":7,"verified_at":"2026-12-03T16:00:00Z",
            "evidence":"https://github.com/"+m.REPO+"/issues/48#issuecomment-123",
            "no_bypass":True,"rules":[{"type":"deletion"},{"type":"non_fast_forward"},
                {"type":"pull_request","parameters":{"required_approving_review_count":0,
                    "require_code_owner_review":False,"require_last_push_approval":False,
                    "required_review_thread_resolution":False,"dismiss_stale_reviews_on_push":False,
                    "allowed_merge_methods":["merge","squash","rebase"],"required_reviewers":[],
                    "require_extra_approval_for_unattributed_changes":True}},
                {"type":"required_status_checks","parameters":{"strict_required_status_checks_policy":True,
                    "do_not_enforce_on_create":False,"required_status_checks":[
                    {"context":ordinary.CONTEXT,"integration_id":ordinary.APP_ID}]}}]},
        "ledger":{"issue_number":48,"issue_id":100,"writer_id":99,"app_ids":[None]}}

POLICY={"repository":m.REPO,"default_branch":"main","targets":["main"],"ledger_issue":48}
BASE,HEAD,CANDIDATE,TREE=("a"*40,"b"*40,"c"*40,"d"*40)
ROW={"pr":9,"head":HEAD,"target":"main","paths":["docs/example.md"],"candidate":{"sha":CANDIDATE,
    "base":BASE,"head":HEAD,"tree":TREE},"handoff":{"acceptance":"#48"}}
SNAP={"repository":m.REPO,"target":"main","pr":9,"head":HEAD,"base":BASE,"candidate":CANDIDATE,
      "tree":TREE,"scope":"1"*64,"paths":"2"*64,"policy":"3"*64}
RECEIPT={"kind":"ordinary-pr","run_id":20,"run_attempt":1,"job_id":40,"check_run_id":40,
         "check_suite_id":30,"workflow_id":10,"workflow_blob":"2"*40,"context":ordinary.CONTEXT,
         "app_id":ordinary.APP_ID,"head":HEAD,"base":BASE,"candidate":CANDIDATE,"tree":TREE}
AUTH={"review_id":123,"integrator_id":42,"binding":SNAP,"expires":"2026-12-03T20:00:00Z",
      "control":{"source":"issue-comment","issue_number":48,"issue_id":100,"app_id":None,
          "created_at":"2026-12-03T16:00:00Z","command_digest":"4"*64,
          "review":{"mode":"fresh-context","scope":"docs","checks":["required CI pending"],"exceptions":[]}}}
PASS={"pr":9,"state":"shadow-pass","snapshot":SNAP,"receipt":RECEIPT,"authorization":AUTH,"baseline":"5"*64}

def merge_setting_receipt(value=True):
    return {"kind":"nonsecret","value":value,"verified_at":"2026-12-03T19:38:30Z",
            "verified_by":"heatwaveqc","workstream":"Standards integration",
            "authorization":"https://github.com/"+m.REPO+"/issues/51",
            "evidence":"https://github.com/"+m.REPO+"/issues/48#issuecomment-7390008108"}

def settings_markdown(receipt=None):
    return m.settings_mirror.render({"schema":1,"repository":m.REPO,"settings":{
        "repository.allow_merge_commit":receipt if receipt is not None else merge_setting_receipt()}},m.REPO)

class BaselineTests(unittest.TestCase):
    def setUp(self):
        self.api=API()
        self.cfg=configuration()
        rules=self.cfg["baseline"]["rules"]
        self.api.responses={"":{"full_name":m.REPO,"default_branch":"main","allow_merge_commit":True},
            "/branches/main":{"name":"main","protected":True,"protection":{"enabled":False}},
            "/rules/branches/main":[dict(r,ruleset_id=7,ruleset_source_type="Repository",ruleset_source=m.REPO) for r in rules],
            "/rulesets/7":{"id":7,"enforcement":"active","conditions":{"ref_name":{"include":["refs/heads/main"],"exclude":[]}},
                           "rules":copy.deepcopy(rules)}}
    def test_read_only_redaction_is_not_a_gate(self):
        self.assertEqual(m.baseline(self.api,self.cfg),m.existing.digest(self.cfg["baseline"]))
        self.api.responses["/rulesets/7"]=HTTPError(self.api.root,403,"hidden",None,None)
        self.assertEqual(m.baseline(self.api,self.cfg),m.existing.digest(self.cfg["baseline"]))
    def test_merge_setting_omission_requires_reviewed_attestation(self):
        repo=self.api.responses[""]
        # Legacy baseline continues to require a visible affirmative field.
        self.assertEqual(m.baseline(self.api,self.cfg),m.existing.digest(self.cfg["baseline"]))
        del repo["allow_merge_commit"]
        with self.assertRaises(ValueError):
            m.baseline(self.api,self.cfg)
        self.cfg=m.config_from_mirror(self.cfg,POLICY,settings_markdown())
        self.assertEqual(m.baseline(self.api,self.cfg),m.existing.digest(self.cfg["baseline"]))
        repo["allow_merge_commit"]=True
        self.assertEqual(m.baseline(self.api,self.cfg),m.existing.digest(self.cfg["baseline"]))

    def test_visible_merge_setting_contradiction_never_falls_back(self):
        self.cfg=m.config_from_mirror(self.cfg,POLICY,settings_markdown())
        for invalid in (False,None,1,"true",[],{}):
            with self.subTest(value=invalid):
                self.api.responses[""]["allow_merge_commit"]=invalid
                with self.assertRaises(ValueError):
                    m.baseline(self.api,self.cfg)

    def test_invalid_merge_setting_attestation_holds_even_with_visible_true(self):
        for invalid in (False,None,1,"true",[],{}):
            with self.subTest(value=invalid):
                self.cfg["baseline"]["merge_setting_receipt"]=merge_setting_receipt(invalid)
                with self.assertRaises(ValueError):
                    m.validate_config(self.cfg,POLICY)
                with self.assertRaises(ValueError):
                    m.baseline(self.api,self.cfg)
        self.cfg["baseline"]["merge_setting_receipt"]=merge_setting_receipt()
        self.cfg["baseline"]["merge_setting_receipt"]["evidence"]=""
        with self.assertRaises(ValueError):
            m.baseline(self.api,self.cfg)

    def test_attested_omission_does_not_waive_mandatory_rules(self):
        del self.api.responses[""]["allow_merge_commit"]
        self.cfg=m.config_from_mirror(self.cfg,POLICY,settings_markdown())
        effective=self.api.responses["/rules/branches/main"]
        for rule in effective:
            if rule["type"]=="pull_request":
                rule["parameters"]["allowed_merge_methods"]=["squash"]
        with self.assertRaises(ValueError):
            m.baseline(self.api,self.cfg)
        for rule in effective:
            if rule["type"]=="pull_request":
                rule["parameters"]["allowed_merge_methods"]=["merge","squash","rebase"]
        self.api.responses["/rules/branches/main"]=HTTPError(self.api.root,403,"hidden",None,None)
        with self.assertRaises(HTTPError):
            m.baseline(self.api,self.cfg)

    def test_config_projection_uses_canonical_receipt_and_binds_provenance(self):
        raw=self.cfg
        projected=m.config_from_mirror(raw,POLICY,settings_markdown())
        self.assertNotIn("merge_setting_receipt",raw["baseline"])
        self.assertEqual(projected["baseline"]["merge_setting_receipt"],merge_setting_receipt())
        revised=merge_setting_receipt()
        revised["verified_at"]="2026-12-03T19:39:30Z"
        other=m.config_from_mirror(raw,POLICY,settings_markdown(revised))
        self.assertNotEqual(m.existing.digest(projected),m.existing.digest(other))
        with self.assertRaises(ValueError):
            m.config_from_mirror(projected,POLICY,settings_markdown())
        with self.assertRaises(ValueError):
            m.config_from_mirror(raw,POLICY,settings_markdown(merge_setting_receipt(False)))
        with self.assertRaises(ValueError):
            m.config_from_mirror(raw,POLICY,"# missing")
        with self.assertRaises(ValueError):
            m.config_from_mirror(raw,POLICY,m.settings_mirror.render(
                {"schema":1,"repository":m.REPO,"settings":{}},m.REPO))
        raw["baseline"]["allow_merge_commit"]=True
        with self.assertRaises(ValueError):
            m.config_from_mirror(raw,POLICY,settings_markdown())

    def test_visible_bypass_or_drift_holds(self):
        detail=self.api.responses["/rulesets/7"]
        detail["bypass_actors"]=[{"actor_id":1}]
        with self.assertRaises(ValueError): m.baseline(self.api,self.cfg)
        detail.pop("bypass_actors")
        self.api.responses["/rules/branches/main"][-1]["parameters"]["strict_required_status_checks_policy"]=False
        with self.assertRaises(ValueError): m.baseline(self.api,self.cfg)
    def test_baseline_required_and_nonzero_reviews_stop(self):
        self.cfg["baseline"]["no_bypass"]=False
        with self.assertRaises(ValueError): m.validate_config(self.cfg,POLICY)
        self.cfg["baseline"]["no_bypass"]=True
        self.cfg["baseline"]["rules"][2]["parameters"]["required_approving_review_count"]=1
        with self.assertRaises(ValueError): m.validate_config(self.cfg,POLICY)
    def test_path_prefix_rename_and_removed_mode_changes(self):
        paths=m.paths([{"filename":"new/a","previous_filename":"old/a","status":"renamed"},
                       {"filename":"dir","status":"removed"},{"filename":"mode","status":"modified"}])
        self.assertEqual(paths,["dir","mode","new/a","old/a"])
        self.assertTrue(m.overlaps(paths,["dir/file"]))
        self.assertTrue(m.overlaps(paths,["old/a"]))
        self.assertFalse(m.overlaps(paths,["directory/file"]))
        with self.assertRaises(ValueError): m.paths([{"filename":"new","status":"renamed"}])
    def test_intervening_reverted_path_detected(self):
        self.api.responses["/compare/"+HEAD+"..."+BASE+"?per_page=100"]={
            "base_commit":{"sha":HEAD},"merge_base_commit":{"sha":"e"*40},
            "ahead_by":1,"behind_by":1,"total_commits":1,"status":"diverged",
            "commits":[{"sha":BASE}],"files":[]}
        self.api.responses["/commits/"+BASE+"?per_page=100"]={"sha":BASE,"files":[{"filename":"docs/example.md","status":"modified"}]}
        changed,ancestor=m.baseline_changes(self.api,HEAD,BASE)
        self.assertTrue(m.overlaps(changed,ROW["paths"]))
        self.assertNotEqual(ancestor,BASE)
    def test_truncated_target_comparison_holds(self):
        self.api.responses["/compare/"+HEAD+"..."+BASE+"?per_page=100"]={
            "base_commit":{"sha":HEAD},"merge_base_commit":{"sha":BASE},
            "ahead_by":100,"behind_by":1,"total_commits":100,"status":"diverged","commits":[],"files":[]}
        with self.assertRaises(ValueError): m.baseline_changes(self.api,HEAD,BASE)
    def test_actual_queued_prefix_collision_stops(self):
        other={"number":10,"state":"open","base":{"ref":"main"},"head":{"sha":"f"*40},"changed_files":1}
        pr={"number":9,"changed_files":1,"mergeable_state":"clean"}
        self.api.responses["/pulls?state=open&sort=created&direction=asc"]=[
            {"number":9,"head":{"sha":HEAD},"base":{"ref":"main"}},other]
        self.api.responses["/pulls/10"]=other
        self.api.responses["/pulls/9/files"]=[{"filename":"docs/example.md","status":"modified"}]
        self.api.responses["/pulls/10/files"]=[{"filename":"docs/example.md/child","status":"added"}]
        with patch.object(m.existing,"live_candidate",return_value=pr),self.assertRaisesRegex(ValueError,"overlapping queued"):
            m.eligible(self.api,ROW,POLICY,self.cfg)

class NegativeObservationTests(unittest.TestCase):
    def test_manual_stale_exception_rejects_disjoint_behind_head(self):
        api=API()
        cfg=configuration("native")
        cfg["allow_clean_advance"]=False
        api.responses={"/pulls?state=open&sort=created&direction=asc":[
            {"number":9,"head":{"sha":HEAD},"base":{"ref":"main"}}],
            "/pulls/9/files":[{"filename":"docs/example.md","status":"added"}]}
        pr={"number":9,"changed_files":1,"mergeable_state":"clean"}
        with patch.object(m.existing,"live_candidate",return_value=pr), \
             patch.object(m,"baseline_changes",return_value=(["docs/unrelated.md"],"e"*40)), \
             patch.object(m.existing,"authorization") as auth, \
             patch.object(ordinary,"observe") as receipt:
            result=m.evaluate(api,ROW,POLICY,cfg,lambda _:b"")
        self.assertEqual(result["state"],"blocked")
        self.assertEqual(result["reason"],"clean baseline advance requires refresh/review")
        auth.assert_not_called()
        receipt.assert_not_called()
    def test_native_blocked_is_never_eligible(self):
        api=API()
        cfg=configuration("native")
        api.responses={"/pulls?state=open&sort=created&direction=asc":[
            {"number":9,"head":{"sha":HEAD},"base":{"ref":"main"}}],
            "/pulls/9/files":[{"filename":"docs/example.md","status":"added"}]}
        pr={"number":9,"changed_files":1,"mergeable_state":"blocked"}
        with patch.object(m.existing,"live_candidate",return_value=pr), \
             patch.object(m,"baseline_changes",return_value=([],BASE)):
            with self.assertRaisesRegex(ValueError,"native mergeability"):
                m.eligible(api,ROW,POLICY,cfg,negative_observation=True)
            cfg["mode"]="shadow"
            self.assertEqual(m.eligible(api,ROW,POLICY,cfg,negative_observation=True),pr)
            with self.assertRaisesRegex(ValueError,"native mergeability"):
                m.eligible(api,ROW,POLICY,cfg)
    def test_read_only_pending_ci_exposes_binding_without_receipt_or_authority(self):
        for checks, mergeable in (([], "blocked"), ([{"status":"in_progress","conclusion":None}], "unstable")):
            with self.subTest(checks=checks, mergeable=mergeable), \
                 patch.object(m,"eligible",return_value={"mergeable_state":mergeable}), \
                 patch.object(m,"baseline",return_value="verified"), \
                 patch.object(ordinary,"observe_failure") as negative, \
                 patch.object(ordinary,"observe") as positive, \
                 patch.object(m.existing,"authorization") as auth:
                result=m.evaluate(API(),dict(ROW,head_checks=checks),POLICY,
                                  configuration("native"),lambda _:b"",observe_only=True)
                self.assertEqual(result["state"],"blocked")
                self.assertEqual(result["reason"],"CI pending or not yet visible; binding only")
                self.assertEqual(result["snapshot"]["candidate"],CANDIDATE)
                self.assertNotIn("receipt",result)
                self.assertNotIn("authorization",result)
                negative.assert_not_called()
                positive.assert_not_called()
                auth.assert_not_called()
                projected=m.bounded_output({"state":"shadow","results":[result]},1,1)["results"][0]
                self.assertEqual(projected["snapshot"],result["snapshot"])
                self.assertEqual(projected["reason"],result["reason"])
                self.assertEqual(projected["state"],"blocked")

    def test_shadow_reports_exact_failed_ci_without_grant_or_positive_receipt(self):
        with patch.object(m,"eligible",return_value={"mergeable_state":"blocked"}), \
             patch.object(m,"baseline",return_value="verified"), \
             patch.object(ordinary,"observe_failure",return_value={"kind":"ordinary-pr-failure"}) as negative, \
             patch.object(m.existing,"authorization") as auth, \
             patch.object(ordinary,"observe") as positive:
            result=m.evaluate(API(),ROW,POLICY,configuration(),lambda _:b"")
            self.assertEqual(result["state"],"blocked")
            self.assertEqual(result["reason"],"required CI failed (verified exact candidate)")
            self.assertEqual(result["snapshot"]["candidate"],CANDIDATE)
            negative.assert_called_once()
            auth.assert_not_called()
            positive.assert_not_called()
            self.assertNotIn("receipt",result)
    def test_negative_evidence_unavailable_stays_blocked(self):
        with patch.object(m,"eligible",return_value={"mergeable_state":"blocked"}), \
             patch.object(m,"baseline",return_value="verified"), \
             patch.object(ordinary,"observe_failure",side_effect=ordinary.ReceiptStop("ordinary CI exact checkout log unavailable")), \
             patch.object(m.existing,"authorization") as auth:
            result=m.evaluate(API(),ROW,POLICY,configuration(),lambda _:b"")
            self.assertEqual(result["state"],"blocked")
            self.assertNotIn("verified exact candidate",result["reason"])
            auth.assert_not_called()

class Writer:
    def __init__(self,api):
        self.api=api
        self.calls=[]
        self.failure=None
    def record(self,issue,body):
        i=len(self.api.responses["/issues/48/comments"])+1000
        c={"id":i,"user":{"id":99},"author_association":"NONE","performed_via_github_app":None,
            "issue_url":self.api.root+"/issues/48","url":self.api.root+"/issues/comments/"+str(i),
            "created_at":"2026-12-03T16:10:00Z","updated_at":"2026-12-03T16:10:00Z","body":body}
        self.api.responses["/issues/48/comments"].append(c)
        self.api.responses["/issues/48"]["comments"]+=1
        self.api.responses["/issues/comments/"+str(i)]=c
        return c
    def merge(self,pr,head):
        self.calls.append((pr,head))
        if self.failure:
            raise self.failure
        return {"merged":True,"sha":"f"*40}

class ControllerTests(unittest.TestCase):
    def setUp(self):
        self.api=API()
        self.cfg=configuration("native")
        self.api.responses={"/issues/48":{"number":48,"id":100,"repository_url":self.api.root,
            "url":self.api.root+"/issues/48","state":"open","comments":0},"/issues/48/comments":[]}
        self.writer=Writer(self.api)
        self.integrated={"state":"integrated","merge_commit":"f"*40}
    def run_once(self,**kw):
        return m.run_once(self.api,POLICY,self.cfg,lambda _:b"",qa={"#48":[]},
                          run_id=70,run_attempt=1,writer=self.writer,trust=lambda:None,**kw)
    def test_native_success_and_replay(self):
        self.cfg["allow_clean_advance"]=False
        with patch.object(m.advancement,"cycle",side_effect=AssertionError("advance disabled")) as advance, \
             patch.object(m.queue,"inventory",return_value={"rows":[ROW]}), \
             patch.object(m,"evaluate",return_value=copy.deepcopy(PASS)), \
             patch.object(m.existing,"live_candidate",return_value={}), \
             patch.object(m.existing,"authorization",return_value=AUTH), \
             patch.object(m.native,"acquire",return_value=self.integrated):
            self.assertEqual(self.run_once()["state"],"integrated")
        advance.assert_not_called()
        self.assertEqual(self.writer.calls,[(9,HEAD)])
        attempts,consumed=m.records(self.api,self.cfg)
        self.assertEqual(consumed,{123})
        self.assertEqual(next(iter(attempts.values()))["after"]["state"],"integrated")
        with patch.object(m.queue,"inventory",return_value={"rows":[ROW]}), \
             patch.object(m,"evaluate",return_value=copy.deepcopy(PASS)):
            self.assertEqual(self.run_once()["results"][0]["reason"],"grant already attempted")
        self.assertEqual(len(self.writer.calls),1)
    def test_shadow_never_records_or_merges(self):
        self.cfg["mode"]="shadow"
        with patch.object(m.queue,"inventory",return_value={"rows":[ROW]}), \
             patch.object(m,"evaluate",return_value=copy.deepcopy(PASS)):
            self.assertEqual(self.run_once()["state"],"shadow")
        self.assertEqual(self.writer.calls,[])
        self.assertEqual(self.api.responses["/issues/48/comments"],[])
    def missing_fixture(self):
        repo={"full_name":m.REPO}
        handoff={"schema":1,"head":HEAD,"target":"main","writer":"fixture",
                 "depends_on":[],"acceptance":"#48","scope":"docs"}
        row={"pr":75,"target":"main","head":HEAD,"base_sha":BASE,"draft":False,
             "labels":[m.queue.READY],"handoff":handoff}
        pr={"number":75,"state":"open","draft":False,"labels":[{"name":m.queue.READY}],
            "head":{"sha":HEAD,"repo":repo},"base":{"sha":"f"*40,"ref":"main","repo":repo},
            "mergeable":True,"mergeable_state":"behind",
            "body":"<!-- tyr-integration\n"+json.dumps(handoff)+"\n-->"}
        self.api.responses["/pulls/75"]=pr
        self.api.responses["/git/ref/heads/main"]={"object":{"sha":BASE}}
        return row,pr
    def test_native_config_observation_does_not_construct_or_use_writer(self):
        with patch.object(m.queue,"inventory",return_value={"rows":[ROW]}), \
             patch.object(m,"evaluate",return_value=copy.deepcopy(PASS)):
            result=m.run_once(self.api,POLICY,self.cfg,lambda _:b"",qa={"#48":[]},
                              run_id=70,run_attempt=1,observe_only=True)
            self.assertEqual(result["state"],"shadow")
            with self.assertRaisesRegex(ValueError,"cannot have a writer"):
                self.run_once(observe_only=True)
        self.assertEqual(self.writer.calls,[])
        self.assertEqual(self.api.responses["/issues/48/comments"],[])
        self.assertEqual(result["results"][0]["snapshot"],SNAP)

    def test_shadow_reports_ready_stale_candidate_without_authority(self):
        self.cfg["mode"]="shadow"
        row,_=self.missing_fixture()
        with patch.object(m.queue,"inventory",return_value={"rows":[row]}), \
             patch.object(m,"evaluate") as evaluate, \
             patch.object(m.existing,"authorization") as auth:
            result=self.run_once()
        self.assertEqual(result,{"state":"shadow","results":[{"pr":75,"state":"blocked",
                         "reason":"base snapshot stale; no verified current prospective merge"}]})
        evaluate.assert_not_called()
        auth.assert_not_called()
        self.assertEqual(self.writer.calls,[])
        self.assertEqual(self.api.responses["/issues/48/comments"],[])
    def test_missing_candidate_distinguishes_missing_and_moved(self):
        row,pr=self.missing_fixture()
        pr["base"]["sha"]=BASE
        self.assertEqual(m.missing_candidate_decision(self.api,row)["reason"],
                         "no verified current prospective merge")
        pr["mergeable"]=None
        self.assertEqual(m.missing_candidate_decision(self.api,row)["reason"],
                         "mergeability false or pending; no exact candidate")
        self.api.responses["/git/ref/heads/main"]["object"]["sha"]="e"*40
        self.assertEqual(m.missing_candidate_decision(self.api,row)["reason"],
                         "target moved during inventory; no exact candidate")
        pr["head"]["sha"]="e"*40
        self.assertEqual(m.missing_candidate_decision(self.api,row)["reason"],
                         "PR changed during inventory; no exact candidate")
    def test_missing_candidate_excludes_draft_unready_foreign_and_native(self):
        row,pr=self.missing_fixture()
        for changed in (dict(row,draft=True),dict(row,labels=[]),dict(row,handoff=None),
                        dict(row,target="other")):
            self.assertIsNone(m.missing_candidate_decision(self.api,changed))
        pr["head"]["repo"]={"full_name":"other/repo"}
        self.assertIsNone(m.missing_candidate_decision(self.api,row))
        with patch.object(m.queue,"inventory",return_value={"rows":[row]}), \
             patch.object(m,"missing_candidate_decision") as diagnostic, \
             patch.object(m,"evaluate") as evaluate:
            self.assertEqual(self.run_once(),{"state":"idle","results":[]})
        diagnostic.assert_not_called()
        evaluate.assert_not_called()
        self.assertEqual(self.writer.calls,[])
    def test_missing_candidate_does_not_hide_other_ready_candidate(self):
        self.cfg["mode"]="shadow"
        row,_=self.missing_fixture()
        with patch.object(m.queue,"inventory",return_value={"rows":[row,ROW]}), \
             patch.object(m,"evaluate",return_value=copy.deepcopy(PASS)) as evaluate:
            result=self.run_once()
        self.assertEqual([r["state"] for r in result["results"]],["blocked","shadow-pass"])
        evaluate.assert_called_once()
    def test_revocation_before_submission(self):
        with patch.object(m.queue,"inventory",return_value={"rows":[ROW]}), \
             patch.object(m,"evaluate",return_value=copy.deepcopy(PASS)), \
             patch.object(m.existing,"live_candidate",return_value={}), \
             patch.object(m.existing,"authorization",side_effect=ValueError("revoked")):
            self.assertEqual(self.run_once()["state"],"hold")
        self.assertEqual(self.writer.calls,[])
        self.assertEqual(next(iter(m.records(self.api,self.cfg)[0].values()))["after"]["state"],"not-submitted")
    def test_definite_native_rejection_no_retry(self):
        self.writer.failure=HTTPError(self.api.root,409,"stale",None,None)
        with patch.object(m.queue,"inventory",return_value={"rows":[ROW]}), \
             patch.object(m,"evaluate",return_value=copy.deepcopy(PASS)), \
             patch.object(m.existing,"live_candidate",return_value={}), \
             patch.object(m.existing,"authorization",return_value=AUTH), \
             patch.object(m.native,"acquire",return_value={"state":"open-unresolved"}):
            self.assertEqual(self.run_once()["state"],"rejected")
        self.assertEqual(len(self.writer.calls),1)
        self.assertEqual(next(iter(m.records(self.api,self.cfg)[0].values()))["after"]["state"],"rejected")
    def test_lost_response_reconciles_exact_native_result_only(self):
        self.writer.failure=OSError("lost")
        with patch.object(m.queue,"inventory",return_value={"rows":[ROW]}), \
             patch.object(m,"evaluate",return_value=copy.deepcopy(PASS)), \
             patch.object(m.existing,"live_candidate",return_value={}), \
             patch.object(m.existing,"authorization",return_value=AUTH):
            self.assertEqual(self.run_once()["state"],"hold")
        with patch.object(m.native,"acquire",return_value={"state":"open-unresolved"}):
            self.assertEqual(self.run_once()["state"],"hold")
        with patch.object(m.native,"acquire",return_value={"state":"divergent"}):
            self.assertEqual(self.run_once()["state"],"hold")
        with patch.object(m.native,"acquire",return_value=self.integrated):
            self.assertEqual(self.run_once()["state"],"reconciled")
        self.assertEqual(len(self.writer.calls),1)
    def test_failed_ci_never_creates_checkpoint(self):
        with patch.object(m.queue,"inventory",return_value={"rows":[ROW]}), \
             patch.object(m,"evaluate",return_value={"state":"blocked","reason":"CI failed"}):
            self.assertEqual(self.run_once()["state"],"idle")
        self.assertEqual(self.api.responses["/issues/48/comments"],[])
        self.assertEqual(self.writer.calls,[])
    def test_changed_candidate_after_checkpoint_stops(self):
        with patch.object(m.queue,"inventory",return_value={"rows":[ROW]}), \
             patch.object(m,"evaluate",side_effect=[copy.deepcopy(PASS),copy.deepcopy(PASS),{"state":"blocked"}]):
            self.assertEqual(self.run_once()["state"],"hold")
        self.assertEqual(self.writer.calls,[])
    def test_precheckpoint_evidence_hold_explains_changed_class_without_write(self):
        changed=copy.deepcopy(PASS)
        changed["receipt"]["run_id"]=71
        with patch.object(m.queue,"inventory",return_value={"rows":[ROW]}), \
             patch.object(m,"evaluate",side_effect=[copy.deepcopy(PASS),changed]):
            result=self.run_once()
        self.assertEqual(result["diagnostic"]["stage"],"precheckpoint-evidence")
        self.assertEqual(result["diagnostic"]["changed"],["receipt"])
        self.assertEqual(self.writer.calls,[])
        self.assertEqual(self.api.responses["/issues/48/comments"],[])
        projected=m.bounded_output(result,70,1)
        self.assertEqual(projected["diagnostic"]["changed"],["receipt"])
        self.assertNotIn("authorization",projected["diagnostic"]["before"])

    def test_precheckpoint_ledger_disagreement_distinguishes_records_and_grants(self):
        with patch.object(m.queue,"inventory",return_value={"rows":[ROW]}), \
             patch.object(m,"evaluate",return_value=copy.deepcopy(PASS)), \
             patch.object(m,"records",side_effect=[({},set()),({}, {123})]):
            result=self.run_once()
        self.assertEqual(result["diagnostic"]["stage"],"precheckpoint-ledger")
        self.assertEqual(result["diagnostic"]["changed"],["consumed-grants"])
        self.assertEqual(result["diagnostic"]["counts_before"],[0,0])
        self.assertEqual(result["diagnostic"]["counts_after"],[0,1])
        self.assertEqual(self.writer.calls,[])
        self.assertEqual(self.api.responses["/issues/48/comments"],[])

    def test_postcheckpoint_evidence_hold_preserves_not_submitted_record(self):
        changed={"state":"blocked","reason":"private arbitrary error",
                 "diagnostic":{"stage":"required-ci","detail":"private arbitrary error"}}
        with patch.object(m.queue,"inventory",return_value={"rows":[ROW]}), \
             patch.object(m,"evaluate",side_effect=[copy.deepcopy(PASS),copy.deepcopy(PASS),changed]):
            result=self.run_once()
        projected=m.bounded_output(result,70,1)
        self.assertEqual(projected["diagnostic"]["stage"],"postcheckpoint-evidence")
        self.assertEqual(projected["diagnostic"]["after"]["diagnostic"],{"stage":"required-ci"})
        self.assertNotIn("private arbitrary error",str(projected))
        self.assertEqual(self.writer.calls,[])
        self.assertEqual(next(iter(m.records(self.api,self.cfg)[0].values()))["after"]["state"],"not-submitted")

    def test_edited_attempt_is_a_hold(self):
        e={"kind":"before","key":"0"*64}
        c=self.writer.record(48,m.event_body(e))
        c["updated_at"]="2026-12-03T16:11:00Z"
        with self.assertRaises(ValueError): m.records(self.api,self.cfg)


class TriggerTrustTests(unittest.TestCase):
    def setUp(self):
        self.cfg=configuration()
        self.cfg["caller"]="native-clean.yml"
        self.api=API()
        self.repo={"id":1469500330,"full_name":m.REPO,"default_branch":"main"}
        self.actor={"id":22598785,"login":"heatwaveqc"}
        self.workflow={"id":440036379,"path":".github/workflows/native-clean.yml","state":"active"}
        self.run={"id":47200427830,"run_attempt":1,"event":"schedule","head_branch":"main",
                  "head_sha":BASE,"path":self.workflow["path"],"workflow_id":self.workflow["id"],
                  "status":"in_progress","repository":dict(self.repo),"head_repository":dict(self.repo),
                  "actor":dict(self.actor),"triggering_actor":dict(self.actor)}
        self.api.responses={"/git/ref/heads/main":{"object":{"sha":BASE}},
                            "":self.repo,"/actions/workflows/native-clean.yml":self.workflow,
                            "/actions/runs/47200427830":self.run}
        self.env={"GITHUB_REPOSITORY":m.REPO,"GITHUB_REF":"refs/heads/main",
                  "GITHUB_WORKFLOW_REF":m.REPO+"/.github/workflows/native-clean.yml@refs/heads/main",
                  "GITHUB_SHA":BASE,"GITHUB_EVENT_NAME":"schedule",
                  "GITHUB_RUN_ID":"47200427830","GITHUB_RUN_ATTEMPT":"1",
                  "GITHUB_REPOSITORY_ID":"1469500330","GITHUB_ACTOR_ID":"22598785",
                  "GITHUB_ACTOR":"heatwaveqc","GITHUB_TRIGGERING_ACTOR":"heatwaveqc"}
    def trust(self,event=None,env=None):
        return m.trusted(self.api,self.cfg,self.env if env is None else env,{} if event is None else event)
    def test_minimal_schedule_and_visible_identity(self):
        self.trust()
        self.trust({"schedule":m.SCHEDULE,"repository":self.repo,"sender":self.actor})
    def test_schedule_wrong_context(self):
        for key,value in (("GITHUB_REPOSITORY","other/repo"),("GITHUB_REF","refs/heads/feature/x"),
                          ("GITHUB_WORKFLOW_REF","other"),("GITHUB_SHA","f"*40),
                          ("GITHUB_EVENT_NAME","push"),("GITHUB_RUN_ID","0"),
                          ("GITHUB_RUN_ATTEMPT","2"),("GITHUB_REPOSITORY_ID","1"),
                          ("GITHUB_ACTOR_ID","1"),("GITHUB_ACTOR","other"),
                          ("GITHUB_TRIGGERING_ACTOR","other")):
            with self.subTest(key=key),self.assertRaises(m.TrustStop):
                self.trust(env=dict(self.env,**{key:value}))
    def test_schedule_native_run_mismatch(self):
        for key,value in (("id",1),("run_attempt",2),("event","workflow_dispatch"),
                          ("head_branch","feature/x"),("head_sha","f"*40),
                          ("path","wrong"),("workflow_id",1),("status","completed"),
                          ("repository",{"id":1,"full_name":m.REPO}),
                          ("head_repository",{"id":1469500330,"full_name":"other/repo"}),
                          ("actor",{"id":1,"login":"heatwaveqc"}),
                          ("triggering_actor",{"id":1,"login":"heatwaveqc"})):
            old=self.run[key]
            self.run[key]=value
            with self.subTest(key=key),self.assertRaises(m.TrustStop):
                self.trust()
            self.run[key]=old
        self.workflow["state"]="disabled_manually"
        with self.assertRaisesRegex(m.TrustStop,"trust-schedule-workflow"):
            self.trust()
    def test_schedule_visible_payload_contradictions(self):
        for event in ({"schedule":"0 0 * * *"},{"repository":None},
                      {"repository":dict(self.repo,id=1)},{"sender":None},
                      {"sender":dict(self.actor,id=1)},{"ref":"refs/heads/other"},
                      {"sha":"f"*40},{"after":"f"*40},{"event":"push"},{"workflow_run":{}}):
            with self.subTest(event=event),self.assertRaisesRegex(m.TrustStop,"trust-schedule-payload"):
                self.trust(event)
    def refresh_fixture(self):
        from datetime import datetime, timezone
        self.now=datetime(2026,12,4,16,0,tzinfo=timezone.utc)
        self.cfg["integrator_ids"]=[self.actor["id"]]
        self.cfg["authorization"]["allowed_app_ids"]=[None,1144995]
        root=self.api.root
        issue={"number":48,"id":100,"repository_url":root,"url":root+"/issues/48",
               "state":"open","comments":1}
        user=dict(self.actor,type="User")
        cmd={"intent":"observe","repository":m.REPO,"issue_id":100,
             "expires":"2026-12-04T17:00:00Z"}
        comment={"id":90,"issue_url":issue["url"],"url":root+"/issues/comments/90",
                 "body":m.REFRESH_MARKER+json.dumps(cmd),"user":user,"author_association":"OWNER",
                 "performed_via_github_app":{"id":1144995,"client_id":"irrelevant"},
                 "created_at":"2026-12-04T15:30:00Z","updated_at":"2026-12-04T15:30:00Z"}
        self.api.responses.update({"/issues/48":issue,"/issues/comments/90":comment})
        event={"action":"created","issue":copy.deepcopy(issue),"comment":copy.deepcopy(comment),
               "repository":self.repo,"sender":user}
        env=dict(self.env,GITHUB_EVENT_NAME="issue_comment")
        return env,event,comment,cmd
    def refresh(self,env,event):
        return m.trusted(self.api,self.cfg,env,event,clock=lambda:self.now)
    def test_agent_refresh_valid_native_command_and_optional_metadata(self):
        env,event,comment,_=self.refresh_fixture()
        del event["comment"]["performed_via_github_app"]
        self.assertEqual(self.refresh(env,event),90)
        event["comment"]["performed_via_github_app"]={"id":1144995}
        self.assertEqual(self.refresh(env,event),90)
        # A second independently delivered read-only wakeup can observe again.
        self.assertEqual(self.refresh(dict(env,GITHUB_RUN_ID="123456"),event),90)
        with self.assertRaisesRegex(m.TrustStop,"trust-refresh-replay"):
            self.refresh(dict(env,GITHUB_RUN_ATTEMPT="2"),event)
    def test_execute_wakeup_is_distinct_from_read_only_refresh(self):
        env,event,comment,cmd=self.refresh_fixture()
        self.cfg["mode"]="native"
        self.assertEqual(m.trusted(self.api,self.cfg,env,event,clock=lambda:self.now,
                                   observe_only=True),90)
        with self.assertRaises(m.TrustStop):
            self.refresh(dict(env,TYR_NATIVE_INTEGRATION_ENABLED="true"),event)
        cmd["intent"]="execute"
        comment["body"]=m.EXECUTE_MARKER+json.dumps(cmd)
        event["comment"]=copy.deepcopy(comment)
        with self.assertRaises(m.TrustStop):
            self.refresh(env,event)
        enabled=dict(env,TYR_NATIVE_INTEGRATION_ENABLED="true")
        self.assertEqual(self.refresh(enabled,event),90)
        with self.assertRaises(m.TrustStop):
            m.trusted(self.api,self.cfg,env,event,clock=lambda:self.now,observe_only=True)
        with self.assertRaises(m.TrustStop):
            self.refresh(dict(enabled,GITHUB_RUN_ATTEMPT="2"),event)
        self.cfg["mode"]="shadow"
        with self.assertRaises(m.TrustStop):
            self.refresh(enabled,event)

    def test_refresh_rejects_wrong_event_issue_mode_or_stale_main(self):
        env,event,_,_=self.refresh_fixture()
        for altered in (dict(event,action="edited"),dict(event,issue=dict(event["issue"],id=101)),
                        dict(event,issue=dict(event["issue"],number=49)),
                        dict(event,issue=dict(event["issue"],pull_request={})),
                        dict(event,repository=dict(self.repo,full_name="other/repo"))):
            with self.subTest(altered=altered),self.assertRaises(m.TrustStop):
                self.refresh(env,altered)
        self.cfg["mode"]="native"
        with self.assertRaisesRegex(m.TrustStop,"trust-refresh-mode"):
            self.refresh(env,event)
        self.cfg["mode"]="shadow"
        self.api.responses["/git/ref/heads/main"]["object"]["sha"]="f"*40
        with self.assertRaisesRegex(m.TrustStop,"trust-live-main"):
            self.refresh(env,event)
    def test_refresh_rejects_unauthorized_actor_transport_and_edited_body(self):
        env,event,comment,_=self.refresh_fixture()
        for key,value in (("user",dict(comment["user"],id=99)),("user",dict(comment["user"],type="Bot")),
                          ("author_association","NONE"),("performed_via_github_app",{"id":999}),
                          ("performed_via_github_app",{"id":True}),
                          ("updated_at","2026-12-04T15:31:00Z"),
                          ("issue_url",self.api.root+"/issues/49")):
            old=comment[key];comment[key]=value
            with self.subTest(key=key),self.assertRaises(m.TrustStop):
                self.refresh(env,event)
            comment[key]=old
        app=comment.pop("performed_via_github_app")
        with self.assertRaisesRegex(m.TrustStop,"trust-refresh-transport"):
            self.refresh(env,event)
        comment["performed_via_github_app"]=app
        event["comment"]["body"]+=" "
        with self.assertRaisesRegex(m.TrustStop,"trust-refresh-event"):
            self.refresh(env,event)
    def test_refresh_rejects_expired_malformed_irrelevant_or_authority_command(self):
        env,event,comment,cmd=self.refresh_fixture()
        for body in ("ordinary discussion",m.REFRESH_MARKER+"{",
                     m.REFRESH_MARKER+json.dumps(dict(cmd,intent="merge")),
                     m.REFRESH_MARKER+json.dumps(dict(cmd,ref="main")),
                     m.REFRESH_MARKER+json.dumps(dict(cmd,expires="2026-12-04T16:00:00Z")),
                     m.REFRESH_MARKER+json.dumps(dict(cmd,expires="2026-12-04T18:00:00Z")),
                     m.REFRESH_MARKER+'{"intent":"observe","intent":"observe"}',
                     m.grants.MARKER+json.dumps(cmd)):
            comment["body"]=body
            event["comment"]["body"]=body
            with self.subTest(body=body),self.assertRaises(m.TrustStop):
                self.refresh(env,event)
    def test_refresh_rechecks_live_comment_and_main(self):
        env,event,comment,_=self.refresh_fixture()
        get=self.api.get
        calls=0
        def changed(path):
            nonlocal calls
            row=get(path)
            if path=="/issues/comments/90":
                calls+=1
                if calls==2:
                    row["body"]+=" "
            return row
        with patch.object(self.api,"get",side_effect=changed):
            with self.assertRaisesRegex(m.TrustStop,"trust-refresh-comment"):
                self.refresh(env,event)
        def moved(path):
            row=get(path)
            if path=="/issues/comments/90":
                self.api.responses["/git/ref/heads/main"]["object"]["sha"]="f"*40
            return row
        with patch.object(self.api,"get",side_effect=moved):
            with self.assertRaisesRegex(m.TrustStop,"trust-live-main"):
                self.refresh(env,event)
    def test_manual_and_ci_webhook_still_require_original_identity(self):
        manual=dict(self.env,GITHUB_EVENT_NAME="workflow_dispatch")
        event={"repository":self.repo,"sender":self.actor}
        self.trust(event,manual)
        with self.assertRaisesRegex(m.TrustStop,"trust-webhook-repository"):
            self.trust({},manual)
        with self.assertRaisesRegex(m.TrustStop,"trust-webhook-sender"):
            self.trust(dict(event,sender={"id":1,"login":"other"}),manual)
        completion=dict(self.env,GITHUB_EVENT_NAME="workflow_run")
        event=dict(event,action="completed",workflow_run={"status":"completed","event":"pull_request",
                    "path":m.ordinary.PATH,"head_repository":self.repo})
        self.trust(event,completion)
        event["workflow_run"]["head_repository"]={"full_name":"other/repo"}
        with self.assertRaisesRegex(m.TrustStop,"trust-ci-completion"):
            self.trust(event,completion)

if __name__=="__main__":
    unittest.main()

class NativePilotBoundaryTests(unittest.TestCase):
    def pilot_config(self):
        cfg=configuration("native")
        cfg.update(allowed_paths=["docs/integration-shadow-pilot.md"],
                   integrator_ids=[22598785],allow_clean_advance=False,
                   authorization={"mode":"issue-comment","issue_number":48,
                                  "issue_id":6771650296,"allowed_app_ids":[None,1144995]},
                   ledger={"issue_number":48,"issue_id":6771650296,
                           "writer_id":41898282,"app_ids":[15368]})
        return cfg

    def test_mode_flag_and_exact_pilot_scope(self):
        cfg=self.pilot_config()
        env={"TYR_NATIVE_INTEGRATION_ENABLED":"true"}
        self.assertTrue(m.native_opt_in(cfg,env))
        for wrong in ({},{"TYR_NATIVE_INTEGRATION_ENABLED":"false"}):
            with self.assertRaises(ValueError):
                m.native_opt_in(cfg,wrong)
        for key,value in (("mode","shadow"),("allowed_paths",["docs/other.md"]),
                          ("integrator_ids",[41898282]),("allow_clean_advance",True),
                          ("allow_clean_advance",None),("allow_clean_advance",0),
                          ("ledger",dict(cfg["ledger"],app_ids=[None,15368])),
                          ("ledger",dict(cfg["ledger"],writer_id=22598785))):
            with self.subTest(key=key),self.assertRaises(ValueError):
                m.native_opt_in(dict(cfg,**{key:value}),env)
        self.assertFalse(m.native_opt_in(dict(cfg,mode="shadow"),{}))
        del cfg["allow_clean_advance"]
        with self.assertRaises(ValueError):
            m.native_opt_in(cfg,env)

    def test_native_checkpoint_bot_identity_and_exact_readback(self):
        cfg=self.pilot_config()
        api=API()
        event={"kind":"advance-observed","key":"a"*64,"head":HEAD}
        row={"id":1001,"user":{"id":41898282,"type":"Bot","login":"github-actions[bot]"},
             "author_association":"NONE","performed_via_github_app":{"id":15368},
             "issue_url":api.root+"/issues/48","url":api.root+"/issues/comments/1001",
             "created_at":"2026-12-04T19:00:00Z","updated_at":"2026-12-04T19:00:00Z",
             "body":m.event_body(event)}
        writer=unittest.mock.Mock()
        writer.record.return_value=copy.deepcopy(row)
        api.responses["/issues/comments/1001"]=dict(row,author_association="CONTRIBUTOR")
        self.assertEqual(m.parse_event(row,cfg,api),event)
        self.assertEqual(m.parse_event(api.responses["/issues/comments/1001"],cfg,api),event)
        m.append(writer,api,cfg,event)
        writer.record.assert_called_once_with(48,m.event_body(event))
        for key,value in (("user",dict(row["user"],type="User")),
                          ("user",dict(row["user"],login="other")),
                          ("user",dict(row["user"],id=42)),
                          ("author_association","OWNER"),("author_association","MEMBER"),
                          ("author_association","COLLABORATOR"),("performed_via_github_app",None),
                          ("performed_via_github_app",{"id":True}),
                          ("performed_via_github_app",{"id":1144995}),
                          ("updated_at","2026-12-04T19:01:00Z")):
            with self.subTest(key=key),self.assertRaises(ValueError):
                m.parse_event(dict(row,**{key:value}),cfg,api)
        api.responses["/issues/comments/1001"]=dict(row,created_at="2026-12-04T19:02:00Z",
                                                    updated_at="2026-12-04T19:02:00Z")
        with self.assertRaisesRegex(ValueError,"ledger-readback-validation"):
            m.append(writer,api,cfg,event)
        self.assertEqual(writer.record.call_count,2)
        api.responses["/issues/comments/1001"]=dict(row,body=m.event_body(dict(event,head="f"*40)))
        with self.assertRaisesRegex(ValueError,"ledger-readback-validation"):
            m.append(writer,api,cfg,event)
        self.assertEqual(writer.record.call_count,3)
        writer.record.side_effect=OSError("secret raw failure")
        with self.assertRaisesRegex(m.NativeLedgerStop,"^ledger-post$"):
            m.append(writer,api,cfg,event)
        self.assertEqual(writer.record.call_count,4)

    def test_historical_bot_association_change_does_not_replay_integrated_attempt(self):
        cfg=self.pilot_config()
        api=API()
        auth=copy.deepcopy(AUTH)
        key=m.existing.digest({"grant_id":auth["review_id"],"snapshot":SNAP})
        before={"kind":"before","key":key,"grant_id":auth["review_id"],"snapshot":SNAP,
                "receipt":RECEIPT,"run_id":70,"run_attempt":1,"qa":[],"authorization":auth,"acceptance":"#48"}
        after={"kind":"after","key":key,"state":"integrated",
               "result":{"state":"integrated","merge_commit":"f"*40}}
        rows=[]
        for cid,event in ((1001,before),(1002,after)):
            rows.append({"id":cid,"user":{"id":41898282,"type":"Bot","login":"github-actions[bot]"},
                         "author_association":"NONE","performed_via_github_app":{"id":15368},
                         "issue_url":api.root+"/issues/48","url":api.root+"/issues/comments/"+str(cid),
                         "created_at":"2026-12-04T19:00:00Z","updated_at":"2026-12-04T19:00:00Z",
                         "body":m.event_body(event)})
        api.responses={"/issues/48":{"number":48,"id":6771650296,"repository_url":api.root,
                       "url":api.root+"/issues/48","state":"open","comments":2},
                       "/issues/48/comments":rows}
        recorded=m.records(api,cfg)
        self.assertEqual(recorded[1],{123})
        for row in rows:
            row["author_association"]="CONTRIBUTOR"
        self.assertEqual(m.records(api,cfg),recorded)
        writer=unittest.mock.Mock()
        with patch.object(m.queue,"inventory",return_value={"rows":[]}), \
             patch.object(m.native,"acquire",side_effect=AssertionError("completed attempt")):
            result=m.run_once(api,POLICY,cfg,lambda _:b"",qa={"#48":[]},
                              run_id=71,run_attempt=1,writer=writer,trust=lambda:None)
        self.assertEqual(result["state"],"idle")
        self.assertEqual(writer.mock_calls,[])
        self.assertEqual(m.records(api,cfg),recorded)

    def test_native_output_is_bounded_and_uses_exact_receipt(self):
        result={"state":"idle","results":[dict(PASS,reason="private grant prose")]*101,
                "untrusted":"private response"}
        out=m.bounded_output(result,70,1)
        self.assertEqual(out["run_id"],70)
        self.assertEqual(len(out["results"]),100)
        self.assertTrue(out["truncated"])
        self.assertEqual(out["results"][0]["snapshot"],SNAP)
        self.assertEqual(out["results"][0]["receipt"]["job_id"],40)
        self.assertNotIn("private",json.dumps(out))
        self.assertNotIn("authorization",json.dumps(out))
        invalid=dict(PASS,snapshot=dict(SNAP,tree="private"))
        self.assertEqual(m.bounded_output({"state":"idle","results":[invalid]},70,1)
                         ["results"][0]["state"],"hold")

    def test_native_uses_hosted_proven_log_reader(self):
        import integration_shadow_report as reporter
        self.assertIs(m.read_native_log,reporter.read_native_log)
        with patch.object(reporter.subprocess,"check_output",return_value=b"\x1b[32mraw") as call:
            self.assertEqual(m.read_native_log(m.REPO,"test-token",40,ordinary.MAX_LOG),b"\x1b[32mraw")
            self.assertIn("--allow-escape-sequences",call.call_args.args[0])
            self.assertEqual(call.call_args.kwargs["timeout"],60)
            self.assertEqual(call.call_args.kwargs["stderr"],reporter.subprocess.DEVNULL)

