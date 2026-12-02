# Structural refactoring (L3/L4)

Use this reference inside the existing REFACTOR baseline/change/VERIFY workflow, not as a separate verification gate. L1 changes expressions, methods and control flow; L2 changes class responsibilities/dependencies; L3 changes packages and class placement; L4 changes Maven/Gradle modules, build topology or inter-module dependencies. L4 requires explicit user authorization for that topology change; natural-language authority in the original request persists within its agreed scope. A broad cleanup request alone does not supply it.

## Eligibility and baseline

Name the concrete evidence: verified cycle, responsibility leakage, exposed implementation details, incorrect dependency direction, a misplaced component violating an established boundary, independently cohesive responsibilities, or unnecessary subsystem coupling. Trace representative incoming/outgoing edges and their owners. Reuse the analyzer graph and finding evidence, not another repository-wide scan.

Prefer an adequate existing location; create, split, merge or remove boundaries when required by the sufficient target. Read [architecture engineering](architecture-engineering.md) for target and module decisions. File counts, naming symmetry and imitation of architectural styles are insufficient. Introduce an interface, factory, adapter, facade or service layer only for a demonstrated necessity. Retain the structure when the smallest viable correction does not require moving it.

Before editing, inspect Git status and staged/unstaged diffs, identify authorized paths and preserve user work. Establish the meaningful native compile/test baseline required by refactoring safety, save analyzer JSON with scope/rules/variant and bytecode provenance, and record the intended dependency change and falsifying behavioral check. If the baseline fails or cannot be established, stop L3/L4 mutations and continue source-only AUDIT. If user changes block compilation, propose an isolated worktree representing the relevant inputs; never silently test HEAD as the user's current state.

## Before every class relocation

Inspect applicable risks and record evidence or a reason a check is inapplicable. Group checks by the actual project technology; do not load all tool manuals or run every analyzer.

| Area | What can change on relocation |
| --- | --- |
| Dependencies and access | Incoming/outgoing callers, imports and fully qualified references; package-private types, constructors, fields and methods; protected inheritance and same-package access; Kotlin `internal`, friend/source-set boundaries and Java interoperability. |
| JVM contract | Public binary class names and descriptors, nested classes and Kotlin file facades/`@JvmName`; observable external consumers and test fixtures. Public visibility does not by itself establish a published API, but an unobserved consumer is a coverage gap. Preserve stable public identities; relocating an external contract requires separate authorization and compatible migration, beyond a behavior-preserving move. |
| Dynamic wiring | Reflection and dynamic class loading, ServiceLoader and `META-INF/services`, DI/component scanning and qualifiers, manifests/external entrypoints, JNI/native names and generated callers. Search registrations/configuration/resources as well as source. |
| Data and resources | Serialization class/type names, persistence mappings, package-relative resource lookup and resource relocation. Check observable runtime discovery, not only imports. |
| Build and modules | Maven/Gradle source sets, test fixtures and module dependencies; JPMS `exports`, `opens`, `requires` and split-package risks where applicable. Inspect declared topology before any L4 proposal. |

Do not respond to relocation-induced access failures by making internal APIs public indiscriminately. If substantial API exposure, contract changes or unrelated restructuring is needed, reconsider the boundary. Unknown dynamic consumers require investigation or an explicit incomplete result, not an assumption that no references exist.

## Mutation and evidence

Move files and necessary references/resources together as one coherent group. Preserve public contracts, observable behavior, source encoding and executable permissions; avoid cosmetic rewrites and unrelated build edits. Preserve existing staged/unstaged changes and untracked files. Never use blanket checkout/reset/clean or overwrite a user-edited file to undo a move.

Use the existing refactoring-safety checks after each group: native compilation of affected source sets/modules, targeted regression/characterization tests, fresh bytecode analysis with equivalent configuration, dependency-edge comparison, applicable JVM signatures/identities, and rename-aware diff review (`git diff --find-renames` and staged equivalent). Run the risk-appropriate final native gate once the groups pass. A disappeared edge or successful compile alone proves neither behavior nor architecture. Record the expected ownership/direction change alongside raw edge changes.

For concurrency, security, transactions, persistence and resource ownership/cleanup, consider a targeted negative control showing that the regression test detects the protected failure. Use an isolated fixture or agent-owned temporary change; never weaken assertions. Consider an existing architecture test to prevent reintroducing the eliminated cycle, wrong direction or internal-package access. Keep guards narrow and use the existing GUARD contract.

Attribute failures to baseline versus mutation. Repair only attributable failures within scope. If a group remains unverifiable, safely undo only agent-owned changes or stop with an explicit incomplete result. Report unrelated failures and external/platform compatibility gaps. Do not claim compatibility with consumers or scenarios that were not checked.

## Efficient handoff

Report the selected level, violation and evidence, chosen/existing destination, expected versus observed dependency change, changed files, baseline/current native check results, analyzer coverage/skips and remaining limitations. Reuse inventory, scope selection, `--exclude`, graph JSON and VERIFY edge deltas. Exclude generated/retained copies and temporary worktrees from production analysis unless the task requires them; inspect actual custom source sets. Explore candidates from scoped evidence, without repeated full builds. Token savings from conditional loading and reused output are expected, not measured unless an experiment establishes them.
