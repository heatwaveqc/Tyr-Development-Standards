import copy
import unittest
from provision_release_settings import plan, BRANCH_POLICY, ENV, VAR

N="Tyr-Library"
P="repos/heatwaveqc/"+N
SHA="a"*40
E=P+"/environments/"+ENV

class ReleaseSettingsTests(unittest.TestCase):
    def fixture(self):
        return {
            P:dict(full_name="heatwaveqc/"+N,default_branch="main",permissions=dict(admin=True),archived=False,is_template=False),
            P+"/branches/main":dict(commit=dict(sha=SHA)),
            P+"/contents/.github/workflows/release.yml?ref="+SHA: {},
            P+"/contents/.github/workflows/module-dispatch.yml?ref="+SHA: {},
            P+"/environments?per_page=100":dict(total_count=0,environments=[]),
            P+"/actions/variables?per_page=100":dict(total_count=0,variables=[]),
            P+"/issues/11":dict(number=11,state="open"),
            P+"/commits/"+SHA+"/check-runs?per_page=100":dict(check_runs=[dict(name="module / verify",head_sha=SHA,status="completed",conclusion="success",app=dict(id=15368))]),
        }
    def get_plan(self,d,immutable=False,enable=False):
        return plan(lambda path:copy.deepcopy(d[path]),lambda path:immutable,N,enable,11 if enable else None)
    def configured(self,d):
        d[P+"/environments?per_page=100"]=dict(total_count=1,environments=[dict(name=ENV)])
        d[E]=dict(deployment_branch_policy=BRANCH_POLICY,protection_rules=[dict(type="required_reviewers")])
        d[E+"/deployment-branch-policies?per_page=100"]=dict(total_count=1,branch_policies=[dict(name="main",type="branch")])
        return d
    def test_default_never_enables(self):
        p=self.get_plan(self.fixture())
        self.assertEqual([x["kind"] for x in p["operations"]],["immutable","environment","main_policy"])
        self.assertIsNone(p["release_enabled"])
    def test_explicit_enable_last(self):
        p=self.get_plan(self.fixture(),enable=True)
        self.assertEqual([x["kind"] for x in p["operations"]],["immutable","environment","main_policy","enable"])
        self.assertEqual(p["operations"][-1]["body"],dict(name=VAR,value="true"))
    def test_preserve_existing_and_idempotent(self):
        d=self.configured(self.fixture())
        self.assertEqual(self.get_plan(d,True)["operations"],[])
        d[P+"/actions/variables?per_page=100"]=dict(total_count=1,variables=[dict(name=VAR,value="true")])
        self.assertEqual(self.get_plan(d,True,True)["operations"],[])
    def test_explicit_false_opt_in(self):
        d=self.configured(self.fixture())
        d[P+"/actions/variables?per_page=100"]=dict(total_count=1,variables=[dict(name=VAR,value="false")])
        self.assertEqual(self.get_plan(d,True)["operations"],[])
        self.assertEqual(self.get_plan(d,True,True)["operations"][0]["method"],"PATCH")
    def test_conflict_fails_closed(self):
        d=self.configured(self.fixture())
        d[E]["deployment_branch_policy"]=None
        with self.assertRaises(ValueError): self.get_plan(d,True)
        d=self.configured(self.fixture())
        d[E+"/deployment-branch-policies?per_page=100"]["branch_policies"][0]["type"]="tag"
        with self.assertRaises(ValueError): self.get_plan(d,True)
        d=self.fixture()
        d[P+"/commits/"+SHA+"/check-runs?per_page=100"]["check_runs"]=[]
        with self.assertRaises(ValueError): self.get_plan(d,True,True)
