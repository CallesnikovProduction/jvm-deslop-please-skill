# JVM Deslop Please | Adaptive execution

Implementation active, task phases A–F. Codex, GPT-6.2 Astra, effort unknown, Windows headless, Python 3.12.10. Source branch `astra/refactor` based on `e7c19c6`. No binary or release.

- Implemented adaptive instructions, selective staging, offline inventory and report queries, conservative comparison and cache checks. Kept the existing analyzer versions, JVM probes and acceptance matrix.
- Passed 34 Python tests. Skill validation, Python compilation and indentation checks, local links, metadata and original CLI option comparison passed.
- Reviewed decisions on all 34 inputs in read-only batches. These are qualitative instruction checks. No native runs or paired project measurements.
- A synthetic 10,000-edge report occupied 1,268,218 bytes. Its single incoming-edge CLI response occupied 436 bytes on Windows. This measures output size only.

Next native gate on a suitable host with JDK 21, Maven, Gradle 9.4.1 and Git: `python -B tests/acceptance.py` from the skill directory. It includes structural acceptance.
