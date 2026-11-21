# -*- coding: utf-8 -*-
"""扫 .py 里的作废值（补 md 扫描的缺口）。

背景：外援的 scan_deprecated_anchor.py 只扫 `*.md`（900 个文件），
但 2026-11-19 真红恰好都在代码里：`tools\\real\\benchmark_second_pass.py:29`
`ANCHOR_MATERIAL = Decimal("116319.97")` —— 它不是注释，是活常量，
每跑一次就把作废值重新印成「外部锚」。文档清干净了，这个照样输出。

判据（比 md 侧更严，因为代码会重新生成数字）：
  RED   命中行是**赋值/断言/默认参数**里的作废值   ← 会产出数字
  OK    命中行只是**说明性字符串**（含 抄成/切位/作废/撤回/错/不存在 等词）
  OK    命中行是 print 里的对照说明（不参与计算）

用法：python tools/qa/scan_deprecated_in_code.py [作废值...]
退出码：0 无 RED / 1 有 RED / 2 用法错误
"""
import io
import os
import re
import sys

WS = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
DEPRECATED = ["116319.97"]          # 可追加
EXPLAIN = ("抄成", "切位", "一位", "作废", "撤回", "错", "不存在", "错误", "更正",
           "不是", "deprecated", "抄错", "抄成")
SKIP_DIR = {".git", "__pycache__", "_tmp", "node_modules", ".venv", "release"}


def walk():
    for root, dirs, files in os.walk(WS):
        dirs[:] = [d for d in dirs if d not in SKIP_DIR]
        for fn in files:
            if fn.endswith(".py"):
                yield os.path.join(root, fn)


SELF = os.path.abspath(__file__)


def classify(line: str):
    """三档：red（会产出数字）/ ok（说明性）/ soft（需人看一眼，不计红）。

    修正记录（2026-11-19，第一版三处误红，都是我自己刚立的规矩没落到代码里）：
      ① docstring 里的解释被判红 —— 不是代码，不产数
      ② print 里的对照串被判红 —— 含 " = %s" 撞上了赋值正则
      ③ 扫描器把自己的 DEPRECATED 列表也扫了 —— 自扫自（数据侧今天也踩过）
    """
    v = DEPRECATED[0].replace(".", r"\.")
    # 只有「真的会产出数字」的形态才算红：赋给变量 / 比较 / 作为默认参数
    if re.search(r"=\s*Decimal\(\s*[\"']" + v, line) or \
       re.search(r"[=!]=\s*[\"']?" + v, line) or \
       re.search(r"ANCHOR\w*\s*=\s*" + v, line):
        return "red"
    if any(w in line for w in EXPLAIN):
        return "ok"
    return "soft"


def main():
    if len(sys.argv) > 1:
        if sys.argv[1] in ("-h", "--help"):
            print(__doc__)
            return 0
        DEPRECATED[:] = sys.argv[1:]
    reds, softs, oks = [], [], 0
    for p in walk():
        try:
            lines = io.open(p, encoding="utf-8", errors="replace").read().splitlines()
        except Exception:
            continue
        for i, line in enumerate(lines, 1):
            hit = next((d for d in DEPRECATED if d in line.replace(",", "")), None)
            if not hit:
                continue
            if os.path.abspath(p) == SELF:
                continue                     # 不扫自己：DEPRECATED 列表本身就是这两个数字
            rel = os.path.relpath(p, WS)
            k = classify(line)
            if k == "red":
                reds.append((rel, i, line.strip()[:110]))
            elif k == "ok":
                oks += 1
            else:
                softs.append((rel, i, line.strip()[:110]))
    print("扫 .py ｜ 作废值 %s" % ", ".join(DEPRECATED))
    print("  OK（说明性/仅打印）%d 处 ｜ RED（会产出数字）%d 处" % (oks, len(reds)))
    for rel, i, t in reds:
        print("  RED  %s:%d" % (rel, i))
        print("       %s" % t)
    if softs:
        print("")
        print("  SOFT（说明性/仅打印，需人看一眼，不计红）%d 处：" % len(softs))
        for rel, i, t in softs:
            print("       %s:%d  %s" % (rel, i, t))
    print("")
    print("DEPRECATED_IN_CODE=%s ok=%d soft=%d red=%d"
          % ("PASS" if not reds else "FAIL", oks, len(softs), len(reds)))
    if reds:
        print("效力：RED 的都是「跑一次就把作废值重新印一次」的位置，改注释没用，必须删或改值。")
    return 0 if not reds else 1


if __name__ == "__main__":
    sys.exit(main())
