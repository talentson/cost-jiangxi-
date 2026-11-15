# -*- coding: utf-8 -*-
"""表-05 列宽串列自查（两阶段：LO 侧填数出 PDF → venv 侧按坐标核版面）。

① 子进程跑 `gen_reports.py --fill-05 <tmp>`（lo_uno import 会切解释器，必须分进程）；
② 用 pymupdf 的 word 坐标判版面，三条硬判据：
   A. PDF 不得出现 ###（列太窄时 Calc 会显示 #）；
   B. 每条材料的 6 个数字（数量/定额价/信息价/价差单价/价差合计）必须都在件内；
   C. 同一 y 带内的数字/文本词不得横向重叠 >15%（重叠即串列）。
产物只落 out\\_t05_check\\。退出码 0=通过 1=不合格 2=缺件。
"""
import json
import os
import re
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
# 本脚本可放 tools\reports\ 或 _tmp\：两种位置都能算出工作区根
WS = (os.path.dirname(os.path.dirname(HERE))
      if os.path.basename(HERE) == "reports" else os.path.dirname(HERE))
OUT = os.path.join(WS, "out", "_t05_check")
GEN = os.path.join(WS, "tools", "reports", "gen_reports.py")
PY = sys.executable
NUM = re.compile(r"^[\d,]+(\.\d+)?$")
OK, BAD = [], []


def chk(name, cond, detail=""):
    (OK if cond else BAD).append(name)
    print("%-50s %s %s" % (name, "PASS" if cond else "FAIL", "" if cond else detail))


def main():
    if not os.path.exists(GEN):
        print("MISSING %s" % GEN)
        return 2
    os.makedirs(OUT, exist_ok=True)
    env = os.environ.copy()
    env["PYTHONUTF8"] = "1"
    p = subprocess.run([PY, GEN, "--fill-05", OUT], capture_output=True, timeout=300,
                       env=env)
    chk("填数出件 rc=0", p.returncode == 0,
        (p.stderr or b"").decode("utf-8", "replace")[-400:])
    pdf = os.path.join(OUT, "表-05_主要材料及价差.pdf")
    js = os.path.join(OUT, "fill05_data.json")
    if not (p.returncode == 0 and os.path.exists(pdf) and os.path.exists(js)):
        print("T05_COLUMN_CHECK=FAIL 无 PDF/数据")
        return 1

    import pymupdf
    doc = pymupdf.open(pdf)
    text = "".join(pg.get_text() for pg in doc)
    words = doc[0].get_text("words")      # (x0,y0,x1,y1,word,block,line,no)
    doc.close()

    chk("列宽够用：PDF 无 ###", "###" not in text, "出现 ###（列太窄）")

    with open(js, encoding="utf-8") as f:
        mats = json.load(f)["materials"]
    alltext = text.replace("\n", "")
    miss = []
    for m in mats:
        for k, fmt in (("qty", "{:g}"), ("price", "{:,.2f}"), ("info", "{:,.2f}"),
                       ("diff", "{:,.2f}"), ("diff_amount", "{:,.2f}")):
            s = fmt.format(float(m[k]))
            if s not in alltext:
                miss.append((m["name"], k, s))
    chk("每条材料 5 个数字全在件内（%d 种）" % len(mats), not miss, str(miss[:4]))

    # C. 同一 y 带内横向重叠 → 串列
    rows = {}
    for w in words:
        x0, y0, x1, y1, t = w[0], w[1], w[2], w[3], w[4]
        if not t.strip():
            continue
        rows.setdefault(round(y0 / 3.0), []).append((x0, x1, t))
    overlaps = []
    for band, ws in rows.items():
        if sum(1 for w in ws if NUM.match(w[2])) < 2:
            continue      # 只看数据行（≥2 个数字）；抬头/表尾是可换行说明文字，不判
        ws.sort()
        for i in range(len(ws) - 1):
            a, b = ws[i], ws[i + 1]
            ov = min(a[1], b[1]) - max(a[0], b[0])
            if ov > 0 and ov > 0.15 * min(a[1] - a[0], b[1] - b[0]):
                overlaps.append((band, a[2], b[2], round(ov, 1)))
    chk("同一行内词不横向重叠（无串列）", not overlaps, str(overlaps[:3]))

    # 数字词高度一致（换行会把高度翻倍）
    nums = [w for w in words if NUM.match(w[4])]
    hs = sorted({round(w[3] - w[1], 1) for w in nums})
    chk("数字词未换行（高度种类=%s）" % hs, len(hs) <= 2, str(hs))

    print("T05_COLUMN_CHECK=%s pass=%d fail=%d out=%s"
          % ("PASS" if not BAD else "FAIL", len(OK), len(BAD), OUT))
    return 0 if not BAD else 1


if __name__ == "__main__":
    sys.exit(main())
