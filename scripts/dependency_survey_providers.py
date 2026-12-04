"""Bounded metadata-only provider adapters. No arbitrary URL or artifact fetches."""
import json
import os
import re
import time
from urllib.error import HTTPError, URLError
from urllib.parse import quote, urlencode
from urllib.request import Request, build_opener, HTTPRedirectHandler

from dependency_survey import SurveyError, observation, timestamp

MAX_BYTES = 16 * 1024 * 1024
MAX_PAGES = 20


class NoRedirect(HTTPRedirectHandler):
    """Never forward provider credentials to redirected endpoints."""
    def redirect_request(self, *args, **kwargs):
        return None


def get_json(host, path, params=None, headers=None, body=None):
    if host not in ("api.modrinth.com", "api.curseforge.com", "api.github.com"):
        raise SurveyError("unapproved provider endpoint")
    url = "https://" + host + path + ("?" + urlencode(params) if params else "")
    if body is not None and (host != "api.modrinth.com" or path not in
                             ("/v2/version_files", "/v2/version_files/update")):
        raise SurveyError("unapproved metadata POST")
    request = Request(url, data=json.dumps(body).encode() if body is not None else None,
                      headers={"User-Agent": "Tyr-Dependency-Survey/1",
                               "Accept": "application/json",
                               **({"Content-Type": "application/json"} if body is not None else {}),
                               **(headers or {})})
    opener = build_opener(NoRedirect())
    for attempt in range(3):
        try:
            with opener.open(request, timeout=15) as response:
                raw = response.read(MAX_BYTES + 1)
                if len(raw) > MAX_BYTES:
                    raise SurveyError("provider response exceeds limit")
                return json.loads(raw)
        except HTTPError as exc:
            if exc.code not in (429, 500, 502, 503, 504) or attempt == 2:
                raise SurveyError("provider HTTP failure") from None
        except (URLError, TimeoutError, OSError):
            if attempt == 2:
                raise SurveyError("provider transport failure") from None
        time.sleep(2 ** attempt)
    raise SurveyError("provider unavailable")


def safe_id(value, numeric=False):
    if not isinstance(value, (str, int)) or isinstance(value, bool):
        raise SurveyError("invalid provider identity")
    value = str(value)
    if not re.fullmatch(r"[0-9]+" if numeric else r"[A-Za-z0-9]+", value):
        raise SurveyError("invalid provider identity")
    return value


def matches_pin(dep, filename, hashes):
    pin = dep["hash"]
    if filename != dep["version"] or not pin["value"] or hashes.get(pin["algorithm"]) != pin["value"]:
        raise SurveyError("provider file identity/hash does not match pin")


def select_newer(current_date, candidates, channels):
    """Publication ordering, never lexical version comparisons.

    Candidate means a later publication for the same target, not proven upgrade/ABI.
    """
    current = timestamp(current_date)
    valid = [c for c in candidates if c["channel"] in channels
             and timestamp(c["published_at"]) > current]
    if not valid:
        return observation("current", "no later release in checked target/channel metadata",
                           evidence={"comparison": "publication time"})
    best = max(valid, key=lambda c: (timestamp(c["published_at"]), c["artifact_id"]))
    return observation("update available", "later target release; version and ABI review required",
                       best, {"comparison": "publication time", "side_verified": False})


def modrinth_current(dep, current):
    ident = dep["identity"]
    project = safe_id(ident["mod-id"])
    version = safe_id(ident["version"])
    if current["id"] != version or current["project_id"] != project:
        raise SurveyError("Modrinth project/version mismatch")
    pinned = [f for f in current["files"] if f["filename"] == dep["version"]]
    if len(pinned) != 1:
        raise SurveyError("missing exact Modrinth file")
    matches_pin(dep, pinned[0]["filename"], pinned[0]["hashes"])


def modrinth_candidate(dep, target, current, v):
    project = safe_id(dep["identity"]["mod-id"])
    if v["project_id"] != project:
        raise SurveyError("Modrinth project mismatch")
    if target["loader"] not in v["loaders"] or target["minecraft"] not in v["game_versions"]:
        return None
    if v["id"] == current["id"] or v["version_type"] not in target["channels"]:
        return None
    if timestamp(v["date_published"]) <= timestamp(current["date_published"]):
        return None
    files = v["files"]
    primary = files if len(files) == 1 else [f for f in files if f.get("primary")]
    if len(primary) != 1:
        raise SurveyError("ambiguous candidate artifact")
    f = primary[0]
    candidate_id = safe_id(v["id"])
    if not f["hashes"].get("sha512") or not f["filename"]:
        raise SurveyError("candidate lacks exact artifact hash")
    return {"version": v["version_number"], "artifact_id": candidate_id,
            "filename": f["filename"], "hashes": f["hashes"],
            "published_at": v["date_published"], "channel": v["version_type"],
            "source": "https://modrinth.com/mod/" + project + "/version/" + candidate_id,
            "dependencies": v.get("dependencies", []),
            "changelog_available": bool(v.get("changelog"))}


def modrinth(dep, target, request=get_json):
    ident = dep["identity"]
    project = safe_id(ident["mod-id"])
    version = safe_id(ident["version"])
    host = "api.modrinth.com"
    current = request(host, "/v2/version/" + version)
    modrinth_current(dep, current)
    versions = request(host, "/v2/project/" + project + "/version",
                       {"loaders": json.dumps([target["loader"]]),
                        "game_versions": json.dumps([target["minecraft"]])})
    if not isinstance(versions, list):
        raise SurveyError("invalid version collection")
    candidates = [c for v in versions if (c := modrinth_candidate(dep, target, current, v)) is not None]
    return select_newer(current["date_published"], candidates, target["channels"])


def modrinth_many(deps, target, request=get_json):
    """Bulk hash metadata, with bounded batches and explicit per-occurrence failures."""
    results = {}
    groups = {}
    for dep in deps:
        pin = dep.get("hash", {})
        algo, value = pin.get("algorithm"), pin.get("value")
        length = {"sha1": 40, "sha512": 128}.get(algo)
        if not length or not isinstance(value, str) or not re.fullmatch("[0-9a-f]{" + str(length) + "}", value):
            results[dep["id"]] = observation("lookup failed", "invalid Modrinth pin hash")
            continue
        groups.setdefault(algo, {}).setdefault(value, []).append(dep)
    host = "api.modrinth.com"
    for algo, by_hash in sorted(groups.items()):
        hashes = sorted(by_hash)
        for offset in range(0, len(hashes), 50):
            chunk = hashes[offset:offset + 50]
            try:
                current_map = request(host, "/v2/version_files", body={"hashes": chunk, "algorithm": algo})
                latest_map = request(host, "/v2/version_files/update", body={
                    "hashes": chunk, "algorithm": algo, "loaders": [target["loader"]],
                    "game_versions": [target["minecraft"]], "version_types": target["channels"]})
                if not isinstance(current_map, dict) or not isinstance(latest_map, dict):
                    raise SurveyError("invalid bulk metadata")
                if set(current_map) - set(chunk) or set(latest_map) - set(chunk):
                    raise SurveyError("unexpected bulk hash identity")
            except (ValueError, TypeError, KeyError, IndexError, AttributeError):
                for h in chunk:
                    for dep in by_hash[h]:
                        results[dep["id"]] = observation("lookup failed", "Modrinth batch unavailable")
                continue
            for h in chunk:
                for dep in by_hash[h]:
                    try:
                        current = current_map[h]
                        modrinth_current(dep, current)
                        if h not in latest_map:
                            # A missing update key is ambiguous, not proof of current.
                            results[dep["id"]] = modrinth(dep, target, request)
                            continue
                        latest = latest_map[h]
                        if (target["loader"] not in latest["loaders"]
                                or target["minecraft"] not in latest["game_versions"]
                                or latest["version_type"] not in target["channels"]):
                            raise SurveyError("bulk result target mismatch")
                        candidate = modrinth_candidate(dep, target, current, latest)
                        results[dep["id"]] = select_newer(current["date_published"],
                                                          [candidate] if candidate else [], target["channels"])
                    except (ValueError, TypeError, KeyError, IndexError, AttributeError):
                        results[dep["id"]] = observation("lookup failed", "Modrinth hash or target not verified")
    return results


modrinth.lookup_many = modrinth_many

def cf_hashes(file):
    names = {1: "sha1", 2: "md5"}
    return {names[h["algo"]]: h["value"] for h in file["hashes"] if h["algo"] in names}


def curseforge(dep, target, request=get_json, api_key=None):
    key = api_key if api_key is not None else os.environ.get("CURSEFORGE_API_KEY")
    if not key:
        return observation("lookup failed", "CurseForge credential missing")
    ident = dep["identity"]
    project = safe_id(ident["project-id"], numeric=True)
    file_id = safe_id(ident["file-id"], numeric=True)
    host = "api.curseforge.com"
    base = "/v1/mods/" + project + "/files"
    headers = {"x-api-key": key}
    current = request(host, base + "/" + file_id, headers=headers)["data"]
    if str(current["modId"]) != project or str(current["id"]) != file_id:
        raise SurveyError("CurseForge project/file mismatch")
    matches_pin(dep, current["fileName"], cf_hashes(current))
    loader = {"forge": 1, "fabric": 4, "quilt": 5, "neoforge": 6}[target["loader"]]
    channels = {1: "release", 2: "beta", 3: "alpha"}
    candidates = []
    index = 0
    for _ in range(MAX_PAGES):
        page = request(host, base, {"gameVersion": target["minecraft"],
                                   "modLoaderType": loader, "index": index, "pageSize": 50},
                       headers=headers)
        data = page["data"]
        pagination = page["pagination"]
        if (not isinstance(data, list) or pagination["index"] != index
                or pagination["resultCount"] != len(data)
                or not isinstance(pagination["totalCount"], int)
                or pagination["totalCount"] < index + len(data)):
            raise SurveyError("invalid CurseForge pagination")
        for f in data:
            if str(f["modId"]) != project:
                raise SurveyError("CurseForge project mismatch")
            if str(f["id"]) == file_id:
                continue
            channel = channels.get(f["releaseType"])
            if channel not in target["channels"]:
                continue
            if target["minecraft"] not in f["gameVersions"]:
                continue
            # Loader filter is provider-side; corroborate its per-file metadata.
            if target["loader"].casefold() not in {v.casefold() for v in f["gameVersions"]}:
                if timestamp(f["fileDate"]) > timestamp(current["fileDate"]):
                    raise SurveyError("candidate loader not corroborated")
                continue
            if not f.get("isAvailable", False):
                if timestamp(f["fileDate"]) > timestamp(current["fileDate"]):
                    raise SurveyError("later candidate unavailable")
                continue
            candidate_id = safe_id(f["id"], numeric=True)
            hashes = cf_hashes(f)
            if not hashes.get("sha1"):
                raise SurveyError("candidate lacks SHA1 metadata")
            candidates.append({"version": f["fileName"], "artifact_id": candidate_id,
                               "filename": f["fileName"], "hashes": hashes,
                               "published_at": f["fileDate"], "channel": channel,
                               "source": "https://api.curseforge.com" + base + "/" + candidate_id,
                               "dependencies": f.get("dependencies", [])})
        index += len(data)
        if index >= pagination["totalCount"]:
            break
        if not data:
            raise SurveyError("incomplete CurseForge pagination")
    else:
        raise SurveyError("CurseForge pagination bound reached")
    return select_newer(current["fileDate"], candidates, target["channels"])


def github_release(dep, target, request=get_json):
    """Inspect release asset metadata only; require exact pinned digest and naming convention."""
    ident = dep["identity"]
    repo, tag = ident["repository"], ident["tag"]
    if not isinstance(repo, str) or not re.fullmatch(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+", repo) or any(
        part in (".", "..") for part in repo.split("/")
    ):
        raise SurveyError("invalid GitHub repository identity")
    if not isinstance(tag, str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.+-]*", tag):
        raise SurveyError("unsupported GitHub tag")
    host = "api.github.com"
    base = "/repos/" + repo + "/releases"
    headers = {"X-GitHub-Api-Version": "2022-11-28"}
    token = os.environ.get("DEPENDENCY_SURVEY_GITHUB_TOKEN")
    if token:
        headers["Authorization"] = "Bearer " + token
    current = request(host, base + "/tags/" + quote(tag, safe=""), headers=headers)
    if current["tag_name"] != tag or current["draft"]:
        raise SurveyError("GitHub pinned release mismatch")
    filename = ident["filename"]
    assets = [a for a in current["assets"] if a["name"] == filename]
    pin = dep["hash"]
    if len(assets) != 1 or not pin["value"] or assets[0].get("digest") != pin["algorithm"] + ":" + pin["value"]:
        raise SurveyError("GitHub release asset digest unavailable or mismatched")
    current_version = tag.removeprefix("v")
    if filename.count(current_version) != 1:
        raise SurveyError("release asset naming convention not established")
    prefix, suffix = filename.split(current_version)
    candidates = []
    for page in range(1, MAX_PAGES + 1):
        releases = request(host, base, {"page": page, "per_page": 100}, headers=headers)
        if not isinstance(releases, list):
            raise SurveyError("invalid GitHub release collection")
        for rel in releases:
            if rel["draft"] or rel["tag_name"] == tag or not rel.get("published_at"):
                continue
            channel = "beta" if rel["prerelease"] else "release"
            if channel not in target["channels"] or timestamp(rel["published_at"]) <= timestamp(current["published_at"]):
                continue
            new_tag = rel["tag_name"]
            if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.+-]*", new_tag):
                raise SurveyError("unsupported candidate tag")
            wanted = prefix + new_tag.removeprefix("v") + suffix
            files = [a for a in rel["assets"] if a["name"] == wanted]
            if len(files) != 1 or not re.fullmatch(r"sha256:[0-9a-f]{64}", files[0].get("digest") or ""):
                raise SurveyError("candidate release asset identity or digest unresolved")
            asset = files[0]
            candidates.append({"version": new_tag, "artifact_id": safe_id(asset["id"], numeric=True),
                               "filename": wanted, "hashes": {"sha256": asset["digest"].split(":")[1]},
                               "published_at": rel["published_at"], "channel": channel,
                               "source": "https://github.com/" + repo + "/releases/tag/" + quote(new_tag, safe=""),
                               "target_compatibility": "not verified"})
        if len(releases) < 100:
            break
    else:
        raise SurveyError("GitHub pagination bound reached")
    result = select_newer(current["published_at"], candidates, target["channels"])
    if result["status"] == "update available":
        result["reason"] = "later published artifact; target, version and ABI review required"
    return result


def live_providers():
    return {"modrinth": modrinth, "curseforge": curseforge, "github": github_release}
