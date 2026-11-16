# -*- coding: utf-8 -*-
"""W2 夹具普查：在 out\\ 与 samples\\ 下找**任意一本金额列有值**的广联达导出件。

判据不看文件名、不看扩展名猜测，而是真读：.xls 走 gbq_xls（BIFF8），.xlsx 走 boq_xlsx；
「有价」= 表头以下的数据行里，综合单价或合价列至少 1 格有数值。
找不到就明写「W2 缺夹具」，不拿空列求和凑一个 0 当有价。
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
WS = os.path.dirname(os.path.dirname(HERE))
for _p in (WS, os.path.join(WS, "tools"), os.path.join(WS, "tools", "engine"), HERE):
    if _p not in sys.path:
        sys.path.insert(0, _p)
sys.stdout.reconfigure(encoding="utf-8")

import gbq_xls                                  # noqa: E402
import boq_xlsx                                 # noqa: E402

ROOTS = [os.path.join(WS, "out"), os.path.join(WS, "samples")]
SKIP = ("_变体", "_tmp", "_bak", "__pycache__", "_pkgna", "MVP 验收")
OUT = os.path.join(WS, "out", "qa", "W2_含价夹具.md")


def walk():
    for root in ROOTS:
        for dirpath, dirnames, files in os.walk(root):
            if any(s in dirpath for s in SKIP):
                continue
            dirnames[:] = [d for d in dirnames if not any(s in d for s in SKIP)]
            for f in files:
                low = f.lower()
                if low.endswith((".xls", ".xlsx")) and not f.startswith("~$"):
                    yield os.path.join(dirpath, f)


def xls_filled(path):
    """返回 (清单行数, 单价有值格, 合价有值格, 表页名, 表头行数)；判不了返回 None。"""
    wb = gbq_xls.read_workbook(path)
    if not wb["sheets"]:
        return None
    s0 = wb["sheets"][0]
    grid, nr, nc = gbq_xls.to_rows(s0["cells"])
    hdr = None
    for r in range(min(8, nr)):
        hit = boq_xlsx._row_cols_list(grid[r])
        if len(hit) >= 3:
            hdr = (r, hit)
            break
    if hdr is None:
        return (0, 0, 0, s0["name"], None)
    r0, cols = hdr
    # 表头可能跨到下一行（表-08 是三行），数据从「表头最后一行的下一行」起
    nhr = 1
    if r0 + 1 < nr:
        extra = boq_xlsx._row_cols_list(grid[r0 + 1])
        if len(extra) > len(cols):
            cols, nhr = extra, 2
    pi, ai = cols.get("price"), cols.get("amount")
    cnt = lambda idx: sum(1 for r in range(r0 + nhr, nr)
                          for i in ([idx - 1] if isinstance(idx, int) else [])
                          if isinstance(grid[r][i], (int, float)))
    return (nr, cnt(pi) if pi else 0, cnt(ai) if ai else 0, s0["name"], nhr)


def xlsx_filled(path):
    try:
        res = boq_xlsx.parse(path, index_only=False)
    except Exception:
        return None
    rows = res.get("boq") or []
    p = sum(1 for r in rows if isinstance(r.get("price"), (int, float)))
    a = sum(1 for r in rows if isinstance(r.get("amount"), (int, float)))
    sheet = next(iter(res.get("sheets") or {}), "")
    return (len(rows), p, a, sheet, None)


def main():
    hits, empty, bad = [], [], []
    for p in walk():
        rel = os.path.relpath(p, WS).replace("\\", "/")
        try:
            r = xls_filled(p) if p.lower().endswith(".xls") else xlsx_filled(p)
        except Exception as e:
            bad.append((rel, "%s: %s" % (type(e).__name__, e)))
            continue
        if r is None:
            bad.append((rel, "无表页/解析空"))
            continue
        n, pv, av, sheet, nhr = r
        (hits if (pv or av) else empty).append((rel, n, pv, av, sheet, nhr))

    L = ["# W2 含价夹具普查", "",
         "> 由 `tools\\import_\\scan_priced_fixtures.py` 生成；判据是**真读**出来的金额格数，不是文件名。",
         "> 「有价」= 表头以下数据行里，综合单价或合价列至少一格是数值。", "",
         "## 命中（金额列有值）", ""]
    if hits:
        L += ["| 文件 | 表页 | 清单行 | 单价有值格 | 合价有值格 |", "|---|---|---:|---:|---:|"]
        for rel, n, pv, av, sheet, _h in hits:
            L.append("| %s | %s | %d | %d | %d |" % (rel, (sheet or "")[:20], n, pv, av))
        n_xls = len([h for h in hits if h[0].lower().endswith(".xls")])
        in_export = [h for h in hits if "gbq4_export" in h[0]]
        L += ["", "## 结论", ""]
        L.append("1. **命中 %d 件**（.xls %d 件 / .xlsx %d 件），金额列确有数值。"
                 % (len(hits), n_xls, len(hits) - n_xls))
        L.append("2. **其中在 `out\\gbq4_export\\` 里的：%d 件** —— 也就是说现有 GBQ 导出件"
                 "**没有一本带价**%s。" % (len(in_export), "" if in_export else
                                          "（两本表-08 金额列 0 格有值）"))
        L.append("3. 命中的其余件都是**审核书／审减对比表口径**（【分部1】清单明细、【费1】汇总），"
                 "不是 GBQ 表-08 导出件；它们的金额是审定/增减额，不是投标组价。")
        L.append("4. **W2 判定**：对「GBQ 导出件 → Σ合价 = 表-04 分部分项合计」这条，"
                 "**仍缺夹具**，需手工导一次带组价的件或给工程文件；"
                 "对「清单明细 Σ合价」这条，审核书 xlsx 可作替代夹具，但缺表-04 同口径合计，只能验内部自洽。")
        hs = [h for h in hits if "合盛路" in h[0] and h[0].lower().endswith(".xlsx")]
        hs.sort(key=lambda h: 0 if "审核书" in h[0] else 1)   # 优先审核书那份（有【费1】可比）
        if hs:
            rel, n, pv, av, sheet, _h = hs[0]
            why = ("它没有表-04 同口径合计：件里只有【费1】汇总，而【费1】印的是增减额"
                   "（正负与审减对比表相反，已被文书单独修）" if "审核书" in rel else
                   "它是审减对比口径（送审/审定/审减三列），本身不带表-04 分部分项合计")
            L.append("5. **点名一件**：`%s`（表页「%s」）%d 条清单、单价 %d 格、合价 %d 格有值——"
                     "**只能验「合价 = 单价 × 工程量」与「合计 = Σ明细」两层内部自洽**；"
                     "%s，所以**不得用它去对 Σ合价 = 表-04**。" % (rel, (sheet or "")[:18], n, pv, av, why))
    else:
        L.append("**无。** 扫遍 `out\\` 与 `samples\\` 下全部 .xls/.xlsx（排除归档/临时目录），"
                 "没有任何一本导出件的金额列有值。")
        L += ["", "## 结论：W2 缺夹具", "",
              "1. 现有全部导出件都是**只带清单骨架**（编码/名称/特征/单位/工程量），综合单价与合价整列为空。",
              "2. 因此「带价件 → Σ合价 = 表-04」这条 W2 判据**当前无法开验**，"
              "需人工在广联达里导出一次带组价的件（导出选项：预览模式 + 单个 Excel），或直接给工程文件。",
              "3. 在此之前，任何“Σ合价”为 0 或“合计一致”的结论都不成立——空列求和恒为 0。"]
    L += ["", "## 空价件（金额列 0 格有值）", "",
          "| 文件 | 表页 | 清单行 | 单价 | 合价 | 表头行数 |", "|---|---|---:|---:|---:|---:|"]
    for rel, n, pv, av, sheet, nhr in empty:
        L.append("| %s | %s | %d | %d | %d | %s |"
                 % (rel, (sheet or "")[:18], n, pv, av, nhr if nhr else "—"))
    if bad:
        L += ["", "## 读不了的（不计入任一结论）", ""]
        for rel, why in bad:
            L.append("- `%s` —— %s" % (rel, why))
    L += ["", "## 汇总", "",
          "命中 %d ｜ 空价件 %d ｜ 读不了 %d ｜ 合计 %d"
          % (len(hits), len(empty), len(bad), len(hits) + len(empty) + len(bad)), ""]
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    open(OUT, "w", encoding="utf-8", newline="\n").write("\n".join(L))
    print("\n".join(L[-8:]))
    print("\n→ %s" % OUT)
    return 0


if __name__ == "__main__":
    sys.exit(main())
