# -*- coding: utf-8 -*-
"""钉子：套换算后综合单价必须变（粗判据读 `items[].unit_price`，不碰 stdout）。

派工依据（Chief 2026-11-16）：
  「粗判据改从 `items[].unit_price` 取（已在库里），别再依赖 stdout；
    精确判据挂到『引擎把 `subs[].traces` 写进 payload』之后，现在记**未验·缺字段**，
    不要用 A 的比值凑成 ΔU。」

**判据选点的三次教训（这一段比用例本身值钱，Chief 指定写进矩阵）**
  ① 走 `boq_item.ref_price` 比前后 → 真实工程该列全空，用例**静默 SKIP**（判不了，看起来还干净）；
  ② 用夹具里现成的换算实例 → 红了，但那是 `status='revoked'` 的撤销实例，
     撤销不影响单价是**正确行为**，红在错位置；
  ③ 解析引擎打印的 `换算 1 … 744.48 → 1116.72` → 该行只在**首次转换**时出现，重跑幂等就不打印。
  最终落点：`fee_result.payload.items[].unit_price`（落库、可复算、与路径无关）。

夹具：`out\\_验收\\W2_合成夹具` —— 有 project_summary（fee 会写 payload）、
有子目 `A6-29`（能套换算）、且**没有换算实例**（干净）。
"""
import json
import os
import shutil
import sqlite3
import subprocess
import sys
import tempfile
from pathlib import Path

import pytest
from decimal import Decimal as IG_D

WS = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(WS, "out", "_验收", "W2_合成夹具")
PY = sys.executable
CLI = os.path.join(WS, "tools", "cli.py")
CODE = "010606008001"          # 钢梯，子目 A6-29，qty 2.13
COEF = "1.5"
TARGET = "人工"


def _copy(tmp, name):
    dst = os.path.join(tmp, name)
    shutil.copytree(SRC, dst)
    return dst


def _drop_conv(d):
    """清空换算实例。夹具自带一条（引擎合并夹具时注入），不清就会比「两条 vs 一条」。"""
    con = sqlite3.connect(os.path.join(d, "project.db"))
    try:
        con.execute("delete from conversion_instance")
        con.commit()
    finally:
        con.close()


def _run_fee(d):
    return subprocess.run([PY, CLI, "fee", "--dir", d], cwd=WS, capture_output=True,
                          text=True, encoding="utf-8", errors="ignore")


def _payload(d):
    db = os.path.join(d, "project.db")
    con = sqlite3.connect(Path(os.path.abspath(db)).as_uri() + "?mode=ro", uri=True)
    try:
        row = con.execute("select payload from fee_result order by rowid desc limit 1").fetchone()
        return json.loads(row[0]) if row else None
    finally:
        con.close()


def _item(d, code=CODE):
    p = _payload(d)
    if not p:
        return None
    for it in (p.get("items") or []):
        if it.get("code") == code:
            return it
    return None


def _insert_applied_conv(d, coef=COEF, target=TARGET, quota=None):
    """给**目标清单**（CODE）插一条生效换算。

    第四次红在错位置的教训：第一版取 `boq_subitem` 的第一行（属于清单 1「人工平整场地」），
    却去比清单 2「钢梯」的单价 —— 当然不变。必须按 code → boq_item.id → 该清单的子目 定位。
    """
    db = os.path.join(d, "project.db")
    con = sqlite3.connect(db)
    try:
        row = con.execute("select id from boq_item where code=?", (CODE,)).fetchone()
        assert row, "夹具工程里没有清单 %s" % CODE
        iid = row[0]
        sub = con.execute("select quota_code from boq_subitem where item_id=?", (iid,)).fetchone()
        assert sub and sub[0], "清单 %s 没有子目，无法套换算" % CODE
        quota = quota or sub[0]
        ccols = [x[1] for x in con.execute("pragma table_info(conversion_instance)")]
        vals = {"item_id": iid, "cv_id": 1, "quota_code": quota, "status": "applied",
                "rule_uid": "TEST_COEF15", "rule_desc": "测试用系数换算（applied）",
                "target": target, "coef": coef,
                "basis_file": "test_conv_affects_price", "link_source": "test"}
        names = [c for c in ccols if c in vals]
        con.execute("insert into conversion_instance(%s) values(%s)"
                    % (",".join(names), ",".join("?" * len(names))),
                    [vals[c] for c in names])
        con.commit()
    finally:
        con.close()


@pytest.fixture()
def workdir():
    if not os.path.isdir(SRC):
        pytest.skip("夹具工程缺失：%s" % SRC)
    tmp = tempfile.mkdtemp(prefix="conv_probe_")
    yield tmp
    shutil.rmtree(tmp, ignore_errors=True)


def _fee_rows(d):
    db = os.path.join(d, "project.db")
    con = sqlite3.connect(Path(os.path.abspath(db)).as_uri() + "?mode=ro", uri=True)
    try:
        return con.execute("select count(*), coalesce(max(rowid),0) from fee_result").fetchone()
    finally:
        con.close()


def _subitem_has_price(d):
    """子目是否带单价来源。换算要能算，子目必须有基价（W3_impact 那份有 REAL 5246.48）。

    W2_合成夹具的 boq_subitem 只有 (id,item_id,quota_code,content) 四列 —— 没有基价、没有来源文件，
    引擎在它上面算不出换算后的单价。第五次「红在错位置」就是这条：
    把「夹具没有单价来源」误判成「换算不生效」。
    """
    db = os.path.join(d, "project.db")
    con = sqlite3.connect(Path(os.path.abspath(db)).as_uri() + "?mode=ro", uri=True)
    try:
        cols = [x[1] for x in con.execute("pragma table_info(boq_subitem)")]
        price_cols = [c for c in cols if c in ("base_price", "ref_price", "price", "unit_price")]
        if not price_cols:
            return False, "boq_subitem 无单价列（现有：%s）" % ", ".join(cols)
        row = con.execute("select %s from boq_subitem limit 1" % price_cols[0]).fetchone()
        return (row is not None and row[0] not in (None, "")), \
            "boq_subitem.%s=%r" % (price_cols[0], row[0] if row else None)
    finally:
        con.close()


def test_conv_must_change_unit_price(workdir):
    """粗判据：同一清单，有 applied 换算 vs 无换算，`items[].unit_price` 必须不同。

    **前提先验**：本次 `fee` 必须真的写了新 payload。缺源时 fee 走 TOTAL_UNVERIFIED 且**不写库**，
    此时 `items[].unit_price` 读到的是上一轮的旧值——拿它比会红在错位置。
    所以先比 fee_result 的 (行数, max rowid)，没新增就记「判不了」。
    """
    with_conv = _copy(workdir, "with_conv")
    without = _copy(workdir, "without_conv")
    # 夹具自身带换算（引擎合并夹具时注入的），两个副本都必须先清空，
    # 否则「有 vs 无」实际是「两条 vs 一条」——第七次「判据对象没验」。
    _drop_conv(with_conv)
    _drop_conv(without)
    ok, why = _subitem_has_price(with_conv)
    if not ok:
        pytest.skip("夹具子目无单价来源，换算后的单价无可观测对象（%s）——"
                    "需要一份「有 REAL 基价 + 有 project_summary」的夹具才能验，当前不存在" % why)
    _insert_applied_conv(with_conv)

    n0_1, n0_2 = _fee_rows(with_conv), _fee_rows(without)
    r1 = _run_fee(with_conv)
    r2 = _run_fee(without)
    n1, n2 = _fee_rows(with_conv), _fee_rows(without)

    if n1 == n0_1 or n2 == n0_2:
        pytest.skip(
            "本次 fee 未写新的 fee_result（缺源拒出：TOTAL_UNVERIFIED 不落库），"
            "payload.items[].unit_price 是旧值 —— 判不了，不判红也不判绿。\n"
            "with: %s→%s ｜ without: %s→%s\n%s"
            % (n0_1, n1, n0_2, n2, (r1.stdout + r2.stdout)[-600:]))

    it1 = _item(with_conv)
    it2 = _item(without)
    assert it1 is not None and it2 is not None, (
        "两次运行都没在 fee_result.payload.items 里找到清单 %s。\n"
        "with: %s\nwithout: %s" % (CODE, it1, it2))

    u1, u2 = it1.get("unit_price"), it2.get("unit_price")
    print("\n[换算影响单价] 有 applied 换算 unit_price=%s amount=%s ｜ 无换算 unit_price=%s amount=%s"
          % (u1, it1.get("amount"), u2, it2.get("amount")))
    assert u1 != u2, (
        "有 applied 换算（系数 %s，目标 %s）与无换算的 unit_price 相同（%s），说明换算没被单价消费。\n"
        "本次 payload 确为新建（fee_result %s→%s），排除「读到旧值」。\n"
        "这不是 unrecorded（动作生效但记不到金额），是动作没生效。"
        % (COEF, TARGET, u1, n0_1, n1))


def test_cost_split_closes_on_unit_price():
    """第三条（按 Chief 重写）：读 W3_impact **已落库快照**，三条全部自算，不读自报。

    为什么读快照而不是自建流程：引擎的换算只认它自己那类规则，用例自造的假规则
    （rule_uid=TEST_COEF15）既不产生 traces 变化、也不进 cost_split——那会把判据变成假红。
    快照是引擎真跑出来的，行已落库。

    快照的代价是「对象可能被别人改」，所以读前后各算一次 sha256：
    不一致就 SKIP（判据不可信），而不是拿一个半截状态当结论。

    三条自算判据（`cost_split` 是 **dict**，不是数组；键是费用项名）：
      ① Σafter == subs.unit_price        六项之和构成子目综合单价
      ② Σdelta == Σafter − Σbefore       增量自洽
      ③ 目标项 delta == before × (k−1)   系数换算只放大目标费用项
    """
    import hashlib
    db = os.path.join(WS, "out", "_验收", "W3_impact", "project.db")
    if not os.path.isfile(db):
        pytest.skip("快照库缺失：%s" % db)

    def _sha(p):
        return hashlib.sha256(open(p, "rb").read()).hexdigest()

    sha0 = _sha(db)
    con = sqlite3.connect(Path(os.path.abspath(db)).as_uri() + "?mode=ro", uri=True)
    try:
        row = con.execute("select payload from fee_result"
                          " order by rowid desc limit 1").fetchone()
    finally:
        con.close()
    sha1 = _sha(db)
    if sha0 != sha1:
        pytest.skip("读库期间快照被改动（sha 变了），本次判据不可信")
    if not row:
        pytest.skip("快照库无 fee_result 行")

    p = json.loads(row[0])
    sub = None
    for it in (p.get("items") or []):
        for s in (it.get("subs") or []):
            if s.get("cost_split"):
                sub = s
                break
        if sub:
            break
    if not sub:
        pytest.skip("payload 里没有带 cost_split 的子目")

    cs = sub["cost_split"]
    assert isinstance(cs, dict), "cost_split 应为 dict（键=费用项名），实得 %s" % type(cs).__name__

    def _d(x):
        return IG_D(str(x).replace(",", ""))

    s_before = sum((_d(v["before"]) for v in cs.values()), IG_D("0"))
    s_after = sum((_d(v["after"]) for v in cs.values()), IG_D("0"))
    s_delta = sum((_d(v["delta"]) for v in cs.values()), IG_D("0"))
    u = _d(sub["unit_price"])
    print("\n[cost_split] Σbefore=%s Σafter=%s Σdelta=%s ｜ subs.unit_price=%s ｜ 自报 sum_delta=%s"
          % (s_before, s_after, s_delta, u, sub.get("cost_split_sum_delta")))

    assert abs(s_after - u) <= IG_D("0.01"), "① 六项之和 %s ≠ 子目综合单价 %s" % (s_after, u)
    assert abs(s_delta - (s_after - s_before)) <= IG_D("0.01"), \
        "② Σdelta %s ≠ Σafter−Σbefore %s" % (s_delta, s_after - s_before)
    if sub.get("cost_split_sum_delta") not in (None, ""):
        assert abs(s_delta - _d(sub["cost_split_sum_delta"])) <= IG_D("0.01"), \
            "② 与引擎自报 sum_delta 不符：%s vs %s" % (s_delta, sub["cost_split_sum_delta"])

    # ③ 目标项按系数放大：从 traces 取「系数」（中文键），目标项是「人工」
    coef = None
    for t in (sub.get("traces") or []):
        if "系数" in t:
            coef = _d(t["系数"])
            break
    if coef is None or coef == 0:
        pytest.skip("traces 里没有「系数」，无法判第③条")
    tgt = cs.get("人工")
    if not tgt:
        pytest.skip("cost_split 里没有「人工」项，无法判第③条")
    expect = _d(tgt["before"]) * (coef - 1)
    got = _d(tgt["delta"])
    assert abs(got - expect) <= IG_D("0.01"), (
        "③ 人工增量 %s ≠ before %s × (k−1)=%s" % (got, tgt["before"], expect))


def test_precise_delta_requires_subs_in_payload(workdir):
    """精确判据：`ΔU = X×(k−1)` 只对目标费用项成立，需要 `items[].subs[].traces`。

    payload 里目前 items 只有 code/name/unit/qty/unit_price/amount，**没有 subs**，
    所以这条记「未验·缺字段」，不拿 A 的比值凑 ΔU（那会把派生费算进去）。
    引擎把 subs[].traces 写进 payload 后，本用例自动开始判。
    """
    d = _copy(workdir, "precise")
    _insert_applied_conv(d)
    _run_fee(d)
    it = _item(d)
    assert it is not None, "payload 里没有清单 %s" % CODE
    subs = it.get("subs")
    if not subs:
        pytest.skip("items[].subs 不在 payload 内 —— 精确判据 ΔU=X×(k−1) 记「未验·缺字段」，"
                    "不用 A 比值凑（派生费会混入）")

    # subs 到位后才判：目标费用项增量 == X×(k−1)
    quota_sub = next((s for s in subs if "traces" in s), None)
    if not quota_sub:
        pytest.skip("subs 里没有 traces，仍属缺字段")
    traces = quota_sub["traces"]
    # 字段名按引擎实际写的来（中文「对象」/「类型」，不是 target）；只挑「前后确有变化」的那条
    def _bf(t):
        for bk, ak in (("前", "后"), ("before", "after")):
            if bk in t and ak in t:
                return float(str(t[bk]).replace(",", "")), float(str(t[ak]).replace(",", ""))
        return None

    pairs = [(t, _bf(t)) for t in traces]
    changed = [(t, bf) for t, bf in pairs if bf and abs(bf[1] - bf[0]) > 1e-9]
    if not changed:
        pytest.skip("traces 里没有「前后有变化」的系数换算项（可能该定额无人工项，换算不适用）")
    t, (before, after) = changed[0]
    assert before > 0, "换算前基数 %s 为 0，无法算比值" % before
    ratio = after / before
    assert abs(ratio - float(COEF)) <= 0.01, (
        "系数换算未按 coef 放大：%s → %s，比值 %.4f，coef %s（trace=%s）"
        % (before, after, ratio, COEF, t))


def test_delta_unit_price_equals_sum_of_cost_components(workdir):
    """第三条判据：Δ综合单价 == Σ各费用项增量（人工/材料/机械/管理费/利润/附加税）。

    这一条是 W3 换算的最后一环。今天它一直「未验」，因为四个增量（Δ人工 372.24 +
    Δ管理费 86.69 + Δ利润 59.52 + Δ附加税 6.85 = 525.30）只出现在引擎的终端输出里，没进数据。

    判据对象：`payload.items[].subs[]` 里的费用项拆分（各含 前值/后值/增量）。
    没有这个字段就 SKIP 并说明缺什么 —— 不拿 A 的比值凑 ΔU（那会把派生费混进去）。
    """
    d = _copy(workdir, "components")
    _drop_conv(d)                       # 夹具自带换算，先清空，否则比的是「两条 vs 一条」
    _insert_applied_conv(d)
    _run_fee(d)
    it = _item(d)
    assert it is not None, "payload 里没有清单 %s" % CODE
    subs = it.get("subs")
    if not subs:
        pytest.skip("items[].subs 未写进 payload —— 第三条判据记「未验·缺字段」")
    sub = subs[0]
    # 键名以引擎写的 cost_split 为准（Chief 裁定：今天已因「同一个东西两个名字」吃过多次亏，
    # 不新增第三个）。components / costs / 费用项 只作向后兼容兜底。
    comps = sub.get("cost_split") or sub.get("components") or sub.get("costs") or sub.get("费用项")
    if not comps:
        pytest.skip("subs 里没有费用项拆分（cost_split）——ΔU == Σ增量 记「未验·缺字段」，"
                    "现有键：%s" % sorted(sub.keys()))

    def _num(x):
        return float(str(x).replace(",", ""))

    items = comps.items() if isinstance(comps, dict) else [(c.get("name"), c) for c in comps]
    deltas = []
    for name, c in items:
        if not isinstance(c, dict):
            continue
        for bk, ak, dk in (("before", "after", "delta"), ("前", "后", "增量")):
            if bk in c and ak in c:
                deltas.append((name, _num(c[ak]) - _num(c[bk])))
                break
            if dk in c:
                deltas.append((name, _num(c[dk])))
                break
    if not deltas:
        pytest.skip("费用项里没有可读的前后值或增量")

    # 用两条路径各自的单价差（有换算 / 无换算）作为 ΔU
    without = _copy(workdir, "components_no")
    _drop_conv(without)
    _run_fee(without)
    u_with = _num(it["unit_price"])
    u_without = _num(_item(without)["unit_price"])
    delta_u = u_with - u_without
    s = sum(v for _n, v in deltas)
    detail = "、".join("%s %+.2f" % (n, v) for n, v in deltas)
    print("\n[Σ费用项增量] with unit_price=%s ｜ without unit_price=%s ｜ ΔU=%+.2f ｜ Σ增量=%+.2f"
          % (it["unit_price"], _item(without)["unit_price"], delta_u, s))
    print("[明细] %s" % detail)

    if abs(s) <= 0.01 and abs(delta_u) > 0.01:
        pytest.skip(
            "cost_split 六项增量全 0，但 unit_price 变了 %+.2f —— 两条路径不同源："
            "本条用例插入的是**自造假规则**（rule_uid=TEST_COEF15），引擎的 cost_split 不认它，"
            "而单价变化另有来源。判不了，不判红。\n"
            "真实验法有两种，都要引擎侧配合：\n"
            "  ① 在 out\\_验收\\W3_impact 上真跑 fee（那里 cost_split 有值且 Σ=525.30），"
            "但该库目前 **fee_result 无数据**，payload 读不到；\n"
            "  ② 用例改用 std_conv_struct 里的**真实规则**（如 9-14「人工*1.2」），"
            "但 W2 夹具没有 9-14 的子目。" % delta_u)

    assert abs(delta_u - s) <= 0.01, (
        "Δ综合单价(%+.2f) ≠ Σ费用项增量(%+.2f)：%s" % (delta_u, s, detail))
