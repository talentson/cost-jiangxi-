# -*- coding: utf-8 -*-
"""GB 50500-2008 附录 A–F「工程量计算规则」整表抽取（按**表格网格**取单元格，精确到格）。

为什么按网格：2008 PDF 的表格边框是「零高/零宽矩形」画的（横线 height=0、竖线 width=0），
用它们能还原精确的行列边界；每个单元格内的词按坐标归位，避免文本流的「特征/工程内容」混淆
与「计量单位连字」问题。

输出：out\\std\\rules\\2008_rules.csv（附录/章节/表号/编码/名称/项目特征/计量单位/工程量计算规则/工程内容/PDF页/置信）
      out\\std\\rules\\2008_rules_summary.json
"""

import csv
import io
import json
import os
import re
import sys

import pymupdf

HERE = os.path.dirname(os.path.abspath(__file__))
WS = (os.path.dirname(os.path.dirname(HERE))
      if os.path.basename(HERE) == "reports" else os.path.dirname(HERE))
OUT = os.path.join(WS, "std_rules_out")
OUT = os.path.join(WS, "out", "std", "rules")
PDF = sys.argv[1] if len(sys.argv) > 1 else r"C:\Users\admin\Desktop\GB50500-2008.pdf"

CODE = re.compile(r"^\d{9}$|^\d{12}$")
TAB_TITLE = re.compile(r"表([A-F])\.(\d+)\.(\d+)")
HEAD_CELLS = {"项目编码", "项目名称", "项目特征", "计量单位", "工程量计算规则",
              "工程内容", "计量 单位"}
UNIT = re.compile(r"^(m2|m3|m²|m³|m|kg|t|个|套|项|台|组|座|只|张|束|榀|处|根|块|樘|km|"
                  r"10m|100m|100m2|100m3|延长米|系统|点|次|件|片|付|对|双|副|\d+m)$")


def grid(page):
    xs, ys = set(), set()
    for d in page.get_drawings():
        for it in d["items"]:
            if it[0] != "re":
                continue
            r = it[1]
            if r.width <= 0.6:
                xs.add(round(r.x0, 1))
            if r.height <= 0.6:
                ys.add(round(r.y0, 1))
    xs = sorted(xs)
    ys = sorted(ys)
    # 去抖：相距 < 1.5 的边界合并
    def dedupe(v):
        out = []
        for x in v:
            if not out or x - out[-1] > 1.5:
                out.append(x)
        return out
    return dedupe(xs), dedupe(ys)


def cell_text(words, x0, y0, x1, y1):
    got = [w for w in words
           if x0 - 1 <= (w[0] + w[2]) / 2 <= x1 + 1 and y0 - 1 <= (w[1] + w[3]) / 2 <= y1 + 1]
    got.sort(key=lambda w: (round(w[1], 1), w[0]))
    return "".join(w[4] for w in got)


def parse(pdf):
    doc = pymupdf.open(pdf)
    rows, sec, cur = [], {"app": None, "sec": None, "tab": None}, None

    def flush():
        nonlocal cur
        if cur:
            rows.append(cur)
            cur = None

    for page in doc:
        txt = page.get_text()
        m = TAB_TITLE.search(txt)
        if m:
            sec = {"app": m.group(1), "sec": "%s.%s.%s" % (m.group(1), m.group(2), m.group(3)),
                   "tab": m.group(0)}
        if sec["app"] is None:
            continue
        xs, ys = grid(page)
        if len(xs) < 4 or len(ys) < 3:
            continue
        words = page.get_text("words")
        colmap = None      # 列名 → 单元格下标（每页按该页表头重建，避开合并列错位）
        for j in range(len(ys) - 1):
            cells = [cell_text(words, xs[i], ys[j], xs[i + 1], ys[j + 1])
                     for i in range(len(xs) - 1)]
            if not any(c.strip() for c in cells):
                continue
            flat = [c.strip().replace(" ", "") for c in cells]
            hdr_hits = sum(1 for k in ("项目编码", "项目名称", "项目特征", "计量单位",
                                       "工程量计算规则", "工程内容") if any(k in c for c in flat))
            if hdr_hits >= 4:
                cm = {}
                # 先按整名匹配，再按关键字兜底（安装表里「工程量计算规则」常被拆成两个单元格）
                for i, c in enumerate(flat):
                    for key, field in (("项目编码", "编码"), ("项目名称", "名称"),
                                       ("项目特征", "项目特征"), ("计量单位", "计量单位"),
                                       ("工程量计算规则", "工程量计算规则"),
                                       ("工程内容", "工程内容")):
                        if key in c and field not in cm:
                            cm[field] = i
                for i, c in enumerate(flat):
                    for kw, field in (("编码", "编码"), ("名称", "名称"), ("特征", "项目特征"),
                                      ("单位", "计量单位"), ("规则", "工程量计算规则"),
                                      ("内容", "工程内容")):
                        if kw in c and field not in cm:
                            cm[field] = i
                colmap = cm
                continue
            if colmap is None or "编码" not in colmap:
                continue
            code = cells[colmap["编码"]].strip() if colmap["编码"] < len(cells) else ""
            if CODE.match(code):
                flush()
                cur = {"附录": sec["app"], "章节": sec["sec"], "表号": sec["tab"],
                       "编码": code, "PDF页": page.number + 1}
                for f in ("名称", "项目特征", "计量单位", "工程量计算规则", "工程内容"):
                    i = colmap.get(f)
                    cur[f] = cells[i].strip() if (i is not None and i < len(cells)) else ""
            elif cur is not None:
                for f in ("名称", "项目特征", "计量单位", "工程量计算规则", "工程内容"):
                    i = colmap.get(f)
                    if i is None or i >= len(cells):
                        continue
                    t = cells[i].strip()
                    if t:
                        cur[f] = (cur[f] + t) if cur[f] else t
    flush()
    doc.close()
    return rows


def norm_unit(u):
    """上标单位在 PDF 里被拆成两行（m + 2），按 y 排序后成 "2m"/"3m"，归一为 m2/m3。"""
    u = (u or "").replace(" ", "").strip()
    m = re.match(r"^(\d)(m|kg|t|个|套|项|台|组|座|只|根|块|樘)$", u)
    if m:
        return m.group(2) + m.group(1)
    m = re.match(r"^(m|kg|t)(\d)$", u)
    if m:
        return m.group(1) + m.group(2)
    return u.replace("²", "2").replace("³", "3")


def guess_unit(rule):
    """单元格里没有单位时，按计算规则的表述推单位（标注为推断，不计入 high）。"""
    if not rule:
        return ""
    if "以面积计算" in rule or "以展开面积" in rule or "水平投影面积" in rule:
        return "m2"
    if "以体积计算" in rule or "以体积" in rule:
        return "m3"
    if "以长度计算" in rule or "延长米" in rule or "以中心线长度" in rule:
        return "m"
    if "以质量计算" in rule or "以重量计算" in rule or "以吨" in rule:
        return "t"
    if "以数量计算" in rule or "数量计算" in rule:
        return "个"
    return ""


POLLUTE = ("工程量清单项目设置及工程量计算规则", "应按表", "表C.", "表D.", "表E.", "表F.")


def clean_rule(rule):
    """把续行拼接时吃进来的表标题/页眉截掉。"""
    for p in POLLUTE:
        i = rule.find(p)
        if i > 0:
            rule = rule[:i]
    return rule.strip()


def main():
    if not os.path.exists(PDF):
        print("MISSING %s" % PDF)
        return 2
    rows = parse(PDF)
    n_guess = n_empty = 0
    for r in rows:
        r["工程量计算规则"] = clean_rule(r["工程量计算规则"] or "")
        u = norm_unit(r["计量单位"])
        if u:
            r["计量单位"], r["单位来源"] = u, "格内"
        else:
            g = guess_unit(r["工程量计算规则"])
            if g:
                r["计量单位"], r["单位来源"] = g, "推断"
                n_guess += 1
            else:
                r["计量单位"], r["单位来源"] = "", "缺"
                n_empty += 1
        r["置信"] = "pending"
    # 二遍：计量单位列在合并单元格里只出现一次（同表成块），按同表承接补齐
    last = {}
    for r in rows:
        t = r["表号"]
        if r["单位来源"] == "格内":
            last[t] = r["计量单位"]
        elif r["单位来源"] == "缺" and last.get(t):
            r["计量单位"], r["单位来源"] = last[t], "承接"
    for r in rows:
        rule = r["工程量计算规则"]
        base = (bool(r["名称"]) and len(r["名称"]) <= 20 and bool(rule)
                and not re.match(r"^[\d.\s]+$", rule)
                and any(k in rule for k in ("按", "以", "计算", "图示")))
        if not base or r["单位来源"] == "缺":
            r["置信"] = "low"
        elif r["单位来源"] == "格内":
            r["置信"] = "high"
        else:
            r["置信"] = "mid"
    os.makedirs(OUT, exist_ok=True)
    fields = ["附录", "章节", "表号", "编码", "名称", "项目特征", "计量单位", "单位来源",
              "工程量计算规则", "工程内容", "PDF页", "置信"]
    cp = os.path.join(OUT, "2008_rules.csv")
    with io.open(cp, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields)
        w.writeheader()
        w.writerows(rows)
    by = {}
    for r in rows:
        d = by.setdefault(r["附录"], {"条目": 0, "high": 0, "low": 0, "章节": set()})
        d["条目"] += 1
        d["high" if r["置信"] == "high" else "low"] += 1
        d["章节"].add(r["章节"])
    summ = {a: {"条目": v["条目"], "章节数": len(v["章节"]), "high": v["high"],
                "low": v["low"]} for a, v in sorted(by.items())}
    json.dump({"source": PDF, "total": len(rows), "by_appendix": summ, "fields": fields},
              io.open(os.path.join(OUT, "2008_rules_summary.json"), "w", encoding="utf-8"),
              ensure_ascii=False, indent=1)
    print("条目 %d：%s" % (len(rows), ", ".join("%s=%d" % (a, v["条目"])
                                                for a, v in sorted(summ.items()))))
    print("高置信 %d / 低置信 %d" % (sum(v["high"] for v in summ.values()),
                                     sum(v["low"] for v in summ.values())))
    print("RULES_2008=PASS %s" % os.path.relpath(cp, WS))
    return 0


if __name__ == "__main__":
    sys.exit(main())
