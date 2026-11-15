# -*- coding: utf-8 -*-
"""把双口径出件装订成《竣工结算报表出件册》（封面 + 口径与同源声明 + 目录 + 正文 + 页码）。

输入：out\\reports\\caliber\\<口径>\\*.pdf 与 caliber_data.json（金额/口径/同源 hash 的唯一来源）
输出：out\\reports\\book\\报表出件册_<口径>.pdf + 出件册_manifest_<口径>.json

纪律：
  ① 本脚本**只读**出件与 caliber_data.json，不改任何报表产物；金额一律从 JSON 取，不手写；
  ② 每一册都印同源 sha256 前 8 位，与 verify_caliber.py 的口径一致；
  ③ 2024 口径册封面/声明/目录页均标「待核实·不出审定件」，不得当作审定件散发。

用法：
  D:\\工作\\audit\\.venv\\Scripts\\python.exe tools\\reports\\make_report_book.py
  （加 --caliber 2013 / 2024 只装一本）
"""

import argparse
import io
import json
import os
import re
import sys

import pymupdf

HERE = os.path.dirname(os.path.abspath(__file__))
WS = (os.path.dirname(os.path.dirname(HERE))
      if os.path.basename(HERE) == "reports" else os.path.dirname(HERE))
ROOT = os.path.join(WS, "out", "reports", "caliber")
DATA = os.path.join(ROOT, "caliber_data.json")
OUT = os.path.join(WS, "out", "reports", "book")
FONT = "china-s"          # 内置简体中文字体：文件小、文本可提取（但数字等宽会散开）
LATIN = "helv"            # 数字/金额/英文用 Helvetica，比例字形才好看
W, H = 595, 842           # A4 竖版（横向表页会自带缩放到 842 宽，装订后自动适配）
TODAY = "2026-11-12"

# 分段渲染：ASCII 段用 Helvetica（比例），非 ASCII 段用内置 CJK 字体。
# 不用 fontfile 嵌入系统雅黑——实测每页都嵌一份，一本册子会从 2 MB 涨到 58 MB，
# 且文本抽取会散掉（目录页码核对都过不了）。
_RUN = re.compile(r"[\x00-\x7f]+|[^\x00-\x7f]+")


def _rw(s, size):
    fn = LATIN if s[:1] < "\x80" else FONT
    return pymupdf.get_text_length(s, fontname=fn, fontsize=size)

# 装订顺序：(文件键, 目录标题)
ORDER = [
    ("表-01", "表-01  总说明"),
    ("表-05", "表-05  主要材料及价差汇总表"),
    ("表-08", "表-08  分部分项工程和单价措施项目清单与计价表"),
    ("表-09", "表-09  综合单价分析表"),
    ("表-11", "表-11  总价措施项目清单与计价表"),
    ("表-10", "表-10  综合单价调整表（首审 v1→v2）"),
    ("结算汇总", "竣工结算汇总表"),
    ("审减对比", "送审 vs 审定 审减对比表（首审）"),
    ("复审对比", "首审 vs 复审 对比表（上轮/本轮/累计）"),
]
REPORTS = [("首审", "竣工结算审核报告（首审）"), ("复审", "竣工结算复审报告（复审）")]


def fm(x):
    return "{:,.2f}".format(float(x))


def _w(s, size):
    return sum(_rw(r, size) for r in _RUN.findall(s))


def text(page, x, y, s, size=10.5, bold=False, center_to=None):
    if center_to:
        x = (center_to - _w(s, size)) / 2
    for r in _RUN.findall(s):
        if r[:1] < "\x80":
            page.insert_text((x, y), r, fontname=(LATIN if not bold else "hebo"),
                             fontsize=size)
        else:
            page.insert_text((x, y), r, fontname=FONT, fontsize=size)
        x += _rw(r, size)


def make_cover(cal, obj):
    ent = obj["calibers"][cal]
    payload = obj["payload"]
    t1, t2, t3 = payload["settle"]["v1"], payload["settle"]["v2"], payload["settle"]["v3"]
    page = pymupdf.open()
    pg = page.new_page(width=W, height=H)
    pending = cal == "2024"
    text(pg, 0, 150, "竣工结算报表出件册", 26, center_to=W)
    text(pg, 0, 185, "（%s 口径）" % cal, 14, center_to=W)
    if pending:
        pg.draw_rect(pymupdf.Rect(150, 205, W - 150, 240), color=(0.7, 0, 0), width=1.2)
        text(pg, 0, 228, "待核实 · 不出审定件 · 不得作为审定依据", 11, center_to=W)
    y = 300
    lines = [
        "工程名称：某单层门房工程（P2 合成样例，非真实工程）",
        "计价口径：%s" % ent["label"],
        "出件级别：%s" % ent["issue_level"],
        "送审金额：%s 元" % fm(t1["M"]),
        "审定金额：%s" % (fm(t2["M"]) + " 元" if not pending else "待核实（九册费率未定）"),
        "复审金额：%s" % (fm(t3["M"]) + " 元" if not pending else "待核实（九册费率未定）"),
        ("%s：%s 元" % ("首审审减" if not pending else "源表首审审减（2013 口径）",
                       fm(float(t1["M"]) - float(t2["M"])))
         + ("" if not pending else "，仅作结构参考")),
        "装订日期：%s" % TODAY,
    ]
    for s in lines:
        text(pg, 80, y, s, 11)
        y += 26
    text(pg, 80, y + 20, "同源文件：out\\reports\\caliber\\caliber_data.json", 9)
    text(pg, 80, y + 38, "源 sha256 前 8 位：%s" % obj["source_hash"], 10)
    text(pg, 80, H - 70, "编制：计价文书（Bot）　装订：tools\\reports\\make_report_book.py", 8.5)
    return page


def make_declaration(cal, obj):
    ent = obj["calibers"][cal]
    page = pymupdf.open()
    pg = page.new_page(width=W, height=H)
    text(pg, 0, 90, "口径与同源声明", 18, center_to=W)
    y = 140
    blocks = [
        "一、口径",
        "　%s" % ent["label"],
        "　总价措施：%s（%d 项）；规费：%s" % (
            "／".join(ent["measures"]), len(ent["measures"]),
            "单列" if ent["guifei"] else "无独立行（并入人工费调整）"),
        "　金额取值方式：%s" % ("引擎复算，Decimal 两位四舍五入"
                          if ent["amount_mode"] == "computed"
                          else "九册费率与计量单位待核实，金额列一律「待核实」"),
        "",
        "二、数字同源",
        "　本册所有金额取自同一次引擎产出：caliber_data.json（sha256 前 8 位 %s）。"
        % obj["source_hash"],
        "　每张表页脚印同一 hash；tools\\reports\\verify_caliber.py 重算 payload 后逐份核对，差一位即 FAIL。",
        "　模板不含任何金额：tools\\reports\\template\\caliber\\*.ods 只定义版式与抬头，"
        "表头/抬头/表尾取自 caliber_profile.py。",
        "",
        "三、装订顺序",
        "　表-01 → 表-05 → 表-08 → 表-09 → 表-11 → 表-10 → 结算汇总 → 审减对比 → 复审对比 → 首审报告 → 复审报告。",
        "",
        "四、口径边界",
    ]
    if cal == "2024":
        blocks += [
            "　2024 口径九册费率与计量单位待核实：金额列一律「待核实」，无价材料「待询价」不进合计；",
            "　本册只出结构，附 2013 源表数作对照，不得作为审定依据、不得替代审定件。",
        ]
    else:
        blocks += [
            "　表-05 是基期价差表，不是审减金额，不得与审核报告审减额相加；",
            "　分部分项审减只认审减对比表与审核报告附表，两处金额与汇总表差 0.00 才成立。",
        ]
    for s in blocks:
        text(pg, 60, y, s, 10.5)
        y += 22
    text(pg, 60, H - 88, "本册按当前出件装订；出件重生成（例如表-05 补抬头）后需重跑 "
                         "tools\\reports\\make_report_book.py 再装一次。", 8.5)
    text(pg, 60, H - 60, "声明日期：%s" % TODAY, 9)
    return page


def make_toc(cal, entries, start_page):
    page = pymupdf.open()
    pg = page.new_page(width=W, height=H)
    text(pg, 0, 90, "目　　录", 18, center_to=W)
    if cal == "2024":
        text(pg, 0, 118, "（2024 口径·待核实·不出审定件）", 10, center_to=W)
    y = 160
    for name, pno, npages in entries:
        text(pg, 70, y, name, 10.5)
        right = "第 %d 页（%d 页）" % (pno, npages) if npages else "第 %d 页" % pno
        text(pg, W - 70 - _w(right, 10.5), y, right, 10.5)
        y += 24
    return page


def build(cal, obj):
    src_dir = os.path.join(ROOT, cal)
    files = obj["files"][cal]
    items = []
    for key, title in ORDER:
        p = files[key]["pdf"]
        if not os.path.exists(p):
            p = os.path.join(src_dir, "%s_%s.pdf" % (key, cal))
        items.append((title, p))
    for which, title in REPORTS:
        ent = files["报告"].get(which)
        if not ent:
            continue
        p = ent[2] if len(ent) > 2 else ent[-1]
        items.append((title, p))

    # 每份源件页数 → 目录页码（封面 1 + 声明 2 + 目录 3 起算）
    counts = []
    for title, p in items:
        if not os.path.exists(p):
            raise SystemExit("缺出件：%s" % p)
        with pymupdf.open(p) as d:
            counts.append(d.page_count)
    first = 4
    entries, acc = [], first
    for (title, _p), n in zip(items, counts):
        entries.append((title, acc, n))
        acc += n

    out = pymupdf.open()
    out.insert_pdf(make_cover(cal, obj))
    out.insert_pdf(make_declaration(cal, obj))
    out.insert_pdf(make_toc(cal, entries, first))
    for _title, p in items:
        with pymupdf.open(p) as d:
            out.insert_pdf(d)

    total = out.page_count
    labels = {"2013": "报表出件册_2013.pdf", "2024": "报表出件册_2024.pdf"}
    os.makedirs(OUT, exist_ok=True)
    path = os.path.join(OUT, labels[cal])
    out.set_metadata({"title": "竣工结算报表出件册（%s 口径）" % cal,
                      "author": "计价文书（Bot）",
                      "subject": "source_hash=%s" % obj["source_hash"]})
    out.save(path, garbage=3, deflate=True)
    out.close()

    # 页码与核对（重开一次，边核边盖页码）
    doc = pymupdf.open(path)
    for i, pg in enumerate(doc, start=1):
        r = pg.rect
        cx = r.width / 2
        # 源件（出件表）页脚自带「第 x 页」。按词的 bbox 精确盖白：只盖页脚中心带里
        # 真正有字的区域，不动表格边线（横版表的下框线常常就压在这条带上）。
        hits = [pymupdf.Rect(w[:4]) for w in pg.get_text("words")
                if w[3] > r.height - 50 and cx - 130 < w[0] < cx + 130]
        if hits:
            cover = hits[0]
            for b in hits[1:]:
                cover |= b
            cover = pymupdf.Rect(cover.x0 - 6, cover.y0 - 4,
                                 cover.x1 + 6, cover.y1 + 4)
            pg.draw_rect(cover, color=None, fill=(1, 1, 1), overlay=True)
        s = "第 %d 页 / 共 %d 页" % (i, total)
        text(pg, 0, r.height - 16, s, 8, center_to=r.width)
    doc.saveIncr()
    doc.close()

    man = {
        "caliber": cal,
        "issue_level": obj["calibers"][cal]["issue_level"],
        "source_hash": obj["source_hash"],
        "book": path,
        "pages_total": total,
        "entries": [{"title": t, "start_page": p, "pages": n,
                     "src": os.path.relpath(s, WS)}
                    for (t, p, n), (_t2, s) in zip(entries, items)],
        "built_at": TODAY,
    }
    mp = os.path.join(OUT, "出件册_manifest_%s.json" % cal)
    with io.open(mp, "w", encoding="utf-8") as f:
        json.dump(man, f, ensure_ascii=False, indent=1)
    return path, man


def verify(path, man):
    """门禁：页数、目录标题与页码、封面 hash、禁止句。"""
    bad = []
    doc = pymupdf.open(path)
    if doc.page_count != man["pages_total"]:
        bad.append("页数 %d != manifest %d" % (doc.page_count, man["pages_total"]))
    full = "".join(p.get_text() for p in doc)
    if man["source_hash"] not in full:
        bad.append("封面/声明页缺同源 hash")
    for e in man["entries"]:
        if e["title"].split("  ")[0] not in full:
            bad.append("目录缺 %s" % e["title"])
    # 目录页码必须与 manifest 一致（抽查首页那条）
    first = man["entries"][0]
    if "第 %d 页" % first["start_page"] not in full:
        bad.append("目录页码未落版（期望第 %d 页）" % first["start_page"])
    if man["caliber"] == "2024" and "待核实" not in full[:2000]:
        bad.append("2024 册首三页未标待核实")
    if man["caliber"] == "2013" and "待核实" in doc[1].get_text():
        bad.append("2013 册声明页出现待核实")
    doc.close()
    return bad


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--caliber", choices=["2013", "2024"], default=None)
    a = ap.parse_args(argv)
    if not os.path.exists(DATA):
        print("MISSING %s（先跑 gen_caliber_reports.py）" % DATA)
        return 2
    obj = json.load(io.open(DATA, encoding="utf-8"))
    cals = [a.caliber] if a.caliber else ["2013", "2024"]
    rc = 0
    for cal in cals:
        path, man = build(cal, obj)
        bad = verify(path, man)
        size = os.path.getsize(path)
        print("%-5s %s  页=%d  份=%d  %.0f KB  hash=%s"
              % (cal, os.path.basename(path), man["pages_total"],
                 len(man["entries"]), size / 1024.0, man["source_hash"]))
        if bad:
            rc = 1
            for b in bad:
                print("   FAIL %s" % b)
    print("REPORT_BOOK_RESULT=%s calibers=%s out=%s"
          % ("PASS" if rc == 0 else "FAIL", ",".join(cals), OUT))
    return rc


if __name__ == "__main__":
    sys.exit(main())
