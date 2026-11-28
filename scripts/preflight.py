"""Run pinned analyzers on tiny skill-owned inputs before project analysis."""

import tempfile
import os
import shutil
from pathlib import Path

import source_tools
from tooling import run


def jdk_candidates(selected):
    """Inspect environment and conventional local roots without a filesystem-wide scan."""
    executable = "java.exe" if os.name == "nt" else "java"
    candidates = {Path(selected)} if selected else set()
    if found := shutil.which(executable):
        candidates.add(Path(found))
    if declared := os.environ.get("JAVA_HOME"):
        candidates.add(Path(declared) / "bin" / executable)
    roots = [Path.home() / ".jdks", Path.home() / ".sdkman/candidates/java",
             Path("/usr/lib/jvm"), Path("/Library/Java/JavaVirtualMachines")]
    if programs := os.environ.get("ProgramFiles"):
        roots.extend(Path(programs) / name for name in ("Java", "Eclipse Adoptium", "Microsoft"))
    for root in roots:
        if root.is_dir():
            for child in root.iterdir():
                candidates.add(child / "bin" / executable)
                candidates.add(child / "Contents/Home/bin" / executable)
    return sorted({str(path.resolve()) for path in candidates if path.is_file()})


def smoke(engine, adapter, tool, java, cache, timeout):
    with tempfile.TemporaryDirectory(prefix="preflight-", dir=cache) as directory:
        work = Path(directory)
        sources = work / "source"
        sources.mkdir()
        (sources / "Probe.java").write_text("package preflight; public class Probe {}", encoding="utf-8")
        (sources / "Probe.kt").write_text("package preflight\nclass KotlinProbe\n", encoding="utf-8")
        if engine in ("archunit", "jqassistant"):
            javac = Path(java).with_name("javac.exe" if str(java).endswith(".exe") else "javac")
            if not javac.is_file():
                raise RuntimeError("Bytecode smoke test requires javac in the selected JDK.")
            classes = work / "classes"
            classes.mkdir()
            compiled = run([javac, "-d", classes, sources / "Probe.java"], work, timeout)
            if compiled.returncode:
                raise RuntimeError("Could not compile the preflight class.")
            result = adapter.analyze(tool, java, [classes], work, timeout)
        elif engine == "konsist":
            result = adapter.analyze(tool, java, sources, work, timeout)
        elif engine == "detekt":
            checked = run([java, "-jar", tool, "--version"], work, timeout)
            if checked.returncode or source_tools.VERSIONS[engine] not in checked.stdout + checked.stderr:
                raise RuntimeError("Detekt version does not match its pinned release.")
            result = adapter.detekt(tool, java, sources, work, timeout, None)
        else:
            checked = run([java, "-cp", tool / "*", "net.sourceforge.pmd.cli.PmdCli", "--version"], work, timeout)
            if checked.returncode or source_tools.VERSIONS[engine] not in checked.stdout + checked.stderr:
                raise RuntimeError("PMD version does not match its pinned release.")
            result = adapter.pmd(tool, java, sources, work, timeout, {"Java", "Kotlin"}, None, 60)
        if result.get("incomplete"):
            raise RuntimeError("Analyzer preflight did not complete all smoke checks.")
    return "passed"

