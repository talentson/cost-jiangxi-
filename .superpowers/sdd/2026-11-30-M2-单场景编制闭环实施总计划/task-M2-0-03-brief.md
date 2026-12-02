# M2-0.3: 搜索 2013+2004 黄金样本

> Source plan: `docs/superpowers/plans/2026-11-30-M2-单场景编制闭环实施总计划.md`
> Plan SHA-256: `f9e4d78e2b64b212e2ea674c219a77d4e006d48cb45a14b2bc136111b598d100`

**Scope:** Read-only local search for a real `jx-2013-2004 + 建筑工程` project suitable for M2 golden acceptance. NAS is not authorized; do not guess paths or request tokens.

**Allowed writes:** `out/qa/m2_0_3_golden_search.md` and the task report only.

**Checks:**
1. Search local `samples/`, `out/projects/`, `out/gbq4_export/`, and existing manifests for candidate projects.
2. For each candidate, record path, file type, size, SHA-256, detected caliber/profession evidence, whether priced, and whether a cost reviewer is available.
3. Do not modify or import candidates into product storage.
4. Explicitly exclude 合盛路 as golden because it is `2013清单+2017定额`; it may be listed as prototype-only.
5. Conclude `FOUND`, `NOT_FOUND`, or `BLOCKED`; never invent a candidate.

**Wrappers:** use absolute `C:/Users/admin/.qoder-cn/skills/local-windows-exec/scripts/gitd.sh` and `venvpy.sh`.

**Report:** `.superpowers/sdd/2026-11-30-M2-单场景编制闭环实施总计划/task-M2-0-03-report.md`
