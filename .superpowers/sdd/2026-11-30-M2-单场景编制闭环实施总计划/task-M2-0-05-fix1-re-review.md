# M2-0.5 Fix Round 1 Re-review Package

Prior review: 3 Important + 2 Minor.

## Findings and fixes

1. Important — OpenConstructionERP license attribution. Fixed: GitHub REST `AGPL-3.0`; PyPI/README `AGPL-3.0-or-later`.
2. Important — no comparison of hand-rolled ExactQuantity vs stdlib Fraction. Fixed: M2-1 now wraps `fractions.Fraction` internally; strict public API and q2 half-up remain project-specific. Plan and survey updated.
3. Important — empty git status used as pre-write evidence for ignored paths. Fixed: report states paths were absent before creation and records post-write hashes; `.superpowers/sdd/.gitignore` now unignores only the M2 plan workspace.
4. Minor — Speckle EE paths. Fixed to `packages/server/modules/workspaces` and `packages/server/modules/gatekeeper`.
5. Minor — permissive dependency vs vendoring wording. Fixed.

## Artifacts

- `out/qa/m2_0_5_oss_survey.md`
- `.superpowers/sdd/2026-11-30-M2-单场景编制闭环实施总计划/task-M2-0-05-report.md`
- `docs/superpowers/plans/2026-11-30-M2-单场景编制闭环实施总计划.md`
- `docs/superpowers/plans/2026-11-30-M2-阶段1-精确数量与Schema实施计划.md`
- `.superpowers/sdd/.gitignore`

Re-review each prior finding as ADDRESSED/NOT ADDRESSED. Flag only new Critical/Important breakage from the fix. Do not install packages or mutate files.

## Fix round 1 follow-up

The re-review found stale survey hash/bytes after the fix. Updated report to measured SHA-256 `54c59576a2ce177428f57654aa7313a16667352787ef3480fedf1dae98e655cb` and `SURVEY_BYTES 18408`; survey remains 102 lines. Re-check only this consistency finding and any new breakage caused by the metadata correction.
