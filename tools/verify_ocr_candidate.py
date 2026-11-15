# -*- coding: utf-8 -*-
"""核对 OCR 候选表与规则域现状。"""
import sqlite3

c = sqlite3.connect(r"D:\dsh\计价软件\out\gld.sqlite")
print("表 =", [r[0] for r in c.execute("SELECT name FROM sqlite_master WHERE type='table' ORDER BY name")])
print("bq_rule =", c.execute("SELECT COUNT(*) FROM bq_rule").fetchone()[0])
print("bq_rule_ocr_candidate =", c.execute("SELECT COUNT(*) FROM bq_rule_ocr_candidate").fetchone()[0])
print("  规则原文非空 =", c.execute("SELECT COUNT(*) FROM bq_rule_ocr_candidate WHERE TRIM(rule_text)<>''").fetchone()[0])
print("  单位非空 =", c.execute("SELECT COUNT(*) FROM bq_rule_ocr_candidate WHERE TRIM(unit_ocr)<>''").fetchone()[0])
print("registry =", c.execute("SELECT COUNT(*) FROM standard_registry").fetchone()[0])
for r in c.execute("SELECT domain, standard_key, record_count FROM standard_registry ORDER BY domain"):
    print("   ", r)
