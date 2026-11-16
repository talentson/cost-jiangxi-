# -*- coding: utf-8 -*-
"""【已退役 · 只在没有 pytest 时最后备用】无 pytest 环境下的最小测试运行器。

⚠️ 2026-11-16 实测更正：本机**有** pytest，只是不在项目内——
   D:\\工作\\audit\\.venv\\Scripts\\python.exe（pytest 8.4.2）
   D:\\工作\\engineering-cost\\.venv\\Scripts\\python.exe（pytest 9.2.0）
   正式命令：`<venv>\\Scripts\\python.exe -m pytest tests -q`
   本替身的实测危害：把 `test_cli_gbq_xls_import`（需 tmp_path）判成 SKIP，
   而真 pytest 里它是跑过的——**把可跑的测试判成「判不了」，比没有测试更危险**，
   因为两者看起来都是绿的。所以默认不用它，用了也必须把 skip 单独报出、不得记 PASS。

背景：曾误判「本机无 pytest、tests 全跑不了」才写此替身。保留仅为无 python 环境时应急。
背景（2026-11-16 实测）：本机 `python -m pytest` 报 No module named pytest，
也找不到任何 pytest.exe / venv，`tests\\` 下 5 个测试文件（含队友按 AGENTS.md
写的「先红后绿」件）**全部无法执行**。这是环境缺陷，但「跑不了」不等于「不能验」。

本脚本给 pytest 提供最小替身，再按 pytest 的收集规则跑：
    skip() / fail() / raises() / mark.parametrize / approx

用法：
    python tools\\qa\\qa_run_pytest_shim.py tests\\test_gbq_xls.py
    python tools\\qa\\qa_run_pytest_shim.py tests
退出码：0 = 全过或仅 skip；1 = 有 fail；2 = 用法/导入错误。

终态三档（与组内「带 skip 的检查不许是 PASS」同一规矩）：
    PASS             0 fail, 0 skip
    PASS_WITH_SKIP   0 fail, >0 skip  → 必须列出跳过项与原因
    FAIL             有 fail，skip 一并列出

覆盖边界（写清，免得被当全功能 pytest）：
    支持 parametrize（单层）、skip、fail、raises、approx；
    不支持 fixture / conftest 的 fixture / marker / xfail / 参数化嵌套。
    本组现有测试只用到「import pytest + 断言 + parametrize + skip」，够用。
"""
import argparse
import importlib.util
import math
import os
import sys
import traceback
import types

WS = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


class _Skip(Exception):
    pass


class _Failed(Exception):
    pass


class _Approx:
    def __init__(self, expected, rel=1e-6, abs_=1e-12):
        self.expected = expected
        self.rel = rel
        self.abs = abs_

    def __eq__(self, other):
        try:
            return math.isclose(float(other), float(self.expected),
                                rel_tol=self.rel, abs_tol=self.abs)
        except (TypeError, ValueError):
            return NotImplemented

    def __repr__(self):
        return "approx(%r)" % (self.expected,)


class _Raises:
    def __init__(self, exc, match=None):
        self.exc = exc
        self.match = match
        self.value = None

    def __enter__(self):
        return self

    def __exit__(self, et, ev, tb):
        if et is None:
            raise AssertionError("DID NOT RAISE %r" % (self.exc,))
        if not issubclass(et, self.exc):
            return False
        self.value = ev
        if self.match is not None:
            import re
            if not re.search(self.match, str(ev)):
                raise AssertionError("异常消息不匹配 %r：%r" % (self.match, str(ev)))
        return True


def _make_fake_pytest():
    m = types.ModuleType("pytest")
    m.skip = lambda reason="": (_ for _ in ()).throw(_Skip(reason))
    m.fail = lambda reason="": (_ for _ in ()).throw(_Failed(reason))
    m.raises = _Raises
    m.approx = _Approx

    def parametrize(argnames, argvalues):
        names = [n.strip() for n in argnames.split(",")]

        def deco(fn):
            fn._shim_params = (names, list(argvalues))
            return fn
        return deco

    m.mark = types.SimpleNamespace(parametrize=parametrize,
                                   skip=lambda *a, **k: (lambda f: f))
    return m


def _load_module(path):
    name = "shim_" + os.path.splitext(os.path.basename(path))[0]
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


def _iter_cases(fn):
    """展开 parametrize；无参数化则单例。返回 (label, args, kw, 已提供参数名集合)。"""
    if hasattr(fn, "_shim_params"):
        names, values = fn._shim_params
        for v in values:
            args = tuple(v) if isinstance(v, (tuple, list)) else (v,)
            provided = set(names[:len(args)])
            label = ",".join(str(a) for a in args)
            yield label, args, {}, provided
    else:
        yield "", (), {}, set()


def _collect(paths):
    files = []
    for p in paths:
        ap = p if os.path.isabs(p) else os.path.join(WS, p)
        if os.path.isfile(ap):
            files.append(ap)
        elif os.path.isdir(ap):
            for f in sorted(os.listdir(ap)):
                if f.startswith("test_") and f.endswith(".py"):
                    files.append(os.path.join(ap, f))
        else:
            raise SystemExit("路径不存在：%s" % ap)
    return files


def _missing_fixtures(fn, provided):
    """返回函数需要的、本替身给不出的参数名（pytest fixture）。给不出就该 SKIP，不该判 FAIL。"""
    import inspect
    try:
        sig = inspect.signature(fn)
    except (TypeError, ValueError):
        return []
    need = []
    for name, p in sig.parameters.items():
        if name in provided:
            continue
        if p.default is not inspect.Parameter.empty:
            continue
        if p.kind in (p.VAR_POSITIONAL, p.VAR_KEYWORD):
            continue
        need.append(name)
    return need


def main(argv=None):
    ap = argparse.ArgumentParser(description="无 pytest 环境下的最小运行器")
    ap.add_argument("paths", nargs="+", help="测试文件或目录")
    ap.add_argument("--quiet", action="store_true")
    a = ap.parse_args(argv)

    if "pytest" not in sys.modules:
        sys.modules["pytest"] = _make_fake_pytest()
    if WS not in sys.path:
        sys.path.insert(0, WS)

    files = _collect(a.paths)
    n_pass = n_fail = n_skip = 0
    fails, skips = [], []
    for fp in files:
        rel = os.path.relpath(fp, WS)
        try:
            mod = _load_module(fp)
        except Exception:
            n_fail += 1
            fails.append((rel, "<import>", traceback.format_exc(limit=3)))
            continue
        for attr in sorted(dir(mod)):
            if not attr.startswith("test_"):
                continue
            fn = getattr(mod, attr)
            if not callable(fn):
                continue
            for label, args, kw, provided in _iter_cases(fn):
                tid = "%s::%s%s" % (rel, attr, ("[%s]" % label) if label else "")
                miss = _missing_fixtures(fn, provided | set(kw))
                if miss:
                    n_skip += 1
                    skips.append((tid, "需要 pytest fixture：%s（本替身不提供）" % ", ".join(miss)))
                    print("  SKIP  %s  —— 需要 fixture：%s" % (tid, ", ".join(miss)))
                    continue
                try:
                    fn(*args, **kw)
                    n_pass += 1
                    if not a.quiet:
                        print("  PASS  %s" % tid)
                except _Skip as e:
                    n_skip += 1
                    skips.append((tid, str(e)))
                    print("  SKIP  %s  —— %s" % (tid, e))
                except Exception as e:
                    n_fail += 1
                    fails.append((tid, repr(e), traceback.format_exc(limit=6)))
                    print("  FAIL  %s  —— %s" % (tid, e))

    print("")
    print("文件 %d ｜ pass=%d fail=%d skip=%d" % (len(files), n_pass, n_fail, n_skip))
    if skips:
        print("跳过项：")
        for tid, why in skips:
            print("  - %s  —— %s" % (tid, why))
    if fails:
        print("失败明细：")
        for tid, msg, tb in fails:
            print("  !! %s\n%s" % (tid, tb))
        print("SHIM_RESULT=FAIL pass=%d fail=%d skip=%d" % (n_pass, n_fail, n_skip))
        return 1
    state = "PASS_WITH_SKIP" if n_skip else "PASS"
    print("SHIM_RESULT=%s pass=%d fail=%d skip=%d" % (state, n_pass, n_fail, n_skip))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
