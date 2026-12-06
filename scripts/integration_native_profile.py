#!/usr/bin/env python3
"""Validated repository-local profile for shared exact-current integration.

No API writes, credentials, dynamic imports or caller-selected repository routes.
The runtime must load this from a verified committed default-branch config and
bind it to the native caller identity before using it. Profile parsing alone
does not enable any executor.
"""
from dataclasses import dataclass, replace
import re

import integration_policy
import integration_production as production

# Owner-approved #103 rollout; template and non-Minecraft projects are excluded.
PRODUCTS=frozenset("heatwaveqc/"+name for name in (
    "Tyr-Library","Tyr-Progression","Tyr-Economy","Tyr-Utilities","Tyr-Prefab",
    "Traders-Vengeance","Garden-of-Friendship","Creatures-of-the-Night",
    "Dreadlands","Tyr-Horror","Too-Much-Magic-Modpack","Too-Much-Tech-Modpack",
    "Too-Much-Chaos"))
ACTIONS_APP=15368
ACTIONS_BOT=41898282
PROFILE_FIELDS={"repository_id","gates"}
GATE_FIELDS={"workflow","workflow_id","workflow_blob","context","app_id",
             "required_steps","identity_format"}
WRAPPER_FORMAT="module-success-wrapper-v1"
WRAPPER_CONTEXT="compile-and-test"
MODULE_CONTEXT="module / verify"
WRAPPER_STEP="Require successful shared module verification"
SCOPE_FORMAT="module-scope-v1"
RESOURCE_SCOPE_FORMAT="module-scope-v2"
SCOPE_COMMON=("Checkout exact candidate","Verify checkout and toolchain selection",
              "Classify exact candidate and verify full baseline")
SCOPE_MARKDOWN=("Retain Markdown-only validation evidence",)
SCOPE_FULL=("Run actions/setup-java@v4","Run gradle/actions/setup-gradle@v4",
            "Compile, run module checks, build local JAR",
            "Retain separate bounded-CI diagnostic evidence",
            "Verify tests, JAR metadata and record artifact provenance",
            "Retain verification evidence")
SCOPE_RESOURCE=("Verify resource validation evidence","Retain resource validation evidence")
SCOPE_POST=("Post Run gradle/actions/setup-gradle@v4","Post Run actions/setup-java@v4")
IDENTITY_FORMATS={"candidate-v1","module-commit-v1","checkout-v1",WRAPPER_FORMAT,SCOPE_FORMAT,RESOURCE_SCOPE_FORMAT}
MAX_GATES=16

def require(ok,reason):
    if not ok:
        raise ValueError("invalid native profile: "+reason)

def ident(value):
    return type(value) is int and 0<value<2**63

def ref(value):
    return (isinstance(value,str) and integration_policy.REF.fullmatch(value)
            and not any(x in value for x in ("..","//","@{"))
            and not value.endswith(("/",".",".lock"))
            and all(not part.startswith(".") and not part.endswith(".lock")
                    for part in value.split("/")))

def printable(value,limit):
    return isinstance(value,str) and 0<len(value)<=limit and value==value.strip() and all(
        32<=ord(c)<127 for c in value)

@dataclass(frozen=True)
class Gate:
    """One exact reviewed native required check and its workflow/steps."""
    workflow:str
    workflow_id:int
    workflow_blob:str
    context:str
    app_id:int
    required_steps:tuple
    identity_format:str
    required:bool=True
    allowed_skipped_steps:tuple=()

@dataclass(frozen=True)
class Profile:
    """One immutable consumer repository, target and complete required gate set."""
    repository:str
    repository_id:int
    default_branch:str
    target:str
    gates:tuple
    selected:int=0
    nonrequired_skipped:tuple=()

    @property
    def gate(self):
        return self.gates[self.selected]

    @property
    def workflow(self):
        return self.gate.workflow

    @property
    def workflow_id(self):
        return self.gate.workflow_id

    @property
    def workflow_blob(self):
        return self.gate.workflow_blob

    @property
    def context(self):
        return self.gate.context

    @property
    def app_id(self):
        return self.gate.app_id

    @property
    def required_steps(self):
        return self.gate.required_steps

    @property
    def identity_format(self):
        return self.gate.identity_format

    @property
    def allowed_skipped_steps(self):
        return self.gate.allowed_skipped_steps

    def gate_profiles(self):
        return tuple(replace(self,selected=i) for i in range(len(self.gates)))

    @property
    def workflow_contexts(self):
        return frozenset(g.context for g in self.gates if g.workflow==self.workflow)

    @property
    def workflow_skipped(self):
        return frozenset(dict(self.nonrequired_skipped).get(self.workflow,()))

    @property
    def required_checks(self):
        return [{"context":g.context,"integration_id":g.app_id} for g in self.gates if g.required]

    @property
    def root(self):
        return "https://api.github.com/repos/"+self.repository

    @property
    def path(self):
        return ".github/workflows/"+self.workflow

    def repository_matches(self,value):
        return (isinstance(value,dict) and value.get("full_name")==self.repository
                and ident(value.get("id")) and value["id"]==self.repository_id)

    def verify_api(self,api):
        require(api.root==self.root,"API repository")
        live=api.get("")
        require(self.repository_matches(live) and live.get("default_branch")==self.default_branch,
                "live repository identity")

def load(raw,policy,env):
    """Validate committed config against policy and the caller's native context.

    Caller must first verify committed input bytes and immutable tooling pin.
    No fallback to a Standards identity is permitted for consumer configuration.
    Every required job has its own immutable native check evidence. Jobs in
    the same workflow share one exact reviewed workflow identity and run.
    """
    require(isinstance(raw,dict) and isinstance(policy,dict),"configuration")
    p=raw.get("native_profile")
    require(isinstance(p,dict) and PROFILE_FIELDS <= set(p) <= PROFILE_FIELDS | {"nonrequired_skipped"},"fields")
    repository=raw.get("repository")
    target=raw.get("target")
    default=policy.get("default_branch")
    require(repository in PRODUCTS and repository==policy.get("repository")==env.get("GITHUB_REPOSITORY"),
            "repository allowlist/caller")
    require(ident(p["repository_id"]) and str(p["repository_id"])==env.get("GITHUB_REPOSITORY_ID"),
            "repository numeric identity")
    require(ref(default) and ref(target) and target in policy.get("targets",[])
            and target in policy.get("candidate_targets",[])
            and env.get("GITHUB_REF")=="refs/heads/"+default,"target/default branch")
    caller=raw.get("caller")
    require(isinstance(caller,str) and integration_policy.FILE.fullmatch(caller)
            and env.get("GITHUB_WORKFLOW_REF")==repository+"/.github/workflows/"+caller+"@refs/heads/"+default,
            "trusted caller")
    require(raw.get("allow_clean_advance") is False,"exact-current only")
    entries=p["gates"]
    require(isinstance(entries,list) and 1<=len(entries)<=MAX_GATES,"required gate inventory")
    gates=[]
    workflows={}
    ids={}
    contexts=set()
    for g in entries:
        require(isinstance(g,dict) and GATE_FIELDS<=set(g)<=GATE_FIELDS|{"required","allowed_skipped_steps"},"gate fields")
        required=g.get("required",True)
        require(type(required) is bool,"native required gate flag")
        name=g["workflow"]
        wid=g["workflow_id"]
        blob=g["workflow_blob"]
        context=g["context"]
        require(isinstance(name,str) and integration_policy.FILE.fullmatch(name)
                and name!=caller and ident(wid),"gate identity")
        require(isinstance(blob,str) and integration_policy.SHA.fullmatch(blob),"gate blob")
        require(printable(context,200) and type(g["app_id"]) is int and g["app_id"]==ACTIONS_APP
                and context not in contexts,"unique app-bound required context")
        contexts.add(context)
        fmt=g["identity_format"]
        require(isinstance(fmt,str) and fmt in IDENTITY_FORMATS,"identity proof format")
        steps=g["required_steps"]
        require(isinstance(steps,list) and (1 if fmt==WRAPPER_FORMAT else 2 if fmt=="checkout-v1" else 3)<=len(steps)<=50
                and all(printable(x,160) for x in steps) and len(set(steps))==len(steps),
                "ordered required steps")
        if fmt=="checkout-v1":
            # The reviewed auxiliary workflow uses the real checkout action
            # before tests. Do not treat a free-form test log as checkout proof.
            require(steps[0] in ("Run actions/checkout@v4","Checkout exact candidate"),
                    "explicit checkout step")
        if fmt==WRAPPER_FORMAT:
            require(required and name=="module-ci.yml" and context==WRAPPER_CONTEXT
                    and steps==[WRAPPER_STEP],"reviewed required module wrapper shape")
        if fmt in (SCOPE_FORMAT,RESOURCE_SCOPE_FORMAT):
            require(name=="module-ci.yml" and context==MODULE_CONTEXT and tuple(steps)==SCOPE_COMMON,
                    "reviewed scope-aware module shape")
        if not required:
            require(name=="module-ci.yml" and context==MODULE_CONTEXT and fmt in ("module-commit-v1",SCOPE_FORMAT,RESOURCE_SCOPE_FORMAT),
                    "evidence-only job must be actual module verification")
        previous=workflows.setdefault(name,{"blob":blob,"jobs":[],"allowed_skipped":[]})
        require(previous["blob"]==blob and ids.setdefault(wid,name)==name
                and all(prior.workflow_id==wid for prior in gates if prior.workflow==name),
                "conflicting workflow identity")
        previous["jobs"].append(context)
        optional=g.get("allowed_skipped_steps",[])
        require(isinstance(optional,list) and len(optional)<=16 and len(set(optional))==len(optional)
                and all(isinstance(n,str) and 0<len(n)<=160 and n==n.strip() and n.isprintable() and n not in steps for n in optional),"skipped step inventory")
        if fmt in (SCOPE_FORMAT,RESOURCE_SCOPE_FORMAT):
            require(set(optional)==set(SCOPE_MARKDOWN+SCOPE_FULL+SCOPE_POST+(SCOPE_RESOURCE if fmt==RESOURCE_SCOPE_FORMAT else ())),"exact scoped step inventory")
        gates.append(Gate(name,wid,blob,context,g["app_id"],tuple(steps),fmt,required,tuple(optional)))
    skipped=p.get("nonrequired_skipped",{})
    require(isinstance(skipped,dict) and set(skipped)<=set(workflows),"nonrequired workflow inventory")
    for name,names in skipped.items():
        require(isinstance(names,list) and len(names)<=16 and len(set(names))==len(names)
                and all(printable(n,200) and n not in workflows[name]["jobs"] for n in names),
                "nonrequired skipped job inventory")
        workflows[name]["allowed_skipped"]=sorted(names)
    # A no-checkout wrapper is never an independent exact-candidate receipt.
    # Its associated real module job is mandatory evidence even when native
    # protection requires only the wrapper. Both are pinned to one workflow.
    wrappers=[g for g in gates if g.identity_format==WRAPPER_FORMAT]
    evidence=[g for g in gates if not g.required]
    require(any(g.required for g in gates),"no native required gates")
    if wrappers or evidence:
        require(len(wrappers)==len(evidence)==1,"wrapper requires exactly one linked evidence job")
        wrapper,module=wrappers[0],evidence[0]
        require((wrapper.workflow,wrapper.workflow_id,wrapper.workflow_blob)==
                (module.workflow,module.workflow_id,module.workflow_blob)
                and workflows[wrapper.workflow]["jobs"] in ([MODULE_CONTEXT,WRAPPER_CONTEXT],
                                                            [WRAPPER_CONTEXT,MODULE_CONTEXT]),
                "wrapper and module must share complete reviewed workflow inventory")
        require(module.identity_format in (SCOPE_FORMAT,RESOURCE_SCOPE_FORMAT) or all(step in module.required_steps for step in (
            "Checkout exact candidate","Verify checkout and toolchain selection",
            "Compile, run module checks, build local JAR",
            "Verify tests, JAR metadata and record artifact provenance")),
            "linked module requires actual checkout and validation steps")
    require(raw.get("candidate_workflow_blob")==gates[0].workflow_blob,"primary gate blob mismatch")
    gate=policy.get("ordinary_policy",{}).get(target,{})
    require((gate.get("scope")==production.SCOPE if production.enabled(raw) else
             gate.get("paths")==raw.get("allowed_paths"))
            and gate.get("workflows")==workflows,"ordinary gate policy mismatch")
    return Profile(repository,p["repository_id"],default,target,tuple(gates),
                   nonrequired_skipped=tuple((k,tuple(sorted(v))) for k,v in sorted(skipped.items())))
