# -*- coding: utf-8 -*-
"""页标题城市 与 库内 city 一致性（断言 ⑪ 第二维，四态版）。

四态（Chief 2026-11-14 定，第四态**条件式**）：

| 态 | 触发条件 | 含义 |
|---|---|---|
| **PASS** | 证据表判该页为「某市单市表 / L5」且库内全页同一城市 | 一致 |
| **WARN** | 同上，但库内该页仍是 `全省`／`分市·待核实` | 证据在、库没跟上，**不可引用** |
| **FAIL** | 同上，但库内记成**另一个市** | 错标，最难发现 |
| **属性未定（单列，不落 WARN）** | 证据表判该页「页面属性未定」 | 页面属性本来就没定，与「库没跟上」性质不同 |

**第四态必须是条件式**：`p59–p69` 是横版 11 市对照表，一页多城市本来就合法；
若写成“一页多城市即红”，这 8 页会全部误报。所以只有证据表**判过**「某市单市表/L5」的页才做同城校验。
证据表没判过的页 → 不校验（记入「未判页」计数，不当作通过）。

用法：python tools\\real\\check_page_city_consistency.py [--issue 2021-06] [--evidence ...]
退出码：0=PASS；2=WARN 或属性未定>0；1=FAIL。
"""
import argparse
import csv
import os
import re
import sqlite3
import sys

WS = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
EV = os.path.join(WS, "out", "信息价", "_gate", "页面属性_页标题人工核.csv")
DB = os.path.join(WS, "out", "信息价", "info_price.sqlite")
SINGLE_CITY_KINDS = ("L5", "单市表")


def kind_is_single(kind):
    k = (kind or "").strip()
    return any(x in k for x in SINGLE_CITY_KINDS)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--issue", default="2021-06")
    ap.add_argument("--evidence", default=EV)
    ap.add_argument("--map", help="改用映射表 v2（L3L4_列名城市映射_v2.csv）做只读试算，"
                                  "不改变主线的读取路径")
    a = ap.parse_args()

    if a.map:
        # v2 → 四态输入：L5<市>市新增地材表 → 单市；全省表 → 全省；市本级表 → 多市；
        # L3县市表 → 县区（要求该页县区行>0，且不混进市本级）
        if not os.path.isfile(a.map):
            print("映射表缺失：%s" % a.map)
            return 1
        with open(a.map, encoding="utf-8-sig") as fh:
            raw = list(csv.DictReader(fh))
        ev = []
        for r in raw:
            # 分支一律按「页版式」（v4 新增列），不再从判定v2 反推——
            # v2 曾把 p59–p69 判成「市本级表」，而它们实为横版多市对照，
            # 靠“多城市合法”恰好没报错，属结论对、过程错。
            layout = (r.get("页版式") or "").strip()
            kind_v3 = (r.get("判定v3") or "").strip()
            # 城市优先取「页标题城市」列（v5 起重有该列）；没有才从 L5 判定里解析。
            # v6 已给 p123 补上「萍乡」，所以它不再是"无城市证据"。
            city = (r.get("页标题城市") or "").strip()
            if not city:
                m = re.match(r"L5(.+?)市新增地材表", kind_v3)
                if m:
                    city = m.group(1)
            if layout == "竖版单市":
                kind = "L5某市新增地材表"
            elif layout == "横版多市对照":
                kind = "横版多市对照"
            elif layout == "县区表":
                kind = "L3县市表"
            elif city and city != "全省":
                # 映射表里 `页版式` 仍写「全省表」、但 `页标题城市` 已改判成某市（p70 南昌、
                # p191 赣州）——自相矛盾。**以城市列为准**：有城市就按单市校验，
                # 否则库内已改的 CITY_* 会被误判成"与全省表不符"。
                kind = "L5某市新增地材表"
            elif layout == "全省表":
                kind = "全省表"
            else:
                kind = layout or "页面属性未定"
            ev.append({"期次": r.get("期次"), "页": r.get("页"), "页标题城市": city,
                       "页首原文": r.get("页首首行") or "", "判定": kind,
                       "核对方式": r.get("判定来源") or "", "核对人": "数据侧映射",
                       "日期": "2026-11-14",
                       "分市待核实行数": r.get("分市待核实行数") or "0"})
        print("（只读试算：判定来源 = %s；分支依据 = 页版式列；主线读取路径未改）"
              % a.map.replace(WS + os.sep, ""))
        # ---- 结构断言（Chief 2026-11-14）：11 / 10 / {p123} 三者必须同时成立 ----
        single = [r for r in raw if (r.get("页版式") or "").strip() == "竖版单市"]
        with_city = [r for r in single
                     if (r.get("页标题城市") or "").strip()
                     or re.match(r"L5(.+?)市新增地材表", (r.get("判定v3") or ""))]
        no_city = sorted(str(r.get("页")) for r in single
                         if r not in with_city)
        # 基线外置：改基线只改这个文件，不改代码（Chief 2026-11-14）
        import json as _json
        base_file = os.path.join(WS, "out", "real", "页面版式_基线.json")
        exp = {"竖版单市": 11, "有城市证据": 10, "无城市证据页": ["123"]}
        if os.path.isfile(base_file):
            try:
                exp.update(_json.load(open(base_file, encoding="utf-8")))
            except Exception:
                pass
        cur = {"竖版单市": len(single), "有城市证据": len(with_city),
               "无城市证据页": no_city}
        struct_ok = (cur == {k: exp[k] for k in cur})
        print("结构断言：需同城校验页=%d（基线 %d）∧ 有城市证据页=%d（基线 %d）∧ 无城市证据页=%s（基线 %s）→ %s"
              % (len(single), exp["竖版单市"], len(with_city), exp["有城市证据"],
                 no_city, exp["无城市证据页"], "PASS" if struct_ok else "FAIL"))
        print("口径：可同城校验 %d 页（有城市证据）／单市但无城市证据 %d 页（%s，库内自证一致，不判 WARN）"
              % (len(with_city), len(no_city), "、".join("p%s" % x for x in no_city) or "-"))
        if not struct_ok:
            print("基线变更：请把 %s 的 %s 改成当前值 %s（这是数据补全后的正常变化，"
                  "改基线而不是放宽断言）"
                  % (base_file.replace(WS + os.sep, ""),
                     _json.dumps({k: exp[k] for k in cur}, ensure_ascii=False),
                     _json.dumps(cur, ensure_ascii=False)))
        a.struct_ok = struct_ok
        a.no_city = no_city
    elif os.path.isfile(a.evidence):
        with open(a.evidence, encoding="utf-8-sig") as fh:
            ev = [r for r in csv.DictReader(fh)]
    else:
        print("证据表缺失：%s" % a.evidence)
        return 1

    con = sqlite3.connect("file:%s?mode=ro" % DB.replace("\\", "/"), uri=True)
    res, undecided, skipped = [], [], []
    for r in ev:
        page = (r.get("页") or "").strip().lstrip("pP")
        kind = (r.get("判定") or "").strip()
        want = (r.get("页标题城市") or "").strip()
        q = con.execute(
            "select city, price_scope, count(*) from info_price"
            " where issue=? and page=? group by 1,2", (a.issue, page)).fetchall()
        if not q:
            skipped.append((page, kind, "库里无该页行"))
            continue
        total = sum(x[2] for x in q)
        detail = "；".join("%s/%s×%d" % (x[0], x[1], x[2]) for x in q)
        # 非材料页（p24 机械台班）：price_scope='NON_MATERIAL' 的行**不参与**页面城市校验，
        # 与断言 B 的豁免同口径。显式列出，不静默跳过（Chief 2026-11-14 定案）。
        if all(str(x[1]) == "NON_MATERIAL" for x in q):
            res.append(("EXEMPT", page, "非材料", detail[:60], total))
            continue
        if kind_is_single(kind) and want:
            same = sum(x[2] for x in q if x[0] == want)
            pend = sum(x[2] for x in q if x[0] in ("全省", "", "分市·待核实"))
            other = total - same - pend
            if same == total:
                res.append(("PASS", page, want, detail, total))
            elif other > 0:
                res.append(("FAIL", page, want, detail, total))
            else:
                res.append(("WARN", page, want, detail, total))
        elif "横版" in kind or "多市" in kind:
            cities = sorted({x[0] for x in q if x[0] not in ("", "分市·待核实")})
            # 横版多市对照：一页多城市合法，只要不是单市断言就 PASS
            res.append(("PASS", page, "（横版多市）", "%d 城市：%s｜%s"
                        % (len(cities), "、".join(cities[:12]), detail[:40]), total))
        elif "全省" in kind:
            # 全省表也是**确定判定**：全页应为 city='全省'；混进某个市就是错标（比"未定"严重）
            n_prov = sum(x[2] for x in q if x[0] == "全省")
            if n_prov == total:
                res.append(("PASS", page, "全省表", detail[:60], total))
            else:
                res.append(("FAIL", page, "全省表", detail[:60], total))
        elif "市本级" in kind or "L3" in kind or "县市" in kind:
            # 市本级表/县市表同样是确定判定，但**一页多城市合法**（横版对照表）：
            # 只要求 scope 与判定一致（市本级 → CITY_*；县市表 → COUNTY_*），不要求同一城市。
            want_pref = "CITY" if "市本级" in kind else "COUNTY"
            ok_scope = sum(x[2] for x in q if str(x[1]).startswith(want_pref))
            n_prov = sum(x[2] for x in q if x[0] == "全省")
            n_pend = sum(x[2] for x in q if x[0] == "分市·待核实")
            other = total - ok_scope - n_prov - n_pend
            cities = len({x[0] for x in q if x[0] not in ("", "分市·待核实", "全省")})
            note = "%s｜%d 城市" % (detail[:44], cities)
            if other > 0 or n_prov > 0:
                res.append(("FAIL", page, kind[:8], note, total))
            else:
                res.append(("PASS", page, kind[:8], note, total))
            if n_pend:
                undecided.append((page, "含分市·待核实（行级）", n_pend, total, detail))
        else:
            n_pend = sum(x[2] for x in q if x[0] == "分市·待核实")
            undecided.append((page, kind or "未判", n_pend, total, detail))
    # 全期「分市·待核实」总账（不只证据表里的页）
    pend_rows = con.execute(
        "select count(*), count(distinct page) from info_price"
        " where issue=? and city='分市·待核实'", (a.issue,)).fetchone()
    con.close()

    print("== 页标题城市 vs 库内 city（期 %s，四态）==" % a.issue)
    print("%-5s %-4s %-10s %-6s %s" % ("状态", "页", "页标题/版式", "行数", "库内分布"))
    for st, page, want, detail, n in res:
        print("%-5s p%-3s %-10s %-6d %s" % (st, page, want[:10], n, detail[:64]))
    if undecided:
        print("\n-- 属性未定（单列，不落 WARN）--")
        for page, kind, n_pend, total, detail in undecided:
            print("属性未定 p%-3s %-16s 分市·待核实 %d/%d 行  %s"
                  % (page, kind[:16], n_pend, total, detail[:50]))
    if skipped:
        print("\n-- 证据表有、库里无该页 --")
        for page, kind, why in skipped:
            print("SKIP p%-3s %-14s %s" % (page, kind[:14], why))

    n_pass = sum(1 for x in res if x[0] == "PASS")
    n_warn = sum(1 for x in res if x[0] == "WARN")
    n_fail = sum(1 for x in res if x[0] == "FAIL")
    n_exempt = sum(1 for x in res if x[0] == "EXEMPT")
    # 未校验页：证据来源不是「页标题」的页（数据自证/排除法推出）——PASS 必须带这个数，
    # 否则就是假绿（Chief 2026-11-14：60 页全省判定从未核过页标题）。
    unverified = [r for r in ev
                  if "页标题" not in str(r.get("核对方式") or "")]
    print("\n全期 city='分市·待核实'：%d 行 / %d 页（属「属性未定」，不是 WARN）"
          % (pend_rows[0], pend_rows[1]))
    print("PAGE_CITY=%s PASS=%d WARN=%d FAIL=%d 豁免(非材料)=%d 属性未定=%d 未判页=%d"
          % ("FAIL" if n_fail else ("WARN" if (n_warn or undecided) else "PASS"),
             n_pass, n_warn, n_fail, n_exempt, len(undecided), len(skipped)))
    print("※ 其中 %d 页的判定**未经页标题校验**（来源：数据自证/排除法）——"
          "该数字归零前，PAGE_CITY 不得单独作为出件判据" % len(unverified))
    print("说明：只有证据表判为「某市单市表/L5」的页才做同城校验；横版多市合法；"
          "「分市·待核实」单列不计 WARN")
    if getattr(a, "struct_ok", True) is False:
        print("STRUCT=FAIL 结构断言未过（页版式/城市证据/无城市证据页三者应恒为 11/10/[p123]）")
        return 1
    return 0 if not n_fail and not n_warn and not undecided else (1 if n_fail else 2)


if __name__ == "__main__":
    sys.exit(main())
