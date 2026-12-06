#!/usr/bin/env python3
"""Run the actual shared CI compile-cache step on isolated Gradle workspaces."""
import json
import os
from pathlib import Path
import subprocess
import tempfile
import textwrap
import zipfile

ROOT = Path(__file__).resolve().parents[1]
source = (ROOT / ".github/workflows/standalone-module-ci.yml").read_text()
step = source.split("- name: Compile, run module checks, build local JAR", 1)[1].split("\n      - name:", 1)[0]
script = textwrap.dedent(step.split("run: |\n", 1)[1])

def build(root, home, label, value, resource, cache=True):
    work, temp = root / label, root / (label + "-temp")
    work.mkdir()
    temp.mkdir()
    (work / "settings.gradle").write_text("rootProject.name='fixture'\n")
    (work / "build.gradle").write_text("""plugins { id 'java' }
java.toolchain.languageVersion = JavaLanguageVersion.of(21)
def verify = tasks.register('fixtureVerification') {
    inputs.property('fixtureContract', 'fixed')
    outputs.file(layout.buildDirectory.file('fixture/check.txt'))
    outputs.cacheIf { true }
    doLast {
        def out = layout.buildDirectory.file('fixture/check.txt').get().asFile
        out.parentFile.mkdirs()
        out.text = 'checked'
    }
}
// No JUnit dependency in this isolated compiler/verification fixture.
// Actual consumer test discovery and execution remains mandatory.
tasks.named('test') { t ->
    if (t.hasProperty('failOnNoDiscoveredTests')) t.failOnNoDiscoveredTests = false
}
tasks.named('check') { dependsOn verify }
tasks.named('jar', Jar) {
    preserveFileTimestamps = false
    reproducibleFileOrder = true
}
""")
    for name, text in {
        "src/main/java/Fixture.java": f"public class Fixture {{ public static int value() {{ return {value}; }} }}\n",
        "src/test/java/FixtureUse.java": "public class FixtureUse { int value() { return Fixture.value(); } }\n",
        "src/main/resources/skill.json": json.dumps({"value": resource}),
    }.items():
        path = work / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
    env = dict(os.environ, GRADLE_USER_HOME=str(home), RUNNER_TEMP=str(temp),
               TYR_COMPILE_CACHE="true" if cache else "false")
    result = subprocess.run(["bash", "-c", script], cwd=work, env=env, text=True,
                            stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    print(label, result.stdout, end="")
    assert result.returncode == 0, f"{label}: Gradle failed"
    diagnostics = temp / "tyr-module-diagnostics"
    log = (diagnostics / "gradle.log").read_text()
    outcomes = json.loads((diagnostics / "task-outcomes.json").read_text())
    # A deliberately cacheable custom verification task still executes afresh.
    assert "> Task :fixtureVerification\n" in log or "> Task :fixtureVerification\r\n" in log, log[-3000:]
    assert (work / "build/fixture/check.txt").read_text() == "checked"
    jars = list((work / "build/libs").glob("*.jar"))
    assert len(jars) == 1
    with zipfile.ZipFile(jars[0]) as z:
        assert json.loads(z.read("skill.json")) == {"value": resource}
        code = z.read("Fixture.class")
    return outcomes["java_compile"], code

def main():
    with tempfile.TemporaryDirectory(prefix="tyr-compile-cache-") as tmp:
        root = Path(tmp)
        home = root / "gradle-home"
        cold, cold_code = build(root, home, "cold", 1, 10)
        warm, warm_code = build(root, home, "warm-identical", 1, 10)
        resource_only, resource_code = build(root, home, "warm-resource", 1, 20)
        changed, changed_code = build(root, home, "changed-java", 2, 20)
        fresh, fresh_code = build(root, home, "forced-fresh", 2, 20, cache=False)
        assert cold[":compileJava"] == "EXECUTED"
        assert warm[":compileJava"] == "FROM-CACHE", warm
        assert warm[":compileTestJava"] == "FROM-CACHE", warm
        assert resource_only[":compileJava"] == "FROM-CACHE", resource_only
        assert cold_code == warm_code == resource_code
        assert changed[":compileJava"] == "EXECUTED", changed
        assert changed_code != cold_code and changed_code == fresh_code
        assert fresh[":compileJava"] == "EXECUTED", fresh
        print("PASS: clean/warm resources, changed Java, fresh equivalent bytecode and uncached verification")

if __name__ == "__main__":
    main()
