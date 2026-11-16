# -*- coding: utf-8 -*-
"""退出码契约守卫（Chief 2026-11-16 裁决；对象按 18:31 派工修正）。

契约一处定义、全链一致：
    0 = 成功
    1 = 业务拒出（缺源 / 总造价不可出 / 计税未确认 / 源漂移 / 门禁不过）
    2 = 用法或输入错误（缺 project.db / 清单数为 0 / 缺清单价 / argparse / 桩未实现）

**三条用例的对象必须区分清楚**（18:31 派工：换对象，不改判据）：

| 场景 | 对象 | 期望 |
|---|---|---|
| 成功 | `init` 正常 | 0 |
| 业务拒出（缺源） | `init` + `import-boq-xlsx`（**有清单**）+ 无 `project_summary` | **1** |
| 输入不满足（缺清单） | `init` 后**空工程** → `fee` 走 `FEE_RESULT=SKIP` | **2** |
| 用法错 | `--dir` 指向不存在目录 | **2** |

第一版把「init 后空工程」当成“缺源”用例，实际它走的是缺清单分支（=2）——那是**用例对象造错**，
不是契约没落地。判据留着，对象换掉。
"""
import os
import subprocess
import sys
import tempfile

import pytest

WS = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PY = sys.executable
CLI = os.path.join(WS, "tools", "cli.py")
XLS19 = os.path.join(WS, "out", "gbq4_export", "19#楼室外钢梯", "19#楼室外钢梯", "19#楼室外钢梯.xls")


def _run(*args):
    return subprocess.run([PY, CLI] + list(args), cwd=WS, capture_output=True,
                          text=True, encoding="utf-8", errors="ignore")


def _proj_with_boq(tmp):
    """有清单、无 project_summary —— 「缺源」的正确对象。"""
    if not os.path.isfile(XLS19):
        pytest.skip("真实件缺失，无法造「有清单无汇总」对象：%s" % XLS19)
    d = os.path.join(tmp, "proj")
    assert _run("init", "--dir", d).returncode == 0
    r = _run("import-boq-xlsx", "--dir", d, "--fmt", "gbq-xls", "--file", XLS19)
    assert r.returncode == 0, r.stdout + r.stderr
    return d


# ── 0 ────────────────────────────────────────────────────
def test_success_is_zero():
    with tempfile.TemporaryDirectory() as tmp:
        r = _run("init", "--dir", os.path.join(tmp, "proj"))
        assert r.returncode == 0, r.stdout + r.stderr


# ── 1：有清单、无汇总 → 缺源拒出 ─────────────────────────
def test_business_refusal_is_one():
    with tempfile.TemporaryDirectory() as tmp:
        d = _proj_with_boq(tmp)
        r = _run("fee", "--dir", d)
        assert r.returncode == 1, (
            "缺源拒出的退出码应为 1（业务拒出），实得 %d\n%s%s"
            % (r.returncode, r.stdout[-400:], r.stderr[-300:]))
        assert "TOTAL_UNVERIFIED" in (r.stdout + r.stderr), "缺源拒出必须自报 TOTAL_UNVERIFIED"


# ── 2：空工程（缺清单）→ 输入不满足，独立成条 ────────────
def test_empty_project_is_two():
    """init 后空工程：fee 走 FEE_RESULT=SKIP（缺清单），属输入不满足 → 2。

    这条以前是被顺带验到的，现在单独立住——它和「缺源」是两种不同的“没有数”，
    混成一条会让人以为契约只区分了“有数/没数”。
    """
    with tempfile.TemporaryDirectory() as tmp:
        d = os.path.join(tmp, "proj")
        assert _run("init", "--dir", d).returncode == 0
        r = _run("fee", "--dir", d)
        out = r.stdout + r.stderr
        assert r.returncode == 2, (
            "空工程（缺清单）应为 2，实得 %d\n%s" % (r.returncode, out[-400:]))
        assert "SKIP" in out or "未组价" in out or "清单" in out, out[-300:]


# ── 2：用法错 ────────────────────────────────────────────
def test_usage_error_is_two():
    with tempfile.TemporaryDirectory() as tmp:
        r = _run("fee", "--dir", os.path.join(tmp, "不存在"))
        assert r.returncode == 2, (
            "用法/输入错误的退出码应为 2，实得 %d\n%s%s"
            % (r.returncode, r.stdout[-400:], r.stderr[-300:]))


# ── 两种失败必须分得开 ───────────────────────────────────
def test_the_two_codes_are_distinguishable():
    """同一条命令的两种失败给出不同码，否则调用方分不出「没数据」与「参数错」。"""
    with tempfile.TemporaryDirectory() as tmp:
        d = _proj_with_boq(tmp)
        rc_refused = _run("fee", "--dir", d).returncode
        rc_usage = _run("fee", "--dir", os.path.join(tmp, "nope")).returncode
    assert (rc_refused, rc_usage) == (1, 2), (rc_refused, rc_usage)
