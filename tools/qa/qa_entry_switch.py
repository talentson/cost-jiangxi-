# -*- coding: utf-8 -*-
"""入口切换机检（计价测试 2026-11-11，Chief 定的判据）。

判据：**有 ref_price 的真实工程里，出现 boq_subitem 之后，`fee --mode auto` 仍必须走入口 B（直价），
total 与 `--mode direct` 完全一致**；崩（KeyError/traceback）也算不成立——因为崩得响只是运气，
定额号恰好存在时它会「安静地算出另一个总造价」，那才是真正危险的。

三步对照（都在 合盛路 副本上做）：
  ① direct                 → 基准 total
  ② 清空 boq_subitem 后 auto → 必须 == ①（证明基准本身能跑通）
  ③ 插回 1 条真实子目（REAL/A1-1）后 auto → 必须仍 == ①

退出码：0 = 成立；1 = 不成立；2 = 环境缺失。
"""

import os
import re
import shutil
import sqlite3
import subprocess
import sys

WS = r"D:\dsh\计价软件"
PY = sys.executable
CLI = os.path.join(WS, "tools", "cli.py")
SRC = os.path.join(WS, "out", "projects", "real", "白改黑-合盛路")
WORK = os.path.join(WS, "out", "qa", "_auto_entry")


def run(mode):
    r = subprocess.run([PY, CLI, "fee", "--dir", WORK, "--mode", mode],
                       capture_output=True, cwd=WS)
    txt = (r.stdout or b"").decode("utf-8", "replace") + (r.stderr or b"").decode("utf-8", "replace")
    m = re.search(r"total=([\d.]+)", txt)
    err = ""
    if m is None:
        for ln in reversed(txt.strip().splitlines()):
            if ln.strip():
                err = ln.strip()[:120]
                break
    return r.returncode, (m.group(1) if m else None), err


def db():
    return sqlite3.connect(os.path.join(WORK, "project.db"))


def main():
    if not os.path.exists(os.path.join(SRC, "project.db")):
        print("ENTRY_SWITCH=UNVERIFIED reason=缺示例工程")
        return 2
    if os.path.exists(WORK):
        shutil.rmtree(WORK, ignore_errors=True)
    shutil.copytree(SRC, WORK)

    rc1, t1, e1 = run("direct")
    print("① direct                    rc=%s total=%s %s" % (rc1, t1, e1))
    if t1 is None:
        print("ENTRY_SWITCH=UNVERIFIED reason=direct 未取到 total")
        return 2

    con = db()
    kept = con.execute("select item_id,quota_code,price_grade from boq_subitem").fetchall()
    con.execute("delete from boq_subitem")
    con.commit()
    con.close()
    print("   （副本原有子目 %d 条，先清空作基准：%s）" % (len(kept), kept))

    rc2, t2, e2 = run("auto")
    ok2 = (rc2 == rc1 and t2 == t1)
    print("② auto（无子目）             rc=%s total=%s  %s%s"
          % (rc2, t2, "一致" if ok2 else "**不成立**", ("  ← " + e2) if e2 else ""))

    con = db()
    real = next((k for k in kept if str(k[2]).upper() == "REAL"), None)
    item_id = con.execute("select id from boq_item order by id limit 1").fetchone()[0]
    qcode = real[1] if real else "A1-1"
    con.execute("insert into boq_subitem(item_id,quota_code,content,price_grade,price_src,updated_at)"
                " values(?,?,?,?,?,datetime('now'))",
                (item_id, qcode, 1.0, "REAL", "QA_ENTRY_TEST"))
    con.commit()
    n = con.execute("select count(*) from boq_subitem").fetchone()[0]
    con.close()
    print("   （插回 1 条：%s，现 %d 条）" % (qcode, n))

    rc3, t3, e3 = run("auto")
    ok3 = (rc3 == rc1 and t3 == t1)
    kind = ""
    if rc3 != rc1:
        kind = "崩溃/非 0 退出"
    elif t3 != t1:
        kind = "**静默换了算法，total 变了**（最危险）"
    else:
        kind = "一致"
    print("③ auto（插回 1 条子目）       rc=%s total=%s  %s%s"
          % (rc3, t3, kind, ("  ← " + e3) if e3 else ""))

    ok = ok2 and ok3
    print("\nENTRY_SWITCH=%s（基准 %s）" % ("PASS" if ok else "FAIL", t1))
    if not ok:
        print("  判据：有 ref_price 的工程里出现 boq_subitem 后，auto 不得换入口。")
        print("  现状：cli.py:677 `if mode == 'direct' or (mode == 'auto' and n_sub == 0 and n_ref > 0)`"
              " → 子目一出现就落到 compute_fee（入口 A）。")
        print("  另注：合盛路副本**原本就有 %d 条子目**（P6.3 演示写入），所以今天 `fee --mode auto`"
              "在这本上就已经不走直价了。" % len(kept))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
