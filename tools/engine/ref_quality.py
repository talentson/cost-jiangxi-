# -*- coding: utf-8 -*-
"""参考库质量体检：异常含量、重复配对、单位系数缺口、专业覆盖。产出 Markdown 报告。"""
from __future__ import annotations

import os
import sqlite3
import sys
from collections import Counter

sys.stdout.reconfigure(encoding="utf-8")
DB = r"D:/dsh/计价软件/out/sjms_quota.sqlite"
OUT = r"D:/dsh/计价软件/docs/reference/参考库质量.md"


def main() -> int:
    con = sqlite3.connect(f"file:{DB}?mode=ro", uri=True)
    con.row_factory = sqlite3.Row
    cols = {r[1] for r in con.execute("PRAGMA table_info(bill_quota_ref_all)")}
    lines = ["# 参考库质量体检", ""]
    total = con.execute("SELECT COUNT(*) FROM bill_quota_ref_all").fetchone()[0]
    codes = con.execute("SELECT COUNT(DISTINCT 清单编码) FROM bill_quota_ref_all").fetchone()[0]
    lines.append("配对总数 **%d**，覆盖清单 **%d**。" % (total, codes))

    # 1) 专业分布
    prof = con.execute(
        "SELECT substr(清单编码,1,2) p, COUNT(*) n, COUNT(DISTINCT 清单编码) m "
        "FROM bill_quota_ref_all GROUP BY p ORDER BY n DESC").fetchall()
    lines += ["", "## 一、专业分布", "", "| 专业码 | 配对 | 清单 |", "|---|---|---|"]
    for r in prof:
        lines.append("| %s | %d | %d |" % (r["p"], r["n"], r["m"]))

    # 2) 含量异常（折算含量 ≤0 或 >10，或缺失）
    if "折算含量" in cols:
        bad = con.execute(
            "SELECT COUNT(*) FROM bill_quota_ref_all WHERE 折算含量 IS NULL OR 折算含量<=0 OR 折算含量>10").fetchone()[0]
        lines += ["", "## 二、折算含量异常", "",
                  "含量 ≤0 或 >10 或缺失的配对：**%d** 条（占 %.1f%%）。这类不进「历史套法」，只作线索。"
                  % (bad, 100.0 * bad / max(total, 1))]
    # 3) 单位系数缺口
    if "单位系数" in cols:
        miss = con.execute(
            "SELECT COUNT(*) FROM bill_quota_ref_all WHERE 单位系数 IS NULL OR 单位系数=0").fetchone()[0]
        lines += ["", "## 三、单位系数缺口", "",
                  "单位系数缺失：**%d** 条（占 %.1f%%）。缺失时按 1 处理但必须披露。" % (miss, 100.0 * miss / max(total, 1))]
    # 4) 重复配对
    dup = con.execute(
        "SELECT COUNT(*) FROM (SELECT 清单编码,定额编号,COUNT(*) c FROM bill_quota_ref_all "
        "GROUP BY 清单编码,定额编号 HAVING c>1)").fetchone()[0]
    lines += ["", "## 四、重复配对", "", "同一清单+同一定额出现多次：**%d** 组。" % dup]

    # 5) 多套法分布
    multi = con.execute(
        "SELECT COUNT(*) FROM (SELECT 清单编码 FROM bill_quota_ref_all "
        "GROUP BY 清单编码 HAVING COUNT(DISTINCT 定额编号)>1)").fetchone()[0]
    dist = con.execute(
        "SELECT n, COUNT(*) c FROM (SELECT 清单编码, COUNT(DISTINCT 定额编号) n "
        "FROM bill_quota_ref_all GROUP BY 清单编码) GROUP BY n ORDER BY n").fetchall()
    lines += ["", "## 五、多套法分布", "",
              "有 ≥2 种套法的清单：**%d**。" % multi, "", "| 套法数 | 清单数 |", "|---|---|"]
    for r in dist:
        lines.append("| %d | %d |" % (r["n"], r["c"]))

    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(OUT, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    print("写出", OUT)
    print("配对 %d｜清单 %d｜多套法 %d｜含量异常 %s｜单位系数缺 %s"
          % (total, codes, multi,
             con.execute("SELECT COUNT(*) FROM bill_quota_ref_all WHERE 折算含量<=0 OR 折算含量>10").fetchone()[0]
             if "折算含量" in cols else "n/a",
             con.execute("SELECT COUNT(*) FROM bill_quota_ref_all WHERE 单位系数 IS NULL OR 单位系数=0").fetchone()[0]
             if "单位系数" in cols else "n/a"))
    con.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
