# -*- coding: utf-8 -*-
"""Task 7：一条命令跑通演示（doctor → 对账 → 归因 → 成果书 → 送审审定对比）。

测试纪律（与 Task 5/6 同）：

1. **期望数字全部来自夹具与手算**，不从实现里回读——实现错一遍，测试跟着错一遍
   就谁也发现不了。
2. **产物要能被 openpyxl 重新打开并逐格读出数字**：只断言「文件存在」等于没断。
3. **失败即停**：任一步 FAIL，后面的步骤不许出现在 ``步骤`` 里，也不许继续产出
   文件——演示链的价值在于「哪一步坏了就停在哪」，而不是跑完一堆脏数据再算全绿。
4. ``可盖章`` 只代表「没有行因缺数被排除」，断言里不许出现「合规」二字的口径。
"""
from __future__ import annotations

import os

import pytest

#: 五个步骤名与顺序（lead 裁定，一字不改）
STEPS = ["doctor", "reconcile", "explain", "report", "compare"]

#: 对比表 sheet 名（实现与测试各自硬编码，谁改了都会红）
COMPARE_SHEETS = ("逐项对比", "合计", "TOP审减")

#: 合盛路夹具的源表核对值（docs/reference/各年度数据完整性评估.md 第二十二节）
HESHENGLU_TOTAL = 10263884.88
HESHENGLU_TAX = 847476.73

#: 送审/审定夹具 MIXED 的手算合计（fixtures_audit.py 文件头注释）
MIXED_SEND_TOTAL = 5600.00
MIXED_AUDIT_TOTAL = 4750.00
MIXED_DEDUCT_TOTAL = 850.00
MIXED_INCREASE_TOTAL = -570.00          # -(120 + 450)：审增两行，带符号
MIXED_EXCLUDED_ROWS = 1                 # E 行金额缺失


def _rows(ws):
    """表头在**第 1 行**，数据从第 2 行起（与 Task 5 的读表约定一致）。"""
    header = [c.value for c in ws[1]]
    rows = []
    for r in ws.iter_rows(min_row=2, values_only=True):
        rows.append(dict(zip(header, r)))
    return header, rows


# ---------------------------------------------------------------- Step 1 主链路

def test_demo_runs_end_to_end(tmp_path):
    """brief 的原始断言：一条命令跑完五步，全绿，步骤名与顺序固定。"""
    from tools.demo_week import run
    r = run(str(tmp_path))
    assert r["全绿"] is True
    assert [s["步骤"] for s in r["步骤"]] == STEPS


def test_step_records_have_fixed_shape_and_artifacts(tmp_path):
    """每条步骤记录只有四个键；产物路径与「谁出文件」一一对应。"""
    from tools.demo_week import run
    r = run(str(tmp_path))
    assert set(r) == {"步骤", "全绿", "耗时秒"}
    assert isinstance(r["耗时秒"], float) and r["耗时秒"] >= 0
    for s in r["步骤"]:
        assert set(s) == {"步骤", "状态", "摘要", "产物"}
        assert s["状态"] == "OK"
        assert isinstance(s["摘要"], str) and s["摘要"].strip()

    by = {s["步骤"]: s for s in r["步骤"]}
    # 前三步只算数，不出文件
    for name in ("doctor", "reconcile", "explain"):
        assert by[name]["产物"] is None, name
    # 后两步各出一份 xlsx，且真在 demo_dir 下
    report_path = by["report"]["产物"]
    compare_path = by["compare"]["产物"]
    assert report_path.endswith("造价成果书.xlsx")
    assert compare_path.endswith("送审审定对比.xlsx")
    for p in (report_path, compare_path):
        assert os.path.isabs(p) and os.path.isfile(p)
        assert os.path.dirname(os.path.abspath(p)) == os.path.abspath(str(tmp_path))


def test_demo_is_repeatable_in_same_dir(tmp_path):
    """同一目录连跑两次不炸（覆盖写，不追加、不留锁）。"""
    from tools.demo_week import run
    first = run(str(tmp_path))
    second = run(str(tmp_path))
    assert first["全绿"] is True and second["全绿"] is True
    assert [s["步骤"] for s in second["步骤"]] == STEPS


# ---------------------------------------------------------------- 数字对不对

def test_report_artifact_matches_source_table(tmp_path):
    """成果书表-08/表-13 的合计与税金必须对得上合盛路源表（不是「出得来就行」）。"""
    from openpyxl import load_workbook
    from tools.demo_week import run

    r = run(str(tmp_path))
    wb = load_workbook({s["步骤"]: s for s in r["步骤"]}["report"]["产物"])

    _, rows = _rows(wb["表-08清单汇总"])
    # 表-08 合计行之后可能有表脚注行（分专业税金分摊说明），按 source=合计 取
    total = [r for r in rows if r.get("source") == "合计"][-1]
    assert float(total["合计"]) == pytest.approx(HESHENGLU_TOTAL)

    _, trows = _rows(wb["表-13税金"])
    assert float(trows[0]["税金"]) == pytest.approx(HESHENGLU_TAX)
    assert float(trows[0]["合计"]) == pytest.approx(HESHENGLU_TOTAL)

    # 表-11 的覆盖行必须留痕：引用源表就不许洗成 computed
    _, mrows = _rows(wb["表-11措施"])
    assert any(row["source"] == "copied_from_source" for row in mrows), mrows


def test_compare_artifact_matches_fixture(tmp_path):
    """对比表的三个合计、审增、未计入行数与「可盖章」都按夹具手算值断。"""
    from openpyxl import load_workbook
    from tools.demo_week import run

    r = run(str(tmp_path))
    path = {s["步骤"]: s for s in r["步骤"]}["compare"]["产物"]
    wb = load_workbook(path)
    assert tuple(wb.sheetnames) == COMPARE_SHEETS

    header, rows = _rows(wb["合计"])
    kv = {row[header[0]]: row[header[1]] for row in rows}

    assert float(kv["送审合计"]) == pytest.approx(MIXED_SEND_TOTAL)
    assert float(kv["审定合计"]) == pytest.approx(MIXED_AUDIT_TOTAL)
    assert float(kv["审减合计"]) == pytest.approx(MIXED_DEDUCT_TOTAL)
    # 审增合计是负值（带符号），取绝对值就会变成 570.00
    assert float(kv["审增合计"]) == pytest.approx(MIXED_INCREASE_TOTAL)
    assert int(kv["审增行数"]) == 2
    assert int(kv["未计入合计行数"]) == MIXED_EXCLUDED_ROWS
    # E 行金额缺失 → 有行被排除 → 不可盖章。这是数据完整性问题，不是合规结论。
    assert kv["可盖章"] is False
    assert "合规" not in str(kv.get("口径") or "")

    _, det = _rows(wb["逐项对比"])
    by_code = {row["编码"]: row for row in det}
    assert float(by_code["A"]["审减额"]) == pytest.approx(20.00)
    assert float(by_code["B"]["审减额"]) == pytest.approx(-120.00)     # 审增
    assert float(by_code["C"]["审减额"]) == pytest.approx(800.00)
    assert float(by_code["D"]["审减额"]) == pytest.approx(-450.00)     # 送审漏项
    assert by_code["E"]["审减额"] is None                             # 缺数不猜 0

    _, top = _rows(wb["TOP审减"])
    assert top, "TOP 榜不许空"
    assert abs(float(top[0]["审减额"])) == pytest.approx(800.00)       # 按量级排第一


# ---------------------------------------------------------------- 失败即停

def test_stops_at_doctor_failure(monkeypatch, tmp_path):
    """doctor 不全绿：只留 doctor 一步、状态 FAIL、摘要点名是哪件硬项坏了。"""
    import tools.demo_week as demo

    monkeypatch.setattr(demo, "check", lambda *a, **k: {
        "解释器": {"版本": "3.12.15", "满足下限": True},
        "库": {"openpyxl": "3.1.5"},
        "数据库": {"out/gld.sqlite": False},
        "临时目录": {"路径": "D:/dsh/_pt", "可写": True},
        "全绿": False,
    })
    r = demo.run(str(tmp_path))

    assert r["全绿"] is False
    assert [s["步骤"] for s in r["步骤"]] == ["doctor"]
    step = r["步骤"][0]
    assert step["状态"] == "FAIL"
    assert step["产物"] is None
    assert "out/gld.sqlite" in step["摘要"]
    # 后续步骤一个文件都不许产出
    assert not (tmp_path / "造价成果书.xlsx").exists()
    assert not (tmp_path / "送审审定对比.xlsx").exists()


def test_stops_at_reconcile_exception(monkeypatch, tmp_path):
    """中途抛异常：异常文本进摘要（不吞），链条停在那一步。"""
    import tools.demo_week as demo

    def boom(*a, **k):
        raise ValueError("费率表缺市政安装工程")

    monkeypatch.setattr(demo, "reconcile", boom)
    r = demo.run(str(tmp_path))

    assert r["全绿"] is False
    assert [s["步骤"] for s in r["步骤"]] == ["doctor", "reconcile"]
    step = r["步骤"][-1]
    assert step["状态"] == "FAIL"
    assert "费率表缺市政安装工程" in step["摘要"]
    assert step["产物"] is None


def test_doctor_readings_are_in_summary(tmp_path):
    """自检摘要要点名解释器版本与四项读数，不能只写「OK」。"""
    from tools.demo_week import run
    r = run(str(tmp_path))
    summary = {s["步骤"]: s for s in r["步骤"]}["doctor"]["摘要"]
    assert "3.12" in summary
    assert "数据库" in summary and "临时目录" in summary


def test_fixture_load_failure_stops_at_reconcile(monkeypatch, tmp_path):
    """评审 Important 2：夹具加载失败也只能「返回 dict」，不许把堆栈扔给调用方。

    夹具是演示链的外部输入（文件可能被删、被改坏），它坏了属于「这一步不成」，
    不是「整个函数崩了」——否则页面会拿到 500 而不是一条 FAIL 记录。
    """
    import tools.demo_week as demo

    def boom(name):
        raise FileNotFoundError("tests/%s.py 不见了" % name)

    monkeypatch.setattr(demo, "_load_fixture", boom)
    r = demo.run(str(tmp_path))

    assert isinstance(r, dict)
    assert set(r) == {"步骤", "全绿", "耗时秒"}
    assert r["全绿"] is False
    assert [s["步骤"] for s in r["步骤"]] == ["doctor", "reconcile"]
    step = r["步骤"][-1]
    assert step["状态"] == "FAIL"
    assert "夹具加载失败" in step["摘要"]
    assert "fixtures_heshenglu" in step["摘要"]
    assert "tests/fixtures_heshenglu.py 不见了" in step["摘要"]   # 原始异常文本要在
    assert step["产物"] is None
    assert not (tmp_path / "造价成果书.xlsx").exists()


def test_fixture_load_failure_stops_at_compare(monkeypatch, tmp_path):
    """同一个坑的另一处调用点：第 5 步的夹具坏了，停在第 5 步（前四步保留）。"""
    import tools.demo_week as demo

    real = demo._load_fixture

    def only_audit_boom(name):
        if name == "fixtures_audit":
            raise SyntaxError("fixtures_audit.py 第 60 行语法错")
        return real(name)

    monkeypatch.setattr(demo, "_load_fixture", only_audit_boom)
    r = demo.run(str(tmp_path))

    assert r["全绿"] is False
    assert [s["步骤"] for s in r["步骤"]] == ["doctor", "reconcile", "explain", "report", "compare"]
    step = r["步骤"][-1]
    assert step["状态"] == "FAIL"
    assert "fixtures_audit.py 第 60 行语法错" in step["摘要"]
    assert (tmp_path / "造价成果书.xlsx").exists()      # 前四步的产物照常留着
    assert not (tmp_path / "送审审定对比.xlsx").exists()


def test_report_summary_says_so_when_full_recalc_gap_unknown(monkeypatch, tmp_path):
    """评审 M1：引擎自算值取不到时，摘要要点明「无法计算全复算差额」，不许静默留空。

    静默留空的后果是读者以为「没有差额」——这与 Important 1 是同一类病：
    缺席的那个数被当成了 0。
    """
    import tools.demo_week as demo

    monkeypatch.setattr(demo, "_measure_self_computed", lambda result: None)
    r = demo.run(str(tmp_path))

    assert r["全绿"] is True
    summary = {s["步骤"]: s for s in r["步骤"]}["report"]["摘要"]
    assert "无法计算全复算差额" in summary
    assert "copied_from_source" not in summary        # 算不出来就不许装作算出来了


def test_reconcile_summary_carries_both_gaps(tmp_path):
    """对账摘要必须同时给「含覆盖差额」与「全复算差额」，只给一个等于藏了一半。

    评审 Important 1：这两个数是**成对**的。
    - 只报 0.00 → 把「引用源表 1 项」说成「引擎复算一致」（美化）；
    - 只报 18,708.75 → 读者不知道该数是在 0.00 的覆盖口径下才出现的（刺眼但无上下文）。
    两者 + 「引用源表」三者齐在才算过：删掉任何一个，这条测试就红。
    """
    from tools.demo_week import run
    r = run(str(tmp_path))
    summary = {s["步骤"]: s for s in r["步骤"]}["reconcile"]["摘要"]
    assert "合计差额" in summary
    assert "全复算差额" in summary
    assert "合计差额 0.00" in summary, "表头的「合计差额 0.00」被删了（结论句里残留的 0.00 不算数）"
    assert "0.00" in summary, "含覆盖口径的合计差额 0.00 被删了：只剩刺眼的大数，读者会以为没覆盖"
    assert "18,708.75" in summary, "全复算差额被删了：0.00 会被误读成引擎复算一致"
    assert "引用源表" in summary, "必须点明 0.00 是引用换来的，不是复算平的"


def test_explain_summary_states_caliber(tmp_path):
    """归因摘要必须写明口径（终审补修问题 2 的可见面）。

    第 2 步的「合计差额 0.00」是含覆盖口径、第 3 步的「最大差额 20,392.54」是全复算
    口径：两个数口径不同，摘要里不写口径，读者只能读成系统自相矛盾。
    """
    from tools.demo_week import run

    r = run(str(tmp_path))
    summary = {s["步骤"]: s for s in r["步骤"]}["explain"]["摘要"]
    assert "口径" in summary, summary
    assert "全复算" in summary, summary
    # 第 3 步的最大差额该挂在全复算口径下（不是含覆盖的 0.00）
    assert "20,392.54" in summary, summary
