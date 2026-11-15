# -*- coding: utf-8 -*-
"""`fee --mode` 入口调度矩阵自测（D-06）。

判据（2026-11-11 定死）：
  · 有清单价（`boq_item.ref_price/ref_amount`）的工程，`--mode auto` **一律入口 B（直价）**，
    与 `boq_subitem` 有多少行**无关**；
  · 出入口 A（定额组价）必须显式 `--mode composed`（`quota` 保留为同义）；
  · 显式 composed 时，若本工程含清单价，必须打 `WARN`，不得静默给出与表-04 不可比的数；
  · 定额码不在引擎库 → **不崩、不计 0**，进「未组价」清单。

用法：python tools\\selftest_fee_mode_dispatch.py
退出码：0 = 全部通过；1 = 有断言不成立。
"""
import os
import re
import shutil
import sqlite3
import subprocess
import sys
import tempfile

WS = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CLI = os.path.join(WS, "tools", "cli.py")
SRC_DB = os.path.join(WS, "out", "projects", "real", "白改黑-合盛路", "project.db")
PY = sys.executable
TOTAL_RE = re.compile(r"\btotal=([0-9.]+)")
BASE_TOTAL = "9699371.21"

results = []


def case(name, cond, note=""):
    results.append((name, bool(cond), note))
    print("%s %s%s" % ("PASS" if cond else "FAIL", name,
                       ("  ← " + note) if note and not cond else ""))


def run_fee(d, mode):
    p = subprocess.run([PY, CLI, "fee", "--dir", d, "--mode", mode],
                       capture_output=True, text=True, encoding="utf-8",
                       errors="replace", timeout=180)
    out = (p.stdout or "") + (p.stderr or "")
    m = TOTAL_RE.search(p.stdout or "")
    return p.returncode, (m.group(1) if m else None), out


def prep(tmp, tag):
    d = os.path.join(tmp, tag)
    os.makedirs(d, exist_ok=True)
    shutil.copy2(SRC_DB, os.path.join(d, "project.db"))
    return d, os.path.join(d, "project.db")


def main():
    if not os.path.isfile(SRC_DB):
        print("素材缺失：%s" % SRC_DB)
        return 2
    sys.path.insert(0, os.path.join(WS, "tools", "engine"))
    import calc_boq_poc as engine
    known_quota = sorted(engine.QUOTA.keys())[0]

    tmp = tempfile.mkdtemp(prefix="feedispatch_")
    try:
        # 1 原样（本就有 2 条演示挂接）：auto 必须 = direct，且不崩
        d1, db1 = prep(tmp, "asis")
        rc, t, out = run_fee(d1, "auto")
        case("1 原样 n_sub>0：auto rc=0 且 total=direct", rc == 0 and t == BASE_TOTAL,
             "rc=%s total=%s" % (rc, t))
        case("1b 原样 auto 打 FEE_MODE=direct", "FEE_MODE=direct(auto" in out)
        case("1c 原样无 traceback", "Traceback" not in out)

        # 2 删掉全部挂接：auto 仍是直价（不该因为没挂接才算直价）
        d2, db2 = prep(tmp, "nosub")
        con = sqlite3.connect(db2)
        con.execute("delete from boq_subitem")
        con.execute("delete from conversion_instance")
        con.commit()
        con.close()
        rc, t, out = run_fee(d2, "auto")
        case("2 无挂接：auto 仍入口 B 且同值", rc == 0 and t == BASE_TOTAL,
             "rc=%s total=%s" % (rc, t))

        # 3 D-06 本体：插入**定额库里存在**的定额码 → auto 仍必须直价
        #    （旧逻辑此时会静默换算法、算出一个不报错但不同的总造价）
        d3, db3 = prep(tmp, "known")
        con = sqlite3.connect(db3)
        item = con.execute("select id from boq_item limit 1").fetchone()[0]
        con.execute("insert into boq_subitem(item_id,quota_code,content,price_grade,"
                    "unit_price,price_src,updated_at) values (?,?,?,?,?,?,datetime('now'))",
                    (item, known_quota, 1.0, "PENDING", None, "selftest"))
        con.commit()
        con.close()
        rc, t, out = run_fee(d3, "auto")
        case("3 含可解析定额码：auto 仍直价同值（D-06 核心）",
             rc == 0 and t == BASE_TOTAL, "rc=%s total=%s" % (rc, t))
        rc_c, t_c, out_c = run_fee(d3, "composed")
        case("3b 同库 --mode composed 显式组价：给出不同值或拒出，反正 ≠ 直价基准",
             (t_c != BASE_TOTAL) or t_c is None, "composed total=%s" % t_c)
        case("3c 显式 composed 必须打 WARN 不得与表-04 对账",
             "WARN FEE_MODE=composed" in out_c and "表-04" in out_c)
        case("3d 显式 composed 不崩（无 traceback）", "Traceback" not in out_c)

        # 4 不可解析定额码（数据侧 PENDING 常态）→ composed 不崩、不静默 0
        d4, db4 = prep(tmp, "unknown")
        con = sqlite3.connect(db4)
        con.execute("delete from boq_subitem")
        con.execute("delete from conversion_instance")
        items = [r[0] for r in con.execute("select id from boq_item").fetchall()]
        for i in items:
            con.execute("insert into boq_subitem(item_id,quota_code,content,price_grade,"
                        "unit_price,price_src,updated_at)"
                        " values (?,?,?,?,?,?,datetime('now'))",
                        (i, "X-不存在的定额码", 1.0, "PENDING", None, "selftest"))
        con.commit()
        con.close()
        rc, t, out = run_fee(d4, "composed")
        case("4 定额码全不可解析：composed 不崩", "Traceback" not in out, out[-300:])
        case("4b 全不可解析：报 未组价 / 不冒充总造价",
             ("未组价" in out or "定额码不在引擎库" in out) and t is None,
             "total=%s" % t)
        rc_a, t_a, out_a = run_fee(d4, "auto")
        case("4c 同库 auto 仍直价同值", rc_a == 0 and t_a == BASE_TOTAL,
             "rc=%s total=%s" % (rc_a, t_a))

        # 5 无清单价：auto 落入口 A（quota），不打 direct
        d5, db5 = prep(tmp, "noref")
        con = sqlite3.connect(db5)
        con.execute("update boq_item set ref_price=null, ref_amount=null")
        con.commit()
        con.close()
        rc, t, out = run_fee(d5, "auto")
        case("5 无清单价：auto 落入口 A（FEE_MODE=quota）",
             "FEE_MODE=quota(auto" in out, out[:300])
        # 6 无清单价 + --mode direct → 拦下，exit 2
        rc, t, out = run_fee(d5, "direct")
        case("6 无清单价却要直价：exit 2 并指路", rc == 2 and "import-boq-xlsx" in out,
             "rc=%s" % rc)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)

    ok = sum(1 for _, c, _ in results if c)
    bad = [(n, note) for n, c, note in results if not c]
    print("\nFEE_MODE_DISPATCH_SELFTEST=%s pass=%d fail=%d"
          % ("PASS" if not bad else "FAIL", ok, len(bad)))
    return 0 if not bad else 1


if __name__ == "__main__":
    sys.exit(main())
