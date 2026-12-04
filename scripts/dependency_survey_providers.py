"""Bounded metadata-only provider adapters. No arbitrary URL or artifact fetches."""
import json
import os
import re
import time
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, build_opener, HTTPRedirectHandler

from dependency_survey import SurveyError, observation, timestamp

MAX_BYTES = 16 * 1024 * 1024
MAX_PAGES = 20


class NoRedirect(HTTPRedirectHandler):
    """Never forward provider credentials to redirected endpoints."""
    def redirect_request(self, *args, **kwargs):
        return None


def get_json(host, path, params=None, headers=None):
    if host not in ("api.modrinth.com", "api.curseforge.com"):
        raise SurveyError("unapproved provider endpoint")
    url = "https://" + host + path + ("?" + urlencode(params) if params else "")
    request = Request(url, headers={"User-Agent": "Tyr-Dependency-Survey/1",
                                   "Accept": "application/json", **(headers or {})})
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


def modrinth(dep, target, request=get_json):
    ident = dep["identity"]
    project = safe_id(ident["mod-id"])
    version = safe_id(ident["version"])
    host = "api.modrinth.com"
    current = request(host, "/v2/version/" + version)
    if current["id"] != version or current["project_id"] != project:
        raise SurveyError("Modrinth project/version mismatch")
    pinned = [f for f in current["files"] if f["filename"] == dep["version"]]
    if len(pinned) != 1:
        raise SurveyError("missing exact Modrinth file")
    matches_pin(dep, pinned[0]["filename"], pinned[0]["hashes"])
    versions = request(host, "/v2/project/" + project + "/version",
                       {"loaders": json.dumps([target["loader"]]),
                        "game_versions": json.dumps([target["minecraft"]])})
    if not isinstance(versions, list):
        raise SurveyError("invalid version collection")
    candidates = []
    for v in versions:
        if v["project_id"] != project:
            raise SurveyError("Modrinth project mismatch")
        if target["loader"] not in v["loaders"] or target["minecraft"] not in v["game_versions"]:
            continue
        if v["id"] == version or v["version_type"] not in target["channels"]:
            continue
        files = v["files"]
        primary = [f for f in files if f.get("primary")]
        if len(files) == 1:
            primary = files
        if len(primary) != 1:
            # Cannot silently treat ambiguous later release as current.
            if timestamp(v["date_published"]) > timestamp(current["date_published"]):
                raise SurveyError("ambiguous candidate artifact")
            continue
        f = primary[0]
        candidate_id = safe_id(v["id"])
        if not f["hashes"].get("sha512") or not f["filename"]:
            raise SurveyError("candidate lacks exact artifact hash")
        candidates.append({"version": v["version_number"], "artifact_id": candidate_id,
                           "filename": f["filename"], "hashes": f["hashes"],
                           "published_at": v["date_published"], "channel": v["version_type"],
                           "source": "https://modrinth.com/mod/" + project + "/version/" + candidate_id,
                           "dependencies": v.get("dependencies", []),
                           "changelog_available": bool(v.get("changelog"))})
    return select_newer(current["date_published"], candidates, target["channels"])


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


def live_providers():
    return {"modrinth": modrinth, "curseforge": curseforge}
