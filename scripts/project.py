"""Read-only project inventory and input staging."""

import os
import re
import shutil
from pathlib import Path, PurePosixPath

from tooling import run

SKIP = {".git", ".gradle", ".idea", ".kotlin", ".svn", "__pycache__", "build",
        "target", "out", "dist", "generated", "generated-sources", "vendor",
        "vendored", "node_modules", "third_party", "third-party", "external"}
BUILDS = {"pom.xml", "settings.gradle", "settings.gradle.kts", "build.gradle",
          "build.gradle.kts", "libs.versions.toml", "gradle-wrapper.properties",
          ".java-version", ".tool-versions", "maven-wrapper.properties"}
FRAMEWORKS = {
    "Spring Boot": r"org\.springframework\.boot|spring-boot",
    "Ktor": r"io\.ktor|ktor-server",
    "Android": r"com\.android\.(?:application|library|test|dynamic-feature)|androidApplication|androidLibrary",
    "Kotlin Multiplatform": r"org\.jetbrains\.kotlin\.multiplatform|kotlin\s*\(\s*['\"]multiplatform|kotlinMultiplatform",
}
PACKAGE = re.compile(r"(?m)^\s*package\s+([a-zA-Z_$][\w$]*(?:\.[a-zA-Z_$][\w$]*)*)")
GENERATOR = re.compile(r"(?im)^\s*(?://|/\*|\*)\s*(?:auto.generated|generated (?:by|from)|do not edit)\b")
JAVA_TARGET = re.compile(
    r"<(?:maven\.compiler\.(?:release|target)|java\.version)>\s*([\d.]+)\s*<"
    r"|(?:JavaLanguageVersion\.of|jvmToolchain)\s*\(\s*(\d+)"
    r"|JavaVersion\.VERSION_([\d_]+)"
)


def contained(root, arg):
    original = root / arg
    resolved = original.resolve()
    if not resolved.is_relative_to(root):
        raise ValueError("Input path must remain under the project root.")
    return resolved


def paths_under(root, excludes=SKIP, excluded_paths=()):
    def unreadable(error):
        # Silently omitting a subtree could turn lost coverage into a resolved finding.
        raise error

    for directory, children, files in os.walk(root, followlinks=False, onerror=unreadable):
        current = Path(directory)
        children[:] = sorted(n for n in children if n.casefold() not in excludes
                             and not any((current / n) == path or (current / n).is_relative_to(path)
                                         for path in excluded_paths)
                             and not (current / n).is_symlink() and not is_junction(current / n))
        for name in sorted(files):
            path = current / name
            if not path.is_symlink():
                yield path


def is_junction(path):
    return getattr(path, "is_junction", lambda: False)() or path.resolve() != path.absolute()


def source_set(rel):
    parts = rel.parts
    for index, piece in enumerate(parts[:-2]):
        if piece == "src":
            label = parts[index + 1]
            if parts[index + 2] in ("java", "kotlin"):
                return label
    return None


def test_set(name):
    return ("test" in name.casefold() or name in {"benchmarks", "fixtures"})


def non_jvm_set(name):
    return re.match(r"(?i)(ios|native|apple|macos|linux|mingw|watchos|tvos|js|wasm)", name)


def discovery_inputs(root, under, ignored):
    """Start at a named subtree without bypassing normal exclusions on its ancestors."""
    start = contained(root, under)
    original = root / under
    if original.absolute() != start or original.is_symlink() or is_junction(original):
        raise ValueError("Select a direct project path without links or parent traversal.")
    rel = start.relative_to(root)
    if (any(part.casefold() in SKIP for part in rel.parts)
            or any(start.is_relative_to(path) for path in ignored)):
        raise ValueError("The requested path is excluded from discovery.")
    if start.is_file():
        yield start
    elif start.is_dir():
        yield from paths_under(start, excluded_paths=ignored)
    else:
        raise ValueError("The requested discovery path does not exist.")


def discover(root, extra_sources=(), exclude=(), *, under="."):
    # Root-only conventions avoid hiding legitimate packages named e.g. backup.
    ignored = {contained(root, value) for value in
               (".tools", ".cache", ".runtime", ".worktrees", "retained", "source-copies", "backups", *exclude)}
    if root in ignored:
        raise ValueError("Cannot exclude the entire project.")
    overrides = [contained(root, path) for path in extra_sources]
    for path in overrides:
        if not path.exists():
            raise ValueError("An explicit source path does not exist.")
    modules = {}
    source_candidates = []
    build_paths = []
    frameworks = set()
    targets = set()
    settings, config_hints = [], []
    for path in discovery_inputs(root, under, ignored):
        rel = path.relative_to(root)
        name = path.name
        if name in {"detekt.yml", "detekt.yaml", "pmd.xml", ".jqassistant.yml",
                    ".jqassistant.yaml", "archunit.properties"} or "archunit" in name.lower() or "konsist" in name.lower():
            config_hints.append(rel.as_posix())
        if name in BUILDS:
            build_paths.append(path)
            contents = path.read_text(encoding="utf-8", errors="replace")
            for framework, pattern in FRAMEWORKS.items():
                if re.search(pattern, contents):
                    frameworks.add(framework)
            for match in JAVA_TARGET.finditer(contents):
                targets.add(next(part for part in match.groups() if part).replace("_", "."))
            if name == ".java-version" and re.fullmatch(r"[\d.]+", contents.strip()):
                targets.add(contents.strip())
        if name in {"pom.xml", "build.gradle", "build.gradle.kts"}:
            entry = modules.setdefault(path.parent, {"build_systems": [], "build_files": []})
            system = "Maven" if name == "pom.xml" else "Gradle"
            if system not in entry["build_systems"]:
                entry["build_systems"].append(system)
            entry["build_files"].append(rel.as_posix())
        if name in {"settings.gradle", "settings.gradle.kts"}:
            settings.append(rel.as_posix())
        if path.suffix in {".java", ".kt"}:
            label = source_set(rel)
            override = any(path == other or path.is_relative_to(other) for other in overrides)
            if label or override:
                source_candidates.append((path, label or "explicit", override))
    module_paths = sorted(modules, key=lambda path: (-len(path.parts), path.as_posix()))
    counts = {}
    production = []
    generated = 0
    for path, label, override in source_candidates:
        rel = path.relative_to(root)
        owner = next((module for module in module_paths if path.is_relative_to(module)), root)
        module = owner.relative_to(root).as_posix()
        language = "Java" if path.suffix == ".java" else "Kotlin"
        counts[(module, label, language)] = counts.get((module, label, language), 0) + 1
        if not override and (test_set(label) or non_jvm_set(label)):
            continue
        with path.open("rb") as stream:
            header = stream.read(4096).decode("utf-8", errors="replace")
        if GENERATOR.search(header):
            generated += 1
            continue
        production.append(path)
    inventory = {
        "framework_hints": sorted(frameworks), "jdk_target_hints": sorted(targets),
        "modules": [{"path": path.relative_to(root).as_posix(), **modules[path]}
                    for path in sorted(modules)],
        "gradle_settings": sorted(settings),
        "wrappers": [name for name in ("mvnw", "mvnw.cmd", "gradlew", "gradlew.bat") if (root / name).is_file()],
        "source_sets": [{"module": module, "name": label, "language": lang, "files": count}
                        for (module, label, lang), count in sorted(counts.items())],
        "test_sets": sorted({label for _, label, _ in counts if test_set(label)}),
        "production_files": len(production), "generated_sources_excluded": generated,
        "existing_config_hints": sorted(config_hints)[:40],
        "excluded_paths": sorted(path.relative_to(root).as_posix() for path in ignored),
    }
    return inventory, sorted(production), sorted(build_paths), module_paths


def inventory_view(root, args):
    """Expose only local source observations. A subtree can omit its owning build."""
    if not 1 <= args.limit <= 200:
        raise ValueError("Limit must be between 1 and 200.")
    info, sources, builds, _ = discover(root, args.source_root, args.exclude, under=args.under)
    paths = sorted((p.relative_to(root).as_posix() for p in sources + builds))
    return {"under": contained(root, args.under).relative_to(root).as_posix(),
            "coverage": "inferred-local-files", "production_files": len(sources),
            "build_files": len(builds), "generated_sources_excluded": info["generated_sources_excluded"],
            "paths": paths[:args.limit], "truncated": len(paths) > args.limit}


def class_roots(root, modules, explicit):
    if explicit:
        locations = [contained(root, name) for name in explicit]
        if any(not path.is_dir() for path in locations):
            raise ValueError("Every --classes argument must name an existing directory.")
        return list(dict.fromkeys(locations))
    names = ("target/classes", "build/classes/java/main", "build/classes/kotlin/main",
             "build/classes/kotlin/jvm/main")
    return sorted({directory for module in [root, *modules] for name in names
                   if (directory := module / name).is_dir() and directory.resolve().is_relative_to(root)})


def stage_sources(root, sources, target):
    for source in sources:
        copy = target / source.relative_to(root)
        copy.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source, copy)


def git_scope(root, base, timeout):
    git = shutil.which("git")
    if not git:
        raise RuntimeError("Git is absent from PATH.")
    command = [git, "--no-optional-locks", "-C", root]
    worktree = run([*command, "rev-parse", "--show-prefix"], root, timeout)
    if worktree.returncode or worktree.stdout.strip():
        raise ValueError("--git-diff requires the Git worktree root.")
    commit = run([*command, "rev-parse", "--verify", "--end-of-options", f"{base}^{{commit}}"], root, timeout)
    if commit.returncode:
        raise ValueError("Cannot resolve the requested Git comparison base.")
    diff = run([*command, "diff", "--name-only", "--no-renames", "-z", commit.stdout.strip(), "--"], root, timeout)
    untracked = run([*command, "ls-files", "--others", "--exclude-standard", "-z"], root, timeout)
    if diff.returncode or untracked.returncode:
        raise RuntimeError("Could not inventory changed Git paths.")
    return sorted(set((diff.stdout + untracked.stdout).split("\0")) - {""})


def in_scope(path, scopes):
    if not path:
        return False
    value = PurePosixPath(path)
    return any(value == PurePosixPath(scope) or value.is_relative_to(PurePosixPath(scope)) for scope in scopes)
