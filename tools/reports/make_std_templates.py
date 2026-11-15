# -*- coding: utf-8 -*-
"""按国标表样规格生成空白模板（GB 50500-2013 / GB/T 50500-2024 全集）。

版式对标（国标表格习惯）：
  · A4，纵向/横向按表；页边距 上 25 下 20 左 25 右 20（mm）
  · 表名：黑体 14pt 居中；列头：宋体 9pt 居中加粗；表体 宋体 9pt
  · 两级表头按规格库的 colspan 合并；表下注 宋体 8pt 左对齐（"注："前缀）
  · 签章栏（有则出）宋体 9pt；表号印在表格右下角（未定表号写「表-（待核）」）
  · 数字列右对齐、文本列左对齐；全表细实线边框

输入：tools\\reports\\std_tables.py（规格库，唯一事实源）
输出：tools\\reports\\template\\std\\<版本>\\<章节>_<表号或待核>.ods + _index.json

用法：
  D:\\工作\\audit\\.venv\\Scripts\\python.exe tools\\reports\\make_std_templates.py
  （--version 2013 / 2024 只出一版；--sec F.1 只出一张）
"""

import argparse
import hashlib
import importlib.util
import json
import os
import sys
import tempfile
import shutil

HERE = os.path.dirname(os.path.abspath(__file__))
WS = (os.path.dirname(os.path.dirname(HERE))
      if os.path.basename(HERE) == "reports" else os.path.dirname(HERE))
sys.path.insert(0, HERE)

_COM = r"C:\Program Files\LibreOffice\program\soffice.com"
if os.path.exists(_COM) and not os.environ.get("LO_SOFFICE"):
    os.environ["LO_SOFFICE"] = _COM

_spec = importlib.util.spec_from_file_location(
    "lo_uno_std", os.path.join(WS, "tools", "libreoffice", "lo_uno.py"))
lo_uno = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(lo_uno)

import std_tables as ST  # noqa: E402

OUT_ROOT = os.path.join(HERE, "template", "std")
SERIF_CJK, SERIF_LAT = "宋体", "Times New Roman"
HEI = "黑体"
BODY_ROWS = 4


def _style(cell, size=9, bold=False, cjk=SERIF_CJK, lat=SERIF_LAT,
           align=None, bg=None, borders=False, wrap=False):
    try:
        cell.CharHeight = float(size)
        cell.CharHeightAsian = float(size)
        cell.CharFontName = lat
        cell.CharFontNameAsian = cjk
        if bold:
            cell.CharWeight = 150.0
            cell.CharWeightAsian = 150.0
        if bg is not None:
            cell.CellBackColor = bg
        if align is not None:
            cell.HoriJustify = align          # 0=左 1=居中 2=右
            cell.VertJustify = 1              # 垂直居中
        if wrap:
            cell.IsTextWrapped = True
        if borders:
            b = lo_uno.uno.createUnoStruct("com.sun.star.table.BorderLine2")
            b.Color, b.LineStyle, b.LineWidth, b.OuterLineWidth = 0x000000, 0, 15, 15
            cell.TopBorder, cell.BottomBorder = b, b
            cell.LeftBorder, cell.RightBorder = b, b
    except Exception:
        pass


def _merge(sh, c1, r1, c2, r2):
    if (c1, r1) == (c2, r2):
        return
    try:
        sh.getCellRangeByName("%s%d:%s%d" % (chr(65 + c1), r1 + 1,
                                             chr(65 + c2), r2 + 1)).merge(True)
    except Exception:
        pass


def _spans(row0):
    """按空串切分组：返回 [(start, span, text)]。"""
    out, i, n = [], 0, len(row0)
    while i < n:
        t = row0[i]
        j = i + 1
        while j < n and row0[j] == "":
            j += 1
        out.append((i, j - i, t))
        i = j
    return out


def _write_head(sh, r0, heads, ncols):
    row0, row1 = heads[0], (heads[1] if len(heads) > 1 else [None] * ncols)
    two = len(heads) > 1 and any(v is not None for v in row1)
    for start, span, text in _spans(row0):
        c = sh.getCellByPosition(start, r0)
        c.String = text or ""
        _style(c, size=9, bold=True, align=1, bg=0xF2F2F2, borders=True, wrap=True)
        if span > 1:
            for k in range(1, span):
                _style(sh.getCellByPosition(start + k, r0), borders=True)
            subs = row1[start:start + span]
            if all(v is None for v in subs):          # 纵向合并：一级单独占满
                _merge(sh, start, r0, start + span - 1, r0)
                _merge(sh, start, r0, start + span - 1, r0 + 1)
            else:
                _merge(sh, start, r0, start + span - 1, r0)
                for k, v in enumerate(subs):
                    if v is not None:
                        cc = sh.getCellByPosition(start + k, r0 + 1)
                        cc.String = v
                        _style(cc, size=9, bold=True, align=1, bg=0xF2F2F2,
                               borders=True, wrap=True)
        else:
            if two and row1[start] is None:
                _merge(sh, start, r0, start, r0 + 1)
            elif two and row1[start] is not None:
                cc = sh.getCellByPosition(start, r0 + 1)
                cc.String = row1[start]
                _style(cc, size=9, bold=True, align=1, bg=0xF2F2F2,
                       borders=True, wrap=True)
    # 二级行里没写到的格子补边框
    for c in range(ncols):
        _style(sh.getCellByPosition(c, r0 + 1), size=9, borders=True)
    return r0 + (2 if two else 1)


def _block(sh, r, block, ncols):
    if block.get("title"):
        c = sh.getCellByPosition(0, r)
        c.String = block["title"]
        _style(c, size=9, bold=True, align=0)
        _merge(sh, 0, r, ncols - 1, r)
        r += 1
    heads = block["heads"]
    r = _write_head(sh, r, heads, ncols)
    for _ in range(block.get("rows", 2)):
        for c in range(ncols):
            _style(sh.getCellByPosition(c, r), size=9, borders=True,
                   align=(2 if c in (3, 4, 5) else None))
        r += 1
    return r


def build_one(sess, version, spec):
    ncols = max(len(spec["heads"][0]) if "heads" in spec else 0,
                max(len(b["heads"][0]) for b in spec.get("blocks", [{}])) if spec.get("blocks") else 0)
    ncols = max(ncols, 4)
    doc = sess.desktop.loadComponentFromURL("private:factory/scalc", "_blank", 0,
                                            (lo_uno.prop("Hidden", True),))
    sh = doc.getSheets().getByIndex(0)
    sh.Name = (spec["no"] or spec["sec"]).replace("-", "")
    for i in range(ncols):
        sh.getColumns().getByIndex(i).Width = 900 if i == 0 else 2200
    # 页设置
    landscape = bool(spec.get("landscape"))
    try:
        ps = doc.StyleFamilies.getByName("PageStyles").getByName(sh.PageStyle)
        ps.Width, ps.Height = (29700, 21000) if landscape else (21000, 29700)
        ps.IsLandscape = landscape
        ps.LeftMargin, ps.RightMargin = 2500, 2000
        ps.TopMargin, ps.BottomMargin = 2500, 2000
        ps.ScaleToPagesX, ps.ScaleToPagesY = 1, 0
        # 国标表样：无页眉（不印 sheet 名）、无页脚页码；表号印在表格右下方
        ps.HeaderIsOn = False
        ps.FooterIsOn = False
    except Exception:
        pass

    # 表名
    c = sh.getCellByPosition(0, 0)
    c.String = spec["name"]
    _style(c, size=14, bold=True, cjk=HEI, align=1)
    _merge(sh, 0, 0, ncols - 1, 0)
    try:
        sh.getRows().getByIndex(0).Height = 1100
    except Exception:
        pass
    # 表头字段区（工程名称/标段）——国标表样都有
    r = 1
    mid = max(1, ncols // 2)
    c = sh.getCellByPosition(0, r)
    c.String = "工程名称："
    _style(c, size=9, align=0)
    _merge(sh, 0, r, mid - 1, r)
    c2 = sh.getCellByPosition(mid, r)
    c2.String = "标段："
    _style(c2, size=9, align=0)
    _merge(sh, mid, r, ncols - 1, r)
    try:
        sh.getRows().getByIndex(r).Height = 800
    except Exception:
        pass
    r += 1

    # 表体
    if spec.get("blocks"):
        for b in spec["blocks"]:
            r = _block(sh, r, b, ncols)
    else:
        r = _write_head(sh, r, spec["heads"], ncols)
        for _ in range(BODY_ROWS):
            for c in range(ncols):
                _style(sh.getCellByPosition(c, r), size=9, borders=True,
                       align=(2 if c >= 3 else None))
            r += 1

    # 表号（右对齐，紧贴表格下方）
    if spec.get("no"):
        cc = sh.getCellByPosition(ncols - 1, r)
        cc.String = spec["no"]
    else:
        cc = sh.getCellByPosition(ncols - 1, r)
        cc.String = "表-（待核）"
    _style(cc, size=9, align=2)
    r += 1

    # 表下注
    for note in spec.get("notes", []):
        c = sh.getCellByPosition(0, r)
        c.String = ("注：" + note) if len(spec["notes"]) == 1 else note
        _style(c, size=8, align=0, wrap=True)
        _merge(sh, 0, r, ncols - 1, r)
        r += 1

    # 签章栏（两栏一行，均匀排布）
    sig = spec.get("sig") or []
    if sig:
        r += 1
        half = max(1, ncols // 2)
        for i, s in enumerate(sig):
            rr = r + i // 2
            col = 0 if i % 2 == 0 else half
            c = sh.getCellByPosition(col, rr)
            c.String = s + "："
            _style(c, size=9, align=0)
            _merge(sh, col, rr, (half - 1) if col == 0 else (ncols - 1), rr)
            try:
                sh.getRows().getByIndex(rr).Height = 900
            except Exception:
                pass
        r += (len(sig) + 1) // 2

    os.makedirs(os.path.join(OUT_ROOT, version), exist_ok=True)
    base = ("%s_%s" % (spec["sec"].replace(".", "_"),
                       spec["no"] or "表号待核"))
    path = os.path.join(OUT_ROOT, version, base + ".ods")
    doc.storeToURL(lo_uno.file_url(path), (lo_uno.prop("FilterName", "calc8"),
                                           lo_uno.prop("Overwrite", True)))
    try:
        doc.setModified(False)
    except Exception:
        pass
    doc.close(False)
    with open(path, "rb") as f:
        sha = hashlib.sha256(f.read()).hexdigest()[:12]
    return path, sha, ncols


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--version", choices=list(ST.STD), default=None)
    ap.add_argument("--sec", default=None)
    a = ap.parse_args(argv)
    versions = [a.version] if a.version else list(ST.STD)
    idx_path = os.path.join(OUT_ROOT, "_index.json")
    old = {}
    if os.path.exists(idx_path):
        try:
            old = json.load(open(idx_path, encoding="utf-8"))
        except Exception:
            old = {}
    ent_all = dict(old.get("templates") or {})

    prof = tempfile.mkdtemp(prefix="lo_std_%d_" % os.getpid(),
                            dir=_ensure(lo_uno.TEMP_DIR))
    try:
        for v in versions:
            ent_all.setdefault(v, {})
            for spec in ST.tables_of(v):
                if a.sec and spec["sec"] != a.sec:
                    continue
                with lo_uno.LoSession(log=os.path.join(lo_uno.TEMP_DIR,
                                                       "soffice_std.log"),
                                      profile=prof, kill_existing=False) as sess:
                    path, sha, ncols = build_one(sess, v, spec)
                ent_all[v][spec["sec"]] = {
                    "path": os.path.relpath(path, WS), "sha256_12": sha,
                    "no": spec["no"], "name": spec["name"], "sec": spec["sec"],
                    "verified": spec["verified"], "ncols": ncols,
                    "landscape": bool(spec.get("landscape")),
                    "notes": spec.get("notes", []), "sig": spec.get("sig", []),
                }
                print("  %-5s %-5s %-10s 列 %2d → %s"
                      % (v, spec["sec"], spec["no"] or "表号待核", ncols,
                         os.path.basename(path)))
    finally:
        try:
            import audit_report_fodt as ARF
            ARF._reap_profile(prof)
        except Exception:
            shutil.rmtree(prof, ignore_errors=True)

    obj = {
        "generated_at": "2026-11-12",
        "note": "国标表样空白模板；规格取自 tools\\reports\\std_tables.py，"
                "verified=False 的列头待 OCR/读图回填",
        "templates": ent_all,
        "stats": ST.stats(),
    }
    os.makedirs(OUT_ROOT, exist_ok=True)
    with open(idx_path, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, indent=1)
    n = sum(len(x) for x in ent_all.values())
    print("STD_TEMPLATES=PASS n=%d  索引=%s" % (n, os.path.relpath(idx_path, WS)))
    return 0


def _ensure(p):
    os.makedirs(p, exist_ok=True)
    return p


if __name__ == "__main__":
    sys.exit(main())
