# -*- coding: utf-8 -*-
r"""口径核对：2004 费用程序的「专业×计税」全集到底有多少（只读）。

起因（2026-11-19）：引擎 02 写 40 组合（20 专业×2），外援报 44 组合（22×2）。
差 4 不是谁数错，是**统计范围**不同：
  · 引擎口径：只取 `定额计价工料法__费用文件__{计税}__13清单04定额__*`（20 个专业名，含轨交 7 族）
  · 全集口径：所有 `__费用文件__` 目录（含 园林绿化养护、城市照明设施养护维修、
    金属构件制安、建筑工程机械大型土石方、市政工程机械大型土石方 等只在别的目录出现的名字）

本脚本把三种范围并列打印，让每个数都带范围。

用法：python tools\real\count_profile_universe.py
"""
import sys

WS = r"D:\dsh\计价软件"
sys.path.insert(0, WS)
from tools.engine import fee_program as FP   # noqa: E402

SKIP = {"多专业汇总", "费用汇总-18清单", "费用汇总", "多专业汇总-园林"}


def names_by_scope():
    files = {FP._clean(r["__file"]) for r in FP._rows_2004()}
    narrow = {"一般计税": set(), "简易计税": set()}
    wide = {"一般计税": set(), "简易计税": set()}
    for f in files:
        p = f.split("__")
        if len(p) < 5 or p[1] != "费用文件" or p[2] not in narrow:
            continue
        name = p[-1].rsplit(".", 1)[0]
        if name in SKIP:
            continue
        wide[p[2]].add(name)
        if p[3] == "13清单04定额":
            narrow[p[2]].add(name)
    return narrow, wide


def main() -> int:
    narrow, wide = names_by_scope()
    for label, scope in (("引擎 02 §6.4.1 口径（13清单04定额 目录）", narrow),
                         ("全集口径（所有 __费用文件__ 目录）", wide)):
        print("%s" % label)
        for tax in ("一般计税", "简易计税"):
            print("   %-5s %d 个专业名" % (tax, len(scope[tax])))
        print("   组合合计 %d" % (len(scope["一般计税"]) + len(scope["简易计税"])))
    extra = (wide["一般计税"] | wide["简易计税"]) - (narrow["一般计税"] | narrow["简易计税"])
    print("\n只在全集里出现的专业名（%d）：%s" % (len(extra), "、".join(sorted(extra))))

    print("\n逐个试 load_program_2004（能否真载入）:")
    ok = 0
    fail = []
    dist = {}
    for name in sorted(wide["一般计税"] | wide["简易计税"]):
        for tax in ("一般计税", "简易计税"):
            try:
                prog = FP.load_program_2004(name, tax)
                ok += 1
                dist[prog.total_key] = dist.get(prog.total_key, 0) + 1
            except FP.FeeProgramError as exc:
                fail.append((name, tax, str(exc)[:40]))
    print("   可载入 %d 个组合；载不到 %d 个" % (ok, len(fail)))
    print("   可载入集合的总键分布：%s"
          % " / ".join("%s=%d" % (k, dist[k]) for k in sorted(dist)))
    for name, tax, why in fail:
        print("      载不到 %-24s %s  %s" % (name, tax, why))
    return 0


if __name__ == "__main__":
    sys.exit(main())
