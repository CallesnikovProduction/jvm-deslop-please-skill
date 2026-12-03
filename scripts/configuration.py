"""Fingerprint effective local configurations and record compiled input coverage."""

from collections import defaultdict
import re
import xml.etree.ElementTree as ET

from project import PACKAGE
from tooling import hash_file


def configuration_identity(engine, config, root):
    files, unresolved, visited = {}, set(), set()

    def visit(path):
        path = path.resolve()
        if path in visited:
            return
        visited.add(path)
        label = path.relative_to(root).as_posix() if path.is_relative_to(root) else path.as_posix()
        try:
            files[label] = hash_file(path)
            content = path.read_text(encoding="utf-8-sig")
        except (OSError, UnicodeError):
            unresolved.add(label)
            return
        if "${" in content or "<!DOCTYPE" in content or "<!ENTITY" in content:
            unresolved.add(label + ": dynamic or external configuration")
        if engine != "pmd":
            # Project YAML can carry plugin-specific external resources. We do not
            # claim complete effective provenance without resolving that grammar.
            unresolved.add(label + ": project YAML provenance is not established")
            return
        try:
            document = ET.fromstring(content)
        except ET.ParseError:
            unresolved.add(label + ": unparsed ruleset")
            return
        if document.tag.rsplit("}", 1)[-1] != "ruleset":
            unresolved.add(label + ": unsupported ruleset root")
        for rule in document.iter():
            kind = rule.tag.rsplit("}", 1)[-1]
            if kind == "property":
                value = rule.get("value")
                if value is None:
                    value = "".join(rule.itertext()).strip()
                if not re.fullmatch(r"(?i:true|false)|[-+]?\d+(?:\.\d+)?", value):
                    unresolved.add(label + ": unresolved property " + rule.get("name", ""))
                    try:
                        candidate = (path.parent / value).resolve()
                        if value and candidate.is_file():
                            dependency = candidate.relative_to(root).as_posix() if candidate.is_relative_to(root) else candidate.as_posix()
                            files[dependency] = hash_file(candidate)
                    except (OSError, ValueError):
                        pass
            if kind != "rule":
                continue
            implementation = rule.get("class", "")
            if implementation and not implementation.startswith("net.sourceforge.pmd."):
                unresolved.add(label + ": custom rule implementation " + implementation)
            ref = rule.get("ref")
            if not ref:
                continue
            match = re.fullmatch(r"(.+?\.xml)(?:/[^/]+)?", ref)
            if not match or "${" in ref or "://" in ref:
                unresolved.add(label + ": " + ref)
                continue
            target = match.group(1)
            candidate = (path.parent / target).resolve()
            if candidate.is_file():
                visit(candidate)
            elif re.fullmatch(r"(?:category|rulesets)/[A-Za-z0-9_/-]+\.xml", target):
                # These are analyzer distribution resources, pinned by its version.
                continue
            else:
                unresolved.add(label + ": " + ref)

    if config:
        visit(config)
    return {"provenance": "unverified" if unresolved else "complete",
            "files": [{"path": name, "sha256": digest} for name, digest in sorted(files.items())],
            "unresolved": sorted(unresolved)}


def class_identity(path):
    """Read JVM identity and SourceFile without loading or executing the class."""
    data = memoryview(path.read_bytes())
    offset = 0

    def take(size):
        nonlocal offset
        if size < 0 or offset + size > len(data):
            raise ValueError("Truncated class file")
        result = data[offset:offset + size]
        offset += size
        return result

    def number(size):
        return int.from_bytes(take(size), "big")

    if number(4) != 0xCAFEBABE:
        raise ValueError("Invalid class file")
    take(4)
    pool = [None] * number(2)
    index = 1
    while index < len(pool):
        tag = number(1)
        if tag == 1:
            # JVM modified UTF-8 encodes NUL and supplementary characters specially.
            value = bytes(take(number(2))).replace(b"\xc0\x80", b"\x00").decode("utf-8", errors="surrogatepass")
            pool[index] = value.encode("utf-16", errors="surrogatepass").decode("utf-16")
        elif tag in (7, 8, 16, 19, 20):
            pool[index] = number(2)
        elif tag in (3, 4, 9, 10, 11, 12, 17, 18):
            take(4)
        elif tag in (5, 6):
            take(8)
            index += 1
        elif tag == 15:
            take(3)
        else:
            raise ValueError("Unsupported class constant")
        index += 1
    take(2)
    name = pool[pool[number(2)]]
    if not isinstance(name, str):
        raise ValueError("Invalid class identity")
    take(2)
    take(number(2) * 2)

    def attributes():
        for _ in range(number(2)):
            label, size = pool[number(2)], number(4)
            yield label, take(size)

    for _ in range(2):
        for _ in range(number(2)):
            take(6)
            list(attributes())
    source = None
    for label, value in attributes():
        if label == "SourceFile":
            if len(value) != 2:
                raise ValueError("Invalid SourceFile attribute")
            source = pool[int.from_bytes(value, "big")]
            if not isinstance(source, str):
                raise ValueError("Invalid SourceFile name")
    return name.replace("/", "."), source


def input_inventory(root, sources, source_hashes, byte_hashes, inspected):
    source_index, rows = defaultdict(list), []
    hashes = dict(source_hashes)
    for path in sources:
        with path.open("r", encoding="utf-8", errors="replace") as stream:
            text = stream.read(65536)
        package = PACKAGE.search(text)
        source_index[(package.group(1) if package else "", path.name)].append(path.relative_to(root).as_posix())
    complete = inspected and all(hash_file(root / path) == digest for path, digest in source_hashes)
    seen = set()
    for path, digest in byte_hashes:
        try:
            compiled = root / path
            if hash_file(compiled) != digest:
                raise ValueError("Compiled input changed after staging")
            name, basename = class_identity(compiled)
            if name in seen:
                complete = False
            seen.add(name)
        except (ValueError, OSError, UnicodeError, IndexError, TypeError):
            complete = False
            # An unreadable identity must never be used to prove class removal.
            name, basename = None, None
        matches = source_index[(name.rpartition(".")[0], basename)] if name and basename else []
        source = {"path": matches[0], "sha256": hashes[matches[0]]} if len(matches) == 1 else None
        rows.append({"class": name, "path": path, "sha256": digest, "source": source})
    return {"source_inventory": [{"path": path, "sha256": digest} for path, digest in source_hashes],
            "compiled_inventory": rows,
            "compiled_inventory_provenance": "complete" if complete else "unverified"}


def coverage_comparable(baseline, current):
    """Decline disappearance evidence when a still-owned source loses compiled output."""
    if not isinstance(baseline, dict) or not isinstance(current, dict):
        return False
    old, new = baseline.get("project", {}), current.get("project", {})
    if not isinstance(old, dict) or not isinstance(new, dict):
        return False
    if any(project.get("compiled_inventory_provenance") != "complete" or
           not isinstance(project.get("compiled_inventory"), list) or
           not isinstance(project.get("source_inventory"), list) for project in (old, new)):
        return False
    def valid(project):
        sources, classes = project["source_inventory"], project["compiled_inventory"]
        def text(value):
            return isinstance(value, str) and bool(value)
        def source(row):
            return isinstance(row, dict) and text(row.get("path")) and text(row.get("sha256"))
        if not all(source(row) for row in sources):
            return False
        if len({row["path"] for row in sources}) != len(sources):
            return False
        by_path = {row["path"]: row["sha256"] for row in sources}
        for row in classes:
            if not source(row) or not text(row.get("class")):
                return False
            owner = row.get("source")
            if owner is not None and (not source(owner) or by_path.get(owner["path"]) != owner["sha256"]):
                return False
        return len({row["class"] for row in classes}) == len(classes)

    if not valid(old) or not valid(new):
        return False
    old_classes = {row["class"]: row for row in old["compiled_inventory"]}
    new_classes = {row["class"]: row for row in new["compiled_inventory"]}
    current_sources = {row["path"]: row["sha256"] for row in new["source_inventory"]}
    for name in old_classes.keys() - new_classes.keys():
        source = old_classes[name].get("source")
        if not source:
            return False
        if source["path"] not in current_sources:
            continue
        # A source edit alone does not prove that missing output was intentional.
        # A fresh replacement type from that edited source does support a rename.
        if current_sources[source["path"]] != source["sha256"] and any(
                row.get("source", {}).get("path") == source["path"]
                for name, row in new_classes.items() if name not in old_classes and row.get("source")):
            continue
        return False
    return True
