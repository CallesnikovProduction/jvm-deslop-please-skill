"""Exercise real analyzers, audit isolation, caching and a behavior-preserving refactor."""

import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from xml.etree import ElementTree


TESTS = Path(__file__).resolve().parent
CLI = TESTS.parent / "scripts" / "jvm_deslop.py"
BOUNDARY = "example.domain=example.infrastructure"
PUBLIC_JAVA_CLASSES = (
    "example.domain.Invoice",
    "example.infrastructure.Pricing",
    "example.infrastructure.PrintReceipt",
    "example.infrastructure.EmailReceipt",
)


def require(condition, description):
    if not condition:
        raise RuntimeError(description)


def run(args, cwd, allow_failure=False, env=None):
    result = subprocess.run([str(arg) for arg in args], cwd=cwd, env=env, timeout=600,
                            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                            encoding="utf-8", errors="replace")
    if result.returncode and not allow_failure:
        raise RuntimeError(f"Command exited {result.returncode}: {result.stdout[-5000:]}")
    return result


def invoke(mode, project, report, cache, *args, allow_failure=False, env=None):
    command = [sys.executable, "-B", CLI, mode, project, "--cache", cache,
               "--output", report, "--timeout", 240, *args]
    result = run(command, report.parent, allow_failure=allow_failure, env=env)
    require(report.is_file(), f"{mode} produced no report: {result.stdout[-3000:]}")
    return json.loads(report.read_text(encoding="utf-8"))


def snapshot(project):
    return {
        path.relative_to(project).as_posix(): hashlib.sha256(path.read_bytes()).hexdigest()
        for path in project.rglob("*") if path.is_file()
    }


def test_count(path):
    suite = ElementTree.parse(path).getroot()
    require(all(suite.get(name, "0") == "0" for name in ("failures", "errors", "skipped")),
            f"Fixture tests did not all pass in {path.name}")
    return int(suite.attrib["tests"])


def evidence(report, category, source):
    return [
        item for item in report["findings"] if item["category"] == category and
        any(proof["source"] == source for proof in item["evidence"])
    ]


def tool(report, engine):
    return next(row for row in report["tools"] if row["engine"] == engine)


def jdk_command(name):
    if home := os.environ.get("JAVA_HOME"):
        candidate = Path(home) / "bin" / (name + ".exe" if os.name == "nt" else name)
        if candidate.is_file():
            return candidate
    return shutil.which(name)


def gradle_command():
    if cmd := shutil.which("gradle"):
        return cmd
    home = Path(os.environ.get("GRADLE_USER_HOME") or Path.home() / ".gradle")
    name = "gradle.bat" if os.name == "nt" else "gradle"
    for base in (home, Path.home() / ".gradle"):
        matches = sorted(base.glob(f"wrapper/dists/gradle-9.4.1-bin/*/gradle-9.4.1/bin/{name}"))
        if matches:
            return matches[0]
    return None


def verify_fixtures(work, cache, maven, gradle, javap, git):
    java = work / "java-maven"
    kotlin = work / "kotlin-gradle"
    shutil.copytree(TESTS / "fixtures" / java.name, java)
    shutil.copytree(TESTS / "fixtures" / kotlin.name, kotlin)
    run([maven, "-B", "test"], java)
    run([gradle, "--no-daemon", "--console=plain", "test"], kotlin)
    junit_java = Path("target/surefire-reports/TEST-example.InvoiceTest.xml")
    junit_kotlin = Path("build/test-results/test/TEST-example.OrderTest.xml")
    require(test_count(java / junit_java) == 17, "Expected 17 Java observations")
    require(test_count(kotlin / junit_kotlin) == 2, "Expected 2 Kotlin tests")

    audit_args = ("--deny", BOUNDARY, "--cpd-tokens", "40")
    java_before, kotlin_before = snapshot(java), snapshot(kotlin)
    baseline_file = work / "java-baseline.json"
    baseline = invoke("analyze", java, baseline_file, cache, *audit_args)
    kotlin_result = invoke("analyze", kotlin, work / "kotlin-baseline.json", cache, *audit_args)
    require(snapshot(java) == java_before and snapshot(kotlin) == kotlin_before,
            "AUDIT changed files inside the fixture project")

    cycles = evidence(baseline, "MODULE_CYCLE", "archunit")
    require(len(cycles) == 1, "Expected a single Java package-cycle finding")
    require(cycles == evidence(baseline, "MODULE_CYCLE", "jqassistant"),
            "ArchUnit and jQAssistant cycle evidence must reach the same finding")
    require(any(item["origin"] == "example.domain.Invoice" and
                item["target"] == "example.infrastructure.Pricing" and item["operation"] == "INVOKES"
                for item in baseline["graph"]["member_edges"]), "jQAssistant member evidence was not retained")
    require(evidence(baseline, "BOUNDARY_VIOLATION", "archunit"), "Expected Java boundary violation")
    require(evidence(baseline, "EXCESSIVE_COMPLEXITY", "pmd"), "Expected PMD complexity evidence")
    require(evidence(baseline, "DUPLICATION", "cpd"), "Expected Java CPD duplication")
    require(evidence(kotlin_result, "MODULE_CYCLE", "archunit"), "Expected Kotlin bytecode cycle")
    require(evidence(kotlin_result, "BOUNDARY_VIOLATION", "konsist"), "Expected Kotlin import evidence")
    require(evidence(kotlin_result, "EXCESSIVE_COMPLEXITY", "detekt"), "Expected Detekt complexity evidence")
    require(evidence(kotlin_result, "DUPLICATION", "cpd"), "Expected Kotlin CPD duplication")

    repeat = invoke("analyze", java, work / "java-repeat.json", cache, *audit_args, "--offline")
    require(repeat["findings"] == baseline["findings"], "Offline replay changed the findings")
    require(all(tool(repeat, name).get("analysis_cache_hit") for name in ("archunit", "pmd", "jqassistant")),
            "Expected repeated Java analysis to use cached results")
    fresh = invoke("analyze", java, work / "java-fresh.json", cache,
                   *audit_args, "--engine", "pmd", "--offline", "--fresh")
    require(tool(fresh, "pmd").get("dependency_cache_hit"), "Fresh offline analysis did not reuse PMD jars")
    require(evidence(fresh, "DUPLICATION", "cpd"), "Uncached offline PMD did not reproduce CPD evidence")
    focused = invoke("analyze", java, work / "java-domain.json", cache, *audit_args, "--offline",
                     "--scope", "src/main/java/example/domain")
    require(evidence(focused, "MODULE_CYCLE", "archunit") == cycles,
            "Scoped audit lost dependency context outside the selected package")
    require(not evidence(focused, "DUPLICATION", "cpd"), "Scoped audit reported an unrelated duplicate")
    require(snapshot(java) == java_before, "Offline AUDIT changed project files")

    public_cmd = [javap, "-public", "-s", "-classpath", java / "target/classes", *PUBLIC_JAVA_CLASSES]
    public_before = run(public_cmd, java).stdout
    run([git, "apply", TESTS / "refactor-java.patch"], java)
    run([maven, "-B", "clean", "test"], java)
    require(test_count(java / junit_java) == 17, "Expected same 17 Java observations after refactoring")
    require(run(public_cmd, java).stdout == public_before, "Java public JVM descriptors changed")
    verified = invoke("verify", java, work / "java-after.json", cache, *audit_args, "--offline",
                      "--baseline", baseline_file, "--junit", junit_java)
    require(not evidence(verified, "MODULE_CYCLE", "archunit"), "Package cycle persists after refactor")
    require(not evidence(verified, "BOUNDARY_VIOLATION", "archunit"), "Denied dependency persists after refactor")
    require(evidence(verified, "DUPLICATION", "cpd"), "Verification omitted the remaining duplicates")
    require(verified["tests"]["status"] == "passed" and verified["tests"]["tests"] == 17,
            "VERIFY did not ingest a complete passing test report")
    require(cycles[0]["id"] in verified["comparison"]["resolved"],
            "VERIFY did not mark the baseline cycle resolved")
    archunit = tool(baseline, "archunit")["version"]
    verify_guard(work, maven, git, archunit)
    verify_error_paths(work, cache, java, maven, baseline_file, audit_args)
    print("Java 17/17 before and after, Kotlin 2/2. Five analyzers exercised.")
    print("Audit snapshots match. Offline replay matches. Java API and observed behavior preserved.")


def verify_guard(work, maven, git, archunit):
    project = work / "guard-java"
    shutil.copytree(TESTS / "fixtures" / "java-maven", project)
    test = TESTS / "guard" / "DependencyDirectionTest.java"
    shutil.copy2(test, project / "src/test/java/example" / test.name)
    pom = project / "pom.xml"
    contents = pom.read_text(encoding="utf-8")
    dependency = f"""        <dependency>
            <groupId>com.tngtech.archunit</groupId>
            <artifactId>archunit</artifactId>
            <version>{archunit}</version>
            <scope>test</scope>
        </dependency>
"""
    pom.write_text(contents.replace("    </dependencies>", dependency + "    </dependencies>", 1),
                   encoding="utf-8")
    report = project / "target/surefire-reports/TEST-example.DependencyDirectionTest.xml"
    failed = run([maven, "-B", "-Dtest=DependencyDirectionTest", "test"], project, allow_failure=True)
    require(failed.returncode != 0 and report.is_file(), "The regression rule should fail on baseline code")
    suite = ElementTree.parse(report).getroot()
    violation = suite.find("./testcase/failure")
    require(suite.get("errors") == "0" and suite.get("failures") == "1" and violation is not None and
            all(name in (violation.get("message") or "") for name in ("Invoice", "Pricing")),
            "The regression rule did not report the expected forbidden dependency")
    run([git, "apply", TESTS / "refactor-java.patch"], project)
    run([maven, "-B", "clean", "test"], project)
    require(test_count(report) == 1, "The regression rule did not pass after the refactor")
    print("ArchUnit guard rejects the forbidden dependency and passes after the fix.")


def verify_error_paths(work, cache, java, maven, baseline_file, audit_args):
    absent_java = invoke("analyze", java, work / "no-java.json", cache, "--engine", "pmd",
                         "--java-home", work / "missing-jdk", allow_failure=True)
    require(tool(absent_java, "pmd")["status"] == "unavailable", "Missing JDK was not reported")
    absent_pmd = invoke("analyze", java, work / "cold-offline.json", work / "empty-cache",
                        "--engine", "pmd", "--offline", allow_failure=True)
    require(tool(absent_pmd, "pmd")["status"] == "failed", "Missing offline analyzer was not reported")

    broken = work / "broken-java"
    shutil.copytree(TESTS / "fixtures" / "java-maven", broken)
    source = broken / "src/main/java/example/domain/Invoice.java"
    source.write_text("package example.domain; public class Invoice { ??? }", encoding="utf-8")
    failed_build = run([maven, "-B", "test"], broken, allow_failure=True)
    require(failed_build.returncode != 0 and "COMPILATION ERROR" in failed_build.stdout,
            "Expected deterministic compiler failure in synthetic fixture")
    uncompiled = invoke("verify", broken, work / "failed-build.json", cache, *audit_args,
                        "--baseline", baseline_file, "--engine", "archunit", "--engine", "jqassistant",
                        "--junit", "target/surefire-reports", allow_failure=True)
    require(uncompiled["tests"]["status"] == "missing", "Failed build was mistaken for a passing test run")
    require(not uncompiled["comparison"]["resolved"], "VERIFY resolved findings with unavailable bytecode")
    require(tool(uncompiled, "archunit")["status"] == "skipped", "ArchUnit should skip missing bytecode")

    original = java / "target/classes/example/domain/Invoice.class"
    incompatible = broken / "foreign-classes/example/domain/Invoice.class"
    incompatible.parent.mkdir(parents=True)
    data = bytearray(original.read_bytes())
    data[6:8] = (255).to_bytes(2, "big")
    incompatible.write_bytes(data)
    unsupported = invoke("analyze", broken, work / "unsupported-bytecode.json", cache,
                         "--engine", "archunit", "--offline", "--classes", "foreign-classes",
                         allow_failure=True)
    require(tool(unsupported, "archunit")["status"] in {"partial", "failed"},
            "Unsupported classfile version was mistaken for successful ArchUnit coverage")
    print("Missing JDK, missing offline analyzer, failed compilation and unsupported class version reported.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--maven", default=shutil.which("mvn"))
    parser.add_argument("--gradle", default=gradle_command())
    parser.add_argument("--cache", type=lambda value: Path(value).resolve())
    parser.add_argument("--structural-only", action="store_true")
    parser.add_argument("--work-parent", type=Path,
                        help="Use an existing ASCII-only directory on Windows for older Gradle test workers")
    options = parser.parse_args()
    javap = jdk_command("javap")
    git = shutil.which("git")
    if not all((options.maven, javap, git)) or (not options.structural_only and not options.gradle):
        parser.error("Maven, Gradle 9.4.1, Git and a JDK with javap are required.")
    with tempfile.TemporaryDirectory(prefix="jvm-deslop-acceptance-", dir=options.work_parent) as directory:
        work = Path(directory)
        cache = options.cache or work / "cache"
        from structural_acceptance import verify_structural
        verify_structural(work, cache, options.maven, javap, git, sys.modules[__name__])
        if not options.structural_only:
            verify_fixtures(work, cache, options.maven, options.gradle, javap, git)


if __name__ == "__main__":
    main()
