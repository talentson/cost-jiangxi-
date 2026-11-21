# -*- coding: utf-8 -*-
"""从源件 .xls 直读「真价基准」锚点（独立于引擎，用来给基准数字打指纹）。

2026-11-19 Chief 定：`90,191.32` 是「定额基价口径」，源件 `355,564.14` 才是真价基准，
两组各自指纹、**不许混比**。本模块只负责**从源件读**，不经过引擎任何代码。

锚点（Chief 10:45:20 逐单元格核过，我这边独立再读一遍）：
  表-04  价差 126,472.75 ｜ 五 税金 11,735.12 ｜ 投标报价合计 355,564.14
  表-13  2 税金 费率 3.413% ｜ 金额 11,735.12
  附表-03 综合工日 1,439.685 工日 ｜ 定额价 23.5 ｜ 市场价 60 ｜ 价差 36.5 ｜ 合价 52,548.52
  附表-03 合计 126,472.75
"""
from __future__ import annotations

import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
WS = os.path.dirname(os.path.dirname(HERE))
SRC = os.path.join(WS, "samples", "nas_工程样本", "建筑工程.xls")

if os.path.join(WS, "tools", "import_") not in sys.path:
    sys.path.insert(0, os.path.join(WS, "tools", "import_"))
import gbq_xls  # noqa: E402


def load() -> dict:
    wb = gbq_xls.read_workbook(SRC)
    return {s["name"]: s["cells"] for s in wb["sheets"]}


def num(v):
    """把单元格取成数：源件里有的金额是**字符串**（`'355564.14'`、`'3.413'`），
    只认 int/float 会把它们全漏掉——第一版就是这样丢了投标报价合计。"""
    if isinstance(v, bool) or v is None:
        return None
    if isinstance(v, (int, float)):
        return float(v)
    if isinstance(v, str):
        s = v.strip().replace(",", "")
        try:
            return float(s)
        except ValueError:
            return None
    return None


def row_of(cells: dict, label: str, col: int | None = None, contains: bool = False,
           need_number: bool = True):
    """返回第一个匹配行 (行号, 该行全部单元格)。

    第一版两个坑，都是「判据咬错对象」：
      ① 只查第 0 列 —— 源件里标签不在第 0 列（表-13「税金」在第 1 列、
         附表-03「综合工日」在第 2 列），三张表全抽不到。
      ② `contains` 先命中**标题行** —— 表-13 第 1 行是
         「规费、税金项目清单与计价表」，含「税金」；抽到标题行后整行无数字，返回 None。
         修法：要求该行**至少有一个数值**（need_number），标题行自然被排除。
    """
    if not cells:
        return None, None
    maxc = max(cc for _, cc in cells)
    rows = sorted({r for r, _ in cells})
    for r in rows:
        row = {c: cells.get((r, c)) for c in range(0, maxc + 1)}
        if need_number and not any(num(v) is not None for v in row.values()):
            continue
        cols = [col] if col is not None else range(0, maxc + 1)
        for c in cols:
            v = row.get(c)
            s = "" if v is None else str(v)
            if (label in s) if contains else (s.strip() == label):
                return r, row
    return None, None


def last_number(row: dict):
    nums = [num(v) for v in row.values()]
    nums = [x for x in nums if x is not None]
    return nums[-1] if nums else None


def extract() -> dict:
    sh = load()
    out = {}

    # 表-04（表名可能带前后缀，按包含匹配）
    t04 = next((n for n in sh if n.startswith("表-04")), None)
    if t04:
        c = sh[t04]
        r, row = row_of(c, "价差", contains=True)
        out["表-04｜价差"] = last_number(row) if row else None
        r2, row2 = row_of(c, "税金", contains=True)
        out["表-04｜税金"] = last_number(row2) if row2 else None
        r3, row3 = row_of(c, "投标报价合计", contains=True)
        out["表-04｜投标报价合计"] = last_number(row3) if row3 else None

    # 表-13
    t13 = next((n for n in sh if n.startswith("表-13")), None)
    if t13:
        c = sh[t13]
        r, row = row_of(c, "税金", contains=True)
        if row:
            nums = [num(v) for v in row.values()]
            nums = [x for x in nums if x is not None]
            out["表-13｜税金"] = nums[-1] if nums else None
            cand = [num(v) for v in row.values()]
            pct = [x for x in cand if x is not None and 0.1 <= x <= 30 and x != int(x)]
            out["表-13｜税率"] = pct[0] if pct else None

    # 附表-03
    a03 = next((n for n in sh if n.startswith("附表-03")), None)
    if a03:
        c = sh[a03]
        # 先找表头行，按列名定位（不按序号取数——第一版把序号 1.0 与
        # 定额编号 '0000010'→10.0 都当成数了）
        hdr_r, hdr = row_of(c, "定额价", contains=True, need_number=False)
        colmap = {}
        if hdr:
            for cc, v in hdr.items():
                t = "" if v is None else str(v).strip()
                if t in ("数量", "定额价", "市场价", "价格差", "合价"):
                    colmap[t] = cc
        r, row = row_of(c, "综合工日", contains=True)
        if row:
            out["附表-03｜综合工日"] = {k: c.get((r, cc)) for k, cc in colmap.items()}
        # 合计行：第 2 列写「合 计/合   计」
        for k in sorted({kk for kk, _ in c}):
            v = c.get((k, 2))
            if v is not None and "合" in str(v) and "计" in str(v):
                rowr = {cc: c.get((k, cc)) for cc in range(0, 11)}
                out["附表-03｜合计"] = last_number(rowr)

    return out


def main() -> int:
    print("源件 %s" % SRC)
    print("=" * 62)
    d = extract()
    for k in sorted(d):
        print("  %-22s %s" % (k, d[k]))
    print()
    # 自校验：两处独立给出的同一个数必须相等
    a = d.get("表-04｜价差")
    b = d.get("附表-03｜合计")
    c = d.get("表-04｜税金")
    e = d.get("表-13｜税金")
    ok1 = (a is not None and b is not None and abs(float(a) - float(b)) < 0.005)
    ok2 = (c is not None and e is not None and abs(float(c) - float(e)) < 0.005)
    print("[%s] 表-04 价差 == 附表-03 合计（%s vs %s）" % ("OK  " if ok1 else "FAIL", a, b))
    print("[%s] 表-04 税金 == 表-13 税金（%s vs %s）" % ("OK  " if ok2 else "FAIL", c, e))
    tot = d.get("表-04｜投标报价合计")
    print("[%s] 投标报价合计存在（%s）" % ("OK  " if tot else "FAIL", tot))
    return 0 if (ok1 and ok2 and tot) else 1


if __name__ == "__main__":
    raise SystemExit(main())
