# Architecture findings

| ID | Evidence that changes a decision |
| --- | --- |
| MODULE_CYCLE | Trace both directions in a real strongly connected component. State the grouping and distinguish package cycles from build-module cycles. |
| TANGLE | Trace dependencies that spread a decision across owners. Check whether edges actually impose coordinated change. |
| FIELD_LEAK | Find callers that depend on mutable storage layout, ordering, sentinels or other implementation details. Direct bytecode reads are leads. Stable DTO and serialization contracts often expose fields intentionally. |
| SHALLOW_MODULE | Show how much policy each caller must learn and which decisions a new boundary would internalize. Forwarding at a process or representation boundary can be useful. |
| BOUNDARY_VIOLATION | Identify the owning contract and show the direct edge or wiring that violates it. A declared import may be unused. |
| GOD_CLASS | Demonstrate independently changing responsibilities, separate callers or conflicting state ownership. Size is a lead. |
| LOW_COHESION | Show operations that share little state or few invariants and change for unrelated reasons. |
| OVERENGINEERING | Trace abstraction hops and what variation or decision each owns. Count the live implementations, extension contracts and switching cost before collapsing one. |
| DUPLICATION | Confirm whether the copies implement the same policy and should change together. Record material differences. |
| DEAD_CODE | Look for dynamic registration, cross-module callers and code generation. A static report is a lead. |
| EXCESSIVE_COMPLEXITY | Trace a broken or hard-to-change flow against its contract. Prefer simplification that clarifies the invariant or reduces failure paths. |
| DEPENDENCY_HOTSPOT | Consider fan-in and fan-out separately. A highly reused stable API or an intentional composition root may be healthy. |

The CLI reports `deterministic` observed bytecode checks, and `heuristic` metric or syntax candidates. Architectural findings inferred from reading call sites use `judgment` until checked. Distinguish the observed facts from the predicted maintenance or runtime consequence. Raise severity only when impact warrants it. Group duplicate reports that describe the same edge or occurrence and retain all analyzer evidence. Keep independent occurrences and competing explanations identifiable. Cycles from both bytecode engines share one finding. Multiple source rules at the same line may share evidence. IDs using line-based locations can change when code moves. Verify such pairs manually. Never assign findings an overall architecture score.

Test the proposed explanation before editing. For a cycle, follow the edges from callers and inspect what decision travels in both directions. A new interface in the wrong owner can rename the dependency while preserving the coordination cost. For a shallow module, compare what callers need to know before and after removing a forwarding hop. That hop may own retry, transaction, lifecycle or translation behavior. For duplication, verify whether the copies must change for the same reason. Similar tax and discount calculations can have independent rules.

Use `graph.bytecode_edges`, `graph.package_edges`, member accesses and Kotlin imports as the raw architecture map. Convert the relevant part into a small diagram using the actual dependency direction. For manual findings, save a sibling JSON array beside the machine report and refer to both files. Use the same record fields, with your own unique ID and `source: "agent"` in evidence. Attach stable symbols or relative locations wherever available.

```json
{
  "id": "JVM-REVIEW-001",
  "category": "FIELD_LEAK",
  "severity": "medium",
  "confidence": "judgment",
  "modules": ["billing"],
  "locations": [{"file": "billing/src/main/java/example/Ledger.java", "line": 42}],
  "evidence": [{"source": "agent", "rule": "caller-assumes-order", "symbol": "example.Ledger"}],
  "consequence": "Two callers depend on internal order during reconciliation.",
  "proposed_fix": "Move the selection invariant into the ledger.",
  "verification": "needs_review"
}
```

Record scope, tool versions, build results and coverage. Describe fields omitted by unavailable tools and practical consequences for the verification claim.
