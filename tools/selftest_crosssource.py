# -*- coding: utf-8 -*-
"""四处数字同源横比断言（表-05 / 未覆盖附表 / gate JSON / 报告正文）。

退出码：0 全绿 / 1 有差 / 2 用法错误。这是「数字同源」守卫，任何一处改动后必须重跑。
"""
import csv
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
WS = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(HERE, "engine"))
sys.path.insert(0, os.path.join(HERE, "reports"))

import info_price as IP            # noqa: E402
import gen_material_diff as GMD    # noqa: E402

PERIOD, CITY = "2021-06", "景德镇"
PROJ = os.path.join(WS, "out", "projects", "real", "白改黑-合盛路")
OUTDIR = os.path.join(PROJ, "out")
GATE = os.path.join(WS, "out", "信息价", "_gate", "表05_合盛路_五个数.json")
REPORT = os.path.join(WS, "out", "reports", "表05_合盛路_五个数.md")

res = []


def chk(name, ok, detail=""):
    res.append((name, bool(ok), detail))
    print("%-58s %s  %s" % (name, "PASS" if ok else "FAIL", detail))


def main():
    ip = IP.InfoPrice()
    plan = GMD.build(db=os.path.join(PROJ, "project.db"), ver="v2", period=PERIOD,
                     ip=ip, city=CITY, scopes=("CITY", "PROVINCE"))
    plan.update(GMD.match_stats(plan))
    plan["匹配率分列"] = GMD.rate_lines(plan)
    buckets = GMD.bucket_stats(plan)
    rl = plan["匹配率分列"]
    n_ok = len(plan["可算"])

    # 1 表-05 行数 == CITY 命中 + PROVINCE 命中
    chk("① 表-05 行数 == CITY 命中 + PROVINCE 命中",
        n_ok == rl["市本级命中"] + rl["全省参考"],
        "%d == %d + %d" % (n_ok, rl["市本级命中"], rl["全省参考"]))

    # 2 未匹配 == 需计价 − 命中 − 已命中被闸拦下
    # 2026-11-16 改：原词表混了「状态名」和「档名」（无市本级价是档名、不是行状态），
    # 且三个状态名早已不再产生（同规格多价·待择价／品种待核实／单位待核实），
    # 实测只剩「体积/口径待核实」2 行命中 → 58 = 74−11−2 = 61 假红。
    # 现改为：词表只用 GMD 里的常量（唯一来源），并加一条「词表里每个名字本次都必须有行」，
    # 名字过期即红——过期词表会把该拦的行漏掉，红才是对的。
    HOLD = (GMD.UNIT_MISMATCH, "体积/口径待核实", GMD.SCOPE_BLOCK_STATUS)
    n_hold = len([r for r in plan["rows"] if r["status"] in HOLD])
    stale = [s for s in HOLD
             if not any(r["status"] == s for r in plan["rows"])]
    chk("② 未匹配 == 需计价 − 命中 − 已命中被闸拦下",
        plan["未匹配行"] == plan["需计价行"] - n_ok - n_hold,
        "%d = %d − %d − %d（闸拦 %d 档：%s）"
        % (plan["未匹配行"], plan["需计价行"], n_ok, n_hold, len(HOLD),
           "、".join(HOLD)))
    chk("②b 闸拦词表无过期名（每个名字本次都有行）", not stale,
        "过期：%s" % ("、".join(stale) if stale else "无"))

    # 3 五档合计 == 需计价 − 命中
    chk("③ 五档合计 == 需计价 − 命中",
        buckets[-1]["条数"] == plan["需计价行"] - n_ok,
        "%d == %d − %d" % (buckets[-1]["条数"], plan["需计价行"], n_ok))

    # 4 未覆盖附表条数 == 未覆盖 + 其他类（附表按「需计价未命中」全量列）
    fp = os.path.join(OUTDIR, "表-05_未匹配材料_合盛路.csv")
    n_csv = 0
    if os.path.isfile(fp):
        with open(fp, encoding="utf-8-sig", newline="") as fh:
            n_csv = len(list(csv.DictReader(fh)))
    chk("④ 未覆盖附表条数 == 需计价 − 命中",
        n_csv == plan["需计价行"] - n_ok,
        "附表 %d vs %d" % (n_csv, plan["需计价行"] - n_ok))

    # 5 gate JSON == 本次重算
    g = json.load(open(GATE, encoding="utf-8")) if os.path.isfile(GATE) else {}
    five = g.get("五个数") or {}
    ok_gate = (five.get("覆盖材料种数") == len({r["name"] for r in plan["可算"]})
               and five.get("未覆盖清单条数") == plan["未匹配行"]
               and five.get("表05可算行数") == n_ok
               and five.get("换算命中条数") == plan.get("换算命中行数"))
    chk("⑤ gate_5nums.json 与本次重算一致", ok_gate,
        "json=%s / 实算 种%d 未覆盖%d 可算%d"
        % ({k: five.get(k) for k in ("覆盖材料种数", "未覆盖清单条数",
                                     "表05可算行数", "换算命中条数")},
           len({r["name"] for r in plan["可算"]}), plan["未匹配行"], n_ok))

    # 6 报告正文与本次重算一致（抽关键数：五个数那一行 + 匹配率三行）
    txt = open(REPORT, encoding="utf-8").read() if os.path.isfile(REPORT) else ""
    pats = [r"表-05 可算行数 \| \*\*(\d+)\*\*",
            r"覆盖材料种数 \| \*\*(\d+)\*\*",
            r"未覆盖清单条数 \| \*\*(\d+)\*\*",
            r"市本级命中 \*\*(\d+)/74 = ([\d.]+)%\*\*"]
    got = [re.search(p, txt) for p in pats]
    ok_rep = all(got) and \
        int(got[0].group(1)) == n_ok and \
        int(got[1].group(1)) == len({r["name"] for r in plan["可算"]}) and \
        int(got[2].group(1)) == plan["未匹配行"] and \
        int(got[3].group(1)) == rl["市本级命中"] and \
        round(float(got[3].group(2)), 1) == rl["市本级匹配率"]
    chk("⑥ 报告正文与本次重算一致（可算/覆盖/未覆盖/市本级命中率）", ok_rep,
        "表内 %s / 报告 %s" % (n_ok, [g.group(1) if g else None for g in got]))

    n_pass = len([1 for _n, ok, _d in res if ok])
    bad = [n for n, ok, _d in res if not ok]
    print()
    print("CROSSSOURCE=%s (%d/%d)" % ("FAIL:" + ",".join(bad) if bad else "PASS",
                                      n_pass, len(res)))
    return 0 if not bad else 1


if __name__ == "__main__":
    sys.exit(main())
