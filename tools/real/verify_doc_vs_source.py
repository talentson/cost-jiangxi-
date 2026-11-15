# -*- coding: utf-8 -*-
"""逐行核《评审_审核书总造价混口径_初稿.md》的 13 行金额：
直接从原件 xlsx（结算审核版 表-04）读「分部分项/措施/规费/税金/工程总造价」，
重算 = 税基+税金，差额 = 重算−表列，再与初稿表格逐行比对；有出入打印并退出码 2。
"""
import os, re, glob
from decimal import Decimal

from openpyxl import load_workbook

ROOT = r"D:\dsh\计价软件"
SETTLE = os.path.join(ROOT, "samples", "白改黑", "高新区航空小镇基础设施一期工程（结算审核）",
                      "白改黑道路及梧桐大道附属")
DOC = os.path.join(ROOT, "out", "real", "评审_审核书总造价混口径_初稿.md")
Q = Decimal("0.01")


def num(v):
    if v is None:
        return None
    s = str(v).strip().replace(",", "").replace(" ", "")
    if re.fullmatch(r"-?\d+(\.\d+)?", s):
        return Decimal(s).quantize(Q)
    return None


def sheet(wb, kw):
    for sn in wb.sheetnames:
        if kw in sn:
            return wb[sn]
    return None


def read_t04(path):
    wb = load_workbook(path, data_only=True)
    ws = sheet(wb, "表-04")
    out = {}
    for row in ws.iter_rows(values_only=True):
        c = ["" if v is None else str(v).strip() for v in row]
        name = c[1] if len(c) > 1 else ""
        amt = num(c[4]) if len(c) > 4 else None
        if name in ("分部分项工程量清单计价合计", "措施项目合计", "其他项目清单计价合计",
                    "规费", "税金", "工程总造价"):
            out[name] = amt
    return out


# 1) 原件
rows = []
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
    v = read_t04(xp)
    A, B, O = v.get("分部分项工程量清单计价合计"), v.get("措施项目合计"), v.get("其他项目清单计价合计") or Decimal("0")
    C, D, E = v.get("规费"), v.get("税金"), v.get("工程总造价")
    if None in (A, B, C, D, E):
        print("!! %s 表-04 有缺项: %s" % (d, v)); continue
    base = (A + B + O + C).quantize(Q)
    tax = (base * Decimal("0.09")).quantize(Q)
    recompute = (base + tax).quantize(Q)
    rows.append({"road": d, "A": A, "B": B, "O": O, "C": C, "base": base,
                 "D_src": D, "tax9": tax, "E": E, "recompute": recompute,
                 "diff": (recompute - E).quantize(Q),
                 "ratio": (E / base).quantize(Decimal("0.0000001"))})

print("== 原件直读（结算审核版 表-04）")
for r in rows:
    print("  %-6s 总造价=%12s 税基=%12s 表内税=%11s 按9%%税=%11s 重算=%12s 差额=%10s E/税基=%s"
          % (r["road"], r["E"], r["base"], r["D_src"], r["tax9"], r["recompute"], r["diff"], r["ratio"]))

# 2) 文档表格
txt = open(DOC, encoding="utf-8").read()
doc = {}
for m in re.finditer(r"^\|\s*([^\|]+?)\s*\|\s*([\d,]+\.\d{2})\s*\|\s*([\d,]+\.\d{2})\s*\|\s*([\d,]+\.\d{2})\s*\|\s*$",
                     txt, re.M):
    name = m.group(1).strip()
    if name in ("单位工程", "**合计**"):
        continue
    doc[name] = (Decimal(m.group(2).replace(",", "")).quantize(Q),
                 Decimal(m.group(3).replace(",", "")).quantize(Q),
                 Decimal(m.group(4).replace(",", "")).quantize(Q))
print("")
print("== 文档表格解析到", len(doc), "行")

# 3) 比对
bad = 0
for r in rows:
    if r["road"] not in doc:
        print("  !! 文档缺行:", r["road"]); bad += 1; continue
    dE, dR, dD = doc[r["road"]]
    okE = dE == r["E"]
    okR = dR == r["recompute"]
    okD = dD == r["diff"]
    if not (okE and okR and okD):
        bad += 1
        print("  !! 不一致 %-6s 表列 %s/%s 重算 %s/%s 差额 %s/%s"
              % (r["road"], dE, r["E"], dR, r["recompute"], dD, r["diff"]))
print("")
print("逐行比对不一致:", bad, "/", len(rows))

# 4) 合计
TE = sum((r["E"] for r in rows), Decimal("0")).quantize(Q)
TR = sum((r["recompute"] for r in rows), Decimal("0")).quantize(Q)
print("原件合计：表列总造价 %s / 按9%%重算 %s / 差额 %s" % (TE, TR, (TR - TE).quantize(Q)))
print("文档合计行:", "113,534,078.10 / 120,141,881.59 / 6,607,803.49")
print("合计一致:", TE == Decimal("113534078.10") and TR == Decimal("120141881.59")
      and (TR - TE) == Decimal("6607803.49"))
print("E/税基 唯一值:", sorted(set(str(r["ratio"]) for r in rows)))
print("表内税 vs 税基×9% 逐本一致:",
      all(abs(r["D_src"] - r["tax9"]) <= Decimal("0.01") for r in rows))

# 5) 第三条路径：13 本 project.db 的最新 fee_result 与「按表内 9% 重算」逐本一致
#    注意：每库只取最新一条（合盛路库内有多条历史重跑记录，累加会重复计算）；
#         「白改黑-项目级」是项目汇总工程，无清单、无 fee_result，不参与核算。
import sqlite3
PDB = os.path.join(ROOT, "out", "projects", "real")
bad2 = 0
fee_total = Decimal("0")
print("")
print("== 直价落库（每库取最新一条 fee_result，双值核对）")
# 2026-11-11 更正：引擎按「下浮前/下浮后」双值改造后，fee_result.total = **下浮后**（=表-04），
# 下浮前另存一列。本脚本原先拿 total 去比「下浮前重算」，会全 13 本误报不一致。
# 现在两条都比：total ↔ 重算×0.945（下浮后）；「下浮前总造价」列 ↔ 重算（下浮前）。
for r in rows:
    db = os.path.join(PDB, "白改黑-" + r["road"], "project.db")
    if not os.path.exists(db):
        print("  !! 缺库:", r["road"]); bad2 += 1; continue
    con = sqlite3.connect("file:%s?mode=ro" % db.replace("\\", "/"), uri=True)
    cols = [c[1] for c in con.execute("pragma table_info(fee_result)")]
    sel = "total" + (", 下浮前总造价" if "下浮前总造价" in cols else "")
    last = con.execute("select %s from fee_result order by id desc limit 1" % sel).fetchone()
    cnt = con.execute("select count(*) from fee_result").fetchone()[0]
    con.close()
    if last is None:
        print("  !! 无 fee_result:", r["road"]); bad2 += 1; continue
    t = Decimal(str(last[0])).quantize(Q)
    pre = Decimal(str(last[1])).quantize(Q) if len(last) > 1 and last[1] is not None else None
    fee_total += t
    want_post = (r["recompute"] * Decimal("0.945")).quantize(Q)
    ok_post = (abs(t - want_post) <= Decimal("0.02"))
    ok_pre = (pre is not None and abs(pre - r["recompute"]) <= Decimal("0.02"))
    if ok_post and (ok_pre or pre is None):
        print("  %-6s total(下浮后)=%12s (=重算×0.945) 下浮前=%s 库内%d条"
              % (r["road"], t, pre if pre is not None else "-", cnt))
    else:
        bad2 += 1
        print("  !! 不一致 %-6s total=%s 期望(重算×0.945)=%s 下浮前列=%s 期望=%s（库内%d条）"
              % (r["road"], t, want_post, pre, r["recompute"], cnt))
fee_total = fee_total.quantize(Q)
print("13 本 fee_result(下浮后) 合计: %s  期望 113534078.10  一致: %s"
      % (fee_total, fee_total == Decimal("113534078.10")))
if fee_total != Decimal("113534078.10"):
    bad2 += 1
print("直价落库不一致:", bad2, "/", len(rows))
# ---- G8 结论强度机检（表述层，不改金额判定）----
print("")
print("== G8 结论强度机检 ==")
bad3 = 0
try:
    import os as _os
    import sys as _sys
    _sys.path.insert(0, _os.path.dirname(_os.path.abspath(__file__)))
    import conclusion_strength as _cs
    _docs = [
        ("out\\交付\\2026-11-10_白改黑审核书计价格式缺陷\\更正说明_下浮系数0945_20261110.md", True),
        ("out\\交付\\2026-11-10_白改黑审核书计价格式缺陷\\补充说明_取费依据的跨版本可发现性_20261110.md", True),
        # 过程稿本来就写错了，只要求它「被识别为不通过」，不要求它通过
        ("out\\交付\\2026-11-10_白改黑审核书计价格式缺陷\\审核书计价格式缺陷说明_白改黑_定稿_20261110.md", False),
    ]
    _root = _os.path.dirname(_os.path.dirname(_os.path.dirname(_os.path.abspath(__file__))))
    for _rel, _must_pass in _docs:
        _p = _os.path.join(_root, _rel)
        if not _os.path.isfile(_p):
            print("  -- 跳过（不存在）：%s" % _rel)
            continue
        _r = _cs.check_file(_p)
        _fl = _cs.flags(_r)
        if _must_pass:
            _ok = _r["通过"]
            print("  %-6s %-28s 混用%d 待复核%d 确认点%s 边界%s"
                  % ("PASS" if _ok else "FAIL", _os.path.basename(_p)[:28],
                     _r["混用数"], _r["待复核数"],
                     "有" if _r["有确认点"] else "无", "有" if _r["有边界声明"] else "无"))
            if not _ok:
                bad3 += 1
                for _f in _fl:
                    print("      " + _f)
        else:
            # 过程稿：必须被判「不通过」，否则说明检查器失灵
            _caught = not _r["通过"]
            print("  %-6s %-28s 过程稿被判不通过：%s" % ("PASS" if _caught else "FAIL",
                                                    _os.path.basename(_p)[:28], _caught))
            if not _caught:
                bad3 += 1
except Exception as _e:  # noqa: BLE001
    print("  !! G8 未执行：%r" % (_e,))
    bad3 += 1
print("G8 不一致:", bad3)

print("")
print("RESULT:", "PASS" if not bad and not bad2 and not bad3 else "FAIL")
raise SystemExit(2 if (bad or bad2 or bad3) else 0)
