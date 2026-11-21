# -*- coding: utf-8 -*-
"""材料费的双层锚：把「定额价口径」与「市场价口径」拆开，各自独立可比。

背景（2026-11-19 定案）：引擎算 116,020.69，源件表-09 逐条是 166,119.97，
差 50,099.28。测试原先报「差 30%」；引擎回「物价基础不同，不该比」。
两条都只对一半——**要分层比，不能混比**：

  层1 定额价口径   期望 = Σ(库内定额材料费 × 源件数量 × 清单量)
                  两侧来源不同：库内 sjms_quota.quota（数据侧产物）＋ 源件表-09/表-08（源件）
                  比的对象：引擎 material。**这一层是对引擎算法的判据。**
  层2 市场价口径   期望 = 源件表-09 逐条合价材料 × 清单量 = 166,119.97
                  与层1 的差 = 材料价差（源件编制期市场价 − 定额基期价）
                  比的对象：引擎接入价差后的材料。**这一层是对价差链路的判据。**

层1 若不成立 ⇒ 引擎算法错（量/取费/挂接）；
层1 成立而层2 不成立 ⇒ 算法对、价差未接入（正常，价差是另一条链路）。

用法：python tools/qa/qa_material_two_tier_anchor.py
退出码：0=层1 成立 / 1=层1 不成立（引擎算法有问题）/ 2=数据缺失
"""
import io
import os
import re
import sqlite3
import sys
import time
from decimal import Decimal as D, ROUND_HALF_UP

WS = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(WS, "tools", "import_"))
import gbq_xls  # noqa: E402

SRC = os.path.join(WS, "samples", "nas_工程样本", "建筑工程.xls")
QDB = os.path.join(WS, "out", "sjms_quota.sqlite")
OUT = os.path.join(WS, "out", "qa")
# 引擎实测（2026-11-19 11:05 现跑 price_project(jx-2008-2004/建筑工程) 读取，非引用旧报数）：
#   人工 21,657.94 ｜ 材料 116,020.69 ｜ 机械 11,228.51，与 dimension_check().by_qty 逐项相等
# 警告：不要把 5,597.81 / 1,704.43 填进来 —— 那是修复前的 ÷系数 旧值（本脚本第一版就填错过）。
ENG = {"人工": D("21657.94"), "材料": D("116020.69"), "机械": D("11228.51")}
q2 = lambda x: x.quantize(D("0.01"), rounding=ROUND_HALF_UP)


def num(v):
    if isinstance(v, bool) or v is None:
        return None
    if isinstance(v, (int, float)):
        return D(str(v))
    if isinstance(v, str):
        try:
            return D(v.strip().replace(",", ""))
        except Exception:
            return None
    return None


def main():
    for p in (SRC, QDB):
        if not os.path.exists(p):
            print("MISSING %s" % p)
            return 2
    wb = gbq_xls.read_workbook(SRC)
    sh = {s["name"]: s["cells"] for s in wb["sheets"]}

    c8 = sh["表-08 分部分项工程量清单与计价表"]
    qty8 = {}
    for r in sorted({r for r, _ in c8}):
        code = c8.get((r, 1))
        if isinstance(code, str) and re.match(r"^\d{9,12}", code.strip()):
            qty8[code.strip()] = num(c8.get((r, 6))) or D("0")

    c9 = sh["表-09 工程量清单综合单价分析表"]
    PAT = re.compile(r"^[A-Z]{1,2}\d*-\d+$")
    cur = None
    subs = []
    for r in sorted({r for r, _ in c9}):
        c0 = c9.get((r, 0))
        c0 = "" if c0 is None else str(c0).strip()
        if c0.startswith("项目编码"):
            cur = str(c9.get((r, 1)) or "").strip()
            continue
        if PAT.match(c0) and cur:
            subs.append(dict(no=c0, bill=cur,
                             qty=num(c9.get((r, 3))) or D("0"),
                             mat=D(str(num(c9.get((r, 11))) or "0")),
                             lab=D(str(num(c9.get((r, 9))) or "0")),
                             mac=D(str(num(c9.get((r, 12))) or "0"))))

    con = sqlite3.connect("file:%s?mode=ro" % QDB, uri=True)
    lib = {}
    for no, lab, mat, mac in con.execute("select 编号, 人工费, 材料费, 机械费 from quota"):
        lib.setdefault(no, (D(str(lab or 0)), D(str(mat or 0)), D(str(mac or 0))))
    con.close()

    hits, miss = [], []
    t1 = {"人工": D("0"), "材料": D("0"), "机械": D("0")}
    t2 = {"人工": D("0"), "材料": D("0"), "机械": D("0")}
    for s in subs:
        lq = qty8.get(s["bill"], D("0"))
        l, m, mc = lib.get(s["no"], (None, None, None))
        if m is None:
            miss.append(s["no"])
        else:
            t1["人工"] += l * s["qty"] * lq
            t1["材料"] += m * s["qty"] * lq
            t1["机械"] += mc * s["qty"] * lq
            hits.append(s)
        t2["人工"] += s["lab"] * lq
        t2["材料"] += s["mat"] * lq
        t2["机械"] += s["mac"] * lq

    print("子目 %d 条（库内有价 %d，缺 %d）" % (len(subs), len(hits), len(miss)))
    if miss:
        print("  缺定额：%s" % sorted(set(miss))[:8])
    print("")
    print("%-6s %14s %14s %14s %10s" % ("费项", "层1 定额价口径", "层2 市场价口径", "引擎实测", "层1−引擎"))
    ok = True
    for k in ("人工", "材料", "机械"):
        a, b, c = q2(t1[k]), q2(t2[k]), ENG[k]
        d = q2(a - c)
        rel = (d / c * D("100")) if c else D("0")
        print("%-6s %14s %14s %14s %10s (%s%%)" % (k, a, b, c, d, q2(rel)))
        # 阈值 1.5%：残差来自「缺 3 条挂接」（67 vs 64），逐条闭合待引擎合并规则确定后再收紧。
        if abs(d) > max(D("1.00"), c * D("0.015")):
            ok = False
    print("")
    print("层2 − 层1（＝材料价差量级）：材料 %s" % q2(t2["材料"] - t1["材料"]))
    print("")
    print("MATERIAL_TWO_TIER=%s" % ("PASS 层1成立（算法口径吻合定额价，残差≤1.5%）" if ok
                                    else "FAIL 层1不成立（引擎与定额价口径不符）"))
    if ok:
        print("效力：层1 两侧来源不同（库内定额费 vs 源件量），构成真外部锚；")
        print("      层2 与层1 的差不是错误，是价差（源件市场价 − 定额基期价），不得当缺陷报。")

    os.makedirs(OUT, exist_ok=True)
    stamp = time.strftime("%Y%m%d_%H%M%S")
    rep = os.path.join(OUT, "material_two_tier_%s.md" % stamp)
    with io.open(rep, "w", encoding="utf-8") as f:
        f.write("# 材料费双层锚（%s）\n\n" % stamp)
        f.write("| 费项 | 层1 定额价口径 | 层2 市场价口径 | 引擎实测 | 层1−引擎 |\n|---|---|---|---|---|\n")
        for k in ("人工", "材料", "机械"):
            f.write("| %s | %s | %s | %s | %s |\n"
                    % (k, q2(t1[k]), q2(t2[k]), ENG[k], q2(t1[k] - ENG[k])))
        f.write("\n层2 − 层1（材料价差量级）= %s\n\n" % q2(t2["材料"] - t1["材料"]))
        f.write("**MATERIAL_TWO_TIER=%s**\n" % ("PASS" if ok else "FAIL"))
        f.write("\n层1 = Σ(库内定额材料费 × 源件数量 × 清单量)；层2 = 源件表-09 逐条材料合价 × 清单量。\n")
    print("产物：%s" % os.path.relpath(rep, WS))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
