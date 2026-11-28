"""Run JVM architecture evidence collection without writing into the project."""

import argparse
import platform
from collections import Counter
from importlib import import_module
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET

import source_tools
from findings import bytecode_graph, consolidate, fingerprint
from project import SKIP, class_roots, contained, discover, git_scope, paths_under, stage_sources
from tooling import hash_file, java_version, jdk_java
from preflight import jdk_candidates, smoke

HERE = Path(__file__).resolve().parent
ENGINES = ("archunit", "konsist", "detekt", "pmd", "jqassistant")
SOURCE_ENGINES = {"konsist", "detekt", "pmd"}
PACKAGE = r"[A-Za-z_$][\w$]*(?:\.[A-Za-z_$][\w$]*)*"
SAFE_FAILURES = (RuntimeError, ValueError, OSError, TimeoutError, subprocess.TimeoutExpired, ET.ParseError)


def write_json(path, report):
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent, mode="w", encoding="utf-8", newline="\n",
                                     delete=False) as stream:
        temp = Path(stream.name)
        try:
            json.dump(report, stream, ensure_ascii=False, sort_keys=True, indent=2)
            stream.write("\n")
        except BaseException:
            stream.close()
            temp.unlink(missing_ok=True)
            raise
    try:
        temp.replace(path)
    finally:
        temp.unlink(missing_ok=True)


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def outside(root, value):
    path = Path(value).expanduser().resolve()
    if path.is_relative_to(root):
        raise ValueError("Reports and writable caches must be outside the project root.")
    return path


def failure(error):
    if isinstance(error, (TimeoutError, subprocess.TimeoutExpired)):
        return "Tool exceeded its execution timeout."
    if type(error) in (RuntimeError, ValueError):
        return str(error)
    return "Tool I/O failed or its report could not be parsed."


def backend(engine):
    return source_tools if engine in source_tools.VERSIONS else import_module(f"{engine}_tool")


def version(engine, adapter):
    return source_tools.VERSIONS[engine] if adapter is source_tools else adapter.VERSION


def launch(engine, adapter, java, args, cache, inputs, work, languages, configs):
    if adapter is source_tools:
        tool, hit = adapter.provision(engine, cache, java, args.timeout, args.offline)
        if engine == "detekt":
            return adapter.detekt(tool, java, inputs["source"], work, args.timeout, configs[engine]), hit
        return adapter.pmd(tool, java, inputs["source"], work, args.timeout, languages,
                           configs[engine], args.cpd_tokens), hit
    tool, hit = adapter.provision(cache, java, args.timeout, args.offline)
    selected = inputs["source"] if engine == "konsist" else inputs["class_roots"]
    return adapter.analyze(tool, java, selected, work, args.timeout), hit


def required_input(engine, languages, class_files):
    if engine in ("konsist", "detekt") and "Kotlin" not in languages:
        return "No production Kotlin sources in scope."
    if engine == "pmd" and not languages:
        return "No production Java or Kotlin sources in scope."
    if engine not in SOURCE_ENGINES and not class_files:
        return "No compiled production classes. Use existing fresh outputs or pass --classes."
    return None


def stage_bytecode(roots, target, root, android):
    entries, staged_roots, taken = [], [], set()
    generated = 0
    for index, origin in enumerate(roots):
        output = target / str(index)
        for path in paths_under(origin, SKIP - {"build", "target", "out", "external"}):
            if path.suffix != ".class":
                continue
            if path.name == "module-info.class" or (android and re.fullmatch(
                r"(?:R(?:\$.*)?|BuildConfig|Manifest(?:\$.*)?)\.class", path.name
            )):
                generated += 1
                continue
            relative = path.relative_to(origin)
            key = relative.as_posix()
            if key in taken:
                raise ValueError("Duplicate compiled classes across class roots. Select one output per variant.")
            taken.add(key)
            copy = output / relative
            copy.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(path, copy)
            entries.append((path.relative_to(root).as_posix(), hash_file(copy)))
        if output.is_dir():
            staged_roots.append(output)
    return staged_roots, entries, generated


def config_paths(args, root, inventory):
    detekt = args.detekt_config
    candidates = [path for path in inventory["existing_config_hints"] if Path(path).name in ("detekt.yml", "detekt.yaml")]
    if not detekt and len(candidates) == 1:
        detekt = candidates[0]
    result = {"detekt": None, "pmd": None}
    for tool, value in [("detekt", detekt), ("pmd", args.pmd_ruleset)]:
        if value:
            result[tool] = contained(root, value)
            if not result[tool].is_file():
                raise ValueError("Requested analyzer config file is absent.")
    return result


def junit(root, reports):
    paths = set()
    missing = False
    for value in reports:
        path = contained(root, value)
        if path.is_file():
            paths.add(path)
        elif path.is_dir():
            matches = {entry for entry in paths_under(path, set())
                       if entry.name.startswith("TEST-") and entry.suffix == ".xml"}
            missing |= not matches
            paths.update(matches)
        else:
            missing = True
    total = Counter(tests=0, failures=0, errors=0, skipped=0)
    for path in sorted(paths):
        doc = ET.parse(path).getroot()
        if source_tools.local_name(doc) not in ("testsuite", "testsuites"):
            raise ValueError("Unsupported JUnit XML report root.")
        for suite in doc.iter():
            if source_tools.local_name(suite) == "testcase":
                total["tests"] += 1
                for kind in ("failure", "error", "skipped"):
                    total[{"failure": "failures", "error": "errors", "skipped": "skipped"}[kind]] += sum(
                        source_tools.local_name(result) == kind for result in suite)
    status = ("not_supplied" if not reports else "failed" if total["failures"] or total["errors"] else
              "missing" if missing or not total["tests"] else "all_skipped"
              if total["tests"] <= total["skipped"] else "passed")
    return {"status": status, **total, "report_count": len(paths)}


def compare(baseline, current):
    if baseline.get("schema") != 1 or not isinstance(baseline.get("findings"), list):
        raise ValueError("Unsupported baseline report schema.")
    old = {item["id"]: item for item in baseline["findings"]}
    new = {item["id"]: item for item in current["findings"]}
    old_tools = {tool["engine"]: tool for tool in baseline.get("tools", [])}
    new_tools = {tool["engine"]: tool for tool in current["tools"]}
    comparable = {name for name, tool in old_tools.items()
                  if tool["status"] == "completed" and new_tools.get(name, {}).get("status") == "completed"
                  and tool.get("configuration") == new_tools[name].get("configuration")}
    same_scope = baseline.get("scope") == current["scope"]
    def observable(item, observed_tools):
        sources = {"pmd" if row["source"] == "cpd" else row["source"] for row in item["evidence"]}
        return same_scope and sources <= observed_tools
    common = old.keys() & new.keys()
    resolved = sorted(key for key in old.keys() - new.keys() if observable(old[key], comparable))
    added = sorted(key for key in new.keys() - old.keys() if observable(new[key], comparable))
    bytecode_tools = comparable & {"archunit", "jqassistant"} if same_scope else set()
    if any("bytecode_edges" not in report.get("graph", {}) for report in (baseline, current)):
        bytecode_tools = set()
    def edges(report):
        return {(row["origin"], row["target"]) for row in report.get("graph", {}).get("bytecode_edges", [])
                if set(row["sources"]) & bytecode_tools}
    before, after = edges(baseline), edges(current)
    edge_delta = {"status": "comparable" if bytecode_tools else "unverified",
                  "engines": sorted(bytecode_tools),
                  "added": [list(edge) for edge in sorted(after - before)],
                  "removed": [list(edge) for edge in sorted(before - after)],
                  "remaining_count": len(before & after)}
    return {"new": added, "resolved": resolved, "remaining": sorted(common),
            "unverified": sorted((old.keys() | new.keys()) - common - set(resolved) - set(added)),
            "comparable_engines": sorted(comparable) if same_scope else [],
            "dependency_edges": edge_delta}


def analyze(args, root, cache, baseline):
    inventory, sources, build_paths, modules = discover(root, args.source_root, args.exclude)
    languages = sorted({"Java" if path.suffix == ".java" else "Kotlin" for path in sources})
    inventory["languages"] = languages
    configs = config_paths(args, root, inventory)
    scopes = sorted({contained(root, name).relative_to(root).as_posix() for name in args.scope})
    if args.git_diff is not None:
        changes = git_scope(root, args.git_diff, args.timeout)
        scopes = sorted(path for path in changes if not scopes or
                        any(path == value or path.startswith(value + "/") or value == "." for value in scopes))
    scope_limited = bool(args.scope or args.git_diff is not None)
    denies = [tuple(rule.split("=")) for rule in sorted(set(args.deny))]
    roots = [] if args.no_bytecode else class_roots(root, modules, args.classes)
    java = jdk_java(args.java_home)
    runtime, java_issue = None, "No Java executable. Set JAVA_HOME or --java-home to a JDK 17+."
    if java:
        try:
            runtime = java_version(java, cache, args.timeout)
            java_issue = None if int(runtime.split(".", 1)[0].split("-", 1)[0]) >= 17 else "Analyzer JDK must be 17+."
        except SAFE_FAILURES as error:
            java_issue = failure(error)
    inventory["analyzer_java"] = runtime
    inventory["compiled_roots"] = [path.relative_to(root).as_posix() for path in roots]
    report = {"schema": 1, "mode": "VERIFY" if baseline is not None else "AUDIT",
              "project": inventory, "scope": {"focused": scope_limited, "paths": scopes,
                        "analysis_context": "whole-project", "excluded_paths": inventory["excluded_paths"]},
              "tools": [], "limitations": ["Source sets, framework and JDK targets are inferred from local files.",
                                           "Bytecode analysis uses existing class outputs. Verify their freshness with the native build.",
                                           "Kotlin import declarations are syntax evidence. They can be unused.",
                                           "Runtime wiring and application behavior require project-specific checks."]}
    stale_bytecode = roots and sources and max(path.stat().st_mtime_ns for path in sources) > max(
        (path.stat().st_mtime_ns for origin in roots for path in paths_under(origin, set()) if path.suffix == ".class"),
        default=0,
    )
    if stale_bytecode:
        report["limitations"].append("Some source files are newer than the newest compiled class. Bytecode may be stale.")
    selected_tools = set(args.engine or ENGINES)
    with tempfile.TemporaryDirectory(prefix="analysis-", dir=cache) as directory:
        work = Path(directory)
        input_dir = work / "source"
        stage_sources(root, sources, input_dir)
        compiled, byte_hashes, generated = stage_bytecode(roots, work / "bytecode", root,
                                                         "Android" in inventory["framework_hints"])
        inventory["compiled_classes"] = len(byte_hashes)
        inventory["generated_bytecode_names_excluded"] = generated
        inputs = {"source": input_dir, "class_roots": compiled}
        source_hashes = [(path.relative_to(root).as_posix(), hash_file(input_dir / path.relative_to(root)))
                         for path in sources]
        build_hashes = [(path.relative_to(root).as_posix(), hash_file(path)) for path in build_paths]
        report["fingerprint"] = fingerprint([source_hashes, byte_hashes, build_hashes])
        logic = [(path.relative_to(HERE.parent).as_posix(), hash_file(path)) for top in (HERE, HERE.parent / "assets")
                 for path in paths_under(top)]
        results = {}
        for engine in ENGINES:
            adapter = backend(engine)
            engine_version = version(engine, adapter)
            row = {"engine": engine, "version": engine_version, "status": "skipped"}
            report["tools"].append(row)
            reason = "Excluded by --engine." if engine not in selected_tools else required_input(engine, languages, byte_hashes)
            if reason or java_issue:
                row["reason"] = reason or java_issue
                if not reason:
                    row["status"] = "unavailable"
                continue
            params = {"engine": engine, "version": engine_version, "java": runtime,
                      "adapter_fingerprint": fingerprint(logic),
                      "config": hash_file(configs[engine]) if configs.get(engine) else None}
            if configs.get(engine):
                row["project_config"] = configs[engine].relative_to(root).as_posix()
            if engine == "pmd":
                params.update(cpd_tokens=args.cpd_tokens, languages=languages)
            if engine not in SOURCE_ENGINES:
                params.update(slice_root=args.slice_root, denies=denies, roots=inventory["compiled_roots"])
            if engine == "konsist":
                params["denies"] = denies
            row["configuration"] = fingerprint(params)
            if engine in ("detekt", "konsist"):
                data = [entry for entry in source_hashes if entry[0].endswith(".kt")]
            else:
                data = source_hashes if engine == "pmd" else byte_hashes
            result_path = cache / "results" / engine / f"{fingerprint([params, data, build_hashes])}.json"
            tool_work = work / engine
            tool_work.mkdir()
            try:
                if result_path.is_file() and not args.fresh:
                    captured = read_json(result_path)
                    row["analysis_cache_hit"] = True
                else:
                    captured, dependency_hit = launch(engine, adapter, java, args, cache, inputs,
                                                      tool_work, languages, configs)
                    row.update(analysis_cache_hit=False, dependency_cache_hit=dependency_hit)
                    if not captured.get("incomplete"):
                        write_json(result_path, captured)
                results[engine] = captured
                row["status"] = "partial" if captured.get("incomplete") else "completed"
                row["coverage"] = captured.get("coverage", [])
                if "scanned_types" in captured or "locations" in captured:
                    row["scanned_types"] = captured.get("scanned_types", len(captured.get("locations", {})))
                if "packages" in captured:
                    row["scanned_kotlin_files"] = len(captured["packages"])
                if captured.get("incomplete"):
                    row["limitations"] = captured["incomplete"]
                if engine not in SOURCE_ENGINES and stale_bytecode:
                    row["status"] = "partial"
                    row.setdefault("limitations", []).append("Compiled inputs may be stale.")
            except SAFE_FAILURES as error:
                row["status"] = "failed"
                row["reason"] = failure(error)
        graph, inferred = bytecode_graph(results, root, sources, results.get("konsist", {}).get("packages", {}),
                                         args.slice_root, denies)
        raw = [item for result in results.values() for item in result.get("findings", [])]
        report["graph"] = graph
        report["findings"] = [] if scope_limited and not scopes else consolidate(
            raw + inferred, [module.relative_to(root).as_posix() for module in modules], scopes)
        report["tests"] = junit(root, args.junit)
        if baseline is not None:
            report["comparison"] = compare(baseline, report)
        return report


def parser():
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("project", type=Path)
    common.add_argument("--cache", type=Path, default=HERE.parent / ".tools")
    common.add_argument("--java-home", type=Path)
    common.add_argument("--timeout", type=int, default=180)
    common.add_argument("--offline", action="store_true")
    common.add_argument("--engine", choices=ENGINES, action="append")
    main = argparse.ArgumentParser(description=__doc__)
    commands = main.add_subparsers(dest="command", required=True)
    for name in ("doctor", "bootstrap", "analyze", "verify"):
        cmd = commands.add_parser(name, parents=[common])
        cmd.add_argument("--source-root", action="append", default=[])
        cmd.add_argument("--exclude", action="append", default=[], metavar="PATH",
                         help="Exclude a project-relative directory (e.g. retained source copies)")
        if name not in ("analyze", "verify"):
            continue
        cmd.add_argument("--output", type=Path)
        cmd.add_argument("--fresh", action="store_true", default=name == "verify")
        cmd.add_argument("--classes", action="append", default=[])
        cmd.add_argument("--no-bytecode", action="store_true")
        cmd.add_argument("--scope", action="append", default=[])
        cmd.add_argument("--git-diff", nargs="?", const="HEAD")
        cmd.add_argument("--slice-root")
        cmd.add_argument("--deny", action="append", default=[], metavar="ORIGIN=TARGET")
        cmd.add_argument("--detekt-config")
        cmd.add_argument("--pmd-ruleset")
        cmd.add_argument("--cpd-tokens", type=int, default=60)
        cmd.add_argument("--junit", action="append", default=[])
        if name == "verify":
            cmd.add_argument("--baseline", required=True, type=Path)
    return main


def doctor(args, root, cache):
    inventory, sources, _, modules = discover(root, args.source_root, args.exclude)
    java = jdk_java(args.java_home)
    runtime = java_version(java, cache, args.timeout) if java else None
    versions = {name: version(name, backend(name)) for name in ENGINES}
    languages = sorted({"Java" if path.suffix == ".java" else "Kotlin" for path in sources})
    roots = class_roots(root, modules, ())
    result = {"project": inventory, "languages": languages, "java": runtime, "versions": versions,
              "os": platform.system(), "python": platform.python_version(),
              "selected_java": str(java) if java else None, "tool_directory": str(cache),
              "jdk_candidates": jdk_candidates(java),
              "compiled_roots": [path.relative_to(root).as_posix() for path in roots],
              "maven_on_path": bool(shutil.which("mvn")), "gradle_on_path": bool(shutil.which("gradle"))}
    if args.command == "doctor":
        return result, 0 if runtime and int(runtime.split(".", 1)[0].split("-", 1)[0]) >= 17 else 2
    tools = []
    for name in args.engine or ENGINES:
        reason = None if args.engine else required_input(name, languages, roots)
        if reason:
            tools.append({"engine": name, "status": "skipped", "reason": reason})
            continue
        if not runtime or int(runtime.split(".", 1)[0].split("-", 1)[0]) < 17:
            tools.append({"engine": name, "status": "failed", "reason": "Analyzer JDK 17+ is required."})
            continue
        adapter = backend(name)
        try:
            prefix = [name] if adapter is source_tools else []
            tool, hit = adapter.provision(*prefix, cache, java, args.timeout, args.offline)
            checked = smoke(name, adapter, tool, java, cache, args.timeout)
            tools.append({"engine": name, "version": versions[name], "status": "ready",
                          "dependency_cache_hit": hit, "smoke_test": checked,
                          "compatibility": "passed on synthetic inputs"})
        except SAFE_FAILURES as error:
            tools.append({"engine": name, "status": "failed", "reason": failure(error)})
    result["tools"] = tools
    return result, 2 if any(tool["status"] == "failed" for tool in tools) else 0


def main():
    args = parser().parse_args()
    try:
        root = args.project.resolve(strict=True)
        if not root.is_dir() or args.timeout <= 0:
            raise ValueError("Specify a project directory and a positive timeout.")
        cache = outside(root, args.cache)
        cache.mkdir(parents=True, exist_ok=True)
        if args.command in ("doctor", "bootstrap"):
            summary, status = doctor(args, root, cache)
        else:
            if args.cpd_tokens <= 0 or (args.slice_root and not re.fullmatch(PACKAGE, args.slice_root)):
                raise ValueError("Invalid CPD threshold or Java package for --slice-root.")
            if any(not re.fullmatch(f"{PACKAGE}={PACKAGE}", deny) for deny in args.deny):
                raise ValueError("Each --deny must contain two package names separated by =.")
            baseline_path = getattr(args, "baseline", None)
            report_path = (outside(root, args.output) if args.output else
                           cache / "reports" / fingerprint(root.as_posix())[:16] / "latest.json")
            if baseline_path and report_path == baseline_path.resolve():
                raise ValueError("Use a different path for the baseline and current report.")
            baseline = read_json(baseline_path) if baseline_path else None
            if baseline_path and not isinstance(baseline, dict):
                raise ValueError("Baseline must be a JSON object.")
            report = analyze(args, root, cache, baseline)
            write_json(report_path, report)
            summary = {"mode": report["mode"], "report": str(report_path), "languages": report["project"]["languages"],
                       "tools": report["tools"], "findings": dict(Counter(x["category"] for x in report["findings"])),
                       "tests": report["tests"]}
            if baseline is not None:
                summary["comparison"] = {key: len(value) for key, value in report["comparison"].items()
                                         if key != "dependency_edges"}
                delta = report["comparison"]["dependency_edges"]
                summary["comparison"]["dependency_edges"] = {
                    key: len(value) if key in {"added", "removed"} else value
                    for key, value in delta.items()}
            status = 2 if any(row["status"] in {"failed", "partial", "unavailable"} for row in report["tools"]) else 0
            if summary["tests"]["status"] in {"failed", "missing", "all_skipped"}:
                status = 3
        print(json.dumps(summary, ensure_ascii=True))
        return status
    except SAFE_FAILURES + (KeyError, TypeError) as error:
        print(json.dumps({"status": "error", "reason": failure(error)}, ensure_ascii=True), file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())

