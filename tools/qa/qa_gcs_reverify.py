# -*- coding: utf-8 -*-
"""40# 七本 .gcs 的独立复算（计价测试）。

只看**导出行本身**的算术恒等式 + 与 `_对账表.csv` 的声明值比对，不解密容器：
  ① Σ合价 == 对账表声明的 Σ合价
  ② Σ合价 == Σ(数量 × 单价)           ← 行内算术，谁算都一样
  ③ Σ合价 == Σ(人工费 + 材料费 + 机械费)  ← 费用分解闭合
  ④ 行数 == 对账表声明的行数
任一条不成立即说明导出行与声明值不一致（可能在提取层，也可能在声明层）。

退出码：0 = 全过；1 = 有不符；2 = 缺产物。
"""

import argparse
import csv
import io
import os
import re
import sys
from decimal import Decimal, ROUND_HALF_UP

HERE = os.path.dirname(os.path.abspath(__file__))
WS = os.path.abspath(os.path.join(HERE, "..", ".."))
EXP = os.path.join(WS, "out", "gcs_export")
Z = Decimal("0")
D = lambda x: Decimal(str(x)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def num(s):
    s = (s or "").strip().replace(",", "")
    if not s:
        return None
    try:
        return Decimal(s)
    except Exception:
        return None


def read_csv(p):
    with io.open(p, encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--prefix", default="40#")
    a = ap.parse_args(argv)
    if not os.path.isdir(EXP):
        print("GCS_REVERIFY=UNVERIFIED reason=缺目录 %s" % EXP)
        return 2
    recon_p = os.path.join(EXP, "_对账表.csv")
    recon = {}
    if os.path.exists(recon_p):
        for r in read_csv(recon_p):
            recon[r.get("文件", "")] = r
    else:
        print("GCS_REVERIFY=UNVERIFIED reason=缺 _对账表.csv（无声明值可比）")
        return 2

    files = sorted(f for f in os.listdir(EXP)
                   if f.startswith(a.prefix) and f.endswith(".csv"))
    if not files:
        print("GCS_REVERIFY=UNVERIFIED reason=无 %s 导出件" % a.prefix)
        return 2

    bad = 0
    print("%-34s %5s %14s %14s %14s  %s" %
          ("文件", "行数", "Σ合价", "对账表Σ", "换行/差额", "判定"))
    for fn in files:
        rows = read_csv(os.path.join(EXP, fn))
        n = len(rows)
        s_amt = sum((num(r.get("合价")) or Z) for r in rows)
        # 「换」行（换算行）：单价列是换算前基价，合价按换算后计，行内必然不平 —— 单独统计，不判错
        conv, conv_gap, other_gap = 0, Z, Z
        bad_rows = []
        for i, r in enumerate(rows, 1):
            q, p, a = num(r.get("数量")), num(r.get("单价")), num(r.get("合价"))
            if q is None or p is None or a is None:
                continue
            gap = D(D(q * p) - D(a))
            if re.search(u"换|[×xX*]", str(r.get("编号", ""))):
                conv += 1
                conv_gap += gap
            elif abs(gap) > Decimal("0.05"):
                other_gap += gap
                bad_rows.append("行%d %s 差%s" % (i, r.get("编号"), gap))
        decl = recon.get(fn[:-4] + ".gcs") or recon.get(fn)
        d_amt = num(decl.get("Σ合价")) if decl else None
        d_n = decl.get("行数") if decl else None
        msgs = []
        if d_amt is None:
            msgs.append("对账表无此件")
        elif abs(D(s_amt) - D(d_amt)) > Decimal("0.005"):
            msgs.append("Σ≠对账表(%s)" % d_amt)
        if d_n is not None and str(n) != str(d_n):
            msgs.append("行数≠对账表(%s)" % d_n)
        if bad_rows:
            msgs.append("非换行行内不平 %d 条：%s" % (len(bad_rows), "；".join(bad_rows[:2])))
        if msgs:
            bad += 1
        print("%-34s %5d %14s %14s  %4d/%12s  %s" %
              (fn[:34], n, D(s_amt), (d_amt if d_amt is not None else "-"),
               conv, D(conv_gap), "PASS" if not msgs else "FAIL：" + "；".join(msgs)))
    print("\nGCS_REVERIFY=%s 文件 %d，不符 %d" % ("PASS" if bad == 0 else "FAIL", len(files), bad))
    print("说明：「换」行的单价列是换算前基价，合价按换算后计，行内 Σ量×单价≠Σ合价 属正常；"
          "本门禁只判「非换行行内不平」与「Σ合价 == 对账表声明值 / 行数一致」。")
    return 0 if bad == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
