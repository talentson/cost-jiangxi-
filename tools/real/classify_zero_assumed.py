# -*- coding: utf-8 -*-
r"""定性：园林费用程序里 7 个 zero_assumed 变量分别属于哪一类（只读）。

问题（Chief 2026-11-19 派）：园林 rc=0、能出件，但 zero_assumed 有 7 个公式变量取 0：
    CLJXSJ / FBF_ZJF / JXJXSJ / RCJJC / RGJC / SBJXSJ / ZCJXSJ
要分清：① 工程级参数（没发生就该是 0，合法） ② 该有却没取到（要披露）

做法：对每个变量列出「引用它的行」、该行的语义，以及这个变量能不能由库内数据直接推出。

用法：python tools\real\classify_zero_assumed.py
"""
import sys

WS = r"D:\dsh\计价软件"
sys.path.insert(0, WS)
from tools.engine import fee_program as FP   # noqa: E402

VARS = ["CLJXSJ", "FBF_ZJF", "JXJXSJ", "RCJJC", "RGJC", "SBJXSJ", "ZCJXSJ"]


def main() -> int:
    prog = FP.load_program_2004("园林工程", "一般计税")
    print("程序：%s（%d 行）" % (prog.file_key, len(prog.steps)))
    for v in VARS:
        users = [s for s in prog.steps if v in (s.base or "")]
        print("\n%s：" % v)
        for s in users:
            print("   被 %-4s %-20s 引用 → base=%s" % (s.code, s.name, s.base))
        if not users:
            print("   （本程序没有任何行引用它）")
    return 0


if __name__ == "__main__":
    sys.exit(main())
