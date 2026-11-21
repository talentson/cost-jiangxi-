# -*- coding: utf-8 -*-
r"""【内部规则对照，不产出基准】——旧的「精度修复前后」比较脚本。

⚠ 2026-11-19 Chief 裁决：`convert_qty` 已删除（`QuotaItem.qty` 本身就是定额单位量）。
本脚本**不再 monkeypatch 产品函数**，旧口径只在脚本内部用算式复现；它产出的数字
**一律不得当基准引用**（那份 `精度修复_基准新旧对照` 已作废）。
正式基准见 `tools\real\benchmark_second_pass.py`（层1 定额价材料 116,312.37 ｜ 表-04 分部分项 258,753.27）。

历史背景：q2→q6 修复曾使 90,016.39 → 90,191.32；随后量纲修复又使 A 从 64,599 到 148,907。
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
from tools.engine.fee_program import q2                # noqa: E402
from tools.pricing_cli import project_from_dict        # noqa: E402

SAMPLE = os.path.join(WS, "samples", "nas_工程样本", "建筑工程.xls")
CLI = os.path.join(WS, "tools", "pricing_cli.py")
OUT = os.path.join(WS, "out", "real", "精度修复_基准新旧对照_20261119.md")

QTY_KEYS = ("A", "A1", "D", "F", "G", "H", "I", "K", "L", "M")


def _import_to_json(tmpdir: str) -> str:
    dst = os.path.join(tmpdir, "b2008.json")
    r = subprocess.run([sys.executable, CLI, "import", SAMPLE, "--out", dst],
                       cwd=WS, capture_output=True, text=True,
                       encoding="utf-8", errors="replace")
    if r.returncode != 0:
        raise SystemExit("import 失败：%s\n%s" % (r.returncode, r.stderr[-500:]))
    return dst


def _legacy_convert(qty, factor):
    """旧口径的算式（仅本脚本内部用，已不触碰产品函数）。

    ⚠ 这是**被证伪的规则**：`qty` 本来就是定额单位量，再除系数会按系数偏小。
    保留它只是为了让「修前/修后」能在一块屏幕上对照，绝不代表可用口径。
    """
    orig = pricing._num(qty)
    f = factor
    if f in (None, ""):
        return q2(orig)
    fd = pricing._num(f)
    return q2(orig) if fd == Decimal("0") else q2(orig / fd)


def _run(project, system_id, profession, legacy: bool):
    """legacy=True 时按旧错法把 qty 缩小后再算（只影响本脚本期望值，不改产品）。

    做法：复制工程的 quotas 并把 qty 换成旧口径值，再交给 price_project。
    """
    if legacy:
        import copy

        project = copy.deepcopy(project)
        for unit in project.units:
            for sec in unit.sections:
                for bill in sec.bills:
                    for q in bill.quotas:
                        q.qty = _legacy_convert(q.qty, Decimal("1"))
    return pricing.price_project(project, system_id=system_id, profession=profession)


CASES = [
    ("建筑工程", "A6-29", "t"),
    ("装饰工程", "3-275", "m2"),
    ("安装工程", "C1-455", "m"),
    ("桩基工程", "A2-1", "m3"),
    ("金属结构制作安装工程", "A6-1", "t"),
    ("混凝土木构件制作安装工程", "A4-1", "m3"),
    ("人工大型土石方工程", "A1-1", "m2"),
    ("机械大型土石方工程", "A1-100", "m3"),
]


def _mk(quota_no: str, unit: str, qty: str = "1"):
    from tools.model.project import BillItem, Project, QuotaItem, Section, Unit
    bill = BillItem(code="010101001001", name="样例", feature="", unit=unit,
                    qty=Decimal(qty), price=Decimal("0"), amount=Decimal("0"))
    bill.quotas.append(QuotaItem(no=quota_no, name="", unit="", qty=Decimal(qty),
                                 price=Decimal("0"), amount=Decimal("0")))
    return Project(name="基准对照", units=[Unit(name="单位工程",
                                            sections=[Section(name="样例", bills=[bill])])])


def main() -> int:
    lines = ["# 精度修复（q2→q6）后的基准新旧对照", "",
             "口径：旧＝量按 2 位收口（q6 修复前）；新＝量按 6 位收口（当前）。",
             "样本：`samples\\nas_工程样本\\建筑工程.xls`（48 清单 / 64 挂定额）＋ 8 个专业样例定额。", ""]

    with tempfile.TemporaryDirectory() as td:
        src = _import_to_json(td)
        data = json.loads(open(src, encoding="utf-8").read())
        proj, _cal, _st = project_from_dict(data)
    old = _run(proj, "jx-2008-2004", "建筑工程", legacy=True)
    new = _run(proj, "jx-2008-2004", "建筑工程", legacy=False)

    lines += ["## A. 真实样本逐项对照", "",
              "| 键 | 旧 | 新 | 差 |", "|---|---|---|---|"]
    for k in QTY_KEYS:
        o = old.fee.get(k, Decimal("0"))
        n = new.fee.get(k, Decimal("0"))
        lines.append("| %s | %s | %s | %+ .2f |" % (k, o, n, float(n - o)))
    lines += ["", "总造价：旧 **%s** ｜ 新 **%s** ｜ 差 **%+ .2f**（%+.3f%%）"
              % (old.total(), new.total(), float(new.total() - old.total()),
                 float((new.total() - old.total()) / old.total() * 100)),
              "",
              "材料费合计 %s ｜ 机械费合计 %s ｜ 进项税额 K=%s"
              % (new.material, new.machine, new.fee.get("K")),
              "", "## B. 各专业样例（清单量 1）", "",
              "| 专业 | 定额 | 旧总造价 | 新总造价 | 差 |", "|---|---|---|---|---|"]
    for prof, no, unit in CASES:
        o = _run(_mk(no, unit), "jx-2008-2004", prof, legacy=True)
        n = _run(_mk(no, unit), "jx-2008-2004", prof, legacy=False)
        lines.append("| %s | %s | %s | %s | %+ .2f |"
                     % (prof, no, o.total(), n.total(), float(n.total() - o.total())))

    # C. K1/K2 三处置
    mat = new.material
    mach = new.machine
    cur, raw, taxed = new.fee.get("K", Decimal("0")), None, None
    d_i = new.fee.get("D", Decimal("0")) + new.fee.get("I", Decimal("0"))
    f1 = new.fee.get("F1", Decimal("0"))
    k34 = q2(d_i / Decimal("1.0579") * Decimal("0.0579")) + q2(f1 / Decimal("1.0217") * Decimal("0.0217"))
    raw = q2(k34 + mat + mach)
    taxed = q2(k34 + mat / Decimal("1.13") * Decimal("0.13") + mach / Decimal("1.13") * Decimal("0.13"))

    lines += ["", "## C. K1/K2 三种处置的金额后果（同一工程）", "",
              "| 处置 | K（进项税额） | 总造价 M | 说明 |", "|---|---|---|---|",
              "| ① 保持缺源（现状） | %s | %s | 材料/机械两段进项为 0 |" % (cur, new.total()),
              "| ② 直接填材料费原值 | %s | %s | **维度错**：把含税材料费当进项扣，M 塌 |"
              % (raw, q2(new.total() - (raw - cur))),
              "| ③ 按 含税额/(1+13%%)×13%% 换算 | %s | %s | 形式对，但 **13%% 无依据**，仅示算 |"
              % (taxed, q2(new.total() - (taxed - cur))),
              "",
              "程序原文里写死的换算率（可作依据线索）：K3 用 **5.79%%**（作用于 D+I）、K4 用 **2.17%%**（作用于 F1）。",
              "材料/机械各自的进项税率在程序里**没有**给——这才是不填的理由，不是漏做。"]

    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    open(OUT, "w", encoding="utf-8").write("\n".join(lines) + "\n")
    print("\n".join(lines))
    print("\nMD=%s" % OUT)
    return 0


if __name__ == "__main__":
    sys.exit(main())
