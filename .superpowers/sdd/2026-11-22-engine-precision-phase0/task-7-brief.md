### Task 7: Phase 0 门禁（两跑一致）

**Files:**
- Create: `tools/qa/recon/phase0_gate.py`
- Test: `tests/test_recon_phase0_gate.py`

**Interfaces:**
- Consumes: `scan_dir`、`select`、`write_tsv`、`run`
- Produces:
  - `run_once(corpus_root: str, out_dir: str, quota_db: str, derived_db: str) -> dict`：扫描→筛选→落盘→指标；写 `corpus.tsv`、`metrics.json`
  - `main(argv=None) -> int`：跑两次到两个临时目录，逐文件比对；`PHASE0_GATE=PASS` 退出 0，否则 FAIL 退出 1
  - `--corpus DIR --out DIR --quota-db PATH --derived-db PATH`

- [ ] **Step 1: 写失败测试**

```python
import sqlite3
from tests._recon_fixtures import make_xlsx

def test_two_runs_are_byte_identical(tmp_path):
    from tools.qa.recon.phase0_gate import run_once
    root = tmp_path / "corpus"; root.mkdir()
    make_xlsx(root, "a.xlsx", {
        "(3)工程预（结）算表": [["1","A1-1","x","m2","1","238.53","","238.53",""]],
        "(1)工程造价取费表": [["一","直接工程费","","","238.53"],["六","总造价","","","300.00"]],
    })
    qdb = tmp_path / "q.sqlite"
    con = sqlite3.connect(qdb)
    con.execute("create table quota(库 text, 编号 text, 单位 text, 基价 text, 单位系数 text)")
    con.execute("insert into quota values('tj2005','A1-1','m2','238.53','1')")
    con.commit(); con.close()
    a = run_once(str(root), str(tmp_path / "a"), str(qdb), str(qdb))
    b = run_once(str(root), str(tmp_path / "b"), str(qdb), str(qdb))
    assert (tmp_path / "a" / "corpus.tsv").read_bytes() == (tmp_path / "b" / "corpus.tsv").read_bytes()
    assert a == b
```

> 派生库缺 `official_quota_2017` 表时，`official_2017` 必须返回 0/0/0，不得抛错。

- [ ] **Step 2: 跑红**

Run: `PYTHONIOENCODING=utf-8 python -m pytest tests/test_recon_phase0_gate.py -q --basetemp=C:\Users\admin\AppData\Local\Temp\opencode\sdd-t7`
Expected: `ModuleNotFoundError: tools.qa.recon.phase0_gate`

- [ ] **Step 3: 实现**

`run_once`：`scan_dir` → `select` → 按 `book_id` 排序 → `write_tsv` → `run(books, ...)` → 写 `metrics.json`（`ensure_ascii=False, sort_keys=True, indent=2`）。输出中不得含时间戳、绝对临时路径或 dict 插入顺序差异；返回的 dict 只放排序后的计数与 sha256。`main` 用 `tempfile.mkdtemp` 跑两次，比较 `corpus.tsv` 与 `metrics.json` 字节；打印 `PHASE0_GATE=PASS/FAIL`。

- [ ] **Step 4: 跑绿**

Run: `PYTHONIOENCODING=utf-8 python -m pytest tests/test_recon_phase0_gate.py -q --basetemp=C:\Users\admin\AppData\Local\Temp\opencode\sdd-t7`
Expected: 1 passed

- [ ] **Step 5: 提交点**

**不提交**：用户 2026-11-22 选择「全部完成再提交」。停在绿，报告工作区改动即可。
