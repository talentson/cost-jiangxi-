# -*- coding: utf-8 -*-
"""严格参数解析（判据脚本共用）——不认识的参数必须报错退出，不许静默忽略。

为什么需要它（Chief 2026-11-19 立规）：
  判据脚本原来用 `if "--data" in argv: ...` 这种写法，**不认识的参数会被默默丢掉**，
  然后脚本照旧跑默认数据、给出一个完整的 `PASS`。
  比「判据咬错对象」更难发现：对象没咬错，是**我传的参数根本没生效**。

实例：有人跑 `chk_t09_reconcile.py _tmp\\造数据.json`（位置参数），
      脚本只认 `--data`，于是忽略该参数、照旧跑真实数据，输出 `T09_RECONCILE=PASS`。
      那条 PASS 与传入的那份数据毫无关系。

用法：
    from argv_strict import parse
    opt = parse(sys.argv[1:], {"--data": 1, "--json": 1, "--selftest": 0},
                usage="chk_xxx.py [--data PATH] [--json OUT] [--selftest]")

  参数值个数：0＝开关；1＝一个值；2＝两个值（如 --pair A B）。
  未知参数、缺值 → 打印用法到 stderr，SystemExit(2)。退出码 2＝用法错误，与组内约定一致。
"""
from __future__ import annotations

import sys

USAGE_EXIT = 2


def parse(argv, spec, usage="", prog=None):
    """返回 {参数: True / 值 / (值1, 值2)}；未知或缺值即 SystemExit(2)。"""
    out = {}
    i = 0
    n = len(argv)
    while i < n:
        a = argv[i]
        if a in ("-h", "--help"):
            print(usage or ("用法：%s %s" % (prog or "", " ".join(spec))))
            raise SystemExit(0)
        if a not in spec:
            _die("不认识的参数：%r" % a, usage, prog)
        arity = spec[a]
        if arity == 0:
            out[a] = True
            i += 1
            continue
        vals = argv[i + 1:i + 1 + arity]
        if len(vals) < arity:
            _die("参数 %s 需要 %d 个值，实际给了 %d 个" % (a, arity, len(vals)), usage, prog)
        out[a] = vals[0] if arity == 1 else tuple(vals)
        i += 1 + arity
    return out


def _die(msg, usage, prog):
    sys.stderr.write("%s\n" % msg)
    if usage:
        sys.stderr.write("用法：%s\n" % usage)
    raise SystemExit(USAGE_EXIT)
