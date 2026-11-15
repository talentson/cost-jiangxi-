# -*- coding: utf-8 -*-
"""从两版规范的 OCR 文本里抽「表样候选」：表号、表名、列头行、表下注、签章栏。

OCR 产物：out\\std\\ocr_<版本>\\<名>.ocr.txt，页分隔为 "===== 第N页 ====="。
本脚本只产候选（JSON + MD），不直接改规格库——列头顺序仍需人核，回填由人工确认后进行。

判据：
  · 以「表-XX」单独成行或行内含「表-XX」定位表号行；
  · 表名行 = 表号前 1–3 行里最长、且含"表"字结尾的那行；
  · 列头 = 表名之后、首次出现 4 位以上数字行之前，含「序号」或以 2+ 个表格词开头的行；
  · 注 = "注：" 开头的行；签章 = 含「签章」的行。
"""
import io
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
WS = (os.path.dirname(os.path.dirname(HERE))
      if os.path.basename(HERE) == "reports" else os.path.dirname(HERE))
OUT = os.path.join(WS, "out", "std")

SRC = {
    "2013": os.path.join(OUT, "ocr_2013", "GB 50500-2013 建设工程工程量清单计价规范.ocr.txt"),
    "2024": os.path.join(OUT, "ocr_2024", "建设工程工程量清单计价标准.ocr.txt"),
}
PAGE = re.compile(r"^=+\s*第\s*(\d+)\s*页\s*=+\s*$")
# 2013：连续编号「表-05」；2024：章节式编号「表E.1 / 表G.2」
TABNO_LEGACY = re.compile(r"^表\s*[-－—]\s*(\d{1,2})\s*$")
TABNO_SEC = re.compile(r"表\s*([A-Z])\s*[.．]\s*(\d{1,2})")
KEYWORDS = ("序号", "项目编码", "项目名称", "计量单位", "工程量", "金额", "备注",
            "定额编号", "材料", "单位", "数量", "单价", "合价", "费率", "计算基础")


def pages_of(path):
    out, cur, no = [], [], 1
    for line in io.open(path, encoding="utf-8", errors="replace"):
        m = PAGE.match(line.strip())
        if m:
            if cur:
                out.append((no, cur))
            no, cur = int(m.group(1)), []
            continue
        cur.append(line.rstrip("\n"))
    if cur:
        out.append((no, cur))
    return out


def score_head(line):
    toks = [t for t in re.split(r"\s+", line.strip()) if t]
    hits = sum(1 for t in toks if any(k in t for k in KEYWORDS))
    return len(toks), hits


def extract(version, path):
    if not os.path.exists(path):
        return []
    pages = pages_of(path)
    cands = []
    for idx, (pno, lines) in enumerate(pages):
        for i, ln in enumerate(lines):
            s = ln.strip()
            m = TABNO_LEGACY.match(s)
            tab = None
            if m:
                tab = "表-%s" % m.group(1)
                rest = ""
            else:
                m2 = TABNO_SEC.search(s)
                if not m2:
                    continue
                tab = "表%s.%s" % (m2.group(1), m2.group(2))
                rest = s[m2.end():].strip(" 　：:")
            # 表名：2024 常与表号同行；否则往回找
            name = rest if len(rest) >= 4 else None
            if name is None:
                for k in range(i - 1, max(-1, i - 5), -1):
                    t = lines[k].strip()
                    if len(t) >= 6 and ("表" in t or "汇总" in t or "计价" in t):
                        name = t
                        break
            # 列头：往后找第一条像表头的行（含序号/关键词≥2）
            head, head_i = None, None
            for k in range(i + 1, min(len(lines), i + 25)):
                t = lines[k].strip()
                nt, hits = score_head(t)
                if nt >= 3 and hits >= 2:
                    head, head_i = t, k
                    break
            notes = [l.strip() for l in lines if l.strip().startswith(("注：", "注:"))]
            sig = [l.strip() for l in lines if "签章" in l]
            cands.append({
                "version": version, "page": pno,
                "tabno_in_text": tab,
                "page_over": idx + 1,
                "name": name, "head_raw": head,
                "notes": notes[:3], "sig": sig[:6],
            })
    return cands


def main():
    allc = {}
    for v, p in SRC.items():
        c = extract(v, p)
        allc[v] = c
        print("%-5s 候选 %d 条" % (v, len(c)))
    jp = os.path.join(OUT, "std_table_candidates.json")
    with io.open(jp, "w", encoding="utf-8") as f:
        json.dump(allc, f, ensure_ascii=False, indent=1)

    md = [u"# 表样候选（从 OCR 抽取，需人核）\n"]
    for v, c in allc.items():
        md.append(u"\n## %s（%d 条）\n" % (v, len(c)))
        md.append(u"| PDF页 | 正文页 | 表号 | 表名 | 列头（OCR 原文） |\n|---|---|---|---|---|")
        for x in c:
            md.append(u"| %d | %d | %s | %s | %s |"
                      % (x["page"], x["page_over"], x["tabno_in_text"],
                         (x["name"] or "")[:28], (x["head_raw"] or "")[:80]))
    mp = os.path.join(OUT, "表样候选清单.md")
    io.open(mp, "w", encoding="utf-8").write("\n".join(md))
    print("候选：%s / %s" % (os.path.relpath(jp, WS), os.path.relpath(mp, WS)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
