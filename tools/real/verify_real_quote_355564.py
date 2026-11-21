# -*- coding: utf-8 -*-
r"""独立核外援那条：samples\nas_工程样本\建筑工程.xls
① 列全部表页
② 表-04 里找「投标报价合计」与金额
③ 附表-03 里找价差合计与综合工日 定额价/市场价
④ 表-13 里找税率
用项目自研 BIFF8 解析器，只读。
"""
import datetime
import re
import sys
from pathlib import Path

sys.path.insert(0, r"D:\dsh\计价软件")
from tools.import_.gbq_xls import read_workbook, to_rows  # noqa: E402

XLS = Path(r"D:\dsh\计价软件\samples\nas_工程样本\建筑工程.xls")


def main() -> int:
    print(f"RUN_AT={datetime.datetime.now():%Y-%m-%d %H:%M:%S}")
    print(f"FILE={XLS} size={XLS.stat().st_size}")
    wb = read_workbook(str(XLS))
    sheets = wb["sheets"]
    print(f"SHEET_COUNT={len(sheets)}")
    for i, s in enumerate(sheets):
        print(f"  [{i:>2}] {s['name']}  单元格={len(s['cells'])}")

    def find(name_kw):
        for s in sheets:
            if name_kw in str(s["name"]):
                return s
        return None

    # ---- 表-04 ----
    s4 = find("表-04")
    print(f"\n===== 表-04 sheet={s4['name'] if s4 else None} =====")
    if s4:
        rows, nr, nc = to_rows(s4["cells"])
        print(f"{nr} 行 × {nc} 列")
        for r in range(nr):
            vals = [str(v).strip() for v in rows[r]]
            line = " | ".join(v for v in vals if v)
            if not line:
                continue
            if re.search(r"合计|总价|报价|小计|税|价差", line):
                print(f"R{r:03d} | {line[:160]}")

    # ---- 附表-03 ----
    for kw in ("附表-03", "附表03", "价差"):
        s3 = find(kw)
        if s3:
            print(f"\n===== 附表 sheet={s3['name']} =====")
            rows, nr, nc = to_rows(s3["cells"])
            print(f"{nr} 行 × {nc} 列")
            for r in range(min(nr, 30)):
                vals = [str(v).strip() for v in rows[r]]
                line = " | ".join(v for v in vals if v)
                if line:
                    print(f"R{r:03d} | {line[:170]}")
            # 合计行
            print("  --- 含「合计/价差」的行 ---")
            for r in range(nr):
                vals = [str(v).strip() for v in rows[r]]
                line = " | ".join(v for v in vals if v)
                if line and re.search(r"合计|价差|综合工日", line):
                    print(f"  R{r:03d} | {line[:170]}")
            break

    # ---- 表-13 ----
    s13 = find("表-13")
    print(f"\n===== 表-13 sheet={s13['name'] if s13 else None} =====")
    if s13:
        rows, nr, nc = to_rows(s13["cells"])
        print(f"{nr} 行 × {nc} 列")
        for r in range(nr):
            vals = [str(v).strip() for v in rows[r]]
            line = " | ".join(v for v in vals if v)
            if line and re.search(r"税|费率|%", line):
                print(f"R{r:03d} | {line[:170]}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
