import copy
import unittest
from provision_repository_settings import desired_rules, plan_repo, TARGETS, STATUS

RULE=dict(name="Protect Main",target="branch",enforcement="active",
          conditions=dict(ref_name=dict(include=["refs/heads/main"],exclude=[])),bypass_actors=[],
          rules=[dict(type="deletion"),dict(type="non_fast_forward"),dict(type="pull_request",parameters=dict(required_approving_review_count=0)),dict(type="required_status_checks",parameters=dict(strict_required_status_checks_policy=True,required_status_checks=[dict(context="module / verify",integration_id=15368)]))])
SELECT=dict(github_owned_allowed=True,verified_allowed=False,patterns_allowed=["gradle/actions/*"])
WORK=dict(default_workflow_permissions="read",can_approve_pull_request_reviews=False)
LABELS=[dict(name="status: "+n,color="6c757d",description="Tyr") for n in STATUS]
NAME="Tyr-Utilities"
PREFIX="repos/heatwaveqc/"+NAME
SHA="a"*40

class SettingsTests(unittest.TestCase):
    def fixture(self):
        return {
            PREFIX:dict(full_name="heatwaveqc/"+NAME,default_branch="main",permissions=dict(admin=True),archived=False,has_issues=True,allow_merge_commit=True,delete_branch_on_merge=True),
            PREFIX+"/branches/main":dict(protected=False,commit=dict(sha=SHA)),
            PREFIX+"/commits/"+SHA+"/check-runs?per_page=100":dict(check_runs=[dict(name=n,head_sha=SHA,status="completed",conclusion="success",app=dict(id=15368)) for n in TARGETS[NAME]]),
            PREFIX+"/rulesets?per_page=100":[],
            PREFIX+"/actions/permissions":dict(enabled=True,allowed_actions="all"),
            PREFIX+"/actions/permissions/workflow":dict(default_workflow_permissions="write",can_approve_pull_request_reviews=False),
            PREFIX+"/labels?per_page=100":[LABELS[0],dict(name="custom",color="ffffff")],
        }
    def plan(self, data):
        return plan_repo(lambda path,**kw:copy.deepcopy(data[path]),NAME,(RULE,SELECT,WORK,LABELS))
    def test_plan_preserves_existing_labels_and_special_checks(self):
        p=self.plan(self.fixture())
        self.assertEqual(p["operations"][-1]["kind"],"rules")
        self.assertEqual(p["operations"][-1]["body"]["rules"][-1]["parameters"]["required_status_checks"],
                         [dict(context=n,integration_id=15368) for n in TARGETS[NAME]])
        self.assertEqual(len([x for x in p["operations"] if x["kind"]=="label"]),len(STATUS)-1)
        self.assertTrue(all(x["method"] in ("POST","PUT") for x in p["operations"]))
    def test_refuse_conflicts(self):
        for path,replacement in [
            (PREFIX+"/branches/main",dict(protected=True,commit=dict(sha=SHA))),
            (PREFIX+"/rulesets?per_page=100",[dict(name="Custom")]),
            (PREFIX+"/actions/permissions",dict(enabled=False,allowed_actions="all")),
            (PREFIX+"/commits/"+SHA+"/check-runs?per_page=100",dict(check_runs=[])),
        ]:
            d=self.fixture();d[path]=replacement
            with self.assertRaises(ValueError):self.plan(d)
        d=self.fixture();d[PREFIX+"/actions/permissions"]=dict(enabled=True,allowed_actions="selected")
        d[PREFIX+"/actions/permissions/selected-actions"]=dict(SELECT,patterns_allowed=["other/*"])
        with self.assertRaises(ValueError):self.plan(d)
    def test_idempotent(self):
        d=self.fixture()
        d[PREFIX+"/branches/main"]["protected"]=True
        d[PREFIX+"/rulesets?per_page=100"]=[dict(name="Protect Main",id=1)]
        d[PREFIX+"/rulesets/1"]=desired_rules(RULE,TARGETS[NAME])
        d[PREFIX+"/actions/permissions"]=dict(enabled=True,allowed_actions="selected")
        d[PREFIX+"/actions/permissions/selected-actions"]=SELECT
        d[PREFIX+"/actions/permissions/workflow"]=WORK
        d[PREFIX+"/labels?per_page=100"]=LABELS
        self.assertEqual(self.plan(d)["operations"],[])
