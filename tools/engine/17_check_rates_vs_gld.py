# -*- coding: utf-8 -*-
"""费率双源对账：江西省2017费用定额（结构化 xlsx，表 T01–T04）vs 广联达取费程序
（out\\取费程序_江西2017.csv 里的 ZYFY 费用文件，RateDetail 的 CostRatio）。

期望值来源：out\\engine\\fee2017_xlsx_dump.txt（xlsx「费率表(长表)」T01–T04 行，逐值转录）。
输出：out\\engine\\费率对账_江西2017.json + 控制台逐项结论。

复现：& 'D:\\工作\\audit\\.venv\\Scripts\\python.exe' tools\\engine\\17_check_rates_vs_gld.py
"""
import csv
import io
import json
import pathlib
import sys

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8")
BASE = pathlib.Path(__file__).resolve().parent.parent.parent
OUT = BASE / "out" / "engine"
CSV = BASE / "out" / "取费程序_江西2017.csv"

# T01/T02/T03/T04 期望值（%）：专业 -> dict
# 键：安全文明环保费 E11、临时设施费 E12、其他总价措施费 E2、企业管理费 F1、
#     附加税 F2（市区）、利润 G、社保 I1、公积金 I2、排污 I3
EXPECT = {
    "建筑工程":            dict(prog="定额计价工料法__费用文件__一般计税__建筑__建筑工程.ZYFY",
                                E11=9.43, E12=4.04, E2=4.16, F1=23.29, F2=1.84, G=15.99,
                                I1=13.11, I2=3.32, I3=0.17),
    "装饰工程":            dict(prog="定额计价工料法__费用文件__一般计税__装饰__装饰工程.ZYFY",
                                E11=8.26, E12=3.54, E2=2.38, F1=10.05, F2=0.83, G=7.41,
                                I1=8.95, I2=2.27, I3=0.11),
    "安装工程":            dict(prog="定额计价工料法__费用文件__一般计税__安装__安装工程.ZYFY",
                                E11=8.62, E12=3.69, E2=3.02, F1=13.12, F2=1.85, G=11.13,
                                I1=12.50, I2=3.16, I3=0.16),
    "市政建筑工程":        dict(prog="定额计价工料法__费用文件__一般计税__市政__市政建筑工程.ZYFY",
                                E11=6.73, E12=2.89, E2=6.88, F1=25.35, F2=2.84, G=23.81,
                                I1=12.32, I2=3.12, I3=0.16),
    "市政安装工程":        dict(prog="定额计价工料法__费用文件__一般计税__市政__市政安装工程.ZYFY",
                                E11=4.36, E12=1.87, E2=5.44, F1=19.77, F2=2.18, G=16.01,
                                I1=8.97, I2=2.27, I3=0.11),
    "金属构件制安工程":    dict(prog="定额计价工料法__费用文件__一般计税__建筑__金属构件制安工程.ZYFY",
                                E11=5.22, E12=2.24, E2=4.35, F1=14.08, F2=1.11, G=13.95,
                                I1=14.23, I2=3.60, I3=0.18),
    "桩基工程":            dict(prog="定额计价工料法__费用文件__一般计税__建筑__桩基工程.ZYFY",
                                E11=5.94, E12=2.64, E2=4.28, F1=18.29, F2=1.43, G=18.35,
                                I1=4.25, I2=1.08, I3=0.05),
    "建筑工程大型机械土石方": dict(prog="定额计价工料法__费用文件__一般计税__建筑__建筑工程机械大型土石方工程.ZYFY",
                                E11=4.70, E12=2.00, E2=2.07, F1=11.61, F2=0.92, G=7.98,
                                I1=8.24, I2=2.08, I3=0.10),
    "市政工程大型机械土石方": dict(prog="定额计价工料法__费用文件__一般计税__市政__市政工程机械大型土石方工程.ZYFY",
                                E11=None, E12=None, E2=2.06, F1=7.61, F2=0.85, G=7.15,
                                I1=5.33, I2=1.35, I3=0.07),
}

rows = list(csv.DictReader(open(CSV, encoding="utf-8-sig")))
# 实测：CostCode / Description / BaseAmount 在原 CSV 里带一层单引号（如 "'E11'"），统一剥掉
for r in rows:
    r["CostCode"] = r["CostCode"].strip().strip("'")
    r["Description"] = r["Description"].strip().strip("'")
    r["BaseAmount"] = r["BaseAmount"].strip().strip("'")
by = {}
for r in rows:
    by.setdefault(r["__file"], []).append(r)

report = {"sources": {"费率表": "sjms-re\\out\\江西省2017费用定额（结构化）.xlsx 表T01-T04",
                      "取费程序": str(CSV)},
          "programs": {}, "summary": {"checked": 0, "matched": 0, "mismatched": 0,
                                     "missing_program": 0, "missing_row": 0}}
ok_all = True
for specialty, exp in EXPECT.items():
    prog = exp["prog"]
    rep = {"program": prog, "specialty": specialty, "rows": {}, "missing": []}
    got = {}
    if prog in by:
        for r in by[prog]:
            got[r["CostCode"]] = (r["Description"], r["CostRatio"], r["BaseAmount"],
                                  r["BaseAmountRemark"])
    else:
        rep["missing"].append("PROGRAM_NOT_FOUND")
        report["summary"]["missing_program"] += 1
        ok_all = False
    for code in ("E11", "E12", "E2", "F1", "F2", "G", "I1", "I2", "I3"):
        want = exp[code]
        if want is None:
            continue
        report["summary"]["checked"] += 1
        if code not in got:
            rep["missing"].append(code)
            report["summary"]["missing_row"] += 1
            ok_all = False
            rep["rows"][code] = {"expected": want, "got": None, "match": False}
            continue
        desc, ratio, base, remark = got[code]
        try:
            g = float(ratio) if ratio not in ("", None) else None
        except ValueError:
            g = None
        match = g is not None and abs(g - want) < 1e-9
        if match:
            report["summary"]["matched"] += 1
        else:
            report["summary"]["mismatched"] += 1
            ok_all = False
        rep["rows"][code] = {"name": desc, "expected": want, "got": g, "match": match,
                             "base_field": base, "base_remark": remark}
    report["programs"][specialty] = rep
    line = []
    for code in ("E11", "E12", "E2", "F1", "F2", "G", "I1", "I2", "I3"):
        if exp[code] is None:
            continue
        rr = rep["rows"].get(code, {})
        line.append("%s %s%s" % (code, "OK" if rr.get("match") else "DIFF:期望%s/实得%s" % (
            rr.get("expected"), rr.get("got")), ""))
    print("%-12s %s" % (specialty, " | ".join(line)))

report["verdict"] = "PASS" if ok_all else "FAIL"
report["note"] = ("费率双源逐值对账；大型机械土石方两项的 T01 是「人工费行/机械费行」两行，"
                  "广联达取费程序按单一基数（人工+机械）计取，故 E11/E12 只核到合并后数值；"
                  "市政大型土石方 E11/E12 在 T01 未给（T02 只有其他总价措施费），标 None 不核。")
OUT.mkdir(parents=True, exist_ok=True)
(OUT / "费率对账_江西2017.json").write_text(
    json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
print("\nSUMMARY", json.dumps(report["summary"], ensure_ascii=False))
print("VERDICT", report["verdict"])
print("报告:", OUT / "费率对账_江西2017.json")
