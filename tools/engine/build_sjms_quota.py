# -*- coding: utf-8 -*-
"""建 out/sjms_quota.sqlite 的「gld 没有的那三层」，**不重复建 quota / consumption 的影表**。

重要历史（2026-11-16）：本语料此前已入该库（quota 24,148 / consumption 324,243 等 14 表）。
最初误按「新建」建了 sjms_norm / sjms_consumption 两张与 quota / consumption 键集完全相同、
行数完全相同的表（双源），已改为视图。**本脚本不再建这两张物理表。**

本脚本只负责：
  fee2017_tables   2017 费用定额 8 张费率表 + 72 段说明   （旧库确有缺）
  sjms_fee_check   每条定额 基价 vs 消耗量合计            （旧库确有缺）
  quota_meta       口径/来源/校验/边界
  v_sjms_norm / v_sjms_consumption  视图（唯一事实源 quota / consumption，附 series/provenance 常量）

用法：
  python build_sjms_quota.py --merge     # 在既有库上增量（默认，需库已存在）
  python build_sjms_quota.py --fresh     # 仅当库不存在时新建（不覆盖既有库）
"""
import csv, io, json, os, shutil, sqlite3, sys, time
sys.stdout.reconfigure(encoding="utf-8")

WS = r"D:\dsh\计价软件"
SRC = r"C:\Users\admin\Documents\deepseek-harness\default-workspace\sjms-re\out"
GLD = os.path.join(WS, "out", "gld.sqlite")
OUT = os.path.join(WS, "out", "sjms_quota.sqlite")
ASSESS = r"out\reports\sjms语料_可用性评估_20261116.md"
SERIES = "江西2004/2006·神机妙算序列"
PROV = "corpus=sjms-re/out(1,860 文件/218.9MB, 只读); assess=" + ASSESS
MINE = ("fee2017_tables", "sjms_fee_check", "quota_meta")
VIEWS = ("v_sjms_norm", "v_sjms_consumption")

FRESH = "--fresh" in sys.argv
for i, a in enumerate(sys.argv):
    if a == "--db" and i + 1 < len(sys.argv):
        OUT = sys.argv[i + 1]


def main():
    t0 = time.time()
    if FRESH:
        if os.path.exists(OUT):
            print("库已存在，--fresh 不覆盖：", OUT); sys.exit(2)
        con = sqlite3.connect(OUT)
    else:
        if not os.path.exists(OUT):
            print("库不存在，请用 --fresh 新建：", OUT); sys.exit(2)
        bak = OUT + ".bak_build_" + time.strftime("%Y%m%d_%H%M%S")
        shutil.copy2(OUT, bak)
        print("已备份 ->", os.path.basename(bak))
        con = sqlite3.connect(OUT)

    cur = con.cursor()
    cur.execute("PRAGMA journal_mode=MEMORY")
    cur.execute("PRAGMA synchronous=OFF")

    # 防呆：既有库必须已有 quota / consumption
    tables = {r[0] for r in cur.execute("select name from sqlite_master where type='table'")}
    for need in ("quota", "consumption"):
        if need not in tables:
            print("缺事实源表 %s；本脚本不代建，请先跑语料入库流程" % need); sys.exit(2)
    # 清理可能残留的影表（不允许存在）
    for bad in ("sjms_norm", "sjms_consumption"):
        if bad in tables:
            cur.execute('drop table "%s"' % bad)
            print("清理重复影表 ->", bad)

    for t in MINE:
        cur.execute('drop table if exists "%s"' % t)
    for v in VIEWS:
        cur.execute('drop view if exists "%s"' % v)

    # ---------- fee2017_tables ----------
    cur.execute("""create table fee2017_tables(
        id integer primary key autoincrement,
        row_type text not null, tbl_no text, 章节 text, 标题 text,
        表头 text, 数据 text, 文本 text,
        series text not null, provenance text not null)""")
    fee = json.load(io.open(os.path.join(SRC, "fee2017.json"), encoding="utf-8"))
    n_t = n_x = 0
    for i, t in enumerate(fee.get("tables") or [], 1):
        cur.execute("insert into fee2017_tables(row_type,tbl_no,章节,标题,表头,数据,文本,series,provenance)"
                    " values(?,?,?,?,?,?,?,?,?)",
                    ("表", "T%02d" % i, t.get("章节"), t.get("标题"),
                     json.dumps(t.get("表头") or [], ensure_ascii=False),
                     json.dumps(t.get("数据") or [], ensure_ascii=False), None, SERIES, PROV))
        n_t += 1
    for x in fee.get("texts") or []:
        cur.execute("insert into fee2017_tables(row_type,tbl_no,章节,标题,表头,数据,文本,series,provenance)"
                    " values(?,?,?,?,?,?,?,?,?)",
                    ("说明", None, x.get("章节"), None, None, None, x.get("文本"), SERIES, PROV))
        n_x += 1

    # ---------- sjms_fee_check（源自 quota）----------
    cur.execute("""create table sjms_fee_check(
        "库" text, "编号" text, "名称" text, "单位" text,
        基价 real, 消耗量合计 real, 差额 real, 校验 text,
        七项全零 text, 说明 text, series text, provenance text)""")
    cur.execute("""insert into sjms_fee_check
        select "库","编号","名称","单位",基价,消耗量合计,与基价差额,"消耗量校验",
               case when ifnull(基价,0)=0 and ifnull(人工费,0)=0 and ifnull(材料费,0)=0
                         and ifnull(机械费,0)=0 and ifnull(其他,0)=0 and ifnull(主材,0)=0
                         and ifnull(设备,0)=0 then '是' else '' end,
               null, '%s', '%s'
        from quota""" % (SERIES, PROV))
    cur.execute('create index ix_feecheck_book on sjms_fee_check("库")')

    # ---------- 视图 ----------
    cur.execute("""create view v_sjms_norm as
        select "库","文件","记录号","编号","编号2","名称","单位","单位系数","基价","人工费",
               "材料费","机械费","其他","主材","设备","工作内容","消耗量合计","与基价差额","消耗量校验",
               '%s' as series, '%s' as provenance from quota""" % (SERIES, PROV))
    cur.execute("""create view v_sjms_consumption as
        select "库","文件","定额编号","材料编码","名称","单位","单价","数量","合价",
               '%s' as series, '%s' as provenance from consumption""" % (SERIES, PROV))

    # ---------- 校验 ----------
    def one(s, a=()):
        return cur.execute(s, a).fetchone()[0]

    n_pq = one("select count(*) from v_sjms_norm")
    n_pc = one("select count(*) from v_sjms_consumption")
    ident_bad = one("""select count(*) from v_sjms_norm where 基价 is not null
        and abs(基价-(ifnull(人工费,0)+ifnull(材料费,0)+ifnull(机械费,0)+ifnull(其他,0)
                  +ifnull(主材,0)+ifnull(设备,0)))>0.011""")
    pq_bad = one("""select count(*) from v_sjms_consumption where 单价 is not null and 数量 is not null
        and 合价 is not null and abs(单价*数量-合价)>0.011""")
    pq_zero = one("select count(*) from v_sjms_consumption where ifnull(合价,0)=0")
    n_zero_fee = one("select count(*) from sjms_fee_check where 七项全零='是'")

    # 对接率
    g = sqlite3.connect("file:%s?mode=ro" % GLD.replace("\\", "/"), uri=True)
    BOOKMAP = {"tj2005": "江西省建筑装饰装修工程消耗量定额及统一基价表(2004)",
               "zs2005": "江西省建筑装饰装修工程消耗量定额及统一基价表(2004)",
               "az2005": "江西省安装工程消耗量定额及单位估价表(2004)",
               "sz2006": "江西省市政工程预算定额及单位估价表(2006)"}
    match = {}
    for sb, gb in BOOKMAP.items():
        codes = [r[0] for r in cur.execute(
            'select distinct "编号" from v_sjms_norm where "库"=? and ifnull("编号",\'\')<>\'\'', (sb,))]
        if sb == "sz2006":
            codes = [x if x.upper().startswith("D") else "D" + x for x in codes]
        gs = {r[0] for r in g.execute("select distinct code from norm_item where book=?", (gb,))}
        h = sum(1 for x in codes if x in gs)
        match[sb] = [len(codes), h, round(100.0 * h / len(codes), 1) if codes else 0.0]
    yl = [r[0] for r in cur.execute('select distinct "编号" from v_sjms_norm where "库"=\'yl2006\' and ifnull("编号",\'\')<>\'\'')]
    gs = {r[0] for r in g.execute("select distinct code from norm_item where book='江西省仿古建筑及园林工程预算定额(2000)'")}
    match["yl2006"] = [len(yl), sum(1 for x in yl if (x if x.upper().startswith("E") else "E" + x) in gs), 0.0]
    g.close()

    meta = {
        "series": SERIES,
        "provenance": PROV,
        "built_at": time.strftime("%Y-%m-%d %H:%M:%S"),
        "corpus_root": SRC,
        "assess_doc": ASSESS,
        "gld_ro": GLD,
        "source_of_truth": "quota / consumption；sjms_norm / sjms_consumption 只以视图 v_sjms_norm / v_sjms_consumption 存在，禁止建物理表",
        "already_ingested": ("本语料此前已入该库（quota 24,148 / consumption 324,243 / material_price 67,452 / "
                             "quota_notes 7,815 / std13_bill 2,408 等）；2026-11-16 曾误建同名影表，已删除"),
        "diff_norm_vs_quota": ("差异 257 格 = 36 个库级行 × 七项费用（252 格）+ 单位系数 5 格；"
                               "折成定额记录为 12 条（phb.des 同一 6 条记录在 5 个库各出现一次 + szde08 5 + szde07 1）。"
                               "全部为「语料原文为空、quota 补 0.0」→ 以 quota 为准；这些 0 不是价格。"
                               "phb.des 全表 35 库级行 / 7 记录、基价全 0、名称密文乱码 → 整表不可用，"
                               "差异只涉其中 6 条记录（30 库级行）。"
                               "另 Cazde01.des 10 行名称为空串（基价/系数正常），非乱码，属名称槽未解出。"
                               "明细 out\\reports\\sjms_norm_vs_quota_差异_20261116.csv"),
        "tables": json.dumps({"v_sjms_norm": n_pq, "v_sjms_consumption": n_pc,
                              "fee2017_tables": n_t + n_x, "sjms_fee_check": n_pq}, ensure_ascii=False),
        "fee2017": json.dumps({"费率表": n_t, "说明段": n_x}, ensure_ascii=False),
        "match_rate": json.dumps(match, ensure_ascii=False),
        "identity_base_price": json.dumps({"bad": ident_bad, "total": n_pq}, ensure_ascii=False),
        "identity_price_qty": json.dumps({"bad": pq_bad, "zero": pq_zero, "total": n_pc}, ensure_ascii=False),
        "fee_check_zero_rows": json.dumps({"七项全零": n_zero_fee, "total": n_pq}, ensure_ascii=False),
        "pk_note": "对接键 (库,编号) 建索引；物理行定位用 (库,文件,记录号)（sz2006 仅 105 唯一编号）",
        "excluded": "yl2006 不并入组价；sz2006 只用定额头七项费用；清单计算规则.其他说明整列弃用；2017 OCR 只作检索",
    }
    cur.execute("create table quota_meta(key text primary key, value text)")
    cur.executemany("insert into quota_meta(key,value) values(?,?)", list(meta.items()))
    con.commit()

    print("\n== 对象 ==")
    for t in MINE:
        print("  表  %-18s %d" % (t, one("select count(*) from %s" % t)))
    for v in VIEWS:
        print("  视图 %-17s %d" % (v, one("select count(*) from %s" % v)))
    print("\n== 恒等式 ==")
    print("  基价=六项：不符 %d / %d ｜ 单价×数量=合价：不符 %d（零值 %d / 共 %d）"
          % (ident_bad, n_pq, pq_bad, pq_zero, n_pc))
    print("  基价与六项全为 0 的定额（配合比等补零行）：%d" % n_zero_fee)
    print("\n== 对接率 ==")
    for k in ("tj2005", "zs2005", "az2005", "sz2006", "yl2006"):
        n, h, p = match[k]
        print("  %-8s %5d 命中 %5d → %.1f%%" % (k, n, h, p))
    print("\n耗时 %.1fs -> %s" % (time.time() - t0, OUT))
    con.close()


if __name__ == "__main__":
    main()
