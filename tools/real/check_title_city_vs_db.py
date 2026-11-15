# -*- coding: utf-8 -*-
"""断言 B：页标题城市 与库内 (city, price_scope) 必须一致（Chief 2026-11-14）。

判据：
  · `页标题城市 ∈ 11 设区市`  ⇒ 库内该页 `city == 该市` ∧ `price_scope` 以 CITY 开头；
  · `页标题城市 == 全省`      ⇒ 库内该页 `city == '全省'` ∧ `price_scope` 以 PROVINCE 开头；
  · 页标题城市为空（无页标题证据）→ 本断言不覆盖，单列「未覆盖页」计数。

建这条的原因：p24 页标题明写「2021年九江市…」，库内 24 行却仍是 `全省/PROVINCE`。
它落在断言 A（全省页不得出现市名）与"无断言"之间的缝隙里：A 因为它已改判成页标题档而不扫它，
于是**安静的绿灯**。这条一建，p24 立刻红——它该不该红，正是还没给的准入决策。

用法：python tools\\real\\check_title_city_vs_db.py [--map v10] [--issue 2021-06]
退出码：0=PASS；1=FAIL。
"""
import argparse
import csv
import io
import os
import sqlite3
import sys

WS = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
GATE = os.path.join(WS, "out", "信息价", "_gate")
DB = os.path.join(WS, "out", "信息价", "info_price.sqlite")
CITIES = ["南昌", "景德镇", "萍乡", "九江", "新余", "鹰潭", "赣州", "吉安", "宜春", "抚州", "上饶"]


def pick_map(explicit=None):
    if explicit:
        return explicit
    for n in ("L3L4_列名城市映射_v10.csv", "L3L4_列名城市映射_v9.csv",
              "L3L4_列名城市映射_v7.csv"):
        p = os.path.join(GATE, n)
        if os.path.isfile(p):
            return p
    return os.path.join(GATE, "L3L4_列名城市映射_v10.csv")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--map")
    ap.add_argument("--issue", default="2021-06")
    a = ap.parse_args()
    mp = pick_map(a.map)
    if not os.path.isfile(mp):
        print("映射表缺失：%s" % mp)
        return 2
    rows = list(csv.DictReader(io.open(mp, encoding="utf-8-sig")))
    if "页标题城市" not in rows[0]:
        print("映射表无「页标题城市」列：%s" % mp)
        return 2

    con = sqlite3.connect("file:%s?mode=ro" % DB.replace("\\", "/"), uri=True)
    fail, covered, uncovered, exempt = [], 0, 0, []
    for r in rows:
        want = (r.get("页标题城市") or "").strip()
        pg = str(r.get("页"))
        if not want:
            uncovered += 1
            continue
        covered += 1
        layout = (r.get("页版式") or "").strip()
        if layout == "横版多市对照":
            # 一页合法列多市，页标题城市=全省，不能要求 city=='全省'
            continue
        cols = "city, price_scope, count(*)"
        has_parent = True
        try:
            con.execute("select city_parent from info_price limit 1")
        except Exception:
            has_parent = False
        if has_parent:
            cols += ", city_parent"
        q = con.execute(
            "select %s from info_price where issue=? and page=? group by 1,2%s"
            % (cols, ",4" if has_parent else ""), (a.issue, pg)).fetchall()
        if not q:
            fail.append((pg, want, "库里该页无行", ""))
            continue
        n = sum(x[2] for x in q)
        detail = "；".join("%s/%s×%d" % (x[0], x[1], x[2]) for x in q)
        # 非材料豁免（Chief 2026-11-14 定案）：p24 机械台班走 price_scope='NON_MATERIAL' +
        # usable=0，**不参与 city 一致性校验**，但必须在输出里显式写出来。
        # 一条永远红的断言等于没有断言——豁免要说清，不能悄悄跳过。
        if all(str(x[1]) == "NON_MATERIAL" for x in q):
            exempt.append((pg, want, detail, n))
            continue
        if layout == "县区表" and want in CITIES:
            # 县区页：库内 city 是县名，正确判据是 price_scope=COUNTY_* ∧ city_parent==该市
            if has_parent:
                # 「分市·待核实」行本来就没有 parent，不算不符；只核已定归属的行
                bad = [x for x in q
                       if str(x[0]) != "分市·待核实"
                       and (not str(x[1]).startswith("COUNTY")
                            or str(x[3] or "").replace("市", "") != want)]
            else:
                bad = [x for x in q if not str(x[1]).startswith("COUNTY")]
        elif want in CITIES:
            ok = all(x[0] == want and str(x[1]).startswith("CITY") for x in q)
            bad = [] if ok else q
        elif want == "全省":
            ok = all(x[0] == "全省" and str(x[1]).startswith("PROVINCE") for x in q)
            bad = [] if ok else q
        else:
            continue
        if bad:
            fail.append((pg, want, detail, n))

    con.close()
    print("映射表：%s｜有页标题城市 %d 页（覆盖）｜无城市 %d 页（不覆盖）"
          % (os.path.basename(mp), covered, uncovered))
    if fail:
        print("\n-- 判红：页标题与库内 (city, price_scope) 不一致 --")
        for pg, want, detail, n in fail:
            print("FAIL p%-4s 页标题=%s ｜ 库内: %s" % (pg, want, detail))
    if exempt:
        print("\n-- 豁免（非材料价，明确列出而非静默跳过）--")
        for pg, want, detail, n in exempt:
            print("EXEMPT p%-4s 页标题=%s ｜ %s ｜ 已按非材料排除、不参与 city 一致性校验"
                  % (pg, want, detail))
    print("\nTITLE_CITY_VS_DB=%s 覆盖=%d 不符=%d 豁免=%d"
          % ("PASS" if not fail else "FAIL", covered, len(fail), len(exempt)))
    print("说明：p24（页标题九江、库内全省）应在此处红——它是「非材料・移池待准入」的显式记录，"
          "不是可以安静通过的状态")
    return 0 if not fail else 1


if __name__ == "__main__":
    sys.exit(main())
