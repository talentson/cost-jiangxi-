# -*- coding: utf-8 -*-
"""补价效果模拟：按定额基准价预填 50 种待询价材料，测算可算率上限。

用途：给决策一个量化依据——「补完这 50 种，价差可算率能到多少」。
只读 + 内存模拟，不写入 material_price_manual。
"""
from __future__ import annotations

import importlib.util
import os
import sqlite3
import sys

sys.stdout.reconfigure(encoding="utf-8")
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.environ.get(
    "PRICING_ROOT",
    os.path.join(os.path.dirname(os.path.dirname(HERE)), "out"))
QDB = os.path.join(ROOT, "sjms_quota.sqlite")


def _mod(name, fname):
    sp = importlib.util.spec_from_file_location(name, os.path.join(HERE, fname))
    m = importlib.util.module_from_spec(sp)
    sp.loader.exec_module(m)
    return m


def simulate(limit_codes: int = 200) -> dict:
    pdt = _mod("pdt", "price_diff_table.py")
    pm = _mod("pm", "pending_materials.py")

    base = pdt.build_diff(_codes(limit_codes))
    pending = pm.collect(limit_codes)
    names = {(x["材料"], x["单位"]) for x in pending["明细"]}
    # 模拟：把这些材料按定额基准价补上（价差=0），看多少行变为可算
    would = sum(1 for x in base["明细"]
                if x.get("价差金额") is None and (x["材料"], x["单位"]) in names)
    total = len(base["明细"])
    now_ok = base["可调整行"]
    return {"抽样子目": limit_codes, "价差明细行": total,
            "当前可算": now_ok, "当前可算%": round(100.0 * now_ok / max(total, 1), 2),
            "待询价材料种数": pending["待询价材料种数"],
            "补价后可转可算行": would,
            "补价后可算": now_ok + would,
            "补价后可算%": round(100.0 * (now_ok + would) / max(total, 1), 2)}


def _codes(n: int) -> list:
    con = sqlite3.connect(f"file:{QDB}?mode=ro", uri=True)
    try:
        return [r[0] for r in con.execute(
            "SELECT DISTINCT 子目编号 FROM quota_consum_full WHERE 册 LIKE '%2017%' "
            "AND 类别='2' LIMIT ?", (n,))]
    finally:
        con.close()


def main() -> int:
    r = simulate()
    print("抽样 %d 子目｜价差明细 %d 行" % (r["抽样子目"], r["价差明细行"]))
    print("当前可算 %d（%.2f%%）" % (r["当前可算"], r["当前可算%"]))
    print("待询价材料 %d 种，补价后可转可算 %d 行"
          % (r["待询价材料种数"], r["补价后可转可算行"]))
    print("→ 补价后可算 %d（**%.2f%%**）" % (r["补价后可算"], r["补价后可算%"]))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
