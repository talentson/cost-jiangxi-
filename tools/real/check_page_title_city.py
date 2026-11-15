# -*- coding: utf-8 -*-
"""页首句式的城市解析断言（Chief 2026-11-14 扩大范围）。

规则：**凡页首命中下列两种句式之一，必须解析出 11 个设区市之一，或明判全省表**；
解析不出、或解析出但映射表 `页标题城市` 为空/写着「无页标题」→ 判红。

  ① `XX市新增部分地材信息参考价`（L5 单市补充表）
  ② `XX市各（县、市…）工程常用材料价格汇总表`（县区表，市级归属决定 COUNTY 口径归哪个市）

背景：v5 只把 p123 记成「页标题城市=萍乡 / 来源=无页标题」自相矛盾，另有 5 页县区表
（p84 九江、p115 上饶、p124 宜春、p128 吉安、p137 抚州）页首有市名却 `页标题城市` 为空。
根因是抽取器只认句式①。

用法：python tools\\real\\check_page_title_city.py [--map <v5|v4>]
退出码：0=PASS；1=FAIL（有页解析不出或列不一致）；2=素材缺失。
"""
import argparse
import csv
import io
import os
import re
import sys

WS = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
GATE = os.path.join(WS, "out", "信息价", "_gate")
CITIES = ["南昌", "景德镇", "萍乡", "九江", "新余", "鹰潭", "赣州", "吉安", "宜春", "抚州", "上饶"]

PAT_1 = re.compile(r"(?:19|20)\d{2}\s*年\s*\d{1,2}\s*月\s*([\u4e00-\u9fa5]{2,4}?市)新增部分地材")
PAT_2 = re.compile(r"(?:19|20)\d{2}\s*年\s*\d{1,2}\s*月\s*([\u4e00-\u9fa5]{2,4}?市)各\s*[（(]?\s*县")


def pick_map(explicit=None):
    if explicit:
        return explicit
    for name in ("L3L4_列名城市映射_v6.csv", "L3L4_列名城市映射_v5.csv",
                 "L3L4_列名城市映射_v4.csv"):
        p = os.path.join(GATE, name)
        if os.path.isfile(p):
            return p
    return os.path.join(GATE, "L3L4_列名城市映射_v5.csv")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--map")
    a = ap.parse_args()
    mp = pick_map(a.map)
    if not os.path.isfile(mp):
        print("映射表缺失：%s" % mp)
        return 2
    rows = list(csv.DictReader(io.open(mp, encoding="utf-8-sig")))
    has_city = "页标题城市" in rows[0]
    has_src = "城市证据来源" in rows[0]
    print("映射表：%s（%d 页；含页标题城市列=%s）"
          % (os.path.basename(mp), len(rows), has_city))

    hits, bad = [], []
    for r in rows:
        head = str(r.get("页首首行") or "")
        city = ""
        m = PAT_1.search(head) or PAT_2.search(head)
        if m:
            city = m.group(1).replace("市", "")
            if city not in CITIES:
                city = ""          # 「全省各设区市…」这类不算城市
        if not m or not city:
            # 命中句式但解析不出 11 市 → 除非该页明判全省
            if m and "全省" not in str(r.get("页版式") or r.get("判定v3") or ""):
                bad.append((r.get("页"), "句式命中但解析不出设区市", head[:46]))
            continue
        col_city = (r.get("页标题城市") or "").strip()
        col_src = (r.get("城市证据来源") or "").strip()
        hits.append((r.get("页"), city, col_city, col_src))
        if not has_city:
            bad.append((r.get("页"), "映射表无「页标题城市」列", head[:46]))
        elif col_city != city:
            bad.append((r.get("页"), "页标题城市=%r，页首解析=%r" % (col_city, city), head[:46]))
        elif has_src and "无页标题" in col_src:
            bad.append((r.get("页"), "来源写「无页标题」但页首有市名", head[:46]))

    print("\n%-5s %-6s %-6s %s" % ("页", "页首市名", "列值", "证据来源"))
    for page, city, col, src in sorted(hits, key=lambda x: str(x[0])):
        print("p%-4s %-6s %-6s %s" % (page, city, col or "（空）", src or "-"))
    print("\n句式命中且解析出市名：%d 页" % len(hits))
    if bad:
        print("\n-- 判红 --")
        for page, why, head in bad:
            print("FAIL p%-4s %s ｜ 页首: %s" % (page, why, head))
    print("\nPAGE_TITLE_CITY=%s 命中=%d 问题=%d"
          % ("PASS" if not bad else "FAIL", len(hits), len(bad)))
    print("要求：句式①「XX市新增部分地材」与句式②「XX市各（县、市）…汇总表」都必须解析出 11 设区市之一，"
          "或明判全省表；解析不出即红（v5 的 p123 与 5 页县区表就是因此被漏）")
    return 0 if not bad else 1


if __name__ == "__main__":
    sys.exit(main())
