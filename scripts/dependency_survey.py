"""Read-only dependency survey core: inventory in, metadata observations out.

Providers own ecosystem-specific comparison; the core never compares version strings.
No provider can apply an update through this interface.
"""
from __future__ import annotations

import argparse
from collections import Counter
from datetime import datetime, timedelta, timezone
import hashlib
import json
from pathlib import Path
import re
import sys
import subprocess

SCHEMA = 1
STATUSES = ("current", "update available", "held", "lookup failed")


class SurveyError(ValueError):
    """A malformed inventory or unverifiable metadata result."""


def canonical(value):
    return json.dumps(value, sort_keys=True, ensure_ascii=True, separators=(",", ":"))


def digest(value):
    return hashlib.sha256(canonical(value).encode()).hexdigest()


def timestamp(value):
    if not isinstance(value, str):
        raise SurveyError("timestamp must be ISO 8601")
    try:
        result = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        raise SurveyError("invalid ISO 8601 timestamp") from None
    if result.tzinfo is None:
        raise SurveyError("timestamp requires timezone")
    return result.astimezone(timezone.utc)


def validate_inventory(inventory):
    """Validate exact source and unique occurrence identities; preserve duplicate versions."""
    if not isinstance(inventory, dict) or inventory.get("schema") != SCHEMA:
        raise SurveyError("unsupported inventory schema")
    if not re.fullmatch(r"[0-9a-f]{40}|[0-9a-f]{64}", str(inventory.get("source_sha", ""))):
        raise SurveyError("exact source SHA required")
    rows = inventory.get("dependencies")
    if not isinstance(rows, list) or not rows:
        raise SurveyError("nonempty dependency inventory required")
    seen = set()
    for row in rows:
        if not isinstance(row, dict):
            raise SurveyError("dependency must be object")
        for key in ("id", "name", "provider", "version", "scope"):
            if not isinstance(row.get(key), str) or not row[key].strip():
                raise SurveyError("dependency field missing: " + key)
        if row["id"] in seen:
            raise SurveyError("duplicate dependency occurrence: " + row["id"])
        seen.add(row["id"])
        if "hold" in row and (not isinstance(row["hold"], str) or not row["hold"].strip()):
            raise SurveyError("hold requires reason")
        if not isinstance(row.get("identity", {}), dict):
            raise SurveyError("provider identity must be object")
    gaps = inventory.get("coverage_gaps", [])
    if not isinstance(gaps, list) or any(not isinstance(g, str) or not g.strip() for g in gaps):
        raise SurveyError("coverage gaps must be nonempty strings")
    return sorted(rows, key=lambda row: row["id"])


def fingerprint(inventory):
    rows = validate_inventory(inventory)
    return digest({"dependencies": rows, "target": inventory.get("target", {}),
                   "coverage_gaps": sorted(inventory.get("coverage_gaps", []))})


def observation(status, reason, candidate=None, evidence=None):
    if status not in STATUSES or not isinstance(reason, str) or not reason:
        raise SurveyError("invalid provider disposition")
    result = {"status": status, "reason": reason}
    if status == "update available":
        if not isinstance(candidate, dict) or any(
            not isinstance(candidate.get(k), str) or not candidate[k]
            for k in ("version", "artifact_id", "published_at", "channel", "source")
        ):
            raise SurveyError("update lacks exact candidate metadata")
        timestamp(candidate["published_at"])
        result["candidate"] = candidate
    if evidence is not None:
        result["evidence"] = evidence
    return result


def survey(inventory, providers, surveyed_at, previous=None):
    """Each occurrence has exactly one outcome, including missing/failed providers."""
    rows = validate_inventory(inventory)
    timestamp(surveyed_at)
    results = []
    batch_results = {}
    for provider in sorted({dep["provider"] for dep in rows if not dep.get("hold")}):
        adapter = providers.get(provider)
        lookup_many = getattr(adapter, "lookup_many", None)
        if lookup_many is None:
            continue
        batch = [dep for dep in rows if dep["provider"] == provider and not dep.get("hold")]
        try:
            found = lookup_many(batch, inventory.get("target", {}))
            if not isinstance(found, dict) or set(found) != {dep["id"] for dep in batch}:
                raise SurveyError("batch coverage mismatch")
            batch_results.update(found)
        except (KeyError, TypeError, ValueError, IndexError, AttributeError):
            batch_results.update({dep["id"]: observation("lookup failed", "invalid or unavailable batch metadata")
                                  for dep in batch})
    for dep in rows:
        adapter = providers.get(dep["provider"])
        if dep.get("hold"):
            result = observation("held", dep["hold"])
        elif adapter is None:
            result = observation("lookup failed", "provider not implemented")
        else:
            try:
                raw = (batch_results[dep["id"]] if dep["id"] in batch_results
                       else adapter(dep, inventory.get("target", {})))
                result = observation(raw["status"], raw["reason"], raw.get("candidate"),
                                     raw.get("evidence"))
            except (KeyError, TypeError, ValueError, IndexError, AttributeError):
                # Provider error text may contain credentials or untrusted response bodies.
                result = observation("lookup failed", "invalid or unavailable provider metadata")
        results.append({"dependency": dep, **result})
    counts = Counter(r["status"] for r in results)
    provider_counts = {}
    for row in results:
        provider_counts.setdefault(row["dependency"]["provider"], Counter())[row["status"]] += 1
    report = {
        "schema": SCHEMA, "source_sha": inventory["source_sha"],
        "roster_sha256": fingerprint(inventory), "surveyed_at": surveyed_at,
        "target": inventory.get("target", {}),
        "coverage_gaps": sorted(inventory.get("coverage_gaps", [])),
        "counts": {s: counts[s] for s in STATUSES},
        "providers": {p: {s: c[s] for s in STATUSES} for p, c in sorted(provider_counts.items())},
        "security_advisories": "not assessed",
        "rows": results,
    }
    if previous is not None:
        old = {r["dependency"]["id"]: r for r in previous["rows"]}
        new = {r["dependency"]["id"]: r for r in results}
        report["delta"] = {
            "added": sorted(new.keys() - old.keys()),
            "removed": sorted(old.keys() - new.keys()),
            "changed": sorted(k for k in new.keys() & old.keys() if new[k] != old[k]),
        }
    return report


def preflight(inventory, report, now, max_age_hours):
    """Check coverage/freshness only, not build authorization or update approval."""
    if not isinstance(max_age_hours, (int, float)) or not 0 < max_age_hours <= 24 * 365:
        raise SurveyError("freshness window out of bounds")
    rows = validate_inventory(inventory)
    reasons = []
    if report.get("schema") != SCHEMA:
        reasons.append("unsupported report schema")
    if report.get("roster_sha256") != fingerprint(inventory):
        reasons.append("roster or policy changed")
    expected = {row["id"]: row for row in rows}
    actual = {}
    for row in report.get("rows", []):
        dep = row["dependency"]
        if dep["id"] in actual:
            reasons.append("duplicate report occurrence")
        actual[dep["id"]] = dep
        if row["status"] not in STATUSES or row["status"] == "lookup failed":
            reasons.append("unresolved lookup: " + dep["id"])
    if expected != actual:
        reasons.append("report inventory mismatch")
    age = timestamp(now) - timestamp(report["surveyed_at"])
    if age < timedelta(0) or age > timedelta(hours=max_age_hours):
        reasons.append("survey stale or future dated")
    if inventory.get("coverage_gaps") or report.get("coverage_gaps"):
        reasons.append("declared inventory coverage gaps")
    return {"covered": not reasons, "reasons": sorted(set(reasons)),
            "approval_checked": False, "build_authorized": False}


def summary(report):
    lines = ["Dependency survey: " + report["source_sha"],
             "Surveyed: " + report["surveyed_at"],
             "Roster: " + report["roster_sha256"]]
    lines.extend(f"{status}: {report['counts'][status]}" for status in STATUSES)
    for row in report["rows"]:
        if row["status"] == "current":
            continue
        dep = row["dependency"]
        candidate = row.get("candidate", {}).get("version", "")
        lines.append(f"{dep['id']}: {dep['version']} -> {candidate or row['status']} ({row['reason']})")
    lines.extend("Coverage gap: " + gap for gap in report["coverage_gaps"])
    lines.append("Security advisories: not assessed. No updates applied.")
    return "\n".join(lines)


def verify_checkout(root, source_sha):
    """Confirm caller's exact checked-out commit and unchanged tracked files."""
    cmd = ["git", "-c", "core.fsmonitor=false", "-C", str(root)]
    observed = subprocess.run(cmd + ["rev-parse", "HEAD"], check=True,
                              capture_output=True, text=True).stdout.strip()
    if observed != source_sha:
        raise SurveyError("source SHA does not match checkout")
    if subprocess.run(cmd + ["diff", "--no-ext-diff", "--no-textconv", "--quiet", "HEAD", "--"],
                      capture_output=True).returncode != 0:
        raise SurveyError("tracked checkout changes or Git failure")


def main():
    from dependency_survey_inventory import packwiz_inventory, npm_inventory, first_party_inventory
    from dependency_survey_providers import live_providers
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    inv = sub.add_parser("inventory")
    inv.add_argument("--format", choices=("packwiz", "npm"), required=True)
    inv.add_argument("--root", type=Path, required=True)
    inv.add_argument("--source-sha", required=True)
    inv.add_argument("--additional", type=Path, help="explicit extra inventory JSON")
    inv.add_argument("--first-party-manifest", help="checkout-relative first-party runtime manifest")
    run = sub.add_parser("survey")
    run.add_argument("inventory", type=Path)
    run.add_argument("--previous", type=Path)
    gate = sub.add_parser("preflight")
    gate.add_argument("inventory", type=Path)
    gate.add_argument("report", type=Path)
    gate.add_argument("--max-age-hours", type=float, required=True)
    show = sub.add_parser("summary")
    show.add_argument("report", type=Path)
    args = parser.parse_args()
    read = lambda path: json.loads(path.read_text(encoding="utf-8"))
    now = datetime.now(timezone.utc).isoformat()
    if args.command == "inventory":
        verify_checkout(args.root, args.source_sha)
        loader = {"packwiz": packwiz_inventory, "npm": npm_inventory}[args.format]
        result = loader(args.root, args.source_sha)
        if args.first_party_manifest:
            if args.format != "packwiz":
                raise SurveyError("first-party runtime manifest applies to Packwiz")
            result["dependencies"].extend(first_party_inventory(args.root, args.first_party_manifest,
                                                                 args.source_sha))
            result["coverage_gaps"].remove("First-party assembly selections require explicit inventory reconciliation.")
        if args.additional:
            extra = read(args.additional)
            result["dependencies"].extend(extra["dependencies"])
            result["coverage_gaps"].extend(extra.get("coverage_gaps", []))
        validate_inventory(result)
    elif args.command == "survey":
        result = survey(read(args.inventory), live_providers(), now,
                        read(args.previous) if args.previous else None)
    elif args.command == "preflight":
        result = preflight(read(args.inventory), read(args.report), now, args.max_age_hours)
        print(json.dumps(result, sort_keys=True, indent=2))
        return 0 if result["covered"] else 2
    else:
        print(summary(read(args.report)))
        return 0
    print(json.dumps(result, sort_keys=True, indent=2))
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (SurveyError, OSError, KeyError, TypeError, ValueError, subprocess.SubprocessError):
        print("Dependency survey failed: invalid or unavailable input", file=sys.stderr)
        sys.exit(2)
