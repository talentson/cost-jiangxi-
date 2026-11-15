# -*- coding: utf-8 -*-
"""把官方 2017 费用定额费率表解析成 rates_2017.json（按专业）。"""
import csv
import io
import json
import sys

sys.stdout.reconfigure(encoding="utf-8")
SRC = r"C:\Users\admin\Documents\deepseek-harness\default-workspace\sjms-re\out\17定额_费用定额费率表.csv"
OUT = r"D:\dsh\计价软件\out\rates_2017.json"
rows = list(csv.DictReader(io.open(SRC, encoding="utf-8-sig")))


def f(x):
    try:
        return float(str(x).strip())
    except Exception:
        return None


prof = {}
for r in rows:
    p = (r.get("列1:专业工程") or "").strip()
    if not p:
        continue
    t = r["表号"]
    d = prof.setdefault(p, {})
    if t == "T01":
        d["安全文明环保费"] = f(r.get("列3:安全文明环保费(%)"))
        d["临时设施费"] = f(r.get("列4:临时设施费(%)"))
        d["_基数_措施"] = (r.get("列2:计费基础") or "").strip()
    elif t == "T02":
        d["其他总价措施费"] = f(r.get("列3:计取标准(%)"))
    elif t == "T03":
        d["企业管理费"] = f(r.get("列3:企业管理费(%)"))
        d["附加税_市区"] = f(r.get("列4:附加税：在市区(%)"))
        d["附加税_县城"] = f(r.get("列5:附加税：在县城、镇(%)"))
        d["附加税_其他"] = f(r.get("列6:附加税：不在市区、县城、镇(%)"))
        d["利润"] = f(r.get("列7:利润(%)"))
    elif t == "T04":
        d["社会保险费"] = f(r.get("列3:社会保险费(%)"))
        d["住房公积金"] = f(r.get("列4:住房公积金(%)"))
        d["工程排污费"] = f(r.get("列5:工程排污费(%)"))
        d["_基数_规费"] = (r.get("列2:计费基础") or "").strip()

data = {"source": SRC, "tables": "T01–T04（官方 PDF 双引擎互证）", "税金_一般计税": 9.0,
        "税金_简易计税": {"增值税": 3.0, "附加_市区": 0.36, "附加_县城": 0.3, "附加_其他": 0.18},
        "professions": prof}
io.open(OUT, "w", encoding="utf-8").write(json.dumps(data, ensure_ascii=False, indent=2))
print("专业数:", len(prof), "->", OUT)
for k, v in prof.items():
    print(" ", k, {kk: vv for kk, vv in v.items() if not kk.startswith("_")})
