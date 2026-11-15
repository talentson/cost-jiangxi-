# -*- coding: utf-8 -*-
"""按 Chief 2026-11-07 架构条款/裁定，建 schema_v2 新库并灌入口径骨架。

不碰现有数据：只读 out\\gld.sqlite / out\\jiangxi.sqlite / out\\取费程序_江西2017.csv，
新库写到 out\\engine\\jx_v2.sqlite（可反复重建）。

做四件事：
  1) 执行 schema_v2.sql（四轴 + caliber_profile + borrow_caliber）
  2) 从 gld.sqlite.standard_registry 灌 boq_standard / quota_book（含 source_vendor、Glodon数字 ID 留空待工程样本）
  3) 从 gld.sqlite.bq_rule 灌两套清单规则（20,879 行）到 boq_rule
  4) 预置 3 个口径包（Glodon 2013 / Glodon 2024 / sjms 08清单+04/06定额 待核实），
     borrow_caliber 全部写「未注册·不借」；v2 数只作跨套对照记录

复现：& 'D:\\工作\\audit\\.venv\\Scripts\\python.exe' tools\\engine\\51_migrate_schema_v2.py
"""
import csv
import io
import json
import os
import pathlib
import sqlite3
import sys

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8")
BASE = pathlib.Path(__file__).resolve().parent.parent.parent
OUT = BASE / "out" / "engine"
NEW_DB = OUT / "jx_v2.sqlite"
SCHEMA = pathlib.Path(__file__).resolve().parent / "schema_v2.sql"
GLD = BASE / "out" / "gld.sqlite"
JX = BASE / "out" / "jiangxi.sqlite"


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    if NEW_DB.exists():
        NEW_DB.unlink()
    con = sqlite3.connect(str(NEW_DB))
    con.executescript(SCHEMA.read_text(encoding="utf-8"))

    gld = sqlite3.connect(str(GLD))
    reg = list(gld.execute("select domain,standard_key,official_name,record_count,src_file from standard_registry"))

    # ── 轴1 清单标准（规则标准为主键；清单库索引折成 note）
    std_map = {}
    lib_by_key = {r[1]: r[3] for r in reg if r[0] == "清单库索引"}
    for domain, key, name, cnt, src in reg:
        if domain == "清单计算规则":
            libname = ""
            if key == "GB50500-2013":
                libname = "工程量清单项目计量规范(2013-江西)"
            elif key == "GB/T50500-2024":
                libname = "工程量清单项目计量标准(2024-江西)"
            note = "规则 %s 条（%s）；清单库：%s" % (cnt, src, libname or "见 standard_registry")
            cur = con.execute(
                "insert into boq_standard(code,name,source_vendor,status,note) values(?,?,?,?,?)",
                (key, name, "Glodon", "现行", note))
            std_map[key] = (cur.lastrowid, "Glodon")
        elif domain == "清单库索引" and "人民防空" in key:
            cur = con.execute(
                "insert into boq_standard(code,name,source_vendor,status,note) values(?,?,?,?,?)",
                ("人防2015-江西", key, "Glodon", "现行", "清单库 %s 条；规则来源见 bq_rule" % cnt))
            std_map["人防2015-江西"] = (cur.lastrowid, "Glodon")
    # sjms 08 清单：旁证 Cazde08.des / szde08.des / Atjde08.des，定版待核实（不写死）
    cur = con.execute(
        "insert into boq_standard(code,name,source_vendor,status,note) values(?,?,?,?,?)",
        ("SJMS-08(待核实)", "神机妙算 08 清单（据 Cazde08.des/szde08.des/Atjde08.des 旁证，定版待核实）",
         "sjms", "待核实", "用户 2026-11-07 指出 sjms 是 08 清单+04/06 定额，与Glodon不是一套；编码只覆盖01-05类，需库信息文件+规则原文定版"))
    std_map["SJMS-08(待核实)"] = (cur.lastrowid, "sjms")

    # ── 轴2 定额库（Glodon 4 序列 + 分册明细；sjms 五库单列一组）
    book_rows = []
    for series, book, cnt in gld.execute(
            "select series,book,count(*) from norm_item group by series,book order by series,book"):
        cur = con.execute(
            "insert into quota_book(series,book,source_vendor,record_count,src_file,status) "
            "values(?,?,?,?,?,?)", (series, book, "Glodon", cnt, "gld.sqlite.norm_item", "现行"))
        book_rows.append((cur.lastrowid, series, book, "Glodon", cnt))


    for lib, cnt in jx_norm_counts():
        cur = con.execute(
            "insert into quota_book(series,book,source_vendor,record_count,src_file,status,note)"
            " values(?,?,?,?,?,?,?)",
            ("sjms-04/06定额(待核实)", lib, "sjms", cnt, "jiangxi.sqlite.norm_sjms", "待核实",
             "用户口径：sjms=08清单+04/06定额，独立一组；不与其他序列混装"))
        book_rows.append((cur.lastrowid, "sjms-04/06定额(待核实)", lib, "sjms", cnt))

    # ── 回填广联达数字 ID（数据侧从各册 校验.html 按 GBK 读出并验过；工程侧待复核）
    BOOK_IDS = {
        "江西省房屋建筑与装饰工程消耗量定额及统一基价表(2017)": "2595",
        "江西省通用安装工程消耗量定额及统一基价表(2017)": "2596",
        "江西省市政工程消耗量定额及统一基价表(2017)": "2597",
        "江西省园林绿化工程消耗量定额及统一基价表(2023)": "3369",
        "江西古建筑修缮工程消耗量定额(江西省单位估价表)(2023)": "3473",
        "江西省仿古建筑工程消耗量定额及统一基价表(2023)": "3470",
        "江西省园林绿化养护概算定额(2019)": "3049",
        "江西省城市照明设施养护维修费用指标(2019)": "3066",
        "江西省市政工程设施养护维修估算指标(试行)(2023年版)": "3494",
        "江西省人民防空工程预算定额(2013)": "2914",
        "城市轨道交通工程预算定额（江西省单位估价表）（试行）2012": "1953",
        "江西省园林工程消耗量定额及单位估价表(2006)": "927",
        "江西省市政工程预算定额及单位估价表(2006)": "987",
        "江西省建筑装饰装修工程消耗量定额及统一基价表(2004)": "919",
        "江西省市政设施养护维修定额(2002)": "1826",
    }
    BAD_IDS = {
        "中国建筑防水堵漏修缮定额(2020)": "ID 读出 111 与另一册同值，解析错位·不可用",
        "文物建筑保护工程预算定额(南方地区)(2017)": "ID 读出 111 与另一册同值，解析错位·不可用",
    }
    for book, nid in BOOK_IDS.items():
        con.execute("update quota_book set NormDBSerialID=? where book=?", (nid, book))
    for book, why in BAD_IDS.items():
        con.execute("update quota_book set status='ID坏值·不可用', note=? where book=?", (why, book))
    con.execute("update quota_book set note='无数字 ID（校验.html 未给），待核实' "
                "where NormDBSerialID is null and (note is null or note='')")
    for code, bid in (("GB50500-2013", "1723"), ("GB/T50500-2024", "3693"),
                      ("人防2015-江西", "2913")):
        con.execute("update boq_standard set BQDBSerialID=? where code=?", (bid, code))
    # 2024 清单：清单数据.dat 加密，GTJBQRulesData 装的是定额规则 → 规则缺口，不得拿 19,169 冒充
    con.execute("update boq_standard set status='规则缺口', note=? where code='GB/T50500-2024'",
                ("清单库 4,207 条已索引；但 清单数据.dat 加密，GTJBQRulesData 内容是 2017 定额计算规则，"
                 "2024 清单计量规则暂无 → 待 A 轨/官方导出",))

    # ── 轴3 清单规则两套
    std_id = {r[0]: r[1] for r in con.execute("select code,id from boq_standard")}
    PRO_SPEC = {'01':'房屋建筑与装饰','02':'仿古建筑','03':'通用安装','04':'市政','05':'园林绿化','06':'矿山','07':'构筑物','08':'城市轨道交通','09':'爆破'}
    # 口径分流（2026-11-07 实测发现）：gld.bq_rule 里 GB50500-2013 的 1,710 行是**清单编码规则**（12 位编码，DBID=1723）；
    # 标成 GB/T50500-2024 的 19,169 行其实是**定额子目级规则**（DBID=2595=房建装饰2017，编码 1-1，单位 10m3），
    # 不是 2024 清单计量规则 → 入 quota_rule，绝不进 boq_rule。
    BOOK_BY_DBID = {
        "2595": "江西省房屋建筑与装饰工程消耗量定额及统一基价表(2017)",
        "2596": "江西省通用安装工程消耗量定额及统一基价表(2017)",
        "2597": "江西省市政工程消耗量定额及统一基价表(2017)",
        "3369": "江西省园林绿化工程消耗量定额及统一基价表(2023)",
        "2914": "江西省人民防空工程预算定额(2013)",
    }
    qb = {r[0]: r[1] for r in con.execute("select book,id from quota_book")}
    n_boq = n_quota = 0
    for std, dbid, trade, code, name, unit, et, ep, qn, qx, src in gld.execute(
            "select standard,dbid,trade,code,name,unit,element_type,element_property,"
            "qty_name,qty_expr,src_file from bq_rule"):
        if std == "GB50500-2013":
            sid = std_id.get(std)
            con.execute("insert or ignore into boq_rule(boq_standard_id,specialty,code,name,unit,trade,"
                        "qty_name,qty_expr,src) values(?,?,?,?,?,?,?,?,?)",
                        (sid, PRO_SPEC.get((code or "")[:2], ""), code, name, unit, trade, qn, qx, src))
            n_boq += 1
        else:
            book = BOOK_BY_DBID.get(dbid)
            if book and book in qb:
                con.execute("insert or ignore into quota_rule(quota_book_id,norm_code,name,unit,trade,"
                            "element_type,element_property,qty_name,qty_expr,dbid,src)"
                            " values(?,?,?,?,?,?,?,?,?,?,?)",
                            (qb[book], code, name, unit, trade, et, ep, qn, qx, dbid,
                             "2017定额计算规则（DBID=%s）· %s" % (dbid, src)))
                n_quota += 1

    # ── 口径包：Glodon两套 + sjms 一套（第7条不变量：不跨 vendor 混装）
    def add_profile(code, name, vendor, std_code, quota_ids, tax, loc, status, note):
        con.execute("insert into caliber_profile(code,name,source_vendor,boq_standard_id,quota_scope,"
                    "tax_method,tax_payer_location,status,note) values(?,?,?,?,?,?,?,?,?)",
                    (code, name, vendor, std_id.get(std_code), json.dumps(quota_ids, ensure_ascii=False),
                     tax, loc, status, note))

    gd_books = [r[0] for r in book_rows if r[3] == "Glodon"]
    sj_books = [r[0] for r in book_rows if r[3] == "sjms"]
    add_profile("JX-GD-2013-2017-一般计税-市区", "Glodon：13清单+江西2017序列定额+一般计税+市区",
                "Glodon", "GB50500-2013", gd_books, "一般计税", "市区", "现行",
                "四轴同 vendor；费用程序 55 个候选见 out\\取费程序_江西2017.csv")
    add_profile("JX-GD-2024-2017-一般计税-市区", "Glodon：24清单+江西2017序列定额+一般计税+市区",
                "Glodon", "GB/T50500-2024", gd_books, "一般计税", "市区", "现行",
                "2024 口径：无独立规费、措施拆安全生产/文明/环保/临时设施")
    add_profile("SJMS-08-0406-一般计税-市区", "sjms：08清单+04/06定额（独立组，定版待核实）",
                "sjms", "SJMS-08(待核实)", sj_books, "一般计税", "市区", "待核实",
                "用户口径：SJMS=08清单+04/06定额，与Glodon不是一套；仅作第4套清单/第5组定额与跨套差异分析，不出取价")

    # ── 借价策略域（独立表 borrow_registry；全部未注册·不借）
    REPRO = "python tools\\51_migrate_schema_v2.py"
    for bid, series, book, vendor, cnt in book_rows:
        con.execute(
            "insert into borrow_registry(source_vendor,series,book,rule,hit_count,disposal,basis,reproduce_cmd,status,note)"
            " values(?,?,?,?,?,?,?,?,?,?)",
            (vendor, series, book, "未注册", None, "不可借",
             "Chief 2026-11-07 决定一：借价全停", REPRO, "未注册·不借",
             "Glodon/ sjms 内部分册默认不借；恢复须同 vendor 同序列同人工单价 + A 轨验证"))
    # 跨套对照留档（只出差异、不出取价）：lending vendor = sjms，对象 = Glodon 2004 两册
    con.execute(
        "insert into borrow_registry(source_vendor,series,book,rule,hit_count,disposal,basis,reproduce_cmd,status,note)"
        " values('sjms','江西2004序列定额','安装(2004)','01 §20.5.1 v2',14114,'可对照·不可取价',"
        "'v2 复现值 14,114（否决18条）；v1 14,132 作废；前8字10,081禁止',"
        "'tools\\final_borrow_v2.py', '跨套对照（不作取价）','sjms=08清单+04/06定额，与Glodon非同一套，仅作审计差异分析')")
    con.execute(
        "insert into borrow_registry(source_vendor,series,book,rule,hit_count,disposal,basis,reproduce_cmd,status,note)"
        " values('sjms','江西2004序列定额','装饰(2004)','01 §20.5.1 v2',4128,'可对照·不可取价',"
        "'v2 复现值 4,128（否决1条 A4-207）；v1 4,129 作废',"
        "'tools\\final_borrow_v2.py', '跨套对照（不作取价）','同上')")
    # ── 换算 / 覆盖率 / 2024 OCR 候选（attach 只读 gld，按源表列名搬运）
    con.execute("attach database ? as g", (str(GLD),))
    try:
        n_conv = con.execute(
            "insert or ignore into quota_conversion(series,book,file,sid,rec_id,byte_off,ver,"
            "base_name,conv_name,target,coef,src) "
            "select series,book,file,sid,rec_id,byte_off,ver,base_name,conv_name,target,coef,"
            "'gld.sqlite.std_conv_struct' from g.std_conv_struct").rowcount
    except Exception as e:
        n_conv = 0
        print("WARN quota_conversion:", e)
    try:
        n_cov = con.execute(
            "insert or ignore into conversion_coverage(series,book,norm_unique,with_conv,"
            "conv_rate_pct,sid_count,src) "
            "select series,book,norm_unique,with_conv,conv_rate_pct,sid_count,"
            "'gld.sqlite.conv_coverage' from g.conv_coverage").rowcount
    except Exception as e:
        n_cov = 0
        print("WARN conversion_coverage:", e)
    try:
        cand_cols = [c[1] for c in con.execute("pragma table_info(g.bq_rule_ocr_candidate)")]
        common = [c for c in ("standard", "code", "name_authoritative", "name_ocr", "name_verdict",
                              "unit_2013_base", "unit_ocr", "unit_status", "rule_text",
                              "feature_text", "work_text", "appendix", "ocr_confidence", "page")
                  if c in cand_cols]
        n_cand = con.execute(
            "insert or ignore into boq_rule_candidate(source,%s,promote_status) "
            "select 'OCR-国标GB/T50854',%s,'候选·未晋级' from g.bq_rule_ocr_candidate"
            % (",".join(common), ",".join(common))).rowcount
    except Exception as e:
        n_cand = 0
        print("WARN boq_rule_candidate:", e)
    try:
        con.execute("detach database g")
    except Exception:
        pass
    print("  换算规则:", n_conv, " 覆盖率行:", n_cov, " 2024 OCR 候选:", n_cand)
    # ── 覆盖率整表标无效（数据侧 2026-11-07 证伪：sid 是换算记录自增序，454/625 数值巧合）
    con.execute("update conversion_coverage set valid=0, invalid_reason=?",
                ("整表证伪：sid 是换算记录自增序、不是子目ID；房建2017 with_conv=454 与 sid 恰落在 rec_id 集合的 454/625 数值巧合；生效需先重解 标准换算数据.dat 定长记录",))
    con.execute("update quota_conversion set sid_semantics='换算记录自增序·非子目ID', norm_code=NULL")
    con.commit()

    # 统计
    stats = {t: con.execute("select count(*) from [%s]" % t).fetchone()[0]
             for t in ("boq_standard", "quota_book", "boq_rule", "quota_rule", "fee_program",
                       "caliber_profile", "borrow_registry")}
    print("新库:", NEW_DB, os.path.getsize(NEW_DB), "bytes")
    print("统计:", json.dumps(stats, ensure_ascii=False))
    for r in con.execute("select code,source_vendor,status from caliber_profile"):
        print("  profile:", r)
    print("  boq_rule(清单编码规则):", n_boq, " quota_rule(定额子目规则):", n_quota)
    print("  定额册:", len(book_rows), "（Glodon", len(gd_books), "/ sjms", len(sj_books), "）")
    print("  借价闸状态:", dict(con.execute(
        "select status,count(*) from borrow_registry group by status").fetchall()))
    con.close()
    gld.close()
    return 0


def jx_norm_counts():
    con = sqlite3.connect(str(JX))
    rows = list(con.execute("select 库,count(*) from norm_sjms group by 库 order by 库"))
    con.close()
    return rows



if __name__ == "__main__":
    sys.exit(main())
