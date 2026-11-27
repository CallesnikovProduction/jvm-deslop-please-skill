# Tool integrations

Run with Python 3.11+ and a local JDK 17+. The analyzer JDK can be selected independently via `--java-home`. Keep the application's toolchain and dependencies as declared. PowerShell and POSIX shells both accept the examples with their respective path syntax.

```text
python scripts/jvm_deslop.py doctor PROJECT
python scripts/jvm_deslop.py bootstrap PROJECT --engine archunit --engine jqassistant
python scripts/jvm_deslop.py analyze PROJECT --output BASELINE.json --slice-root com.example --deny com.example.domain=com.example.infrastructure
python scripts/jvm_deslop.py verify PROJECT --baseline BASELINE.json --output CURRENT.json --slice-root com.example --deny com.example.domain=com.example.infrastructure --junit target/surefire-reports --fresh
```

Paths following the project argument identify project-relative sources, configurations and JUnit reports unless absolute. Report, cache and temporary files are kept outside the project. Use explicit, distinct report paths for comparisons. By default, each project has a separate `latest.json` under `CACHE/reports/`. Exit 0 means selected applicable analyses completed, or were skipped for missing inputs. Check per-tool statuses. Exit 1 means invalid input or an invalid report. Exit 2 means a tool failed, was partially covered or could not start. Exit 3 means supplied JUnit results failed, were missing or were all skipped. A successful exit does not certify the architecture or app.

## Roles and official docs

| Analyzer | Pinned route | Evidence and limits |
| --- | --- | --- |
| [ArchUnit](https://www.archunit.org/userguide/html/000_Index.html) | 1.4.2 core | Direct dependencies and field accesses from selected JVM classes. Use project ArchUnit tests for project constraints and actual module slices. |
| [Konsist](https://docs.konsist.lemonappdev.com/writing-tests/koscope) | 0.18.1 library | Kotlin packages, import declarations and declaration visibility. Imports alone cannot show usage or bind aliases and wildcard references to calls. |
| [Detekt](https://detekt.dev/docs/1.23.8/gettingstarted/cli/) | 1.23.8 CLI | Kotlin light-mode complexity, nesting and size. The bundled profile enables cognitive complexity. Use `--detekt-config` for a compatible rules file or native configured Detekt when type resolution, baseline, custom plugins or newer Kotlin syntax matter. A sole conventional detekt.yml or detekt.yaml config is picked up automatically. |
| [PMD and CPD](https://docs.pmd-code.org/pmd-doc-7.29.0/pmd_userdocs_installation.html) | 7.29.0 CLI | Java design and unused-private heuristics, and token duplicates within Java or Kotlin. Use `--pmd-ruleset` for compatible project rules, or the native PMD config with auxiliary classpath when needed. An identical token run is evidence of similarity. Compare the underlying policies before consolidating. |
| [jQAssistant](https://jqassistant.github.io/jqassistant/current/) | 2.9.1 with Neo4j 5 | JVM bytecode dependencies and relationship evidence via version-bound rules in `assets/jqassistant/`. Run in an isolated embedded store. Scan/analyze without connecting to a server. Inspect rule and parser together before changing the version. |

The bytecode runners operate on conventional Maven/Gradle class output or repeatable `--classes path` arguments. Select exactly one Android build variant and matching Java and Kotlin output directories. For Kotlin Multiplatform, choose the actual JVM target and ensure it has the required shared inputs. Use `--source-root path` for nonstandard Java or Kotlin locations and `--no-bytecode` for a source-only audit. Custom source set semantics, framework discovery, bytecode freshness, transitive Gradle/Maven dependency resolution and reflection require project context. Generated and vendored directories are filtered by convention. Compiled files whose provenance cannot be inferred may still need explicit scoping. Inventory records hints, class paths and coverage.

`--slice-root com.example` groups compiled classes under the next package segment of that namespace. Without it, the cycle check uses exact Java packages. Confirm build-module cycles against declared dependencies. `--deny a.b=x.y` takes exact package prefixes with segment boundaries. `--scope` limits surfaced findings to identifiable files in a path; graph and analyzers retain context. `--git-diff` uses HEAD by default and includes tracked staged/unstaged and nonignored untracked changes. A bytecode edge with no resolvable source location remains in the graph. Review such edges when an impacted artifact is outside source scope.

For project-owned tools, read the build files and CI invocations before selecting tasks. In AUDIT, consume existing reports when possible. If compiling or executing project build logic is needed, use an isolated project copy that represents the current inputs and respects project instructions. Keep project tests requiring servers, credentials, devices or external writes out of a read-only audit unless authorized separately. When an existing native analysis covers custom rules, record its version, invocation, coverage, result and limitations alongside the portable report.

`bootstrap` uses the configured tool cache, a local compatible Maven installation when available, and otherwise a pinned Maven distribution. It uses checksum-verified Maven Central artifacts. `--offline` uses only previously cached tools and results. `--fresh` reruns analyzers with cached distributions; `--timeout` applies to each analyzer process. Cache keys cover inputs, build manifests, rules, analyzer code and version. To retest coverage after recovering an unavailable dependency, use `--fresh`. Persist normalized findings only. Tool stdout, fixture source excerpts and exception bodies are not included in portable reports. Identifiers and relative paths should still be treated as internal project data.

Run the bundled acceptance matrix with `python -B tests/acceptance.py` from the skill directory. It builds isolated Java/Maven and Kotlin/Gradle fixtures. Set `--gradle` to a Gradle 9.4.1 executable if it is absent from PATH and the wrapper cache. On Windows, use `--work-parent` with an existing ASCII-only directory if a Gradle test worker cannot read Unicode paths. The CLI analyzers can still be run from a Unicode installation path.
