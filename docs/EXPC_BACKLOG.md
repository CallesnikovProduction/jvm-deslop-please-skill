# JVM Deslop Please | Verification

| Observation | Evidence and status |
| --- | --- |
| High priority, false resolution on missing evidence at `e7c19c6` | Removing a graph or configuration still resolved a cycle. Fixed and checked with Python reports, including regrouped cycles, lost source mappings and merged imports. |
| Unnecessary staging at `e7c19c6` | PMD alone with an absent runtime staged both input families. Corrected in Python orchestration. Native integration remains unverified. |
| Windows report contention during refinement | Concurrent replacement returned WinError 5. Bounded retries passed a six-worker stress check with 250 writes. Persistent refusal propagates. |
| Native verification pending | Run the [acceptance matrix](../README.md#acceptance-tests) before claiming analyzer compatibility. Earlier native runs do not cover this branch. |
