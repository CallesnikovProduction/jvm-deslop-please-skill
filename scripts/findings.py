"""Consolidate analyzer evidence and derive checks over observed dependency edges."""

import hashlib
import json
from collections import Counter, defaultdict

from project import PACKAGE, in_scope

SEVERITY = {"MODULE_CYCLE": "medium", "BOUNDARY_VIOLATION": "medium"}
ACTIONS = {
    "MODULE_CYCLE": ("Packages depend on each other in the inspected scope.", "Identify the owner of the shared policy and remove the dependency that crosses ownership."),
    "BOUNDARY_VIOLATION": ("An observed dependency crosses the supplied architectural boundary.", "Trace callers and restore the supplied dependency direction at the nearest stable boundary."),
    "DUPLICATION": ("Identical token sequences may make a shared change easy to miss.", "Compare invariants and co-change history before extracting shared behavior."),
    "DEAD_CODE": ("A low apparent use count can hide a reflective or framework entry point.", "Check registration, serialization, generated callers and external consumers before removal."),
    "GOD_CLASS": ("Size and coupling warrant checking how many responsibilities change independently.", "Trace distinct callers and state ownership before moving behavior."),
    "TANGLE": ("Coupling warrants checking who owns each decision and state transition.", "Inspect representative dependency chains and coordinated changes."),
    "DEPENDENCY_HOTSPOT": ("A high degree may be intentional for a stable API or composition root.", "Inspect direction, volatility and representative edges."),
    "EXCESSIVE_COMPLEXITY": ("Branching or code size can obscure an invariant or error path.", "Trace control flow and tests. Simplify only where the behavior becomes clearer."),
}


def stable(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def fingerprint(value):
    return hashlib.sha256(stable(value).encode("utf-8")).hexdigest()


def components(edges):
    """Iterative Kosaraju traversal, including dependency targets without outgoing edges."""
    forward, reverse = defaultdict(set), defaultdict(set)
    for left, right in sorted(edges):
        forward[left].add(right)
        reverse[right].add(left)
    nodes = sorted(forward.keys() | reverse.keys())
    finished, visited = [], set()
    for root in nodes:
        if root in visited:
            continue
        visited.add(root)
        stack = [(root, iter(sorted(forward[root])))]
        while stack:
            node, neighbors = stack[-1]
            other = next(neighbors, None)
            if other is None:
                finished.append(node)
                stack.pop()
            elif other not in visited:
                visited.add(other)
                stack.append((other, iter(sorted(forward[other]))))
    visited.clear()
    for root in reversed(finished):
        if root in visited:
            continue
        cluster, pending = {root}, [root]
        visited.add(root)
        while pending:
            new = reverse[pending.pop()] - visited
            cluster.update(new)
            visited.update(new)
            pending.extend(new)
        if len(cluster) > 1:
            yield tuple(sorted(cluster))


def starts(name, package):
    return name == package or name.startswith(package + ".")


def dependency_group(name, slice_root=None):
    """One grouping contract for collection, comparison and saved-report queries."""
    if slice_root is not None and not isinstance(slice_root, str):
        raise ValueError("Invalid package slice grouping.")
    package = name.rpartition(".")[0]
    if not slice_root:
        return package
    if package.startswith(slice_root + "."):
        return slice_root + "." + package[len(slice_root) + 1:].split(".", 1)[0]
    return ""


def bytecode_graph(results, root, sources, source_packages, slice_root, denies):
    class_locations = defaultdict(list)
    for path in sources if ("archunit" in results or "jqassistant" in results) else ():
        relative = path.relative_to(root).as_posix()
        package = source_packages.get(relative)
        if package is None:
            with path.open("r", encoding="utf-8", errors="replace") as stream:
                match = PACKAGE.search(stream.read(65536))
            package = match.group(1) if match else ""
        class_locations[(package, path.name)].append(relative)

    archunit = results.get("archunit", {})
    jqassistant = results.get("jqassistant", {})
    konsist = results.get("konsist", {})
    archunit_locations = archunit.get("locations", {})
    archunit_lines = archunit.get("edge_locations", {})
    java_edges = defaultdict(set)
    for tool in ("archunit", "jqassistant"):
        for left, right in results.get(tool, {}).get("edges", []):
            if left != right:
                java_edges[(left, right)].add(tool)
    nodes = sorted({name for edge in java_edges for name in edge} | set(archunit_locations))

    def location(name, basename=None):
        package, _, simple = name.rpartition(".")
        bare = simple.split("$", 1)[0]
        names = [basename] if basename else [f"{bare}.java", f"{bare}.kt"]
        found = {item for filename in names for item in class_locations[(package, filename)]}
        return {"file": next(iter(found)) if len(found) == 1 else None, "line": None, "symbol": name}

    locations = {name: location(name, archunit_locations.get(name)) for name in nodes}

    groups = defaultdict(list)
    for left, right in sorted(java_edges):
        left_group, right_group = dependency_group(left, slice_root), dependency_group(right, slice_root)
        if left_group and right_group and left_group != right_group:
            groups[(left_group, right_group)].append((left, right))

    def graph_finding(category, identity, edges, confidence="deterministic"):
        symbols = sorted({name for edge in edges for name in edge})
        return {"category": category, "identity": identity, "confidence": confidence,
                "locations": [locations[name] for name in symbols],
                "evidence": [{"source": tool, "edge": list(edge), "rule": category}
                             for edge in edges for tool in sorted(java_edges[edge])]}

    findings = []
    for cluster in sorted(components(groups)):
        members = set(cluster)
        involved = [edge for key, edges in groups.items() if set(key) <= members for edge in edges]
        findings.append(graph_finding("MODULE_CYCLE", list(cluster), sorted(involved)))
    observed_boundaries = defaultdict(list)
    for left, right in sorted(java_edges):
        denied = sorted({(a, b) for a, b in denies if starts(left, a) and starts(right, b)})
        if denied:
            item = graph_finding("BOUNDARY_VIOLATION", [left, right], [(left, right)])
            origin = locations[left]
            line = archunit_lines.get(left, {}).get(right)
            if line is not None:
                item["locations"] = [{**point, "line": line} if point["symbol"] == left else point
                                     for point in item["locations"]]
            for evidence in item["evidence"]:
                evidence["boundary_rules"] = [list(rule) for rule in denied]
            if origin["file"]:
                observed_boundaries[(origin["file"], right)].append(item)
            findings.append(item)
    degree_in = Counter(right for _, right in java_edges)
    degree_out = Counter(left for left, _ in java_edges)
    hotspots = sorted(
        [{"symbol": name, "fan_in": degree_in[name], "fan_out": degree_out[name],
          "file": locations[name]["file"]} for name in nodes if degree_in[name] + degree_out[name] >= 10],
        key=lambda node: (-node["fan_in"] - node["fan_out"], node["symbol"]))
    ranked = {row["symbol"]: set() for row in hotspots[:20]}
    if ranked:
        for (left, right), tools in java_edges.items():
            for name in (left, right):
                if name in ranked:
                    ranked[name].update(tools)
    for hotspot in hotspots[:20]:
        findings.append({"category": "DEPENDENCY_HOTSPOT", "identity": hotspot["symbol"],
                         "confidence": "heuristic", "locations": [locations[hotspot["symbol"]]],
                         "evidence": [{"source": tool, "rule": "ObservedDegree", **hotspot}
                                      for tool in sorted(ranked[hotspot["symbol"]])]})
    imports = konsist.get("imports", [])
    for path, target in imports:
        package = source_packages.get(path, "")
        denied = sorted({(a, b) for a, b in denies if starts(package, a) and starts(target, b)})
        if denied:
            line = konsist.get("import_locations", {}).get(path, {}).get(target)
            evidence = {"source": "konsist", "rule": "DeclaredImport", "line": line,
                        "import": target, "boundary_rules": [list(rule) for rule in denied]}
            related = observed_boundaries[(path, target)]
            if len(related) == 1:
                related[0]["evidence"].append(evidence)
                continue
            findings.append({"category": "BOUNDARY_VIOLATION", "identity": [path, target],
                             "confidence": "heuristic", "locations": [{"file": path, "line": line}],
                             "evidence": [evidence]})
    graph = {"bytecode_edges": [{"origin": left, "target": right,
                                 "sources": sorted(java_edges[(left, right)])}
                                for left, right in sorted(java_edges)],
             "package_edges": [list(edge) for edge in sorted(groups)],
             "kotlin_imports": imports, "hotspots": hotspots,
             "field_accesses": archunit.get("field_accesses", []),
             "member_edges": jqassistant.get("member_edges", []),
             "member_edges_truncated": jqassistant.get("member_edges_truncated", False),
             "kotlin_declarations": konsist.get("declarations", [])}
    return graph, findings


def consolidate(raw, modules, scopes):
    merged = {}
    for item in raw:
        category = item["category"]
        locations = sorted(item["locations"], key=stable)
        if scopes and not any(in_scope(point.get("file"), scopes) for point in locations):
            continue
        identity = item.get("identity", locations)
        key = "JVM-" + fingerprint([category, identity])[:16]
        related = {module for point in locations if point.get("file")
                   for module in modules if in_scope(point["file"], [module])}
        entry = merged.setdefault(key, {
            "id": key, "category": category, "severity": SEVERITY.get(category, "low"),
            "confidence": item["confidence"], "locations": locations, "modules": sorted(related) or ["."],
            "evidence": [], "consequence": ACTIONS[category][0], "proposed_fix": ACTIONS[category][1],
            "verification": "observed" if item["confidence"] == "deterministic" else "needs_review",
        })
        entry["evidence"].extend(item.get("evidence") or [{"source": item["source"], "rule": item["rule"]}])
    for entry in merged.values():
        entry["evidence"] = [json.loads(value) for value in sorted(set(map(stable, entry["evidence"])))]
    return sorted(merged.values(), key=lambda x: (x["confidence"] != "deterministic", x["category"], x["id"]))
