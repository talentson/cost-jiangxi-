# -*- coding: utf-8 -*-
r"""材料口径核对：定额「材料费」列 vs 是否含主材/设备（只读）。

背景（2026-11-19）：源件材料费被报成 166,119.97，引擎 Σ(材料费×qty)=116,020.69。
差 50,099.28 —— 先查是不是「主材费/设备费」有没有算进去。

用法：python tools\real\probe_material_scope.py
"""
import json
import os
import sqlite3
import subprocess
import sys
import tempfile
from decimal import Decimal

WS = r"D:\dsh\计价软件"
sys.path.insert(0, WS)
sys.path.insert(0, os.path.join(WS, "tools"))
from tools.engine import pricing                      # noqa: E402
from tools.pricing_cli import project_from_dict       # noqa: E402

SAMPLE = os.path.join(WS, "samples", "nas_工程样本", "建筑工程.xls")
CLI = os.path.join(WS, "tools", "pricing_cli.py")


def main() -> int:
    with tempfile.TemporaryDirectory() as td:
        dst = os.path.join(td, "p.json")
        r = subprocess.run([sys.executable, CLI, "import", SAMPLE, "--out", dst],
                           cwd=WS, capture_output=True, text=True,
                           encoding="utf-8", errors="replace")
        if r.returncode != 0:
            print("import 失败", r.stderr[-300:])
            return 1
        proj, _c, _s = project_from_dict(json.loads(open(dst, encoding="utf-8").read()))

    con = sqlite3.connect("file:out/sjms_quota.sqlite?mode=ro", uri=True)
    cols = ('"材料费", "主材", "设备", "其他"')
    mat = zc = sb = qt = Decimal("0")
    n = 0
    for bill in pricing._bill_loop(proj):
        for q in bill.quotas:
            row, _lib, _amb = pricing._lookup_quota_with_fallback(con, "tj2005", q.no)
            if row is None:
                continue
            n += 1
            qty = pricing._num(q.qty)
            # 用另一条查询取主材/设备/其他（_lookup_quota 只返回四项）
            extra = con.execute(
                'SELECT "材料费","主材","设备","其他" FROM quota WHERE 库=? AND 编号=? LIMIT 1',
                ("tj2005", q.no)).fetchone()
            if not extra:
                continue
            mat += pricing._num(extra[0]) * qty
            zc += pricing._num(extra[1]) * qty
            sb += pricing._num(extra[2]) * qty
            qt += pricing._num(extra[3]) * qty
    print("挂接子目 %d 条" % n)
    print("  材料费       %s" % mat)
    print("  主材         %s" % zc)
    print("  设备         %s" % sb)
    print("  其他         %s" % qt)
    print("  材料+主材    %s" % (mat + zc))
    print("  材料+主材+设备 %s" % (mat + zc + sb))
    print()
    print("参照：引擎 material = %s ｜ 源件层2 材料 166,119.97（Σ 表-09 c11×清单量）"
          "｜ 旧锚 116,319.97 已查明是抄错一位，作废，不再比"
          % pricing.price_project(proj, system_id="jx-2008-2004",
                                  profession="建筑工程").material)
    return 0


if __name__ == "__main__":
    sys.exit(main())
