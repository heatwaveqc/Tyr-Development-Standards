"""Recover suppressed module main CI after an authenticated native merge.

Separate actions-write job. No merge/ref/release operation or candidate code.
Never retry an uncertain dispatch or a failing CI run.
"""
import argparse
import json
import os
from pathlib import Path
import subprocess

import integration_consumer as consumer
import integration_native_clean as clean
import integration_native_result as native
import integration_queue as queue

def plan(api, cfg, profile, source, run_id):
    if (cfg.get('schema') != 2 or cfg['production_policy']['kind'] != 'module'
            or profile.target != profile.default_branch or profile.target != 'main'
            or not any(g.workflow == 'module-ci.yml' for g in profile.gates)):
        raise ValueError('unsupported module main CI target')
    profile.verify_api(api)
    if api.get('/git/ref/heads/main')['object']['sha'] != source:
        raise ValueError('main moved before CI dispatch')
    attempts, _ = clean.records(api, cfg, profile=profile)
    matches = [v for v in attempts.values() if v['after'] is not None
               and v['before']['run_id'] == run_id
               and v['after']['state'] == 'integrated'
               and v['after']['result'].get('merge_commit') == source]
    if len(matches) != 1:
        raise ValueError('authenticated native merge checkpoint missing')
    result = native.acquire(api, matches[0]['before']['snapshot'],
                            repository=profile.repository, target='main')
    if result.get('state') != 'integrated' or result.get('merge_commit') != source:
        raise ValueError('actual native merge differs')
    blob = api.get('/contents/.github/workflows/module-ci.yml?ref=' + source)['sha']
    if any(g.workflow_blob != blob for g in profile.gates if g.workflow == "module-ci.yml"):
        raise ValueError('module CI changed')
    data = api.get('/actions/workflows/module-ci.yml/runs?branch=main&head_sha=' + source + '&per_page=100')
    rows = data['workflow_runs']
    if data['total_count'] != len(rows) or len(rows) >= 100:
        raise ValueError('incomplete main CI inventory')
    matching = [r for r in rows if r.get('event') in ('push','workflow_dispatch')
                and r.get('head_sha') == source and r.get('head_branch') == 'main'
                and r.get('path') == '.github/workflows/module-ci.yml']
    if matching:
        latest = max(matching, key=lambda r:r['id'])
        return {'state':'existing','run_id':latest['id'],'source':source}
    return {'state':'dispatch','source':source}

def main():
    p=argparse.ArgumentParser()
    p.add_argument('--local',type=Path,required=True)
    p.add_argument('--tooling-sha',required=True)
    p.add_argument('--source-sha',required=True)
    a=p.parse_args()
    env=os.environ
    try:
        if env.get('GITHUB_RUN_ATTEMPT')!='1':
            raise ValueError('uncertain dispatch cannot be replayed')
        source=consumer.ordinary.sha(a.source_sha)
        raw,policy,profile,cfg,qa,text=consumer.local_inputs(
            a.local.resolve(),Path(__file__).resolve().parents[1],a.tooling_sha,env)
        clean.native_opt_in(cfg,env,profile=profile)
        api=queue.API(profile.repository,env['GITHUB_TOKEN'])
        result=plan(api,cfg,profile,source,int(env['GITHUB_RUN_ID']))
        if result['state']=='dispatch':
            # An accepted/uncertain request is never retried by this job.
            subprocess.run(['gh','api','--method','POST',
                'repos/'+profile.repository+'/actions/workflows/module-ci.yml/dispatches',
                '--input','-'],input=json.dumps({'ref':'main'}),text=True,
                stdout=subprocess.PIPE,stderr=subprocess.PIPE,check=True,timeout=60,
                env=dict(env,GH_TOKEN=env['GITHUB_TOKEN']))
            result['state']='dispatched'
        print('Tyr module main CI: '+json.dumps(result,sort_keys=True))
        return 0
    except (ValueError,KeyError,TypeError,RuntimeError,OSError,subprocess.SubprocessError):
        print('Tyr module main CI: HOLD verified-source-or-dispatch')
        return 1

if __name__=='__main__':
    raise SystemExit(main())
