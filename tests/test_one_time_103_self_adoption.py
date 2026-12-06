"""One-time validation of legacy Standards pilot config; remove before merge."""
import pathlib
import subprocess
import tempfile
import unittest

class LegacyPilotAdoption(unittest.TestCase):
    def test_actual_pinned_legacy_configuration(self):
        root = pathlib.Path(__file__).resolve().parents[1]
        pin = "a00a43feebb70cbabb9a544fbe4663f147b72efe"
        with tempfile.TemporaryDirectory() as d:
            target = pathlib.Path(d) / "tooling"
            subprocess.run(["git", "worktree", "add", "--detach", str(target), pin],
                           cwd=root, check=True, timeout=60)
            try:
                script = """
import json, pathlib, subprocess, sys
root = pathlib.Path(sys.argv[1])
tooling = pathlib.Path(sys.argv[2])
pin = sys.argv[3]
sys.path.insert(0, str(tooling / "scripts"))
import integration_native_clean as clean
import integration_policy
raw = json.loads((root / ".github/native-clean.json").read_text())
policy = integration_policy.load(root / ".github/integration-policy.json")
clean.config_from_mirror(raw, policy, (root / "docs/repository-settings.md").read_text())
assert raw["tooling_sha"] == pin
assert (root / ".github/workflows/native-clean.yml").read_text().count(pin) == 2
blob = subprocess.check_output(["git", "-C", str(root), "rev-parse",
                                "HEAD:.github/workflows/standards-gate.yml"], text=True).strip()
assert raw["candidate_workflow_blob"] == blob
actual = json.loads((root / ".github/integration-policy.json").read_text())
assert actual["ordinary_policy"]["main"]["workflows"]["standards-gate.yml"]["blob"] == blob
print("PASS: exact pinned legacy Standards config and ordinary workflow projection")
"""
                subprocess.run(["python3", "-B", "-c", script, str(root), str(target), pin],
                               cwd=root, check=True, timeout=60)
            finally:
                subprocess.run(["git", "worktree", "remove", str(target)], cwd=root, check=True)
