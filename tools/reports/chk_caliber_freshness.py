# -*- coding: utf-8 -*-
"""出件新鲜度判据：**不启动 LibreOffice**，只重算「数」再和已出的 20 份对账。

为什么需要它（2026-11-16 收口阶段）：
  发布包里的 20 份件是在某个时刻生成的。若之后引擎或数据改了数，
  包里的件就是**过期件**——schema 照样 PASS、同源自检照样差 0.00，看不出来。
  这就是「写假值比崩更危险」的同族：过期的真值，看起来和真值一样。

做什么（全部无 UI、无 LO）：
  ① 用当前代码 + 当前数据重算 payload → 与 caliber_data.json 的 source_hash 比；
  ② 用 BUILDERS 重算每张平表的行 → 数「缺源·不出数」/「待核实」→ 与 verify[口径][表] 比；
  ③ 复核 tables_meta：条数、哈希能否复算。

不做什么（说清边界）：
  · 表-09 2013 走分段写件（_write_t09_blocks），行不是 BUILDERS 的产物 → 该表记 SKIP，不假装判过；
  · 不判版面、不判 PDF → 那是 verify_layout / verify_caliber 的事；
  · 不重出件。判据只回答一个问题：**现有件还是不是当前代码与数据的产物。**

退出码：0=新鲜（或全部 SKIP 且已说明）；1=过期（必须重出）；2=用法/环境错误。
"""
from __future__ import annotations

import hashlib
import json
import os
import sys

# lo_uno 在模块导入时会把解释器切成 LibreOffice 自带的 python（见 lo_uno.py:47）。
# 本判据只重算数字、从不启动 soffice，用不到自带 python；这里先关掉切换，
# 避免「看起来在 venv 里跑、实际在另一个解释器里跑」这种隐性环境差异。
os.environ.setdefault("LO_REEXEC", "1")

HERE = os.path.dirname(os.path.abspath(__file__))
WS = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, HERE)
DATA_JSON = os.path.join(WS, "out", "reports", "caliber", "caliber_data.json")

OK, BAD, NA = [], [], []


def chk(name, cond, detail=""):
    if cond:
        OK.append(name)
        print("%-64s PASS %s" % (name, detail if detail else ""))
    else:
        BAD.append(name)
        print("%-64s FAIL %s" % (name, detail))


def na(name, why):
    NA.append(name)
    print("%-64s SKIP %s" % (name, why))


def _sha8(obj):
    raw = json.dumps(obj, ensure_ascii=False, sort_keys=True,
                     separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(raw).hexdigest()[:8]


def main(argv=()):
    data_json = DATA_JSON
    from argv_strict import parse
    opt = parse(argv, {"--json": 1},
                usage="chk_caliber_freshness.py [--json PATH]",
                prog="chk_caliber_freshness.py")
    if opt.get("--json"):
        data_json = opt["--json"]
    if not os.path.exists(data_json):
        print("用法错误：找不到 %s（先跑 gen_caliber_reports.py）" % data_json)
        return 2
    prev = json.load(open(data_json, encoding="utf-8"))

    try:
        import gen_caliber_reports as G          # 模块级会 exec lo_uno，但不启动 soffice
        CP = G.CP
    except Exception as e:                                     # noqa: BLE001
        print("环境错误：导入生成器失败：%s" % e)
        return 2

    # ---- ① payload 是否与当前代码/数据一致
    try:
        d = G.collect()
        payload = G.payload_of(d)
        h_now = G.sha8(payload)
    except Exception as e:                                     # noqa: BLE001
        print("环境错误：重算 payload 失败：%s" % e)
        return 2
    h_old = prev.get("source_hash")
    chk("payload 与已出件同源（source_hash %s）" % h_old, h_now == h_old,
        "" if h_now == h_old else "现在重算是 %s → 件已过期，必须重出" % h_now)

    # ---- ② 每张平表：重算行 → 数两种不可用金额 → 与表元数据比
    PENDING = G.PENDING
    for cal in ("2013", "2024"):
        spec = prev.get("verify", {}).get(cal) or {}
        for key, _n, _s, _ls in CP.TABLES:
            ent = spec.get(key) or {}
            got_m = ent.get("缺源金额处数")
            got_p = ent.get("待核实金额处数")
            if not _n and not ent:
                continue
            if key == "表-09" and CP.blocks_of(cal, key):
                na("%s %-5s 新鲜度" % (cal, key), "分段写件（_write_t09_blocks），非 BUILDERS 产物")
                continue
            if got_m is None:
                chk("%s %-5s 表元数据含缺源计数" % (cal, key), False,
                    "字段缺失（旧件）→ 无法判新鲜度")
                continue
            try:
                rows, _exp = G.BUILDERS[key](cal, d, h_now)
            except Exception as e:                             # noqa: BLE001
                chk("%s %-5s 可重算行" % (cal, key), False, "%s: %s" % (type(e).__name__, e))
                continue
            m_now = sum(1 for r in rows for v in r if v == "缺源·不出数")
            p_now = sum(1 for r in rows for v in r if v == PENDING)
            chk("%s %-5s 缺源处数 %s / 待核实处数 %s 与件一致" % (cal, key, got_m, got_p),
                (m_now, p_now) == (got_m, got_p),
                "" if (m_now, p_now) == (got_m, got_p)
                else "现在重算 %s / %s" % (m_now, p_now))

    # ---- ③ tables_meta 自身是否可复算、条数是否齐
    tm = prev.get("tables_meta") or {}
    keys = tm.get("keys") or []
    if keys and tm.get("hash"):
        sub = {cal: {k: {kk: (prev["verify"][cal][k]).get(kk) for kk in keys}
                     for k in prev["verify"][cal]} for cal in prev["verify"]}
        chk("tables_meta.hash 可复算（%s）" % tm.get("hash"), _sha8(sub) == tm.get("hash"),
            "" if _sha8(sub) == tm.get("hash") else "复算是 %s" % _sha8(sub))
        n = sum(len(v) for v in prev["verify"].values())
        chk("tables_meta 条数 %s = 表数 %d" % (tm.get("count"), n),
            tm.get("count") == n, "")
    else:
        chk("tables_meta 含 hash 与 keys", False, "字段缺失（旧件）")

    print("\nCALIBER_FRESHNESS=%s pass=%d fail=%d skip=%d"
          % ("PASS" if not BAD else "FAIL", len(OK), len(BAD), len(NA)))
    if BAD:
        print("  过期或不一致的项见上；处置：重跑 gen_caliber_reports.py 后再复跑本判据")
    return 0 if not BAD else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
