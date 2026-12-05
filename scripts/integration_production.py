"""Trusted production risk/QA policy; candidate content never grants authority.

Schema 2 replaces legacy exact-file opt-ins. CI coverage and authenticated
grants remain independent gates in the existing native controller.
"""
import re

SCOPE = "production-v1"
KINDS = {"module", "pack", "standards"}
CONTROL_DIRS = {".github", ".git", ".codex", ".ssh", "credentials", "security", "auth"}
CONTROL_NAMES = {"AGENTS.md", "CODEOWNERS", "repository-settings.md", "MODULE-RELEASE.md",
                 "CONTINUOUS-INTEGRATION.md", "INTEGRATION-OPERATIONS.md",
                 "BRANCH-LIFECYCLE.md", "QA-DISPATCH-BRIDGE.md"}
CONTROL_TOOLS = ("integration_", "authorized_integration_", "module_release", "module_dispatch",
                 "repository_settings", "provision_", "report_integration", "ordinary_pr_evidence")
QA = {
    "module": "Retain exact module compilation, regression tests and native archive/dependency verification; record linked consumer runtime acceptance separately.",
    "content": "Validate changed data/config/recipes/tags against pinned providers; retain affected reload and gameplay acceptance in the existing QA ledger.",
    "native": "Verify exact provider ABI and absence/unsupported-provider controls; retain client/server compatibility acceptance.",
    "ui": "Run applicable client-source checks; retain visual, input and layout acceptance.",
    "persistence": "Run serialization/migration/reload regressions and retain save-compatibility acceptance.",
    "pack": "Run mandatory source/Packwiz/manifest/ownership checks; no assembly, game boot or package without separate authorization.",
    "docs-tests": "Run applicable documentation/test tooling; no new gameplay acceptance inferred from this source-only change.",
}

def enabled(cfg):
    return isinstance(cfg, dict) and cfg.get("schema") == 2

def validate(cfg):
    p = cfg.get("production_policy")
    if not isinstance(p, dict) or set(p) != {"schema", "kind", "excluded_paths"} or p["schema"] != 1 or p["kind"] not in KINDS:
        raise ValueError("invalid production policy")
    xs = p["excluded_paths"]
    if not isinstance(xs, list) or len(xs) > 50 or len(set(xs)) != len(xs) or not all(valid_path(x) for x in xs):
        raise ValueError("invalid narrow production exclusions")
    if any(x in ("src", "src/main", "src/main/java", "src/main/resources", "resources", "config", "scripts", "tests", "tools", "docs", "mods", "build.gradle", "build.gradle.kts") for x in xs):
        raise ValueError("broad production exclusion forbidden")
    return p

def valid_path(path):
    return (isinstance(path, str) and 0 < len(path) <= 500 and not path.startswith("/")
            and all(ord(c)>=32 and ord(c)!=127 for c in path)
            and not any(c in path for c in "\\\x00\r\n:*?[]")
            and all(x not in ("", ".", "..") for x in path.split("/")))

def classify(path, policy):
    if not valid_path(path):
        raise ValueError("unsafe production path")
    parts = path.split("/")
    name = parts[-1]
    low = name.lower()
    if (any(x in CONTROL_DIRS for x in parts) or parts[0] in {"standards","roles","workflows","governance"} or name in CONTROL_NAMES
            or low.startswith(".env") or low.endswith((".pem", ".key", ".p12", ".pfx", ".jks"))
            or any(x in low for x in ("credential", "authentication"))
            or low in {"credentials", "credentials.json", "secrets.json", "secrets.yml", "fetch_compile_classpath.py", "fetch_tyr_library.py"}
            or (any(x in ("scripts", "tools") for x in parts[:-1]) and low.startswith(CONTROL_TOOLS))
            or any(path == x or path.startswith(x + "/") for x in policy["excluded_paths"])):
        return "sensitive"
    if low.endswith((".jar", ".class", ".zip", ".exe", ".dll")):
        return "distribution"
    return "ordinary"

def validate_paths(row, cfg):
    p = validate(cfg)
    paths = row.get("paths")
    if row.get("paths_incomplete") or not isinstance(paths, list) or not paths or len(set(paths)) != len(paths):
        raise ValueError("incomplete production path evidence")
    if any(classify(path, p) != "ordinary" for path in paths):
        raise ValueError("sensitive production change requires integrator")

def validate_modes(api, row):
    """Verify both rename/deletion sides from immutable Git trees, not prose."""
    cache = getattr(api, "_production_trees", None)
    if cache is None:
        cache = {}
        api._production_trees = cache
    for revision in (row["head"], row["candidate"]["base"], row["candidate"]["sha"]):
        if revision not in cache:
            commit = api.get("/git/commits/" + revision)
            data = api.get("/git/trees/" + commit["tree"]["sha"] + "?recursive=1")
            if data.get("truncated") is not False or not isinstance(data.get("tree"), list):
                raise ValueError("incomplete production tree evidence")
            cache[revision] = {x["path"]: x for x in data["tree"]}
        entries = cache[revision]
        for path in row["paths"]:
            item = entries.get(path)
            if item is not None and (item.get("type") != "blob" or item.get("mode") not in ("100644", "100755")):
                raise ValueError("unsupported production file mode")

def obligations(row, cfg):
    p = validate(cfg)
    validate_paths(row, cfg)
    chosen = set()
    for path in row["paths"]:
        low = path.lower()
        if low.endswith((".java", ".kt", ".gradle", ".kts")):
            chosen.add("module")
        if any(x in low for x in ("config/", "resources/", "recipes/", "tags/")):
            chosen.add("content")
        if any(x in low for x in ("compat", "mixin", "provider")):
            chosen.add("native")
        if any(x in low for x in ("client", "screen", "texture", "hud", "render")):
            chosen.add("ui")
        if any(x in low for x in ("save", "persist", "serializ", "migration")):
            chosen.add("persistence")
    if p["kind"] == "pack":
        chosen.add("pack")
    if not chosen:
        chosen.add("docs-tests")
    handoff = row.get("handoff", {})
    # The whole handoff is authenticated by the existing grant scope digest.
    extra = handoff.get("qa", [])
    if not isinstance(extra, list) or len(extra) > 20 or not all(isinstance(x, str) and 0 < len(x) <= 500 for x in extra):
        raise ValueError("invalid additional QA obligations")
    return list(dict.fromkeys([QA[x] for x in sorted(chosen)] + extra))
