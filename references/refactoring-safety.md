# Refactor, Guard and Verify

## Refactor

EVOLVE adds target design and migration sequencing, using these same gates and authority boundaries. See [architecture engineering](architecture-engineering.md).

1. Identify the owner, allowed edit area and exposed contracts first. Preserve existing worktree changes. A run scoped to the Git diff may inspect dependencies outside the diff. Limit edits to the authorized scope.
2. When coverage is insufficient, first attempt scoped characterization/contract/smoke observations within authority. Establish a baseline using the project's ordinary build and test commands, including relevant integration tests. Record compile/test results and applicable variant, API and analyzer evidence. Use `--junit` to attach the current run's JUnit XML counts. Compare actual task exits and report timestamps. Old XML can misrepresent a failed build. If a meaningful behavioral baseline is blocked, stop automated architectural mutations and continue in AUDIT. The explicit unverified-refactor exception applies only to L1/L2: obtain user authorization and record the gap. L3/L4 require an established baseline; use the [structural protocol](structural-refactoring.md) within this same workflow.
3. For each change, identify the evidence, impacted callers, responsibility, architecturally sufficient fix and targeted check. Use a BEFORE/AFTER Mermaid diagram when dependency direction or ownership changes substantially. Prefer removing a redundant hop or concentrating an existing invariant before introducing an interface. Add a characterization test when the affected contract has no sufficient observable test.
4. Apply independent changes in small groups. Retest the touched behavior and run the same relevant analyzers after recompiling. Attribute failures against the baseline. Repair only failures introduced by the change; preserve and report unrelated failures. If verification cannot be completed, revert only agent-owned edits for that group or stop with an explicit incomplete result. Never discard user-owned staged, unstaged or untracked work. Avoid upgrades, suppressions, weaker assertions, broader visibility and mechanical package moves as shortcuts. After each coherent structural mutation compile affected source sets, run targeted tests, rebuild bytecode and compare dependency edges and applicable public JVM identities/signatures before proceeding. Inspect rename-aware diffs and preserve encoding and executable permissions. Never use stale outputs to verify a move.
5. Verify compilation, unit and applicable integration tests, architecture tests and contract checks on the resulting state. When comparing analyzer reports, run `verify` with identical rules, grouping, source coverage and compiled variants. Findings cannot count as resolved when their producer or configuration is missing or changed. Document pre-existing failures, changes to coverage and all unresolved findings.

## Behavioral contracts to inspect

| Boundary | Evidence to preserve |
| --- | --- |
| Public API | Java/Kotlin callers, checked exceptions, overload resolution and binary signatures when published. Verify ABI tools or `javap` as appropriate. |
| Web or messaging | Endpoints, payloads, serialization keys and defaults, status/error mapping, event order and delivery semantics. |
| Storage and security | Schema and migrations, transaction boundaries and rollback, persistence mappings, authentication, authorization and side effects. |
| Spring Boot and Ktor | Bean discovery, qualified injections, proxies, lifecycle, routing/plugins, request handling and failure order. Moving a Spring method can remove effective interception. |
| Android and Kotlin | Activities, services, manifests and startup, variant behavior, coroutine cancellation, cancellation propagation, scope ownership, dispatchers and concurrency. |
| Hidden callers | Reflection, Jackson/JPA/Hibernate, ServiceLoader, JNI, annotation processing, KSP/KAPT and generated callers. Inspect registrations, resources, manifests and consumer code before removal. |

## Guard

Encode an already accepted invariant and target its real source set or bytecode. For example, add a JUnit ArchUnit rule using `slices().matching("com.example.(*)..").should().beFreeOfCycles()` only when those slices represent the intended ownership boundaries. For Kotlin source layout, use Konsist against the relevant production source set. For an explicitly requested GUARD, add a dependency in test scope only when the project lacks an equivalent and the boundary warrants it. After a significant structural fix, consider a narrow guard in the existing infrastructure; do not introduce a framework solely for a trivial boundary. Confirm classes or declarations were actually imported and the test executes in normal CI. Demonstrate a failing forbidden edge using a small temporary negative fixture and a passing test on the intended structure. Choose assertions about dependencies and visibility that survive harmless implementation changes.


## Treatment review

Record the observed symptom, the causal hypothesis, the invariant to preserve, the smallest coherent remedy, and the check that could refute it. Examine representative consumers and framework wiring before accepting the hypothesis. A removed graph edge can leave policy duplication or introduce a dependency in the wrong owner. A collapsed wrapper may remove a transaction, retry or cancellation boundary. Check those consequences against the baseline before deciding the treatment succeeded.

Preserve the agreed edit scope. Inspect external dependencies as context and request approval before a necessary change substantially expands the scope. Leave unrelated findings for a later task.

Treat native build scripts, analyzer plugins and generated tooling as executable project code. Review the selected tasks and configuration. An isolated copy still has network access and may affect external systems. Deployment, publishing, migrations and destructive tasks require explicit authorization.

## Bytecode provenance

For each bytecode run, associate the artifact with the source fingerprint, selected variant, build command and successful completion. Timestamp checks provide warning signals and cannot establish provenance on their own. Mark findings stale when inputs are known to differ and unverified when provenance is unavailable. The CLI's existing timestamp warning is a partial check. Treat a completed analyzer status as evidence about that artifact until the build provenance is established.

After an edit, compile the changed inputs and rerun relevant bytecode checks. Preserve baseline/current artifact identities and compare equivalent coverage. Do not mark a source-level finding fixed using pre-change classes or interpret missing class outputs as resolution.
