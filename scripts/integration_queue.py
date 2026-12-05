#!/usr/bin/env python3
"""Read-only GitHub PR inventory. No merge, label, branch or build mutations."""
import argparse
import json
import os
import re
import sys
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path
from urllib.request import Request, urlopen
from urllib.parse import quote

SHA = re.compile(r"[0-9a-f]{40}")
BLOCK = re.compile(r"<!--\s*tyr-integration\s*\n(.*?)\n\s*-->", re.S)
READY = "status: ready-for-integration"

def handoff(pr):
    blocks = BLOCK.findall(pr.get("body") or "")
    if len(blocks) != 1:
        raise ValueError("exactly one handoff required")
    x = json.loads(blocks[0])
    fields = {"schema","head","target","writer","depends_on","acceptance","scope"}
    if not isinstance(x, dict) or not fields <= set(x) <= fields | {"qa"} or type(x["schema"]) is not int or x["schema"] != 1:
        raise ValueError("invalid handoff schema")
    if not isinstance(x["head"], str) or not SHA.fullmatch(x["head"]) or x["head"] != pr["head"]["sha"]:
        raise ValueError("stale or invalid handoff head")
    if x["target"] != pr["base"]["ref"]:
        raise ValueError("stale handoff target")
    for k in ("writer", "acceptance", "scope"):
        if not isinstance(x[k], str) or not x[k].strip() or len(x[k]) > 500:
            raise ValueError("invalid " + k)
    if "qa" in x and (not isinstance(x["qa"],list) or len(x["qa"])>20 or not all(isinstance(v,str) and 0<len(v)<=500 for v in x["qa"])):
        raise ValueError("invalid additional QA obligations")
    deps = x["depends_on"]
    if not isinstance(deps, list) or any(type(n) is not int or n <= 0 or n == pr["number"] for n in deps) or len(set(deps)) != len(deps):
        raise ValueError("invalid dependency list")
    return x

def latest_checks(rows):
    latest = {}
    for c in rows:
        key = (c.get("app", {}).get("id"), c["name"])
        if key not in latest or c["id"] > latest[key]["id"]:
            latest[key] = c
    return sorted(({"name":c["name"],"status":c["status"],"conclusion":c.get("conclusion"),"url":c.get("html_url")} for c in latest.values()), key=lambda x:x["name"])

def disposition(pr, h, deps, checks, base, merge_sha, collisions):
    reasons = []
    if pr.get("draft"): reasons.append("draft")
    if READY not in {x["name"] for x in pr.get("labels", [])}: reasons.append("not ready-labelled")
    if not h: reasons.append("missing/stale handoff")
    if any(not d["merged"] for d in deps): reasons.append("dependency not merged")
    if pr["base"]["sha"] != base: reasons.append("base snapshot stale")
    if pr.get("mergeable") is not True: reasons.append("mergeability false or pending")
    if not checks: reasons.append("no head checks returned")
    if any(c["status"] != "completed" or c["conclusion"] not in ("success","neutral","skipped") for c in checks):
        reasons.append("head checks pending/failed")
    if not merge_sha: reasons.append("no verified current prospective merge")
    if collisions: reasons.append("shared paths require semantic review")
    return reasons

class API:
    def __init__(self, repo, token):
        if not re.fullmatch(r"[\w.-]+/[\w.-]+", repo): raise ValueError("invalid repo")
        self.root = "https://api.github.com/repos/" + repo
        self.headers = {"Authorization":"Bearer "+token,"Accept":"application/vnd.github+json","X-GitHub-Api-Version":"2022-11-28","User-Agent":"tyr-integration-inventory"}
    def get(self, path):
        with urlopen(Request(self.root+path,headers=self.headers),timeout=30) as resp:
            return json.load(resp)
    def pages(self, path, key=None):
        sep = "&" if "?" in path else "?"
        for p in range(1, 101):
            raw = self.get(path+sep+"per_page=100&page="+str(p))
            rows = raw[key] if key else raw
            yield from rows
            if len(rows)<100: return
        raise RuntimeError("pagination limit; inventory incomplete")

def inventory(api, targets):
    pulls = list(api.pages("/pulls?state=open&sort=created&direction=asc"))
    bases = {t:api.get("/git/ref/heads/"+quote(t,safe="/"))["object"]["sha"] for t in targets}
    owners = defaultdict(list)
    rows = []
    by_number = {p["number"]:p for p in pulls}
    for p in pulls:
        n, target = p["number"], p["base"]["ref"]
        # Record all bases, even stacked or excluded work; no silent omission.
        row = {"pr":n,"title":p["title"],"url":p["html_url"],"head":p["head"]["sha"],
               "target":target,"draft":p["draft"],"labels":[l["name"] for l in p["labels"]],
               "created_at":p["created_at"],"updated_at":p["updated_at"]}
        try: row["handoff"] = handoff(p)
        except (ValueError, TypeError, KeyError) as e: row["handoff_error"] = str(e)
        if target not in bases:
            row["reasons"] = ["stacked or outside configured target"]
            rows.append(row); continue
        # Include rename source as a collision, and explicitly fail closed on truncated file lists.
        files = list(api.pages(f"/pulls/{n}/files"))
        row["paths"] = sorted({f[k] for f in files for k in ("filename","previous_filename") if f.get(k)})
        row["paths_incomplete"] = len(files) >= 3000
        for path in row["paths"]: owners[(target,path)].append(n)
        rows.append(row)
    dep_cache = {}
    for row in rows:
        target,n = row["target"],row["pr"]
        if target not in bases: continue
        row["collisions"] = {p:[i for i in owners[(target,p)] if i!=n] for p in row["paths"] if len(owners[(target,p)])>1}
        # Legacy and draft work remains visible with actual live check evidence.
        checks = latest_checks(list(api.pages(f"/commits/{row['head']}/check-runs", "check_runs")))
        row["head_checks"] = checks
        if row["draft"] or not row.get("handoff") or READY not in row["labels"]:
            row["reasons"] = (["draft"] if row["draft"] else []) + (["missing/stale handoff"] if not row.get("handoff") else []) + (["not ready-labelled"] if READY not in row["labels"] else [])
            continue
        pr = api.get(f"/pulls/{n}")
        row["base_sha"] = bases[target]
        row["dependencies"] = []
        for d in row["handoff"]["depends_on"]:
            if d not in dep_cache: dep_cache[d] = api.get(f"/pulls/{d}")
            dp=dep_cache[d]
            row["dependencies"].append({"pr":d,"merged":bool(dp["merged"]),"target":dp["base"]["ref"]})
        merge_sha = pr.get("merge_commit_sha")
        if pr["mergeable"] is True and merge_sha and SHA.fullmatch(merge_sha):
            commit = api.get("/git/commits/"+merge_sha)
            if [p["sha"] for p in commit["parents"]] == [bases[target],row["head"]]:
                row["candidate"]={"sha":merge_sha,"tree":commit["tree"]["sha"],"base":bases[target],"head":row["head"]}
        row["reasons"] = disposition(pr,row["handoff"],row["dependencies"],checks,bases[target],row.get("candidate"),row["collisions"])
        if pr["head"]["sha"] != row["head"] or pr["base"]["ref"] != target or not handoff_matches(pr,row["handoff"]):
            row["reasons"].append("PR changed during inventory")
        if row["paths_incomplete"]: row["reasons"].append("changed path inventory truncated")
        row["candidate_checks"] = latest_checks(list(api.pages(f"/commits/{row['candidate']['sha']}/check-runs","check_runs"))) if row.get("candidate") else []
        # These are evidence, not enforcement: branch-specific required contexts
        # and independent review remain the integration writer's responsibility.
        row["reasons"].append("independent review and exact-candidate required checks")
    return {"schema":1,"generated_at":datetime.now(timezone.utc).isoformat(),"bases":bases,"rows":rows,"read_only":True}

def handoff_matches(pr,h):
    try: return handoff(pr)==h
    except (ValueError,TypeError,KeyError): return False

def report(data):
    lines = ["# Integration inventory (read-only)", "", f"Open PRs: {len(data['rows'])}", ""]
    for target,sha in data["bases"].items():
        rows=[r for r in data["rows"] if r["target"]==target]
        lines.extend([f"## {target} @ {sha}", "", f"{len(rows)} PRs; {sum(bool(r.get('candidate')) for r in rows)} exact prospective merges identified.", ""])
        for r in rows:
            # No untrusted PR titles or body content in the workflow summary.
            checks=r.get("head_checks",[])
            counts = f"{sum(c['conclusion']=='success' for c in checks)}/{len(checks)} successful head checks"
            lines.append(f"- #{r['pr']} @ {r['head'][:12]}: "+counts+"; "+("; ".join(r["reasons"]) or "review required"))
        lines.append("")
    others=[r for r in data["rows"] if r["target"] not in data["bases"]]
    lines.append("Other/stacked targets: "+(", ".join("#"+str(r["pr"]) for r in others) or "none"))
    return "\n".join(lines)+"\n"

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--repo",default=os.environ.get("GITHUB_REPOSITORY"))
    p.add_argument("--targets",required=True)
    p.add_argument("--output",type=Path,required=True)
    args=p.parse_args()
    data=inventory(API(args.repo,os.environ["GITHUB_TOKEN"]),args.targets.split(","))
    args.output.write_text(json.dumps(data,indent=2)+"\n",encoding="utf-8")
    summary=report(data)
    print(summary)
    if os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(os.environ["GITHUB_STEP_SUMMARY"],"a",encoding="utf-8") as f:f.write(summary)

if __name__=="__main__": main()
