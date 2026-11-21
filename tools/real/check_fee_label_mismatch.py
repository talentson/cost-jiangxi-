# -*- coding: utf-8 -*-
r"""D1 引擎侧复核：死表标签 vs 费用文件原文，逐组合逐行比（只读）。

用途：界面改 `write_table04` 之前，先用同一份口径量化「改完会修掉哪几行」；
外援报的是成品件现象（011 市政建筑 I/J/L 三行错），这里是引擎侧逐行对照。

用法：python tools\real\check_fee_label_mismatch.py
"""
import sys

WS = r"D:\dsh\计价软件"
sys.path.insert(0, WS)
from tools.engine import fee_program as FP                       # noqa: E402
from tools.engine.pricing import PROFESSION_LIB, fee_labels_2008  # noqa: E402
from tools.pricing_cli import FEE_LABELS                          # noqa: E402

# 专业名不再手写：从费用文件目录里取「可载入」全集（与 count_profile_universe.py 同口径），
# 免得又一次出现「40 子集 vs 44 全集」两个范围。2026-11-19 实测可载入 44 个组合。
SKIP = {"多专业汇总", "费用汇总-18清单", "多专业汇总-园林"}


def _professions():
    files = {FP._clean(r["__file"]) for r in FP._rows_2004()}
    names = set()
    for f in files:
        p = f.split("__")
        if len(p) >= 5 and p[1] == "费用文件" and p[2] in ("一般计税", "简易计税"):
            n = p[-1].rsplit(".", 1)[0]
            if n not in SKIP:
                names.add(n)
    return sorted(names)


def _norm(s: str) -> str:
    """同义归一：只抹掉不改变含义的差异，**不改任何含义**。

    - 「其中：」前缀（死表为了排版加的）
    - 全角/半角括号
    - 「工程造价」≡「总造价」（同义措辞，外援 2026-11-19 点过）
    """
    s = (s or "").strip().replace("其中：", "").replace("其中:", "")
    s = s.replace("（", "(").replace("）", ")")
    if s in ("工程造价", "总造价"):
        return "总造价"
    return s


def main() -> int:
    total_bad = 0
    total_real = 0
    for tax in ("一般计税", "简易计税"):
        for prof in _professions():
            try:
                labels, order = fee_labels_2008(prof, tax)
                prog = FP.load_program_2004(prof, tax)
            except FP.FeeProgramError:
                continue
            bad = [(c, FEE_LABELS.get(c, c), labels[c])
                   for c in order if c in FEE_LABELS and FEE_LABELS[c] != labels[c]]
            real = [b for b in bad if _norm(b[1]) != _norm(b[2])]
            total_bad += len(bad)
            total_real += len(real)
            flag = "★%d(真%d)" % (len(bad), len(real)) if bad else " 0"
            print("%-22s %-5s 总键=%s  不一致 %s" % (prof, tax, prog.total_key, flag))
            for code, old, new in real:
                print("      %-3s 死表=%-14s 原文=%s" % (code, old, new))
    print("-" * 78)
    print("TOTAL_MISMATCH=%d  TOTAL_MEANING_WRONG=%d" % (total_bad, total_real))
    return 0


if __name__ == "__main__":
    sys.exit(main())
