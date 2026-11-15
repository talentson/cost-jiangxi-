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

            # ② 口径：表头逐字 + 列宽数
            if heads:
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
            if heads:
                o_got = header_row(o_rows, key, o_ncols, heads)
                chk("%s %-6s 出件表头与模板逐字同构" % (cal, key),
                    o_got == heads, "出件=%s" % (o_got if o_got != heads else ""))
                # 出件还没重生成时，抬头/表尾先记 WARN（不是模板的错）
                miss_o = [x[:12] for x in (hlines + flines) if x not in o_text]
                if miss_o:
                    warn("%s %-6s 出件尚未带抬头/表尾 %d 条（重生成出件后转 PASS）"
                         % (cal, key, len(miss_o)))
            else:
                chk("%s %-6s 出件标题与模板一致" % (cal, key),
                    CP.title_of(cal, key) in o_text, "")

    print("TEMPLATE_VERIFY_RESULT=%s pass=%d fail=%d warn=%d"
          % ("PASS" if not BAD else "FAIL", len(OK), len(BAD), len(WARN)))
    return 0 if not BAD else 1


if __name__ == "__main__":
    sys.exit(main())
