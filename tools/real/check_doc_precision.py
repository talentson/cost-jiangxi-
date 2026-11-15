# -*- coding: utf-8 -*-
"""核初稿两处表述精度：①E/税基 与 1.03005 的最大偏差；②差额是否恒为 税基×0.05995。
只读，不写文件。"""
import os, re, glob
from decimal import Decimal, getcontext

from openpyxl import load_workbook

getcontext().prec = 40
ROOT = r"D:\dsh\计价软件"
SETTLE = os.path.join(ROOT, "samples", "白改黑", "高新区航空小镇基础设施一期工程（结算审核）",
                      "白改黑道路及梧桐大道附属")
Q = Decimal("0.01")


def num(v):
    if v is None:
        return None
    s = str(v).strip().replace(",", "").replace(" ", "")
    return Decimal(s).quantize(Q) if re.fullmatch(r"-?\d+(\.\d+)?", s) else None


def sheet(wb, kw):
    for sn in wb.sheetnames:
        if kw in sn:
            return wb[sn]
    return None


devs, checks = [], []
for d in sorted(os.listdir(SETTLE)):
    rd = os.path.join(SETTLE, d)
    if not os.path.isdir(rd):
        continue
    xp = os.path.join(rd, d + ".xlsx")
    if not os.path.exists(xp):
        cand = glob.glob(os.path.join(rd, "*.xlsx"))
        if not cand:
            continue
        xp = cand[0]
    wb = load_workbook(xp, data_only=True)
    ws = sheet(wb, "表-04")
    v = {}
    for row in ws.iter_rows(values_only=True):
        c = ["" if x is None else str(x).strip() for x in row]
        nm = c[1] if len(c) > 1 else ""
        am = num(c[4]) if len(c) > 4 else None
        if nm in ("分部分项工程量清单计价合计", "措施项目合计", "其他项目清单计价合计",
                  "规费", "税金", "工程总造价"):
            v[nm] = am
    base = (v["分部分项工程量清单计价合计"] + v["措施项目合计"]
            + (v.get("其他项目清单计价合计") or Decimal("0")) + v["规费"]).quantize(Q)
    E = v["工程总造价"]
    ratio = E / base
    dev = abs(ratio - Decimal("1.03005"))
    devs.append((d, ratio, dev))
    diff = base + v["税金"] - E
    theo = (base * Decimal("0.05995")).quantize(Q)
    checks.append((d, diff, theo, diff - theo))

print("== E/税基 偏差（对 1.03005）")
for d, r, dev in sorted(devs, key=lambda x: -x[2]):
    print("  %-8s ratio=%s dev=%.3e" % (d, r.quantize(Decimal("0.000000000001")), dev))
mx = max(devs, key=lambda x: x[2])
print("  最大偏差: %s -> %.3e （初稿写「2×10^-9」）" % (mx[0], mx[2]))

print("")
print("== 差额 vs 税基×0.05995")
bad = 0
for d, diff, theo, delta in checks:
    flag = "" if delta == 0 else "  差 %.2f" % delta
    if delta != 0:
        bad += 1
    print("  %-8s 差额=%11s 税基×0.05995=%11s%s" % (d, diff, theo, flag))
print("  不完全相等本数:", bad, "/", len(checks), "（分位舍入所致）")
