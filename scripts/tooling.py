"""Isolated, pinned analyzer dependencies and subprocesses."""

import hashlib
import json
import os
import re
import shutil
import subprocess
import tempfile
import urllib.error
import urllib.request
import zipfile
import zlib
from pathlib import Path, PurePosixPath
from xml.sax.saxutils import escape

CENTRAL = "https://repo.maven.apache.org/maven2/"
MAVEN_VERSION = "3.9.11"
DEPENDENCY_PLUGIN = "3.9.0"


def environment():
    env = {key: value for key, value in os.environ.items()
           if not key.upper().startswith("JQASSISTANT_")}
    for name in ("JAVA_TOOL_OPTIONS", "JDK_JAVA_OPTIONS", "_JAVA_OPTIONS", "CLASSPATH",
                 "MAVEN_OPTS", "MAVEN_ARGS", "MAVEN_PROJECTBASEDIR"):
        env.pop(name, None)
    return env


def run(command, cwd, timeout):
    return subprocess.run([str(arg) for arg in command], cwd=cwd, env=environment(),
                          timeout=timeout, capture_output=True, encoding="utf-8",
                          errors="replace", check=False)


def jdk_java(home=None):
    name = "java.exe" if os.name == "nt" else "java"
    home = home or os.getenv("JAVA_HOME")
    if home:
        candidate = Path(home).expanduser() / "bin" / name
        return candidate.resolve() if candidate.is_file() else None
    found = shutil.which(name)
    return Path(found).resolve() if found else None


def java_version(java, cwd, timeout):
    output = run([java, "-version"], cwd, timeout)
    version = re.search(r'version "([0-9][^"]*)"', output.stderr + output.stdout)
    if output.returncode or not version:
        raise RuntimeError("Could not determine the analyzer runtime version.")
    return version.group(1)


def hash_file(path, algorithm="sha256"):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, algorithm).hexdigest()


def _read_receipt(path):
    try:
        receipt = json.loads(path.read_text(encoding="utf-8"))
    except (ValueError, OSError, UnicodeError) as error:
        raise RuntimeError("Cannot read analyzer cache receipt. Select a clean external cache.") from error
    if not isinstance(receipt, dict) or not receipt:
        raise RuntimeError("Invalid analyzer cache receipt. Select a clean external cache.")
    return receipt


def _write_receipt(path, receipt):
    with tempfile.TemporaryDirectory(prefix="receipt-", dir=path.parent) as directory:
        candidate = Path(directory) / path.name
        candidate.write_text(json.dumps(receipt, sort_keys=True), encoding="utf-8")
        candidate.replace(path)


def check_archive(path):
    """Check ZIP contents, including CRCs; this does not authenticate legacy bytes."""
    try:
        if path.is_symlink():
            raise RuntimeError("Symlinked analyzer archive.")
        with zipfile.ZipFile(path) as archive:
            if archive.testzip() is not None:
                raise RuntimeError("Analyzer archive contains a corrupt entry.")
    except (OSError, zipfile.BadZipFile, RuntimeError, zlib.error) as error:
        raise RuntimeError("Invalid cached analyzer archive. Select a clean external cache.") from error


def download(relative_central_path, dest, offline, timeout):
    receipt = dest.with_name(dest.name + ".deslop-checksum.json")
    if dest.is_file():
        if receipt.exists():
            expected = _read_receipt(receipt)
            algorithm, digest = expected.get("algorithm"), expected.get("digest")
            if (algorithm not in ("sha512", "sha256", "sha1") or not isinstance(digest, str)
                    or not re.fullmatch(r"[0-9a-f]{" + str(hashlib.new(algorithm).digest_size * 2) + r"}", digest)
                    or dest.is_symlink() or hash_file(dest, algorithm) != digest):
                raise RuntimeError("Cached analyzer archive changed. Select a clean external cache.")
        else:
            # No digest provenance exists for legacy bytes. Do not manufacture a receipt.
            check_archive(dest)
        return True
    if offline:
        raise RuntimeError("Pinned artifact is absent from the offline cache.")
    dest.parent.mkdir(parents=True, exist_ok=True)
    url = CENTRAL + relative_central_path
    try:
        for algorithm in ("sha512", "sha256", "sha1"):
            try:
                with urllib.request.urlopen(f"{url}.{algorithm}", timeout=timeout) as response:
                    expected = response.read(1024).decode("ascii").split()[0].lower()
                break
            except urllib.error.HTTPError as error:
                if error.code != 404:
                    raise
        else:
            raise RuntimeError("Artifact checksum is unavailable.")
        if not re.fullmatch(r"[0-9a-f]{" + str(hashlib.new(algorithm).digest_size * 2) + r"}", expected):
            raise RuntimeError("Artifact checksum is invalid.")
        with tempfile.TemporaryDirectory(prefix="download-", dir=dest.parent) as directory:
            candidate = Path(directory) / dest.name
            with urllib.request.urlopen(url, timeout=timeout) as response, candidate.open("wb") as output:
                shutil.copyfileobj(response, output)
            if hash_file(candidate, algorithm) != expected:
                raise RuntimeError("Downloaded artifact failed checksum validation.")
            check_archive(candidate)
            candidate.replace(dest)
            _write_receipt(receipt, {"algorithm": algorithm, "digest": expected})
    except (OSError, IndexError, UnicodeError) as error:
        raise RuntimeError("Could not retrieve pinned artifact from Maven Central.") from error
    return False


def unpack_zip(archive, destination):
    with zipfile.ZipFile(archive) as bundle:
        for item in bundle.infolist():
            path = PurePosixPath(item.filename)
            if path.is_absolute() or ".." in path.parts or "\\" in item.filename or ":" in item.filename:
                raise RuntimeError("Unsafe artifact archive path.")
        bundle.extractall(destination)


def maven_home(cache, offline, timeout):
    mvn = shutil.which("mvn")
    home = Path(mvn).resolve().parent.parent if mvn else None
    if home and (home / "bin/m2.conf").is_file() and list((home / "boot").glob("plexus-classworlds-*.jar")):
        return home
    folder = f"apache-maven-{MAVEN_VERSION}"
    archive = cache / f"{folder}-bin.zip"
    destination = cache / folder
    if destination.is_dir():
        check_tree(destination)
        return destination
    download(f"org/apache/maven/apache-maven/{MAVEN_VERSION}/{archive.name}", archive, offline, timeout)
    return archive_home(archive, cache / folder)


def archive_home(archive, destination):
    if destination.is_dir():
        check_tree(destination)
        return destination
    with tempfile.TemporaryDirectory(prefix="unpack-", dir=destination.parent) as directory:
        temp = Path(directory)
        unpack_zip(archive, temp)
        roots = list(temp.iterdir())
        if len(roots) != 1 or not roots[0].is_dir():
            raise RuntimeError("Unexpected analyzer archive layout.")
        write_tree_receipt(roots[0])
        try:
            roots[0].rename(destination)
        except OSError:
            if not destination.is_dir():
                raise
            check_tree(destination)
    return destination


def _manifest(files, folder):
    if not files or any(p.is_symlink() for p in files):
        raise RuntimeError("Incomplete analyzer cache. Select a clean external cache.")
    return {p.relative_to(folder).as_posix(): hash_file(p) for p in files}


def jar_manifest(folder):
    """Record checksums after structural checks, before publishing a classpath."""
    jars = sorted(folder.glob("*.jar"))
    for path in jars:
        check_archive(path)
    return _manifest(jars, folder)


def _check_manifest(folder, files, receipt):
    if not files or any(p.is_symlink() for p in files):
        raise RuntimeError("Incomplete analyzer cache. Select a clean external cache.")
    if receipt.exists():
        expected = _read_receipt(receipt)
        if (any(not isinstance(value, str) or not re.fullmatch(r"[0-9a-f]{64}", value)
                for value in expected.values()) or expected != _manifest(files, folder)):
            raise RuntimeError("Analyzer cache changed. Select a clean external cache.")
    else:
        # Legacy caches have structural validation only, with no digest provenance.
        for path in files:
            if path.suffix in (".jar", ".zip"):
                check_archive(path)


def check_jars(folder):
    _check_manifest(folder, sorted(folder.glob("*.jar")), folder / ".deslop-jars.json")


def _tree_files(folder):
    paths = list(folder.rglob("*"))
    if folder.is_symlink() or any(p.is_symlink() for p in paths):
        raise RuntimeError("Symlinked analyzer cache. Select a clean external cache.")
    return sorted(p for p in paths
                  if p.is_file() and p != folder / ".deslop-files.json")


def write_tree_receipt(folder):
    files = _tree_files(folder)
    for path in files:
        if path.suffix in (".jar", ".zip"):
            check_archive(path)
    _write_receipt(folder / ".deslop-files.json", _manifest(files, folder))


def check_tree(folder):
    _check_manifest(folder, _tree_files(folder), folder / ".deslop-files.json")


def maven_jars(cache, java, artifact_key, coordinates, offline, timeout):
    result = cache / "jars" / artifact_key
    if result.is_dir():
        check_jars(result)
        return result, True
    if offline:
        raise RuntimeError("Pinned analyzer dependencies are absent from the offline cache.")
    result.parent.mkdir(parents=True, exist_ok=True)
    maven = maven_home(cache, offline, timeout)
    with tempfile.TemporaryDirectory(prefix="resolve-", dir=result.parent) as directory:
        work = Path(directory)
        dependencies = "".join(
            f"<dependency><groupId>{group}</groupId><artifactId>{artifact}</artifactId>"
            f"<version>{version}</version></dependency>" for group, artifact, version in coordinates
        )
        (work / "pom.xml").write_text(
            '<project xmlns="http://maven.apache.org/POM/4.0.0"><modelVersion>4.0.0</modelVersion>'
            '<groupId>local.jvm.deslop</groupId><artifactId>isolated-analyzer</artifactId><version>1</version>'
            f"<dependencies>{dependencies}</dependencies></project>", encoding="utf-8")
        # Ignore project/global Maven configuration and resolve only through Central.
        settings = work / "settings.xml"
        settings.write_text("<settings><mirrors><mirror><id>deslop-central</id><mirrorOf>*</mirrorOf>"
                            f"<url>{escape(CENTRAL)}</url></mirror></mirrors></settings>", encoding="utf-8")
        launcher = next((maven / "boot").glob("plexus-classworlds-*.jar"), None)
        if launcher is None or not (maven / "bin/m2.conf").is_file():
            raise RuntimeError("Incomplete Maven installation. Select a clean external cache.")
        output = work / "artifacts"
        args = [f"-Dmaven.home={maven}", f"-Dclassworlds.conf={maven / 'bin/m2.conf'}",
                f"-Dmaven.multiModuleProjectDirectory={work}", "-cp", launcher,
                "org.codehaus.plexus.classworlds.launcher.Launcher", "-B", "-ntp", "-C",
                "-s", settings, "-gs", settings, f"-Dmaven.repo.local={cache / 'm2'}",
                f"org.apache.maven.plugins:maven-dependency-plugin:{DEPENDENCY_PLUGIN}:copy-dependencies",
                f"-DoutputDirectory={output}", "-DincludeScope=runtime"]
        process = run([java, *args], work, timeout)
        if process.returncode or not output.is_dir() or not list(output.glob("*.jar")):
            raise RuntimeError(f"Isolated Maven dependency resolution failed (exit {process.returncode}).")
        (output / ".deslop-jars.json").write_text(json.dumps(jar_manifest(output)), encoding="utf-8")
        try:
            output.rename(result)
        except OSError:
            if not result.is_dir():
                raise
            check_jars(result)
    return result, False
