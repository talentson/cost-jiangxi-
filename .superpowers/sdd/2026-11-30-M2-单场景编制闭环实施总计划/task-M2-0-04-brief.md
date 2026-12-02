# M2-0.4: 重跑 A0 外部前置核查

> Source plan: `docs/superpowers/plans/2026-11-30-M2-单场景编制闭环实施总计划.md`
> Plan SHA-256: `f9e4d78e2b64b212e2ea674c219a77d4e006d48cb45a14b2bc136111b598d100`

**Scope:** Read-only recheck of A0 external prerequisites. No product code, no database writes, no NAS login/token handling.

**Allowed writes:** `out/qa/m2_0_4_a0_recheck.md` and the task report only.

**Checks:**
1. Run `unc auth status --format json`; record exact output.
2. Check whether the user has provided reviewer identity/availability/signature method and contract seven-item details in repository documents.
3. Re-run `tools/qa/a0_3_precheck_probes.py report` against current A0 evidence.
4. Conclude A0 `PASS` only if all required external inputs are present and signed; otherwise `BLOCKED` with a precise user action list.
5. Do not treat full green or M2 plan approval as A0 passage.

**Wrappers:** use absolute `C:/Users/admin/.qoder-cn/skills/local-windows-exec/scripts/capture.sh`, `gitd.sh`, and `venvpy.sh`.

**Report:** `.superpowers/sdd/2026-11-30-M2-单场景编制闭环实施总计划/task-M2-0-04-report.md`
