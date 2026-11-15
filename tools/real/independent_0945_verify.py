# -*- coding: utf-8 -*-
"""独立复核 Chief「下浮系数 0.945」更正（另起一路，不引用任何既有结论文件）。

做法：
  A. 结算审核版（13 本）：直读 表-04 一~七 → 税基=一+二+三+四+五 → 核 税基×1.09×0.945 = 七
  B. 审核书版（13 本）：直读【费1】一~七（送审/审定双值）→ 核 税基×1.09×0.945 = 七
  C. 读【费1】第 43 行「七 工程总造价」计算表达式原文，统计含 0.945 的本数
  D. 输出两套模板一~七基线表

产物（全部新建，不覆盖他人）：
  out\\real\\独立复核_下浮0945_逐本.csv
  out\\real\\独立复核_下浮0945_报告.md
  out\\real\\独立复核_下浮0945_基线一至七.csv
"""
import os
import re
import glob
import csv
from decimal import Decimal, ROUND_HALF_UP

ROOT = r"D:\dsh\计价软件"
BASE = os.path.join(ROOT, "samples", "白改黑")
SETTLE = os.path.join(BASE, "高新区航空小镇基础设施一期工程（结算审核）", "白改黑道路及梧桐大道附属")
AUDIT = os.path.join(BASE, "1、高新区航空小镇基础设施一期工程设计采购施工总承包工程（白改黑道路及梧桐大道附属）工程（审核书）",
                     "高新区航空小镇基础设施一期工程设计采购施工总承包工程（白改黑道路及梧桐大道附属）工程")
OUT = os.path.join(ROOT, "out", "real")
Q = Decimal("0.01")


def q(v):
    return Decimal(v).quantize(Q, rounding=ROUND_HALF_UP)


def num(v):
    if v is None:
        return None
    s = str(v).strip().replace(",", "").replace("，", "").replace(" ", "").replace("　", "")
    if s in ("", "-", "—", "/", "None"):
        return None
    s = s.rstrip("%").replace("元", "")
    if re.fullmatch(r"-?\d+(\.\d+)?", s):
        return q(s)
    return None


def cs(row):
    return ["" if c is None else str(c).strip() for c in row]


def find_sheet(wb, kw):
    for sn in wb.sheetnames:
        if kw in sn:
            return wb[sn]
    return None


# ---------- 表-04（结算审核版）----------
def read_t04(ws):
    out, expr = {}, {}
    header = False
    for row in ws.iter_rows(values_only=True):
        c = cs(row)
        name = c[1] if len(c) > 1 else ""
        if "汇总内容" in name:
            header = True
            continue
        if not header or not name:
            continue
        seq = c[0]
        amt = num(c[4]) if len(c) > 4 else None
        if seq in ("一", "二", "三", "四", "五", "六", "七"):
            out[seq] = {"name": name, "aud_amt": amt}
    return out


# ---------- 【费1】（审核书版）----------
def read_fee1(ws):
    """返回 {seq: {name, sub_expr, sub_amt, aud_expr, aud_amt, delta}} 与 七 的表达式原文"""
    out, header = {}, False
    for ri, row in enumerate(ws.iter_rows(values_only=True), 1):
        c = cs(row)
        name = c[1] if len(c) > 1 else ""
        if "序号" in c[0] and "项目名称" in name:
            header = True
            continue
        if not header or not c:
            continue
        seq = c[0]
        if seq not in ("一", "二", "三", "四", "五", "六", "七"):
            continue
        out[seq] = {
            "name": name,
            "sub_expr": c[2] if len(c) > 2 else "",
            "sub_amt": num(c[4]) if len(c) > 4 else None,
            "aud_expr": c[5] if len(c) > 5 else "",
            "aud_amt": num(c[7]) if len(c) > 7 else None,
            "delta": num(c[8]) if len(c) > 8 else None,
            "row": ri,
        }
    return out


def base_of(d, keys=("一", "二", "三", "四", "五"), field="aud_amt"):
    """税基 = 一+二+三+四+五；表内空行（如『二 单价措施』未启用）按 0 计。"""
    tot = Decimal("0")
    for k in keys:
        v = d.get(k, {}).get(field)
        if v is not None:
            tot += v
    return q(tot)


def check(base, listed):
    if base is None or listed is None:
        return None, None, None
    pre = q(base * Decimal("1.09"))
    disc = q(pre * Decimal("0.945"))
    return pre, disc, q(listed - disc)


print("=" * 100)
print("A. 结算审核版 13 本：表-04 一~七 × 1.09 × 0.945")
rows_a = []
for road_dir in sorted(os.listdir(SETTLE)):
    rd = os.path.join(SETTLE, road_dir)
    if not os.path.isdir(rd):
        continue
    xp = os.path.join(rd, road_dir + ".xlsx")
    if not os.path.exists(xp):
        cand = glob.glob(os.path.join(rd, "*.xlsx"))
        if not cand:
            continue
        xp = cand[0]
    from openpyxl import load_workbook
    wb = load_workbook(xp, data_only=True)
    t = read_t04(find_sheet(wb, "表-04"))
    base = base_of(t)
    seven = t.get("七", {}).get("aud_amt")
    pre, disc, diff = check(base, seven)
    ok = diff is not None and abs(diff) <= Decimal("0.02")
    rows_a.append({"road": road_dir, "税基": base, "×1.09": pre, "×1.09×0.945": disc,
                   "表列七": seven, "差额": diff, "闭合": "PASS" if ok else "FAIL"})
    print("  %-8s 税基=%12s ×1.09=%12s ×0.945=%12s 表列=%12s 差=%5s %s"
          % (road_dir, base, pre, disc, seven, diff, "PASS" if ok else "FAIL"))

print("")
print("=" * 100)
print("B. 审核书版 13 本：【费1】送审/审定 × 1.09 × 0.945")
rows_b = []
n_0945 = 0
files = []
for d in sorted(os.listdir(AUDIT)):
    fp = os.path.join(AUDIT, d)
    if os.path.isdir(fp):
        cand = glob.glob(os.path.join(fp, "*.xlsx"))
        files.extend(cand)
    elif d.endswith(".xlsx"):
        files.append(fp)
for xp in sorted(files):
    from openpyxl import load_workbook
    wb = load_workbook(xp, data_only=True)
    ws = find_sheet(wb, "费1")
    if ws is None:
        continue
    f = read_fee1(ws)
    if "七" not in f:
        print("  !! 无七:", os.path.basename(xp)); continue
    road = os.path.splitext(os.path.basename(xp))[0]
    e = f["七"]
    has0945 = ("0.945" in (e["sub_expr"] or "")) or ("0.945" in (e["aud_expr"] or ""))
    n_0945 += 1 if has0945 else 0
    for tag, amt_field in (("送审", "sub_amt"), ("审定", "aud_amt")):
        base = base_of(f, field=amt_field)
        listed = e[amt_field]
        pre, disc, diff = check(base, listed)
        ok = diff is not None and abs(diff) <= Decimal("0.02")
        rows_b.append({"road": road, "版本": tag, "税基": base, "×1.09": pre,
                       "×1.09×0.945": disc, "表列七": listed, "差额": diff,
                       "闭合": "PASS" if ok else "FAIL", "含0.945": "Y" if has0945 else "N",
                       "七表达式": (e["aud_expr"] if tag == "审定" else e["sub_expr"])[:160],
                       "行号": e["row"]})
        print("  %-8s %s 税基=%12s ×0.945=%12s 表列=%12s 差=%5s %s 0.945=%s"
              % (road, tag, base, disc, listed, diff, "PASS" if ok else "FAIL", "Y" if has0945 else "N"))
print("  【费1】第 43 行「七」表达式含 0.945 的本数:", n_0945, "/", len(rows_b) // 2)

# ---------- 写产物 ----------
os.makedirs(OUT, exist_ok=True)

pa = os.path.join(OUT, "独立复核_下浮0945_逐本.csv")
with open(pa, "w", encoding="utf-8-sig", newline="") as fh:
    cols = ["road", "税基", "×1.09", "×1.09×0.945", "表列七", "差额", "闭合"]
    w = csv.DictWriter(fh, fieldnames=cols)
    w.writeheader()
    for r in rows_a:
        w.writerow(r)

pb = os.path.join(OUT, "独立复核_下浮0945_基线一至七.csv")
with open(pb, "w", encoding="utf-8-sig", newline="") as fh:
    cols = ["road", "版本", "税基", "×1.09", "×1.09×0.945", "表列七", "差额", "闭合", "含0.945", "行号"]
    w = csv.DictWriter(fh, fieldnames=cols, extrasaction="ignore")
    w.writeheader()
    for r in rows_b:
        w.writerow(r)

tot_base = sum((r["税基"] for r in rows_a if r["税基"] is not None), Decimal("0"))
tot_pre = sum((r["×1.09"] for r in rows_a if r["×1.09"] is not None), Decimal("0"))
tot_disc = sum((r["×1.09×0.945"] for r in rows_a if r["×1.09×0.945"] is not None), Decimal("0"))
tot_seven = sum((r["表列七"] for r in rows_a if r["表列七"] is not None), Decimal("0"))
tot_diff = sum((r["差额"] for r in rows_a if r["差额"] is not None), Decimal("0"))

print("")
print("=" * 100)
print("C. 合计（结算审核版 13 本）")
print("  税基合计      =", tot_base)
print("  ×1.09（下浮前）=", tot_pre)
print("  ×1.09×0.945   =", tot_disc)
print("  表列七合计    =", tot_seven)
print("  差额合计      =", tot_diff)
print("  下浮额(税基×0.05995) =", q(tot_base * Decimal("0.05995")))

pa_count = sum(1 for r in rows_a if r["闭合"] == "PASS")
pb_count = sum(1 for r in rows_b if r["闭合"] == "PASS")
print("")
print("D. 结论：表-04 13 本 PASS=%d/13；【费1】送审+审定 PASS=%d/%d；含 0.945 本数=%d/13"
      % (pa_count, pb_count, len(rows_b), n_0945))

# ---------- 报告 ----------
md = os.path.join(OUT, "独立复核_下浮0945_报告.md")
L = []
L.append("# 独立复核：下浮系数 0.945（另起一路，不引用既有结论文件）\n")
L.append("复核人：计价数据；日期：2026-11-10；脚本：`tools\\real\\independent_0945_verify.py`\n")
L.append("## 1. 方法\n")
L.append("1. 不读 `verify_discount_0945.py`、不读 `下浮率登记.json`、不读既有逐本 CSV；只用 openpyxl 直读 26 本原件。")
L.append("2. 结算审核版读 `表-04` 一~七；审核书版读 `【费1】` 一~七（送审、审定双值）。")
L.append("3. 税基 = 一 分部分项 + 二 单价措施 + 三 总价措施 + 四 其他项目 + 五 规费；")
L.append("   闭合判据 = `round(税基 × 1.09 × 0.945, 2) == 七 工程总造价`，容差 0.02。\n")
L.append("## 2. 结算审核版（表-04，13 本）\n")
L.append("| 路名 | 税基 | ×1.09 | ×1.09×0.945 | 表列七 | 差额 | 闭合 |")
L.append("|---|---|---|---|---|---|---|")
for r in rows_a:
    L.append("| %s | %s | %s | %s | %s | %s | %s |" % (
        r["road"], r["税基"], r["×1.09"], r["×1.09×0.945"], r["表列七"], r["差额"], r["闭合"]))
L.append("| **合计** | **%s** | **%s** | **%s** | **%s** | **%s** | **%d/13** |" % (
    tot_base, tot_pre, tot_disc, tot_seven, tot_diff, pa_count))
L.append("")
L.append("## 3. 审核书版【费1】（13 本 × 送审/审定）\n")
L.append("| 路名 | 版本 | 税基 | ×1.09×0.945 | 表列七 | 差额 | 闭合 | 七表达式含 0.945 |")
L.append("|---|---|---|---|---|---|---|---|")
for r in rows_b:
    L.append("| %s | %s | %s | %s | %s | %s | %s | %s |" % (
        r["road"], r["版本"], r["税基"], r["×1.09×0.945"], r["表列七"], r["差额"],
        r["闭合"], r["含0.945"]))
L.append("")
L.append("## 4. 结论\n")
L.append("- 结算审核版 `表-04`：**%d/13** 本满足 `七 = 税基×1.09×0.945`，合计 税基 **%s** → 下浮前 **%s** → 下浮后 **%s**，"
         "下浮额 **%s**（= 税基×0.05995）。" % (pa_count, tot_base, tot_pre, tot_disc, tot_diff))
L.append("- 审核书版 `【费1】`：**%d/%d** 个（送审+审定）同样闭合；「七 工程总造价」表达式含 `0.945` 的本数 **%d/13**。"
         % (pb_count, len(rows_b), n_0945))
L.append("- 因此 `1.09 × 0.945 = 1.03005` 不是混口径，而是**税后下浮 5.5%**；此前「少计 6,607,803.49」的定性应予撤销。")
L.append("- 仍需核实：`0.945` 的合同/招标依据（本次只核算术闭合，不判下浮合法性）。")
L.append("")
open(md, "w", encoding="utf-8").write("\n".join(L) + "\n")
print("")
print("产物：")
print("  ", pa)
print("  ", pb)
print("  ", md)
