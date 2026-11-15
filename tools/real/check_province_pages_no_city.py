# -*- coding: utf-8 -*-
"""全省页不得在页首区出现设区市名 —— 夹具冻结版（Chief 2026-11-14）。

做法：**同一份代码、两份输入**
  · 冻结快照 `_gate\\_snapshot\\L3L4_映射_v6_冻结.csv`：必须**红**（证明判据有效、能抓到 p24/p70/p191）；
  · 当前映射表（默认 v10）：必须**绿**（证明数据已修）。
两者都满足才 PASS。这样既不误报，也永远能自证断言没失效。

判据（对每页）：
  · 范围：`页标题城市=全省` 且 `页版式≠横版多市对照`（横版页合法列多市）；
  · 违规：页首区（y0 距页顶 ≤260px）出现 11 设区市名之一 → FAIL；
  · 全文有市名、页首区无 → WARN（多为备注产地，需回原文看）。

用法：python tools\\real\\check_province_pages_no_city.py [--map <当前映射表>]
退出码：0=PASS；1=FAIL；2=素材缺失。
"""
import argparse
import csv
import io
import json
import os
import sys

WS = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
OCR = os.path.join(WS, "out", "信息价", "ocr2021_blocks",
                   "江西省材料价格参考信息2021年第6期.ocr.jsonl")
GATE = os.path.join(WS, "out", "信息价", "_gate")
SNAPSHOT = os.path.join(GATE, "_snapshot", "L3L4_映射_v6_冻结.csv")
CITIES = ["南昌", "景德镇", "萍乡", "九江", "新余", "鹰潭", "赣州", "吉安", "宜春", "抚州", "上饶"]
HEAD_Y = 260.0


def pick_map(explicit=None):
    if explicit:
        return explicit
    for n in ("L3L4_列名城市映射_v10.csv", "L3L4_列名城市映射_v9.csv",
              "L3L4_列名城市映射_v6.csv"):
        p = os.path.join(GATE, n)
        if os.path.isfile(p):
            return p
    return os.path.join(GATE, "L3L4_列名城市映射_v10.csv")


def load_pages():
    pages = {}
    with io.open(OCR, encoding="utf-8") as fh:
        for line in fh:
            try:
                d = json.loads(line)
            except Exception:
                continue
            pages.setdefault(int(float(str(d.get("page")).strip())), []).append(d)
    return pages


def scan(mp, pages):
    """返回 (checked, fail_list, warn_list)。"""
    rows = list(csv.DictReader(io.open(mp, encoding="utf-8-sig")))
    if "页标题城市" in rows[0]:
        scope = [r for r in rows
                 if (r.get("页标题城市") or "").strip() == "全省"
                 and (r.get("页版式") or "").strip() != "横版多市对照"]
    elif "证据档位" in rows[0]:
        scope = [r for r in rows
                 if "数据自证" in str(r.get("证据档位") or "")
                 and (r.get("页版式") or "").strip() == "全省表"]
    else:
        scope = [r for r in rows if (r.get("页版式") or "").strip() == "全省表"]
    fail, warn, checked = [], [], 0
    for r in scope:
        pg = int(float(str(r["页"])))
        blocks = pages.get(pg, [])
        if not blocks:
            continue
        checked += 1
        top = min(float(b["y0"]) for b in blocks)
        full = " ".join(str(b.get("text") or "") for b in blocks)
        head = " ".join(str(b.get("text") or "") for b in blocks
                        if float(b["y0"]) - top <= HEAD_Y)
        if "全省各设区市" in full:
            continue
        found = [c for c in CITIES if c in full]
        if not found:
            continue
        if [c for c in CITIES if c in head]:
            fail.append((pg, found, head[:58]))
        else:
            warn.append((pg, found, full[:58]))
    return checked, fail, warn, os.path.basename(mp)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--map")
    a = ap.parse_args()
    cur = pick_map(a.map)
    if not (os.path.isfile(cur) and os.path.isfile(OCR)):
        print("素材缺失：%s 或 OCR 块" % cur)
        return 2
    pages = load_pages()

    checked, fail, warn, name = scan(cur, pages)
    print("当前映射表：%s｜扫描 %d 页" % (name, checked))
    for pg, found, head in fail:
        print("FAIL p%-4d 页首区出现 %s ｜ %s" % (pg, "、".join(found), head))
    for pg, found, frag in warn:
        print("WARN p%-4d 全文出现 %s（页首区无）｜ %s" % (pg, "、".join(found), frag))
    print("当前表：命中 %d 页 / WARN %d 页" % (len(fail), len(warn)))

    snap_ok = None
    if os.path.isfile(SNAPSHOT):
        s_checked, s_fail, _s_warn, s_name = scan(SNAPSHOT, pages)
        snap_ok = len(s_fail) >= 1
        print("\n夹具自检：冻结快照 %s｜扫描 %d 页｜命中 %d 页（应 ≥1）→ %s"
              % (s_name, s_checked, len(s_fail), "PASS" if snap_ok else "FAIL"))
        for pg, found, head in s_fail[:6]:
            print("  快照 FAIL p%-4d %s" % (pg, "、".join(found)))
    else:
        print("\n夹具自检：快照缺失 %s → 视为 FAIL（无法证明判据有效）"
              % SNAPSHOT.replace(WS + os.sep, ""))

    ok = (len(fail) == 0) and (snap_ok is True)
    print("\nPROVINCE_NO_CITY=%s 当前命中=%d 快照命中=%s"
          % ("PASS" if ok else "FAIL", len(fail),
             "≥1" if snap_ok else ("缺失" if snap_ok is None else "0")))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
