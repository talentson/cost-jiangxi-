# -*- coding: utf-8 -*-
"""读 NAS 拿到的《2004年消耗量定额勘误表.xls》，用项目自研 BIFF8 解析器。
只读，不写库。
"""
import sys
from pathlib import Path

sys.path.insert(0, r"D:\dsh\计价软件")
from tools.import_.gbq_xls import read_workbook, to_rows  # noqa: E402

XLS = Path(r"D:\dsh\计价软件\samples\规范参考\NAS\2004年消耗量定额勘误表.xls")


def main() -> int:
    import datetime
    print(f"RUN_AT={datetime.datetime.now():%Y-%m-%d %H:%M:%S}")
    print(f"FILE={XLS} size={XLS.stat().st_size}")
    wb = read_workbook(str(XLS))
    sheets = wb.get("sheets") or []
    print(f"SHEETS={[(s['name'], len(s['cells'])) for s in sheets]}")
    for s in sheets:
        rows, nr, nc = to_rows(s["cells"])
        print(f"\n===== sheet={s['name']}  {nr} 行 × {nc} 列  单元格={len(s['cells'])} =====")
        for r in range(min(nr, 60)):
            vals = [str(v).strip() for v in rows[r]]
            while vals and vals[-1] == "":
                vals.pop()
            if vals:
                print(f"R{r:03d} | " + " | ".join(vals))
    return 0


if __name__ == "__main__":
    sys.exit(main())
