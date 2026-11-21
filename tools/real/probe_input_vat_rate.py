# -*- coding: utf-8 -*-
r"""进项税率出处查证（只读）：材料/机械进项税额的率，源件里到底有没有。

背景（Chief 2026-11-19）：`CLJXSJ/ZCJXSJ/SBJXSJ/JXJXSJ` 是进项税额（不是金额），
`K1/K2` 要放税额。K3/K4 自带 `(1+5.79%)`、`(1+2.17%)` 的价税分离；材料/机械的进项率
在盘上还没找到出处。本脚本回答三件事：

  ① 费用程序 CSV 里有没有任何一行是「进项税额」且带 rate 的
  ② 有没有出现过 13 / 9 / 5.79 / 2.17 这类率的行（看它们挂在哪个费项上）
  ③ fee_rate_2004 里有没有 XSJ / 进项 相关键

用法：python tools\real\probe_input_vat_rate.py
"""
import csv
import io
import os
import re
import sqlite3
import sys

WS = r"D:\dsh\计价软件"
CSV = os.path.join(WS, "out", "取费程序_江西2004.csv")
DB = os.path.join(WS, "out", "gld_derived.sqlite")


def main() -> int:
    with io.open(CSV, encoding="utf-8", errors="replace") as f:
        rows = list(csv.reader(f))
    head = rows[0]
    idx = {name: i for i, name in enumerate(head)}
    # 列名容错
    def col(*names):
        for n in names:
            if n in idx:
                return idx[n]
        return None

    c_desc = col("Description", "描述", "名称")
    c_base = col("BaseAmount", "基数", "base")
    c_rate = col("CostRatio", "rate", "费率")
    c_remark = col("BaseAmountRemark", "说明", "remark")
    c_file = col("__file", "文件")
    print("列：%s" % head[:8])
    print("行数 %d" % (len(rows) - 1))

    print("\n① 名字含「进项」且 rate 非空的行：")
    n1 = 0
    for r in rows[1:]:
        desc = r[c_desc] if c_desc is not None else ""
        rate = (r[c_rate] if c_rate is not None else "").strip()
        if "进项" in desc and rate not in ("", "0", "0.0"):
            n1 += 1
            print("   %-22s rate=%-8s base=%s" % (desc, rate, r[c_base][:40]))
    print("   合计 %d 行" % n1)

    print("\n② base 里出现 (1+xx%) 的价税分离写法（各取前 12 条）：")
    pat = re.compile(r"\(1\+([0-9.]+)%\)\*([0-9.]+)%")
    seen = {}
    for r in rows[1:]:
        m = pat.search(r[c_base] or "")
        if m:
            seen.setdefault(m.group(0), []).append(r[c_desc])
    for expr, descs in list(seen.items())[:12]:
        print("   %-28s 出现在 %d 行，例：%s" % (expr, len(descs), descs[0]))

    print("\n③ fee_rate_2004 里 XSJ / 进项 相关键：")
    if os.path.exists(DB):
        con = sqlite3.connect("file:%s?mode=ro" % DB.replace("\\", "/"), uri=True)
        for kw in ("XSJ", "进项", "税额"):
            n = con.execute(
                "SELECT COUNT(*) FROM fee_rate_2004 WHERE COALESCE(ratio_key,'') LIKE ? "
                "OR COALESCE(ratio_name,'') LIKE ?", ("%" + kw + "%", "%" + kw + "%")
            ).fetchone()[0]
            print("   %-6s %d 行" % (kw, n))
        print("   5.79/2.17 出现在费率名里的：%d"
              % con.execute("SELECT COUNT(*) FROM fee_rate_2004 WHERE "
                            "COALESCE(ratio_name,'') LIKE '%5.79%' OR "
                            "COALESCE(ratio_name,'') LIKE '%2.17%'").fetchone()[0])
    return 0


if __name__ == "__main__":
    sys.exit(main())
