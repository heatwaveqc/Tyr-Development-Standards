#!/usr/bin/env python3
"""Generate reviewed repository-local integration config/caller; never mutate GitHub.

Inputs are explicit administrator/integrator evidence, not inferred settings.
The resulting bundle is staged for review; it is not activation authority.
"""
import argparse
import json
from pathlib import Path
import tempfile

import integration_native_profile as profiles
import integration_native_clean as clean
import integration_policy
import integration_production as production
import integration_target as targets
import repository_settings_mirror as mirror
from provision_module_workflows import write_bundle

TEMPLATE=Path(__file__).resolve().parents[1]/"templates/integration-native-consumer.yml.in"
CALLER=".github/workflows/native-clean.yml"

def render(raw,policy,qa,settings,workflow_names,pin):
    clean.ordinary.sha(pin)
    key=targets.key_for(raw.get("caller"),raw.get("repository"))
    inputs=targets.paths(key,raw["repository"])
    caller_path=inputs[4]
    if key and (raw["target"]!=targets.KEYS[key] or raw.get("production_policy",{}).get("kind")!="pack"):
        raise ValueError("target profile mismatch")
    if raw.get("tooling_sha")!=pin:
        raise ValueError("immutable config/caller pin mismatch")
    if raw.get("mode") not in ("shadow","native"):
        raise ValueError("invalid local mode")
    repo=raw["repository"]
    default=policy["default_branch"]
    env={"GITHUB_REPOSITORY":repo,
         "GITHUB_REPOSITORY_ID":str(raw["native_profile"]["repository_id"]),
         "GITHUB_REF":"refs/heads/"+default,
         "GITHUB_WORKFLOW_REF":repo+"/"+caller_path+"@refs/heads/"+default}
    profile=profiles.load(raw,policy,env)
    # Validate the full existing policy schema using its canonical parser.
    with tempfile.TemporaryDirectory() as d:
        p=Path(d)/"policy.json"
        p.write_text(json.dumps(policy),encoding="utf-8")
        integration_policy.load(p)
    clean.config_from_mirror(raw,policy,settings,profile=profile)
    if raw["mode"]=="native":
        mirror.lookup(settings,repo,"actions.variable.TYR_NATIVE_INTEGRATION_ENABLED",observed="true")
    else:
        # Missing or false is safe; never generate an active shadow bundle.
        entries=mirror.parse(settings,repo)["settings"]
        if entries.get("actions.variable.TYR_NATIVE_INTEGRATION_ENABLED",{}).get("value") not in (None,"false"):
            raise ValueError("shadow setup requires disabled native opt-in")
    if not isinstance(qa,dict) or len(qa)>1000 or not all(
            isinstance(k,str) and clean.re.fullmatch(r"#[1-9][0-9]*",k)
            and isinstance(v,list) and len(v)<=50 and all(isinstance(x,str) and 0<len(x)<=500 for x in v)
            for k,v in qa.items()):
        raise ValueError("explicit QA obligations required")
    workflows={g.workflow for g in profile.gates}
    if not isinstance(workflow_names,dict) or set(workflow_names)!=workflows or not all(
            profiles.printable(v,150) for v in workflow_names.values()) or len(set(workflow_names.values()))!=len(workflows):
        raise ValueError("reviewed workflow display names required")
    substitutions={"PIN":pin,"REPOSITORY":repo,"DEFAULT":default,
                   "ISSUE":str(raw["ledger"]["issue_number"]),"ISSUE_ID":str(raw["ledger"]["issue_id"]),
                   "WORKFLOW_NAMES":json.dumps(sorted(workflow_names.values()),ensure_ascii=True)}
    # Repo/branch strings are embedded in expressions. Profile validation
    # already restricts them to literal-safe identifiers.
    caller=TEMPLATE.read_text(encoding="utf-8")
    for token,value in substitutions.items():
        caller=caller.replace("@@"+token+"@@",value)
    if not (production.enabled(raw) and raw["production_policy"]["kind"]=="module"):
        caller=caller.split("  main_ci:\n",1)[0]
    if key:
        caller=caller.replace("      tooling_sha: ","      profile_key: '"+key+"'\n      tooling_sha: ")
        caller=caller.replace("group: tyr-native-integration-local","group: tyr-native-integration-"+key)
    if "@@" in caller:
        raise ValueError("unresolved caller placeholder")
    def canonical(v):
        return json.dumps(v,indent=2,sort_keys=True,ensure_ascii=True)+"\n"
    bundle={caller_path:caller,inputs[0]:canonical(raw),inputs[1]:canonical(policy)}
    if not production.enabled(raw):
        bundle[inputs[2]]=canonical(qa)
    return bundle

def main():
    p=argparse.ArgumentParser(description=__doc__)
    for name in ("config","policy","qa","settings-mirror","workflow-names","tooling-sha","output"):
        p.add_argument("--"+name,required=True)
    a=p.parse_args()
    def read(name):
        return mirror.decode(Path(name).read_text(encoding="utf-8"))
    bundle=render(read(a.config),read(a.policy),read(a.qa),
                  Path(a.settings_mirror).read_text(encoding="utf-8"),
                  read(a.workflow_names),a.tooling_sha)
    write_bundle(a.output,bundle)

if __name__=="__main__":
    main()
