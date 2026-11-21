# -*- coding: utf-8 -*-
r"""实跑 nas 建筑工程：看那 8 条跨库究竟落在 series_hits（分册分工）
还是 cross_lib_hits（真借价），以及 cross_family 有几条。
只读，不写库。
"""
import json
import os
import subprocess
import sys
import tempfile

WS = r"D:\dsh\计价软件"
sys.path.insert(0, WS)
sys.path.insert(0, os.path.join(WS, "tools"))
from tools.engine.pricing import price_project        # noqa: E402
from tools.pricing_cli import project_from_dict       # noqa: E402

SAMPLE = os.path.join(WS, "samples", "nas_工程样本", "建筑工程.xls")
CLI = os.path.join(WS, "tools", "pricing_cli.py")


def main() -> int:
    import datetime
    print(f"RUN_AT={datetime.datetime.now():%Y-%m-%d %H:%M:%S}")
    with tempfile.TemporaryDirectory() as tmp:
        dst = os.path.join(tmp, "b.json")
        r = subprocess.run([sys.executable, CLI, "import", SAMPLE, "--out", dst],
                           cwd=WS, capture_output=True, text=True,
                           encoding="utf-8", errors="replace",
                           env=dict(os.environ, PYTHONUTF8="1"))
        if r.returncode != 0:
            print("import 失败: " + r.stdout + r.stderr)
            return 1
        proj, _c, _s = project_from_dict(json.load(open(dst, encoding="utf-8")))
        res = price_project(proj, system_id="jx-2008-2004", profession="建筑工程")

    print(f"M={res.total()}  status={res.status}  trust={res.trust_level()}")
    print(f"\nseries_hits（分册分工·不计受限） = {len(getattr(res, 'series_hits', []) or [])} 条")
    for x in (getattr(res, "series_hits", None) or [])[:20]:
        print(f"   {x}")
    print(f"\ncross_lib_hits（真借价·计受限）   = {len(res.cross_lib_hits or [])} 条")
    for x in (res.cross_lib_hits or [])[:20]:
        print(f"   {x}")
    cf = getattr(res, "cross_family", None) or []
    print(f"\ncross_family（白名单外·待核实）   = {len(cf)} 条")
    for x in cf[:20]:
        print(f"   {x}")
    print(f"\ncross_lib_note() = {res.cross_lib_note()!r}")
    print(f"tax_note()       = {res.tax_note()!r}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
