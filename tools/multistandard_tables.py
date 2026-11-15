# -*- coding: utf-8 -*-
"""在 extract_gld.py 末尾补「多套标准」支撑：清单计算规则表 + 版本登记表。
由 apply_multistandard.py 调用前先确保 gsp_*清单_工程量计算规则_0.csv 存在。
"""
import os, csv, sqlite3

OD = r"D:\dsh\计价软件\out"
DB = os.path.join(OD, "gld.sqlite")
# 派生表库（2026-11-08 Chief 定规：gld.sqlite 只放本脚本与 extract_gld.py 能重建的 7 张原料表）
DERIVED = os.path.join(OD, "gld_derived.sqlite")

RULES = [
    # (域名, 标准键, 说明, 文件)
    ("清单计算规则", "GB50500-2013", "工程量清单项目计量规范(2013)-江西", "gsp_13清单_工程量计算规则_0.csv"),
    # 下面这份文件名带「清单」是历史误标：Code 全为定额编号、DBID=2595/2596，实为 2017 定额计算规则
    ("定额计算规则", "江西2017序列", "房建装饰2595+通用安装2596", "gsp_24清单_工程量计算规则_0.csv"),
]


def load(con):
    c = con.cursor()
    c.execute("""CREATE TABLE IF NOT EXISTS bq_rule(
        standard TEXT, lib TEXT, seq INTEGER, item_id TEXT, dbid TEXT, trade TEXT,
        code TEXT, name TEXT, unit TEXT, element_type_id TEXT, element_type TEXT,
        element_property TEXT, qty_name TEXT, qty_expr TEXT, qty_code TEXT, remark TEXT,
        src_file TEXT)""")
    c.execute("""CREATE TABLE IF NOT EXISTS standard_registry(
        domain TEXT, standard_key TEXT, official_name TEXT, lib_dir TEXT,
        record_count INTEGER, src_file TEXT, note TEXT)""")
    c.execute("DELETE FROM bq_rule")
    c.execute("DELETE FROM standard_registry")
    n_all = 0
    for domain, std, lib, fn in RULES:
        p = os.path.join(OD, fn)
        if not os.path.exists(p):
            print("  缺文件，跳过:", fn)
            continue
        rows = list(csv.DictReader(open(p, encoding="utf-8-sig", newline="")))
        for i, r in enumerate(rows):
            c.execute("INSERT INTO bq_rule VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                      (std, lib, i, r.get("GTJBQItemRulesDataID", ""), r.get("DBID", ""),
                       r.get("Trade", ""), r.get("Code", ""), r.get("Description", ""),
                       r.get("Unit", ""), r.get("ElementTypeID", ""), r.get("ElementType", ""),
                       r.get("ElementProperty", ""), r.get("ElementQtyName", ""),
                       r.get("ElementQtyExpr", ""), r.get("ElementQtyCode", ""),
                       r.get("Remark", ""), fn))
        c.execute("INSERT INTO standard_registry VALUES(?,?,?,?,?,?,?)",
                  (domain, std, lib, "", len(rows), fn, "XML 型 GSP 解出；身份见 01 §23.7"))
        n_all += len(rows)
        print("  载入 %-14s %6d 行  <- %s" % (std, len(rows), fn))

    # 2024 清单规则：缺口（不是漏采，是源为加密容器）
    c.execute("INSERT INTO standard_registry VALUES(?,?,?,?,?,?,?)",
              ("清单计算规则", "GB/T50500-2024", "工程量清单项目计量标准(2024-江西)", "", 0, "(缺)",
               "缺口：2024 清单库 清单数据.dat 为加密容器；其 GTJBQRulesData 实为定额规则"))

    # OCR 候选（国标 GB/T 50854-2024）单独成表，不进 bq_rule：单位仅 4/470 可用，混入会污染 unit
    ocr_path = os.path.join(OD, "std2024", "GBT50854_清单项目.csv")
    n_ocr = 0
    n_rule = 0
    n_unit = 0
    if os.path.exists(ocr_path):
        # 候选表写派生库，不进 gld.sqlite（gld 只留 7 张原料表）
        dc = sqlite3.connect(DERIVED)
        dc.execute("""CREATE TABLE IF NOT EXISTS bq_rule_ocr_candidate(
            standard TEXT, code TEXT, name_authoritative TEXT, name_ocr TEXT,
            name_verdict TEXT, unit_2013_base TEXT, unit_ocr TEXT, unit_status TEXT,
            rule_text TEXT, feature_text TEXT, work_text TEXT, appendix TEXT,
            table_no TEXT, src_page TEXT, suspect TEXT, ocr_confidence TEXT,
            source TEXT, standard_version TEXT)""")
        dc.execute("DELETE FROM bq_rule_ocr_candidate")
        for r in csv.DictReader(open(ocr_path, encoding="utf-8-sig", newline="")):
            dc.execute("INSERT INTO bq_rule_ocr_candidate VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                       ("GB/T50500-2024", r.get("项目编码9位", ""), r.get("项目名称_广联达(权威)", ""),
                        r.get("项目名称_OCR原文", ""), r.get("名称判定", ""), r.get("计量单位_2013基线", ""),
                        r.get("计量单位_OCR(页内配对)", ""), r.get("单位配对状态", ""),
                        r.get("工程量计算规则_原文段", ""), r.get("项目特征_原文段", ""),
                        r.get("工作内容_原文段", ""), r.get("附录", ""), r.get("表号", ""),
                        r.get("出处页", ""), r.get("疑似错位", ""), r.get("ocr_confidence", ""),
                        "OCR-国标GB/T50854", r.get("standard_version", "")))
            n_ocr += 1
            if (r.get("工程量计算规则_原文段") or "").strip():
                n_rule += 1
            if (r.get("计量单位_OCR(页内配对)") or "").strip():
                n_unit += 1
        dc.execute("CREATE INDEX IF NOT EXISTS ix_ocr_code ON bq_rule_ocr_candidate(code)")
        dc.commit()
        dc.close()
        c.execute("INSERT INTO standard_registry VALUES(?,?,?,?,?,?,?)",
                  ("清单计算规则-OCR候选", "GB/T50500-2024(OCR)", "GB/T 50854-2024 房建装饰（OCR）",
                   "", n_ocr, "std2024\\GBT50854_清单项目.csv",
                   "候选集：规则原文段 %d/%d、单位仅 %d/%d；晋级前须回图复核" % (
                       n_rule, n_ocr, n_unit, n_ocr)))
    # 版本登记：定额序列 / 清单库（先 fetchall，避免边迭代边写同一连接导致提前结束）
    for series, cnt in c.execute("SELECT COALESCE(series,''), COUNT(*) FROM norm_item GROUP BY series").fetchall():
        c.execute("INSERT INTO standard_registry VALUES(?,?,?,?,?,?,?)",
                  ("定额序列", series or "(未知)", series or "(未知)", "", cnt, "norm_item", "按 series 聚合"))
    for lib, cnt in c.execute("SELECT lib, COUNT(*) FROM clause GROUP BY lib").fetchall():
        c.execute("INSERT INTO standard_registry VALUES(?,?,?,?,?,?,?)",
                  ("清单库索引", lib, lib, "", cnt, "clause", "按 lib 聚合"))

    # 费用文件家底（费率文件_*.GSP；明文 XML 数来自实测，见 tools\check_fee_gap.py）
    FEE = [("江西2001序列定额", 0, 0), ("江西2004序列定额", 4, 4),
           ("江西2017序列定额", 8, 2), ("江西人防2013序列定额", 2, 2)]
    for series, n, plain in FEE:
        c.execute("INSERT INTO standard_registry VALUES(?,?,?,?,?,?,?)",
                  ("费用文件", series, series, "", n, "费率文件_*.GSP",
                   "序列级费率文件 %d 个，其中明文 XML %d 个%s" % (
                       n, plain, "（2001 无序列级文件：客观缺口）" if n == 0 else "")))

    # 借价口径不再进标准域（Chief 2026-11-07：标准域/策略域不得混装；借价全停）
    # 将来若要登记，落独立表 borrow_registry（vendor/序列/分册/口径规则/命中数/处置/依据/复现命令）

    c.executescript("""
CREATE INDEX IF NOT EXISTS ix_rule_std_code  ON bq_rule(standard, code);
CREATE INDEX IF NOT EXISTS ix_rule_code      ON bq_rule(code);
CREATE INDEX IF NOT EXISTS ix_rule_trade     ON bq_rule(standard, trade);
CREATE INDEX IF NOT EXISTS ix_reg_domain     ON standard_registry(domain, standard_key);
""")
    con.commit()
    return n_all


if __name__ == "__main__":
    con = sqlite3.connect(DB)
    n = load(con)
    print("bq_rule 合计 =", n)
    print("bq_rule 分组:", con.execute("SELECT standard, COUNT(*) FROM bq_rule GROUP BY standard").fetchall())
    con.close()
