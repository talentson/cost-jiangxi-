# -*- coding: utf-8 -*-
r"""2008 恒等式：费率长表覆盖的**全部专业**逐个重放（只读）。

为什么要单独做：`price_project` 的 2008 分支先按 `PROFESSION_LIB` 选定额库，
轨交族/园林养护那几族没有定额库映射 → 进不了 `price_project`。
但**恒等式是费用程序自身的性质**，与有没有定额库无关：
给定一组输入（A/A1/B/B1/C），按费用文件那一行的 base 原文重放，应等于它算出的总造价。

分类（互斥，按顺序判）：
  CLOSED        重放 == 程序算出的总造价（差 0.00）
  BROKEN        重放 ≠ 总造价 → 公式差异/解析问题（真缺陷）
  NO_TOTAL_ROW  该费用文件没有造价行（分包费/估价项目类，本就不完整；不算缺陷）
  NO_PROGRAM    选不到该专业的费用文件（专业名不在表里）
另列：定额库映射（PROFESSION_LIB 有没有）——这是**数据缺口**，与公式差异分开记。

用法：python tools\\real\prove_2008_identity_all_professions.py
退出码：0 无 BROKEN；1 有 BROKEN（公式问题必须人看）
"""
import os
import sys
from decimal import Decimal as D

WS = r"D:\dsh\计价软件"
sys.path.insert(0, WS)
from tools.engine import fee_program as FP          # noqa: E402
from tools.engine.pricing import PROFESSION_LIB      # noqa: E402

OUT = os.path.join(WS, "out", "real", "2008恒等式_全专业清单.md")
INPUTS = {"A": D("100000"), "A1": D("30000"), "B": D("5000"), "B1": D("2000"), "C": D("0")}


def professions(tax: str) -> list[str]:
    prefix = "定额计价工料法__费用文件__%s__13清单04定额__" % tax
    names = {FP._clean(r["__file"]).rsplit("__", 1)[-1].rsplit(".", 1)[0]
             for r in FP._rows_2004()
             if FP._clean(r["__file"]).startswith(prefix)}
    names.discard("多专业汇总")
    return sorted(names)


def one(prof: str, tax: str) -> dict:
    rec = {"profession": prof, "tax": tax, "verdict": "", "why": "",
           "total_key": "", "total": None, "replayed": None, "base": "",
           "quota_lib": PROFESSION_LIB.get(prof)}
    try:
        prog = FP.load_program_2004(prof, tax)
    except FP.FeeProgramError as exc:
        msg = str(exc)
        rec["verdict"] = "NO_TOTAL_ROW" if "没有造价行" in msg else "NO_PROGRAM"
        rec["why"] = msg[:120]
        return rec
    out = FP.evaluate(prog, dict(INPUTS))
    step = [s for s in prog.steps if s.code == prog.total_key][0]
    rec.update(total_key=prog.total_key, total=out.fee.get(prog.total_key), base=step.base)
    # 按原文重放：base 求值；若该行还有费率，再乘费率（当前 181 个程序里造价行均无费率，留作守卫）
    implied = FP._Expr(step.base, lambda n: out.fee.get(n, D("0")), set()).run()
    if step.ratio is not None:
        implied = FP.q2(implied * step.ratio / D("100"))
    rec["replayed"] = FP.q2(implied)
    if rec["total"] == rec["replayed"]:
        rec["verdict"] = "CLOSED"
    else:
        rec["verdict"] = "BROKEN"
        rec["why"] = "重放 %s ≠ 总造价 %s（差 %s）" % (
            rec["replayed"], rec["total"], rec["total"] - rec["replayed"])
    return rec


def main():
    rows = []
    for tax in ("一般计税", "简易计税"):
        for prof in professions(tax):
            rows.append(one(prof, tax))
    bad = [r for r in rows if r["verdict"] == "BROKEN"]
    nototal = [r for r in rows if r["verdict"] == "NO_TOTAL_ROW"]
    noprog = [r for r in rows if r["verdict"] == "NO_PROGRAM"]
    nolib = [r for r in rows if r["verdict"] == "CLOSED" and not r["quota_lib"]]

    lines = ["# 2008 恒等式：全专业逐条重放（费用文件原文口径）", "",
             "输入固定为 A=100000 / A1=30000 / B=5000 / B1=2000 / C=0，",
             "重放 = 造价行的 `base` 原文求值（该行若有费率再乘费率）。", "",
             "| 专业 | 计税 | 判定 | 总键 | 总造价 | 重放 | 定额库映射 | 说明 |",
             "|---|---|---|---|---|---|---|---|"]
    for r in rows:
        lines.append("| %s | %s | %s | %s | %s | %s | %s | %s |"
                     % (r["profession"], r["tax"], r["verdict"], r["total_key"] or "—",
                        r["total"] if r["total"] is not None else "—",
                        r["replayed"] if r["replayed"] is not None else "—",
                        r["quota_lib"] or "（无）", (r["why"] or "")[:60]))
    lines += ["", "## 汇总", "",
              "- 组合 %d（专业 × 计税）" % len(rows),
              "- **CLOSED %d** ｜ BROKEN **%d** ｜ 无造价行 %d ｜ 选不到程序 %d"
              % (len([r for r in rows if r["verdict"] == "CLOSED"]), len(bad),
                 len(nototal), len(noprog)),
              "- CLOSED 但**无定额库映射**（数据缺口，端到端组价走不通）：%d 条 —— %s"
              % (len(nolib), "、".join(sorted({r["profession"] for r in nolib})) or "无"),
              "", "> 「无造价行」是分包费/估价项目类费用文件，本就不完整，**不算缺陷**；",
              "> 「无定额库映射」是数据缺口，与公式差异是两件事，分开记。"]
    if bad:
        lines += ["", "## BROKEN 明细", ""]
        for r in bad:
            lines.append("- %s/%s：总键 %s ｜ base=`%s` ｜ %s"
                         % (r["profession"], r["tax"], r["total_key"], r["base"], r["why"]))
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    open(OUT, "w", encoding="utf-8").write("\n".join(lines) + "\n")

    print("=" * 96)
    for r in rows:
        print("  %-16s %-5s %-13s 总键=%-2s total=%-12s 重放=%-12s 定额库=%s"
              % (r["profession"], r["tax"], r["verdict"], r["total_key"] or "-",
                 r["total"], r["replayed"], r["quota_lib"] or "—"))
    print("-" * 96)
    print("组合 %d ｜ CLOSED %d ｜ BROKEN %d ｜ 无造价行 %d ｜ 选不到程序 %d"
          % (len(rows), len([r for r in rows if r["verdict"] == "CLOSED"]),
             len(bad), len(nototal), len(noprog)))
    print("CLOSED 但无定额库映射：%d 条 %s"
          % (len(nolib), sorted({r["profession"] for r in nolib})))
    print("IDENTITY_ALL_PROFESSIONS=%s" % ("PASS" if not bad else "FAIL"))
    print("MD=%s" % OUT)
    print("=" * 96)
    return 0 if not bad else 1


if __name__ == "__main__":
    sys.exit(main())
