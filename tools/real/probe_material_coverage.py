# -*- coding: utf-8 -*-
r"""材料价差可行性：表-09 全部材料明细 vs 附表-03 的 40 行主要材料。
表-09 每页 R012 起是「材料费明细」（c1 名称 c7 单位 c8 数量 c9 单价 c11 合价），
R014 附近有「材料费小计」。
问：附表-03 只覆盖主要材料，那么「全部材料合价」比「附表-03 合价」多多少？
只读。
"""
import datetime
import re
import sys
from pathlib import Path

WS = Path(r"D:\dsh\计价软件")
sys.path.insert(0, str(WS))
from tools.import_.gbq_xls import read_workbook, to_rows  # noqa: E402

XLS = WS / "samples" / "nas_工程样本" / "建筑工程.xls"


def num(v):
    try:
        return float(str(v).replace(",", ""))
    except (TypeError, ValueError):
        return None


def main() -> int:
    print(f"RUN_AT={datetime.datetime.now():%Y-%m-%d %H:%M:%S}")
    wb = read_workbook(str(XLS))
    sheets = {str(x["name"]).strip(): x for x in wb["sheets"]}

    # ---- 表-09 全部材料明细 ----
    s9 = sheets["表-09 工程量清单综合单价分析表"]
    rows, nr, nc = to_rows(s9["cells"])
    mats = []
    in_detail = False
    for r in range(nr):
        c0 = str(rows[r][0]).strip()
        c1 = str(rows[r][1]).strip()
        c2 = str(rows[r][2]).strip()
        if "主要材料名称" in c1:
            in_detail = True
            continue
        if "材料费小计" in c1:
            in_detail = False
            continue
        if not in_detail:
            continue
        name = c1
        qty = num(rows[r][8])
        price = num(rows[r][9])
        amt = num(rows[r][11])
        if not name or name.startswith("材"):
            continue
        if name in ("其他材料费",):
            mats.append({"name": name, "qty": qty, "price": price, "amt": amt, "other": True})
            continue
        mats.append({"name": name, "qty": qty, "price": price, "amt": amt, "other": False})

    real = [m for m in mats if not m["other"]]
    other = [m for m in mats if m["other"]]
    print(f"表-09 材料明细行 {len(mats)} 条：具体材料 {len(real)} ｜ 其他材料费 {len(other)}")
    tot_amt = sum(m["amt"] or 0 for m in real)
    tot_other = sum(m["amt"] or 0 for m in other)
    print(f"   具体材料合价合计 {tot_amt:,.2f} ｜ 其他材料费合计 {tot_other:,.2f}")

    # ---- 附表-03 ----
    s3 = sheets.get("附表-03 主要材料及价差汇总表")
    rows3, nr3, nc3 = to_rows(s3["cells"])
    a3 = []
    for r in range(nr3):
        no = str(rows3[r][1]).strip()
        nm = str(rows3[r][2]).strip()
        if not no or no == "定额编号" or not nm:
            continue
        q = num(rows3[r][5]); dq = num(rows3[r][6])
        mq = num(rows3[r][8]); dj = num(rows3[r][9]); hj = num(rows3[r][10])
        if q is None or mq is None:
            continue
        a3.append({"no": no, "name": nm, "qty": q, "d_price": dq,
                   "m_price": mq, "diff": dj, "amt": hj})
    print(f"附表-03 数据行 {len(a3)} 条 ｜ 合价合计 {sum(x['amt'] or 0 for x in a3):,.2f}")

    # ---- 名称对得上多少 ----
    n9 = {m["name"] for m in real}
    hit = [x for x in a3 if x["name"] in n9]
    print(f"\n附表-03 的名称能在表-09 明细里找到：{len(hit)}/{len(a3)} 条")
    miss = [x for x in a3 if x["name"] not in n9]
    for x in miss[:15]:
        print(f"   未匹配 {x['no']:<12}{x['name']}")

    print("\n=== 结论区间 ===")
    print(f"  表-09 具体材料合价（全部材料）  {tot_amt:,.2f}")
    print(f"  附表-03 合价（主要材料·价差）   {sum(x['amt'] or 0 for x in a3):,.2f}")
    print("  注：两者口径不同 —— 前者是「材料费总额」，后者是「材料价差额」，不能直接相减比大小")
    return 0


if __name__ == "__main__":
    sys.exit(main())
