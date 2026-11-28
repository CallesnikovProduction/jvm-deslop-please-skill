---
name: jvm-deslop-please
description: Audit JVM architecture, refactor Java/Kotlin components and package boundaries while preserving behavior, add targeted architecture regression tests, or verify earlier findings. Use for dependency cycles, boundary violations, leaky interfaces, needless abstractions, and evidence-based architecture cleanup in Maven, Gradle, Spring Boot, Ktor, Android, and Kotlin Multiplatform JVM projects.
---

# JVM Deslop Please

Detect mechanically. Reason semantically. Refactor minimally. Verify behaviorally.

Use evidence about ownership, callers and dependency direction to improve JVM architecture. Keep interfaces narrow enough to hide decisions their callers should never have to make. Preserve the project's contracts and architecture where they solve a real problem.

## Select the mode

- **AUDIT** is the default, including design critiques and requests to review a module or a diff. Read the applicable project instructions, inspect Git status and identify build roots. Keep all writes outside the project. Report the observed dependency map, ranked findings and minimal proposed fixes.
- **REFACTOR** requires a request to change code. It permits justified L1 local, L2 component and L3 package changes within the authorized scope. L4 build-module or build-topology changes require explicit user authorization. Follow the baseline, change and verification workflow in [refactoring safety](references/refactoring-safety.md).
- **GUARD** requires a request for architecture regression tests. Encode an agreed boundary in the existing test setup and demonstrate the test can fail. See [refactoring safety](references/refactoring-safety.md).
- **VERIFY** compares a saved baseline with a new analysis and native check results. Reuse the scope, rule configuration and compiled variants. Check executable behavior before claiming preservation.

For L3/L4, read [structural refactoring](references/structural-refactoring.md) before choosing or moving a boundary. AUDIT and VERIFY remain non-mutating; GUARD retains its test-only scope. Choose the smallest sufficient level, without escalating merely because a larger restructuring is possible.

## Collect evidence

1. Complete mandatory bootstrap and toolchain preflight before architectural analysis. Run `python <skill-dir>/scripts/jvm_deslop.py doctor <project-root>`. Identify OS, Python, available JDK candidates from JAVA_HOME, PATH and known local toolchains, the selected runtime, build systems, languages and relevant modules. Select the smallest sufficient analyzer set for the requested scope and suspected defect. Run `bootstrap <project-root> --engine TOOL` with repeated engine flags for that selection. This provisions pinned tools under the skill's ignored `.tools/` directory, reuses installations and smoke-tests them. Record versions, installation/cache status, compatibility and coverage gaps. Continue with useful available evidence if provisioning fails and keep completeness claims within that coverage. Read [tool integrations](references/tool-integrations.md) for preflight details.
2. Run `analyze <project-root> --output <absolute-path-outside-project>` with the same script. Use the same explicit engine selection. Select existing compatible project rules first. Escalate to graph-wide analysis when local evidence cannot answer the architectural question. Repeat analysis only for a concrete verification benefit. Add `--deny origin.package=target.package` only for a project-owned boundary. Use `--scope path` or `--git-diff [base]` to focus the report and keep dependency context. See [tool integrations](references/tool-integrations.md) for options, coverage and native integrations.
3. Inspect affected files, representative edges, consumer call sites and existing tests. Use [the finding taxonomy](references/findings.md) to distinguish observed facts, heuristics and architectural judgments. A package cycle proves the cycle at that grouping. Assess its cost and intended ownership before recommending a fix.
4. Keep the complete JSON local and summarize the important facts in the user's language. Include analyzer versions and coverage, incomplete or skipped tools and reasons, findings with evidence and severity, and a small map of the relevant components. For mutations, include changed files, BEFORE/AFTER evidence, native test results and remaining risks. Record agent judgments with the JSON schema in [the finding taxonomy](references/findings.md).

## Decide what to change

Follow actual data and control flow. Identify who decides, who owns state, who translates a representation and which decisions leak into callers. Prefer one coherent change that removes the cause. Keep a stable high fan-in API, a useful composition root, and separate look-alike logic with different invariants. Choose a proposed design by naming the concrete change or failure it makes easier to handle. Retain the existing design when the evidence does not justify moving a boundary.


## Choose a treatment

A correct symptom report still needs a causal explanation for the proposed treatment. Before editing, identify the violated invariant, trace the decision and state ownership through callers, and explain how the change removes the cause. Compare retaining the structure with the smallest viable correction. State the behavioral check that could disprove the proposed fix. See the treatment review in [refactoring safety](references/refactoring-safety.md).

Follow existing project conventions. Introduce or migrate an architectural style only when a demonstrated problem requires it. DDD, Clean Architecture, Hexagonal Architecture, CQRS, SOLID and design patterns supply optional design ideas with specific trade-offs.

Keep a scoped refactor focused on its verified cause. Request approval if resolving it substantially expands the authorized edit scope. Method extraction, class splitting, indirection and package moves must improve semantic cohesion, ownership or comprehensibility. Reducing metrics or finding counts alone does not justify an edit.

Stop automated architectural mutations when a meaningful behavioral baseline cannot be established. Continue in AUDIT and record missing verification. The existing explicit unverified-refactor exception applies only to L1/L2; it does not bypass the L3/L4 baseline gate.

Bytecode findings describe the compiled artifact. Mark freshness as stale or unverified when its provenance cannot be established, and rebuild after source changes before verifying a source-level fix. Pre-change compiled outputs cannot verify that fix.
