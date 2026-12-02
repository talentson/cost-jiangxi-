# M2-0.2: 核查 M0 发布包 Task 5/6 与工作树归属

> Source plan: `docs/superpowers/plans/2026-11-30-M2-单场景编制闭环实施总计划.md`
> Plan SHA-256: `f9e4d78e2b64b212e2ea674c219a77d4e006d48cb45a14b2bc136111b598d100`

**Scope:** Read-only verification only. Determine whether M0 Task 5/6, independent package acceptance, and worktree ownership are complete. Do not rebuild release, modify files, or commit.

**Allowed writes:** `out/qa/m2_0_2_m0_status.md` and the task report only.

**Checks:**
1. Read `.superpowers/sdd/progress.md` M0 Task 1–6 records and locate Task 5/6 evidence.
2. Inspect `release/PACKAGE_MANIFEST.json`, `release/` contents, and `tools/make_release.py` current package contract.
3. Run only read-only package verification if quick; do not run full release build.
4. Record current `git status --short`, HEAD, staged/unstaged boundaries, and ownership evidence.
5. Conclude M0 `PASS` only if Task 5/6 and independent acceptance evidence exist; otherwise `BLOCKED` with exact missing items.

**Wrappers:** use absolute `C:/Users/admin/.qoder-cn/skills/local-windows-exec/scripts/gitd.sh` and `venvpy.sh`.

**Report:** `.superpowers/sdd/2026-11-30-M2-单场景编制闭环实施总计划/task-M2-0-02-report.md`
