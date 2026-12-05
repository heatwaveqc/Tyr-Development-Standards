"""Exact-main CI recovery requires an authenticated completed transaction."""
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
import integration_main_ci as ci

class MainCITests(unittest.TestCase):
    def fixture(self):
        cfg={'schema':2,'production_policy':{'kind':'module'}}
        profile=SimpleNamespace(target='main',default_branch='main',repository='heatwaveqc/Tyr-Economy',
                                gates=[SimpleNamespace(workflow='module-ci.yml',workflow_blob='blob')],verify_api=Mock())
        api=Mock()
        api.get.side_effect=[{'object':{'sha':'a'*40}},{'sha':'blob'},{'total_count':0,'workflow_runs':[]}]
        rows={'key':{'before':{'run_id':10,'snapshot':{}},'after':{'state':'integrated','result':{'merge_commit':'a'*40}}}}
        return api,cfg,profile,rows

    def test_only_verified_merge_dispatches(self):
        api,cfg,p,rows=self.fixture()
        p.gates.append(SimpleNamespace(workflow='auxiliary.yml',workflow_blob='other'))
        with patch.object(ci.clean,'records',return_value=(rows,{})),patch.object(ci.native,'acquire',return_value={'state':'integrated','merge_commit':'a'*40}):
            self.assertEqual(ci.plan(api,cfg,p,'a'*40,10)['state'],'dispatch')
        for state in ['not-submitted','hold']:
            api,cfg,p,rows=self.fixture();rows['key']['after']['state']=state
            with patch.object(ci.clean,'records',return_value=(rows,{})),self.assertRaises(ValueError):ci.plan(api,cfg,p,'a'*40,10)
        api,cfg,p,rows=self.fixture()
        with patch.object(ci.clean,'records',return_value=(rows,{})),self.assertRaises(ValueError):ci.plan(api,cfg,p,'a'*40,11)

    def test_failed_or_pending_existing_run_is_not_retried(self):
        for conclusion in ['failure',None,'success']:
            api,cfg,p,rows=self.fixture()
            api.get.side_effect=[{'object':{'sha':'a'*40}},{'sha':'blob'}, {'total_count':1,'workflow_runs':[{'id':20,'event':'workflow_dispatch','head_sha':'a'*40,'head_branch':'main','path':'.github/workflows/module-ci.yml','conclusion':conclusion}]}]
            with patch.object(ci.clean,'records',return_value=(rows,{})),patch.object(ci.native,'acquire',return_value={'state':'integrated','merge_commit':'a'*40}):
                self.assertEqual(ci.plan(api,cfg,p,'a'*40,10),{'state':'existing','run_id':20,'source':'a'*40})

    def test_moving_main_and_different_actual_merge_hold(self):
        api,cfg,p,rows=self.fixture()
        with self.assertRaises(ValueError):ci.plan(api,cfg,p,'b'*40,10)
        api,cfg,p,rows=self.fixture()
        with patch.object(ci.clean,'records',return_value=(rows,{})),patch.object(ci.native,'acquire',return_value={'state':'integrated','merge_commit':'b'*40}),self.assertRaises(ValueError):ci.plan(api,cfg,p,'a'*40,10)
