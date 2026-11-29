# -*- coding: utf-8 -*-
"""缺口购置/补数清单：按册列出缺哪些子目，便于补书或补录。

产出 docs/reference/缺口补数清单.md
"""
from __future__ import annotations

import datetime
import sqlite3
import sys

sys.path.insert(0, r"D:/dsh/计价软件")
sys.path.insert(0, r"D:/dsh/计价软件/_pylibs2")
sys.stdout.reconfigure(encoding="utf-8")

from tools.engine.plan_price import plans_for          # noqa: E402
from tools.engine.quota_suggest import suggest         # noqa: E402

DB = r"D:/dsh/计价软件/out/sjms_quota.sqlite"
OUT = r"D:/dsh/计价软件/docs/reference/缺口补数清单.md"
SZ_VOL = {"0401": "第一册 土石方", "0402": "第二册 道路", "0403": "第三册 桥涵",
          "0404": "第四册 隧道", "0405": "第五册 管网", "0406": "第六册 水处理",
          "0407": "第七册 生活垃圾", "0408": "第八册 路灯", "0409": "第九册 钢筋",
          "0410": "第十册 拆除", "0411": "第十一册 措施", "0413": "第十一册 措施"}
HOUSE = {"01": "房建与装饰(2017)", "02": "房建与装饰(2017)", "03": "通用安装(2017)",
         "05": "园林绿化(2023)", "08": "房建与装饰(2017)"}


def main() -> int:
    con = sqlite3.connect(f"file:{DB}?mode=ro", uri=True)
    bills = con.execute(
        "SELECT DISTINCT 清单编码, 名称 FROM gbq_project_boq WHERE trim(ifnull(清单编码,''))<>''"
    ).fetchall()
    con.close()
    FEE_WORDS = ("安全文明施工", "临时设施", "夜间施工", "二次搬运", "冬雨季", "已完工程保护",
                 "赶工", "检验试验", "工程定位", "特殊地区")
    REAL_WORDS = ("签证", "暂估", "认价", "索赔", "零星")
    gaps = []
    for code, name in bills:
        if str(code).startswith(("0413", "0411")):
            continue
        if any(w in (name or "") for w in FEE_WORDS) or any(w in (name or "") for w in REAL_WORDS):
            continue
        if "B" in str(code) and not str(code)[:2] in ("AB", "BB"):
            continue
        if plans_for(code, limit_sources=1):
            continue
        if any(x.score >= 50 for x in suggest(code, name or "", k=3)):
            continue
        pref = str(code)[:4]
        first2 = str(code)[:2]
        vol = SZ_VOL.get(pref) or HOUSE.get(first2)
        if not vol:
            vol = {"AB": "房建与装饰(措施)", "BB": "房建与装饰(措施)",
                   "08": "通用安装(2017)"}.get(first2, "未分类")
        gaps.append((str(code), (name or "").strip(), vol))
    gaps.sort(key=lambda g: (g[2], g[0]))
    lines = ["# 缺口补数清单（按册）", "",
             f"- 生成时间：{datetime.datetime.now():%Y-%m-%d %H:%M}",
             f"- 缺口：**{len(gaps)}** 条（措施项目 0413 已单列，不在内）", "",
             "| 应查册 | 条数 |", "|---|---|"]
    cnt = {}
    for _, _, v in gaps:
        cnt[v] = cnt.get(v, 0) + 1
    for v, n in sorted(cnt.items(), key=lambda kv: -kv[1]):
        lines.append("| %s | %d |" % (v, n))
    cur = None
    for code, name, vol in gaps:
        if vol != cur:
            lines += ["", f"## {vol}", "", "| 清单编码 | 名称 |", "|---|---|"]
            cur = vol
        lines.append("| %s | %s |" % (code, name[:24]))
    lines += ["", "> 说明：这些条目在现有全部库（2000–2023）原始解析里都没有 ≥50 分候选，",
              "> 需按册翻书确认是「书里没有」还是「OCR 漏了」，再决定补书或补录。"]
    open(OUT, "w", encoding="utf-8").write("\n".join(lines) + "\n")
    print("写出", OUT)
    print("缺口 %d：%s" % (len(gaps), cnt))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
