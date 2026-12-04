"""Offline core, inventory, and metadata adapter contract tests."""
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from dependency_survey import SurveyError, fingerprint, observation, preflight, survey
from dependency_survey_inventory import npm_inventory, packwiz_inventory, first_party_inventory
from dependency_survey_providers import curseforge, modrinth, modrinth_many, github_release, select_newer

SHA = "a" * 40
NOW = "2026-12-04T12:00:00Z"
OLD = "2026-11-01T00:00:00Z"
NEW = "2026-12-01T00:00:00Z"


def dep(id="a", provider="fake", version="1"):
    return {"id": id, "name": "example", "provider": provider, "version": version,
            "scope": "runtime", "identity": {}}


def inv(*deps):
    return {"schema": 1, "source_sha": SHA, "dependencies": list(deps),
            "coverage_gaps": [], "target": {"channels": ["release"]}}


def candidate(version="2", channel="release"):
    return {"version": version, "artifact_id": "v2", "published_at": NEW,
            "channel": channel, "source": "https://example.invalid/v2"}


class CoreTests(unittest.TestCase):
    def test_complete_and_deterministic(self):
        a = dep()
        b = dep("b", "missing", "2")
        c = {**dep("c"), "hold": "ABI freeze"}
        adapter = lambda d, t: observation("current", "verified")
        x = survey(inv(a, b, c), {"fake": adapter}, NOW)
        y = survey(inv(c, a, b), {"fake": adapter}, NOW)
        self.assertEqual(x, y)
        self.assertEqual(x["counts"], {"current": 1, "update available": 0, "held": 1, "lookup failed": 1})
        self.assertFalse(preflight(inv(a,b,c), x, NOW, 24)["covered"])

    def test_malformed_and_duplicate(self):
        with self.assertRaises(SurveyError):
            survey(inv(dep(), dep()), {}, NOW)
        report = survey(inv(dep()), {"fake": lambda d,t: {"status":"update available","reason":"oops"}}, NOW)
        self.assertEqual(report["rows"][0]["status"], "lookup failed")

    def test_freshness_and_roster(self):
        a = inv(dep())
        report = survey(a, {"fake": lambda d,t: observation("current", "verified")}, NOW)
        self.assertTrue(preflight(a, report, NOW, 24)["covered"])
        self.assertFalse(preflight(a, report, "2026-12-06T00:00:00Z", 24)["covered"])
        self.assertFalse(preflight(a, report, OLD, 24)["covered"])
        self.assertFalse(preflight(inv(dep(version="2")), report, NOW, 24)["covered"])
        self.assertFalse(preflight(a, {**report, "rows": []}, NOW, 24)["covered"])

    def test_delta_and_channels(self):
        self.assertEqual(select_newer(OLD, [candidate(channel="beta")], ["release"])["status"], "current")
        old = survey(inv(dep()), {}, NOW)
        new = survey(inv(dep(), dep("b")), {"fake": lambda d,t: observation("update available","review",candidate())}, NOW, old)
        self.assertEqual(new["delta"], {"added":["b"],"removed":[],"changed":["a"]})


class InventoryTests(unittest.TestCase):
    def test_packwiz_exact_index(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root/"mods").mkdir()
            data = b'name="Example"\nfilename="x.jar"\nside="both"\n[download]\nhash-format="sha1"\nhash="abc"\n[update.curseforge]\nproject-id=1\nfile-id=2\n'
            (root/"mods/x.pw.toml").write_bytes(data)
            (root/"mods/unindexed.pw.toml").write_bytes(data)
            index = ('hash-format="sha256"\n[[files]]\nfile="mods/x.pw.toml"\nhash="' + hashlib.sha256(data).hexdigest() + '"\n').encode()
            (root/"index.toml").write_bytes(index)
            (root/"pack.toml").write_text('[index]\nfile="index.toml"\nhash-format="sha256"\nhash="' + hashlib.sha256(index).hexdigest() + '"\n[versions]\nminecraft="1.21.1"\nneoforge="21.1.265"\n')
            result = packwiz_inventory(root, SHA)
            self.assertEqual([x["id"] for x in result["dependencies"]], ["mods/x.pw.toml"])
            self.assertEqual(result["dependencies"][0]["identity"]["file-id"], 2)
            (root/"mods/x.pw.toml").write_bytes(data+b"# drift")
            with self.assertRaises(SurveyError):
                packwiz_inventory(root, SHA)

    def test_npm_extension_multiple_versions(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            def pkg(version):
                return {"version":version,"integrity":"sha512-example","resolved":"https://registry.npmjs.org/a/-/a.tgz"}
            (root/"package-lock.json").write_text(json.dumps({"lockfileVersion":3,"packages":{
                "":{"dependencies":{"a":"^1"}}, "node_modules/a":pkg("1.0.0"),
                "node_modules/b/node_modules/a":pkg("2.0.0")}}))
            result = npm_inventory(root, SHA)
            self.assertEqual(len(result["dependencies"]), 2)
            self.assertEqual([x["direct"] for x in result["dependencies"]], [True, False])
            report = survey(result, {"npm":lambda d,t: observation("current","fixture")}, NOW)
            self.assertEqual(report["counts"]["current"], 2)
            self.assertFalse(preflight(result, report, NOW, 24)["covered"])


class ProviderTests(unittest.TestCase):
    def test_modrinth_exact_hash_and_target(self):
        pin = {**dep(provider="modrinth",version="old.jar"),"identity":{"mod-id":"P","version":"V1"},
               "hash":{"algorithm":"sha512","value":"oldhash"}}
        target = {"loader":"neoforge","minecraft":"1.21.1","channels":["release"]}
        current = {"id":"V1","project_id":"P","date_published":OLD,"files":[{"filename":"old.jar","hashes":{"sha512":"oldhash"}}]}
        newer = {"id":"V2","project_id":"P","date_published":NEW,"version_type":"release",
                 "version_number":"2","loaders":["neoforge"],"game_versions":["1.21.1"],
                 "files":[{"filename":"new.jar","hashes":{"sha512":"newhash"},"primary":True}]}
        request = lambda host,path,params=None: current if path.endswith("/V1") else [newer]
        self.assertEqual(modrinth(pin,target,request)["candidate"]["artifact_id"], "V2")
        newer["loaders"] = ["fabric"]
        self.assertEqual(modrinth(pin,target,request)["status"], "current")
        pin["hash"]["value"] = "mismatch"
        with self.assertRaises(SurveyError):
            modrinth(pin,target,request)

    def test_curseforge_pagination_and_credentials(self):
        pin = {**dep(provider="curseforge",version="old.jar"),"identity":{"project-id":1,"file-id":2},
               "hash":{"algorithm":"sha1","value":"oldhash"}}
        target = {"loader":"neoforge","minecraft":"1.21.1","channels":["release"]}
        current = {"modId":1,"id":2,"fileName":"old.jar","fileDate":OLD,"hashes":[{"algo":1,"value":"oldhash"}]}
        newer = {"modId":1,"id":3,"fileName":"new.jar","fileDate":NEW,"hashes":[{"algo":1,"value":"newhash"}],
                 "releaseType":1,"gameVersions":["1.21.1","NeoForge"],"isAvailable":True}
        def request(host,path,params=None,headers=None):
            if path.endswith("/2"):
                return {"data":current}
            idx=params["index"]
            return {"data":[current if idx==0 else newer],"pagination":{"index":idx,"resultCount":1,"totalCount":2}}
        self.assertEqual(curseforge(pin,target,request,api_key="fixture")["candidate"]["artifact_id"],"3")
        self.assertEqual(curseforge(pin,target,request,api_key="")["status"],"lookup failed")


class BatchAndFirstPartyTests(unittest.TestCase):
    def test_bulk_modrinth_missing_and_exact_pin(self):
        hash1, hash2 = "a"*128, "b"*128
        a = {**dep("a", "modrinth", "a.jar"), "identity":{"mod-id":"P","version":"V1"},
             "hash":{"algorithm":"sha512","value":hash1}}
        b = {**a,"id":"b","hash":{"algorithm":"sha512","value":hash2}}
        current = {"id":"V1","project_id":"P","date_published":OLD,
                   "files":[{"filename":"a.jar","hashes":{"sha512":hash1}}]}
        latest = {"id":"V2","project_id":"P","date_published":NEW,"version_type":"release",
                  "version_number":"2","loaders":["neoforge"],"game_versions":["1.21.1"],
                  "files":[{"filename":"new.jar","hashes":{"sha512":"c"*128}}]}
        calls = []
        def request(host,path,params=None,headers=None,body=None):
            calls.append(path)
            return {hash1: latest if path.endswith("/update") else current}
        target = {"loader":"neoforge","minecraft":"1.21.1","channels":["release"]}
        result = modrinth_many([a,b],target,request)
        self.assertEqual(result["a"]["status"],"update available")
        self.assertEqual(result["b"]["status"],"lookup failed")
        self.assertEqual(len(calls),2)

    def test_batch_core_coverage_and_holds(self):
        def adapter(d,t):
            raise AssertionError("individual lookup must not run")
        adapter.lookup_many = lambda deps,target: {d["id"]:observation("current","verified") for d in deps}
        held = {**dep("held"),"hold":"review"}
        result = survey(inv(dep(),held),{"fake":adapter},NOW)
        self.assertEqual(result["counts"]["current"],1)
        self.assertEqual(result["counts"]["held"],1)
        adapter.lookup_many = lambda deps,target: {}
        self.assertEqual(survey(inv(dep()),{"fake":adapter},NOW)["counts"]["lookup failed"],1)

    def test_first_party_and_github_release(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root/"runtime.json").write_text(json.dumps({"schema":1,"modules":[
                {"mod_id":"local","directory":"compat/local"},
                {"mod_id":"remote","directory":"compat/remote","release":{
                    "repository":"example/remote","tag":"v1.0","source_commit":SHA,
                    "filename":"remote-1.0.jar","sha256":"a"*64}}]}))
            rows = first_party_inventory(root,"runtime.json",SHA)
            self.assertEqual(rows[0]["provider"],"source")
            self.assertEqual(rows[1]["provider"],"github")
            current = {"tag_name":"v1.0","draft":False,"published_at":OLD,
                       "assets":[{"name":"remote-1.0.jar","digest":"sha256:"+"a"*64}]}
            newer = {"tag_name":"v1.1","draft":False,"prerelease":False,"published_at":NEW,
                     "assets":[{"name":"remote-1.1.jar","digest":"sha256:"+"b"*64,"id":12}]}
            def request(host,path,params=None,headers=None):
                return current if "/tags/" in path else [newer]
            result = github_release(rows[1],{"channels":["release"]},request)
            self.assertEqual(result["candidate"]["artifact_id"],"12")
            self.assertEqual(result["candidate"]["target_compatibility"],"not verified")
            current["assets"][0]["digest"] = None
            with self.assertRaises(SurveyError):
                github_release(rows[1],{"channels":["release"]},request)


if __name__ == "__main__":
    unittest.main()
