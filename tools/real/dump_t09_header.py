# -*- coding: utf-8 -*-
r"""dump 源件表-09 前 2 页的完整单元格，看清列头与「人工费/材料费/机械费」落在哪几列。
只读 samples\nas_工程样本\建筑工程.xls。
"""
import datetime
import sys
from pathlib import Path

sys.path.insert(0, r"D:\dsh\计价软件")
from tools.import_.gbq_xls import read_workbook, to_rows  # noqa: E402

XLS = Path(r"D:\dsh\计价软件\samples\nas_工程样本\建筑工程.xls")


def main() -> int:
    print(f"RUN_AT={datetime.datetime.now():%Y-%m-%d %H:%M:%S}")
    wb = read_workbook(str(XLS))
    s = next(x for x in wb["sheets"]
             if str(x["name"]).strip() == "表-09 工程量清单综合单价分析表")
    rows, nr, nc = to_rows(s["cells"])
    print(f"sheet={s['name']}  {nr} 行 × {nc} 列\n")
    # 只打前两页：第 1 页大概 1..75，第 2 页 76..150；按「清单项目综合单价」行切页
    page = 0
    for r in range(nr):
        vals = [(c, str(rows[r][c]).strip()) for c in range(nc)
                if str(rows[r][c]).strip() != ""]
        if not vals:
            continue
        line = " ".join(f"c{c}={v}" for c, v in vals)
        if line.startswith("c0=序号") or "清单项目综合单价" in line or "第" in line and "页" in line:
            print(f"R{r:03d} | {line[:200]}")
            if "第" in line and "页" in line:
                page += 1
                if page >= 3:
                    break
    return 0


if __name__ == "__main__":
    sys.exit(main())
