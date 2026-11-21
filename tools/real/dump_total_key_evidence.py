# -*- coding: utf-8 -*-
r"""总键证据导出：同一字母在不同费用文件族里的含义对照（只读）。

为什么要这份证据：40 个「专业 × 计税」组合里，总键出现四种字母（M/L/K/I），
而且同一个字母在不同族里含义完全不同——按字母含义写死总键会算错。

用法：python tools\real\dump_total_key_evidence.py
数据源：out\gld_derived.sqlite（mode=ro，只读）；口径与
        tools\real\prove_2008_identity_all_professions.py 完全一致（同一 load_program_2004）。
退出码：0 导出成功
"""
import os
import sys

WS = r"D:\dsh\计价软件"
sys.path.insert(0, WS)
from tools.engine import fee_program as FP   # noqa: E402

OUT = os.path.join(WS, "out", "real", "2008总键四字母_含义对照.md")


def professions(tax):
    prefix = "定额计价工料法__费用文件__%s__13清单04定额__" % tax
    names = {FP._clean(r["__file"]).rsplit("__", 1)[-1].rsplit(".", 1)[0]
             for r in FP._rows_2004()
             if FP._clean(r["__file"]).startswith(prefix)}
    names.discard("多专业汇总")
    return sorted(names)


def main():
    rows = []
    for tax in ("一般计税", "简易计税"):
        for prof in professions(tax):
            try:
                prog = FP.load_program_2004(prof, tax)
            except FP.FeeProgramError:
                continue
            step = [s for s in prog.steps if s.code == prog.total_key][0]
            rows.append({"prof": prof, "tax": tax, "key": prog.total_key,
                         "name": step.name, "base": step.base, "src": prog.file_key})

    by_key = {}
    for r in rows:
        by_key.setdefault(r["key"], []).append(r)

    lines = ["# 2008 费用程序：总键四字母的含义对照", "",
             "数据源 `out\\gld_derived.sqlite`（只读）；取程序用 `fee_program.load_program_2004(专业, 计税)`，",
             "与 `tools\\real\\prove_2008_identity_all_professions.py` 同一入口、同一口径。", "",
             "## 一、分布", "",
             "| 总键 | 组合数 | 该键所在行的行名（去重） |",
             "|---|---|---|"]
    for k in sorted(by_key):
        names = sorted({r["name"] for r in by_key[k]})
        lines.append("| **%s** | %d | %s |" % (k, len(by_key[k]), " ／ ".join(names)))
    lines.append("| 合计 | %d | |" % len(rows))

    lines += ["", "## 二、同一字母跨族含义不同（逐族原文）", ""]
    for k in sorted(by_key):
        lines += ["### 总键 `%s` 的 %d 个组合" % (k, len(by_key[k])), "",
                  "| 专业 | 计税 | 该行行名 | base 原文 | 程序文件 |", "|---|---|---|---|---|"]
        for r in by_key[k]:
            lines.append("| %s | %s | %s | `%s` | `%s` |"
                         % (r["prof"], r["tax"], r["name"], r["base"], r["src"]))
        lines.append("")

    # 交叉证据：非总键位置上的同字母
    lines += ["## 三、同一个字母在别的族里不是总键（交叉证据）", "",
              "取四个代表组合，列出该字母在行内的**行名**：同一字母在总键位置是「总造价」，",
              "在非总键位置是另一类费用（例如建筑族 K=进项税额、I=规费）。", "",
              "| 专业 | 计税 | 总键 | 行内 I 的行名 | 行内 K 的行名 | 行内 L 的行名 | 行内 M 的行名 |",
              "|---|---|---|---|---|---|---|"]
    for prof, tax in [("建筑工程", "一般计税"), ("市政建筑工程", "一般计税"),
                      ("园林工程", "一般计税"), ("轨道工程", "简易计税"),
                      ("地铁安装工程", "一般计税"), ("地铁安装工程", "简易计税")]:
        try:
            prog = FP.load_program_2004(prof, tax)
        except FP.FeeProgramError:
            lines.append("| %s | %s | （选不到程序） | | | | |" % (prof, tax))
            continue
        nm = {}
        for s in prog.steps:
            nm.setdefault(s.code, s.name)
        lines.append("| %s | %s | **%s** | %s | %s | %s | %s |"
                     % (prof, tax, prog.total_key,
                        nm.get("I", "—"), nm.get("K", "—"), nm.get("L", "—"), nm.get("M", "—")))

    lines += ["", "## 四、结论（可机检）", "",
              "- 总键**必须按行名/载入器现取**（`FeeProgram.total_key`），不得按字母含义写死一个；",
              "- 判据：`tools\\real\\prove_2008_identity_all_professions.py` 对 40 组合按各行 base 原文重放，",
              "  任一 BROKEN 即 `IDENTITY_ALL_PROFESSIONS=FAIL`、退出码 1。",
              "",
              "复现：`python tools\\real\\dump_total_key_evidence.py`"]

    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(OUT, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    print("KEY_DISTRIBUTION=%s  (n=%d)"
          % (", ".join("%s:%d" % (k, len(by_key[k])) for k in sorted(by_key)), len(rows)))
    print("MD=%s" % OUT)
    return 0


if __name__ == "__main__":
    sys.exit(main())
