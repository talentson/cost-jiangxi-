# -*- coding: utf-8 -*-
"""报表模板生成器：9 张表 × 2 口径 = 18 份 ODS 模板（出件层体例基线）。

补齐 tools\\reports\\template\\ 缺的四类模板（表-10、结算汇总、审减对比、复审对比），
并把已有五类（表-01/05/08/09/11）按 2013／2024 双口径各出一版，成一套完整基线。

硬规矩：
  ① 表头、标题、声明、出件级别、列宽全部取自 caliber_profile.py（口径包是唯一事实源），
     本脚本不写死任何表头字符串——改口径只改口径包，再重跑本脚本；
  ② 2024 口径模板的表头带「待核实／待询价」标记，页脚写「不出审定件」，不得出现计算值；
  ③ 模板只定义版式与占位符，不装任何金额；数字一律由 gen_caliber_reports.py 填，
     模板与出件同构由 verify_templates.py 机检；
  ④ 产物只写 tools\\reports\\template\\caliber\\，不动既有五份单口径模板，
     不碰 tools\\engine\\*（计算逻辑归计价引擎）。

用法：
  D:\\工作\\audit\\.venv\\Scripts\\python.exe tools\\reports\\make_templates.py
  （加 --caliber 2013 / 2024 只出一套；加 --list 只打印清单不出件）
"""

import argparse
import hashlib
import importlib.util
import json
import os
import shutil
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
WS = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, os.path.join(WS, "tools", "engine"))
sys.path.insert(0, HERE)

# 本机实测：有残留 soffice 实例时 soffice.exe 会「转交给老实例后静默退出 rc=0」，
# 控制台版 soffice.com 正常。lo_uno 支持 LO_SOFFICE 覆盖，import 之前先设好。
_COM = r"C:\Program Files\LibreOffice\program\soffice.com"
if os.path.exists(_COM) and not os.environ.get("LO_SOFFICE"):
    os.environ["LO_SOFFICE"] = _COM

_spec = importlib.util.spec_from_file_location(
    "lo_uno_tpl", os.path.join(WS, "tools", "libreoffice", "lo_uno.py"))
lo_uno = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(lo_uno)

import caliber_profile as CP  # noqa: E402

TPL_DIR = os.path.join(HERE, "template", "caliber")
INDEX = os.path.join(TPL_DIR, "_index.json")
CALS = ("2013", "2024")

# 数据区占位：模板给 3 行网格，让人看清版式；真实行数由出件脚本决定
DATA_ROWS = 3
GRID_NOTE = ("↓ 数据区：行数由出件脚本按实际清单数生成，模板不改金额；"
             "金额一律来自 out\\reports\\caliber\\caliber_data.json。")


# ------------------------------------------------------------------ 版式工具
def _style(cell, bold=False, size=9.5, bg=None, align=None, borders=False, wrap=False):
    try:
        if bold:
            cell.CharWeight = 150.0
            cell.CharWeightAsian = 150.0
        cell.CharHeight = float(size)
        cell.CharHeightAsian = float(size)
        if bg is not None:
            cell.CellBackColor = bg
        if align is not None:
            cell.HoriJustify = align
        if wrap:
            cell.IsTextWrapped = True
        if borders:
            b = lo_uno.uno.createUnoStruct("com.sun.star.table.BorderLine2")
            b.Color, b.LineStyle, b.LineWidth, b.OuterLineWidth = 0x808080, 0, 18, 18
            cell.TopBorder, cell.BottomBorder = b, b
            cell.LeftBorder, cell.RightBorder = b, b
    except Exception:
        pass


def _cell(sh, col, row):
    return sh.getCellByPosition(col, row)


def _ensure_dir(path):
    os.makedirs(path, exist_ok=True)
    return path


def _merge(sh, c1, r1, c2, r2):
    try:
        sh.getCellRangeByName("%s%d:%s%d" % (chr(ord("A") + c1), r1 + 1,
                                             chr(ord("A") + c2), r2 + 1)).merge(True)
    except Exception:
        pass


def _row_height(texts, widths, base=1100, per_line=420):
    """按列宽估算行高：2024 表头带〔待核实〕标注很长，固定 1100 会截字。"""
    lines = 1
    for t, w in zip(texts, widths):
        if not t:
            continue
        # 列宽单位是 1/100 pt；CJK 9.5pt 字宽约 350（1/100 pt），留 15% 余量
        per = max(3, int(w / 400))
        lines = max(lines, -(-len(str(t)) // per))
    return max(base, min(lines * per_line + 250, 4200))


def _fit_row(sh, row, fallback):
    """行高交给 LibreOffice 按内容自适应（OptimalHeight），失败再退回估算值。"""
    try:
        r = sh.getRows().getByIndex(row)
        r.OptimalHeight = True
        if not r.IsOptimalHeight:
            raise RuntimeError("no optimal")
    except Exception:
        try:
            sh.getRows().getByIndex(row).Height = fallback
        except Exception:
            pass


def _t01_keys(cal):
    """表-01 口径字段名——单一来源是出件脚本的 rows_t01，模板照抄字段不照抄值。"""
    try:
        import gen_caliber_reports as G
        return [k for k, _v in G.rows_t01(cal, None, "{{同源 hash}}")]
    except Exception:
        return ["工程名称", "编制日期", "计价口径", "清单规范", "定额与费用",
                "计税方法", "总价措施口径", "规费口径", "金额取值", "出件级别",
                "同源文件", "编制依据"]


def _foot(cal, key, heads, blocks=None):
    c = CP.CALIBERS[cal]
    lines = list(c["declarations"])
    # 表尾固定句（如 表-05 的三句）紧跟声明，顺序不得调换
    lines += CP.foot_lines_of(cal, key)
    if c["amount_mode"] == "computed":
        lines.append("金额规则：金额由出件脚本按引擎复算、Decimal 两位四舍五入填入；"
                     "模板不含任何金额，禁止手抄。")
    else:
        lines.append("金额规则：九册费率与计量单位待核实，金额列一律填「待核实」，"
                     "无价材料填「待询价」不进合计；本表只出结构，不得作为审定依据"
                     "（不出审定件）。")
    if blocks:
        lines.append("同源口径：本模板按国标分段 %d 段生成，段名与段内列头取自 "
                     "tools\\reports\\std_tables.py（%s 口径），不在口径包里复制列头；"
                     "改国标表样先改 std_tables 再重跑 tools\\reports\\make_templates.py。"
                     % (len(blocks), cal))
    else:
        lines.append("同源口径：本模板表头 %d 列取自 tools\\reports\\caliber_profile.py"
                     "（HEADERS[%s]['%s']），改表头先改口径包再重跑 "
                     "tools\\reports\\make_templates.py。" % (len(heads), cal, key))
    return lines


# ------------------------------------------------------------------ 单份模板
def build_one(sess, cal, key):
    heads = CP.headers_of(cal, key)
    blocks = CP.blocks_of(cal, key)
    if blocks:
        ncols = max(len(b["heads"][0]) for b in blocks)
    else:
        ncols = len(heads) if heads else 4
    landscape = next(t[3] for t in CP.TABLES if t[0] == key)
    sheet_name = next(t[2] for t in CP.TABLES if t[0] == key)

    doc = sess.desktop.loadComponentFromURL("private:factory/scalc", "_blank", 0,
                                            (lo_uno.prop("Hidden", True),))
    sh = doc.getSheets().getByIndex(0)
    sh.Name = sheet_name
    widths = CP.widths_of(key, ncols, cal)
    for i, w in enumerate(widths):
        sh.getColumns().getByIndex(i).Width = w
    try:
        ps = doc.StyleFamilies.getByName("PageStyles").getByName(sh.PageStyle)
        ps.Width, ps.Height = (29700, 21000) if landscape else (21000, 29700)
        ps.IsLandscape = landscape
        ps.LeftMargin = ps.RightMargin = 900
        ps.TopMargin = ps.BottomMargin = 1000
        ps.ScaleToPagesX, ps.ScaleToPagesY = 1, 0
    except Exception:
        pass

    # 标题行
    _merge(sh, 0, 0, ncols - 1, 0)
    t = _cell(sh, 0, 0)
    t.String = CP.title_of(cal, key)
    _style(t, bold=True, size=12, align=2)

    # 口径行（占位）
    _merge(sh, 0, 1, ncols - 1, 1)
    m = _cell(sh, 0, 1)
    m.String = ("工程名称：{{工程名称}}　计价口径：%s　出件级别：%s"
                % (CP.CALIBERS[cal]["label"], CP.CALIBERS[cal]["issue_level"]))
    _style(m, size=9, align=2, wrap=True)
    _fit_row(sh, 1, _row_height([m.String], [sum(widths)], base=700))

    r = 2
    # 抬头区（列头之上）：表-05 的①期级／②池级／②匹配率三行，写在表头上方，不当作列头
    hlines = CP.header_lines_of(cal, key)
    for line in hlines:
        _merge(sh, 0, r, ncols - 1, r)
        c = _cell(sh, 0, r)
        c.String = line
        _style(c, size=8.5, align=0, wrap=True, bg=0xF6F8FC, borders=True)
        _fit_row(sh, r, _row_height([line], [sum(widths)], base=620, per_line=340))
        r += 1

    if blocks:
        # 国标分段骨架（表-09 四段）：段标题 + 段内两级表头 + 空数据行，不装任何数。
        # 段名与列头全部来自 std_tables（经 CP.blocks_of），此处只排版。
        for b in blocks:
            if b.get("title"):
                _merge(sh, 0, r, ncols - 1, r)
                c = _cell(sh, 0, r)
                c.String = b["title"]
                _style(c, bold=True, size=9, align=0, borders=True, bg=0xF2F2F2)
                r += 1
            hrows = b["heads"]
            for hi, hrow in enumerate(hrows):
                i = 0
                while i < len(hrow):
                    h = hrow[i]
                    span = 1
                    if h not in (None, ""):
                        while (i + span < len(hrow)) and (hrow[i + span] in (None, "")):
                            span += 1
                    if h in (None, ""):
                        c = _cell(sh, i, r)
                        c.String = ""
                        _style(c, size=8.5, borders=True)
                        if hi > 0:            # 第二行为空 → 与上一行同列纵向合并
                            _merge(sh, i, r - 1, i, r)
                        i += 1
                        continue
                    c = _cell(sh, i, r)
                    c.String = h
                    _style(c, bold=True, bg=0xE8EEF7, align=1, borders=True, wrap=True)
                    if span > 1:              # 单价（元）/合价（元）这类跨列组头
                        _merge(sh, i, r, i + span - 1, r)
                    i += span
                _fit_row(sh, r, _row_height([x or "" for x in hrow], widths))
                r += 1
            for _ in range(int(b.get("rows") or 1)):
                for i in range(len(b["heads"][0])):
                    _style(_cell(sh, i, r), size=8.5, borders=True)
                r += 1
    elif heads:
        for i, h in enumerate(heads):
            c = _cell(sh, i, r)
            c.String = h
            _style(c, bold=True, bg=0xE8EEF7, align=1, borders=True, wrap=True)
        _fit_row(sh, r, _row_height(heads, widths))
        r += 1
        # 数据区：3 行空网格（只画框，不装数）
        for _ in range(DATA_ROWS):
            for i in range(ncols):
                _style(_cell(sh, i, r), size=8.5, borders=True)
            r += 1
    else:
        # 表-01 总说明：口径字段 → 值占位
        for k in _t01_keys(cal):
            _merge(sh, 1, r, ncols - 1, r)
            a, b = _cell(sh, 0, r), _cell(sh, 1, r)
            a.String = k
            b.String = "{{%s}}" % k
            _style(a, bold=True, align=1, borders=True, wrap=True)
            _style(b, borders=True, wrap=True, align=0)
            try:
                sh.getRows().getByIndex(r).Height = 1200 if k in ("编制依据", "同源文件") else 700
            except Exception:
                pass
            r += 1

    if heads:
        r += 1                    # 与数据区留一行空隙，别贴着表格
        _merge(sh, 0, r, ncols - 1, r)
        n = _cell(sh, 0, r)
        n.String = GRID_NOTE
        _style(n, size=8, align=0, wrap=True)
        r += 2

    for line in _foot(cal, key, heads, blocks):
        _merge(sh, 0, r, ncols - 1, r)
        c = _cell(sh, 0, r)
        c.String = line
        _style(c, size=8, align=0, wrap=True)
        r += 1

    os.makedirs(TPL_DIR, exist_ok=True)
    path = os.path.join(TPL_DIR, "%s_%s.ods" % (key, cal))
    doc.storeToURL(lo_uno.file_url(path), (lo_uno.prop("FilterName", "calc8"),
                                           lo_uno.prop("Overwrite", True)))
    try:
        doc.setModified(False)
    except Exception:
        pass
    doc.close(False)

    with open(path, "rb") as f:
        sha = hashlib.sha256(f.read()).hexdigest()[:12]
    return {
        "path": os.path.relpath(path, WS),
        "sha256_12": sha,
        "title": CP.title_of(cal, key),
        "caliber": cal,
        "table": key,
        "ncols": ncols,
        "heads": heads,
        "header_lines": CP.header_lines_of(cal, key),
        "foot_lines": CP.foot_lines_of(cal, key),
        "declaration": CP.CALIBERS[cal]["declarations"][0],
        "issue_level": CP.CALIBERS[cal]["issue_level"],
        "amount_mode": CP.CALIBERS[cal]["amount_mode"],
        "measure_names": [m["name"] for m in CP.CALIBERS[cal]["measures"]],
        "t01_keys": _t01_keys(cal) if not heads else [],
    }


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--caliber", choices=CALS, default=None)
    ap.add_argument("--only", default=None,
                    help="只出一张表（表键，如 表-09 / 结算汇总）")
    ap.add_argument("--list", action="store_true")
    a = ap.parse_args(argv)
    cals = [a.caliber] if a.caliber else list(CALS)
    keys = [a.only] if a.only else [t[0] for t in CP.TABLES]
    if a.only and a.only not in [t[0] for t in CP.TABLES]:
        print("未知表键：%s（可选 %s）" % (a.only, [t[0] for t in CP.TABLES]))
        return 2

    if a.list:
        for cal in cals:
            for key in keys:
                print("%-5s %-6s 列 %2d  %s"
                      % (cal, key, len(CP.headers_of(cal, key)) or 4,
                         CP.title_of(cal, key)))
        return 0

    old = {}
    if os.path.exists(INDEX):
        try:
            old = json.load(open(INDEX, encoding="utf-8"))
        except Exception:
            old = {}
    ent_all = dict(old.get("templates") or {})

    # 一份模板一个 LoSession：实测同一个会话连出第 4 张时 soffice 桥会断
    # （Binary URP bridge disposed），逐份开会话最稳，代价是每份多几秒。
    # 并发安全：kill_existing=False + 本次运行独立 profile，不杀别人的 soffice、
    # 也不与共用 _lo_profile 的实例互锁（2026-11-10 与界面侧对齐）。
    run_prof = tempfile.mkdtemp(prefix="lo_tpl_%d_" % os.getpid(),
                               dir=_ensure_dir(lo_uno.TEMP_DIR))
    try:
        for cal in cals:
            ent_all.setdefault(cal, {})
            for key in keys:
                with lo_uno.LoSession(
                        log=os.path.join(lo_uno.TEMP_DIR, "soffice_tpl.log"),
                        profile=run_prof, kill_existing=False) as sess:
                    ent = build_one(sess, cal, key)
                ent_all[cal][key] = ent
                print("  %-5s %-6s 列 %2d → %s（sha %s）"
                      % (cal, key, ent["ncols"], ent["path"], ent["sha256_12"]))
    finally:
        # 只清理本次运行自己的那份 profile 与仍占着它的 soffice，不碰别人的实例；
        # _reap_profile 内含 taskkill /T 与 rmtree 重试（Windows 句柄释放有延迟）
        try:
            import audit_report_fodt as ARF
            ARF._reap_profile(run_prof)
        except Exception:
            pass

    obj = {
        "generated_at": "2026-11-10",
        "note": "出件层模板基线；表头/标题/声明/列宽由 caliber_profile.py 唯一生成，"
                "模板只定版式不装金额；verify_templates.py 据此机检模板与出件同构",
        "source": "tools\\reports\\caliber_profile.py",
        "generator": "tools\\reports\\make_templates.py",
        "tables": [t[0] for t in CP.TABLES],
        "calibers": cals,
        "templates": ent_all,
    }
    os.makedirs(TPL_DIR, exist_ok=True)
    with open(INDEX, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, indent=1)
    n = sum(len(v) for v in ent_all.values())
    print("模板索引：%s（%d 份，%d B）"
          % (os.path.relpath(INDEX, WS), n, os.path.getsize(INDEX)))
    print("MAKE_TEMPLATES_RESULT=PASS n=%d calibers=%s" % (n, ",".join(cals)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
