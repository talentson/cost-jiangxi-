# -*- coding: utf-8 -*-
"""江西省造价资料采集台账（近 10 年，重点景德镇）。

用法：
    python tools/engine/cost_collect.py --add      # 从 _inbox.jsonl 追加记录
    python tools/engine/cost_collect.py --export    # 导出 总清单.xlsx 与 景德镇重点汇总.xlsx
    python tools/engine/cost_collect.py --stats
"""
from __future__ import annotations

import argparse
import json
import os
import sys

sys.stdout.reconfigure(encoding="utf-8")
ROOT = os.environ.get(
    "PRICING_ROOT",
    os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "out"))
BASE = os.path.join(ROOT, "造价资料采集-江西")
DATA = os.path.join(BASE, "data.jsonl")
INBOX = os.path.join(BASE, "_inbox.jsonl")
COLS = ["地区", "年份", "项目类型", "项目名称", "建设单位", "发布时间", "招标控制价(元)",
        "资料类型", "来源渠道", "链接", "附件情况", "备注"]
JINGDEZHEN = ("景德镇", "珠山", "昌江", "浮梁", "乐平")


def _read(path: str) -> list[dict]:
    if not os.path.isfile(path):
        return []
    out = []
    for line in open(path, encoding="utf-8"):
        line = line.strip()
        if line:
            try:
                out.append(json.loads(line))
            except json.JSONDecodeError:
                continue
    return out


def add() -> dict:
    os.makedirs(BASE, exist_ok=True)
    new = _read(INBOX)
    old = _read(DATA)
    seen = {(r.get("项目名称"), r.get("资料类型"), r.get("链接")) for r in old}
    added = 0
    with open(DATA, "a", encoding="utf-8") as fh:
        for r in new:
            key = (r.get("项目名称"), r.get("资料类型"), r.get("链接"))
            if key in seen:
                continue
            seen.add(key)
            fh.write(json.dumps(r, ensure_ascii=False) + "\n")
            added += 1
    if os.path.isfile(INBOX):
        os.replace(INBOX, INBOX.replace("_inbox.jsonl", "_inbox.processed.jsonl"))
    return {"added": added, "total": len(old) + added}


def stats() -> dict:
    rows = _read(DATA)
    by_region: dict[str, int] = {}
    by_year: dict[str, int] = {}
    by_type: dict[str, int] = {}
    for r in rows:
        by_region[r.get("地区", "未标")] = by_region.get(r.get("地区", "未标"), 0) + 1
        by_year[str(r.get("年份", ""))] = by_year.get(str(r.get("年份", "")), 0) + 1
        by_type[r.get("项目类型", "未标")] = by_type.get(r.get("项目类型", "未标"), 0) + 1
    jdz = sum(n for k, n in by_region.items() if any(j in str(k) for j in JINGDEZHEN))
    return {"total": len(rows), "by_region": by_region, "by_year": dict(sorted(by_year.items())),
            "by_type": by_type, "jingdezhen": jdz}


def _sheet(wb, title: str, rows: list[dict], cols=COLS):
    from openpyxl.styles import Alignment, Font, PatternFill
    ws = wb.create_sheet(title[:31])
    ws.append([title])
    ws.append(cols)
    for r in rows:
        ws.append([r.get(c, "") for c in cols])
    for c in ws[1]:
        c.font = Font(name="宋体", size=13, bold=True)
        c.alignment = Alignment(horizontal="center")
    for c in ws[2]:
        c.font = Font(name="宋体", size=9, bold=True)
        c.fill = PatternFill("solid", fgColor="F2F2F2")
    for row in ws.iter_rows(min_row=3, max_row=ws.max_row):
        for c in row:
            c.font = Font(name="宋体", size=9)
            c.alignment = Alignment(vertical="center", wrap_text=True)
    widths = {"地区": 12, "年份": 8, "项目类型": 10, "项目名称": 42, "建设单位": 26,
              "发布时间": 12, "招标控制价(元)": 16, "资料类型": 18, "来源渠道": 18,
              "链接": 46, "附件情况": 18, "备注": 28}
    for i, name in enumerate(cols, start=1):
        from openpyxl.utils import get_column_letter
        ws.column_dimensions[get_column_letter(i)].width = widths.get(name, 14)
    ws.freeze_panes = "A3"


def export() -> dict:
    from openpyxl import Workbook
    rows = _read(DATA)
    rows.sort(key=lambda r: (str(r.get("地区", "")), str(r.get("年份", "")),
                             str(r.get("项目类型", "")), str(r.get("项目名称", ""))))
    wb = Workbook()
    wb.remove(wb.active)
    _sheet(wb, "总清单", rows)
    jdz = [r for r in rows if any(j in str(r.get("地区", "")) for j in JINGDEZHEN)]
    _sheet(wb, "景德镇重点汇总", jdz)
    for y in sorted({str(r.get("年份", "")) for r in rows if r.get("年份")}):
        _sheet(wb, "年份-%s" % y, [r for r in rows if str(r.get("年份", "")) == y][:400])
    os.makedirs(os.path.join(BASE, "00_清单"), exist_ok=True)
    out = os.path.join(BASE, "00_清单", "江西造价资料采集_总清单.xlsx")
    wb.save(out)
    return {"path": out, "total": len(rows), "jingdezhen": len(jdz)}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--add", action="store_true")
    ap.add_argument("--export", action="store_true")
    ap.add_argument("--stats", action="store_true")
    a = ap.parse_args()
    if a.add:
        print("add", add())
    if a.export:
        print("export", export())
    print("stats", json.dumps(stats(), ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
