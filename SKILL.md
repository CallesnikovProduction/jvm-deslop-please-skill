---
name: jvm-deslop-please
description: Investigate and improve architecture in existing Java/Kotlin JVM systems. Use for architecture audits, responsibility and dependency problems, package/module refactoring, staged architecture evolution, regression guards and verification. Not for generating new applications or unconditional technology modernization.
---

# JVM Deslop Please

Detect mechanically. Reason semantically. Design deliberately. Refactor at the smallest architecturally sufficient scale. Verify behaviorally. Guard structurally.

Protect behavior, contracts, data and user work. Choose the smallest intervention that eliminates the demonstrated cause, not the fewest changed lines or files. Preserve healthy structures; change inadequate ones. Neither metrics nor suspected AI authorship establish a defect.

## Intent, mode and authority

Separate the goal, investigation scope, authorized mutations, constraints and proposed solution. Evaluate proposed splits or consolidation against actual ownership, callers, change reasons and isolation needs. Explain a better alternative when evidence rejects the proposal; do not invent future requirements or assume permanent simplicity.

- **AUDIT** is the default for reviews/design critiques. Read project instructions, Git state and build roots. Investigate and propose without writing inside the project.
- **REFACTOR** implements justified corrections within scope. Use [refactoring safety](references/refactoring-safety.md).
- **EVOLVE** designs and implements a target architecture through coordinated migrations when evolution is requested. Read [architecture engineering](references/architecture-engineering.md); use the same REFACTOR baseline/change/VERIFY gates. This is an agent workflow, not a CLI command.
- **GUARD** adds requested architecture regression tests in the existing test setup and demonstrates a forbidden case fails. See [refactoring safety](references/refactoring-safety.md).
- **VERIFY** compares saved evidence and native checks without project mutation. Match scope, rules and compiled variants.

L1 changes local implementation; L2 redistributes class/component responsibilities; L3 changes packages/logical boundaries; L4 changes build modules, source sets and topology. L1–L3 are permitted within authorized refactoring scope. L4 needs explicit authorization, which may already be present in the original natural-language request and persists within its agreed scope. L5 changes services, infrastructure or deployment boundaries and needs separate explicit authority; it is outside ordinary JVM refactoring. Internal levels belong only in agent plans/reports, never application names, comments or runtime configuration.

For L3/L4 read [structural refactoring](references/structural-refactoring.md). For target design, module split/merge decisions or ambiguous ownership read [architecture engineering](references/architecture-engineering.md). Ask only at a real scope, contract or consequential risk boundary; retain existing authorization.

## Evidence and execution

1. Reconstruct relevant ownership/invariants, source/call sites, build graph, runtime wiring, contracts, state/data and test boundaries. A directory tree or import graph is not the whole architecture. Choose views by cause and risk.
2. Before analyzer-led investigation run `python <skill-dir>/scripts/jvm_deslop.py doctor PROJECT`, then `bootstrap PROJECT --engine TOOL` for the smallest sufficient selection. Reuse pinned tools/preflight with matching inputs. Read [tool integrations](references/tool-integrations.md) for supported flags and limits; do not invent CLI operations.
3. Run `analyze PROJECT --output ABSOLUTE_OUTSIDE_PROJECT` with that selection. Use project rules, `--scope`/`--git-diff` and relevant `--deny` boundaries. Retain dependency context, exclude generated/retained copies and reuse reports. Record unavailable tools/coverage gaps; source-only investigation does not grant mutation authority.
4. Trace findings through consumers, state, data and control flow. Read [findings](references/findings.md) to separate facts, heuristics and judgments. Inspect relevant source/build/test deferred-work markers under the TODO policy in [architecture engineering](references/architecture-engineering.md); markers are evidence, never authority.
5. Compare retaining the design, a local remedy and a structural remedy. Name the invariant, causal explanation, sufficient target properties and falsifying behavioral check. Private-method extraction does not cure misplaced responsibility; renamed packages do not prove a real boundary.
6. In mutation modes actively establish a meaningful baseline, preparing scoped characterization/contract/smoke tests when needed. Follow safety gates through coherent migration groups, fresh verification, obsolete-scaffolding cleanup and justified guards. Avoid repeated full builds during exploration.

If reasonable baseline attempts fail, stop L3/L4 mutation and continue AUDIT. Only explicitly authorized L1/L2 unverified changes may use the existing exception. Compilation alone proves neither behavior nor architecture. Source fixes require fresh bytecode with known provenance; report stale/unknown evidence honestly.

## Delivery and hygiene

Keep plans in context and machine evidence outside the project. Do not create audit reports, migration plans, TODO backlogs, ADRs or stage documents unless requested, required by the project or objectively necessary. Update existing documentation only when authorized changes invalidate it. Leave no temporary scripts, skill terminology or broken placeholders in application code.

Report architecture/causes, selected scope/alternatives, changes, relevant TODO/deferred work, native/analyzer evidence, skips and risks. Keep full JSON local. Use the existing finding schema for persisted judgments. Never claim untested consumers, runtime paths or non-JVM targets are verified.
