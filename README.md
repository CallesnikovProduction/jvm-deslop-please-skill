<p align="center">
  <img src="assets/jvm-deslope-logo.png" width="100%" alt="jvm-deslope-logo">
</p>

<h1 align="center">JVM Deslop Please</h1>

<p align="center">
  A Codex skill for auditing and refactoring Java and Kotlin architecture. Use it to trace dependency cycles, verify package boundaries, and decide whether a proposed abstraction hides a real implementation decision. During refactoring, Codex checks the application's existing behavior against a baseline.
</p>

## Install

You need Python 3.11+, a JDK 17+ for the analyzers, and Git for the clone and diff-scoped audits. The first analysis downloads the applicable tools from Maven Central and caches them outside your project. Maven and Gradle are needed for the corresponding native build and test steps.

On macOS or Linux, run:

```bash
skill_home="${CODEX_HOME:-$HOME/.codex}"
mkdir -p "$skill_home/skills"
git clone https://github.com/CallesnikovProduction/jvm-deslop-please-skill.git "$skill_home/skills/jvm-deslop-please"
```

On Windows, run in PowerShell:

```powershell
$skillHome = if ($env:CODEX_HOME) { $env:CODEX_HOME } else { Join-Path $HOME '.codex' }
$skills = Join-Path $skillHome 'skills'
New-Item -ItemType Directory -Force -Path $skills | Out-Null
git clone https://github.com/CallesnikovProduction/jvm-deslop-please-skill.git (Join-Path $skills 'jvm-deslop-please')
```

Open Codex in the JVM project and invoke `$jvm-deslop-please audit`.

## Use it in Codex

| Prompt | What Codex does |
| --- | --- |
| `$jvm-deslop-please audit` | Inventories the project, audits its architecture without writing into it, and saves a JSON report outside the project. |
| `$jvm-deslop-please refactor current Git diff` | Establishes a baseline, fixes supported findings within scope, and reruns the relevant checks. |
| `$jvm-deslop-please guard the billing package boundary` | Adds a regression test for an agreed dependency rule. |
| `$jvm-deslop-please verify against the saved baseline` | Compares new findings and native test results with the earlier run. |

The skill selects from ArchUnit, Konsist, Detekt, PMD/CPD, and jQAssistant based on the inputs available. A bytecode edge can demonstrate a dependency. A complexity finding or an unused import still needs a look at the call sites and contracts. [Finding taxonomy](references/findings.md)

## Run the CLI directly

From the skill directory, substitute your project path and keep the reports outside that project:

```text
python scripts/jvm_deslop.py doctor /path/to/project
python scripts/jvm_deslop.py analyze /path/to/project --output /tmp/jvm-baseline.json
python scripts/jvm_deslop.py verify /path/to/project --baseline /tmp/jvm-baseline.json --output /tmp/jvm-current.json
```

Use a writable absolute path in place of `/tmp` on Windows. The CLI analyzes existing compiled classes. Run the project's build first when you want fresh bytecode findings. For Android variants and custom JVM outputs, pass `--classes` with the selected class directories. [CLI options, tool versions, and coverage](references/tool-integrations.md)

## Run the acceptance tests

`python -B tests/acceptance.py` builds isolated Java/Maven and Kotlin/Gradle fixtures. The suite uses all five analyzers and checks read-only audit behavior, offline replay, a refactor with unchanged public JVM signatures, and a guard that fails before the fix and passes afterward. If Gradle 9.4.1 is absent from PATH and the wrapper cache, pass its executable with `--gradle`. [Acceptance requirements](references/tool-integrations.md)

The full suite ran on Windows with JDK 21. Linux coverage includes project detection. Android and multiplatform build variants have documented input selection and are outside the fixture matrix.

## Credits and license

This project takes its architecture questions from [Deterministic Machines’ deslop-please](https://github.com/deterministic-machines/deslop-please). The JVM implementation uses Java and Kotlin analysis tools. [MIT license](LICENSE)
