# -*- coding: utf-8 -*-
r"""中间键也随族变：同一字母在不同族代表不同费项（只读）。

起因（Chief 2026-11-19）：总键有四种已记；这次发现**中间键也按族变**——
建筑族 `J`=其他费、`K`=进项税额；市政族 `J`=进项税额、`K`=销项税额。
按字母含义写死任何一处都会错。

用法：python tools\real\dump_fee_key_meanings.py
输出：每个字母在各族里的行名（去重后并列），标出「含义不唯一」的字母。
"""
import sys
from collections import defaultdict

WS = r"D:\dsh\计价软件"
sys.path.insert(0, WS)
from tools.engine import fee_program as FP   # noqa: E402

FAMILIES = [
    ("建筑族 建筑/一般", "建筑工程", "一般计税"),
    ("建筑族 建筑/简易", "建筑工程", "简易计税"),
    ("市政族 市政建筑/一般", "市政建筑工程", "一般计税"),
    ("市政族 市政建筑/简易", "市政建筑工程", "简易计税"),
    ("园林 /一般", "园林工程", "一般计税"),
    ("轨交 明挖/一般", "明挖工程", "一般计税"),
    ("轨交 明挖/简易", "明挖工程", "简易计税"),
]


def main() -> int:
    per = {}
    letters = defaultdict(set)
    for label, prof, tax in FAMILIES:
        try:
            prog = FP.load_program_2004(prof, tax)
        except FP.FeeProgramError as exc:
            print("跳过 %s：%s" % (label, exc))
            continue
        m = {s.code: s.name for s in prog.steps}
        per[label] = m
        for code, name in m.items():
            letters[code].add(name)

    print("字母 → 出现的行名（不同族）")
    for code in sorted(letters, key=lambda c: (len(c), c)):
        names = sorted(letters[code])
        flag = "  ← 含义不唯一（%d 种）" % len(names) if len(names) > 1 else ""
        print("  %-4s %s%s" % (code, " ｜ ".join(names), flag))

    print("\n逐族对照（关键字母）：")
    heads = ["I", "J", "K", "L", "M"]
    print("  %-22s %s" % ("族", "  ".join("%-14s" % h for h in heads)))
    for label, m in per.items():
        print("  %-22s %s" % (label, "  ".join("%-14s" % (m.get(h, "—") or "—")[:14]
                                              for h in heads)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
