# -*- coding: utf-8 -*-
"""独立复现 WEB_SELFTEST 那次 `153/1` 抖动。

界面报：唯一带墙钟阈值的是 selftest.py:294「信息价状态：接口 200 且 3 秒内返回」
（`st["elapsed_ms"] <= st["budget_ms"] == 3000`），那次紧跟在全量 pytest 之后跑。

本脚本只做一件事：**量 elapsed_ms 的分布**，看在什么条件下会越过 3000。
**不动阈值、不改判据**——调宽阈值就是为凑绿改判据。
"""
from __future__ import annotations

import io
import json
import os
import statistics
import subprocess
import sys
import time
import urllib.request
from datetime import datetime

WS = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
PY = r"D:\工作\audit\.venv\Scripts\python.exe"
URL = "http://127.0.0.1:8765/api/info_price/status"
BUDGET = 3000


def hit() -> dict:
    t0 = time.time()
    try:
        with urllib.request.urlopen(URL, timeout=30) as r:
            body = json.loads(r.read().decode("utf-8"))
    except Exception as exc:
        return {"ok": False, "wall_ms": int((time.time() - t0) * 1000), "err": str(exc)[:80]}
    wall = int((time.time() - t0) * 1000)
    return {"ok": body.get("ok") is True,
            "elapsed_ms": body.get("elapsed_ms"),
            "budget_ms": body.get("budget_ms"),
            "wall_ms": wall,
            "db_check": (body.get("db_check") or {}).get("match", "?")}


def burst(n: int, tag: str) -> list:
    out = []
    for i in range(n):
        r = hit()
        r["tag"] = tag
        out.append(r)
        disp = r.get("elapsed_ms")
        flag = "" if (isinstance(disp, int) and disp <= BUDGET) else "  ← **超预算/异常**"
        print("  %-8s #%-2d elapsed=%-6s wall=%-6s%s"
              % (tag, i + 1, disp if disp is not None else "ERR", r["wall_ms"], flag), flush=True)
    return out


def summary(rows: list, tag: str) -> None:
    e = [r["elapsed_ms"] for r in rows if isinstance(r.get("elapsed_ms"), int)]
    if not e:
        print("  %s：无有效 elapsed" % tag)
        return
    print("  %-8s n=%d ｜ min=%d ｜ p50=%d ｜ max=%d ｜ 均值=%.0f ｜ 超 %dms 的 %d 次"
          % (tag, len(e), min(e), int(statistics.median(e)), max(e),
             statistics.mean(e), BUDGET, sum(1 for x in e if x > BUDGET)))


def main() -> int:
    print("RUN_AT %s" % datetime.now().strftime("%Y-%m-%d %H:%M:%S"))
    print("阈值：elapsed_ms <= budget_ms == %d（selftest.py:294，**不调宽**）" % BUDGET)
    print("=" * 74)

    print("① 静默态（没有别的重活）：")
    quiet = burst(20, "静默")
    summary(quiet, "静默")

    print()
    print("② 全量 pytest 压着跑（复现界面那次的条件）：")
    env = dict(os.environ, PYTHONUTF8="1", TEMP=r"D:\dsh\_tmp", TMP=r"D:\dsh\_tmp")
    bt = r"D:\dsh\pytest_tmp_flake_%s" % datetime.now().strftime("%H%M%S")
    proc = subprocess.Popen([PY, "-m", "pytest", "tests", "--basetemp=" + bt, "-x", "-q"],
                            stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                            text=True, encoding="utf-8", errors="replace", env=env, cwd=WS)
    time.sleep(2)
    loaded = burst(25, "压载")
    proc.terminate()
    try:
        proc.wait(timeout=20)
    except Exception:
        proc.kill()
    summary(loaded, "压载")

    print()
    print("③ 紧跟全量之后（界面报抖动的时点）：")
    after = burst(15, "之后")
    summary(after, "之后")

    allrows = quiet + loaded + after
    over = [r for r in allrows if isinstance(r.get("elapsed_ms"), int)
            and r["elapsed_ms"] > BUDGET]
    errs = [r for r in allrows if not isinstance(r.get("elapsed_ms"), int)]
    print()
    print("=" * 74)
    print("合计 %d 次调用 ｜ 超预算 %d 次 ｜ 请求失败 %d 次" % (len(allrows), len(over), len(errs)))
    verdict = ("复现（%d 次越过 %dms，最大 %dms）" % (len(over), BUDGET, max(
        r["elapsed_ms"] for r in over)) if over else
        "未复现（%d 次全部 ≤ %dms，最大 %dms）"
        % (len(allrows), BUDGET, max(r["elapsed_ms"] for r in allrows
                                     if isinstance(r.get("elapsed_ms"), int))))
    print("VERDICT=%s" % verdict)
    out = os.path.join(WS, "out", "qa", "web_selftest_flake_%s.json"
                       % datetime.now().strftime("%Y%m%d_%H%M%S"))
    with io.open(out, "w", encoding="utf-8") as f:
        json.dump({"run_at": datetime.now().isoformat(timespec="seconds"), "budget_ms": BUDGET,
                   "rows": allrows, "verdict": verdict}, f, ensure_ascii=False, indent=2)
    print("产物 %s" % out)
    return 0 if not over else 1


if __name__ == "__main__":
    raise SystemExit(main())
