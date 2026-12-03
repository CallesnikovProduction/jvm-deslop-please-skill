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
import zipfile

import source_tools
from configuration import configuration_identity, input_inventory
from findings import ACTIONS, bytecode_graph, consolidate, fingerprint
from project import SKIP, class_roots, contained, discover, git_scope, inventory_view, paths_under, stage_sources
from reports import compare, junit, read_json, write_json
from tooling import hash_file, java_version, jdk_java
from preflight import jdk_candidates, smoke
from query import add_query, query

HERE = Path(__file__).resolve().parent
ENGINES = ("archunit", "konsist", "detekt", "pmd", "jqassistant")
SOURCE_ENGINES = {"konsist", "detekt", "pmd"}
PACKAGE = r"[A-Za-z_$][\w$]*(?:\.[A-Za-z_$][\w$]*)*"
SAFE_FAILURES = (RuntimeError, ValueError, OSError, TimeoutError, subprocess.TimeoutExpired, ET.ParseError,
                 zipfile.BadZipFile)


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


def runtime_identity(java, runtime):
    release = java.parent.parent / "release"
    return fingerprint([str(java.resolve()), runtime, hash_file(java),
                        hash_file(release) if release.is_file() else None])


def adapter_fingerprint(engine, adapter):
    paths = [HERE / name for name in ("jvm_deslop.py", "configuration.py", "project.py", "tooling.py", "findings.py")]
    paths.append(Path(adapter.__file__))
    if engine in ("archunit", "konsist"):
        paths.append(adapter.PROBE)
    elif engine == "jqassistant":
        paths.append(adapter.RULES)
    elif engine == "detekt":
        paths.append(source_tools.ASSETS / "detekt.yml")
    return fingerprint([(p.name, hash_file(p)) for p in paths])


def validate_cached_evidence(result, engine):
    """Reject correctly checksummed caches whose nested evidence is unusable."""
    def text(value):
        return isinstance(value, str) and bool(value)

    def integer(value):
        return type(value) is int and value >= 0

    def point(value):
        return (isinstance(value, dict) and (text(value.get("file")) or text(value.get("symbol"))) and
                (value.get("file") is None or text(value["file"])) and
                (value.get("line") is None or integer(value["line"])) and
                ("symbol" not in value or text(value["symbol"])))

    def pair(value):
        return isinstance(value, list) and len(value) == 2 and all(text(v) for v in value)

    valid = True
    for item in result["findings"]:
        if not isinstance(item, dict):
            valid = False
            break
        valid &= (item.get("category") in ACTIONS and item.get("confidence") in {"deterministic", "heuristic"}
                  and isinstance(item.get("locations"), list) and bool(item["locations"])
                  and all(point(p) for p in item["locations"]))
        evidence = item.get("evidence")
        if evidence is None:
            valid &= item.get("source") in {*ENGINES, "cpd"} and text(item.get("rule"))
        else:
            valid &= (isinstance(evidence, list) and bool(evidence) and
                      all(isinstance(e, dict) and e.get("source") in {*ENGINES, "cpd"} and text(e.get("rule"))
                          and ("edge" not in e or pair(e["edge"])) for e in evidence))
    for key in ("edges", "imports"):
        if key in result:
            valid &= isinstance(result[key], list) and all(pair(e) for e in result[key])
    for key in ("locations", "packages"):
        if key in result:
            valid &= isinstance(result[key], dict) and all(
                text(k) and isinstance(v, str) for k, v in result[key].items())
    if "scanned_types" in result:
        valid &= integer(result["scanned_types"])
    if "coverage" in result:
        valid &= isinstance(result["coverage"], list) and all(text(v) for v in result["coverage"])
    for key in ("field_accesses", "member_edges"):
        if key in result:
            valid &= isinstance(result[key], list) and all(isinstance(row, dict) and
                      text(row.get("origin")) and text(row.get("target")) for row in result[key])
    if "declarations" in result:
        valid &= isinstance(result["declarations"], list) and all(
            isinstance(row, dict) and text(row.get("file")) and text(row.get("name"))
            for row in result["declarations"])
    if "edge_locations" in result:
        valid &= isinstance(result["edge_locations"], dict) and all(
            text(origin) and isinstance(targets, dict) and all(text(target) and integer(line)
                for target, line in targets.items()) for origin, targets in result["edge_locations"].items())
    if "import_locations" in result:
        valid &= isinstance(result["import_locations"], dict) and all(
            text(path) and isinstance(targets, dict) and all(text(target) and integer(line)
                for target, line in targets.items()) for path, targets in result["import_locations"].items())
    if not valid:
        raise RuntimeError("Analyzer cache has invalid nested evidence. Retry with --fresh.")


def cached_result(path, key, engine):
    try:
        record = read_json(path)
    except (ValueError, OSError) as error:
        raise RuntimeError("Cannot read analyzer cache. Retry with --fresh.") from error
    result = record.get("result") if isinstance(record, dict) else None
    if (not isinstance(result, dict) or not isinstance(result.get("findings"), list)
            or result.get("incomplete") or record.get("key") != key
            or record.get("checksum") != fingerprint(result)):
        raise RuntimeError("Invalid or incomplete analyzer cache. Retry with --fresh.")
    required = {
        "archunit": {"locations": dict, "edges": list, "field_accesses": list},
        "jqassistant": {"scanned_types": int, "edges": list, "member_edges": list, "member_edges_truncated": bool},
        "konsist": {"packages": dict, "imports": list, "declarations": list},
        "detekt": {"coverage": list}, "pmd": {"coverage": list},
    }
    if any(not isinstance(result.get(k), kind) for k, kind in required[engine].items()):
        raise RuntimeError("Analyzer cache lacks expected evidence. Retry with --fresh.")
    try:
        validate_cached_evidence(result, engine)
    except (KeyError, TypeError, IndexError, ValueError) as error:
        raise RuntimeError("Analyzer cache has invalid nested evidence. Retry with --fresh.") from error
    return result


def analyze(args, root, cache, baseline):
    inventory, sources, build_paths, modules = discover(root, args.source_root, args.exclude)
    languages = sorted({"Java" if path.suffix == ".java" else "Kotlin" for path in sources})
    inventory["languages"] = languages
    configs = config_paths(args, root, inventory)
    identities = {engine: configuration_identity(engine, configs.get(engine), root) for engine in ENGINES}
    scopes = sorted({contained(root, name).relative_to(root).as_posix() for name in args.scope})
    if args.git_diff is not None:
        changes = git_scope(root, args.git_diff, args.timeout)
        scopes = sorted(path for path in changes if not scopes or
                        any(path == value or path.startswith(value + "/") or value == "." for value in scopes))
    scope_limited = bool(args.scope or args.git_diff is not None)
    denies = [tuple(rule.split("=")) for rule in sorted(set(args.deny))]
    selected_tools = set(args.engine or ENGINES)
    wants_classes = bool(selected_tools - SOURCE_ENGINES) and not args.no_bytecode
    roots = class_roots(root, modules, args.classes) if not args.no_bytecode and (wants_classes or args.classes) else []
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
                        "project_id": fingerprint(root.as_posix()), "slice_root": args.slice_root,
                        "source_roots": sorted({contained(root, path).relative_to(root).as_posix()
                                                for path in args.source_root}),
                        "analysis_context": "whole-project", "excluded_paths": inventory["excluded_paths"]},
              "tools": [], "limitations": ["Source sets, framework and JDK targets are inferred from local files.",
                                           "Bytecode analysis uses existing class outputs. Verify their freshness with the native build.",
                                           "Kotlin import declarations are syntax evidence. They can be unused.",
                                           "Runtime wiring and application behavior require project-specific checks."]}
    with tempfile.TemporaryDirectory(prefix="analysis-", dir=cache) as directory:
        work = Path(directory)
        input_dir = work / "source"
        source_tools_selected = selected_tools & SOURCE_ENGINES
        staged = []
        if not java_issue and source_tools_selected:
            staged = sources if "pmd" in selected_tools else [p for p in sources if p.suffix == ".kt"]
            if staged:
                stage_sources(root, staged, input_dir)
        compiled, byte_hashes, generated = [], [], 0
        scan_classes = bool(roots and wants_classes and not java_issue)
        if scan_classes:
            compiled, byte_hashes, generated = stage_bytecode(roots, work / "bytecode", root,
                                                             "Android" in inventory["framework_hints"])
        stale_bytecode = bool(byte_hashes and sources and max(p.stat().st_mtime_ns for p in sources) >
                              max((root / name).stat().st_mtime_ns for name, _ in byte_hashes))
        if stale_bytecode:
            report["limitations"].append("Some sources are newer than the newest compiled class. Bytecode may be stale.")
        inventory["bytecode_inspected"] = scan_classes
        inventory["compiled_classes"] = len(byte_hashes)
        inventory["generated_bytecode_names_excluded"] = generated
        inputs = {"source": input_dir, "class_roots": compiled}
        staged_set = set(staged)
        # Preserve a source fingerprint for provenance even for bytecode-only reports.
        source_hashes = [(p.relative_to(root).as_posix(),
                          hash_file(input_dir / p.relative_to(root) if p in staged_set else p)) for p in sources]
        build_hashes = [(path.relative_to(root).as_posix(), hash_file(path)) for path in build_paths]
        report["fingerprint"] = fingerprint([source_hashes, byte_hashes, build_hashes])
        inventory["source_fingerprint"] = fingerprint(source_hashes)
        runtime_id = runtime_identity(java, runtime) if not java_issue else None
        results = {}
        for engine in ENGINES:
            adapter = backend(engine)
            engine_version = version(engine, adapter)
            identity = identities[engine]
            row = {"engine": engine, "version": engine_version, "status": "skipped",
                   "configuration_provenance": identity["provenance"],
                   "configuration_files": identity["files"],
                   "configuration_unresolved": identity["unresolved"]}
            report["tools"].append(row)
            class_input = roots if java_issue and wants_classes else byte_hashes
            reason = ("Excluded by --engine." if engine not in selected_tools
                      else required_input(engine, languages, class_input))
            if reason or java_issue:
                row["reason"] = reason or java_issue
                if not reason:
                    row["status"] = "unavailable"
                continue
            params = {"engine": engine, "version": engine_version, "java": runtime,
                      "runtime_id": runtime_id, "adapter_fingerprint": adapter_fingerprint(engine, adapter),
                      "config": identity}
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
            result_key = fingerprint([params, data, build_hashes, report["scope"]["project_id"],
                                      inventory["excluded_paths"], report["scope"]["source_roots"]])
            result_path = cache / "results" / engine / f"{result_key}.json"
            # A project ruleset can reference additional files outside the top-level config.
            cacheable = not configs.get(engine)
            tool_work = work / engine
            tool_work.mkdir()
            try:
                if cacheable and not args.fresh and result_path.is_file():
                    captured = cached_result(result_path, result_key, engine)
                    row["analysis_cache_hit"] = True
                else:
                    captured, dependency_hit = launch(engine, adapter, java, args, cache, inputs,
                                                      tool_work, languages, configs)
                    row.update(analysis_cache_hit=False, dependency_cache_hit=dependency_hit)
                    if cacheable and not captured.get("incomplete"):
                        write_json(result_path, {"key": result_key, "checksum": fingerprint(captured),
                                                 "result": captured})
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
        inventory.update(input_inventory(root, sources, source_hashes, byte_hashes, scan_classes))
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
    add_query(commands)
    inventory = commands.add_parser("inventory", help="Inspect one production source subtree without Java")
    inventory.add_argument("project", type=Path)
    inventory.add_argument("--under", required=True, help="Project-relative file or directory")
    inventory.add_argument("--source-root", action="append", default=[])
    inventory.add_argument("--exclude", action="append", default=[])
    inventory.add_argument("--limit", type=int, default=25)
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
    for name in dict.fromkeys(args.engine or ENGINES):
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
        if args.command == "query":
            print(json.dumps(query(read_json(args.report), args), ensure_ascii=True, sort_keys=True))
            return 0
        root = args.project.resolve(strict=True)
        if args.command == "inventory":
            if not root.is_dir():
                raise ValueError("Specify a project directory.")
            print(json.dumps(inventory_view(root, args), ensure_ascii=True, sort_keys=True))
            return 0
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
