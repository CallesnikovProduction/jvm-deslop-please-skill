"""Run ArchUnit on staged JVM bytecode without loading project classes."""

import base64
from pathlib import Path

from tooling import maven_jars, run

VERSION = "1.4.2"
PROBE = Path(__file__).resolve().parents[1] / "assets" / "ArchUnitProbe.java"


def provision(cache, java, timeout, offline):
    return maven_jars(
        cache, java, f"archunit-{VERSION}",
        [("com.tngtech.archunit", "archunit", VERSION)], offline, timeout,
    )


def analyze(tool, java, inputs, work, timeout):
    manifest = work / "archunit-roots.txt"
    table = work / "archunit.tsv"
    manifest.write_bytes(b"".join(base64.b64encode(str(root).encode("utf-8")) + b"\n" for root in inputs))
    result = run(
        [str(java), "-Dfile.encoding=UTF-8", "-cp", str(tool / "*"),
         str(PROBE), str(manifest), str(table)],
        work, timeout,
    )
    if result.returncode or not table.is_file():
        raise RuntimeError("ArchUnit could not import the staged classes (requires JDK 17+ and supported bytecode)")

    edges = []
    edge_locations = {}
    locations = {}
    fields = []
    for row in table.read_text(encoding="utf-8").splitlines():
        kind, *encoded = row.split("\t")
        values = [base64.b64decode(value, validate=True).decode("utf-8") for value in encoded]
        if kind == "type":
            name, source = values
            locations[name] = source
        elif kind == "edge":
            origin, target, line = values
            edges.append([origin, target])
            if int(line) > 0:
                edge_locations.setdefault(origin, {})[target] = int(line)
        elif kind == "field":
            origin, target, field, access, line = values
            fields.append({
                "origin": origin, "target": target, "field": field,
                "access": access, "line": int(line) or None,
            })
        else:
            raise RuntimeError("ArchUnit probe emitted an unknown record")

    # ArchUnit may log and continue when it cannot import individual class files.
    # Decline to give a clean result for incomplete or duplicate inputs.
    class_count = sum(
        1 for root in inputs for path in root.rglob("*.class") if path.name != "module-info.class"
    )
    if not locations or len(locations) != class_count:
        raise RuntimeError("ArchUnit import coverage is incomplete or inputs contain duplicate JVM class names")
    return {
        "edges": sorted(edges),
        "edge_locations": {origin: dict(sorted(targets.items())) for origin, targets in sorted(edge_locations.items())},
        "locations": dict(sorted(locations.items())),
        "field_accesses": sorted(fields, key=lambda field: (
            field["origin"], field["target"], field["field"], field["access"], field["line"] or 0,
        )),
        "findings": [],
    }
