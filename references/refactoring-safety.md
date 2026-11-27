# Refactor, Guard and Verify

## Refactor

1. Identify the owner, allowed edit area and exposed contracts first. Preserve existing worktree changes. A run scoped to the Git diff may inspect dependencies outside the diff. Limit edits to the authorized scope.
2. Establish a baseline using the project's ordinary build and test commands, including relevant integration tests. Record compile/test results, the analyzer JSON, variant and API evidence. Use `--junit` to attach the current run's JUnit XML counts. Compare actual task exits and report timestamps. Old XML can misrepresent a failed build. If a meaningful baseline is blocked, complete the audit and leave behavior preservation unverified.
3. For each change, identify the evidence, impacted callers, responsibility, smallest fix and targeted check. Use a BEFORE/AFTER Mermaid diagram when dependency direction or ownership changes substantially. Prefer removing a redundant hop or concentrating an existing invariant before introducing an interface. Add a characterization test when the affected contract has no sufficient observable test.
4. Apply independent changes in small groups. Retest the touched behavior and run the same relevant analyzers after recompiling. Repair failures introduced by the change or revert only the edits made for that group. Avoid upgrades, suppressions, weaker assertions, broader visibility and mechanical package moves as shortcuts.
5. Verify compilation, unit and applicable integration tests, architecture tests and contract checks on the resulting state. Run `verify` with identical rules, grouping, source coverage and compiled variants. Findings cannot count as resolved when their producer or configuration is missing or changed. Document pre-existing failures, changes to coverage and all unresolved findings.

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

Encode an already accepted invariant and target its real source set or bytecode. For example, add a JUnit ArchUnit rule using `slices().matching("com.example.(*)..").should().beFreeOfCycles()` only when those slices represent the intended ownership boundaries. For Kotlin source layout, use Konsist against the relevant production source set. Add the dependency in test scope only when the project lacks an equivalent. Confirm classes or declarations were actually imported and the test executes in normal CI. Demonstrate a failing forbidden edge using a small temporary negative fixture and a passing test on the intended structure. Choose assertions about dependencies and visibility that survive harmless implementation changes.
