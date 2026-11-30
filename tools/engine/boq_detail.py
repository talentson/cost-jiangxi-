# -*- coding: utf-8 -*-
"""从解析后的控制价/清单 xlsx 提取分部分项明细：编码/名称/特征/单位/工程量/综合单价/合价。

汇总为一张总表，并按工程分 sheet；只收 12 位编码行，剔除标题与分部行。
"""
from __future__ import annotations

import glob
import os
import re
import sys

sys.stdout.reconfigure(encoding="utf-8")
import openpyxl

ROOT = os.environ.get(
    "PRICING_ROOT",
    os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "out"))
BASE = os.path.join(ROOT, "造价资料采集-江西")
SRC = os.path.join(BASE, "03_解析")
OUT = os.path.join(BASE, "00_清单", "分部分项清单明细.xlsx")
CODE = re.compile(r"^\d{9,12}$")
COLS = ["工程", "页", "序号", "项目编码", "项目名称", "项目特征", "单位",
        "工程量", "综合单价", "合价"]


def header_map(row: list[str]) -> dict[str, int]:
    m = {}
    for i, c in enumerate(row):
        t = re.sub(r"\s+", "", str(c or ""))
        if "项目编码" in t:
            m["code"] = i
        elif "项目名称" in t:
            m["name"] = i
        elif "项目特征" in t:
            m["feat"] = i
        elif t.startswith("计量单"):
            m["unit"] = i
        elif "工程量" in t:
            m["qty"] = i
        elif "综合单价" in t:
            m["price"] = i
        elif "合价" in t:
            m["amount"] = i
        elif t == "序号":
            m["seq"] = i
    return m


def _num(v):
    try:
        return round(float(str(v).replace(",", "")), 3)
    except (TypeError, ValueError):
        return None


def extract(path: str) -> list[dict]:
    wb = openpyxl.load_workbook(path, read_only=True)
    project = os.path.basename(path).replace("_解析.xlsx", "")[:40]
    out = []
    for ws in wb.worksheets:
        rows = [list(r) for r in ws.iter_rows(values_only=True)]
        page, hmap = "", {}
        for i, r in enumerate(rows):
            cells = [("" if c is None else str(c)) for c in r]
            first = cells[0].strip() if cells else ""
            if first.startswith("第") and "页" in first:
                page = first
                continue
            if "项目编码" in "".join(cells):
                hmap = header_map(cells)
                # 两行表头：下一行给出「综合单价 / 合价」
                nxt = [("" if c is None else str(c)) for c in rows[i + 1]] if i + 1 < len(rows) else []
                for j, c in enumerate(nxt):
                    t = re.sub(r"\s+", "", c)
                    if t == "综合单价":
                        hmap["price"] = j
                    elif t == "合价":
                        hmap["amount"] = j
                continue
            if not hmap or "code" not in hmap:
                continue
            code = cells[hmap["code"]].strip() if hmap["code"] < len(cells) else ""
            if not CODE.match(code):
                continue
            get = lambda k: (cells[hmap[k]].strip() if k in hmap and hmap[k] < len(cells) else "")
            out.append({
                "工程": project, "页": page,
                "序号": get("seq"), "项目编码": code, "项目名称": get("name"),
                "项目特征": get("feat")[:40], "单位": get("unit"),
                "工程量": _num(get("qty")), "综合单价": _num(get("price")),
                "合价": _num(get("amount")),
            })
    wb.close()
    return out


AN_COLS = ["工程", "页", "序号", "定额编号", "名称", "单位", "数量", "定额价", "市场价", "价格差"]


def extract_analysis(path: str) -> list[dict]:
    """综合单价分析表：定额编号/名称/单位/数量/定额价/市场价/价格差。"""
    wb = openpyxl.load_workbook(path, read_only=True)
    project = os.path.basename(path).replace("_解析.xlsx", "")[:40]
    out = []
    for ws in wb.worksheets:
        rows = [list(r) for r in ws.iter_rows(values_only=True)]
        page, idx = "", {}
        for r in rows:
            cells = [("" if c is None else str(c)) for c in r]
            first = cells[0].strip() if cells else ""
            if first.startswith("第") and "页" in first:
                page = first
                continue
            if "定额编号" in "".join(cells):
                idx = {}
                for j, c in enumerate(cells):
                    t = re.sub(r"\s+", "", c)
                    for key, kw in (("no", "定额编号"), ("name", "名称"), ("unit", "单位"),
                                    ("qty", "数量"), ("base", "定额价"), ("market", "市场价"),
                                    ("diff", "价格差"), ("seq", "序号")):
                        if kw in t and key not in idx:
                            idx[key] = j
                continue
            if "no" not in idx or idx["no"] >= len(cells):
                continue
            no = cells[idx["no"]].strip()
            if not no or not re.match(r"^[A-Za-z0-9\-]{3,20}$", no):
                continue
            g = lambda k: (cells[idx[k]].strip() if k in idx and idx[k] < len(cells) else "")
            out.append({"工程": project, "页": page, "序号": g("seq"), "定额编号": no,
                        "名称": g("name")[:24], "单位": g("unit"),
                        "数量": _num(g("qty")), "定额价": _num(g("base")),
                        "市场价": _num(g("market")), "价格差": _num(g("diff"))})
    wb.close()
    return out


def main() -> int:
    files = sorted(glob.glob(os.path.join(SRC, "*_解析.xlsx")))
    all_rows = []
    by_project: dict[str, list] = {}
    for f in files:
        rows = extract(f)
        if not rows:
            continue
        by_project[os.path.basename(f).replace("_解析.xlsx", "")[:28]] = rows
        all_rows.extend(rows)
    from openpyxl import Workbook
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
    from tools.engine.cost_collect import _sheet
    wb = Workbook()
    wb.remove(wb.active)
    an_rows = []
    for f in files:
        an_rows.extend(extract_analysis(f))
    # 并入文本流兜底结果（无边框表格/单元格按行输出的 PDF）
    import json as _json
    tb = os.path.join(SRC, "text_boq.json")
    if os.path.isfile(tb):
        try:
            d = _json.load(open(tb, encoding="utf-8"))
        except Exception:
            d = {}
        seen = {(r["工程"][:12], r["项目编码"]) for r in all_rows}
        for r in d.get("items", []):
            key = (str(r.get("文件", ""))[:12], r.get("项目编码"))
            if key in seen or not r.get("项目编码"):
                continue
            seen.add(key)
            all_rows.append({"工程": str(r.get("文件", ""))[:40], "页": "第%s页" % r.get("页"),
                             "序号": "", "项目编码": r["项目编码"], "项目名称": r.get("项目名称", ""),
                             "项目特征": "", "单位": r.get("单位", ""),
                             "工程量": r.get("工程量"), "综合单价": None, "合价": None})
        seen_a = {(r["工程"][:12], r["定额编号"]) for r in an_rows}
        for r in d.get("analysis", []):
            key = (str(r.get("文件", ""))[:12], r.get("定额编号"))
            if key in seen_a:
                continue
            seen_a.add(key)
            an_rows.append({"工程": str(r.get("文件", ""))[:40], "页": "第%s页" % r.get("页"),
                            "序号": "", "定额编号": r["定额编号"], "名称": r.get("名称", ""),
                            "单位": r.get("单位", ""), "数量": r.get("数量"),
                            "定额价": r.get("定额价"), "市场价": r.get("市场价"),
                            "价格差": None})
    if an_rows:
        _sheet(wb, "综合单价分析", an_rows, AN_COLS)
    # 文本流兜底结果单列两张表（不与表格法合并，避免键冲突）
    if os.path.isfile(tb):
        try:
            tb_data = _json.load(open(tb, encoding="utf-8"))
        except Exception:
            tb_data = {}
        tb_items = [{"文件": r.get("文件", ""), "页": r.get("页"), "项目编码": r.get("项目编码"),
                     "项目名称": r.get("项目名称"), "单位": r.get("单位"),
                     "工程量": r.get("工程量")} for r in tb_data.get("items", [])]
        tb_an = [{"文件": r.get("文件", ""), "页": r.get("页"), "定额编号": r.get("定额编号"),
                  "名称": r.get("名称"), "单位": r.get("单位"), "数量": r.get("数量"),
                  "定额价": r.get("定额价"), "市场价": r.get("市场价")}
                 for r in tb_data.get("analysis", [])]
        if tb_items:
            _sheet(wb, "文本流清单", tb_items, ["文件", "页", "项目编码", "项目名称", "单位", "工程量"])
        if tb_an:
            _sheet(wb, "文本流单价分析", tb_an,
                   ["文件", "页", "定额编号", "名称", "单位", "数量", "定额价", "市场价"])
    for name, rows in list(by_project.items())[:12]:
        _sheet(wb, name, rows, COLS)
    _sheet(wb, "全部清单明细", all_rows, COLS)
    wb.save(OUT)
    priced = sum(1 for r in all_rows if r["综合单价"])
    print("清单明细 %d 行（有单价 %d）｜单价分析 %d 行｜工程 %d 个 → %s"
          % (len(all_rows), priced, len(an_rows), len(by_project), OUT))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
