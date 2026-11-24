### Task 8: 基线报告与缺口台账

**Files:**
- Create: `tools/qa/recon/report.py`
- Test: `tests/test_recon_report.py`
- Output: `out/qa/recon/baseline_20261122.md`

**Interfaces:**
- Consumes: `metrics.json`、`corpus.tsv`
- Produces:
  - `render(metrics: dict, manifest: list[dict]) -> str`：必须含六节
    `## 环境`、`## 语料`、`## M1 定额覆盖`、`## M2 2017 覆盖`、`## M3 L1 基线`、`## 缺口与下一步`
    `缺口与下一步` 每条含责任方（数据侧/引擎/界面/用户）。
  - `main(argv=None) -> int`：`--metrics PATH --manifest PATH --out PATH`

- [ ] **Step 1: 写失败测试**

```python
def test_report_has_required_sections():
    from tools.qa.recon.report import render
    txt = render({"env": {}, "m1": {}, "m2": {}, "m3": {}}, [])
    for h in ("## 环境", "## 语料", "## M1 定额覆盖", "## M2 2017 覆盖", "## M3 L1 基线", "## 缺口与下一步"):
        assert h in txt
```

- [ ] **Step 2: 跑红**

Run: `PYTHONIOENCODING=utf-8 python -m pytest tests/test_recon_report.py -q --basetemp=C:\Users\admin\AppData\Local\Temp\opencode\sdd-t8`
Expected: `ModuleNotFoundError: tools.qa.recon.report`

- [ ] **Step 3: 实现**

纯字符串拼装，不引入模板库；数字为空/None 写「未取到」，不写 0；语料节列 20 本的 `book_id/family/profession_block/system_id` 与 `exclude_reason` 汇总；缺口节从 metrics 的 `miss/未覆盖/不可用` 字段生成，每条给责任方。

- [ ] **Step 4: 跑绿**

Run: `PYTHONIOENCODING=utf-8 python -m pytest tests/test_recon_report.py -q --basetemp=C:\Users\admin\AppData\Local\Temp\opencode\sdd-t8`
Expected: 1 passed

- [ ] **Step 5: 跑真实 Phase 0**

Run:
```
PYTHONIOENCODING=utf-8 python tools/qa/recon/phase0_gate.py --corpus _tmp/nas_xlsx --out out/qa/recon --quota-db out/sjms_quota.sqlite --derived-db out/gld_derived.sqlite
PYTHONIOENCODING=utf-8 python tools/qa/recon/report.py --metrics out/qa/recon/metrics.json --manifest out/qa/recon/corpus.tsv --out out/qa/recon/baseline_20261122.md
```
Expected: `PHASE0_GATE=PASS`；`corpus.tsv` 20 行；报告六节齐全。

- [ ] **Step 6: 提交点**

**不提交**：用户 2026-11-22 选择「全部完成再提交」。停在绿，报告工作区改动即可。
