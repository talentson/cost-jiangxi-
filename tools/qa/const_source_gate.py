# -*- coding: utf-8 -*-
"""演示常量静态判据：`MEASURE_2013` / `OTHER_ITEMS` 不得出现在活代码里。

由来（2026-11-16）：一天里查出**七处**「同一个数有两个来源」，根因都是生成器里留着演示常量：

```
① calc_boq_poc.py::summarize 无 O/B 入参          （已断）
② compute_fee 的 O/B                               （已断）
③ gen_settle_reports.py 的 B/B1/O                  （已断）
④ p5_gen_v35.py:229 的 B1                          ← 仍生效
⑤ p5_gen_from_engine.py 246/247/249/250/252/253    ← 仍生效（6 处，最隐蔽）
⑥ gen_reports.py 115/134/135/138                   ← 仍生效（第三条报表路径，断源没覆盖）
⑦ demo_run.py 把 140092.10 写成断言                 （已断）
```

靠人找已经找到第四轮，说明**只有静态判据能拦住下一处**。

允许出现的位置：
  - `calc_boq_poc.py` —— 常量的定义与说明（它的 `__main__` 里留作 PoC 示例）
  - 文件名含 `_bak_` / `fix_` / `_pre_` / `_selftest` —— 备份与修复脚本，不是活代码
  - `tests/` —— 反例夹具必须能写出这些名字才测得到
  - 本文件自身（判据载体）

其它任何位置出现 → FAIL，并逐条给出 文件:行:代码。

用法：
    python tools\\qa\\const_source_gate.py            # 全树扫
    python tools\\qa\\const_source_gate.py --json out\\qa\\常量引用扫描.json
退出码：0 = 无活代码引用；1 = 有；2 = 用法错误。
"""
import argparse
import json
import os
import re
import sys

WS = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

PATTERNS = ("MEASURE_2013", "OTHER_ITEMS")
ALLOW_FILES = ("calc_boq_poc.py",)
ALLOW_NAME = ("_bak_", "fix_", "_pre_", "_selftest", "const_source_gate.py",
              # 另一套常量扫描脚本：它必须把常量名当字符串写出来才扫得动，属判据载体
              "scan_consts", "_scan_")
ALLOW_DIRS = ("tests/", "tests\\", "__pycache__")
SCAN_DIRS = ("tools", "tests")
SKIP_DIRS = ("__pycache__", ".git", "node_modules", "_tmp", "pylibs")


def _code_only(line):
    """只保留引号外、`#` 之前的代码文本。

    - 注释里的提及属「说明」，不算活代码；
    - 字符串/docstring 里的提及同样不算（`x = "MEASURE_2013"` 只是文字）；
    - `C.MEASURE_2013["单价措施人工"]` 里的常量名在引号外，照常命中。
    不做完整词法分析：这些常量名里没有引号，逐行状态机足够，且不会漏判活代码。
    """
    out, quote = [], None
    for ch in line:
        if quote:
            if ch == quote:
                quote = None
            out.append(" ")
            continue
        if ch in "'\"":
            quote = ch
            out.append(" ")
            continue
        if ch == "#":
            break
        out.append(ch)
    return "".join(out)


def _iter_py(roots):
    for root in roots:
        if not os.path.isdir(root):
            continue
        for base, dirs, files in os.walk(root):
            dirs[:] = [d for d in dirs if d not in SKIP_DIRS]
            for f in files:
                if f.endswith(".py"):
                    yield os.path.join(base, f)


def _rel(p):
    try:
        return os.path.relpath(p, WS).replace("\\", "/")
    except ValueError:
        return os.path.abspath(p).replace("\\", "/")


def scan(roots=None):
    roots = roots or [os.path.join(WS, d) for d in SCAN_DIRS]
    hits, allowed = [], []
    n = 0
    for fp in _iter_py(roots):
        n += 1
        rel = _rel(fp)
        base = os.path.basename(fp).lower()
        rel_slash = "/" + rel.replace("\\", "/") + "/"
        is_allowed_file = (base in ALLOW_FILES
                           or any(k in base for k in ALLOW_NAME)
                           # 跨盘时 rel 是绝对路径，用包含判断而不是前缀判断
                           or any(("/" + d.strip("/") + "/") in rel_slash for d in ALLOW_DIRS))
        try:
            with open(fp, encoding="utf-8-sig", errors="replace") as fh:
                lines = fh.readlines()
        except OSError:
            continue
        for i, line in enumerate(lines, 1):
            code = _code_only(line)
            if not code.strip():
                continue                       # 纯注释 / 纯字符串行，属「说明」
            for pat in PATTERNS:
                if re.search(r"\b%s\b" % pat, code):
                    rec = {"file": rel, "line": i, "pat": pat, "code": line.strip()[:120]}
                    (allowed if is_allowed_file else hits).append(rec)
                    break
    return hits, allowed, n


MAKE_RELEASE = "tools/make_release.py"


def meta_check(path=None):
    """元判据：别人不得自建第二份「常量扫描」口径（Chief 2026-11-16 派工）。

    现场：`make_release.py:1333` 用 `if ("MEASURE_2013" in _line or "OTHER_ITEMS" in _line)`
    做整行子串匹配——注释和 docstring 全算。于是 `cli.py:528` 那句说明性注释
    （「禁止回落 calc_boq_poc.OTHER_ITEMS / MEASURE_2013 的演示常量」）把打包门禁永久判红。
    **那是判据误报，不是代码没改。** 正确做法是把说明写成「暗号」以外的绕法，或者不写说明——
    两者都错；正解是让扫描只看引号外代码（本判据的口径），并且只有一份。

    三态：
      PASS  —— 已 import 本判据（口径同一份）；或它根本不做这项扫描
      FAIL  —— 未 import 且自建子串扫描（口径漂移，会把注释判红）
      UNVER —— make_release 不存在 / 读不到
    """
    p = path or os.path.join(WS, MAKE_RELEASE)
    if not os.path.isfile(p):
        return {"status": "UNVER", "detail": "找不到 %s，无法判元判据" % MAKE_RELEASE,
                "cmd": "meta_check()", "obs": {}}
    try:
        with open(p, encoding="utf-8-sig", errors="replace") as fh:
            src = fh.read()
    except OSError as e:
        return {"status": "UNVER", "detail": "读不到 %s：%s" % (MAKE_RELEASE, e),
                "cmd": "meta_check()", "obs": {}}

    # 「复用」有三种写法，都要认：
    #   ① `import const_source_gate` / `from … import … const_source_gate`
    #   ② `spec_from_file_location(..., <path 含 const_source_gate>)` 按路径动态加载
    # 只认 ① 会漏掉 ② —— 漏掉时结论碰巧是 PASS（「未做扫描，无风险」），但理由是错的，
    # 下次真自建扫描时也会报 PASS。理由不成立而结论对，是最难发现的那种假绿。
    imported = bool(re.search(
        r"^\s*(?:from\s+[\w.]+\s+import\s+[^\n]*const_source_gate"
        r"|import\s+[^\n]*const_source_gate)", src, re.M))
    if not imported and "const_source_gate" in src and "spec_from_file_location" in src:
        imported = True
        load_mode = "按路径动态加载（spec_from_file_location）"
    else:
        load_mode = "import 语句" if imported else ""
    # 自建扫描指纹：常量名当字符串 + `in <变量>`
    selfmade = re.findall(r'["\'](MEASURE_2013|OTHER_ITEMS)["\']\s+in\s+\w+', src)
    # 同为判据载体时，允许「把常量名当字符串写」——但必须同时 import 本判据
    if imported:
        return {"status": "PASS",
                "detail": "make_release 已复用 const_source_gate（%s）——口径同一份%s"
                          % (load_mode,
                             "，另有 %d 处字符串比对" % len(selfmade) if selfmade else ""),
                "cmd": "meta_check()",
                "obs": {"imported": True, "load_mode": load_mode, "selfmade": selfmade[:6]}}
    if selfmade:
        return {"status": "FAIL",
                "detail": "make_release 自建子串扫描 %d 处（%s），未 import const_source_gate——"
                          "两份口径不一致，注释会被判红"
                          % (len(selfmade), ", ".join(sorted(set(selfmade)))),
                "cmd": "meta_check()", "obs": {"imported": False, "selfmade": selfmade[:6]}}
    return {"status": "PASS", "detail": "make_release 未做常量扫描，无漂移风险",
            "cmd": "meta_check()", "obs": {"imported": False, "selfmade": []}}


def main(argv=None):
    ap = argparse.ArgumentParser(description="演示常量静态判据")
    ap.add_argument("--json", default=None)
    ap.add_argument("--quiet", action="store_true")
    a = ap.parse_args(argv)

    hits, allowed, n = scan()
    print("== 演示常量静态判据（MEASURE_2013 / OTHER_ITEMS）==")
    print("  扫描 %d 个 .py ｜ 活代码引用 %d 处 ｜ 允许位置 %d 处" % (n, len(hits), len(allowed)))
    if hits:
        cur = None
        for h in hits:
            if h["file"] != cur:
                cur = h["file"]
                print("  %s" % cur)
            print("    %-5d %-13s %s" % (h["line"], h["pat"], h["code"]))
    if a.json:
        outp = a.json if os.path.isabs(a.json) else os.path.join(WS, a.json)
        os.makedirs(os.path.dirname(outp), exist_ok=True)
        with open(outp, "w", encoding="utf-8") as fh:
            json.dump({"活代码引用": hits, "允许位置": allowed, "扫描文件数": n},
                      fh, ensure_ascii=False, indent=1)
        print("  落盘：%s" % outp)
    print("CONST_SOURCE_RESULT=%s 活代码引用=%d" % ("FAIL" if hits else "PASS", len(hits)))
    return 1 if hits else 0


if __name__ == "__main__":
    raise SystemExit(main())
