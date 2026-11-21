# -*- coding: utf-8 -*-
r"""核 2008 首笔真价 90,016.39 里 进项税额 K 的构成：
K = K1+K2+K3+K4，若 K1/K2（材料费/机械费进项）为 0，则 K 偏小、M 偏高。
只读；不写任何库。
"""
import json
import os
import subprocess
import sys
import tempfile

WS = r"D:\dsh\计价软件"
sys.path.insert(0, WS)

from tools.engine import fee_program as FP          # noqa: E402
from tools.engine.pricing import price_project       # noqa: E402
from tools.pricing_cli import project_from_dict    # noqa: E402 与 CLI 同一条反序列化

SAMPLE = os.path.join(WS, "samples", "nas_工程样本", "建筑工程.xls")
CLI = os.path.join(WS, "tools", "pricing_cli.py")


def main() -> int:
    import datetime
    print(f"RUN_AT={datetime.datetime.now():%Y-%m-%d %H:%M:%S}")
    print(f"SAMPLE={SAMPLE} exists={os.path.isfile(SAMPLE)}")
    with tempfile.TemporaryDirectory() as tmp:
        dst = os.path.join(tmp, "b2008.json")
        r = subprocess.run([sys.executable, CLI, "import", SAMPLE, "--out", dst],
                           cwd=WS, capture_output=True, text=True,
                           encoding="utf-8", errors="replace",
                           env=dict(os.environ, PYTHONUTF8="1"))
        if r.returncode != 0 or not os.path.isfile(dst):
            print("import 失败 rc=%s\n%s%s" % (r.returncode, r.stdout, r.stderr))
            return 1
        data = json.loads(open(dst, encoding="utf-8").read())
        proj, _c, _s = project_from_dict(data)
        bill_n = sum(len(s.bills) for u in proj.units for s in u.sections)
        quota_n = sum(len(b.quotas) for u in proj.units for s in u.sections
                      for b in s.bills)
        res = price_project(proj, system_id="jx-2008-2004", profession="建筑工程")

    print(f"清单 {bill_n} 条 ｜ 挂定额 {quota_n} 条 ｜ 总键={res.total_key} 总造价={res.total()}")
    print(f"status={res.status} ｜ missing={sorted(res.missing)} ｜ check={res.check()}")

    prog = FP.load_program_2004("建筑工程", "一般计税")
    print("\n=== 全部费用项（按程序行序）===")
    for s in prog.steps:
        v = res.fee.get(s.code)
        if v is None:
            continue
        print(f"  {s.code:<6} {s.name:<24} {v:>14,.2f}   base={s.base!r}")

    print("\n=== 进项税额 K 的构成（关键）===")
    for k in ("K", "K1", "K2", "K3", "K4"):
        print(f"  {k:<3} = {res.fee.get(k)!r}")
    print("\n=== 进项四项的输入变量 ===")
    for v in ("CLJXSJ", "ZCJXSJ", "SBJXSJ", "JXJXSJ"):
        print(f"  {v:<8} = {res.fee.get(v)!r}  (在 zero_assumed 里: {v in (res.zero_assumed or set())})")

    print("\n=== zero_assumed 分类 ===")
    za = sorted(res.zero_assumed or [])
    kinds = getattr(res, "zero_assumed_kind", None) or {}
    for v in za:
        print(f"  {v:<10} {kinds.get(v, '(未分类)')}")
    print(f"\nzero_assumed 共 {len(za)} 个")
    print(f"tax_input_missing = {sorted(getattr(res, 'tax_input_missing', None) or [])}")

    print("\n=== 若 K1/K2 按其 base 应有值（材料费/机械费 × 进项率）===")
    print("  说明：K1 base = CLJXSJ+ZCJXSJ+SBJXSJ（材料费/主材费/设备费），K2 base = JXJXSJ（机械费）")
    print("  这两个是金额输入，若为 0 则 K 只剩 K3+K4，M = ... - K + L 会偏大")
    return 0


if __name__ == "__main__":
    sys.exit(main())
