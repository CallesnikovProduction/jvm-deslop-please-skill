"""Detekt, PMD and CPD runners against isolated production inputs."""

from pathlib import Path
import xml.etree.ElementTree as ET

from tooling import download, maven_jars, run

ASSETS = Path(__file__).resolve().parent.parent / "assets"
VERSIONS = {"detekt": "1.23.8", "pmd": "7.29.0"}
DETEKT_RULES = {"CyclomaticComplexMethod", "CognitiveComplexMethod", "ComplexCondition",
                "LargeClass", "LongMethod", "LongParameterList", "NestedBlockDepth",
                "TooManyFunctions"}
PMD_RULES = {f"category/java/design.xml/{rule}" for rule in
             ("CyclomaticComplexity", "CognitiveComplexity", "NPathComplexity",
              "ExcessiveParameterList", "CouplingBetweenObjects",
              "GodClass", "NcssCount", "TooManyFields")}
PMD_RULES |= {f"category/java/bestpractices.xml/{rule}" for rule in
              ("UnusedPrivateField", "UnusedPrivateMethod")}


def provision(engine, cache, java, timeout, offline):
    version = VERSIONS[engine]
    if engine == "detekt":
        name = f"detekt-cli-{version}-all.jar"
        jar = cache / "detekt" / version / name
        hit = download(f"io/gitlab/arturbosch/detekt/detekt-cli/{version}/{name}", jar, offline, timeout)
        return jar, hit
    artifacts = [("net.sourceforge.pmd", f"pmd-{artifact}", version)
                 for artifact in ("cli", "java", "kotlin")]
    return maven_jars(cache, java, f"pmd-{version}", artifacts, offline, timeout)


def local_name(node):
    return node.tag.rsplit("}", 1)[-1]


def parse_xml(report, expected_root):
    if not report.is_file():
        raise RuntimeError("Tool did not write its expected report.")
    result = ET.parse(report).getroot()
    if local_name(result) != expected_root:
        raise RuntimeError("Unsupported analyzer report format.")
    return result


def safe_path(value, inputs, work):
    path = Path(value)
    for candidate in [path] if path.is_absolute() else [work / path, inputs / path]:
        path = candidate.resolve()
        if path.is_relative_to(inputs) and path.is_file():
            return path.relative_to(inputs).as_posix()
    return None


def location(path, line):
    return {"file": path, "line": int(line) if line and line.isdigit() else None}


def finding(tool, rule, category, locations):
    return {"source": tool, "rule": rule, "category": category,
            "locations": locations, "confidence": "heuristic"}


def detekt(tool, java, inputs, work, timeout, config):
    report = work / "detekt.xml"
    process = run([java, "-jar", tool, "-i", inputs, "-bp", inputs,
                   "-c", config or ASSETS / "detekt.yml", "-r", f"xml:{report}"], work, timeout)
    if process.returncode not in (0, 2):
        raise RuntimeError(f"Detekt CLI failed (exit {process.returncode}).")
    root = parse_xml(report, "checkstyle")
    findings = []
    for file in root.findall("file"):
        path = safe_path(file.get("name", ""), inputs, work)
        for issue in file.findall("error"):
            rule = issue.get("source", "").rsplit(".", 1)[-1]
            if path and rule in DETEKT_RULES:
                category = "GOD_CLASS" if rule in {"LargeClass", "TooManyFunctions"} else "EXCESSIVE_COMPLEXITY"
                findings.append(finding("detekt", rule, category, [location(path, issue.get("line"))]))
    return {"findings": findings, "coverage": ["Kotlin light-mode complexity and class size"]}


def pmd(tool, java, inputs, work, timeout, languages, ruleset, tokens):
    def cli(args):
        return run([java, "-cp", tool / "*", "net.sourceforge.pmd.cli.PmdCli", *args], work, timeout)

    findings, coverage, incomplete = [], [], []
    if "Java" in languages:
        report = work / "pmd.xml"
        result = cli(["check", "-d", inputs, "-R", ruleset or ",".join(sorted(PMD_RULES)),
                      "-f", "xml", "-r", report, "--no-cache", "--encoding", "UTF-8"])
        if result.returncode not in (0, 4, 5):
            raise RuntimeError(f"PMD check failed (exit {result.returncode}).")
        root = parse_xml(report, "pmd")
        if result.returncode == 5 or any(local_name(node) in ("error", "configerror") for node in root):
            incomplete.append("PMD reported source processing or rule configuration errors.")
        for file in root:
            path = safe_path(file.get("name", ""), inputs, work)
            for issue in file:
                rule = issue.get("rule", "")
                if not path or local_name(issue) != "violation" or not rule.isidentifier():
                    continue
                category = ("DEAD_CODE" if rule.startswith("Unused") else "GOD_CLASS" if rule == "GodClass"
                            else "TANGLE" if "Coupling" in rule else "EXCESSIVE_COMPLEXITY"
                            if rule in {entry.rsplit("/", 1)[-1] for entry in PMD_RULES} else None)
                if category:
                    findings.append(finding("pmd", rule, category, [location(path, issue.get("beginline"))]))
        coverage.append("Java PMD source rules (without project aux classpath)")
    for language in sorted(languages):
        report = work / f"cpd-{language}.xml"
        result = cli(["cpd", "-d", inputs, "--language", language.lower(),
                      "--minimum-tokens", tokens, "--format", "xml", "--report-file", report,
                      "--encoding", "UTF-8"])
        if result.returncode not in (0, 4, 5):
            incomplete.append(f"CPD {language} failed (exit {result.returncode}).")
            continue
        root = parse_xml(report, "pmd-cpd")
        if result.returncode == 5 or any(local_name(node) == "error" for node in root):
            incomplete.append(f"CPD {language} had source processing errors.")
        for duplicate in root:
            if local_name(duplicate) != "duplication":
                continue
            locations = []
            for node in duplicate:
                if local_name(node) == "file" and (path := safe_path(node.get("path", ""), inputs, work)):
                    locations.append(location(path, node.get("line")))
            if len(locations) >= 2:
                findings.append(finding("cpd", f"{language}DuplicateTokens", "DUPLICATION", locations))
        coverage.append(f"{language} CPD at {tokens} tokens")
    return {"findings": findings, "coverage": coverage, "incomplete": incomplete}

