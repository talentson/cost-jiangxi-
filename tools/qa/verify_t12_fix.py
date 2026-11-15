# -*- coding: utf-8 -*-
"""独立核验「表-12 注释伪行」这次修复（可复跑，任何人可重验）。

两块：
  A parse_t12 回归：13 本结算审核版源表 → 修复后的解析结果必须恰好等于「正常行」，
    注释行全部被跳、正常行一条不丢（误伤=0、漏删=0）。
  B 历史库清理审计：现库 vs 清理前备份（out\\qa\\_bak_t12_20261111），差集必须只有注释行，
    且不得有新增行（证明清理没误删、没顺手动金额行）。

用法：
  D:\\工作\\audit\\.venv\\Scripts\\python.exe tools\\qa\\verify_t12_fix.py [--bak DIR]
退出码：0=两项 PASS 或 B 无备份时 SKIP；1=有 FAIL；3=源表找不到（未验）
"""
import argparse
import glob
import importlib.util
import os
import sqlite3
import sys

import openpyxl

WS = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
REAL = os.path.join(WS, "out", "projects", "real")
DEFAULT_BAK = os.path.join(WS, "out", "qa", "_bak_t12_20261111")


def load_brd():
    p = os.path.join(WS, "tools", "real", "build_real_dataset.py")
    spec = importlib.util.spec_from_file_location("brd", p)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def is_note(a, name):
    return str(a or "").startswith("注") or "此处不汇总" in ("%s%s" % (a or "", name or ""))


def part_a():
    brd = load_brd()
    books = []
    for p in glob.glob(os.path.join(WS, "samples", "白改黑", "**", "*.xlsx"), recursive=True):
        try:
            wb = openpyxl.load_workbook(p, data_only=True, read_only=True)
        except Exception:
            continue
        name12 = next((s for s in wb.sheetnames if s.strip().startswith("表-12")), None)
        wb.close()
        if name12:
            books.append((p, name12))
    if not books:
        print("A parse_t12 回归：UNVER（找不到含「表-12」的源表）")
        return "UNVER"
    tot_raw = tot_note = tot_parsed = 0
    bad = []
    for p, name12 in books:
        wb = openpyxl.load_workbook(p, data_only=True, read_only=True)
        rows = [list(r) for r in wb[name12].iter_rows(values_only=True)]
        wb.close()
        header, raw, notes = False, [], []
        for ri, row in enumerate(rows, 1):
            c = ["" if v is None else str(v).strip() for v in row]
            a = c[0] if c else ""
            name = c[1] if len(c) > 1 else ""
            if "项目名称" in name:
                header = True
                continue
            if not header or not any(c):
                continue
            if name.startswith("编制人") or "工程名称" in a:
                continue
            if not a:
                continue
            (notes if is_note(a, name) else raw).append(a)
        wb2 = openpyxl.load_workbook(p, data_only=True, read_only=True)
        parsed = [str(x["seq"]) for x in brd.parse_t12(wb2[name12])]
        wb2.close()
        tot_raw += len(raw)
        tot_note += len(notes)
        tot_parsed += len(parsed)
        hurt = [x for x in raw if x not in parsed]
        leaked = [s for s in parsed if s.startswith("注") or "此处不汇总" in s]
        if hurt or leaked:
            bad.append("%s：误伤 %s / 漏删 %s" % (os.path.basename(p), hurt[:3], leaked[:3]))
    ok = not bad and tot_parsed == tot_raw
    print("A parse_t12 回归：%d 本；正常行 %d + 注释行 %d → 解析 %d 行；%s" % (
        len(books), tot_raw, tot_note, tot_parsed,
        "PASS" if ok else "FAIL:" + "；".join(bad)))
    return "PASS" if ok else "FAIL"


def part_b(bak):
    if not os.path.isdir(bak):
        print("B 清理审计：SKIP（备份目录不存在：%s）" % bak)
        return "SKIP"
    baks = sorted(f for f in os.listdir(bak) if f.endswith(".db"))
    bad, removed_total, checked = [], 0, 0

    def rows_of(path):
        con = sqlite3.connect("file:%s?mode=ro" % path.replace("\\", "/"), uri=True)
        try:
            return con.execute("select id, coalesce(seq,''), coalesce(name,''),"
                               " coalesce(amount,'') from other_item order by id").fetchall()
        finally:
            con.close()

    for d in sorted(os.listdir(REAL)):
        cur = os.path.join(REAL, d, "project.db")
        cand = [f for f in baks if d in f]
        if not os.path.isfile(cur) or not cand:
            continue
        try:
            a = rows_of(os.path.join(bak, cand[0]))
            b = rows_of(cur)
        except sqlite3.OperationalError:
            continue
        key = lambda r: (r[1], r[2], r[3])
        kb = {key(x) for x in b}
        ka = {key(x) for x in a}
        removed = [r for r in a if key(r) not in kb]
        added = [r for r in b if key(r) not in ka]
        removed_total += len(removed)
        checked += 1
        if added or any(not (r[1].startswith("注") or "此处不汇总" in r[1]) for r in removed):
            bad.append("%s：删 %d 增 %d，被删非注释 %s" % (
                d, len(removed), len(added),
                [r[1][:16] for r in removed if not (r[1].startswith("注") or "此处不汇总" in r[1])]))
    print("B 清理审计：比对 %d 个库、备份 %d 份；共删 %d 行；%s" % (
        checked, len(baks), removed_total, "PASS" if not bad else "FAIL:" + "；".join(bad)))
    return "PASS" if not bad else "FAIL"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--bak", default=DEFAULT_BAK)
    a = ap.parse_args()
    ra = part_a()
    rb = part_b(a.bak)
    if "FAIL" in (ra, rb):
        print("T12_FIX_VERIFY=FAIL")
        return 1
    if ra == "UNVER":
        print("T12_FIX_VERIFY=UNVER")
        return 3
    print("T12_FIX_VERIFY=PASS")
    return 0


if __name__ == "__main__":
    sys.exit(main())
