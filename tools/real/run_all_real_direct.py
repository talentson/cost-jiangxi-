# -*- coding: utf-8 -*-
"""13 本审核书逐本直价落库 + 下浮前/下浮后双值汇总（2026-11-10 更正后）。

对每本 `out\\projects\\real\\白改黑-*` 跑 `cli.py fee --mode direct`（落 fee_result），
从各自库内最新 fee_result 取「下浮前总造价 / 下浮后总造价」，加总后与
`out\\real\\v3_total_registry.json`（下浮后合计 113,534,078.10）对账。

产物：out\\real\\13本直价双值对照.md / .json
复现：python tools\\real\\run_all_real_direct.py
"""
import glob
import json
import os
import sqlite3
import subprocess
import sys
from decimal import Decimal

WS = r"D:\dsh\计价软件"
PY = r"D:\工作\audit\.venv\Scripts\python.exe"
CLI = os.path.join(WS, "tools", "cli.py")
OUT = os.path.join(WS, "out", "real")
ENV = dict(os.environ, PYTHONUTF8="1", PYTHONIOENCODING="utf-8")
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")


def Q(x):
    return Decimal(str(x)).quantize(Decimal("0.01"))


def main():
    reg_path = os.path.join(OUT, "v3_total_registry.json")
    reg = json.load(open(reg_path, encoding="utf-8")) if os.path.exists(reg_path) else {}
    reg_rows = {x["路"]: x for x in reg.get("rows", [])}
    dirs = sorted(glob.glob(os.path.join(WS, "out", "projects", "real", "白改黑-*")))
    rows, bad = [], []
    before_sum = after_sum = disc_sum = Decimal(0)
    for src in dirs:
        name = os.path.basename(src).replace("白改黑-", "")
        if name not in reg_rows:          # 项目级（无清单）不参与
            continue
        r = subprocess.run([PY, CLI, "fee", "--dir", src, "--mode", "direct"],
                           capture_output=True, timeout=600, env=ENV)
        out = (r.stdout + r.stderr).decode("utf-8", "replace")
        db = os.path.join(src, "project.db")
        con = sqlite3.connect("file:%s?mode=ro" % db.replace("\\", "/"), uri=True)
        con.row_factory = sqlite3.Row
        last = con.execute("select regime,total,payload from fee_result"
                           " order by id desc limit 1").fetchone()
        con.close()
        if r.returncode != 0 or last is None:
            bad.append(name)
            rows.append({"路": name, "rc": r.returncode, "错误": out.strip()[-200:]})
            continue
        p = json.loads(last["payload"])
        before = Q(p.get("下浮前总造价"))
        after = Q(p.get("total"))
        disc = Q(p.get("下浮额") or 0)
        exp = Q(reg_rows[name]["v3总造价"])
        before_sum += before
        after_sum += after
        disc_sum += disc
        ok = (after == exp and p.get("下浮率") == "0.945")
        if not ok:
            bad.append(name)
        rows.append({"路": name, "下浮前": str(before), "下浮率": p.get("下浮率"),
                     "下浮额": str(disc), "下浮后": str(after),
                     "表04_总造价": str(exp), "fee_result_regime": last["regime"],
                     "一致": ok})
    reg_after = Q(reg.get("v3总造价合计"))
    reg_before = Q(reg.get("下浮前合计"))
    reg_disc = Q(reg.get("下浮额合计"))
    total_ok = (after_sum == reg_after and before_sum == reg_before
                and disc_sum == reg_disc)
    result = "PASS" if not bad and total_ok and len(rows) == 13 else "FAIL:" + ",".join(bad)

    lines = ["# 13 本审核书逐本直价：下浮前 / 下浮后双值对照（2026-11-10）", "",
             "> 来源：`tools\\real\\run_all_real_direct.py` —— 逐本跑 `fee --mode direct` 落 `fee_result`，"
             "取每库最新一条。", "",
             "| 路 | 下浮前（税基×1.09） | 下浮率 | 下浮额 | 下浮后（＝表-04） | 与登记表 |",
             "|---|---|---|---|---|---|"]
    for x in rows:
        if "错误" in x:
            lines.append("| %s | 错误 | — | — | — | rc=%s |" % (x["路"], x["rc"]))
            continue
        lines.append("| %s | %s | %s | %s | %s | %s |" % (
            x["路"], x["下浮前"], x["下浮率"], x["下浮额"], x["下浮后"],
            "一致" if x["一致"] else "**不一致**"))
    lines += ["", "| 合计 | **%s** | — | **%s** | **%s** | %s |" % (
        before_sum, disc_sum, after_sum, "与登记表一致" if total_ok else "**与登记表不符**"),
        "", "登记表：下浮前合计 **%s**、下浮额合计 **%s**、下浮后合计 **%s**（差 %s / %s / %s）。"
        % (reg_before, reg_disc, reg_after,
           before_sum - reg_before, disc_sum - reg_disc, after_sum - reg_after),
        "", "说明：下浮系数 0.945（5.5%）的合同/招标依据未取得 → 总造价状态仍为「依据待核实」。",
        "RESULT=%s" % result]
    mp = os.path.join(OUT, "13本直价双值对照.md")
    open(mp, "w", encoding="utf-8").write("\n".join(lines) + "\n")
    jp = os.path.join(OUT, "13本直价双值对照.json")
    json.dump({"result": result, "rows": rows,
               "合计": {"下浮前": str(before_sum), "下浮额": str(disc_sum),
                      "下浮后": str(after_sum)},
               "登记表": {"下浮前": str(reg_before), "下浮额": str(reg_disc),
                       "下浮后": str(reg_after)}},
              open(jp, "w", encoding="utf-8"), ensure_ascii=False, indent=1)

    print("| 路 | 下浮前 | 下浮率 | 下浮额 | 下浮后 | 一致 |")
    for x in rows:
        if "错误" in x:
            print("| %s | 错误 rc=%s |" % (x["路"], x["rc"]))
        else:
            print("| %s | %s | %s | %s | %s | %s |" % (
                x["路"], x["下浮前"], x["下浮率"], x["下浮额"], x["下浮后"],
                "OK" if x["一致"] else "DIFF"))
    print("合计：下浮前=%s 下浮额=%s 下浮后=%s；登记表 %s/%s/%s"
          % (before_sum, disc_sum, after_sum, reg_before, reg_disc, reg_after))
    print("RESULT=%s" % result)
    print("MD=%s\nJSON=%s" % (mp, jp))
    return 0 if result == "PASS" else 1


if __name__ == "__main__":
    sys.exit(main())
