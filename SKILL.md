---
name: jvm-deslop-please
description: Audit JVM architecture, refactor Java or Kotlin while preserving behavior, add targeted architecture regression tests, or verify earlier findings. Use for dependency cycles, boundary violations, leaky interfaces, needless abstractions, and evidence-based architecture cleanup in Maven, Gradle, Spring Boot, Ktor, Android, and Kotlin Multiplatform JVM projects.
---

# JVM Deslop Please

Use evidence about ownership, callers and dependency direction to improve JVM architecture. Keep interfaces narrow enough to hide decisions their callers should never have to make. Preserve the project's contracts and architecture where they solve a real problem.

## Select the mode

- **AUDIT** is the default, including design critiques and requests to review a module or a diff. Read the applicable project instructions, inspect Git status and identify build roots. Keep all writes outside the project. Report the observed dependency map, ranked findings and minimal proposed fixes.
- **REFACTOR** requires a request to change code. Follow the baseline, change and verification workflow in [refactoring safety](references/refactoring-safety.md).
- **GUARD** requires a request for architecture regression tests. Encode an agreed boundary in the existing test setup and demonstrate the test can fail. See [refactoring safety](references/refactoring-safety.md).
- **VERIFY** compares a saved baseline with a new analysis and native check results. Reuse the scope, rule configuration and compiled variants. Check executable behavior before claiming preservation.

## Collect evidence

1. Run `python <skill-dir>/scripts/jvm_deslop.py doctor <project-root>`. Use the inventory to identify languages, build roots, source sets, existing architecture tests and missing inputs. Confirm the real build model when convention plugins, custom source sets or Android variants affect the scope.
2. Run `analyze <project-root> --output <absolute-path-outside-project>` with the same script. Select existing compatible project rules first. Add `--deny origin.package=target.package` only for a project-owned boundary. Use `--scope path` or `--git-diff [base]` to focus the report and keep dependency context. See [tool integrations](references/tool-integrations.md) for options, coverage and native integrations.
3. Inspect affected files, representative edges, consumer call sites and existing tests. Use [the finding taxonomy](references/findings.md) to distinguish observed facts, heuristics and architectural judgments. A package cycle proves the cycle at that grouping. Assess its cost and intended ownership before recommending a fix.
4. Keep the complete JSON local and summarize the important facts in the user's language. Include analyzer versions and coverage, incomplete or skipped tools and reasons, findings with evidence and severity, and a small map of the relevant components. For mutations, include changed files, BEFORE/AFTER evidence, native test results and remaining risks. Record agent judgments with the JSON schema in [the finding taxonomy](references/findings.md).

## Decide what to change

Follow actual data and control flow. Identify who decides, who owns state, who translates a representation and which decisions leak into callers. Prefer one coherent change that removes the cause. Keep a stable high fan-in API, a useful composition root, and separate look-alike logic with different invariants. Choose a proposed design by naming the concrete change or failure it makes easier to handle. Retain the existing design when the evidence does not justify moving a boundary.
