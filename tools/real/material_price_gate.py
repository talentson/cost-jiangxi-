# -*- coding: utf-8 -*-
"""材料价五级元数据门禁（G9）。

上游 `market-pricing-fallback.md` 定了五级数据源优先级（当期信息价 > ≥3 家厂家报价 >
企业历史合同/结算 > 省级信息网近期价×地区系数 > 全国参考指标×系数），并要求每条价格
必须带：**来源（写到期号）／是否含税／有效期建议**。

落到本组的硬规矩：
  * `material_swap_pool` 必须有 `source_level / source_ref / tax_included / valid_until` 四列；
  * `source_level >= 4`（省级网近期价、全国参考指标）**禁止进入任何审定件**；
  * 无级/无来源的价格一律「待询价」，不进合计（既有规矩）。

**本门禁的三态（关键）**：
  0 = 通过（四列齐全、高等级价格未进审定件）
  1 = 不通过（有 source_level>=4 的行被审定件引用，或四列不全但有脏值）
  2 = 未实施（四列不存在）——**必须与「通过」区分**，不能因为查不到就报绿。

用法：python tools\\real\\material_price_gate.py [--pool DB] [--projects DIR]
"""
import argparse
import os
import sqlite3
import sys

WS = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
DEFAULT_POOL = os.path.join(WS, "out", "gld_derived.sqlite")
DEFAULT_PROJECTS = os.path.join(WS, "out", "projects", "real")

REQUIRED_COLS = ["source_level", "source_ref", "tax_included", "valid_until"]
HIGH_LEVEL = 4          # >=4 禁入审定件（省级网近期价 / 全国参考指标）
# 「有价但未标注级别」的比例上限。超过即判 UNVERIFIED——
# 因为 NULL 不等于「低等级」，把 NULL 当安全就是「查不到报绿」。
MAX_UNLABELLED_PCT = 10.0
# source_level = 0 表示「不适用五级分级」：人工（综合工日）、机械台班、定额库基价。
# 这些不是「信息价/厂家报价/市场询价」，不能按五级判，也不能计入未标注分母——
# 但必须**单独计数并打印**，否则把它们静默剔除就又变成「缩小分母凑绿」。
NOT_APPLICABLE_LEVEL = 0
# level=0（不适用分级）必须有「定额库来源」作证，否则就成了万能垃圾桶：
# 谁都能把任意价格标成「不适用」让门禁变绿。这是对「缩小分母凑绿」的正面拦截。
DEFINITION_SOURCE = ("消耗量.csv", ".des", "定额")


def _ro(path):
    return sqlite3.connect("file:%s?mode=ro" % path.replace("\\", "/"), uri=True)


def check_pool(pool_path):
    """返回 {状态: implemented|missing|error, 列, 分布, 高等级行数, 高等级编码, 未标注统计}。"""
    res = {"状态": "error", "原因": None, "列": [], "分布": {}, "高等级行数": 0,
           "高等级编码": set(), "有价行": 0, "总行": 0,
           "有价已标注": 0, "有价未标注": 0, "有价未标注_pct": None}
    if not os.path.isfile(pool_path):
        res["原因"] = "库不存在：%s" % pool_path
        return res
    con = _ro(pool_path)
    try:
        try:
            cols = [c[1] for c in con.execute("pragma table_info(material_swap_pool)")]
        except sqlite3.Error as e:
            res["原因"] = "material_swap_pool 不存在：%r" % (e,)
            return res
        res["列"] = cols
        res["总行"] = con.execute("select count(*) from material_swap_pool").fetchone()[0]
        res["有价行"] = con.execute(
            "select count(*) from material_swap_pool where price is not null and price>0").fetchone()[0]
        miss = [c for c in REQUIRED_COLS if c not in cols]
        if miss:
            res["状态"] = "missing"
            res["原因"] = "缺列：%s（G9 未实施）" % "、".join(miss)
            return res
        res["状态"] = "implemented"
        for lv, n in con.execute(
                "select source_level, count(*) from material_swap_pool group by source_level order by source_level"):
            res["分布"][str(lv)] = n
        rows = con.execute(
            "select member_code from material_swap_pool "
            "where source_level is not null and source_level>=? and price>0", (HIGH_LEVEL,)).fetchall()
        res["高等級行数"] = len(rows)
        res["高等级编码"] = {str(r[0]) for r in rows if r[0]}
        # 「有价但级别未标注」——这部分不能算安全，必须单独计量
        res["有价已标注"] = con.execute(
            "select count(*) from material_swap_pool "
            "where price is not null and price>0 and source_level is not null").fetchone()[0]
        res["不适用_0级"] = con.execute(
            "select count(*) from material_swap_pool "
            "where price is not null and price>0 and source_level=?", (NOT_APPLICABLE_LEVEL,)).fetchone()[0]
        # 分母排除「不适用」（level=0：人工/机械/定额基价），但该桶必须单独打印
        denom = res["有价行"] - res["不适用_0级"]
        res["分母"] = denom
        # level=0 必须有定额库来源作证
        res["level0_有价无据"] = con.execute(
            "select count(*) from material_swap_pool where price>0 and source_level=? "
            "and not (coalesce(price_source,'') like '%消耗量.csv%' "
            "or coalesce(price_source,'') like '%.des%' "
            "or coalesce(price_source,'') like '%定额%' "
            # 人工／机械本身就是「不适用分级」，来源为价格库也合法（实测 16 行：市政园林价格库里的综合工日/机械人工）
            "or coalesce(member_name,'') like '%工日%' or coalesce(member_name,'') like '%人工%' "
            "or coalesce(member_name,'') like '%台班%' or coalesce(member_name,'') like '%机械%')",
            (NOT_APPLICABLE_LEVEL,)).fetchone()[0]
        res["有价未标注"] = con.execute(
            "select count(*) from material_swap_pool "
            "where price is not null and price>0 and source_level is null").fetchone()[0]
        if denom:
            res["有价未标注_pct"] = round(res["有价未标注"] * 100.0 / denom, 1)
        return res
    finally:
        con.close()


def project_material_codes(projects_dir):
    """从每个审定件 project.db 的最新 resource_version 取材料编码。"""
    out = {}
    if not os.path.isdir(projects_dir):
        return out
    for name in sorted(os.listdir(projects_dir)):
        db = os.path.join(projects_dir, name, "project.db")
        if not os.path.isfile(db):
            continue
        try:
            con = _ro(db)
            try:
                tabs = [r[0] for r in con.execute(
                    "select name from sqlite_master where type='table'")]
                if "resource_version" not in tabs:
                    continue
                ver = con.execute("select max(ver) from resource_version").fetchone()[0]
                codes = {str(r[0]) for r in con.execute(
                    "select distinct code from resource_version where ver=?", (ver,)) if r[0]}
                if codes:
                    out[name] = codes
            finally:
                con.close()
        except sqlite3.Error:
            continue
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description="材料价五级元数据门禁 G9")
    ap.add_argument("--pool", default=DEFAULT_POOL)
    ap.add_argument("--projects", default=DEFAULT_PROJECTS)
    a = ap.parse_args(argv)

    print("== G9 材料价五级元数据 ==")
    pool = check_pool(a.pool)
    print("  库：%s" % a.pool)
    print("  表：material_swap_pool 总 %d 行，有价 %d 行" % (pool["总行"], pool["有价行"]))
    print("  列：%s" % (", ".join(pool["列"]) or "-"))

    if pool["状态"] == "error":
        print("  !! %s" % pool["原因"])
        print("G9_RESULT=ERROR")
        return 2
    if pool["状态"] == "missing":
        print("  !! %s" % pool["原因"])
        print("  → 这是「未实施」，不是「通过」。四列到位后本门禁才会给出判定。")
        print("  应加列：source_level INTEGER / source_ref TEXT / tax_included INTEGER / valid_until TEXT")
        print("G9_RESULT=NOT_IMPLEMENTED")
        return 2

    print("  source_level 分布：%s" % (pool["分布"] or "（空）"))
    proj = project_material_codes(a.projects)
    print("  审定件：%d 个工程有 resource_version" % len(proj))
    if not proj:
        print("  !! 无法取到审定件材料编码，高等级禁入无法判定")
        print("G9_RESULT=UNVERIFIED")
        return 2

    bad = []
    matched = 0
    for name, codes in proj.items():
        hit = codes & pool["高等级编码"]
        matched += len(codes)
        if hit:
            bad.append((name, sorted(hit)[:5], len(hit)))
    print("  审定件材料编码合计 %d 个；与 source_level>=%d 交集命中 %d 个工程"
          % (matched, HIGH_LEVEL, len(bad)))
    print("  有价 %d 行：不适用分级(level=0，人工/机械/定额基价) %d 行；分母 %d 行"
          % (pool["有价行"], pool.get("不适用_0级", 0), pool.get("分母", pool["有价行"])))
    denom = pool.get("分母", pool["有价行"])
    print("  分母中：已标注 %d，**未标注 %d（%.1f%%）**"
          % (denom - pool["有价未标注"], pool["有价未标注"], pool["有价未标注_pct"] or 0.0))
    if bad:
        for name, sample, n in bad:
            print("  !! %s：%d 个高等级材料进了审定件，示例 %s" % (name, n, "、".join(sample)))
        print("G9_RESULT=FAIL")
        return 1

    bad0 = pool.get("level0_有价无据", 0)
    if bad0:
        print("  !! level=0（不适用分级）中有 %d 行有价但 price_source 不是定额库来源" % bad0)
        print("     level=0 必须有「消耗量.csv / .des / 定额」作证，否则会成为万能垃圾桶")
        print("G9_RESULT=FAIL")
        return 1

    pct = pool["有价未标注_pct"] or 0.0
    if pct > MAX_UNLABELLED_PCT:
        print("  !! 有价未标注一级来源占 %.1f%% > 上限 %.1f%%" % (pct, MAX_UNLABELLED_PCT))
        print("  → NULL 不等于「低等级」。当前 PASS 只能证明「**已标注行**里没有高等级价格进审定件，")
        print("     不能证明这 %d 行有价未标注材料是安全的。故判 UNVERIFIED。" % pool["有价未标注"])
        print("G9_RESULT=UNVERIFIED")
        return 2
    print("  高等级价格未进入任何审定件；有价未标注比例 %.1f%% 在上限 %.1f%% 内"
          % (pct, MAX_UNLABELLED_PCT))
    print("G9_RESULT=PASS")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
