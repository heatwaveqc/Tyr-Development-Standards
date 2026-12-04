"""Read-only lockfile inventory adapters; occurrence IDs preserve scope and versions."""
import hashlib
import json
from pathlib import PurePosixPath
import tomllib

from dependency_survey import SCHEMA, SurveyError, validate_inventory


def inside(root, name):
    if not isinstance(name, str) or "\\" in name:
        raise SurveyError("unsafe inventory path")
    path = PurePosixPath(name)
    if path.is_absolute() or ".." in path.parts or not path.parts:
        raise SurveyError("unsafe inventory path")
    result = root.joinpath(*path.parts)
    if not result.resolve().is_relative_to(root.resolve()):
        raise SurveyError("inventory path escapes checkout")
    return result


def verified_bytes(path, algorithm, expected):
    if algorithm not in ("sha256", "sha512", "sha1"):
        raise SurveyError("unsupported lock hash")
    raw = path.read_bytes()
    if hashlib.new(algorithm, raw).hexdigest() != expected:
        raise SurveyError("lock hash mismatch")
    return raw


def packwiz_inventory(root, source_sha):
    """Read indexed metafiles, not desired manifest or filesystem glob."""
    pack = tomllib.loads((root / "pack.toml").read_text())
    lock = pack["index"]
    index = tomllib.loads(verified_bytes(inside(root, lock["file"]),
                                         lock["hash-format"], lock["hash"]).decode())
    versions = pack["versions"]
    loaders = [key for key in ("neoforge", "forge", "fabric", "quilt") if key in versions]
    if len(loaders) != 1 or not versions.get("minecraft"):
        raise SurveyError("unsupported or ambiguous pack target")
    deps = []
    for entry in index["files"]:
        path = entry["file"]
        if not path.endswith(".pw.toml"):
            continue
        raw = verified_bytes(inside(root, path), index["hash-format"], entry["hash"])
        pin = tomllib.loads(raw.decode())
        update = pin.get("update", {})
        providers = [p for p in ("modrinth", "curseforge") if p in update]
        provider = providers[0] if len(providers) == 1 and path.startswith("mods/") else "custom"
        ident = dict(update.get(provider, {}))
        download = pin.get("download", {})
        dep = {
            "id": path, "name": pin["name"], "provider": provider,
            # Packwiz pins file identity; a filename is not an inferred semantic version.
            "version": pin["filename"], "scope": pin.get("side", "unknown"),
            "identity": ident, "hash": {"algorithm": download.get("hash-format"),
                                       "value": download.get("hash")},
            "pin_sha256": hashlib.sha256(raw).hexdigest(),
        }
        if pin.get("pin") is True:
            dep["hold"] = "Packwiz explicit pin"
        deps.append(dep)
    result = {"schema": SCHEMA, "source_sha": source_sha, "dependencies": deps,
              "target": {"minecraft": versions["minecraft"], "loader": loaders[0],
                         "loader_version": versions[loaders[0]], "channels": ["release"]},
              "coverage_gaps": ["First-party assembly selections require explicit inventory reconciliation.",
                                "Embedded and non-Packwiz dependencies require explicit inventory reconciliation."]}
    validate_inventory(result)
    return result


def npm_inventory(root, source_sha):
    """package-lock v2/v3 occurrence inventory; no npm install or script execution."""
    lock = json.loads((root / "package-lock.json").read_text())
    if lock.get("lockfileVersion") not in (2, 3) or not isinstance(lock.get("packages"), dict):
        raise SurveyError("npm lockfile v2/v3 packages required")
    packages = lock["packages"]
    project = packages.get("", {})
    direct = set()
    for key in ("dependencies", "devDependencies", "optionalDependencies", "peerDependencies"):
        direct.update(project.get(key, {}))
    rows = []
    for path, pkg in sorted(packages.items()):
        if not path:
            continue
        name = pkg.get("name") or path.split("node_modules/")[-1]
        version = pkg.get("version") or "unresolved"
        provider = "npm" if "node_modules/" in path and not pkg.get("link") and pkg.get("integrity") and pkg.get("resolved", "").startswith("https://registry.npmjs.org/") else "custom"
        rows.append({"id": path, "name": name, "provider": provider, "version": version,
                     "scope": "development" if pkg.get("dev") else "runtime",
                     "direct": path == "node_modules/" + name and name in direct,
                     "identity": {"package": name}, "integrity": pkg.get("integrity"),
                     "lock_entry_sha256": hashlib.sha256(json.dumps(pkg, sort_keys=True).encode()).hexdigest()})
    result = {"schema": SCHEMA, "source_sha": source_sha, "dependencies": rows,
              "target": {"ecosystem": "npm", "channels": ["release"]},
              "coverage_gaps": ["Non-npm tooling, embedded and vendored dependencies not covered by package-lock."]}
    validate_inventory(result)
    return result


def first_party_inventory(root, manifest, source_sha):
    """Enumerate explicitly selected source-built modules and immutable releases."""
    raw = inside(root, manifest).read_bytes()
    spec = json.loads(raw)
    if spec.get("schema") != 1 or not isinstance(spec.get("modules"), list):
        raise SurveyError("unsupported first-party runtime manifest")
    rows = []
    for module in spec["modules"]:
        mod_id = module["mod_id"]
        directory = module["directory"]
        inside(root, directory)
        release = module.get("release")
        row = {"id": "first-party:" + mod_id, "name": mod_id, "scope": "runtime",
               "manifest_sha256": hashlib.sha256(raw).hexdigest(), "directory": directory}
        if release is None:
            row.update(provider="source", version=source_sha, identity={"directory": directory},
                       hold="Selected local source build; no published dependency pin")
        else:
            row.update(provider="github", version=release["tag"],
                       identity={"repository": release["repository"], "tag": release["tag"],
                                 "filename": release["filename"], "source_commit": release["source_commit"]},
                       hash={"algorithm": "sha256", "value": release["sha256"]})
        rows.append(row)
    return rows
