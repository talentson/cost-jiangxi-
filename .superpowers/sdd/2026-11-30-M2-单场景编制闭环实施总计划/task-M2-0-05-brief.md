# M2-0.5: M2 同类实现与成熟库调研

> Source plan: `docs/superpowers/plans/2026-11-30-M2-单场景编制闭环实施总计划.md`
> Plan SHA-256: `f9e4d78e2b64b212e2ea674c219a77d4e006d48cb45a14b2bc136111b598d100`

**Scope:** Research only. Survey at least three maintained, clearly licensed projects relevant to exact quantities, repository/schema migrations, immutable audit runs, or construction cost workflows. Do not copy code.

**Allowed writes:** `out/qa/m2_0_5_oss_survey.md` and the task report only.

**Required table columns:** problem, project/version/license/activity evidence, implementation ideas, dependency compatibility, known pitfalls, borrow semantics vs mechanism, decision.

**Checks:**
1. Use authoritative GitHub/PyPI metadata and official README/docs; record URLs and access time.
2. Verify this repository's license status before recommending code/data adoption.
3. Prefer standard-library/SQLite designs compatible with Python 3.12 and no new runtime.
4. Known pitfalls must be sourced or marked `待查`; do not invent them.
5. Recommend what to borrow and what not to borrow for M2-1.

**Report:** `.superpowers/sdd/2026-11-30-M2-单场景编制闭环实施总计划/task-M2-0-05-report.md`
