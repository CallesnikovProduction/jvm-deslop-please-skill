"""jQAssistant 2.9.1 Java bytecode graph, isolated from the project build."""

import json
import os
import shutil
import tempfile
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path

from tooling import archive_home, check_tree, download, hash_file, maven_jars, run, write_tree_receipt

VERSION = "2.9.1"
DISTRIBUTION = f"jqassistant-commandline-neo4jv5-{VERSION}"
ARCHIVE_SHA256 = "f51fc0b6ffe7ecf0492cec20e71a17fce8b5be64eeed875ae878c28f69bea9be"
RULES = Path(__file__).resolve().parents[1] / "assets/jqassistant/deslop.xml"
MEMBER_SAMPLE_LIMIT = 500
REPORT_NAMESPACE = {"j": "http://schema.jqassistant.org/report/v2.9"}


def _launcher(distribution, work):
    """Keep the agent JAR path ASCII-relative on Windows; retain pinned library URLs."""
    original = distribution / "lib" / f"com.buschmais.jqassistant.cli-{DISTRIBUTION}.jar"
    launcher = work / "launcher.jar"
    with zipfile.ZipFile(original) as upstream, zipfile.ZipFile(launcher, "w") as jar:
        name = "META-INF/MANIFEST.MF"
        if name not in upstream.namelist():
            raise RuntimeError("Missing jQAssistant launcher manifest.")
        lines = upstream.read(name).decode("ascii").replace("\r\n ", "").splitlines()
        class_path = next((line for line in lines if line.startswith("Class-Path: ")), None)
        if not class_path:
            raise RuntimeError("Missing jQAssistant launcher classpath.")
        # This config-only library selects five extra language/report plugins. The
        # isolated adapter explicitly selects the Java scanner below.
        libraries = [library for library in class_path.removeprefix("Class-Path: ").split()
                     if library != f"com.buschmais.jqassistant-jqa-distribution-specification-{VERSION}.jar"]
        rewritten = "Class-Path: " + " ".join((original.parent / library).as_uri() for library in libraries)
        folded = "\r\n ".join(rewritten[i:i + 69] for i in range(0, len(rewritten), 69))
        jar.writestr(name, "\r\n".join(folded if line == class_path else line for line in lines) + "\r\n")
        for entry in upstream.infolist():
            if entry.filename != name:
                jar.writestr(entry, upstream.read(entry))
    return launcher.name


def _command(tool, java, work, inputs):
    distribution, repository = tool
    user_home = work / "home"
    user_home.mkdir()
    (work / "settings.xml").write_text("<settings/>", encoding="utf-8")
    config = f"""jqassistant:
  repositories:
    local: {json.dumps(repository.as_posix(), ensure_ascii=False)}
    remotes:
      central:
        url: https://repo.maven.apache.org/maven2
        releases:
          enabled: false
        snapshots:
          enabled: false
  plugins:
    - group-id: com.buschmais.jqassistant.plugin
      artifact-id: java
      version: {VERSION}
"""
    if inputs:
        config += "  scan:\n    include:\n      files:\n"
        for path in inputs:
            item = json.dumps(f"java:classpath::{path}", ensure_ascii=False)
            config += f"        - {item}\n"
    (work / ".jqassistant.yml").write_text(config, encoding="utf-8")
    return [java, "-Dfile.encoding=UTF-8", f"-Duser.home={user_home}", f"-Djava.io.tmpdir={work}",
            "-jar", _launcher(distribution, work)]


def _execute(tool, java, work, timeout, *tasks, inputs=()):
    command = [*_command(tool, java, work, inputs), *tasks,
               "-configurationLocations", ".jqassistant.yml", "-mavenSettings", "settings.xml"]
    result = run(command, work, timeout)
    if result.returncode:
        raise RuntimeError(f"jQAssistant {tasks[0]} failed (exit {result.returncode}).")
    return result


def provision(cache, java, timeout, offline):
    directory = cache / "jqassistant" / VERSION
    archive = directory / f"{DISTRIBUTION}-distribution.zip"
    distribution = directory / DISTRIBUTION
    distribution_cached = distribution.is_dir()
    if not distribution_cached:
        download("com/buschmais/jqassistant/cli/" +
                 f"jqassistant-commandline-neo4jv5/{VERSION}/{archive.name}", archive, offline, timeout)
        if hash_file(archive) != ARCHIVE_SHA256:
            raise RuntimeError("jQAssistant distribution does not match its pinned SHA-256.")
        archive_home(archive, distribution)
    if distribution_cached:
        check_tree(distribution)
    launcher = distribution / "lib" / f"com.buschmais.jqassistant.cli-{DISTRIBUTION}.jar"
    if not launcher.is_file():
        raise RuntimeError("Incomplete jQAssistant distribution. Select a clean external cache.")
    repository = directory / "plugin-repository"
    if repository.is_dir():
        check_tree(repository)
        if not any(repository.rglob("*.jar")) or not any(repository.rglob("*.pom")):
            raise RuntimeError("Incomplete jQAssistant plugin repository. Select a clean external cache.")
        return (distribution, repository), distribution_cached
    if offline:
        raise RuntimeError("jQAssistant Java plugin is absent from the offline cache.")
    plugin_jars, _ = maven_jars(directory, java, f"java-plugin-{VERSION}",
                                [("com.buschmais.jqassistant.plugin", "java", VERSION)], False, timeout)
    jars = {path.name for path in plugin_jars.glob("*.jar")}
    artifact_cache = directory / "m2"
    with tempfile.TemporaryDirectory(prefix="jqassistant-", dir=directory) as temp:
        work = Path(temp)
        staged_repository = work / "plugin-repository"
        # Preserve Maven coordinates while dropping resolver-specific provenance
        # markers. The embedded resolver can then open these local-only artifacts.
        for path in artifact_cache.rglob("*"):
            if path.is_file() and (path.suffix == ".pom" or path.name in jars):
                staged = staged_repository / path.relative_to(artifact_cache)
                staged.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(path, staged)
        result = _execute((distribution, staged_repository), java, work, timeout, "available-scopes")
        if "java:classpath" not in result.stdout + result.stderr:
            raise RuntimeError("jQAssistant did not initialize the pinned Java scanner.")
        write_tree_receipt(staged_repository)
        try:
            staged_repository.rename(repository)
        except OSError:
            if not repository.is_dir():
                raise
            check_tree(repository)
    return (distribution, repository), False


def _rows(report, rule, columns):
    """Extract the scalar columns of a versioned rule, including an empty concept result."""
    concept = report.find(f".//j:concept[@id='{rule}']", REPORT_NAMESPACE)
    if concept is None:
        raise RuntimeError("jQAssistant report is missing an expected graph rule.")
    if concept.findtext("j:status", namespaces=REPORT_NAMESPACE) != "success":
        raise RuntimeError("jQAssistant graph rule did not complete successfully.")
    rows = []
    for row in concept.findall("j:result/j:rows/j:row", REPORT_NAMESPACE):
        values = {column.get("name"): column.findtext("j:value", namespaces=REPORT_NAMESPACE)
                  for column in row.findall("j:column", REPORT_NAMESPACE)}
        if any(not values.get(key) for key in columns):
            raise RuntimeError("Unexpected jQAssistant graph result columns.")
        rows.append([values[key] for key in columns])
    if concept.findtext("j:verificationResult/j:rowCount", namespaces=REPORT_NAMESPACE) != str(len(rows)):
        raise RuntimeError("jQAssistant graph result row count does not match the report.")
    return rows


def analyze(tool, java, classes, work, timeout):
    try:
        inputs = [os.path.relpath(path, work) for path in classes]
    except ValueError as error:
        raise RuntimeError("jQAssistant requires class inputs on the scratch workspace drive.") from error
    if not inputs:
        raise RuntimeError("jQAssistant requires staged class roots.")
    rules = work / "jqassistant" / "rules"
    rules.mkdir(parents=True)
    shutil.copyfile(RULES, rules / "deslop.xml")
    _execute(tool, java, work, timeout, "scan", "analyze", inputs=inputs)
    report_path = rules.parent / "report/jqassistant-report.xml"
    if not report_path.is_file():
        raise RuntimeError("jQAssistant did not emit its XML report.")
    try:
        report = ET.parse(report_path).getroot()
    except ET.ParseError as error:
        raise RuntimeError("jQAssistant emitted an invalid XML report.") from error
    scanned = _rows(report, "deslop:Types", ("class", "valid", "copies"))
    if not scanned or any(valid != "true" for _, valid, _ in scanned):
        raise RuntimeError("jQAssistant detected missing or unsupported class files.")
    if any(copies != "1" for _, _, copies in scanned):
        raise RuntimeError("jQAssistant found duplicate class names; select one compiled variant.")
    edges = _rows(report, "deslop:Dependencies", ("origin", "target"))
    keys = ("origin", "caller", "operation", "target", "member", "line")
    members = _rows(report, "deslop:CrossTypeMemberAccess", keys)
    return {"edges": edges, "findings": [], "scanned_types": len(scanned),
            "member_edges": [dict(zip(keys, row)) for row in members[:MEMBER_SAMPLE_LIMIT]],
            "member_edges_truncated": len(members) > MEMBER_SAMPLE_LIMIT}
