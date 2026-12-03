"""Offline cache corruption and interrupted provisioning regressions."""

from concurrent.futures import ThreadPoolExecutor
import hashlib
import io
import json
from pathlib import Path
import sys
import tempfile
import threading
from types import SimpleNamespace
import unittest
from unittest.mock import patch
import zipfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import tooling
import jqassistant_tool


class CacheReliability(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.cache = Path(temp.name)

    def jar(self, path, content=b"original"):
        path.parent.mkdir(parents=True, exist_ok=True)
        with zipfile.ZipFile(path, "w", compression=zipfile.ZIP_STORED) as archive:
            archive.writestr("data", content)
        return path

    def corrupt_payload(self, path):
        data = path.read_bytes()
        path.write_bytes(data.replace(b"original", b"modified"))
        self.assertTrue(zipfile.is_zipfile(path))

    def fetched(self, destination):
        payload = self.jar(self.cache / "upstream.jar").read_bytes()
        checksum = hashlib.sha512(payload).hexdigest().encode("ascii")
        def response(url, **kwargs):
            return io.BytesIO(checksum if url.endswith(".sha512") else payload)
        with patch.object(tooling.urllib.request, "urlopen", side_effect=response):
            self.assertFalse(tooling.download("fixture.jar", destination, False, 1))

    def test_legacy_cached_zip_checks_payload_crc(self):
        jar = self.jar(self.cache / "legacy.jar")
        self.corrupt_payload(jar)
        with self.assertRaises(RuntimeError):
            tooling.download("unused", jar, True, 1)

    def test_download_receipt_detects_valid_zip_replacement(self):
        jar = self.cache / "downloaded.jar"
        self.fetched(jar)
        self.jar(jar, b"valid replacement")
        with self.assertRaises(RuntimeError):
            tooling.download("unused", jar, True, 1)

    def test_legacy_cache_never_invents_a_digest_receipt(self):
        jar = self.jar(self.cache / "legacy.jar")
        with patch.object(tooling, "hash_file", side_effect=AssertionError("legacy has no trusted digest")):
            self.assertTrue(tooling.download("unused", jar, True, 1))
        self.assertEqual(list(self.cache.iterdir()), [jar])

    def test_legacy_jars_do_not_hash_without_a_receipt(self):
        folder = self.cache / "jars"
        self.jar(folder / "tool.jar")
        with patch.object(tooling, "hash_file", side_effect=AssertionError("unnecessary hash")):
            tooling.check_jars(folder)

    def test_malformed_jar_receipt_has_actionable_cache_error(self):
        folder = self.cache / "jars"
        self.jar(folder / "tool.jar")
        for receipt in ("{", "null", "[]", '"text"', '{"tool.jar": "bad"}'):
            with self.subTest(receipt=receipt):
                (folder / ".deslop-jars.json").write_text(receipt)
                with self.assertRaisesRegex(RuntimeError, "cache|classpath"):
                    tooling.check_jars(folder)

    def test_legacy_jar_payload_corruption_is_rejected(self):
        folder = self.cache / "jars"
        jar = self.jar(folder / "tool.jar")
        self.corrupt_payload(jar)
        with self.assertRaises(RuntimeError):
            tooling.check_jars(folder)

    def distribution(self):
        archive = self.cache / "distribution.zip"
        with zipfile.ZipFile(archive, "w") as bundle:
            bundle.writestr("distribution/bin/tool", "launcher")
            buffer = io.BytesIO()
            with zipfile.ZipFile(buffer, "w") as jar:
                jar.writestr("data", "original")
            bundle.writestr("distribution/lib/tool.jar", buffer.getvalue())
        return archive, self.cache / "distribution"

    def test_extracted_distribution_detects_removed_or_changed_file(self):
        archive, destination = self.distribution()
        tooling.archive_home(archive, destination)
        (destination / "bin/tool").unlink()
        with self.assertRaises(RuntimeError):
            tooling.archive_home(archive, destination)

    def test_interrupted_empty_extraction_is_not_a_cache_hit(self):
        archive, destination = self.distribution()
        destination.mkdir()
        with self.assertRaises(RuntimeError):
            tooling.archive_home(archive, destination)

    def test_concurrent_extractions_publish_complete_directory(self):
        archive, destination = self.distribution()
        with ThreadPoolExecutor(max_workers=4) as pool:
            results = list(pool.map(lambda _: tooling.archive_home(archive, destination), range(8)))
        self.assertEqual(results, [destination] * 8)
        self.assertTrue((destination / "lib/tool.jar").is_file())
        self.assertFalse(list(self.cache.glob("unpack-*")))

    def test_bad_download_never_publishes_partial_archive(self):
        jar = self.cache / "bad.jar"
        with patch.object(tooling.urllib.request, "urlopen", side_effect=lambda *args, **kwargs: io.BytesIO(b"wrong")):
            with self.assertRaises(RuntimeError):
                tooling.download("unused", jar, False, 1)
        self.assertFalse(jar.exists())
        self.assertFalse(list(self.cache.glob("download-*")))

    def test_offline_cache_hit_never_contacts_network(self):
        jar = self.jar(self.cache / "legacy.jar")
        with patch.object(tooling.urllib.request, "urlopen", side_effect=AssertionError):
            self.assertTrue(tooling.download("unused", jar, True, 1))

    def jq_cache(self):
        directory = self.cache / "jqassistant" / jqassistant_tool.VERSION
        distribution = directory / jqassistant_tool.DISTRIBUTION
        launcher = "com.buschmais.jqassistant.cli-" + jqassistant_tool.DISTRIBUTION + ".jar"
        self.jar(distribution / "lib" / launcher)
        repository = directory / "plugin-repository"
        jar = self.jar(repository / "group/plugin/1/plugin.jar")
        pom = jar.with_suffix(".pom")
        pom.write_text("<project/>")
        return distribution, repository, jar, pom

    def test_jqassistant_legacy_distribution_needs_launcher(self):
        distribution, _, _, _ = self.jq_cache()
        for path in distribution.rglob("*.jar"):
            path.unlink()
        (distribution / "unrelated.txt").write_text("partial extraction")
        with self.assertRaises(RuntimeError):
            jqassistant_tool.provision(self.cache, None, 1, True)

    def test_jqassistant_legacy_plugin_jar_checks_payload_crc(self):
        _, _, jar, _ = self.jq_cache()
        self.corrupt_payload(jar)
        with self.assertRaises(RuntimeError):
            jqassistant_tool.provision(self.cache, None, 1, True)

    def test_jqassistant_plugin_receipt_detects_valid_replacement(self):
        _, repository, jar, _ = self.jq_cache()
        # Construct an existing published-directory receipt independently of the writer.
        (repository / ".deslop-files.json").write_text(json.dumps({
            p.relative_to(repository).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in repository.rglob("*") if p.is_file()}))
        self.jar(jar, b"replacement")
        with self.assertRaises(RuntimeError):
            jqassistant_tool.provision(self.cache, None, 1, True)

    def test_interrupted_extraction_receipt_never_publishes_directory(self):
        archive, destination = self.distribution()
        with patch.object(tooling, "write_tree_receipt", side_effect=OSError("disk full")):
            with self.assertRaises(OSError):
                tooling.archive_home(archive, destination)
        self.assertFalse(destination.exists())
        self.assertFalse(list(self.cache.glob("unpack-*")))

    def test_malformed_download_receipt_is_actionable(self):
        jar = self.cache / "downloaded.jar"
        self.fetched(jar)
        receipt = jar.with_name(jar.name + ".deslop-checksum.json")
        for value in ("{", "null", "[]", '{"algorithm": "sha256", "digest": "bad"}'):
            with self.subTest(value=value):
                receipt.write_text(value)
                with self.assertRaisesRegex(RuntimeError, "cache|archive"):
                    tooling.download("unused", jar, True, 1)

    def test_cached_receipt_hashes_archive_once(self):
        jar = self.cache / "downloaded.jar"
        self.fetched(jar)
        with patch.object(tooling, "hash_file", wraps=tooling.hash_file) as hashes:
            self.assertTrue(tooling.download("unused", jar, True, 1))
        hashes.assert_called_once()

    def test_concurrent_downloads_leave_valid_receipt_and_no_staging(self):
        jar = self.cache / "downloaded.jar"
        payload = self.jar(self.cache / "upstream.jar").read_bytes()
        checksum = hashlib.sha512(payload).hexdigest().encode("ascii")
        def response(url, **kwargs):
            return io.BytesIO(checksum if url.endswith(".sha512") else payload)
        with patch.object(tooling.urllib.request, "urlopen", side_effect=response):
            with ThreadPoolExecutor(max_workers=4) as pool:
                list(pool.map(lambda _: tooling.download("fixture.jar", jar, False, 1), range(8)))
        self.assertTrue(tooling.download("unused", jar, True, 1))
        self.assertFalse(list(self.cache.glob("download-*")))
        self.assertFalse(list(self.cache.glob("receipt-*")))

    def test_concurrent_maven_provisioning_publishes_complete_classpath(self):
        maven = self.cache / "maven"
        self.jar(maven / "boot/plexus-classworlds-fixture.jar")
        (maven / "bin").mkdir()
        (maven / "bin/m2.conf").write_text("fixture")
        barrier = threading.Barrier(4)
        def resolve(command, work, timeout):
            self.jar(work / "artifacts/tool.jar")
            self.jar(work / "artifacts/dependency.jar")
            barrier.wait(timeout=10)
            return SimpleNamespace(returncode=0)
        with patch.object(tooling, "maven_home", return_value=maven), patch.object(tooling, "run", side_effect=resolve):
            with ThreadPoolExecutor(max_workers=4) as pool:
                results = list(pool.map(lambda _: tooling.maven_jars(self.cache, "java", "fixture-1", [], False, 1), range(4)))
        expected = self.cache / "jars/fixture-1"
        self.assertTrue(all(folder == expected for folder, _ in results))
        folder, hit = tooling.maven_jars(self.cache, "java", "fixture-1", [], True, 1)
        self.assertEqual(folder, expected)
        self.assertTrue(hit)
        self.assertFalse(list(expected.parent.glob("resolve-*")))
