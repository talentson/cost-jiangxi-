# -*- coding: utf-8 -*-
"""模板门禁（0=通过 1=不合格 2=用法或数据缺失）。

判五件事：
  ① 齐备：9 张表 × 2 口径 = 18 份模板都在（表-01/05/08/09/11 + 表-10 + 结算汇总 +
     审减对比 + 复审对比），索引 _index.json 与文件对得上；
  ② 口径：每份标题 = caliber_profile.title_of，表头逐字 = HEADERS[cal][key]，列宽数 =
     列数，声明句与出件级别在件内（表头在 ODS content.xml 里核，不受 PDF 换行影响）；
  ③ 待核实：2024 模板必含「待核实」与「不得作为审定依据」，2013 模板不得出现
     「待核实」（那是「2024 口径出件」的具体形态）；
  ④ 模板不装数：整份 ODS 不得有数值型单元格（金额只能由出件脚本填，防手抄）；
  ⑤ 同构：out\\reports\\caliber\\<cal>\\<key>_<cal>.ods 的表头行必须与模板表头逐字相同
     （防止「模板改了、出件没跟上」的漂移）；出件尚未生成时记 WARN 不计失败。

用法：
  D:\\工作\\audit\\.venv\\Scripts\\python.exe tools\\reports\\verify_templates.py
"""

import io
import json
import os
import sys
import zipfile
import xml.etree.ElementTree as ET

HERE = os.path.dirname(os.path.abspath(__file__))
WS = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, HERE)
import caliber_profile as CP  # noqa: E402
import std_tables as ST       # noqa: E402  国标表样规格（列头/分段的唯一事实源）

# 我们的表号 → 国标表名（2024 口径的表号体系是章节式 表E.x，不能按表号找；见 std_tables 注释）
STD_MAP = {
    ("2013", "表-09"): "综合单价分析表",
    ("2013", "表-11"): "总价措施项目清单与计价表",
    ("2024", "表-11"): "措施项目清单计价表",
}


def _nz(x):
    return "" if x is None else str(x)


def _t05_fill(cal, key):
    """调表-05 填数器取现值（唯一实现，不在此处另算一份）。失败返回 None 并让判据报红。"""
    try:
        import fill_t05_header as F05
        return F05.fill_for_caliber(cal, key)
    except Exception:                                             # noqa: BLE001
        return None


def _std_spec(cal, key):
    """取该口径该表的国标规格；无对应表样返回 None（不猜、不套用别的口径）。"""
    name = STD_MAP.get((cal, key))
    if not name:
        return None
    for t in ST.tables_of(cal):
        if (t.get("name") or "") == name:
            return t
    return None


def _norm_head(h):
    """去掉〔待核实〕〔源表〕一类口径标记后逐字比：标记是出件级别，不是表头本体。"""
    import re
    return re.sub(r"〔[^〕]*〕", "", str(h)).strip()


def _std_leaves(spec):
    """国标表头的叶子列：有合并组头（如 金额（元）下分 综合单价/合价）时取子列名，否则取本名。"""
    heads = spec.get("heads") or []
    if not heads:
        return []
    r0 = [_nz(x) for x in heads[0]]
    r1 = [_nz(x) for x in (heads[1] if len(heads) > 1 else [None] * len(r0))]
    out = []
    for i, h in enumerate(r0):
        sub = r1[i] if i < len(r1) else ""
        leaf = sub or h
        if leaf:
            out.append(leaf)
    return out

TPL_DIR = os.path.join(HERE, "template", "caliber")
INDEX = os.path.join(TPL_DIR, "_index.json")
OUT_ROOT = os.path.join(WS, "out", "reports", "caliber")
CALS = ("2013", "2024")
NS = {"table": "urn:oasis:names:tc:opendocument:xmlns:table:1.0",
      "office": "urn:oasis:names:tc:opendocument:xmlns:office:1.0",
      "text": "urn:oasis:names:tc:opendocument:xmlns:text:1.0"}

OK, BAD, WARN = [], [], []


def chk(name, cond, detail=""):
    (OK if cond else BAD).append(name)
    print("%-66s %s %s" % (name, "PASS" if cond else "FAIL", "" if cond else detail))


def warn(name, detail=""):
    WARN.append(name)
    print("%-66s WARN %s" % (name, detail))


def _cell_text(cell):
    return "".join("".join(p.itertext()) for p in cell.findall("text:p", NS)).strip()


def ods_sheet(path):
    """返回 (列数, 行文本矩阵, 数值型单元格数, 去标签全文)。行按出现顺序，合并单元格展开。"""
    with zipfile.ZipFile(path) as z:
        xml = z.read("content.xml").decode("utf-8", "replace")
    root = ET.fromstring(xml)
    raw_text = " ".join(root.itertext())
    table = root.find(".//table:table", NS)
    if table is None:
        return 0, [], 0, raw_text
    # 列定义会写成 number-columns-repeated，必须展开才是真实列数
    ncols = 0
    for col in table.findall("table:table-column", NS):
        ncols += min(int(col.get("{%s}number-columns-repeated" % NS["table"], "1") or 1), 64)
    rows, numeric = [], 0
    for row_el in table.findall("table:table-row", NS):
        cells = []
        for cell in list(row_el):
            if cell.tag not in ("{%s}table-cell" % NS["table"],
                                "{%s}covered-table-cell" % NS["table"]):
                continue
            rep = int(cell.get("{%s}number-columns-repeated" % NS["table"], "1") or 1)
            rep = min(rep, 64)
            if cell.get("{%s}value-type" % NS["office"]) in ("float", "currency",
                                                             "percentage"):
                numeric += 1
            txt = _cell_text(cell)
            cells.extend([txt] * rep)
        rows.append(cells)
    return ncols, rows, numeric, raw_text


def header_row(rows, key, ncols, heads=None):
    """定位列头行：按口径包表头**文本匹配**找，不写死行号。

    表-05 等表在列头之上还有抬头区（①价源／②匹配率／③入库期），
    行号会随抬头行数变化，固定取 rows[2] 会取到抬头行。
    """
    if key == "表-01" or not heads:
        return []
    want = list(heads)
    for row in rows:
        got = (row + [""] * len(want))[:len(want)]
        if got == want:
            return got
    return (rows[2] + [""] * ncols)[:ncols] if len(rows) > 2 else None


def main():
    if not os.path.exists(INDEX):
        print("MISSING %s（先跑 make_templates.py）" % INDEX)
        return 2
    obj = json.load(io.open(INDEX, encoding="utf-8"))
    ent_all = obj.get("templates") or {}
    keys = [t[0] for t in CP.TABLES]
    print("模板索引：%s（generated_at=%s，%d 表 × %d 口径）"
          % (os.path.relpath(INDEX, WS), obj.get("generated_at"), len(keys), len(CALS)))

    for cal in CALS:
        c = CP.CALIBERS[cal]
        for key in keys:
            ent = (ent_all.get(cal) or {}).get(key)
            rel = ent["path"] if ent else "template\\caliber\\%s_%s.ods" % (key, cal)
            tpl = os.path.join(WS, rel)
            if not (ent and os.path.exists(tpl)):
                chk("%s %-6s 模板存在" % (cal, key), False, rel)
                continue
            heads = CP.headers_of(cal, key)
            ncols, rows, numeric, text = ods_sheet(tpl)

            # ① 索引与文件一致
            chk("%s %-6s 模板存在（%s）" % (cal, key, rel), True)

            # ② 口径：标题 / 声明 / 出件级别
            chk("%s %-6s 标题=口径包 title_of" % (cal, key),
                CP.title_of(cal, key) in text, CP.title_of(cal, key))
            chk("%s %-6s 声明句在件内" % (cal, key),
                c["declarations"][0][:24] in text, c["declarations"][0][:24])
            chk("%s %-6s 出件级别在件内（%s）" % (cal, key, c["issue_level"]),
                c["issue_level"] in text, "")

            # ② 口径：表头逐字 + 列宽数（分段表按"最宽段的列数"核，平表按表头列数核）
            _blk = CP.blocks_of(cal, key)
            if _blk:
                _w = max(len(b["heads"][0]) for b in _blk)
                chk("%s %-6s 列宽数=最宽段列数（%d）" % (cal, key, _w),
                    ncols == _w, "列宽=%d 段宽=%d" % (ncols, _w))
            elif heads:
                got = header_row(rows, key, ncols, heads)
                chk("%s %-6s 表头 %d 列逐字=口径包" % (cal, key, len(heads)),
                    got is not None and got == heads,
                    "模板=%s" % (got if got != heads else ""))
                chk("%s %-6s 列宽数=列数（%d）" % (cal, key, len(heads)),
                    ncols == len(heads), "列宽=%d 表头=%d" % (ncols, len(heads)))
            else:
                firsts = [r[0] for r in rows[2:] if r and r[0]]
                want = ent.get("t01_keys") or []
                miss = [k for k in want if k not in firsts]
                chk("%s %-6s 表-01 口径字段 %d 项齐" % (cal, key, len(want)),
                    bool(want) and not miss, "缺=%s" % miss[:3])
                # 只看字段行，页脚行是合并单元格、不该装值
                vals = {r[0]: "".join(r[1:]) for r in rows[2:] if r and r[0] in want}
                bad_v = [k for k in want if "{{" not in vals.get(k, "")]
                chk("%s %-6s 表-01 值列均为 {{占位}}" % (cal, key),
                    bool(want) and not bad_v, "缺占位=%s" % bad_v[:3])

            # ③ 待核实口径
            if cal == "2024":
                chk("%s %-6s 含「待核实」且声明不出审定件" % (cal, key),
                    "待核实" in text and "不得作为审定依据" in text, "")
            else:
                chk("%s %-6s 不含「待核实」" % (cal, key), "待核实" not in text, "")

            # ③d 国标表样体例（2026-11-16 增）：表-11 列头逐字＝国标叶子列；表-09 分段＝国标 blocks。
            # 判据取 std_tables（国标表样规格库），不在本文件里抄一份列头。
            _sp = _std_spec(cal, key)
            if _sp:
                _blks = _sp.get("blocks") or []
                if _blks:
                    _titles = [_nz(b.get("title")) for b in _blks if b.get("title")]
                    _miss = [t for t in _titles if t not in text]
                    chk("%s %-6s 分 %d 段、段名＝国标 %s"
                        % (cal, key, len(_blks), _sp.get("sec")),
                        not _miss, "缺段名=%s" % _miss)
                    _b1 = [b for b in _blks if b.get("title")][0]
                    _leaves = _std_leaves({"heads": _b1["heads"]})
                    _lack = [x for x in _leaves if x not in text]
                    chk("%s %-6s 组成明细段列头 %d 项＝国标 %s"
                        % (cal, key, len(_leaves), _sp.get("sec")),
                        not _lack, "缺列头=%s" % _lack)
                else:
                    _want = _std_leaves(_sp)
                    _got = [_norm_head(x) for x in (heads or [])]
                    chk("%s %-6s 列头 %d 项＝国标 %s 逐字"
                        % (cal, key, len(_want), _sp.get("sec")),
                        _got[:len(_want)] == _want,
                        "我们的=%s 国标=%s" % (_got, _want))
            elif key == "表-09":
                # 2026-11-16：此条原为 WARN「2024 无国标对应表样」，长期挂着没人处理。
                # 现在改成正式判据：依据已落到表样库（NO_MEANING），且出件必须自报「自定表样」。
                _reg = (ST.NO_MEANING.get("表-09") or {}).get("2024") or ""
                chk("%s 表-09 无国标表样·依据已在表样库登记（%s）" % (cal, _reg[:20]),
                    _reg.startswith("（无"), "登记=%r" % _reg)

            # ③b 抬头区（表-05：①价源／②匹配率／③入库期），顺序也要对
            hlines = CP.header_lines_of(cal, key)
            if hlines:
                miss_h = [x[:16] for x in hlines if x not in text]
                chk("%s %-6s 抬头 %d 行逐字在件内" % (cal, key, len(hlines)),
                    not miss_h, "缺=%s" % miss_h)
                pos = [text.find(x) for x in hlines]
                chk("%s %-6s 抬头顺序（期级→池级→匹配率三行）" % (cal, key),
                    all(p >= 0 for p in pos) and pos == sorted(pos), str(pos))
                chk("%s %-6s 抬头在列头之上" % (cal, key),
                    text.find(hlines[0]) < text.find(heads[0]) if heads else False,
                    "抬头位置=%s 列头位置=%s" % (
                        text.find(hlines[0]), text.find(heads[0]) if heads else "?"))

            # ③c 表尾固定句（表-05 三句），顺序固定、不得合并成一行
            flines = CP.foot_lines_of(cal, key)
            if flines:
                miss_f = [x[:16] for x in flines if x not in text]
                chk("%s %-6s 表尾 %d 句逐字在件内" % (cal, key, len(flines)),
                    not miss_f, "缺=%s" % miss_f)
                fpos = [text.find(x) for x in flines]
                chk("%s %-6s 表尾顺序固定" % (cal, key),
                    all(p >= 0 for p in fpos) and fpos == sorted(fpos), str(fpos))
                if cal == "2024":
                    chk("%s %-6s 表尾三句均带〔2024 待核实〕" % (cal, key),
                        all("〔2024 待核实〕" in x for x in flines), "")

            # ④ 模板不装数
            chk("%s %-6s 无数值型单元格（金额只由出件填）" % (cal, key),
                numeric == 0, "数值单元格=%d" % numeric)

            # ⑤ 与出件同构
            out_ods = os.path.join(OUT_ROOT, cal, "%s_%s.ods" % (key, cal))
            if not os.path.exists(out_ods):
                warn("%s %-6s 出件同构未核（out 尚未生成 %s）" % (cal, key,
                                                         os.path.basename(out_ods)))
                continue
            o_ncols, o_rows, _n, o_text = ods_sheet(out_ods)
            if _blk:
                _want_t = [_nz(b.get("title")) for b in _blk if b.get("title")]
                _b1 = [b for b in _blk if b.get("title")][0]
                _lv = _std_leaves({"heads": _b1["heads"]})
                _lack_o = [x for x in (_want_t + _lv) if x not in o_text]
                chk("%s %-6s 出件含国标段名与组成明细列头" % (cal, key),
                    not _lack_o, "缺=%s" % _lack_o)
                _miss_o = [x[:12] for x in (hlines + flines) if x not in o_text]
                if _miss_o:
                    warn("%s %-6s 出件尚未带抬头/表尾 %d 条（重生成出件后转 PASS）"
                         % (cal, key, len(_miss_o)))
            elif heads:
                o_got = header_row(o_rows, key, o_ncols, heads)
                chk("%s %-6s 出件表头与模板逐字同构" % (cal, key),
                    o_got == heads, "出件=%s" % (o_got if o_got != heads else ""))
                # 抬头/表尾：2026-11-16 起不再记 WARN，改为对着**填数器现值**判（能红能绿）。
                # 判据三条：①已填行逐字在件内 ②件内无字面占位 ③缺源说明在件内、且每个已用槽的值
                # 都能在件里找到（防止「抬头写 679、库已改成 680」这种漂移）。
                if key == "表-05":
                    chk("%s 表-05 出件无字面占位（不得印 {{…}}）" % cal,
                        "{{" not in o_text, "")
                    hf = _t05_fill(cal, key)
                    if hf is None:
                        chk("%s 表-05 填数器可调用" % cal, False, "fill_t05_header 导入失败")
                    else:
                        _want = list(hf.header_lines) + list(hf.foot_lines)
                        _lack = [x[:14] for x in _want if x not in o_text]
                        chk("%s 表-05 出件抬头 %d 行 + 表尾 %d 句＝填数器现值"
                            % (cal, len(hf.header_lines), len(hf.foot_lines)),
                            bool(_want) and not _lack, "缺=%s" % _lack)
                        _notes = hf.note_lines()
                        _nlack = [x[:14] for x in _notes if x not in o_text]
                        chk("%s 表-05 出件含填数来源与缺源说明 %d 行" % (cal, len(_notes)),
                            bool(_notes) and not _nlack, "缺=%s" % _nlack)
                        _vals = {k: v for k, v in hf.slots.items() if k in hf.used}
                        _vmiss = [k for k, v in _vals.items() if str(v) not in o_text]
                        chk("%s 表-05 抬头每个槽值都能在件内找到（%d 槽）"
                            % (cal, len(_vals)), not _vmiss, "缺值=%s" % _vmiss[:4])
                else:
                    _miss_o = [x[:12] for x in (hlines + flines) if x not in o_text]
                    if _miss_o:
                        warn("%s %-6s 出件尚未带抬头/表尾 %d 条（重生成出件后转 PASS）"
                             % (cal, key, len(_miss_o)))
                # 2024 表-09 无国标表样 → 出件必须自报「自定」，否则会被当国标表引用
                _sn = CP.std_note_of(cal, key)
                if _sn:
                    chk("%s %-6s 出件含表样声明（自定/非国标）" % (cal, key),
                        _sn in o_text, "缺声明=%r" % _sn[:20])
            else:
                chk("%s %-6s 出件标题与模板一致" % (cal, key),
                    CP.title_of(cal, key) in o_text, "")

    print("TEMPLATE_VERIFY_RESULT=%s pass=%d fail=%d warn=%d"
          % ("PASS" if not BAD else "FAIL", len(OK), len(BAD), len(WARN)))
    print("效力：自洽性检查（模板 vs 出件同构）——结构一致，不含金额核对。")
    return 0 if not BAD else 1


if __name__ == "__main__":
    sys.exit(main())
