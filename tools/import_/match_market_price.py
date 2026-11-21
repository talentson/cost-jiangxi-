# -*- coding: utf-8 -*-
"""附表-03 主要材料及价差汇总表 → 信息价匹配合计（数据侧接口）

背景
----
引擎 price_diff.py 只做纯计算（市场价由调用方传入）。市场价从
out\\信息价\\info_price.sqlite 取，本脚本就是那个「调用方」的取价规则实现。

匹配键（五要素，缺一会撞价）
    name + spec + unit + period + city
    附表-03 的「名称」列本身是 `名称|规格` 形式（如 `三级钢筋|Φ20以内`、`柴油|0#`），
    所以先按 `|` 拆成 name / spec，再拿 name 去库里匹配、用 spec 与 unit 收窄。

三种结果，不许静默 0
    matched        命中，且单位一致
    unit_mismatch  同名但单位口径不同 → 待询价，**不做任何自动换算**（千块→块 这类换算等于把未知口径当确定）
spec_mismatch  单位一致但规格未命中 → 待询价，**不退回第一条**（多孔砖就是这么错配到 6.00 的）
    no_price       该期该品目一行都没有 → 无同期信息价

用法
----
    python tools/import_/match_market_price.py --period 2021-04 --city 南昌
    python tools/import_/match_market_price.py --period 2021-04 --csv out/....csv
"""
from __future__ import annotations

import argparse
import csv
import sqlite3
import sys
from pathlib import Path

SYS = Path(r"D:\dsh\计价软件\tools\import_")
if str(SYS) not in sys.path:
    sys.path.insert(0, str(SYS))

XLS = Path(r"D:\dsh\计价软件\samples\nas_工程样本\建筑工程.xls")
IPDB = Path(r"D:\dsh\计价软件\out\信息价\info_price.sqlite")
SHEET = "附表-03"


def read_table03():
    """返回 [({序号,编号,名称,单位,数量,定额价,市场价,价格差,合价})]；只取有数值的材料行。"""
    import gbq_xls

    wb = gbq_xls.read_workbook(str(XLS))
    for s in wb["sheets"]:
        if SHEET in str(s.get("name", "")):
            cells = s["cells"]
            break
    else:
        raise SystemExit("找不到表页 %s" % SHEET)

    def row_text(r):
        out = []
        for c in range(11):
            v = cells.get((r, c), "")
            out.append("" if v is None else str(v).strip())
        return out

    rows = []
    for r in range(0, 80):
        t = row_text(r)
        if not t[0].replace(".0", "").isdigit():
            continue
        # 列位：0 序号 1 定额编号 2 名称 4 单位 5 数量 6 定额价 8 市场价 9 价格差 10 合价
        try:
            qty = float(t[5]); base = float(t[6])
        except (ValueError, IndexError):
            continue
        name, _, spec = t[2].partition("|")
        rows.append({"序号": t[0].replace(".0", ""), "定额编号": t[1],
                     "名称": name, "规格": spec, "原名称": t[2],
                     "单位": t[4], "数量": qty, "定额价": base,
                     "源件市场价": t[8], "源件合价": t[10]})
    return rows


def _norm_name(s):
    for a, b in (("（", "("), ("）", ")"), ("　", ""), (" ", "")):
        s = (s or "").replace(a, b)
    return s


def match_one(db, item, period, city):
    q = """select name, spec, unit, price, city from info_price
           where period=? and usable=1 and name like ?
           order by (city=?) desc, price limit 40"""
    cands = db.execute(q, (period, "%" + item["名称"] + "%", city)).fetchall()
    if not cands:
        return None, "no_price", []
    # ① 单位口径：不同单位直接拒绝，不做任何自动换算（千块→块 这类换算等于把未知口径当确定）
    same_unit = [c for c in cands if c[2] == item["单位"]]
    if not same_unit:
        return None, "unit_mismatch", cands
    # ①' 名称口径：like 只用来取候选，判定必须同名（归一后完全相等）
    #     否则「多孔砖」会被「承重粘土多孔砖」顶掉，得出 331.80 → 6.00 这种荒唐匹配
    exact = [c for c in same_unit if _norm_name(c[0]) == _norm_name(item["名称"])]
    if not exact:
        return None, "name_mismatch", same_unit
    same_unit = exact
    # ② 规格口径：给了规格就必须命中，不再"退回第一条"
    if item["规格"]:
        spec_hit = [c for c in same_unit if item["规格"] in (c[1] or "")]
        if not spec_hit:
            return None, "spec_mismatch", same_unit
        return spec_hit[0][3], "matched", spec_hit
    return same_unit[0][3], "matched", same_unit


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--period", default="2021-04")
    ap.add_argument("--city", default="南昌")
    ap.add_argument("--csv", default="")
    a = ap.parse_args(argv)

    items = read_table03()
    db = sqlite3.connect("file:%s?mode=ro" % IPDB.as_posix(), uri=True)
    print("附表-03 材料行 %d 条 ｜ 目标期 %s ｜ 城市 %s" % (len(items), a.period, a.city))
    print("%-4s %-16s %-6s %-8s %10s %10s %8s %s" % ("序", "名称", "单位", "状态", "定额价", "市场价", "价差", "候选"))
    cnt = {"matched": 0, "unit_mismatch": 0, "name_mismatch": 0, "spec_mismatch": 0, "no_price": 0}
    out = []
    for it in items:
        price, st, cands = match_one(db, it, a.period, a.city)
        cnt[st] += 1
        diff = "" if price is None else round(price - it["定额价"], 2)
        print("%-4s %-16s %-6s %-8s %10.2f %10s %8s %s" % (
            it["序号"], it["名称"][:14], it["单位"], st, it["定额价"],
            "-" if price is None else "%.2f" % price, diff,
            "%d 候选" % len(cands) if cands else ""))
        out.append({**{k: it[k] for k in ("序号", "定额编号", "名称", "规格", "单位", "数量", "定额价")},
                    "市场价": price, "价差": diff, "匹配状态": st, "候选数": len(cands)})
    print("\n合计 matched %d ｜ name_mismatch %d ｜ unit_mismatch %d ｜ spec_mismatch %d ｜ no_price %d" % (cnt["matched"], cnt["name_mismatch"], cnt["unit_mismatch"], cnt["spec_mismatch"], cnt["no_price"]))
    if a.csv:
        p = Path(a.csv); p.parent.mkdir(parents=True, exist_ok=True)
        with p.open("w", encoding="utf-8-sig", newline="") as f:
            w = csv.DictWriter(f, fieldnames=list(out[0].keys())); w.writeheader(); w.writerows(out)
        print("→ %s" % p)
    print("判据：只有 matched 参与求和；unit_mismatch / spec_mismatch / no_price 一律记「待询价」")
    return 0


if __name__ == "__main__":
    sys.exit(main())
