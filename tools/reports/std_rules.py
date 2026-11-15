# -*- coding: utf-8 -*-
"""清单计算规则查询接口（GB 50500-2008 附录 A–F 抽取结果）。

数据来源：out\\std\\rules\\2008_rules.csv（由 tools\\reports\\extract_rules_2008.py 从
GB50500-2008.pdf 文本层按表格网格抽取）。**这是候选层，不是定版**：
  · 置信 high = 编码/名称/单位/计算规则均取自单元格且规则含"按/以/计算/图示"判据；
  · 置信 mid  = 单位来自同表承接或按规则文本推断；
  · 置信 low  = 规则列空或名称异常（主要集中在附录 C 安装工程，需另行处理）。

用法：
    import std_rules as SR
    SR.stats()                       # 各附录条目数与置信分布
    SR.by_code("010101001")          # 按 12/9 位编码精确查
    SR.by_appendix("A")              # 按附录取全部条目
    SR.search("平整场地")            # 按名称/规则关键词模糊查
"""

import csv
import io
import json
import os

HERE = os.path.dirname(os.path.abspath(__file__))
WS = (os.path.dirname(os.path.dirname(HERE))
      if os.path.basename(HERE) == "reports" else os.path.dirname(HERE))
CSV_PATH = os.path.join(WS, "out", "std", "rules", "2008_rules.csv")
_CACHE = {"rows": None}


def rows():
    if _CACHE["rows"] is None:
        if not os.path.exists(CSV_PATH):
            _CACHE["rows"] = []
        else:
            with io.open(CSV_PATH, encoding="utf-8-sig", newline="") as f:
                _CACHE["rows"] = list(csv.DictReader(f))
    return _CACHE["rows"]


def stats():
    rs = rows()
    by = {}
    for r in rs:
        d = by.setdefault(r["附录"], {"条目": 0, "high": 0, "mid": 0, "low": 0,
                                       "空规则": 0})
        d["条目"] += 1
        d[r["置信"]] = d.get(r["置信"], 0) + 1
        if not r["工程量计算规则"]:
            d["空规则"] += 1
    return {"total": len(rs), "by_appendix": by}


def by_code(code):
    return [r for r in rows() if r["编码"] == str(code).strip()]


def by_appendix(app):
    return [r for r in rows() if r["附录"] == app.upper()]


def search(kw, limit=20, only_confident=True):
    kw = (kw or "").strip()
    out = []
    for r in rows():
        if only_confident and r["置信"] == "low":
            continue
        if kw in r["名称"] or kw in r["工程量计算规则"] or kw in r["项目特征"]:
            out.append(r)
        if len(out) >= limit:
            break
    return out


if __name__ == "__main__":
    s = stats()
    print("总条目 %d" % s["total"])
    for a, d in sorted(s["by_appendix"].items()):
        print("  附录%s：条目 %4d  high %3d  mid %3d  low %4d  空规则 %4d"
              % (a, d["条目"], d["high"], d["mid"], d["low"], d["空规则"]))
    for r in by_code("010101001"):
        print("样例 010101001：%s ｜ %s ｜ %s" % (r["名称"], r["计量单位"],
                                                r["工程量计算规则"]))
