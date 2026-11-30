# -*- coding: utf-8 -*-
"""文本流兜底：对无边框表格（find_tables 失效）的 PDF，按行解析清单与单价分析。"""
from __future__ import annotations

import glob
import json
import os
import re
import sys

sys.stdout.reconfigure(encoding="utf-8")
import pymupdf

ROOT = os.environ.get(
    "PRICING_ROOT",
    os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "out"))
SRC = os.path.join(ROOT, "造价资料采集-江西", "01_原始")
OUT = os.path.join(ROOT, "造价资料采集-江西", "03_解析", "text_boq.json")
CODE = re.compile(r"\b(\d{9,12})\b")
NUM = r"([\d,]+\.\d{2,3})"
UNIT = re.compile(r"^(m2|m3|m|㎡|m²|m³|kg|t|台|套|个|项|处|座|樘|组|根|块|樘|m2|100m2)$")


def parse_pdf(path: str) -> dict:
    doc = pymupdf.open(path)
    items, an = [], []
    cur_code = ""
    for page in doc:
        lines = [l.strip() for l in page.get_text().splitlines() if l.strip()]
        for i, ln in enumerate(lines):
            m = CODE.search(ln)
            if m and len(m.group(1)) >= 9:
                cur_code = m.group(1)
                rest = ln[m.end():].strip()
                name, unit, qty = "", "", None
                # 同行取其后的名称与单位/数量
                tail = rest
                parts = re.split(r"\s{2,}|\t", tail)
                if parts:
                    name = parts[0][:30]
                um = re.search(r"(m2|m3|m²|m³|kg|t|台|套|个|项|处|座|樘|组|根|块)\b", tail)
                if um:
                    unit = um.group(1)
                nums = re.findall(NUM, tail)
                if nums:
                    qty = float(nums[0].replace(",", ""))
                # 下一行常是名称/特征
                if not name and i + 1 < len(lines):
                    name = lines[i + 1][:30]
                items.append({"文件": os.path.basename(path), "页": page.number + 1,
                              "项目编码": cur_code, "项目名称": name, "单位": unit,
                              "工程量": qty})
        # 单价分析：单元格按行输出，遇到「编号 名称」行后依次为单位/数量/定额价/市场价/价差
        for i, ln in enumerate(lines):
            mm = re.match(r"^\s*(\d{6,8}|[A-Z]{1,2}\d{1,2}-\d{1,3})\s+(\S.{0,24})$", ln)
            if not mm:
                continue
            no, nm = mm.group(1), mm.group(2)
            seg = lines[i + 1:i + 7]
            unit = seg[0] if seg and UNIT.match(seg[0]) else ""
            nums = [float(x.replace(",", "")) for s2 in seg for x in re.findall(NUM, s2)]
            if len(nums) >= 3:
                an.append({"文件": os.path.basename(path), "页": page.number + 1,
                           "定额编号": no, "名称": nm[:20], "单位": unit,
                           "数量": nums[0], "定额价": nums[1],
                           "市场价": nums[2] if len(nums) > 2 else None})
    doc.close()
    return {"items": items, "analysis": an}


def main() -> int:
    files = [f for f in glob.glob(os.path.join(SRC, "**", "*.pdf"), recursive=True)
             if "控制价" in f or "清单" in f]
    all_items, all_an = [], []
    for f in files:
        try:
            d = parse_pdf(f)
        except Exception:
            continue
        all_items.extend(d["items"])
        all_an.extend(d["analysis"])
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    json.dump({"items": all_items, "analysis": all_an}, open(OUT, "w", encoding="utf-8"),
              ensure_ascii=False)
    print("文本流解析：清单 %d 行，单价分析 %d 行 → %s" % (len(all_items), len(all_an), OUT))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
