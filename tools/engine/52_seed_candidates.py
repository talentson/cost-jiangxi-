# -*- coding: utf-8 -*-
"""把 gld.sqlite 的 bq_rule_ocr_candidate（470 条，GB/T 50854-2024 OCR 候选）灌进 schema_v2 的
独立候选表 boq_rule_candidate——不混进 boq_rule（数据侧拦截理由：单位仅 4/470、规则原文 377/470）。

复现：& 'D:\\工作\\audit\\.venv\\Scripts\\python.exe' tools\\engine\\52_seed_candidates.py
"""
import io
import sqlite3
import sys
import pathlib

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8")
BASE = pathlib.Path(__file__).resolve().parent.parent.parent
V2 = BASE / "out" / "engine" / "jx_v2.sqlite"
GLD = BASE / "out" / "gld.sqlite"


def main():
    con = sqlite3.connect(str(V2))
    con.execute("attach database ? as g", (str(GLD),))
    before = con.execute("select count(*) from boq_rule_candidate").fetchone()[0]
    con.execute(
        "insert or ignore into boq_rule_candidate("
        "source,standard,code,name_authoritative,name_ocr,name_verdict,"
        "unit_2013_base,unit_ocr,unit_status,rule_text,feature_text,work_text,appendix,"
        "ocr_confidence,page,promote_status,note) "
        "select source,standard,code,name_authoritative,name_ocr,name_verdict,"
        "unit_2013_base,unit_ocr,unit_status,rule_text,feature_text,work_text,appendix,"
        "ocr_confidence,src_page,'候选·未晋级',"
        "'晋级条件：过回图复核 + 单位补齐(现仅4/470有OCR单位) + 按条打 source 迁移，不整表搬' "
        "from g.bq_rule_ocr_candidate")
    con.commit()
    after = con.execute("select count(*) from boq_rule_candidate").fetchone()[0]
    unit_ok = con.execute("select count(*) from boq_rule_candidate where coalesce(unit_ocr,'')<>''").fetchone()[0]
    rule_ok = con.execute("select count(*) from boq_rule_candidate where coalesce(rule_text,'')<>''").fetchone()[0]
    feat_ok = con.execute("select count(*) from boq_rule_candidate where coalesce(feature_text,'')<>''").fetchone()[0]
    work_ok = con.execute("select count(*) from boq_rule_candidate where coalesce(work_text,'')<>''").fetchone()[0]
    print("候选表 增加:", after - before, "当前:", after)
    print("填充率: 单位 %d/%d、规则原文 %d/%d、项目特征 %d/%d、工作内容 %d/%d"
          % (unit_ok, after, rule_ok, after, feat_ok, after, work_ok, after))
    print("状态分布:", dict(con.execute("select promote_status,count(*) from boq_rule_candidate group by 1")))
    try:
        con.execute("detach database g")
    except Exception:
        pass
    con.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
