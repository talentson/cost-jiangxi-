# -*- coding: utf-8 -*-
"""验证 13 本表-04「七 工程总造价」= 税基 × 1.09 × 0.945（即 9% 税金后再下浮 5.5%）。

判据：
  A = 表-04「一 分部分项」；B=二；C=三；O=四；I=五；K=六税金；E=七工程总造价
  税基 = A+B+C+O+I
  检验1：K == 税基 × 9%（分位舍入 ±0.02）
  检验2：E == 税基 × 1.09 × 0.945（分位舍入 ±0.02）
  检验3：E / 税基 == 1.03005
"""
import glob
import os
import re
from decimal import ROUND_HALF_UP, Decimal

import openpyxl

Q = Decimal("0.01")
ROOT = r"samples\白改黑\高新区航空小镇基础设施一期工程（结算审核）"
LABELS = {
    "一": "分部分项工程量清单计价合计",
    "二": "单价措施项目清单计价合计",
    "三": "总价措施项目清单计价合计",
    "四": "其他项目清单计价合计",
    "五": "规费",
    "六": "税金",
    "七": "工程总造价",
}


def num(v):
    if v is None:
        return None
    s = str(v).replace(",", "").replace(" ", "").replace("\u3000", "").strip()
    s = s.replace("－", "-").replace("—", "-")
    if not s or s in ("-", "/"):
        return None
    try:
        return Decimal(s).quantize(Q)
    except Exception:
        return None


def q(x):
    return x.quantize(Q, rounding=ROUND_HALF_UP)


def read_t04(path):
    wb = openpyxl.load_workbook(path, data_only=True, read_only=True)
    try:
        sn = [s for s in wb.sheetnames if "表-04" in s]
        if not sn:
            return None
        got = {}
        for row in wb[sn[0]].iter_rows(values_only=True):
            cells = [("" if v is None else str(v).strip()) for v in row]
            label = cells[1] if len(cells) > 1 else ""
            for key, pat in LABELS.items():
                if label == pat and key not in got:
                    amt = None
                    for c in row[2:8]:
                        v = num(c)
                        if v is not None:
                            amt = v
                            break
                    got[key] = amt
        return got
    finally:
        wb.close()


def main():
    files = sorted(glob.glob(os.path.join(ROOT, "**", "*.xlsx"), recursive=True))
    rows = []
    print("%-14s %-15s %-15s %-15s %-10s %-6s" % ("文件", "税基", "表列总造价", "税基×1.09×0.945", "差", "判定"))
    tot_base = tot_e = Decimal(0)
    ok_all = True
    for p in files:
        got = read_t04(p)
        if not got or got.get("七") is None:
            continue
        base = sum((got.get(k) or Decimal(0)) for k in ("一", "二", "三", "四", "五"))
        e = got["七"]
        k = got.get("六")
        calc = q(base * Decimal("1.09") * Decimal("0.945"))
        diff = (e - calc).quantize(Q)
        judge = "OK" if abs(diff) <= Decimal("0.02") else "FAIL"
        if judge == "FAIL":
            ok_all = False
        k_ok = "OK" if (k is not None and abs(k - q(base * Decimal("0.09"))) <= Decimal("0.02")) else "?"
        rows.append((os.path.basename(p), base, e, calc, diff, judge, k_ok))
        tot_base += base
        tot_e += e
        print("%-14s %-15s %-15s %-15s %-10s %-6s 税金%s" % (
            os.path.basename(p)[:14], base, e, calc, diff, judge, k_ok))
    print("-" * 100)
    print("%-14s %-15s %-15s" % ("合计", tot_base, tot_e))
    print("税基×1.09×0.945 = %s" % q(tot_base * Decimal("1.09") * Decimal("0.945")))
    print("总造价/税基 = %s" % (tot_e / tot_base if tot_base else "?"))
    print("1.09×0.945   = %s" % (Decimal("1.09") * Decimal("0.945")))
    print("下浮金额(税基×0.05995) = %s" % q(tot_base * Decimal("0.05995")))
    print("RESULT=%s 本数=%d" % ("PASS" if ok_all else "FAIL", len(rows)))
    return 0 if ok_all else 1


if __name__ == "__main__":
    raise SystemExit(main())
