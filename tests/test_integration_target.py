import copy,json,sys,unittest
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
import integration_target as target
import integration_native_profile as profiles
import integration_ordinary_receipt as receipts
import provision_native_integration as provision
import test_integration_consumer as fixtures
import test_integration_native_profile as native

class TargetTests(unittest.TestCase):
    def test_four_trusted_profiles_are_distinct_and_generated(self):
        seen=set()
        for key,branch in target.KEYS.items():
            _,cfg,policy,env,_=fixtures.setup()
            repo='heatwaveqc/Too-Much-Magic-Modpack'
            cfg=json.loads(json.dumps(cfg).replace(fixtures.REPO,repo))
            policy=json.loads(json.dumps(policy).replace(fixtures.REPO,repo))
            cfg.update(repository=repo,schema=2,production_policy={'schema':1,'kind':'pack','excluded_paths':[]},caller='native-clean-'+key+'.yml',target=branch)
            cfg.pop('allowed_paths');policy.update(repository=repo,targets=[branch],candidate_targets=[branch])
            for name in ['ordinary_policy','receipt_policy']:policy[name]={branch:policy[name]['main']}
            policy['ordinary_policy'][branch].pop('paths');policy['ordinary_policy'][branch]['scope']='production-v1'
            md=fixtures.settings('true').replace(fixtures.REPO,repo)
            bundle=provision.render(cfg,policy,{},md,{'module-ci.yml':'Module CI'},cfg['tooling_sha'])
            paths=target.paths(key,repo);self.assertIn(paths[0],bundle);self.assertIn(paths[1],bundle)
            caller=bundle[paths[4]];self.assertEqual(caller.count("profile_key: '"+key+"'"),3)
            self.assertEqual(caller.count('group: tyr-native-integration-'+key),3)
            self.assertNotIn('main_ci:',caller)
            self.assertFalse(set(paths[:3])&seen);seen.update(paths[:3])
            cfg['target']='wrong'
            with self.assertRaises(ValueError):provision.render(cfg,policy,{},md,{'module-ci.yml':'Module CI'},cfg['tooling_sha'])
        for key in ['../main','unknown','Main','main/other']:
            with self.assertRaises(ValueError):target.paths(key,repo)
        with self.assertRaises(ValueError):target.paths('main','heatwaveqc/Tyr-Economy')

    def test_only_reviewed_optional_steps_may_skip(self):
        f=native.ConsumerReceiptTests();f.setUp()
        raw,policy,env=native.config()
        raw['native_profile']['gates'][0]['allowed_skipped_steps']=['Inactive infrastructure branch — legacy']
        f.profile=profiles.load(raw,policy,env)
        job=f.f.jobs['jobs'][0]
        job['steps'].append({'name':'Inactive infrastructure branch — legacy','number':99,'status':'completed','conclusion':'skipped'})
        self.assertEqual(f.observe()['job_id'],40)
        job['steps'][-1]['name']='Unreviewed test'
        with self.assertRaises(ValueError):f.observe()
        raw['native_profile']['gates'][0]['allowed_skipped_steps']=[native.STEPS[0]]
        with self.assertRaises(ValueError):profiles.load(raw,policy,env)
