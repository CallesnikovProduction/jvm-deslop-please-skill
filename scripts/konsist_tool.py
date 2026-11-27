"""Extract explicit Kotlin imports and top-level declarations with Konsist."""

import base64
from pathlib import Path

from tooling import maven_jars, run

VERSION = "0.18.1"
PROBE = Path(__file__).resolve().parents[1] / "assets" / "KonsistProbe.java"


def provision(cache, java, timeout, offline):
    return maven_jars(
        cache, java, f"konsist-{VERSION}",
        [("com.lemonappdev", "konsist", VERSION)], offline, timeout,
    )


def analyze(tool, java, inputs, work, timeout):
    table = work / "konsist.tsv"
    result = run(
        [str(java), "-Dfile.encoding=UTF-8", "-cp", str(tool / "*"),
         str(PROBE), str(inputs), str(table)],
        work, timeout,
    )
    if result.returncode or not table.is_file():
        raise RuntimeError("Konsist could not parse the staged Kotlin sources (requires JDK 17+)")

    imports = set()
    import_locations = {}
    declarations = []
    packages = {}
    for row in table.read_text(encoding="utf-8").splitlines():
        kind, *encoded = row.split("\t")
        values = [base64.b64decode(value, validate=True).decode("utf-8") for value in encoded]
        if kind == "package":
            path, package = values
            packages[path] = package
        elif kind == "import":
            path, target, line = values
            imports.add((path, target))
            if int(line) > 0:
                targets = import_locations.setdefault(path, {})
                targets[target] = min(targets.get(target, int(line)), int(line))
        elif kind == "declaration":
            path, name, declaration_kind, visibility, line = values
            declarations.append({
                "file": path, "name": name, "kind": declaration_kind,
                "visibility": visibility, "line": int(line) or None,
            })
        else:
            raise RuntimeError("Konsist probe emitted an unknown record")
    expected = {path.relative_to(inputs).as_posix() for path in inputs.rglob("*.kt") if path.is_file()}
    if not packages or packages.keys() != expected:
        raise RuntimeError("Konsist did not cover all staged Kotlin sources")
    return {
        "edges": [],
        "imports": [list(imported) for imported in sorted(imports)],
        "import_locations": {path: dict(sorted(targets.items())) for path, targets in sorted(import_locations.items())},
        "packages": dict(sorted(packages.items())),
        "declarations": sorted(declarations, key=lambda decl: (
            decl["file"], decl["line"] or 0, decl["kind"], decl["name"],
        )),
        "findings": [],
    }
