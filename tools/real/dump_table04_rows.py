# -*- coding: utf-8 -*-
r"""把源件表-04 全部 34 行逐行打出来，定位我们的 90,191.32 对应哪一项。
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
    s = next(x for x in wb["sheets"] if str(x["name"]).startswith("表-04"))
    rows, nr, nc = to_rows(s["cells"])
    print(f"sheet={s['name']}  {nr} 行 × {nc} 列\n")
    for r in range(nr):
        cells = []
        for c in range(nc):
            v = rows[r][c]
            if v == "" or v is None:
                cells.append("")
            else:
                cells.append(str(v).strip())
        if not any(cells):
            continue
        # 保留列位，便于看清「序号｜名称｜金额」的落位
        print(f"R{r:03d} | " + " ‖ ".join(f"c{c}={v}" for c, v in enumerate(cells) if v))

    print("\n=== 我们的 90,191.32 与表-04 各项的关系 ===")
    vals = {}
    for r in range(nr):
        nums = []
        for c in range(nc):
            v = rows[r][c]
            try:
                nums.append(float(str(v).replace(",", "")))
            except (TypeError, ValueError):
                nums.append(None)
        real = [x for x in nums if x is not None]
        if real:
            vals[r] = real
    ours = 90191.32
    for r, vs in vals.items():
        for v in vs:
            if abs(v - ours) < 1.0:
                print(f"  与 R{r:03d} 的 {v} 相差 {v - ours:+.2f}")
    print("  （无输出＝表-04 里没有任何一项等于 90,191.32）")
    return 0


if __name__ == "__main__":
    sys.exit(main())
