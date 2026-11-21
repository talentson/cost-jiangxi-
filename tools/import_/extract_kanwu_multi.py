# -*- coding: utf-8 -*-
"""多份勘误表统一抽取（只读）：自适应找表头行，输出与 2004 同构的条目 CSV。

为什么要自适应：各份版式不同（实测）
  2004年消耗量定额勘误表.xls   R000 标题 / R001 表头 / 数据从 R002
  2002年市政定额勘误表.xls     R000 标题 / R001「上册」/ R002 表头 / 数据从 R003
  2006年市政定额勘误表.xls     市政定额页 R000 标题 / R001 表头 / 数据从 R002
                              市政费用页 R000 标题 / **无表头，数据从 R001 开始**
⇒ 不能写死行号：找含「页码」与「定额编号」的行当表头；找不到就按 5 列直接收（费用表那种）。

产物 out\\勘误_2004\\勘误条目_市政.csv（2002 + 2006 市政）
"""
import csv
import io
import os
import re
import sys
from pathlib import Path

WS = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(WS))
from tools.import_.gbq_xls import read_workbook, to_rows  # noqa: E402

NAS = Path(r"\\DXP4800-3B0F\personal_folder\工作空间\工程\资料包\建筑法规\勘误表")
OUT = WS / "out" / "勘误_2004"
NUM_RE = re.compile(r"^-?\d+(?:\.\d+)?$")

SOURCES = [
    ("2002市政", NAS / "2002年市政定额勘误表.xls"),
    ("2006市政", NAS / "2006年市政定额勘误表.xls"),
]


def norm_code(s):
    if not s:
        return ""
    s = s.strip()
    for ch in ("\u2014", "\u2013", "\u2212", "\uff0d", "\u30fc"):
        s = s.replace(ch, "-")
    return s.replace(" ", "")


def toks(s):
    return [t for t in re.split(r"[\s\u3000]+", str(s or "").strip()) if t]


def find_header(rows, nr):
    for i in range(min(nr, 8)):
        line = "".join(str(v) for v in rows[i])
        if "页码" in line and "定额编号" in line:
            return i
    return -1


def main():
    if not OUT.is_dir():
        OUT.mkdir(parents=True, exist_ok=True)
    all_rows = []
    for tag, path in SOURCES:
        if not path.is_file():
            print("SKIP 缺文件：%s" % path)
            continue
        wb = read_workbook(str(path))
        for s in (wb.get("sheets") or []):
            rows, nr, nc = to_rows(s["cells"])
            if nr == 0:
                continue
            h = find_header(rows, nr)
            start = h + 1 if h >= 0 else 1
            page = code = part = ""
            n = 0
            for i in range(start, nr):
                cells = (list(rows[i]) + ["", "", "", "", ""])[:5]
                pg, cd, pt, wr, rt = [("" if c is None else str(c).strip()) for c in cells]
                if not any([pg, cd, pt, wr, rt]):
                    continue
                if pg:
                    page = pg
                if cd:
                    code = norm_code(cd)
                if pt:
                    part = pt
                hp, hw, hr = toks(part), toks(wr), toks(rt)
                allnum = all(NUM_RE.match(x) for x in hw + hr) if (hw or hr) else False
                align = (len(hp) == len(hw) == len(hr)) and allnum and len(hp) > 0
                if not (hw or hr):
                    kind = "无数值"
                elif not allnum:
                    kind = "文本/删除类"
                elif "基价" in part:
                    kind = "基价"
                elif "材料单价" in part or part.startswith("单价"):
                    kind = "材料单价"
                else:
                    kind = "其它数值"
                all_rows.append({
                    "来源": tag, "sheet": s["name"], "源行号": "R%03d" % i,
                    "页码": page, "定额编号": code, "部位": part, "误": wr, "正": rt,
                    "部位项数": len(hp), "误项数": len(hw), "正项数": len(hr),
                    "可自动比": "是" if align else "否", "类别": kind,
                })
                n += 1
            print("  %s / %s：表头行=%s 数据从 R%03d ｜ 收 %d 条" % (tag, s["name"], h, start, n))
    cols = ["来源", "sheet", "源行号", "页码", "定额编号", "部位", "误", "正",
            "部位项数", "误项数", "正项数", "可自动比", "类别"]
    f = OUT / "勘误条目_市政.csv"
    with io.open(f, "w", encoding="utf-8-sig", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=cols)
        w.writeheader()
        w.writerows(all_rows)
    from collections import Counter
    print()
    print("合计 %d 条" % len(all_rows))
    print("按来源：%s" % dict(Counter(r["来源"] for r in all_rows)))
    print("按类别：%s" % dict(Counter(r["类别"] for r in all_rows)))
    print("基价类可自动比 = %d" % sum(1 for r in all_rows if r["类别"] == "基价" and r["可自动比"] == "是"))
    print("OUT=%s" % f)
    return 0


if __name__ == "__main__":
    os.environ.setdefault("PYTHONUTF8", "1")
    sys.exit(main())
