# -*- coding: utf-8 -*-
r"""dump 源件表-09 第 1 页（R001..R033）全部非空单元格，看清列头与列位。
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
    for r in range(0, min(35, nr)):
        vals = [(c, str(rows[r][c]).strip()) for c in range(nc)
                if str(rows[r][c]).strip() != ""]
        if not vals:
            continue
        print(f"R{r:03d} | " + " ".join(f"c{c}={v}" for c, v in vals))
    return 0


if __name__ == "__main__":
    sys.exit(main())
