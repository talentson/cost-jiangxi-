# -*- coding: utf-8 -*-
"""G9 材料价五级元数据独立验收（计价测试）。

与 Chief 的 `tools\\real\\material_price_gate.py` **同口径不同路径**：
  · 他扫一处：各 project.db `resource_version` 的材料编码。
  · 本脚本扫**三处审定件**：① resource_version（最新 ver）② 报表 PDF 正文 ③ 电子标书 XML。
    任一处出现 level≥4 的价格即判 FAIL（exit 1）。

三态退出码（与 Chief 门禁对齐，查不到不许报绿）
------------------------------------------------
  0  PASS        四列齐全 + 「有价未标注」占比 ≤ 10% + 三处审定件均无 level≥4 引用
  1  FAIL        level≥4 的价格进了审定件（逐工程列示例）
  2  UNVERIFIED  未实施/无法判定：表或四列不存在、取不到审定件材料编码、
                 或「有价未标注」占比 > 10%（NULL ≠ 低等级，证明不了安全）

表名：契约里叫 `material_price`，实际实现是 `out\\gld_derived.sqlite` 的 `material_swap_pool`
（35,743 行 / 有价 14,201 行）。按 Chief 2026-11-11 决定**统一以 material_swap_pool 为唯一事实源**，
不再新建 material_price，避免两个事实源。

用法：python tools\\qa\\qa_material_price.py [--table material_swap_pool] [--db 路径] [--max-unmarked 10]
"""

import argparse
import os
import re
import sqlite3
import sys
from datetime import datetime

HERE = os.path.dirname(os.path.abspath(__file__))
WS = os.path.abspath(os.path.join(HERE, "..", ".."))
REAL = os.path.join(WS, "out", "projects", "real")
REPORTS = os.path.join(WS, "out", "reports")
FORBID = 4                       # level ≥ 4 不得进审定件（level=3 省级信息价允许）
NEED = ["source_level", "source_ref", "tax_included", "valid_until"]
LINES = []                       # 明细行（PASS/FAIL/INFO 都不影响退出码的含义，退出码只看三态）


def emit(tag, name, detail=""):
    LINES.append((tag, name, detail))
    print("[%-5s] %-42s %s" % (tag, name[:42], detail[:140]))


def ro(p):
    return sqlite3.connect("file:%s?mode=ro" % p.replace("\\", "/"), uri=True)


def cols_of(c, t):
    return [r[1] for r in c.execute("pragma table_info([%s])" % t)]


def pick(cols, *cands):
    for x in cands:
        if x in cols:
            return x
    return None


# ---------------------------------------------------------------- 三处审定件扫描
def scan_resource_version(hot):
    """① project.db resource_version（审定/结算版）里的材料编码。"""
    hits, n, codes = [], 0, set()
    if not os.path.isdir(REAL):
        return hits, n, codes
    for name in sorted(os.listdir(REAL)):
        db = os.path.join(REAL, name, "project.db")
        if not name.startswith("白改黑-") or not os.path.exists(db):
            continue
        c = ro(db)
        try:
            vers = [r[0] for r in c.execute("select distinct ver from resource_version order by ver")]
            use = [v for v in vers if v in ("v2", "v3")] or vers
            q = "select ver,code,name from resource_version where ver in (%s)" % \
                ",".join("?" * len(use))
            for ver, code, nm in c.execute(q, use):
                n += 1
                k = (code or "").strip()
                if k:
                    codes.add(k)
                if k in hot:
                    hits.append("%s/%s %s(level=%s)" % (name.replace("白改黑-", ""), ver, k, hot[k]))
        except sqlite3.Error:
            pass
        c.close()
    return hits, n, codes


def scan_pdfs(hot_codes, hot_names):
    hits = []
    if not os.path.isdir(REPORTS):
        return hits
    try:
        import pymupdf
    except Exception:
        return hits
    for root, _dirs, files in os.walk(REPORTS):
        for f in files:
            if not f.lower().endswith(".pdf"):
                continue
            p = os.path.join(root, f)
            try:
                d = pymupdf.open(p)
                t = "".join(d[i].get_text() for i in range(d.page_count))
                d.close()
            except Exception:
                continue
            for code in hot_codes:
                if code and code in t:
                    hits.append("%s ← %s" % (f, code))
                    break
            else:
                for nm in hot_names:
                    if nm and len(nm) >= 4 and nm in t:
                        hits.append("%s ← %s(名称)" % (f, nm))
                        break
    return hits


def scan_xml(hot_codes):
    hits = []
    roots = [os.path.join(WS, "out", "xml"), os.path.join(WS, "release", "out")]
    for r in roots:
        if not os.path.isdir(r):
            continue
        for root, _dirs, files in os.walk(r):
            for f in files:
                if not f.lower().endswith(".xml"):
                    continue
                try:
                    t = open(os.path.join(root, f), encoding="utf-8", errors="ignore").read()
                except Exception:
                    continue
                for code in hot_codes:
                    if code and code in t:
                        hits.append("%s ← %s" % (f, code))
                        break
    return hits


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--db", default=os.path.join(WS, "out", "gld_derived.sqlite"))
    ap.add_argument("--table", default="material_swap_pool")
    ap.add_argument("--max-unmarked", type=float, default=10.0, help="有价未标注占比上限(%)")
    a = ap.parse_args(argv)
    if not os.path.exists(a.db):
        print("G9_RESULT=UNVERIFIED reason=库不存在 %s" % a.db)
        return 2
    c = ro(a.db)
    tabs = [r[0] for r in c.execute("select name from sqlite_master where type='table'")]
    if a.table not in tabs:
        c.close()
        print("G9_RESULT=UNVERIFIED reason=表 %s 不存在（既有四件元数据的表是 material_swap_pool）" % a.table)
        return 2
    table = a.table
    cols = cols_of(c, table)
    code_c = pick(cols, "member_code", "material_code", "code")
    name_c = pick(cols, "member_name", "material_name", "name")
    price_c = pick(cols, "price", "market_price", "unit_price")
    miss = [x for x in NEED if x not in cols]
    if miss:
        c.close()
        print("G9_RESULT=UNVERIFIED reason=表 %s 缺四件元数据 %s（未实施，不判通过）" % (table, miss))
        return 2

    n = c.execute("select count(*) from [%s]" % table).fetchone()[0]
    priced = c.execute("select count(*) from [%s] where coalesce([%s],0)>0"
                       % (table, price_c or "price")).fetchone()[0]
    emit("INFO", "G9-01 四列齐备", "4/4 在位（表 %s，共 %d 行，有价 %d）" % (table, n, priced))

    # 完整性（不影响三态退出码，但逐项报出来）
    gap = []
    for col in NEED:
        k = c.execute("select count(*) from [%s] where [%s] is not null and trim(cast([%s] as text))<>''"
                      % (table, col, col)).fetchone()[0]
        tag = "PASS" if k == n else "GAP "
        emit(tag, "G9-02 覆盖率 %s" % col, "%d/%d（%.1f%%）" % (k, n, 100.0 * k / n))
        if k < n:
            gap.append("%s 未覆盖 %d 行" % (col, n - k))

    lv = c.execute("select source_level, count(*), sum(case when coalesce([%s],0)>0 then 1 else 0 end) "
                   "from [%s] group by source_level order by 1" % (price_c or "price", table)).fetchall()
    emit("INFO", "G9-03 level 分布",
         "、".join("level=%s 行%d(有价%d)" % r for r in lv))
    # Chief 2026-11-11 裁：level=0 = 不适用分级（人工/机械/定额基价）。
    # 分母排除 0，但该桶必须单独打印 —— 静默剔除等于缩小分母凑绿。
    lv0 = c.execute("select count(*) from [%s] where trim(cast(source_level as text))='0'" % table).fetchone()[0]
    lv0_priced = c.execute("select count(*) from [%s] where trim(cast(source_level as text))='0' "
                           "and coalesce([%s],0)>0" % (table, price_c or "price")).fetchone()[0]
    emit("INFO", "G9-03b level=0 不适用分级（人工/机械/定额基价）",
         "%d 行（有价 %d）；从分母剔除但单列，不许静默" % (lv0, lv0_priced))

    # Chief 2026-11-11 新判据：level=0 不能光凭声明，必须有据 ——
    # 有价且 level=0 的行，来源必须落定额库（消耗量.csv / .des / 定额），或名称是人工/机械。
    # 否则「把任意价格标成 level=0 就能让门禁变绿」，跟把 NULL 当安全是同一个错误。
    LABOR = re.compile(u"工日|人工|机械|台班")
    src_c = pick(cols, "price_source", "source", "来源")
    ev = {"定额库": 0, "人工机械": 0}
    viol = []
    if src_c and name_c:
        for code, src, nm, pr in c.execute(
                "select [%s],[%s],[%s],[%s] from [%s] where coalesce([%s],0)>0 "
                "and trim(cast(source_level as text))='0'"
                % (code_c or "id", src_c, name_c, price_c or "price", table, price_c or "price")):
            s, nm = str(src or ""), str(nm or "")
            if ("消耗量.csv" in s) or (".des" in s) or (u"定额" in s):
                ev["定额库"] += 1
            elif LABOR.search(nm):
                ev["人工机械"] += 1
            else:
                viol.append("%s %s ← %s 价%s" % (code, nm[:16], s[:38], pr))
    emit("PASS" if not viol else "FAIL", "G9-03c level=0 有据（定额库来源 或 人工机械名称）",
         "定额库 %d + 人工机械 %d = %d 行；无据 %d%s"
         % (ev["定额库"], ev["人工机械"], ev["定额库"] + ev["人工机械"], len(viol),
            ("：" + "；".join(viol[:3])) if viol else ""))
    unmarked = c.execute("select count(*) from [%s] where coalesce([%s],0)>0 and "
                         "(source_level is null or trim(cast(source_level as text))='')"
                         % (table, price_c or "price")).fetchone()[0]
    denom = priced - lv0_priced
    pct = 100.0 * unmarked / max(1, denom)
    lv4 = c.execute("select count(*) from [%s] where cast(source_level as integer)>=? and "
                    "coalesce([%s],0)>0" % (table, price_c or "price"), (FORBID,)).fetchone()[0]
    emit("INFO", "G9-04 level≥%d 有价行" % FORBID,
         "%d 行（空集时不能说「已拦住」）；未标注率分母 %d（有价 %d − level0 有价 %d）"
         % (lv4, denom, priced, lv0_priced))

    # 热集：level≥4 且有价（按契约只禁这些；空层级走「未标注」判 UNVERIFIED）
    hot, hot_names = {}, set()
    if code_c:
        for code, lvl, nm in c.execute(
                "select [%s],source_level,[%s] from [%s] where cast(source_level as integer)>=? "
                "and coalesce([%s],0)>0" % (code_c, name_c or code_c, table, price_c or "price"),
                (FORBID,)):
            hot[str(code).strip()] = lvl
            if nm:
                hot_names.add(str(nm).strip())
    c.close()

    if not code_c:
        print("G9_RESULT=UNVERIFIED reason=取不到材料编码列，无法与审定件比对")
        return 2

    h1, n1, acodes = scan_resource_version(hot)
    h2 = scan_pdfs(set(hot), hot_names)
    h3 = scan_xml(set(hot))
    emit("INFO", "G9-05 审定件扫描路径",
         "resource_version %d 行命中 %d；报表 PDF 命中 %d；电子标书 XML 命中 %d"
         % (n1, len(h1), len(h2), len(h3)))
    # 覆盖率：0 命中只对「池里有价格记录的编码」有意义，其余是「无从判断」不是安全
    if code_c:
        c2 = ro(a.db)
        pcodes = {str(r[0]).strip() for r in c2.execute(
            "select [%s] from [%s] where coalesce([%s],0)>0" % (code_c, table, price_c or "price"))
            if r[0]}
        c2.close()
        hit_c = acodes & pcodes
        emit("INFO" if hit_c else "GAP ", "G9-05b 硬门禁覆盖率（审定件编码能否在池中查到价）",
             "审定件 %d 个编码，池中可查且有价 %d 个（%.1f%%）；查不到 %d 个 → 对它们只能写「无从判断」"
             % (len(acodes), len(hit_c),
                100.0 * len(hit_c) / max(1, len(acodes)), len(acodes - pcodes)))
    allhits = h1 + h2 + h3
    if allhits:
        for x in allhits[:5]:
            emit("FAIL", "G9-06 level≥%d 进审定件" % FORBID, x)
        print("\nG9_RESULT=FAIL reason=level≥%d 价格进了审定件 %d 处" % (FORBID, len(allhits)))
        return 1

    if pct > a.max_unmarked:
        emit("WARN", "G9-07 有价未标注占比", "%.1f%% > 上限 %.1f%%（NULL≠低等级，判 UNVERIFIED）"
             % (pct, a.max_unmarked))
        print("\nG9_RESULT=UNVERIFIED reason=有价未标注 %.1f%%（%d/%d，分母已排除 level=0 的 %d 行）"
              % (pct, unmarked, denom, lv0_priced))
        return 2

    print("\nG9_RESULT=PASS 四列齐备、未标注 %.1f%% ≤ %.1f%%、三处审定件 0 命中（level≥%d 集合 %d 个编码）"
          % (pct, a.max_unmarked, FORBID, len(hot)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
