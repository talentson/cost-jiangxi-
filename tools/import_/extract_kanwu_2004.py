# -*- coding: utf-8 -*-
"""《2004年消耗量定额勘误表.xls》→ 结构化条目 CSV（只读源件，不写库）。

源：samples\\规范参考\\NAS\\2004年消耗量定额勘误表.xls（60,416 B，4 个 sheet）

三个必须处理的坑（2026-11-19 实测）：
  ① 定额编号里**全角 `—`(U+2014) 与半角 `-` 混用**（`A4—105` / `A7-164`），必须归一
  ② 页码与定额编号**大量留空 = 继承上一条**（如 R022 只有编号与数值）
  ③ 「误」「正」两列常有 **2–3 个数并排**（`3489.13    2724.31` = 基价 材料费），
     与「部位」列的项名一一对应；**项数对不齐就不能自动比**，标「需人工」

产物 out\\勘误_2004\\勘误条目.csv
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

XLS = WS / "samples" / "规范参考" / "NAS" / "2004年消耗量定额勘误表.xls"
OUT = WS / "out" / "勘误_2004"

NUM_RE = re.compile(r"^-?\d+(?:\.\d+)?$")


def norm_code(s):
    """定额编号归一：全角破折号/长横统一成半角 '-'，去空格。"""
    if not s:
        return ""
    s = s.strip()
    for ch in ("\u2014", "\u2013", "\u2212", "\uff0d", "\u30fc"):
        s = s.replace(ch, "-")
    return s.replace(" ", "")


def toks(s):
    """按空白切成若干 token（不做数值转换，保留原文）。"""
    if s is None:
        return []
    return [t for t in re.split(r"[\s\u3000]+", str(s).strip()) if t]


def main():
    if not XLS.is_file():
        print("FAIL 缺源件：%s" % XLS)
        return 2
    OUT.mkdir(parents=True, exist_ok=True)
    wb = read_workbook(str(XLS))
    rows_out = []
    stats = {}
    for s in (wb.get("sheets") or []):
        name = s["name"]
        rows, nr, nc = to_rows(s["cells"])
        page = code = part = ""
        n_sheet = 0
        # 跳过标题行与表头行（前两行）
        for i in range(nr):
            if i < 2:
                continue
            cells = (list(rows[i]) + ["", "", "", "", ""])[:5]
            pg, cd, pt, wr, rt = [("" if c is None else str(c).strip()) for c in cells]
            if not any([pg, cd, pt, wr, rt]):
                continue
            # 继承：页码 / 编号 / 部位
            if pg:
                page = pg
            if cd:
                code = norm_code(cd)
            if pt:
                part = pt
            hp = toks(part)
            hw = toks(wr)
            hr = toks(rt)
            allnum = all(NUM_RE.match(x) for x in hw + hr) if (hw or hr) else False
            align = (len(hp) == len(hw) == len(hr)) and allnum and len(hp) > 0
            # 分类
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
            rows_out.append({
                "sheet": name, "源行号": "R%03d" % i, "页码": page, "定额编号": code,
                "部位": part, "误": wr, "正": rt,
                "部位项数": len(hp), "误项数": len(hw), "正项数": len(hr),
                "可自动比": "是" if align else "否",
                "类别": kind,
            })
            n_sheet += 1
        stats[name] = n_sheet

    cols = ["sheet", "源行号", "页码", "定额编号", "部位", "误", "正",
            "部位项数", "误项数", "正项数", "可自动比", "类别"]
    f = OUT / "勘误条目.csv"
    with io.open(f, "w", encoding="utf-8-sig", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=cols)
        w.writeheader()
        w.writerows(rows_out)

    from collections import Counter
    print("SHEETS=%s" % stats)
    print("总条目=%d" % len(rows_out))
    print("按类别：%s" % dict(Counter(r["类别"] for r in rows_out)))
    print("可自动比=%d ｜ 需人工=%d"
          % (sum(1 for r in rows_out if r["可自动比"] == "是"),
             sum(1 for r in rows_out if r["可自动比"] == "否")))
    print("基价类可自动比=%d" % sum(1 for r in rows_out
                                if r["类别"] == "基价" and r["可自动比"] == "是"))
    print("OUT=%s" % f)
    return 0


if __name__ == "__main__":
    os.environ.setdefault("PYTHONUTF8", "1")
    sys.exit(main())
