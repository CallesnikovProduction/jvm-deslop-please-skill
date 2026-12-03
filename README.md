<p align="center">
  <img src="assets/jvm-deslope-logo.png" width="100%" alt="JVM Deslop Please">
</p>

<h1 align="center">JVM Deslop Please</h1>

<p align="center">
  <strong>Find architectural friction. Remove unnecessary complexity. Preserve behavior.</strong>
</p>

<p align="center">
  A Codex skill for evidence-driven Java and Kotlin architecture audits and refactoring.
</p>

<p align="center">
  <img alt="Java 17+" src="https://img.shields.io/badge/JDK-17%2B-64748b">
  <img alt="Python 3.11+" src="https://img.shields.io/badge/Python-3.11%2B-3776AB">
  <img alt="Languages: Java and Kotlin" src="https://img.shields.io/badge/JVM-Java%20%7C%20Kotlin-7F52FF">
  <a href="LICENSE"><img alt="MIT license" src="https://img.shields.io/badge/license-MIT-green"></a>
</p>

<p align="center">
  <a href="#installation">Installation</a> ·
  <a href="#using-the-skill-in-codex">Usage</a> ·
  <a href="#analysis-toolchain">Toolchain</a> ·
  <a href="#standalone-cli">CLI</a> ·
  <a href="#acceptance-tests">Tests</a>
</p>

---

## Why this skill exists

A codebase can compile, pass its tests, and still become increasingly difficult to change. Dependency cycles accumulate, package boundaries blur, and layers of delegation appear without hiding any meaningful implementation decision.

JVM Deslop Please gives Codex a way to investigate these problems using JVM-specific analysis tools rather than relying on architectural intuition alone. It helps trace dependencies, examine package boundaries, and distinguish useful abstractions from unnecessary indirection.

The goal is not to make every project conform to a particular architectural style. It is to identify concrete problems and support justified, scoped changes.

> [!NOTE]
> A dependency edge is evidence of a dependency, not automatically a design defect. Complexity findings and unused imports also require inspection of the surrounding code and contracts.

## Installation

### Prerequisites

| Requirement | Purpose |
| --- | --- |
| Python 3.11+ | Runs the analysis CLI |
| JDK 17+ | Required for bundled analyzers. Local inventory, saved graph queries and Python tests work without Java. |
| Git | Installs the skill and supports diff-scoped audits |
| Maven or Gradle | Runs the corresponding project's native build and tests |

Select only the analyzers that answer the question. The first authorized bootstrap provisions pinned dependencies in an external cache.

### 1. Install the Codex skill

<details open>
<summary><strong>Linux / macOS</strong></summary>

```bash
skill_home="${CODEX_HOME:-$HOME/.codex}"
mkdir -p "$skill_home/skills"
git clone https://github.com/CallesnikovProduction/jvm-deslop-please-skill.git "$skill_home/skills/jvm-deslop-please"
```

</details>

<details>
<summary><strong>Windows — PowerShell</strong></summary>

```powershell
$skillHome = if ($env:CODEX_HOME) { $env:CODEX_HOME } else { Join-Path $HOME '.codex' }
$skills = Join-Path $skillHome 'skills'
New-Item -ItemType Directory -Force -Path $skills | Out-Null
git clone https://github.com/CallesnikovProduction/jvm-deslop-please-skill.git (Join-Path $skills 'jvm-deslop-please')
```

</details>

### 2. Open your JVM project in Codex

Start with a read-only audit:

```text
$jvm-deslop-please audit
```

Codex starts with the relevant contracts, consumers and tests. A focused question can finish from source alone. For a component investigation, inspect its dependency neighborhood. Expand to project-wide reconstruction for systemic risks or a requested deep review. Investigation depth never grants edit permission.

For bundled analysis, review project rules first. Run `doctor`, then `bootstrap` for the selected engines. A cold cache requires authorized access to Maven Central. Keep reports outside the project. Without Java, continue with source, Git and saved evidence and state which checks remain unavailable.

## Using the skill in Codex

These are agent workflows. The CLI below supplies mechanical evidence for them.

| Mode | Example prompt | Behavior |
| --- | --- | --- |
| **Audit** | `$jvm-deslop-please audit` | Investigates without project writes. Saves external JSON when analyzer evidence is needed. |
| **Refactor** | `$jvm-deslop-please refactor current Git diff` | Establishes a baseline, fixes supported findings within scope, and reruns relevant checks. |
| **Evolve** | `$jvm-deslop-please evolve billing into a Gradle module, including settings and dependencies` | Tests the need for isolation, preserves contracts and migrates in verified groups within explicit authority. |
| **Guard** | `$jvm-deslop-please guard the billing package boundary` | Adds a regression test for an agreed dependency rule. |
| **Verify** | `$jvm-deslop-please verify against the saved baseline` | Compares current findings and native test results with an earlier run. |

### From findings to verified changes

The refactoring workflow connects architectural evidence with the project's existing behavior:

```mermaid
flowchart TD
    A["Inspect project and available inputs"] --> B["Establish behavioral baseline"]
    B --> C["Collect analyzer findings"]
    C --> D["Inspect code, call sites and contracts"]
    D --> E{"Is a scoped fix justified?"}
    E -->|No| F["Report findings"]
    E -->|Yes| G["Refactor within scope"]
    G --> H["Rerun relevant checks"]
    H --> I["Compare with baseline"]
```

The diagram illustrates the refactoring path, not a mandatory build or mutation sequence for read-only audits.

See the [finding taxonomy](references/findings.md) for the categories used to describe architectural problems.

## Analysis toolchain

The skill selects tools according to the available project inputs. Each analyzer supplies a different kind of evidence.

| Analyzer | Primary role |
| --- | --- |
| [ArchUnit](https://www.archunit.org/) | JVM bytecode dependencies, package boundaries and architectural rules |
| [Konsist](https://docs.konsist.lemonappdev.com/) | Kotlin source structure and architectural conventions |
| [Detekt](https://detekt.dev/) | Kotlin static analysis, complexity and code smells |
| [PMD / CPD](https://pmd.github.io/) | Java static analysis and token-based duplication detection |
| [jQAssistant](https://jqassistant.github.io/jqassistant/current/) | Graph-based investigation of software structure and dependencies |

The tools provide observations. Codex still needs to inspect the code and decide whether a finding represents an actual problem in that project.

For exact versions, input requirements and coverage, consult [tool integrations](references/tool-integrations.md).

## Standalone CLI

The analysis CLI can also be invoked directly from the skill directory, without issuing a Codex prompt.

### Inspect a subtree or saved graph without Java

```bash
python -B scripts/jvm_deslop.py inventory tests/fixtures/java-maven --under src/main/java/example/domain
python -B scripts/jvm_deslop.py query /tmp/jvm-baseline.json incoming --symbol example.domain.Invoice --limit 10
```

The second example requires an existing report. `inventory --under` bounds file discovery. `analyze --scope` and `--git-diff` filter findings while keeping full dependency context. A query reports producer coverage, source sampling and output truncation separately. An empty projection cannot prove independence.

### Inspect the environment

```bash
python scripts/jvm_deslop.py doctor /path/to/project
python scripts/jvm_deslop.py bootstrap /path/to/project --engine archunit
```

### Capture an analysis baseline

```bash
python scripts/jvm_deslop.py analyze /path/to/project --engine archunit --output /tmp/jvm-baseline.json
```

### Compare a subsequent analysis

```bash
python scripts/jvm_deslop.py verify /path/to/project --engine archunit --baseline /tmp/jvm-baseline.json --output /tmp/jvm-current.json
```

Replace `/path/to/project` with your project path. Keep reports outside the target repository. On Windows, use writable absolute paths instead of `/tmp`.

> [!WARNING]
> The CLI analyzes existing compiled classes. If those classes do not reflect the current source tree, bytecode findings may be stale. Run the project's build first when fresh bytecode evidence is required.

For Android variants or custom JVM build outputs, pass `--classes` with the selected class directories. See [CLI options and coverage](references/tool-integrations.md) for details.

## Acceptance tests

Run the standard-library suite from the skill directory with Python 3.11+ and Git. This covers Python orchestration, report interpretation, offline failures, scope, cache and graph behavior. Synthetic observations do not establish JVM compatibility.

```bash
python -B -m unittest discover -s tests -p "test_python.py"
```

For decision-only scenarios and paired project trials, see the [evaluation guide](tests/EVALUATION.md).

Run native acceptance with a JDK 21 toolchain including `javap`, Maven, Gradle 9.4.1 and Git. The full run includes the structural suite. Use the first command for structural checks alone or the second for the entire matrix.

```bash
python -B tests/acceptance.py --structural-only
python -B tests/acceptance.py
```

The suite builds isolated Java/Maven and Kotlin/Gradle fixtures and exercises all five analyzer families.

It checks:

- Read-only audit behavior.
- Offline replay.
- Refactoring with unchanged public JVM signatures.
- An architectural guard that fails before the fix and passes afterward.

If Gradle 9.4.1 is unavailable on `PATH` and in the wrapper cache, supply its executable using `--gradle`.

### Tested environments and coverage

| Environment | Documented coverage |
| --- | --- |
| Windows, JDK 21 | Historical full run on the earlier implementation. Revalidate the candidate before claiming native acceptance. |
| Linux | Project detection |
| Android / multiplatform | Input selection documented; outside the acceptance fixture matrix |

> [!NOTE]
> Documented support for selecting build outputs is not the same as full acceptance-test coverage for every build variant.

See [acceptance requirements](references/tool-integrations.md).

## Documentation

| Reference | Contents |
| --- | --- |
| [SKILL.md](SKILL.md) | Agent instructions and workflow |
| [Architecture engineering](references/architecture-engineering.md) | Ownership, target design, module decisions and deferred work |
| [Refactoring safety](references/refactoring-safety.md) | Behavioral baselines, guards and bytecode provenance |
| [Structural refactoring](references/structural-refactoring.md) | Relocation, visibility and build topology |
| [Finding taxonomy](references/findings.md) | Architectural finding categories |
| [Tool integrations](references/tool-integrations.md) | Analyzer versions, CLI options, coverage and acceptance requirements |

## Credits and license

The architecture questions behind this project are inspired by [Deterministic Machines’ deslop-please](https://github.com/deterministic-machines/deslop-please). This implementation brings those questions into the JVM ecosystem through Java and Kotlin analysis tools.

Released under the [MIT license](LICENSE).
