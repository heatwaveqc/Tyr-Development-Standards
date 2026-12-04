#!/usr/bin/env python3
"""Validated repository-local profile for shared exact-current integration.

No API writes, credentials, dynamic imports or caller-selected repository routes.
The runtime must load this from a verified committed default-branch config and
bind it to the native caller identity before using it. Profile parsing alone
does not enable any executor.
"""
from dataclasses import dataclass
import re

import integration_policy

# Owner-approved #103 rollout; template and non-Minecraft projects are excluded.
PRODUCTS=frozenset("heatwaveqc/"+name for name in (
    "Tyr-Library","Tyr-Progression","Tyr-Economy","Tyr-Utilities","Tyr-Prefab",
    "Traders-Vengeance","Garden-of-Friendship","Creatures-of-the-Night",
    "Dreadlands","Tyr-Horror","Too-Much-Magic-Modpack","Too-Much-Tech-Modpack",
    "Too-Much-Chaos"))
ACTIONS_APP=15368
ACTIONS_BOT=41898282
PROFILE_FIELDS={"repository_id","workflow","workflow_id","context","app_id",
                "required_steps","identity_format"}
IDENTITY_FORMATS={"candidate-v1","module-commit-v1"}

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
class Profile:
    """One immutable consumer repository, integration target and ordinary CI gate."""
    repository:str
    repository_id:int
    default_branch:str
    target:str
    workflow:str
    workflow_id:int
    workflow_blob:str
    context:str
    app_id:int
    required_steps:tuple
    identity_format:str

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
    This first profile supports a single required ordinary gate job; more complex
    native gate shapes remain unsupported until reviewed evidence support exists.
    """
    require(isinstance(raw,dict) and isinstance(policy,dict),"configuration")
    p=raw.get("native_profile")
    require(isinstance(p,dict) and set(p)==PROFILE_FIELDS,"fields")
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
    require(isinstance(p["workflow"],str) and integration_policy.FILE.fullmatch(p["workflow"])
            and p["workflow"]!=caller and ident(p["workflow_id"]),"gate identity")
    blob=raw.get("candidate_workflow_blob")
    require(isinstance(blob,str) and integration_policy.SHA.fullmatch(blob),"gate blob")
    require(printable(p["context"],200) and type(p["app_id"]) is int and p["app_id"]==ACTIONS_APP,
            "app-bound required context")
    steps=p["required_steps"]
    require(isinstance(steps,list) and 3<=len(steps)<=50 and all(printable(x,160) for x in steps)
            and len(set(steps))==len(steps),"ordered required steps")
    require(isinstance(p["identity_format"],str) and p["identity_format"] in IDENTITY_FORMATS,
            "identity proof format")
    gate=policy.get("ordinary_policy",{}).get(target,{})
    require(gate.get("paths")==raw.get("allowed_paths")
            and gate.get("workflows")=={p["workflow"]:{"blob":blob,"jobs":[p["context"]],
                                                          "allowed_skipped":[]}},
            "ordinary gate policy mismatch")
    return Profile(repository,p["repository_id"],default,target,p["workflow"],p["workflow_id"],
                   blob,p["context"],p["app_id"],tuple(steps),p["identity_format"])
