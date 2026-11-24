### Task 6: 基线指标 M1/M2/M3（只读库）

**Files:**
- Create: `tools/qa/recon/baseline_metrics.py`
- Test: `tests/test_recon_baseline_metrics.py`

**Interfaces:**
- Consumes: `scan_book` 的 `rows`；`out/sjms_quota.sqlite`、`out/gld_derived.sqlite`（`mode=ro`）
- Produces:
  - `coverage(codes: list[str], quota_db: str) -> dict` → `{"total": int, "hit": int, "miss": int, "by_lib": dict}`
  - `official_2017(derived_db: str) -> dict` → `{"total": int, "parse_ok": int, "verified": int}`
  - `l1_baseline(rows: list[dict], quota_db: str) -> dict` → `{"total": int, "comparable": int, "hit": int, "miss": int, "diff": int, "rate": str, "not_comparable": {"huan": int, "unit_mismatch": int, "no_qty": int, "no_amount": int, "ambiguous": int}}`；`miss` 只表示库内查不到，`total == comparable + miss + sum(not_comparable.values())`。
  - `run(books: list[dict], quota_db: str, derived_db: str) -> dict` → `{"m1": ..., "m2": ..., "m3": ...}`

口径（与 spec §5.4 一致）：
- `coverage`：编号先剥离「换」后缀；在任一库命中即 `hit`；`by_lib` 记每个库命中的不同编号数。
- `official_2017`：`total` = `official_quota_2017` 行数，`parse_ok` = `parse_ok=1` 行数，
  `verified` = `parse_ok=1` 且 `name`、`unit` 都非空的行数；**表不存在时返回 0/0/0，不抛**。
- `l1_baseline`：一行进 `comparable` 必须同时满足：编号剥离「换」后**唯一**命中、单位归一后一致、
  `qty>0`、`amount` 非空、原编号不含「换」。`comparable` 行比较 `base × qty` 与 `amount`，
  `abs(diff) <= 0.01` 为 `hit`；其余 `diff`。`rate` = `hit/comparable` 的百分比字符串（如 `"95.0%"`）；
  `comparable==0` 时 `rate="未取到"`。
- 库一律 `file:...?mode=ro` 打开。

- [ ] **Step 1: 写失败测试**（临时 sqlite，不碰真实库）

```python
def test_coverage_counts_hit_and_miss(tmp_path):
    import sqlite3
    from tools.qa.recon.baseline_metrics import coverage
    db = tmp_path / "q.sqlite"
    con = sqlite3.connect(db)
    con.execute("create table quota(库 text, 编号 text, 基价 text, 单位系数 text)")
    con.executemany("insert into quota values(?,?,?,?)", [("tj2005","A1-1","238.53","100"),("tj2005","A1-2","10","1")])
    con.commit(); con.close()
    got = coverage(["A1-1", "A1-9"], str(db))
    assert got == {"total": 2, "hit": 1, "miss": 1, "by_lib": {"tj2005": 1}}

def test_official_2017_missing_table_returns_zeros(tmp_path):
    import sqlite3
    from tools.qa.recon.baseline_metrics import official_2017
    db = tmp_path / "d.sqlite"
    sqlite3.connect(db).close()
    assert official_2017(str(db)) == {"total": 0, "parse_ok": 0, "verified": 0}

def test_l1_comparable_excludes_huan_and_unit_mismatch(tmp_path):
    import sqlite3
    from tools.qa.recon.baseline_metrics import l1_baseline
    db = tmp_path / "q.sqlite"
    con = sqlite3.connect(db)
    con.execute("create table quota(库 text, 编号 text, 单位 text, 基价 text, 单位系数 text)")
    con.executemany("insert into quota values(?,?,?,?,?)", [
        ("tj2005","A1-1","m2","238.53","100"),
        ("tj2005","A1-2","m3","10","1"),
    ])
    con.commit(); con.close()
    rows = [
        {"code":"A1-1","unit":"m2","qty":"1","amount":"238.53"},   # comparable hit
        {"code":"A1-1","unit":"m2","qty":"1","amount":"2.39"},     # comparable diff
        {"code":"A1-1换","unit":"m2","qty":"1","amount":"238.53"}, # 换 → 不算 comparable
        {"code":"A1-2","unit":"m2","qty":"1","amount":"10"},       # 单位不符 → 不算
        {"code":"A1-9","unit":"m2","qty":"1","amount":"10"},       # 不在库 → miss
    ]
    got = l1_baseline(rows, str(db))
    assert got["total"] == 5
    assert got["comparable"] == 2
    assert got["hit"] == 1
    assert got["diff"] == 1
```

- [ ] **Step 2: 跑红**

Run: `PYTHONIOENCODING=utf-8 python -m pytest tests/test_recon_baseline_metrics.py -q --basetemp=C:\Users\admin\AppData\Local\Temp\opencode\sdd-t6`
Expected: `ModuleNotFoundError: tools.qa.recon.baseline_metrics`

- [ ] **Step 3: 实现**

单位归一复用 `tools.engine.pricing._unit_key`（只 import，不改它）；编号剥离用 `re.sub(r"换.*$", "", code)`；金额比较用 `Decimal`，不用 float。`run` 把 books 的 `rows` 拼起来算 M1/M3，M2 只查派生库。

- [ ] **Step 4: 跑绿**

Run: `PYTHONIOENCODING=utf-8 python -m pytest tests/test_recon_baseline_metrics.py -q --basetemp=C:\Users\admin\AppData\Local\Temp\opencode\sdd-t6`
Expected: 3 passed

- [ ] **Step 5: 提交点**

**不提交**：用户 2026-11-22 选择「全部完成再提交」。停在绿，报告工作区改动即可。
