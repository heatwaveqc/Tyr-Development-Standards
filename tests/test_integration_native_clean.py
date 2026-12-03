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
        with patch.object(m.queue,"inventory",return_value={"rows":[ROW]}), \
             patch.object(m,"evaluate",return_value=copy.deepcopy(PASS)), \
             patch.object(m.existing,"live_candidate",return_value={}), \
             patch.object(m.existing,"authorization",return_value=AUTH), \
             patch.object(m.native,"acquire",return_value=self.integrated):
            self.assertEqual(self.run_once()["state"],"integrated")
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
    def test_edited_attempt_is_a_hold(self):
        e={"kind":"before","key":"0"*64}
        c=self.writer.record(48,m.event_body(e))
        c["updated_at"]="2026-12-03T16:11:00Z"
        with self.assertRaises(ValueError): m.records(self.api,self.cfg)

if __name__=="__main__":
    unittest.main()
