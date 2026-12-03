"""Atomic report I/O, JUnit observations and schema-1 evidence comparison."""

from collections import Counter
import json
from pathlib import Path
import tempfile
import time
import xml.etree.ElementTree as ET

from findings import components, dependency_group
from configuration import coverage_comparable
from project import contained, paths_under
from source_tools import local_name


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
        # Concurrent Windows readers or replacers can briefly hold a sharing lock.
        for delay in (0.01, 0.03, 0.09, None):
            try:
                temp.replace(path)
                break
            except PermissionError as error:
                if delay is None or getattr(error, "winerror", None) not in (5, 32):
                    raise
                time.sleep(delay)
    finally:
        temp.unlink(missing_ok=True)


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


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
        if local_name(doc) not in ("testsuite", "testsuites"):
            raise ValueError("Unsupported JUnit XML report root.")
        for suite in doc.iter():
            if local_name(suite) == "testcase":
                total["tests"] += 1
                for kind in ("failure", "error", "skipped"):
                    total[{"failure": "failures", "error": "errors", "skipped": "skipped"}[kind]] += sum(
                        local_name(result) == kind for result in suite)
    status = ("not_supplied" if not reports else "failed" if total["failures"] or total["errors"] else
              "missing" if missing or not total["tests"] else "all_skipped"
              if total["tests"] <= total["skipped"] else "passed")
    return {"status": status, **total, "report_count": len(paths)}


BYTECODE = {"archunit", "jqassistant"}
STATUSES = {"completed", "skipped", "partial", "failed", "unavailable"}


def producers(report):
    if not isinstance(report, dict) or report.get("schema") != 1 or not isinstance(report.get("tools"), list):
        raise ValueError("Expected a schema-1 analysis report with producer statuses.")
    tools = {}
    for row in report["tools"]:
        if (not isinstance(row, dict) or not isinstance(row.get("engine"), str)
                or row["engine"] in tools or row.get("status") not in STATUSES):
            raise ValueError("Invalid or duplicate analyzer status.")
        tools[row["engine"]] = row
    return tools


def findings_by_id(report):
    rows = report.get("findings")
    if not isinstance(rows, list):
        raise ValueError("Expected a findings array.")
    result = {}
    for item in rows:
        if (not isinstance(item, dict) or not isinstance(item.get("id"), str)
                or not item["id"] or item["id"] in result or not isinstance(item.get("evidence"), list)):
            raise ValueError("Invalid finding or duplicate finding ID.")
        result[item["id"]] = item
    return result


def class_edges(graph, available=None):
    rows = graph.get("bytecode_edges")
    if not isinstance(rows, list):
        raise ValueError("No bytecode edge list in this report.")
    for row in rows:
        if (not isinstance(row, dict) or not all(isinstance(row.get(k), str) and row[k] for k in ("origin", "target"))
                or not isinstance(row.get("sources"), list) or not row["sources"]
                or not all(isinstance(source, str) for source in row["sources"])
                or len(set(row["sources"])) != len(row["sources"]) or not set(row["sources"]) <= BYTECODE):
            raise ValueError("Invalid bytecode edge or provenance.")
        if available is not None and not set(row["sources"]) <= available:
            raise GraphConsistencyError("Edge has no matching producer evidence.")
        yield row


class GraphConsistencyError(ValueError):
    """Derived graph evidence is missing or contradicts canonical observations."""


def package_cycles(graph, slice_root=None, available=None, validate=True):
    """Bytecode is canonical; reject contradictory derived package projections."""
    if not isinstance(graph, dict):
        raise GraphConsistencyError("Missing graph.")
    pairs = graph.get("package_edges")
    if validate and (not isinstance(pairs, list) or not all(
            isinstance(p, list) and len(p) == 2 and all(isinstance(v, str) and v for v in p) for p in pairs)):
        raise GraphConsistencyError("Missing or invalid package edges.")
    rows = list(class_edges(graph, available))
    canonical = set()
    for row in rows:
        left = dependency_group(row["origin"], slice_root)
        right = dependency_group(row["target"], slice_root)
        if left and right and left != right:
            canonical.add((left, right))
    if validate and set(map(tuple, pairs)) != canonical:
        raise GraphConsistencyError("Package edges contradict canonical bytecode observations.")
    return sorted(components(canonical))


def compare(baseline, current):
    """Compare observations only where the same producers could have seen them."""
    old_tools, new_tools = producers(baseline), producers(current)
    old, new = findings_by_id(baseline), findings_by_id(current)
    scope = baseline.get("scope")
    same_scope = (isinstance(scope, dict) and scope == current.get("scope")
                  and scope.get("analysis_context") == "whole-project"
                  and isinstance(scope.get("focused"), bool)
                  and all(isinstance(scope.get(k), list) for k in ("paths", "excluded_paths", "source_roots"))
                  and bool(scope.get("project_id"))
                  and all(r.get("fingerprint") for r in (baseline, current)))
    comparable = set()
    for name in old_tools.keys() & new_tools.keys():
        left, right = old_tools[name], new_tools[name]
        if (same_scope and left["status"] == right["status"] == "completed"
                and all(left.get(k) and left[k] == right.get(k) for k in ("version", "configuration"))
                and isinstance(left.get("coverage"), list) and left["coverage"] == right.get("coverage")
                and all(tool.get("configuration_provenance") != "unverified"
                        and (not tool.get("project_config") or tool.get("configuration_provenance") == "complete")
                        for tool in (left, right))):
            comparable.add(name)

    graphs = [report.get("graph") or {} for report in (baseline, current)]
    if not all(isinstance(g, dict) and isinstance(g.get("bytecode_edges"), list) for g in graphs):
        comparable -= BYTECODE
    if not all(isinstance(g, dict) and isinstance(g.get("kotlin_imports"), list)
               and all(isinstance(row, list) and len(row) == 2
                       and all(isinstance(v, str) and v for v in row) for row in g["kotlin_imports"])
               for g in graphs):
        comparable.discard("konsist")
    try:
        for graph, tools in zip(graphs, (old_tools, new_tools)):
            if not isinstance(graph, dict) or not isinstance(graph.get("bytecode_edges"), list):
                raise GraphConsistencyError("Missing bytecode observations.")
            available = {name for name, tool in tools.items() if tool["status"] in {"completed", "partial"}}
            package_cycles(graph, scope.get("slice_root") if isinstance(scope, dict) else None, available)
    except GraphConsistencyError:
        comparable -= BYTECODE
    if not coverage_comparable(baseline, current):
        comparable -= BYTECODE
    bytecode_tools = comparable & BYTECODE

    def edges(graph):
        if not bytecode_tools:
            return set()
        return {(row["origin"], row["target"]) for row in class_edges(graph)
                if bytecode_tools.intersection(row["sources"])}

    before, after = map(edges, graphs)
    # Filtering, regrouping and evidence consolidation can change IDs without removing the cause.
    imports = [set(map(tuple, g["kotlin_imports"])) if "konsist" in comparable else set() for g in graphs]
    cycle_members = {}

    def observable(item, other, other_edges):
        evidence = item["evidence"]
        sources = {"pmd" if row["source"] == "cpd" else row["source"] for row in evidence}
        if not sources or not sources <= comparable:
            return False
        category = item.get("category")
        if category == "DEPENDENCY_HOTSPOT":
            # A rank change in the top 20 cannot demonstrate a fix.
            return all(isinstance(g.get("hotspots"), list) and len(g["hotspots"]) <= 20 for g in graphs)
        if category == "BOUNDARY_VIOLATION":
            for row in evidence:
                if row["source"] in BYTECODE and (not row.get("edge") or tuple(row["edge"]) in other_edges):
                    return False
                if row["source"] == "konsist":
                    files = [loc["file"] for loc in item.get("locations", []) if loc.get("file")]
                    if not files or not row.get("import") or any((f, row["import"]) in imports[other] for f in files):
                        return False
        if category == "MODULE_CYCLE":
            if not all("package_edges" in g for g in graphs):
                return False
            if other not in cycle_members:
                cycle_members[other] = {p: i for i, group in enumerate(package_cycles(graphs[other], scope.get("slice_root"))) for p in group}
            # The original packages can still be mutually reachable via different intermediate edges.
            prefix = scope.get("slice_root")
            packages = set()
            for row in evidence:
                for name in row.get("edge", []):
                    package = name.rpartition(".")[0]
                    if prefix and package.startswith(prefix + "."):
                        package = prefix + "." + package[len(prefix) + 1:].split(".")[0]
                    packages.add(package)
            surviving = [cycle_members[other][p] for p in packages if p in cycle_members[other]]
            return len(packages) >= 2 and len(surviving) == len(set(surviving))
        return True

    common = old.keys() & new.keys()
    resolved = sorted(key for key in old.keys() - new.keys() if old[key].get("confidence") == "deterministic" and observable(old[key], 1, after))
    added = sorted(key for key in new.keys() - old.keys() if observable(new[key], 0, before))
    edge_delta = {"status": "comparable" if bytecode_tools else "unverified",
                  "engines": sorted(bytecode_tools),
                  "added": [list(edge) for edge in sorted(after - before)],
                  "removed": [list(edge) for edge in sorted(before - after)],
                  "remaining_count": len(before & after)}
    return {"new": added, "resolved": resolved, "remaining": sorted(common),
            "unverified": sorted((old.keys() | new.keys()) - common - set(resolved) - set(added)),
            "comparable_engines": sorted(comparable), "dependency_edges": edge_delta}
