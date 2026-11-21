# -*- coding: utf-8 -*-
r"""核对「造价行名」两种统计范围的差异（只读）。

争议：按 __table='Summary' 口径 无造价行 112 / 工程造价 17（计价测试）；
      不限 __table 口径 无造价行 110 / 工程造价 19（引擎原稿）。
问：多出来的那 2 个文件是哪两个、它们多出的行叫什么名字。

用法：python tools\real\explain_total_row_scope.py
数据源：fee_program._rows_2004()（读 out\取费程序_江西2004.csv，只读）
"""
import sys

WS = r"D:\dsh\计价软件"
sys.path.insert(0, WS)
from tools.engine import fee_program as FP   # noqa: E402

WORDS = ("总造价", "工程造价", "工程总造价")


def desc(r):
    return FP._clean(r.get("Description", ""))


def table(r):
    return FP._clean(r.get("__table", ""))


def main():
    rows = FP._rows_2004()
    files = {}
    for r in rows:
        files.setdefault(FP._clean(r["__file"]), []).append(r)
    print("文件数（按 __file 去重）：%d ｜ 行数：%d" % (len(files), len(rows)))

    stats = {}
    for label, keep in (("Summary 口径", lambda r: table(r) == "Summary"),
                        ("不限 __table", lambda r: True)):
        store = {}
        for f, rs in files.items():
            names = {desc(r) for r in rs if keep(r)} & set(WORDS)
            key = "/".join(sorted(names)) if names else "（无造价行）"
            store[key] = store.get(key, 0) + 1
        stats[label] = store
        print("\n%s：" % label)
        tot = 0
        for k in sorted(store):
            print("   %-28s %d" % (k, store[k]))
            tot += store[k]
        print("   合计 %d" % tot)

    print("\n差异来源（Summary 表里无造价行、但其它表里有的文件）：")
    n = 0
    for f, rs in sorted(files.items()):
        s_names = {desc(r) for r in rs if table(r) == "Summary"} & set(WORDS)
        a_names = {desc(r) for r in rs} & set(WORDS)
        if not s_names and a_names:
            n += 1
            print("  %d) %s" % (n, f))
            print("      非 Summary 表的造价行名：%s" % sorted(a_names))
            print("      该文件 __table 取值：%s"
                  % sorted({table(r) for r in rs}))
    print("  合计 %d 个" % n)
    return 0


if __name__ == "__main__":
    sys.exit(main())
