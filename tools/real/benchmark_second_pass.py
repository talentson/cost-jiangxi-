# -*- coding: utf-8 -*-
r"""量纲修复后的第二次基准对照（带外部锚，Chief 2026-11-19 定）。

一次给出：
  ① 量纲并列：Σ(费×qty) vs Σ(费×qty÷系数)（修掉的错法）
  ② 引擎实测三费 vs 两个外部锚：层1 定额价材料 116,312.37 ｜ 表-04 分部分项 258,753.27
    （层2 市场价材料 166,119.97 只用于算价差，不与定额价相减）
  ③ 与上一版（量纲修复前）的对照，标明旧数作废

用法：python tools\real\benchmark_second_pass.py
产物：out\real\量纲修复_第二次对照_20261119.md
"""
import json
import os
import subprocess
import sys
import tempfile
from decimal import Decimal

WS = r"D:\dsh\计价软件"
sys.path.insert(0, WS)
sys.path.insert(0, os.path.join(WS, "tools"))
from tools.engine import pricing                       # noqa: E402
from tools.pricing_cli import project_from_dict        # noqa: E402

SAMPLE = os.path.join(WS, "samples", "nas_工程样本", "建筑工程.xls")
CLI = os.path.join(WS, "tools", "pricing_cli.py")
OUT = os.path.join(WS, "out", "real", "量纲修复_第二次对照_20261119.md")

ANCHOR_L1_MATERIAL = Decimal("116312.37")
# ↑ **层1 定额价口径**：Σ(库内定额费 × 源件数量 × 清单量)。引擎同为定额价，两者可比。
#
# ⚠ 作废值说明（2026-11-19）：这里曾写 `116,319.97` 并注为「源件表-09 材料费合计」——
#   那是把层2 的 166,119.97 抄错一位（6→1），既不是任何脚本的产出，也不是源件读数。
#   它作为活常量留在这里时，每跑一次都会把作废值重新印成「外部锚」，故**删常量、改成层1 真值**。
ANCHOR_L2_MATERIAL = Decimal("166119.97")
# ↑ **层2 市场价口径**：Σ(源件表-09 合价 × 清单量)。与层1 相差 49,807.60＝材料价差，
#   **不可与引擎的定额价材料费直接相比**（口径不同），只用于算价差。
ANCHOR_FENBU = Decimal("258753.27")        # 源件表-04 分部分项（口径 A）


def _import(tmpdir: str):
    dst = os.path.join(tmpdir, "p.json")
    r = subprocess.run([sys.executable, CLI, "import", SAMPLE, "--out", dst],
                       cwd=WS, capture_output=True, text=True,
                       encoding="utf-8", errors="replace")
    if r.returncode != 0:
        raise SystemExit("import 失败：%s" % r.stderr[-400:])
    return project_from_dict(json.loads(open(dst, encoding="utf-8").read()))[0]


def main() -> int:
    with tempfile.TemporaryDirectory() as td:
        proj = _import(td)
    res = pricing.price_project(proj, system_id="jx-2008-2004", profession="建筑工程")
    dim = pricing.dimension_check(proj)

    lines = ["# 量纲修复（去掉 ÷单位系数）后的第二次基准对照", "",
             "旧数作废：`90,016.39` / `90,191.32` 两个都建立在「qty 再除一次系数」上，**不再引用**。", "",
             "## ① 量纲并列输出（同一次组价，两种口径）", "",
             "| 费项 | Σ(费×qty)（正确） | Σ(费×qty÷系数)（旧错法） |", "|---|---|---|"]
    for k, label in (("labor", "人工"), ("material", "材料"), ("machine", "机械")):
        lines.append("| %s | %s | %s |" % (label, dim["by_qty"][k], dim["by_qty_over_factor"][k]))
    lines.append("| 是否不同 | %s | |" % ("是（错法可见）" if dim["differs"] else "否"))

    lines += ["", "## ② 引擎实测 vs 外部锚（两层，口径不同不可混比）", "",
              "| 项 | 引擎（定额价） | 层1 定额价锚 | 差 | 说明 |", "|---|---|---|---|---|",
              "| 材料费 | %s | %s | %s | 同口径可比；差来自挂接条数与取库顺序 |"
              % (res.material, ANCHOR_L1_MATERIAL, res.material - ANCHOR_L1_MATERIAL),
              "| 三费合计 | %s | — | — | 人工/机械均按定额价（23.5） |"
              % (res.labor + res.material + res.machine),
              "| 分部分项 A | %s | %s（表-04 口径 A） | %s | 差额主体是市场价与价差 |"
              % (res.fee.get("A"), ANCHOR_FENBU,
                 (res.fee.get("A") or Decimal("0")) - ANCHOR_FENBU),
              "",
              "**层2 市场价口径**（不可与上表相减）：材料 %s ｜ 层2 − 层1 = %s"
              "＝材料价差，属未接入部分，不是缺陷。"
              % (ANCHOR_L2_MATERIAL, ANCHOR_L2_MATERIAL - ANCHOR_L1_MATERIAL),
              "", "## ③ 结果", "",
              "```",
              "总造价 M        = %s" % res.total(),
              "A  = %s ｜ A1 = %s ｜ J = %s ｜ K = %s ｜ L = %s"
              % (res.fee.get("A"), res.fee.get("A1"), res.fee.get("J"),
                 res.fee.get("K"), res.fee.get("L")),
              "trust_level     = %s" % res.trust_level(),
              "cross_lib_hits  = %d 条（真借价）｜ series_hits = %d 条（分册命中）"
              % (len(res.cross_lib_hits), len(res.series_hits)),
              "ambiguous_quota = %d 条" % len(res.ambiguous_quota),
              "```", "",
              "注：`trust_level` 由 `trust_level()` 现场给出；跨库命中已按「归属库/白名单」分档，",
              "只有真借价（cross_lib_hits）与缺定额、同库重号歧义才会压到「受限」。"]

    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    open(OUT, "w", encoding="utf-8").write("\n".join(lines) + "\n")
    print("\n".join(lines))
    print("\nMD=%s" % OUT)
    return 0


if __name__ == "__main__":
    sys.exit(main())
