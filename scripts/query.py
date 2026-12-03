"""Bounded read-only projections of an existing report. Never launch analyzers."""

from collections import defaultdict, deque
import json
from pathlib import Path

from reports import GraphConsistencyError, BYTECODE, class_edges, package_cycles, producers

VIEWS = ("incoming", "outgoing", "path", "cycles", "members", "fields", "hotspots")


MAX_ROW_BYTES = 64 * 1024
FIELDS = {
    "members": ("origin", "target", "caller", "operation", "member", "line"),
    "fields": ("origin", "target", "field", "access", "line"),
    "hotspots": ("symbol", "fan_in", "fan_out", "file"),
}


def add_query(commands):
    cmd = commands.add_parser("query", help="Read a bounded projection of a saved schema-1 report")
    cmd.add_argument("report", type=Path)
    cmd.add_argument("view", choices=VIEWS)
    cmd.add_argument("--symbol", help="Exact JVM class name, or exact package for cycles")
    cmd.add_argument("--to", help="Target class for path")
    cmd.add_argument("--limit", type=int, default=25, help="Maximum rows or path edges (1-200)")


def shortest_path(edges, start, end):
    """BFS over observed class dependencies with deterministic tie breaking."""
    outgoing = defaultdict(list)
    for edge in edges:
        outgoing[edge["origin"]].append(edge)
    pending = deque([start])
    previous = {start: None}
    while pending:
        node = pending.popleft()
        for edge in sorted(outgoing[node], key=lambda e: e["target"]):
            target = edge["target"]
            if target in previous:
                continue
            previous[target] = edge
            if target == end:
                path = []
                while target != start:
                    step = previous[target]
                    path.append(step)
                    target = step["origin"]
                return path[::-1]
            pending.append(target)
    return []


def bounded_rows(rows, view, limit):
    """Do not echo unknown fields or split a path edge or method signature."""
    keys = FIELDS.get(view, ("component", "package") if view == "cycles" else ("origin", "target", "sources"))
    result = []
    remaining = MAX_ROW_BYTES - 2
    for row in rows[:limit]:
        output = {key: row[key] for key in keys}
        remaining -= len(json.dumps(output, ensure_ascii=True)) + 2
        if remaining < 0:
            break
        result.append(output)
    return result


def query(report, args):
    tools = producers(report)
    view, symbol = args.view, args.symbol
    if not 1 <= args.limit <= 200:
        raise ValueError("Limit must be between 1 and 200.")
    if not symbol and view not in ("cycles", "hotspots"):
        raise ValueError("Supply an exact --symbol for this view.")
    if (view == "path" and (not args.to or args.to == symbol)) or (view != "path" and args.to is not None):
        raise ValueError("Use --to only with path and choose a different target.")
    graph = report.get("graph")
    scope = report.get("scope")
    if not isinstance(graph, dict) or not isinstance(scope, dict):
        raise ValueError("Missing graph or scope.")
    engines = {"members": {"jqassistant"}, "fields": {"archunit"}}.get(view, BYTECODE)
    status = {name: tools.get(name, {}).get("status", "missing") for name in sorted(engines)}
    available = {name for name, state in status.items() if state in ("completed", "partial")}
    sampled = False
    inconsistent = False
    if view in ("incoming", "outgoing", "path"):
        edges = class_edges(graph, available)
        if view == "path":
            rows = shortest_path(edges, symbol, args.to)
        else:
            key = "target" if view == "incoming" else "origin"
            rows = sorted((e for e in edges if e[key] == symbol), key=lambda e: (e["origin"], e["target"]))
    elif view == "cycles":
        try:
            cycles = package_cycles(graph, scope.get("slice_root"), available)
        except GraphConsistencyError:
            inconsistent = True
            cycles = package_cycles(graph, scope.get("slice_root"), available, validate=False)
        rows = [{"component": i, "package": name} for i, group in enumerate(cycles)
                if not symbol or symbol in group for name in group]
    else:
        field = {"members": "member_edges", "fields": "field_accesses", "hotspots": "hotspots"}[view]
        entries = graph.get(field)
        if not isinstance(entries, list) or not all(
                isinstance(row, dict) and all(k in row and isinstance(row[k], (str, int, type(None)))
                                              for k in FIELDS[view]) for row in entries):
            raise ValueError("Missing or invalid graph records.")
        if view == "hotspots":
            rows = sorted((r for r in entries if not symbol or r["symbol"] == symbol),
                          key=lambda r: (-r["fan_in"] - r["fan_out"], r["symbol"]))
        else:
            sampled = view == "members" and graph.get("member_edges_truncated") is not False
            rows = sorted((r for r in entries if symbol in (r["origin"], r["target"])),
                          key=lambda r: tuple(str(r[k]) for k in FIELDS[view]))
    if rows and not available:
        raise ValueError("Graph records lack an available producer.")
    metadata = {"fingerprint": report.get("fingerprint"), "slice_root": scope.get("slice_root"),
                "project_id": scope.get("project_id"), "analysis_context": scope.get("analysis_context")}
    if any(v is not None and (not isinstance(v, str) or len(v) > 512) for v in metadata.values()):
        raise ValueError("Invalid report metadata.")
    if not isinstance(scope.get("focused"), bool) or not isinstance(scope.get("excluded_paths"), list):
        raise ValueError("Invalid report scope.")
    incomplete = (inconsistent or sampled or not metadata["fingerprint"] or not metadata["project_id"]
                  or metadata["analysis_context"] != "whole-project"
                  or any(state in {"partial", "failed", "unavailable"} for state in status.values())
                  or report.get("project", {}).get("compiled_inventory_provenance") == "unverified"
                  or any(tools[name].get("configuration_provenance") == "unverified"
                         or not tools[name].get("configuration") or not tools[name].get("version")
                         or not isinstance(tools[name].get("coverage"), list) for name in available))
    coverage = "unavailable" if not available else "partial" if incomplete else "observed"
    output = bounded_rows(rows, view, args.limit)
    return {"view": view, "rows": output, "matched": len(rows),
            "truncated": len(rows) > len(output), "source_truncated": sampled,
            "coverage": coverage, "producers": status, **metadata,
            "excluded_count": len(scope["excluded_paths"]), "findings_filtered": scope["focused"],
            "freshness": "unverified"}
