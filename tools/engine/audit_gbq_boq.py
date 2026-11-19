# -*- coding: utf-8 -*-
"""对 gbq_project_boq（GBQ 工程清单行）做体检汇总，输出 md。

补充清单编码（xxBxxx）不计入「不在标准表」，与 boq_check 口径一致。
"""
import collections
import datetime
import re
import sqlite3
import sys

sys.stdout.reconfigure(encoding="utf-8")
DB = r"D:/dsh/计价软件/out/sjms_quota.sqlite"
OUT = r"D:/dsh/计价软件/docs/reference/GBQ工程清单体检.md"


def main() -> int:
    c = sqlite3.connect(f"file:{DB}?mode=ro", uri=True)
    std = {str(r[0])[:9] for r in c.execute('select "项目编码" from std13_bill')}
    std |= {str(r[0])[:9] for r in c.execute("select 项目编码 from std13_bill_std")}
    rows = c.execute("select 工程名,清单编码,名称,项目特征,工程量,合价 from gbq_project_boq").fetchall()
    c.close()
    projs = {r[0] for r in rows}
    supp = re.compile(r"^\d{2}[A-Z]\d{3}")
    ok = supp_n = 0
    no_feat = priced = 0
    gap = collections.Counter()
    for _p, code, _n, feat, _q, amt in rows:
        k = str(code)[:9]
        if supp.match(k):
            supp_n += 1
        elif k in std:
            ok += 1
        else:
            gap[k] += 1
        if not (feat or "").strip():
            no_feat += 1
        if (amt or "") not in ("", "0"):
            priced += 1
    total = len(rows)
    md = ["# GBQ 工程清单体检（自动生成）", "",
          f"- 生成时间：{datetime.datetime.now():%Y-%m-%d %H:%M}",
          f"- 工程 {len(projs)} 本｜清单行 {total}",
          f"- 标准编码命中：**{ok}/{total} = {ok/total:.1%}**",
          f"- 补充清单编码（xxBxxx）：{supp_n} 行（合法补充项）",
          f"- 编码缺失：{total - ok - supp_n} 行", "",
          f"- 项目特征为空：{no_feat} 行", f"- 有合价行：{priced} 行", "",
          "## 缺口编码 Top10", "", "| 9位编码 | 出现次数 |", "|---|---|"]
    md += [f"| {code} | {n} |" for code, n in gap.most_common(10)]
    open(OUT, "w", encoding="utf-8").write("\n".join(md))
    print(f"工程 {len(projs)}｜清单 {total}｜标准命中 {ok}（{ok/total:.1%}）"
          f"｜补充码 {supp_n}｜缺失 {total-ok-supp_n}｜无特征 {no_feat}｜有价 {priced}")
    print("缺口 Top5:", gap.most_common(5))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
