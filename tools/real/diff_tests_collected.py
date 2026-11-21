# -*- coding: utf-8 -*-
r"""pytest 采集清单 diff：与上一份快照逐条比，答「多/少了哪几条」。

为什么要有这个：只报总数无法判断变化来自新增用例、参数化展开，还是产品代码同时改动。
用法：
    python tools\real\diff_tests_collected.py <旧快照.json> [新快照.json]
不给新快照则现采集（pytest --co，**不带 -q**：addopts 已有 -q，再加就是 -qq 会吞掉清单）。
"""
import json
import subprocess
import sys


def collect() -> dict:
    out = subprocess.run(
        [sys.executable, "-m", "pytest", "tests", "--co", "--no-header", "-p", "no:cacheprovider"],
        capture_output=True, text=True, encoding="utf-8", errors="replace",
    )
    items = [ln.strip() for ln in out.stdout.splitlines()
             if "::" in ln and not ln.startswith("=")]
    return {"items": items, "total": len(items)}


def main(argv):
    if len(argv) < 2:
        print("用法: python tools\\real\\diff_tests_collected.py <旧快照.json> [新快照.json]")
        return 2
    old = json.load(open(argv[1], encoding="utf-8"))
    new = json.load(open(argv[2], encoding="utf-8")) if len(argv) > 2 else collect()
    o, n = set(old["items"]), set(new["items"])
    print("旧 %s total=%d ｜ 新 total=%d ｜ 差 %+d"
          % (old.get("run_at", "?"), old["total"], new["total"], new["total"] - old["total"]))
    for label, s in (("新增", sorted(n - o)), ("消失", sorted(o - n))):
        print("%s %d 条" % (label, len(s)))
        for x in s:
            print("   %s" % x)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
