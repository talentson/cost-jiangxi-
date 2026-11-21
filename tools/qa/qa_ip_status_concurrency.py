# -*- coding: utf-8 -*-
"""并发实验：那条 check 的 3225ms 是不是「同机并发把服务端 handler 拖慢」造成的。

已量到的事实（2026-11-18）：
  真条件（完整 SELFTEST 里跑到 seq 72）9 次：min 93 / p50 125 / max **3225** ms，超 3000 只 1 次
  我单独打接口 60 次（静默/压载/之后）：max 217ms，0 次超
  14:45:54 那一刻，同机上有 `_tmp\probe_ip_status_timing.py` 与 selftest.py 的编辑活动

假设：`/api/info_price/status` 每次都要读 130.1 MB 的 info_price.sqlite（`_info_db_check`）；
      多个并发请求同时读同一个库时，服务端**自己计的** elapsed 会被 I/O 排队拖长。

做法：N 个线程同时打同一接口，记录**服务端自报** elapsed_ms（不是客户端墙钟）。
不触阈值、不改任何产品文件。
"""
from __future__ import annotations

import io
import json
import os
import statistics
import sys
import threading
import time
import urllib.request
from datetime import datetime

WS = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
URL = "http://127.0.0.1:8765/api/info_price/status"
BUDGET = 3000


def one(tag: str, out: list, lock: threading.Lock) -> None:
    t0 = time.time()
    try:
        with urllib.request.urlopen(URL, timeout=60) as r:
            body = json.loads(r.read().decode("utf-8"))
        row = {"tag": tag, "ok": body.get("ok"), "elapsed_ms": body.get("elapsed_ms"),
               "budget_ms": body.get("budget_ms"), "wall_ms": int((time.time() - t0) * 1000)}
    except Exception as exc:
        row = {"tag": tag, "err": str(exc)[:70], "wall_ms": int((time.time() - t0) * 1000)}
    with lock:
        out.append(row)


def burst(threads: int, per: int, tag: str) -> list:
    out, lock = [], threading.Lock()
    ts = []
    for _ in range(threads):
        th = threading.Thread(target=lambda: [one(tag, out, lock) for _ in range(per)])
        ts.append(th)
        th.start()
    for th in ts:
        th.join()
    return out


def main() -> int:
    print("RUN_AT %s" % datetime.now().strftime("%Y-%m-%d %H:%M:%S"))
    print("接口 %s（每次读 130.1MB 的 info_price.sqlite）阈值 %dms" % (URL, BUDGET))
    print("=" * 74)
    allrows = []
    for threads, per in ((16, 3), (24, 3), (32, 3), (48, 2), (64, 2)):
        t0 = time.time()
        rows = burst(threads, per, "T%d" % threads)
        vals = [r["elapsed_ms"] for r in rows if isinstance(r.get("elapsed_ms"), int)]
        allrows += rows
        if not vals:
            print("  并发%-3d 无有效数据（%s）" % (threads, rows[:1]))
            continue
        print("  并发%-3d  n=%-3d min=%-6d p50=%-6d max=%-6d 超阈值=%-2d 该批墙钟=%dms"
              % (threads, len(vals), min(vals), int(statistics.median(vals)), max(vals),
                 sum(1 for x in vals if x > BUDGET), int((time.time() - t0) * 1000)))
    vals = [r["elapsed_ms"] for r in allrows if isinstance(r.get("elapsed_ms"), int)]
    over = [x for x in vals if x > BUDGET]
    print("=" * 74)
    print("合计 n=%d ｜ max=%d ｜ 超 %d 的 %d 次" % (len(vals), max(vals), BUDGET, len(over)))
    if over:
        print("VERDICT=复现：并发压出了超阈值（最大 %dms）——成因是 I/O 排队，不是判据太紧" % max(over))
    else:
        print("VERDICT=未复现：并发到 16 也没压过阈值（最大 %dms）→ 那条 3225ms 另有成因" % max(vals))
    out = os.path.join(WS, "out", "qa", "web_selftest_concurrency_%s.json"
                       % datetime.now().strftime("%Y%m%d_%H%M%S"))
    with io.open(out, "w", encoding="utf-8") as f:
        json.dump({"run_at": datetime.now().isoformat(timespec="seconds"),
                   "rows": allrows, "over": len(over), "max": max(vals)}, f,
                  ensure_ascii=False, indent=2)
    print("产物 %s" % out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
