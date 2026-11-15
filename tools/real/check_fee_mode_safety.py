# -*- coding: utf-8 -*-
"""`fee --mode auto` 入口安全守卫。

背景：`tools\\cli.py` 的 `cmd_fee` 里有
    if mode == "direct" or (mode == "auto" and n_sub == 0 and n_ref > 0):
即 **只要 `boq_subitem` 一有行，auto 就落到入口 A（定额组价）**。
13 本真实工程全部有 `ref_price`，一旦数据侧/引擎导入挂接，auto 会静默换算法——
算出来的总造价与 9,699,371.21 那套基准不再可比，且**不会报错**。

本脚本用一个临时副本证明：插入 1 条挂接后，`fee --mode auto` 与 `--mode direct`
必须给出**同一个 total**。不等 → exit 1（守卫失败），并指向 `cli.py:677`。

用法：python tools\\real\\check_fee_mode_safety.py
退出码：0 = 安全；1 = auto 被挂接切换（缺陷仍在）；2 = 环境/素材缺失。
"""
import os
import re
import shutil
import sqlite3
import subprocess
import sys
import tempfile

WS = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
SRC_DB = os.path.join(WS, "out", "projects", "real", "白改黑-合盛路", "project.db")
CLI = os.path.join(WS, "tools", "cli.py")
PY = sys.executable

TOTAL_RE = re.compile(r"total=([0-9.]+)")


def run_fee(d, mode):
    p = subprocess.run([PY, CLI, "fee", "--dir", d, "--mode", mode],
                       capture_output=True, text=True, encoding="utf-8", errors="replace",
                       timeout=180)
    m = TOTAL_RE.search(p.stdout or "")
    return p.returncode, (m.group(1) if m else None), (p.stdout or "") + (p.stderr or "")


def main():
    if not os.path.isfile(SRC_DB):
        print("素材缺失：%s" % SRC_DB)
        return 2
    tmp = tempfile.mkdtemp(prefix="feesafe_")
    try:
        d = os.path.join(tmp, "proj")
        os.makedirs(d)
        db = os.path.join(d, "project.db")
        shutil.copy2(SRC_DB, db)

        print("== 基线：未插入挂接 ==")
        rc0, t0, out0 = run_fee(d, "auto")
        print("   auto   rc=%s total=%s" % (rc0, t0))
        rc1, t1, _ = run_fee(d, "direct")
        print("   direct rc=%s total=%s" % (rc1, t1))
        if t1 is None:
            print("!! direct 都算不出总造价，环境异常")
            print((out0 or "")[-800:])
            return 2
        ok_base = (t0 == t1)
        print("   基线一致: %s" % ok_base)

        print("\n== 插入 1 条 boq_subitem 后再跑 auto ==")
        con = sqlite3.connect(db)
        item = con.execute("select id from boq_item limit 1").fetchone()
        if not item:
            con.close()
            print("!! 无 boq_item，无法构造")
            return 2
        con.execute(
            "insert into boq_subitem(item_id,quota_code,content,price_grade,unit_price,price_src,updated_at)"
            " values (?,?,?,?,?,?,datetime('now'))", (item[0], "未挂接定额码", 0.01, "PENDING", None, "guard"))
        con.commit()
        n_sub = con.execute("select count(*) from boq_subitem").fetchone()[0]
        con.close()
        print("   插入后 boq_subitem=%d 行" % n_sub)

        rc2, t2, out2 = run_fee(d, "auto")
        print("   auto   rc=%s total=%s" % (rc2, t2))
        if t2 == t1 and rc2 == 0:
            print("\nGUARD_RESULT=PASS（auto 未被挂接切换，仍走入口 B）")
            return 0
        print("\nGUARD_RESULT=FAIL（auto 被挂接切换或崩溃）")
        print("  期望 total=%s，实得 rc=%s total=%s" % (t1, rc2, t2))
        print("  修法（cli.py:677）：判据改为 `n_ref > 0 → 入口 B`，忽略 n_sub；")
        print("        要出入口 A 必须显式 `--mode composed`。")
        tail = (out2 or "").strip().splitlines()[-4:]
        for line in tail:
            print("    | " + line[:160])
        return 1
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    raise SystemExit(main())
