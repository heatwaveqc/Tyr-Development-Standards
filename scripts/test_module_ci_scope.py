"""Exercise the actual trusted inline classifier, without candidate code or network."""
import os
from pathlib import Path
import subprocess
import tempfile
import textwrap
import unittest
from unittest.mock import Mock

SOURCE = Path(__file__).resolve().parents[1] / ".github/workflows/standalone-module-ci.yml"
scope = SOURCE.read_text().split("      - name: Classify exact candidate and verify full baseline\n", 1)[1]
code = textwrap.dedent(scope.split("          python3 - <<'PY'\n", 1)[1].split("\n          PY\n", 1)[0])
ns = {"__name__": "classifier_test"}
exec(compile(code, str(SOURCE), "exec"), ns)

class ClassifierTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.old = os.getcwd()
        os.chdir(self.temp.name)
        self.addCleanup(os.chdir, self.old)
        self.git("init", "-q")
        self.git("config", "user.name", "Fixture")
        self.git("config", "user.email", "fixture@example.invalid")
        Path("docs").mkdir()
        for name in ("AGENTS.md", "docs/INTEGRATION-OPERATIONS.md", "THIRD_PARTY_NOTICES.md", "build.gradle"):
            Path(name).write_text("before\n")
        self.git("add", ".")
        self.git("commit", "-qm", "base")
        self.base = self.git("rev-parse", "HEAD").strip()
        self.allowed = {"AGENTS.md", "docs/INTEGRATION-OPERATIONS.md", "THIRD_PARTY_NOTICES.md", "build.gradle"}

    def git(self, *args):
        return subprocess.check_output(["git", *args], text=True)

    def commit(self):
        self.git("add", "-A")
        self.git("commit", "-qm", "candidate")
        return self.git("rev-parse", "HEAD").strip()

    def classify(self):
        return ns["eligible_paths"](self.base, self.commit(), self.allowed)

    def test_governance(self):
        Path("AGENTS.md").write_text("after\n")
        self.assertEqual(self.classify(), ["AGENTS.md"])

    def test_documentation(self):
        Path("docs/INTEGRATION-OPERATIONS.md").write_text("after\n")
        self.assertEqual(self.classify(), ["docs/INTEGRATION-OPERATIONS.md"])

    def test_packaged_markdown(self):
        Path("THIRD_PARTY_NOTICES.md").write_text("after\n")
        self.assertIsNone(self.classify())

    def test_mixed(self):
        Path("AGENTS.md").write_text("after\n")
        Path("build.gradle").write_text("after\n")
        self.assertIsNone(self.classify())

    def test_rename(self):
        Path("AGENTS.md").rename("docs/renamed.md")
        self.allowed.add("docs/renamed.md")
        self.assertIsNone(self.classify())

    def test_mode(self):
        Path("AGENTS.md").chmod(0o755)
        self.assertIsNone(self.classify())

    def test_new_file(self):
        Path("docs/new.md").write_text("new\n")
        self.allowed.add("docs/new.md")
        self.assertIsNone(self.classify())

    def test_symlink(self):
        Path("AGENTS.md").unlink()
        Path("AGENTS.md").symlink_to("build.gradle")
        self.assertIsNone(self.classify())

    def test_unapproved_markdown(self):
        self.allowed.remove("AGENTS.md")
        Path("AGENTS.md").write_text("after\n")
        self.assertIsNone(self.classify())

    def test_full_baseline(self):
        pin = "a" * 40
        run = dict(id=123, run_attempt=1, head_sha=self.base, head_branch="main",
                   event="push", status="completed", conclusion="success",
                   path=".github/workflows/module-ci.yml", referenced_workflows=[
                       dict(path="heatwaveqc/Tyr-Development-Standards/.github/workflows/standalone-module-ci.yml@" + pin, sha=pin)])
        artifact = dict(id=9, name="module-ci-evidence-123-1", expired=False, size_in_bytes=100)
        read = Mock(side_effect=[dict(total_count=1,workflow_runs=[run]), dict(artifacts=[artifact])])
        self.assertEqual(ns["full_baseline"]("owner/repo", self.base, pin, read), dict(run=123, attempt=1, artifact=9))
        for changed in (dict(run, head_sha="b"*40), dict(run, event="pull_request"),
                        dict(run, referenced_workflows=[]), dict(run, conclusion="failure")):
            self.assertIsNone(ns["full_baseline"]("owner/repo", self.base, pin, Mock(return_value=dict(total_count=1,workflow_runs=[changed]))))
        for login, uid in (("heatwaveqc", 22598785), ("github-actions[bot]", 41898282)):
            dispatch = dict(run, event="workflow_dispatch", actor=dict(login=login,id=uid),
                            triggering_actor=dict(id=uid))
            self.assertEqual(ns["full_baseline"]("owner/repo", self.base, pin,
                Mock(side_effect=[dict(total_count=1,workflow_runs=[dispatch]),dict(artifacts=[artifact])])),
                dict(run=123,attempt=1,artifact=9))
            for bad in (dict(dispatch, actor=dict(login="other",id=1)),
                        dict(dispatch, triggering_actor=dict(id=1))):
                self.assertIsNone(ns["full_baseline"]("owner/repo", self.base, pin,
                    Mock(return_value=dict(total_count=1,workflow_runs=[bad]))))
        self.assertIsNone(ns["full_baseline"]("owner/repo", self.base, pin,
            Mock(return_value=dict(total_count=101,workflow_runs=[run]))))
        newer = dict(run, id=124, conclusion="failure")
        self.assertIsNone(ns["full_baseline"]("owner/repo", self.base, pin, Mock(return_value=dict(total_count=2,workflow_runs=[run, newer]))))
        for bad in ([], [dict(artifact, expired=True)], [dict(artifact, name="module-ci-markdown-123-1")]):
            self.assertIsNone(ns["full_baseline"]("owner/repo", self.base, pin,
                Mock(side_effect=[dict(total_count=1,workflow_runs=[run]), dict(artifacts=bad)])))

if __name__ == "__main__":
    unittest.main()
