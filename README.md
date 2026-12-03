<p align="center">
  <img src="assets/jvm-deslope-logo.png" width="100%" alt="JVM Deslop Please">
</p>

<h1 align="center">JVM Deslop Please</h1>

<p align="center">
  <strong>Understand architecture. Reduce complexity. Preserve behavior. Evolve deliberately.</strong>
</p>

<p align="center">
  An adaptive architecture engineering skill for Codex, built for evidence-driven Java and Kotlin audits, refactoring, and structural evolution.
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
  <a href="#adaptive-investigation">Investigation</a> ·
  <a href="#analysis-toolchain">Toolchain</a> ·
  <a href="#standalone-cli">CLI</a> ·
  <a href="#evidence-aware-verification">Verification</a> ·
  <a href="#acceptance-tests">Tests</a>
</p>

---

## Why this skill exists

A codebase can compile, pass its tests, and still become increasingly difficult to change. Dependency cycles accumulate, package boundaries blur, and layers of delegation appear without hiding any meaningful implementation decision.

JVM Deslop Please combines JVM-specific analysis with semantic engineering judgment. It helps Codex reconstruct dependencies, examine ownership and contracts, distinguish useful abstractions from unnecessary indirection, and make justified changes without losing existing behavior.

It is not a formatter, a linter wrapper, or a prescription for a particular architectural style. It can investigate a single TODO, repair a component boundary, or support an explicitly authorized structural migration. The investigation grows with the problem, not with the size of the repository by default.

- **Adaptive investigation:** choose the smallest sufficient investigation, expanding when evidence or risk warrants it.
- **Semantic architecture:** examine responsibilities, consumers, dependency direction, lifecycle, and public contracts before choosing a design.
- **Targeted evidence:** select relevant analyzers and query saved dependency graphs instead of repeatedly scanning or loading entire reports.
- **Structural evolution:** support justified relocation, decomposition, consolidation, and build-topology changes within explicit authority.
- **Conservative verification:** distinguish confirmed resolution from missing, incomparable, or heuristic evidence.

> [!NOTE]
> A dependency edge is evidence of a dependency, not automatically a design defect. Analyzer observations require interpretation in the context of the project's contracts and intended architecture.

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

Codex selects an investigation depth based on the request, evidence, and risk. A focused question may finish from source alone. Bundled analysis is optional when the available evidence is sufficient.

When bundled analysis is needed, inspect project-owned rules first, run `doctor`, then `bootstrap` for the selected engines. A cold cache requires authorized access to Maven Central. Keep reports outside the target project. Without Java, continue with source, Git, local inventory, and saved evidence, explicitly identifying unavailable checks.

## Using the skill in Codex

These are agent workflows. The CLI below supplies mechanical evidence for them.

| Mode | Example prompt | Behavior |
| --- | --- | --- |
| **Audit** | `$jvm-deslop-please audit` | Investigates without project writes. Saves external JSON when analyzer evidence is needed. |
| **Refactor** | `$jvm-deslop-please refactor current Git diff` | Establishes a baseline, fixes supported findings within scope, and reruns relevant checks. |
| **Evolve** | `$jvm-deslop-please evolve billing into a Gradle module, including settings and dependencies` | Tests the need for isolation, preserves contracts and migrates in verified groups within explicit authority. |
| **Guard** | `$jvm-deslop-please guard the billing package boundary` | Adds a regression test for an agreed dependency rule within authorized scope. |
| **Verify** | `$jvm-deslop-please verify against the saved baseline` | Compares current evidence with a saved baseline and reviews relevant native test results without modifying the project. |

## Adaptive investigation

Investigation depth, operation mode, and mutation authority are independent. A deep audit does not grant permission to edit, and a local request does not automatically require a whole-project analyzer run.

| Profile | Typical use | Investigation |
| --- | --- | --- |
| **Focused** | A TODO, suspicious method, or local defect | Relevant source, contracts, callers, and tests; no default full scan or delegation. |
| **Scoped** | A component, package boundary, or Git diff | A bounded dependency neighborhood, selected analyzers where needed, and relevant integration checks. |
| **Deep** | Systemic architectural friction or structural evolution | Project-wide reconstruction, targeted graph exploration, and independent subagent investigations when available and useful. |

Escalate when the current evidence is insufficient, cross-component contracts are affected, or the risk warrants broader inspection. Narrow the investigation again when the question is answered. Reuse evidence only while its provenance remains applicable; avoid redundant scans, builds, provisioning, and delegation.

### Example requests

```text
$jvm-deslop-please investigate the TODO in InvoiceService; keep the change local
$jvm-deslop-please audit the billing component and its dependency boundaries
$jvm-deslop-please perform a deep architecture audit; do not modify the project
$jvm-deslop-please evolve billing into a Gradle module while preserving public contracts
```

The skill distinguishes a justified local correction from a problem that requires architectural change. Structural migrations require appropriate authority and behavioral baselines. Ordinary scope is frozen during final verification and reopened only for material failures.

### From evidence to verified changes

```mermaid
flowchart TD
    A["Inspect intent, contracts and risk"] --> B["Choose investigation depth and evidence"]
    B --> C["Inspect source, dependencies and findings"]
    C --> D{"Is a change justified and authorized?"}
    D -->|No| E["Report evidence and limitations"]
    D -->|Yes| F["Establish relevant behavioral baseline"]
    F --> G["Design and implement a sufficient change"]
    G --> H["Rerun relevant native and structural checks"]
    H --> I["Compare evidence and review remaining risks"]
```

This diagram illustrates the decision and refactoring path, not a mandatory build or mutation sequence for every request. For structural changes, establish the required baseline before mutation.

See the [architecture engineering guide](references/architecture-engineering.md), [refactoring safety](references/refactoring-safety.md), and [finding taxonomy](references/findings.md).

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

### Evidence and cache integrity

Bundled analyzers use pinned versions and external caches. Provisioning checks artifact integrity and compatibility; new downloaded archives, classpaths, extracted distributions, and plugin repositories retain local digest receipts. Legacy caches remain usable with structural and archive payload CRC checks where applicable, but do not acquire invented digest provenance. Detected invalid cached results or inconsistent artifacts are rejected rather than treated as clean evidence.

Offline execution uses previously cached tools and results. `--fresh` reruns analysis using cached distributions; project-owned configurations bypass result reuse. Local digest receipts detect changes to trusted cached content, not the authenticity of an untrusted cache. A successful bootstrap establishes compatibility for its smoke inputs, not universal project coverage.

## Standalone CLI

The analysis CLI can also be invoked directly from the skill directory, without issuing a Codex prompt.

### Inspect a subtree or saved graph without Java

```bash
python -B scripts/jvm_deslop.py inventory tests/fixtures/java-maven --under src/main/java/example/domain
python -B scripts/jvm_deslop.py query /tmp/jvm-baseline.json incoming --symbol example.domain.Invoice --limit 10
```

The query requires an existing report. `inventory --under` bounds file discovery. `analyze --scope` and `--git-diff` filter findings while keeping full dependency context; they do not imply a subtree-only analyzer run.

### Explore architecture through saved graphs

```bash
python -B scripts/jvm_deslop.py query /tmp/jvm-baseline.json outgoing --symbol example.domain.Invoice
python -B scripts/jvm_deslop.py query /tmp/jvm-baseline.json path --symbol example.domain.Invoice --to example.storage.Store
python -B scripts/jvm_deslop.py query /tmp/jvm-baseline.json cycles
python -B scripts/jvm_deslop.py query /tmp/jvm-baseline.json members --symbol example.domain.Invoice --limit 10
```

Available views: `incoming`, `outgoing`, `path`, `cycles`, `members`, `fields`, and `hotspots`. Queries are bounded, deterministic where applicable, and run without Java. They expose producer coverage, provenance metadata, source sampling, and output truncation so an empty or partial projection is not mistaken for proof of independence.

Package and slice relationships are derived from canonical bytecode dependency observations using shared grouping rules. A contradictory package projection cannot establish cycle resolution; cycle queries can reconstruct canonical cycles while marking inconsistent coverage as partial. Malformed class-edge evidence is rejected.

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

## Evidence-aware verification

Verification compares observations only when their producers, configuration, scope, and input coverage are sufficiently comparable. It does not treat a smaller finding count as proof of architectural improvement.

| Evidence | Verification behavior |
| --- | --- |
| Deterministic finding | May be marked `resolved` when the observation disappears and comparable evidence supports resolution. |
| Heuristic finding | Disappearance, ranking changes, or line-based identity changes do not automatically establish a semantic correction. |
| Missing or inconsistent evidence | Remains `unverified`; an unavailable observation is not a clean result. |
| Effective analyzer configuration | Local nested PMD rulesets contribute to configuration identity. Unknown dependencies and project Detekt YAML remain unverified for automatic resolution. |
| Compiled input coverage | Source and class inventories help detect missing compiled output for retained sources. Intentional removals and relocations are supported without requiring equal class counts. |

Class identity and `SourceFile` metadata can be inspected directly from class files without executing them. This helps associate compiled observations with source files, but does not prove build freshness or completeness. Ambiguous source mappings and structural changes may require additional native evidence. A newly observed type in an edited source is supporting evidence of a possible rename, not proof of intent.

Older reports remain readable but may lack the metadata needed for automatic resolution. Capture a fresh baseline when necessary. Native tests, API checks, framework wiring, and architectural guards remain essential where applicable; graph comparison alone cannot prove behavioral or ABI compatibility.

See [tool integrations](references/tool-integrations.md) and [refactoring safety](references/refactoring-safety.md) for the precise evidence contracts.

## Acceptance tests

Run the standard-library suite from the skill directory with Python 3.11+ and Git. This covers Python orchestration, report interpretation, offline failures, scope, cache and graph behavior. Synthetic observations do not establish JVM compatibility.

```bash
python -B -m unittest discover -s tests -p "test_*.py"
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

### Latest reported validation

The reliability-refinement candidate based on `c4196d6` was reported to pass the following checks in the Windows development environment:

| Check | Reported result |
| --- | --- |
| Python regression suite | 72/72 passed |
| Offline analyzer bootstrap | All five analyzer families passed |
| Java acceptance | 17/17 before and after refactoring |
| Kotlin acceptance | 2/2 passed |
| Structural acceptance | 3/3 passed |
| Architectural guard, offline replay, API preservation, error paths | Passed |
| Skill validation and diff checks | Passed |

The regression suite covers contradictory graph projections, heuristic identity changes, effective configuration dependencies, compiled input loss, archive corruption, and interrupted or concurrent cache provisioning. These are reported development-run results, not a continuously verified CI status or a guarantee for every JVM project. Revalidate after changes.

### Tested environments and coverage

| Environment | Documented coverage |
| --- | --- |
| Windows | Full native acceptance reported for the reliability-refinement candidate; earlier full run documented with JDK 21. |
| Linux | Project detection |
| Android / multiplatform | Input selection documented; outside the acceptance fixture matrix |

> [!NOTE]
> Documented support for selecting build outputs is not the same as full acceptance-test coverage for every build variant. Real-project evaluation of investigation efficiency and architecture decisions is described in the [evaluation guide](tests/EVALUATION.md), not established by the synthetic fixture suite.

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

The architecture questions behind this project are inspired by [Deterministic Machines’ deslop-please](https://github.com/deterministic-machines/deslop-please). This implementation brings those questions into the JVM ecosystem through Java and Kotlin analysis tools, adaptive investigation, and evidence-aware architectural engineering.

Released under the [MIT license](LICENSE).
