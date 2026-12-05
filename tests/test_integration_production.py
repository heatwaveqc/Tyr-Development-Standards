"""Production eligibility uses actual change evidence, not filename opt-ins."""
import copy
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import integration_production as production
import integration_native_profile as profiles
import integration_native_clean as clean
import integration_queue as queue
import integration_consumer as consumer
import provision_native_integration as provision
import test_integration_consumer as fixtures
import test_integration_native_profile as native

def setup():
    f, cfg, policy, env, event = fixtures.setup()
    cfg.update(schema=2, production_policy={'schema': 1, 'kind': 'module', 'excluded_paths': []})
    cfg.pop('allowed_paths')
    scope = policy['ordinary_policy']['main']
    scope.pop('paths')
    scope['scope'] = production.SCOPE
    return f, cfg, policy, env

class ProductionTests(unittest.TestCase):
    def test_new_source_and_build_inputs_need_no_scope_or_issue_edit(self):
        f, cfg, policy, env = setup()
        p = profiles.load(cfg, policy, env)
        clean.validate_config(cfg, policy, profile=p)
        for path in ['src/main/java/NewFeature.java', 'src/main/resources/data/new/recipe.json',
                     'tools/new_provider_audit.py', 'build.gradle', 'config/new.toml', 'docs/new.md']:
            row = {'paths': [path], 'handoff': {'acceptance': '#9999'}}
            production.validate_paths(row, cfg)
            self.assertTrue(production.obligations(row, cfg))
        self.assertNotIn('paths', policy['ordinary_policy']['main'])
        self.assertNotIn('allowed_paths', cfg)
        bundle = provision.render(cfg, policy, {}, fixtures.settings("true"), {'module-ci.yml':'Module CI'}, cfg['tooling_sha'])
        self.assertNotIn('.github/integration-qa.json', bundle)

    def test_mixed_sensitive_paths_and_unsafe_evidence_hold(self):
        _, cfg, _, _ = setup()
        for path in ['.github/workflows/new.yml', 'AGENTS.md', 'nested/AGENTS.md',
                     'docs/repository-settings.md', 'scripts/integration_consumer.py',
                     '.env.production', 'client.p12', 'build/libs/product.jar', '../escape', 'a\\b']:
            with self.subTest(path=path), self.assertRaises(ValueError):
                production.validate_paths({'paths':['src/New.java',path]},cfg)
        with self.assertRaises(ValueError):
            production.validate_paths({'paths':['src/New.java'],'paths_incomplete':True},cfg)
        cfg['production_policy']['excluded_paths']=['src/main/java']
        with self.assertRaises(ValueError):
            production.validate(cfg)

    def test_profiles_combine_and_cannot_waive_required_coverage(self):
        _, cfg, _, _ = setup()
        row={'paths':['src/client/SaveScreen.java','src/resources/recipes/test.json'],
             'handoff':{'qa':['Verify the existing save migration case.']}}
        result=production.obligations(row,cfg)
        for key in ['module','ui','persistence','content']:
            self.assertIn(production.QA[key],result)
        self.assertIn('Verify the existing save migration case.',result)
        row['handoff']['qa']=[False]
        with self.assertRaises(ValueError): production.obligations(row,cfg)

    def test_modes_cover_added_deleted_and_both_rename_sides(self):
        class API:
            mode='100644'
            def get(self,path):
                if path.startswith('/git/commits/'):
                    return {'tree':{'sha':'a'*40}}
                return {'truncated':False,'tree':[{'path':p,'mode':self.mode,'type':'blob'}
                                                for p in ['src/Old.java','src/New.java']]}
        row={'head':'b'*40,'candidate':{'base':'c'*40,'sha':'d'*40},
             'paths':['src/Old.java','src/New.java']}
        production.validate_modes(API(),row)
        for mode in ['120000','160000','040000']:
            api=API();api.mode=mode
            with self.subTest(mode=mode),self.assertRaises(ValueError):
                production.validate_modes(api,row)

    def test_schema2_native_merge_records_default_qa_and_replay(self):
        f,cfg,policy,env=setup()
        f.cfg=cfg;f.policy=policy;f.profile=profiles.load(cfg,policy,env)
        f.row['paths']=['src/main/java/NewFeature.java']
        m=f.clean
        with patch.object(m.queue,'inventory',return_value={'rows':[f.row]}), \
             patch.object(m,'evaluate',return_value=f.result), \
             patch.object(m.existing,'live_candidate',return_value={}), \
             patch.object(m.existing,'authorization',return_value=f.result['authorization']), \
             patch.object(m.native,'acquire',return_value={'state':'integrated','merge_commit':'f'*40}):
            out=f.run_once()
            self.assertEqual(out['state'],'integrated')
            self.assertEqual(f.run_once()['results'][0]['reason'],'grant already attempted')
        attempts,_=m.records(f.api,cfg,profile=f.profile)
        before=next(iter(attempts.values()))['before']
        self.assertIn(production.QA['module'],before['qa'])
        self.assertEqual(len(f.merges),1)

    def test_reviewed_skipped_jobs_are_not_required_checks(self):
        raw,policy,env=native.config()
        raw['native_profile']['nonrequired_skipped']={'module-ci.yml':['manual-smoke']}
        policy['ordinary_policy']['main']['workflows']['module-ci.yml']['allowed_skipped']=['manual-smoke']
        p=profiles.load(raw,policy,env)
        self.assertEqual(p.workflow_skipped,{'manual-smoke'})
        self.assertEqual(p.required_checks,[{'context':native.CONTEXT,'integration_id':15368}])
        raw['native_profile']['nonrequired_skipped']['module-ci.yml']=[native.CONTEXT]
        with self.assertRaises(ValueError):profiles.load(raw,policy,env)

    def test_skipped_smoke_inventory_is_corroborated_without_running_smoke(self):
        f=native.ConsumerReceiptTests();f.setUp()
        raw,policy,env=native.config()
        raw['native_profile']['nonrequired_skipped']={'module-ci.yml':['manual-smoke']}
        policy['ordinary_policy']['main']['workflows']['module-ci.yml']['allowed_skipped']=['manual-smoke']
        f.profile=profiles.load(raw,policy,env)
        extra={'id':41,'name':'manual-smoke','run_id':20,'run_attempt':1,
               'head_sha':f.f.head,'status':'completed','conclusion':'skipped'}
        f.f.jobs['jobs'].append(extra);f.f.jobs['total_count']=2
        self.assertEqual(f.observe()['job_id'],40)
        for value in ['success','failure',None]:
            extra['conclusion']=value
            with self.subTest(value=value),self.assertRaises(ValueError):f.observe()
