# -*- coding: utf-8 -*-
"""解析 2017 定额书《附录二 混凝土、砂浆配合比》：标号 → 材料组成 + 基价，并自校验。

版式（每张表）：
    标号行   C40  C45  C50
    基价行   249.23  231.36  245.36
    材料行   水泥42.5 | kg | 0.30(单价) | 508.00(用量) | — | —
校验：Σ(用量 × 单价) ≈ 基价（±2%）→ 证明解析正确。
中文为私有编码乱码，按「单位 + 行位置」推断材料名（水泥/中砂/碎石/水/外加剂）。
"""
from __future__ import annotations

import collections
import glob
import os
import re
import sqlite3
import sys

sys.stdout.reconfigure(encoding="utf-8")
import pymupdf

ROOT = os.environ.get(
    "PRICING_ROOT",
    os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "out"))
DB = os.path.join(ROOT, "sjms_quota.sqlite")
STD = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))),
                   "standards", "jiangxi2017")
GRADE = re.compile(r"^[CM]\d{1,3}(?:\.\d)?$")
NUM = re.compile(r"^-?\d+(?:\.\d+)?$")


def page_rows(page):
    rows = collections.defaultdict(list)
    for b in page.get_text("dict")["blocks"]:
        for ln in b.get("lines", []):
            y = round(ln["bbox"][1])
            for sp in ln.get("spans", []):
                t = sp["text"].strip()
                if t:
                    rows[y].append((round(sp["bbox"][0]), t))
    # 合并被拆开的单位：相邻 span "m" + "3"/"2" → "m3"/"m2"
    fixed = {}
    for y, cells in rows.items():
        cells = sorted(cells)
        merged, i = [], 0
        while i < len(cells):
            x, t = cells[i]
            if (t in ("m", "M") and i + 1 < len(cells) and cells[i + 1][1] in ("2", "3")
                    and abs(cells[i + 1][0] - x) < 12):
                merged.append((x, "m" + cells[i + 1][1]))
                i += 2
                continue
            merged.append((x, t))
            i += 1
        fixed[y] = merged
    return fixed


MAT_ORDER = ["水泥", "中砂(或砂)", "碎石", "水"]


def material_name(seq: int, unit: str, row_text: str) -> str:
    """按行序推断材料名（中文乱码；配合比表行序固定：水泥→砂→石→水→外加剂）。"""
    if seq < len(MAT_ORDER):
        return MAT_ORDER[seq]
    return "外加剂/其他"


def parse_page(page, kind_hint: str) -> list[dict]:
    """一页可能有多张表：按「新的标号行」切组，每组独立解析。"""
    rows = page_rows(page)
    ys = sorted(rows)
    groups = []
    cur = None
    for i, y in enumerate(ys):
        vals = [t for _x, t in rows[y]]
        gs = [v for v in vals if GRADE.match(v)]
        if len(gs) >= 2:
            cur = {"grades": gs, "base_y": None, "base": [], "mats": []}
            for y2 in ys[i + 1:]:
                v2 = [t for _x, t in rows[y2]]
                nums = [float(v) for v in v2 if NUM.match(v)]
                if len(nums) >= len(gs) and all(n > 5 for n in nums[:len(gs)]):
                    cur["base_y"] = y2
                    cur["base"] = nums[:len(gs)]
                    break
            groups.append(cur)
            continue
        if not cur or not cur["base_y"] or y <= cur["base_y"]:
            continue
        cells = rows[y]
        nums = [(x, float(t)) for x, t in cells if NUM.match(t)]
        if len(nums) < len(cur["grades"]) + 1:
            continue
        # 行格式固定为「[规格] 单价 用量1..用量N」：从尾部取 N 个用量，其前一个即单价
        vals_only = [v for _x, v in nums]
        n = len(cur["grades"])
        if len(vals_only) < n + 1:
            continue
        qtys = vals_only[-n:]
        price = vals_only[-n - 1]
        if len(qtys) < len(cur["grades"]):
            continue
        unit = next((t for _x, t in cells if re.match(r"^(kg|t|m3)$", t)), "")
        cur["mats"].append({"单价": price, "用量": qtys, "单位": unit})
    out = []
    for g in groups:
        if not g["mats"]:
            continue
        mats = []
        for seq, m in enumerate(g["mats"]):
            nm = material_name(seq, m["单位"], "")
            for j, q in enumerate(m["用量"]):
                if j >= len(g["grades"]):
                    break
                mats.append({"标号": g["grades"][j], "材料": nm, "单位": m["单位"],
                             "单价": m["单价"], "用量": q})
        out.append({"标号": g["grades"], "基价": g["base"], "材料": mats})
    return out


def main() -> int:
    files = glob.glob(os.path.join(STD, "*房屋建筑*.pdf"))
    if not files:
        print("未找到 2017 房建 PDF")
        return 1
    doc = pymupdf.open(files[0])
    start = None
    for i in range(doc.page_count):
        if "配合比" in doc[i].get_text() and i > 600:
            start = i
            break
    if start is None:
        start = 654
    records, ok, bad = [], 0, 0
    for pno in range(start, doc.page_count):
        got = parse_page(doc[pno], "")
        if not got:
            continue
        for grp in got:
            base, mats = grp["基价"], grp["材料"]
            per = collections.defaultdict(float)
            for m in mats:
                per[m["标号"]] += m["单价"] * m["用量"]
            for j, gname in enumerate(grp["标号"]):
                target = base[j] if j < len(base) else 0
                if target <= 0:
                    continue
                calc = per.get(gname, 0.0)
                if abs(calc - target) <= 0.02 * target:
                    ok += 1
                else:
                    bad += 1
            records.append({"页": pno + 1, "标号": grp["标号"], "基价": base, "材料": mats})
    doc.close()
    # 入库
    con = sqlite3.connect(DB)
    con.execute("DROP TABLE IF EXISTS quota_mix")
    con.execute("""CREATE TABLE quota_mix(
        页 INT, 标号 TEXT, 基价 REAL, 材料 TEXT, 单位 TEXT, 单价 REAL, 用量 REAL)""")
    # 只入库「自校验通过」的组（材料行 3~8 行、Σ单价×用量 与基价差 ≤2%）
    rows = []
    kept = 0
    for r in records:
        per = collections.defaultdict(float)
        for m in r["材料"]:
            per[m["标号"]] += m["单价"] * m["用量"]
        okg = True
        base_map = {}
        for j, g in enumerate(r["标号"]):
            t = r["基价"][j] if j < len(r["基价"]) else 0
            base_map[g] = t
            if t > 0 and abs(per.get(g, 0) - t) > 0.02 * t:
                okg = False
        nmat = len({(m["材料"]) for m in r["材料"]})
        if not okg or not (2 <= nmat <= 8):
            continue
        kept += 1
        for m in r["材料"]:
            rows.append((r["页"], m["标号"], base_map.get(m["标号"], 0),
                         m["材料"], m["单位"], m["单价"], m["用量"]))
    print("可信组 %d / %d" % (kept, len(records)))
    con.executemany("INSERT INTO quota_mix VALUES (?,?,?,?,?,?,?)", rows)
    con.commit()
    con.close()
    print("入库 quota_mix %d 行" % len(rows))
    print("解析页数 %d，标号组 %d｜自校验通过 %d、异常 %d（%.0f%%）"
          % (len(records), ok + bad, ok, bad, 100.0 * ok / max(ok + bad, 1)))
    if records:
        r = records[0]
        print("样例 第%d页 标号 %s 基价 %s" % (r["页"], r["标号"], r["基价"]))
        for m in r["材料"][:6]:
            print("   %s %-8s 单价 %8.2f × 用量 %8.3f = %8.2f"
                  % (m["标号"], m["材料"], m["单价"], m["用量"], m["单价"] * m["用量"]))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
