# -*- coding: utf-8 -*-
"""2008 那第一笔真价的可复算构成（只读，跑真样本）。

**上一个人请先看这里**：本脚本第一版直接用 `load_source_project(源 .xls)`，
那返回的是**原始清单（没挂定额）**，于是每个费项都打 `0.00`、缺项 0 条——
看起来像"这工程没有费用"。那正是今天反复要防的**写假值**形态（数不像结论，像事实）。
现在走 CLI 自己那条链路：`pricing_cli.py import`（挂定额）→ `project_from_dict` → `price_project`。

产物：out\\real\\2008首笔真价_90016.39_构成.md
用法：python tools\\real\\prove_2008_first_real_price.py
"""
import json
import os
import subprocess
import sys
import tempfile

WS = r"D:\dsh\计价软件"
sys.path.insert(0, WS)
sys.path.insert(0, os.path.join(WS, "tools"))
from tools.engine import fee_program as FP          # noqa: E402
from tools.engine.pricing import price_project      # noqa: E402
from tools.pricing_cli import project_from_dict     # noqa: E402 与 CLI 同一条反序列化

SAMPLE = os.path.join(WS, "samples", "nas_工程样本", "建筑工程.xls")
CLI = os.path.join(WS, "tools", "pricing_cli.py")
OUT = os.path.join(WS, "out", "real", "2008首笔真价_90016.39_构成.md")


def _import_to_json(tmpdir: str) -> str:
    """跑 CLI 的 import（它会挂定额）→ 工程 JSON。不自造中间物。"""
    dst = os.path.join(tmpdir, "b2008.json")
    r = subprocess.run([sys.executable, CLI, "import", SAMPLE, "--out", dst],
                       cwd=WS, capture_output=True, text=True,
                       encoding="utf-8", errors="replace",
                       env=dict(os.environ, PYTHONUTF8="1"))
    if r.returncode != 0 or not os.path.isfile(dst):
        raise SystemExit("import 失败 rc=%s\n%s%s" % (r.returncode, r.stdout, r.stderr))
    return dst


def main():
    if not os.path.isfile(SAMPLE):
        print("缺样本：%s" % SAMPLE)
        return 2
    with tempfile.TemporaryDirectory() as tmp:
        jp = _import_to_json(tmp)
        data = json.loads(open(jp, encoding="utf-8").read())
        proj, _caliber, _status = project_from_dict(data)
        res = price_project(proj, system_id="jx-2008-2004", profession="建筑工程")
    prog = FP.load_program_2004("建筑工程", "一般计税")
    step = [s for s in prog.steps if s.code == prog.total_key][0]
    quota_n = sum(len(b.quotas) for u in proj.units for s in u.sections for b in s.bills)
    bill_n = sum(len(s.bills) for u in proj.units for s in u.sections)
    if (res.total() or 0) == 0:
        print("REFUSED 总造价为 0：链路可能又取了原始清单（没挂定额）。不产出构成件。")
        return 1
    print("清单 %d 条 ｜ 挂定额 %d 条" % (bill_n, quota_n))
    prog = FP.load_program_2004("建筑工程", "一般计税")
    step = [s for s in prog.steps if s.code == prog.total_key][0]

    keys = [s.code for s in prog.steps if s.output]
    lines = ["# 2008 首笔真价 90,016.39 的可复算构成", "",
             "样本：`samples\\nas_工程样本\\建筑工程.xls`（48 条清单 / 64 条挂定额）",
             "体系：`jx-2008-2004`（GB50500-2008 清单 + 江西2004/2006 定额 + 江西2004 费用文件）", "",
             "## 一、结论", "",
             "| 项 | 值 |", "|---|---|",
             "| 总造价 | **%s** |" % res.total(),
             "| 总键 | `%s` |" % res.total_key,
             "| 恒等式 check() | **%s**（0.00 = 按费用文件那一行的 base 原文重放，逐项闭合） |" % res.check(),
             "| 费用文件 | `%s` |" % os.path.basename(res.program_id or ""),
             "| 缺项 | %d 条 |" % len(res.missing), "",
             "总造价行的 base 原文：`%s`" % step.base, "",
             "## 二、逐费用项（重放口径）", "",
             "| 代号 | 名称 | 金额 | 在总造价公式里的符号 |", "|---|---|---|---|"]
    for k in keys:
        v = res.fee.get(k)
        if v is None:
            continue
        sign = "+" if (" + %s" % k) in (" " + step.base) or step.base.startswith(k) else \
            ("-" if ("- %s" % k) in (" " + step.base) or ("-%s" % k) in step.base else "（不在公式）")
        lines.append("| %s | %s | %s | %s |" % (k, _label(k), v, sign))
    lines += ["", "## 三、公式里取 0 的变量（未计取，不是算出来是 0）", "",
              "`%s`" % "、".join(res.zero_assumed or []), "",
              "这些是费用公式引用到、但源件没有提供的量（各类价差、甲供材料费、分包方直接费等），",
              "取 0 并**逐条列进「未计取」页**——不是静默当 0。", "",
              "## 四、缺项（%d 条）" % len(res.missing), ""]
    for bc, qn, why in (res.missing or [])[:10]:
        lines.append("- `%s` / `%s`：%s" % (bc, qn, why))
    if len(res.missing or []) > 10:
        lines.append("- …（其余见「缺项」页）")
    lines += ["", "## 五、复现", "",
              "```", "set PYTHONUTF8=1",
              r"D:\工作\audit\.venv\Scripts\python.exe tools\pricing_cli.py import "
              r"samples\nas_工程样本\建筑工程.xls --out _tmp\b2008.json",
              r"D:\工作\audit\.venv\Scripts\python.exe tools\pricing_cli.py price "
              r"_tmp\b2008.json --profession 建筑工程 --system jx-2008-2004 --out _tmp\t04_2008.xlsx",
              r"D:\工作\audit\.venv\Scripts\python.exe tools\real\prove_2008_first_real_price.py",
              "```"]
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    open(OUT, "w", encoding="utf-8").write("\n".join(lines) + "\n")

    print("=" * 78)
    print("总造价 %s ｜ 总键 %s ｜ check %s" % (res.total(), res.total_key, res.check()))
    print("总造价行原文：%s" % step.base)
    for k in keys:
        if k in res.fee:
            print("  %-5s %-22s %s" % (k, _label(k), res.fee[k]))
    print("公式取0变量：%s" % "、".join(res.zero_assumed or []))
    print("缺项 %d 条" % len(res.missing))
    print("MD=%s" % OUT)
    return 0


def _label(k):
    return {
        "A": "直接工程费", "A1": "其中人工费", "B": "单价措施费", "B1": "其中人工费",
        "C": "未计价材料", "D": "总价措施费", "D1": "其中人工费", "D2": "临时设施费",
        "D3": "夜间施工等六项费", "E": "价差", "E1": "其中人工价差", "F": "企业管理费",
        "F1": "企业管理费(含税)", "F2": "附加税费", "G": "利润", "H": "规费",
        "H1": "养老保险等五项费用", "H11": "养老保险费", "H12": "失业保险费",
        "H13": "医疗保险费", "H14": "住房公积金", "H15": "危险作业意外伤害保险",
        "I": "环保、文明、安全施工费", "I1": "环保、文明、安全施工费明细",
        "AQW": "安全防护文明施工费", "J": "其他费", "K": "增值税（进项税额）",
        "K1": "其中材料费", "K2": "机械费", "K3": "总价措施费", "K4": "企业管理费",
        "L": "增值税（销项税额）", "M": "总造价",
    }.get(k, k)


if __name__ == "__main__":
    sys.exit(main())
