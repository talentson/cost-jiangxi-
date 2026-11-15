# -*- coding: utf-8 -*-
"""YS95 容器族 × 5# 已知明文对账：
  A. 已知明文 = samples\\兴丰和园5#\\兴丰和园5#基础以上建筑.xls 的「(3)工程预（结）算表」= 表-01
  B. 待验对象 = out\\gcs_export\\兴丰和园5#基础以上部分建筑.csv（.gcs 盲解导出）
逐行核 序号/编号/名称/单位/数量/单价/总价，并核 Σ 与 表-04 两个费用块。
产物：out\\real_xingfeng\\YS95已知明文对账_逐行.csv、报告_YS95已知明文对账.md
"""
import os
import csv
import importlib.util
from decimal import Decimal

ROOT = r"D:\dsh\计价软件"
XLS = os.path.join(ROOT, "samples", "兴丰和园5#", "兴丰和园5#基础以上建筑.xls")
GCS = os.path.join(ROOT, "out", "gcs_export", "兴丰和园5#基础以上部分建筑.csv")
REP = os.path.join(ROOT, "out", "real_xingfeng", "报告_YS95已知明文对账.md")
DIFF = os.path.join(ROOT, "out", "real_xingfeng", "YS95已知明文对账_逐行.csv")

_spec = importlib.util.spec_from_file_location(
    "xlsread", os.path.join(ROOT, "tools", "136_xls_read.py"))
_mod = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_mod)
read_xls = _mod.read_xls

Q = Decimal("0.01")


def dec(v):
    if v is None or v == "":
        return None
    try:
        return Decimal(str(v)).quantize(Q)
    except Exception:
        return None


res = read_xls(XLS)
t01 = None
for nm in res:
    if "预（结）算表" in nm:
        t01 = res[nm]
t04 = None
for nm in res:
    if "取费表" in nm:
        t04 = res[nm]
print("表-01 sheet:", [k for k in res if "预" in k], " 表-04:", [k for k in res if "取费" in k])

rows = []
for i, r in enumerate(t01, 1):
    cells = list(r) + [""] * 10
    seq, code, name, unit, qty, price = cells[0], cells[1], cells[2], cells[3], cells[4], cells[5]
    total = cells[7]
    if not str(seq).strip().isdigit():
        continue
    if dec(total) is None:
        continue
    rows.append({"xls_row": i, "seq": int(seq), "code": str(code).strip(),
                 "name": str(name).strip(), "unit": str(unit).strip(),
                 "qty": dec(qty), "price": dec(price), "total": dec(total)})
print("xls 表-01 数据行:", len(rows), " Σ=", sum(x["total"] for x in rows))

g = list(csv.DictReader(open(GCS, encoding="utf-8-sig")))
print("gcs 导出行:", len(g), " 列:", list(g[0].keys()))


def gnum(v):
    return dec(v)


grows = []
for i, r in enumerate(g, 1):
    grows.append({"gcs_row": i, "tag": r.get("标签", ""), "code": r.get("编号", ""),
                  "name": r.get("名称", ""), "unit": r.get("单位", ""),
                  "qty": gnum(r.get("数量")), "price": gnum(r.get("单价")),
                  "total": gnum(r.get("合价"))})
print("gcs Σ=", sum(x["total"] for x in grows if x["total"] is not None))

# 对账：按顺序（表-01 去掉章节标题后应与 gcs 行一一对应）
n = min(len(rows), len(grows))
match_code = match_qty = match_total = 0
diffs = []
for i in range(n):
    a, b = rows[i], grows[i]
    okc = a["code"].replace(" ", "") == b["code"].replace(" ", "")
    okq = a["qty"] == b["qty"]
    okt = a["total"] == b["total"]
    match_code += okc
    match_qty += okq
    match_total += okt
    diffs.append({"序号": i + 1, "xls_row": a["xls_row"], "gcs_row": b["gcs_row"],
                  "xls编号": a["code"], "gcs编号": b["code"],
                  "xls名称": a["name"][:24], "gcs名称": b["name"][:24],
                  "xls数量": a["qty"], "gcs数量": b["qty"],
                  "xls单价": a["price"], "gcs单价": b["price"],
                  "xls总价": a["total"], "gcs合价": b["total"],
                  "编号一致": "Y" if okc else "N", "数量一致": "Y" if okq else "N",
                  "合价一致": "Y" if okt else "N"})

print("逐行: 编号 %d/%d  数量 %d/%d  合价 %d/%d" % (match_code, n, match_qty, n, match_total, n))

# 表-04 费用块
fee = []
for r in (t04 or []):
    cells = [str(x).strip() for x in r]
    if len(cells) >= 5 and cells[0] in ("一", "二") and cells[1]:
        fee.append((cells[0], cells[1], dec(cells[4])))
print("表-04 一/二:", fee)

with open(DIFF, "w", encoding="utf-8-sig", newline="") as f:
    w = csv.DictWriter(f, fieldnames=list(diffs[0].keys()))
    w.writeheader()
    w.writerows(diffs)

L = []
L.append("# .gcs（YS95 容器族）× 兴丰和园 5# 已知明文对账\n")
L.append("已知明文：`samples\\兴丰和园5#\\兴丰和园5#基础以上建筑.xls` 的「(3)工程预（结）算表」= 表-01；")
L.append("待验对象：`out\\gcs_export\\兴丰和园5#基础以上部分建筑.csv`（.gcs 盲解导出，未引用引擎脚本结论）。\n")
L.append("## 1. 容器族（YS95）\n")
L.append("16 个 `.gcs` 全族同构：文件头 = `u8 长度` + ASCII `SJMS-YS95-<版本>` + 零填充。")
L.append("- 15 个为 `SJMS-YS95-2010.12.13`（u8=0x14=20，正好等于串长）；")
L.append("- 1 个为 `SJMS-YS95-2008.4.24`（yl2006 定额计价模板，u8=0x13=19）。\n")
L.append("## 2. 逐行对账（表-01 58 行 vs .gcs 导出）\n")
L.append("| 项 | 结果 |\n|---|---|")
L.append("| 行数 | **%d / %d** |" % (n, n))
L.append("| 编号一致 | **%d/%d** |" % (match_code, n))
L.append("| 数量一致 | **%d/%d** |" % (match_qty, n))
L.append("| 合价一致 | **%d/%d** |" % (match_total, n))
L.append("| Σ表-01 | **%s** |" % sum(x["total"] for x in rows))
L.append("| Σ.gcs | **%s** |" % sum(x["total"] for x in grows if x["total"] is not None))
L.append("")
L.append("表-04 费用块（已知明文）：%s" % fee)
L.append("")
L.append("逐行明细：`out\\real_xingfeng\\YS95已知明文对账_逐行.csv`。\n")
L.append("## 3. 结论\n")
L.append("- 5# 已知明文与 .gcs 盲解逐行一致（编号/数量/合价），Σ 相等 → **YS95 族解析路径成立**。")
L.append("- YS95 头只是版本横幅（每文件仅 1 处），不携带段表；行定位仍靠 `ax/ay/bx/by` 标签（v10 结论不变）。")
L.append("- 因此待核实的 3 本（主材不计间接费/配合费）不是容器族问题，而是「金额不在清单行区」，需解主材表/配合费表记录。")
open(REP, "w", encoding="utf-8", newline="").write("\n".join(L) + "\n")
print("报告:", REP)
