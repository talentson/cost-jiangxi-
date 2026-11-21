# -*- coding: utf-8 -*-
"""独立复核计价引擎的 2004 费率对账（自己写 SQL、自己读 CSV，不调它的 _dict_rates）。

只用它的 JSON 当「被核对的主张」，逐条自己重算：
  · 程序侧费率：直接从 out\\取费程序_江西2004.csv 的 Summary 行取 CostRatio（原文）
  · 字典侧费率：直接从 out\\gld_derived.sqlite 的 fee_rate_2004 取同维度值
  · 比对口径：一类工程 + 市区（它自报的基准维度）
"""
from __future__ import annotations

import csv
import io
import json
import os
import re
import sqlite3
import sys

WS = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
CSV = os.path.join(WS, "out", "取费程序_江西2004.csv")
DB = os.path.join(WS, "out", "gld_derived.sqlite")
JSON = os.path.join(WS, "out", "real", "2004费率对账_程序vs序列级.json")

ALIAS = {
    "企业管理费(含税)": "管理费", "企业管理费（含税）": "管理费", "企业管理费": "管理费",
    "临时设施费明细": "临时设施费", "夜间施工等六项费明细": "夜间施工等六项费",
    "危险作业意外伤害保险": "危险作业意外伤害险",
    "环保、文明、安全施工费明细": "环保文明施工费", "环保、文明、安全施工费": "环保文明施工费",
    "增值税（销项税额)": "销项税额", "增值税(销项税额)": "销项税额",
    "七项组织措施项目费": "七项组织措施费", "其他组织措施项目费": "其他组织措施费",
    "安全防护、文明施工措施费": "安全文明施工费",
}
SITE = {"市区": "1", "县、镇": "2", "非市区、县、镇": "3"}
CLASS = {"一类工程": "1", "二类工程": "2", "三类工程": "3", "四类工程": "4"}


def norm(s: str) -> str:
    """归一化费率名：**先去掉全部空白**再处理后缀与括号。

    踩过的坑（2026-11-18 第一版）：CSV 里 Description 带**前导空格**（'  临时设施费明细'），
    而别名表里没有空格，于是 ALIAS.get 全部落空、字典查询全部 0 命中，
    脚本却给出 `VERDICT=一致` —— **比对 0 条也是「一致」，这是最危险的一类假绿**。
    故：① 键一律去空白；② 下面显式断言「比对条数 > 0」，为 0 直接 VOID。
    """
    s = re.sub(r"\s+", "", s or "")
    s = s.strip("'").strip('"')          # ★ CSV 原文用单引号包裹：'养老保险费'
    if s.endswith("明细"):
        s = s[:-2]
    return s.replace("（", "(").replace("）", ")").strip()


ALIAS_N = {re.sub(r"\s+", "", k).strip("'"): v for k, v in ALIAS.items()}


def check_join_key() -> int:
    """判据：跨计税/跨文件的对照**必须按 专业ID join，不得按专业名**。

    2026-11-19 实测（数据侧提醒，我核实）：`费率映射_长表.csv` 里
      专业ID 去重 = **20** ｜ 专业名 去重 = **21**
      ID 1063 → 一般计税文件叫「混凝土、木构件制作安装工程」（带顿号）
                简易计税文件叫「混凝土木构件制作安装工程」（不带顿号）
    按名称 join 时，这两个名字各只在**单侧**出现 → 该专业**静默漏掉**，
    数少一个而没有任何报错。它是「同族一般==简易」这类对照的天然漏项。
    """
    import collections
    long_csv = os.path.join(WS, "out", "fee_2004_gsp", "费率映射_长表.csv")
    if not os.path.exists(long_csv):
        print("JOIN_KEY=VOID 缺长表 %s（判据没咬到对象，不得判 OK）" % long_csv)
        return 2
    rows = list(csv.DictReader(io.open(long_csv, encoding="utf-8-sig", newline="")))
    ids = {r.get("专业ID") for r in rows if r.get("专业ID")}
    names = {r.get("专业名") for r in rows if r.get("专业名")}
    # ★ 0 行 / 字段缺失不得当成「一一对应」——那正是判据没咬到对象的形态
    if not ids or not names:
        print("JOIN_KEY=VOID 长表 %d 行但抽不到 专业ID/专业名（列名变了？）" % len(rows))
        return 2
    byid = collections.defaultdict(set)
    for r in rows:
        if r.get("专业ID"):
            byid[r["专业ID"]].add(r["专业名"])
    multi = {i: sorted(ns) for i, ns in byid.items() if len(ns) > 1}
    print("JOIN_KEY 专业ID=%d ｜ 专业名=%d ｜ 同ID多名称=%s"
          % (len(ids), len(names), multi or "无"))
    if len(ids) == len(names) and not multi:
        print("JOIN_KEY_OK 名称与ID一一对应，按名称 join 也行")
        return 0
    print("JOIN_KEY_OK 存在同ID多名称 → **跨计税/跨文件对照必须按 专业ID**；"
          "按名称 join 会静默漏掉：%s" % list(multi.values()))
    return 1


def main() -> int:
    claim = json.load(io.open(JSON, encoding="utf-8")) if os.path.exists(JSON) else None
    print("被核对主张文件：%s" % ("有" if claim else "无（跳过对照）"))
    if claim:
        combos = claim.get("combos") or claim.get("results") or []
        print("它自报的组合数 = %s" % (len(combos) if isinstance(combos, list) else "非列表"))
        if isinstance(combos, list) and combos:
            bad = [c for c in combos if c.get("mismatches") or c.get("unmapped")]
            print("它自报有问题的组合 = %d" % len(bad))

    con = sqlite3.connect("file:%s?mode=ro" % DB.replace("\\", "/"), uri=True)
    con.row_factory = sqlite3.Row
    with io.open(CSV, encoding="utf-8-sig", newline="") as f:
        rows = list(csv.DictReader(f))
    print("源件：CSV %d 行 ｜ fee_rate_2004 %d 行"
          % (len(rows), con.execute("select count(*) c from fee_rate_2004").fetchone()["c"]))

    fam = "定额计价工料法__费用文件__%s__13清单04定额__"
    checked = mism = unmapped = ambig = 0
    samples = []
    for tax in ("一般计税", "简易计税"):
        files = sorted({(r["__file"] or "").strip() for r in rows
                        if (r["__file"] or "").strip().startswith(fam % tax)})
        for fk in files:
            spec = fk.rsplit("__", 1)[-1].rsplit(".", 1)[0]
            prog = [r for r in rows if (r["__file"] or "").strip() == fk
                    and (r["__table"] or "").strip() == "Summary"
                    and (r["CostCode"] or "").strip() and (r["CostRatio"] or "").strip()]
            for r in prog:
                name = (r["Description"] or "").strip()
                key = ALIAS_N.get(re.sub(r"\s+", "", name), norm(name))
                cur = con.execute(
                    "select ratio_name,cond,rate,site_id,project_class_id from fee_rate_2004 "
                    "where specialty=? and tax_method=? and (ratio_name=? or ratio_name=?)",
                    (spec, tax, key, norm(name))).fetchall()
                hit = [x for x in cur if x["site_id"] == SITE["市区"]
                       and x["project_class_id"] == CLASS["一类工程"]]
                if not hit:
                    hit = [x for x in cur if x["site_id"] == SITE["市区"]
                           and x["project_class_id"] is None]
                if not hit:
                    hit = [x for x in cur if x["site_id"] is None
                           and x["project_class_id"] is None]
                if not hit:
                    unmapped += 1
                    continue
                vals = {str(x["rate"]).strip() for x in hit}
                if len(vals) > 1:
                    ambig += 1
                    continue
                checked += 1
                if str(r["CostRatio"]).strip() != vals.pop():
                    mism += 1
                    if len(samples) < 5:
                        samples.append((spec, tax, name, r["CostRatio"],
                                        [x["rate"] for x in hit]))
    con.close()
    print()
    print("本人独立重算（一类工程·市区，含 2 种计税）：")
    print("  比对通过 = %d ｜ 不符 = %d ｜ 字典无同维度名 = %d ｜ 政策档多值 = %d"
          % (checked, mism, unmapped, ambig))
    for s in samples:
        print("   不符 %s/%s %s 程序=%s 字典=%s" % s)
    if checked == 0:
        print("VERDICT=VOID（比对 0 条 —— 判据没咬到对象，本次复核无效，不得写成「一致」）")
        return 2
    print("VERDICT=%s" % ("一致" if mism == 0 else "有不符，需逐条定性"))
    return 0 if mism == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
