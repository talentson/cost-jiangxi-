r"""总造价层判据的可复算证明：造出「相邻两行 fee_result」这个对象。

流程（全在副本上，不动 out 下的 W2_合成夹具）：
 1 拷 W2_合成夹具 → out\_验收\W4_两行取费
 2 fee                      → 第 1 行（记录 last_log_id）
 3 set-composition 改含量   → 写一条 operation_log（带 impact）
 4 fee                      → 第 2 行（记录 last_log_id）
 5 判：
   清单层  Σdelta_amount(log_before, log_after] == ΔA（payload.A 之差）
   总造价层 相邻两行 total 之差 = 记录值；ΔA→Δtotal 的桥由取费公式决定，
            只报数不强行相等（跨口径对比是今天已栽过的坑）
用法：python tools\\real\\proof_two_fee_rows.py
"""
import json
import os
import shutil
import sqlite3
import subprocess
import sys
from decimal import Decimal

WS = r"D:\dsh\计价软件"
PY = sys.executable
CLI = os.path.join(WS, "tools", "cli.py")
SRC = os.path.join(WS, "out", "_验收", "W2_合成夹具")
DST = os.path.join(WS, "out", "_验收", "W4_两行取费")


def D(x):
    if x is None:
        return None
    s = str(x).strip()
    return None if s in ("", "None", "null") else Decimal(s)


def run(*args):
    r = subprocess.run([PY, CLI] + list(args), capture_output=True, text=True,
                       encoding="utf-8", errors="replace", cwd=WS)
    out = (r.stdout or "") + (r.stderr or "")
    for ln in out.strip().splitlines():
        if ln.strip():
            print("   | " + ln.strip())
    return r.returncode, out


def main():
    print("=" * 78)
    print("RUN_AT=%s" % __import__("datetime").datetime.now().strftime("%Y-%m-%d %H:%M:%S"))
    if os.path.isdir(DST):
        shutil.rmtree(DST)
    shutil.copytree(SRC, DST)
    print("① 副本：%s ← %s" % (DST, SRC))

    print("② 第一次 fee")
    rc1, o1 = run("fee", "--dir", DST, "--regime", "2013")
    print("   rc=%s" % rc1)

    print("③ 编辑：钢梯组价 A6-29 含量 1 → 2（A6-157 保持 1）")
    rc2, o2 = run("set-composition", "--dir", DST, "--code", "010606008001",
                  "--comps", "A6-29:2|A6-157:1")
    print("   rc=%s" % rc2)

    print("④ 第二次 fee")
    rc3, o3 = run("fee", "--dir", DST, "--regime", "2013")
    print("   rc=%s" % rc3)

    con = sqlite3.connect(os.path.join(DST, "project.db"))
    con.row_factory = sqlite3.Row
    rows = con.execute("select id,regime,total,created_at,last_log_id,payload "
                       "from fee_result order by id").fetchall()
    print("⑤ fee_result 行数=%d" % len(rows))
    info = []
    for r in rows:
        p = json.loads(r["payload"] or "{}")
        info.append({"id": r["id"], "total": D(r["total"]), "A": D(p.get("A")),
                     "A1": D(p.get("A1")), "last_log_id": r["last_log_id"],
                     "at": r["created_at"]})
        print("   id=%s total=%s A=%s last_log_id=%s at=%s"
              % (r["id"], r["total"], p.get("A"), r["last_log_id"], r["created_at"]))

    # 日志区间内的 impact
    if len(info) >= 2:
        a, b = info[0], info[-1]
        lo = a["last_log_id"] or 0
        hi = b["last_log_id"] or 0
        logs = con.execute("select id,action,target,payload from operation_log "
                           "where id>? and id<=? order by id", (lo, hi)).fetchall()
        print("⑥ 区间日志 (log_id %s, %s]：%d 条" % (lo, hi, len(logs)))
        sd = Decimal("0")
        for lg in logs:
            pl = json.loads(lg["payload"] or "{}")
            imp = pl.get("impact") or {}
            dv = D(imp.get("delta_amount"))
            print("   #%s %s %s source=%s delta=%s scope=%s reason=%s"
                  % (lg["id"], lg["action"], lg["target"], imp.get("source"),
                     dv, imp.get("scope"), imp.get("reason_code")))
            if dv is not None:
                sd += dv
        print("   Σdelta_amount=%s" % sd)
        dA = (b["A"] - a["A"]) if (a["A"] is not None and b["A"] is not None) else None
        dT = (b["total"] - a["total"]) if (a["total"] is not None and b["total"] is not None) else None
        print("⑦ 清单层 Σdelta vs ΔA：Σ=%s ΔA=%s 相等=%s" % (sd, dA, sd == dA))
        print("⑧ 总造价层 Δtotal（记录值，非推定）=%s" % dT)
        print("   桥（只报不强行相等）：Δtotal/ΔA=%s"
              % ((dT / dA) if (dT is not None and dA) else "N/A"))
        ok1 = (dA is not None and sd == dA)
        ok2 = (dT is not None and dT != 0)
        print("PROOF_TWO_FEE_ROWS=%s 清单层=%s 总造价层出数=%s"
              % ("PASS" if (ok1 and ok2) else "FAIL", ok1, ok2))
    else:
        print("PROOF_TWO_FEE_ROWS=FAIL 只有 %d 行，无法取相邻两行" % len(rows))
    con.close()
    print("=" * 78)
    return 0


if __name__ == "__main__":
    sys.exit(main())
