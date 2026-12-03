"""Offline regressions for effective configuration and compiled coverage provenance."""

import copy
import json
from pathlib import Path
import struct
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import configuration as cfg
import jvm_deslop as cli
from findings import fingerprint
from tooling import hash_file


def class_bytes(name, source):
    """Minimal class-file structures for the metadata reader, not executable fixtures."""
    def utf(value):
        data = value.encode("utf-8")
        return b"\x01" + struct.pack(">H", len(data)) + data
    pool = utf(name.replace(".", "/")) + b"\x07\x00\x01" + utf(source) + utf("SourceFile")
    return (struct.pack(">IHHH", 0xCAFEBABE, 0, 61, 5) + pool +
            struct.pack(">HHHHHHH", 0, 2, 0, 0, 0, 0, 1) + struct.pack(">HIH", 4, 2, 3))


class ConfigurationCoverage(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.work = Path(temp.name).resolve()
        self.root = self.work / "project"
        self.root.mkdir()
        self.cache = self.work / "cache"
        self.cache.mkdir()

    def put(self, path, content):
        file = self.root / path
        file.parent.mkdir(parents=True, exist_ok=True)
        if isinstance(content, bytes):
            file.write_bytes(content)
        else:
            file.write_text(content, encoding="utf-8")
        return file

    def inventory(self, sources, classes):
        paths = [self.root / source for source in sources]
        return {"project": cfg.input_inventory(self.root, paths,
                [(p.relative_to(self.root).as_posix(), hash_file(p)) for p in paths],
                [(name, hash_file(self.root / name)) for name in classes], True)}

    def test_nested_pmd_rulesets_change_effective_identity(self):
        main = self.put("config/main.xml", '<ruleset><rule ref="nested/design.xml/Example"/></ruleset>')
        nested = self.put("config/nested/design.xml", '<ruleset><rule ref="category/java/design.xml/GodClass"/></ruleset>')
        first = cfg.configuration_identity("pmd", main, self.root)
        self.assertEqual(first["provenance"], "complete")
        self.assertEqual([row["path"] for row in first["files"]], ["config/main.xml", "config/nested/design.xml"])
        nested.write_text('<ruleset><rule ref="category/java/design.xml/CouplingBetweenObjects"/></ruleset>')
        self.assertNotEqual(fingerprint(first), fingerprint(cfg.configuration_identity("pmd", main, self.root)))

    def test_missing_remote_dynamic_and_custom_rules_are_unverified(self):
        for rule in ['<rule ref="absent.xml"/>', '<rule ref="https://example.invalid/rules.xml"/>',
                     '<rule ref="${rules}/design.xml"/>', '<rule class="example.CustomRule"/>']:
            with self.subTest(rule=rule):
                path = self.put("rules.xml", '<ruleset>' + rule + '</ruleset>')
                result = cfg.configuration_identity("pmd", path, self.root)
                self.assertEqual(result["provenance"], "unverified")
                self.assertTrue(result["unresolved"])

    def test_pmd_property_file_is_not_silently_complete(self):
        main = self.put("rules.xml", '<ruleset><rule ref="category/java/design.xml/GodClass"><properties>'
                        '<property name="fileName" value="data.txt"/></properties></rule></ruleset>')
        data = self.put("data.txt", "first")
        first = cfg.configuration_identity("pmd", main, self.root)
        self.assertEqual(first["provenance"], "unverified")
        self.assertIn("data.txt", [row["path"] for row in first["files"]])
        data.write_text("second")
        self.assertNotEqual(fingerprint(first), fingerprint(cfg.configuration_identity("pmd", main, self.root)))
        self.put("rules.xml", '<ruleset><rule ref="category/java/design.xml/GodClass"><properties>'
                 '<property name="threshold" value="42"/></properties></rule></ruleset>')
        self.assertEqual(cfg.configuration_identity("pmd", main, self.root)["provenance"], "complete")

    def test_unknown_detekt_yaml_and_include_are_unverified(self):
        for text in ("complexity:\n  active: true\n", "rules: !include other.yml\n"):
            path = self.put("detekt.yml", text)
            self.assertEqual(cfg.configuration_identity("detekt", path, self.root)["provenance"], "unverified")
        self.assertEqual(cfg.configuration_identity("detekt", None, self.root)["provenance"], "complete")

    def test_analyze_records_nested_configuration_fingerprint(self):
        self.put("src/main/java/A.java", "class A {}")
        self.put("rules.xml", '<ruleset><rule ref="other.xml"/></ruleset>')
        nested = self.put("other.xml", '<ruleset><rule ref="category/java/design.xml/GodClass"/></ruleset>')
        args = cli.parser().parse_args(["analyze", str(self.root), "--engine", "pmd", "--pmd-ruleset", "rules.xml"])
        with (patch.object(cli, "jdk_java", return_value=self.work / "java"),
              patch.object(cli, "java_version", return_value="21"),
              patch.object(cli, "runtime_identity", return_value="fixture"),
              patch.object(cli, "launch", return_value=({"findings": [], "coverage": []}, True))):
            first = cli.analyze(args, self.root, self.cache, None)
            nested.write_text('<ruleset><rule ref="category/java/design.xml/CouplingBetweenObjects"/></ruleset>')
            second = cli.analyze(args, self.root, self.cache, None)
        a = next(row for row in first["tools"] if row["engine"] == "pmd")
        b = next(row for row in second["tools"] if row["engine"] == "pmd")
        self.assertNotEqual(a["configuration"], b["configuration"])
        self.assertEqual(a["configuration_provenance"], "complete")

    def test_real_class_identity_and_sourcefile_own_multiple_types(self):
        source = "src/main/java/a/Types.java"
        self.put(source, "package a; class First {} class Second {}")
        classes = ["target/classes/a/First.class", "target/classes/a/Second.class"]
        for path, symbol in zip(classes, ("a.First", "a.Second")):
            self.put(path, class_bytes(symbol, "Types.java"))
        report = self.inventory([source], classes)
        self.assertEqual(report["project"]["compiled_inventory_provenance"], "complete")
        self.assertEqual([row["class"] for row in report["project"]["compiled_inventory"]], ["a.First", "a.Second"])
        self.assertEqual({row["source"]["path"] for row in report["project"]["compiled_inventory"]}, {source})
        self.assertTrue(cfg.coverage_comparable(report, copy.deepcopy(report)))

    def baseline(self):
        source = "src/main/java/a/A.java"
        compiled = "target/classes/a/A.class"
        self.put(source, "package a; class A {}")
        self.put(compiled, class_bytes("a.A", "A.java"))
        return source, compiled, self.inventory([source], [compiled])

    def test_missing_class_retained_source_blocks_even_with_same_count(self):
        source, compiled, baseline = self.baseline()
        self.put("src/main/java/b/B.java", "package b; class B {}")
        self.put("target/classes/b/B.class", class_bytes("b.B", "B.java"))
        current = self.inventory([source, "src/main/java/b/B.java"], ["target/classes/b/B.class"])
        self.assertFalse(cfg.coverage_comparable(baseline, current))
        self.put(source, "package a; class A { int edited; }")
        self.assertFalse(cfg.coverage_comparable(baseline, self.inventory([source], [])))

    def test_intentional_source_removal_and_move_do_not_require_same_count(self):
        source, compiled, baseline = self.baseline()
        (self.root / source).unlink()
        self.assertTrue(cfg.coverage_comparable(baseline, self.inventory([], [])))
        moved = "src/main/java/b/B.java"
        self.put(moved, "package b; class B {}")
        self.put("target/classes/b/B.class", class_bytes("b.B", "B.java"))
        self.assertTrue(cfg.coverage_comparable(baseline, self.inventory([moved], ["target/classes/b/B.class"])))

    def test_edited_source_with_new_class_supports_type_rename(self):
        source, compiled, baseline = self.baseline()
        self.put(source, "package a; class Renamed {}")
        renamed = "target/classes/a/Renamed.class"
        self.put(renamed, class_bytes("a.Renamed", "A.java"))
        self.assertTrue(cfg.coverage_comparable(baseline, self.inventory([source], [renamed])))

    def test_legacy_malformed_unknown_and_changed_inputs_are_conservative(self):
        source, compiled, baseline = self.baseline()
        self.assertFalse(cfg.coverage_comparable({}, baseline))
        self.assertFalse(cfg.coverage_comparable({"project": []}, baseline))
        self.assertFalse(cfg.coverage_comparable(baseline, {"project": None}))
        for field in ("class", "path", "sha256"):
            bad = copy.deepcopy(baseline)
            bad["project"]["compiled_inventory"][0][field] = []
            self.assertFalse(cfg.coverage_comparable(baseline, bad))
        bad = copy.deepcopy(baseline)
        bad["project"]["compiled_inventory"][0]["source"] = None
        self.assertFalse(cfg.coverage_comparable(bad, self.inventory([], [])))
        self.put(compiled, b"not a class")
        unverified = self.inventory([source], [compiled])
        self.assertEqual(unverified["project"]["compiled_inventory_provenance"], "unverified")
        self.assertFalse(cfg.coverage_comparable(baseline, unverified))
        captured = [(compiled, hash_file(self.root / compiled))]
        self.put(compiled, class_bytes("a.A", "A.java"))
        self.assertEqual(cfg.input_inventory(self.root, [self.root / source], [(source, hash_file(self.root / source))],
                         captured, True)["compiled_inventory_provenance"], "unverified")

    def test_checksummed_malformed_cache_is_controlled_failure(self):
        base = {"findings": [], "locations": {"a.A": "A.java"}, "edges": [], "field_accesses": []}
        malformed = []
        for key, value in (("findings", [{}]), ("findings", [None]), ("edges", [["a.A"]]),
                           ("edges", [None]), ("locations", {"a.A": []}), ("field_accesses", [None])):
            data = copy.deepcopy(base)
            data[key] = value
            malformed.append(("archunit", data))
        malformed.append(("jqassistant", {"findings": [], "scanned_types": True, "edges": [],
                                           "member_edges": [], "member_edges_truncated": False}))
        malformed.append(("pmd", {"coverage": [], "findings": [{"category": "GOD_CLASS", "confidence": [],
                         "locations": [{"file": "A.java", "line": 1}], "source": "pmd", "rule": "GodClass"}]}))
        path = self.cache / "cache.json"
        for engine, data in malformed:
            with self.subTest(engine=engine, data=data):
                path.write_text(json.dumps({"key": "key", "checksum": fingerprint(data), "result": data}))
                with self.assertRaisesRegex(RuntimeError, "cache"):
                    cli.cached_result(path, "key", engine)


if __name__ == "__main__":
    unittest.main()
