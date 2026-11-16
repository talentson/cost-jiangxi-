# -*- coding: utf-8 -*-
"""编造回归矩阵：今天七个编造点，每点一条「拿当时现场当输入、断言必须红」的用例。

派工依据（Chief 2026-11-16 W2）：这张矩阵是 W2 的质量底座——以后谁再引入常量，
红在矩阵里，不是红在用户手上。

七个点（按发现顺序）：
  ① calc_boq_poc.summarize 不接受 O/B 入参 → 48,000 由模块常量注入
  ② compute_fee 的 O/B 走常量
  ③ gen_settle_reports.py 的 B / B1 / O（结算/审核文书 140,092.10 的来源）
  ④ p5_gen_v35.py:229 的 B1
  ⑤ p5_gen_from_engine.py 六处 B1
  ⑥ gen_reports.py:115/134/135/138 的 B1/B/O（第三条报表路径，断源没覆盖）
  ⑦ demo_run.py:100 把 140092.10 写成断言

判据分散在：`const_source_gate`（活代码常量）、`check_deprecated_values`（编造值字面量）、
`total_gate`（无源却出数）、`inspect`（签名必须显式要 O/B）。

矩阵的读法：每条用例都带「当时的现场」，且**断言方向是必须红**——
如果有人把判据改松到不红，这几条会失败。
"""
import importlib.util
import inspect
import os
import sys

import pytest

WS = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
for sub in (("tools", "qa"), ("tools", "real"), ("tools", "engine")):
    p = os.path.join(WS, *sub)
    if p not in sys.path:
        sys.path.insert(0, p)

import const_source_gate as CSG      # noqa: E402
import total_gate as TG              # noqa: E402


def _mod(name, relpath):
    spec = importlib.util.spec_from_file_location(name, os.path.join(WS, relpath))
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


DEP = _mod("_dep_scan2", os.path.join("tools", "real", "check_deprecated_values.py"))

# ── 当时的现场（逐字取自修复前的代码）──────────────────────
SCENES = {
    "③ gen_settle_reports": (
        "gen_settle_reports.py",
        'B  = money(engine.MEASURE_2013["单价措施费"])\n'
        'O  = money(sum(v for _, v in engine.OTHER_ITEMS))\n'
        'B1 = money(engine.MEASURE_2013["单价措施人工"])\n'),
    "④ p5_gen_v35": (
        "p5_gen_v35.py",
        'b1 = C.money(C.MEASURE_2013["单价措施人工"])\n'),
    "⑤ p5_gen_from_engine": (
        "p5_gen_from_engine.py",
        'D(A1) + D(C.MEASURE_2013["单价措施人工"]), r["安全文明环保"],\n'
        'C.money((A1 + C.money(C.MEASURE_2013["单价措施人工"])) * D(r["临时设施"]) / 100))\n'
        'C.money(C.MEASURE_2013["单价措施人工"]),\n'),
    "⑥ gen_reports": (
        "gen_reports.py",
        'B1 = money(engine.MEASURE_2013["单价措施人工"])\n'
        'total = money(A + D(engine.MEASURE_2013["单价措施费"]) + measures_total +\n'
        '    money(sum((D(v) for _, v in engine.OTHER_ITEMS), D(0))) + D(0))\n'
        '"B": money(engine.MEASURE_2013["单价措施费"]),\n'),
}


# ── ③④⑤⑥ 活代码常量：四条用例，按真实文件名复现现场 ──────────
@pytest.mark.parametrize("label", list(SCENES))
def test_live_constant_scene_must_be_red(tmp_path, label):
    name, code = SCENES[label]
    p = tmp_path / name
    p.write_text(code, encoding="utf-8")
    hits, allowed, _n = CSG.scan(roots=[str(tmp_path)])
    assert hits, "%s 的现场未被判红——判据被改松了" % label
    assert allowed == [], "活代码不应落进允许位"
    pats = {h["pat"] for h in hits}
    assert pats & {"MEASURE_2013", "OTHER_ITEMS"}


def test_same_scene_under_backup_name_is_allowed(tmp_path):
    """反向：同样的代码放在 `_bak_` 备份件里必须放行（否则修完历史件也被判红）。"""
    name, code = SCENES["⑥ gen_reports"]
    p = tmp_path / ("_bak_" + name)
    p.write_text(code, encoding="utf-8")
    hits, allowed, _n = CSG.scan(roots=[str(tmp_path)])
    assert not hits, hits
    assert allowed


# ── ① summarize 必须拒绝「没给 O/B」的调用（否则常量会被重新注入）────
def test_summarize_requires_explicit_O_and_B():
    """判据不绑签名形状，绑**行为**：O/B 缺省时调用必须抛错。

    实现可以选择「参数必填」或「默认 None + 运行时守卫」；两者都拦得住 48k 那条路。
    这里断言后者（本项目就是后者：`if O is None or B is None: raise ValueError`），
    同时给出失败信息必须点明 O/B，否则下一个人看不出为什么红。
    """
    P = _mod("_poc", os.path.join("tools", "engine", "calc_boq_poc.py"))
    sig = inspect.signature(P.summarize)
    assert "O" in sig.parameters and "B" in sig.parameters, \
        "summarize 没有 O/B 入参（常量会从内部补上）: %s" % sig
    with pytest.raises((TypeError, ValueError)) as ei:
        P.summarize("2013", 1, 2, 3, 4)
    assert "O/B" in str(ei.value) or "O" in str(ei.value)


def test_old_five_arg_call_must_raise():
    """当时的旧调用 `summarize(regime, A, A1, A1_adj, A2)` 现在必须抛错。

    这是「42,000 编造」的入口：旧签名不传 O/B，函数内部就拿演示常量补。
    不绑异常类型：实现用 TypeError（必填参数）或 ValueError（运行时守卫）都算拦住。
    """
    P = _mod("_poc2", os.path.join("tools", "engine", "calc_boq_poc.py"))
    with pytest.raises((TypeError, ValueError)):
        P.summarize("2013", 1, 2, 3, 4)


# ── ② compute_fee 的 O/B 不得有模块级默认来源 ───────────────
def test_compute_fee_does_not_read_demo_constants():
    """compute_fee 所在模块不得在活代码里引用 MEASURE_2013 / OTHER_ITEMS。"""
    hits, allowed, _n = CSG.scan()
    bad = [h for h in hits if "calc_boq_poc" in h["file"] and h["line"] > 0]
    assert not bad, "定义处被误判为活代码：%s" % bad[:3]
    # 定义文件本身必须在允许位（说明判据看得见它）
    assert any("calc_boq_poc" in a["file"] for a in allowed)


# ── ⑦ demo_run 里写死编造值当断言：必须被判残留 ──────────────
def test_demo_run_fabricated_assertion_is_flagged(tmp_path):
    """当时的现场：`("2013 总造价", tot13 == "140092.10")`。"""
    p = tmp_path / "demo_run.py"
    p.write_text('CHECK = ("2013 总造价", tot13 == "140092.10")\n', encoding="utf-8")
    cur, missing, _ = DEP.load_current()
    assert not missing, missing
    hits, _arch, _dated, _d = DEP.scan([str(tmp_path)], cur, ws=str(tmp_path))
    assert hits, "编造值写进断言未被判红"
    assert "编造 total" in hits[0]["说明"]


def test_fabricated_total_in_payload_is_hit(tmp_path):
    """编造值出现在产物 JSON 里同样判红（当时散到 24 个产物）。"""
    p = tmp_path / "caliber_data.json"
    p.write_text('{"payload": {"settle": {"v1": {"M": "140092.1"}}}}\n', encoding="utf-8")
    cur, _m, _ = DEP.load_current()
    hits, _a, _d, _x = DEP.scan([str(tmp_path)], cur, ws=str(tmp_path))
    assert hits, "产物里的编造值未被判红"


# ── 无源却出数：total_gate 必须红（编造点的共同后果）──────────
def test_unsourced_nonzero_total_fails():
    """七个点的共同后果：无源却有数字。用 C2/C3 判红。"""
    payload = {
        "rows": [
            {"费用代号": "一", "名称": "分部分项工程费", "金额": "1000.00", "source": "computed"},
            {"费用代号": "二", "名称": "措施项目费", "金额": "2000", "source": "constant"},
            {"费用代号": "三", "名称": "其他项目费", "金额": "40000", "source": "constant"},
            {"费用代号": "七", "名称": "工程总造价", "金额": "43000.00", "source": "computed"},
        ],
        "O": "40000", "M": "2000", "total": "43000.00", "缺证清单": [],
    }
    r = TG.check(payload)
    assert r["verdict"] == "FAIL"
    codes = {f["code"] for f in r["findings"]}
    assert codes & {"C2_FAKE_CONSTANT", "C3_UNSOURCED_NONZERO"}


# ── 现场总账：七点当前是否都已断 ─────────────────────────────
def test_all_seven_points_are_currently_closed():
    """七点现状：判据侧必须全部「看得见这些点」，而活代码侧必须是 0。

    这条同时防两种退化：
      - 判据被改松（下面 SCENES 场景应仍判红，由参数化用例保证）
      - 有人把常量重新引入活代码（hits 必须为 0）
    """
    hits, allowed, n = CSG.scan()
    assert n > 100
    assert hits == [], "活代码又出现演示常量（第八个点）：%s" % hits[:5]
    assert allowed, "允许位为空 = 判据可能漏扫"
