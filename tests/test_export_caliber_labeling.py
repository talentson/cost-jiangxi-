# -*- coding: utf-8 -*-
"""出件与对外披露的「工程量口径」标签（T-20261122-003）。

背景（不是算错）：19#楼同一本工程有两套各自闭合的数：
  · 按清单量折算口径：A=19,928.70、总价=26,354.39（导出包/文书侧，定额单位量＝表-09 含量×表-08 清单量）
  · 单条/按件·库内基价口径：A=5,246.48、人工=744.48、总价=6,938.11（引擎单条调用，qty=1）
  · 单条/按件·接人工 64/78 后：A=6,529.52、人工=2,027.52、总价=8,634.87（同为单条调用）
三组量纲不同，都 check=0.00 闭合；同一行的 A/人工/总价是同一次复算，跨组不得拼成一对。
对外材料只要出现其中任一个「总造价」而不标口径，读者就会把另一套当作打脸。本组测试锁三件事：
  ① 出表说明同时列出两套口径，且每个数都在带标签的那一行里；
  ② 件内凡「总造价/总价 + 金额」的行，同格必须带口径标签（机检函数自证）；
  ③ 未标口径的「总造价 26,354.39」必须被机检拒掉（反例），否则门禁等于没有。
"""
from decimal import Decimal as D
from pathlib import Path

import pytest

from tools.engine.pricing import PriceResult
from tools.model.project import BillItem, Project, QuotaItem, Section, Unit
from tools.reports.export_pack import (
    MISSING,
    PENDING,
    QTY_BASIS_LIST,
    QTY_BASIS_SINGLE,
    assert_caliber_labeled,
    build_pack,
)

TMP = Path("_tmp") / "export_caliber_label_test"

# 19#楼样例的对照数（来源：out\qa\阶段4门禁_终态_20261120.md §五）
# 单条/按件分两次独立复算：库内基价一组、接人工 64/78 后一组，各自闭合，不得跨组拼对。
ALT_SINGLES = [
    {
        "label": "单条/按件口径·库内基价",
        "A": "5,246.48",
        "labor": "744.48",
        "total": "6,938.11",
        "source": "19#楼样例：单条定额调用（qty=1），库内基价",
    },
    {
        "label": "单条/按件口径·接人工 64/78 后",
        "A": "6,529.52",
        "labor": "2,027.52",
        "total": "8,634.87",
        "source": "19#楼样例：单条定额调用（qty=1），人工按工程传 64/78",
    },
]


def _project() -> Project:
    qs = [QuotaItem(no="A4-476", name="独立基础 组合钢模板", unit="100m2",
                    qty=D("0.09"), price=D("5696.55"), amount=D("512.69"))]
    bills = [BillItem(code="011702001001", name="独立基础", feature="", unit="m2",
                      qty=D("0.09"), price=D("5696.55"), amount=D("512.69"), quotas=qs)]
    return Project(name="19#楼样例", units=[Unit(name="单项", sections=[
        Section(name="分部分项", bills=bills)])], system_id="jx-2013-2004", status=PENDING)


def _result() -> PriceResult:
    res = PriceResult(
        profession="金属结构制作安装工程", system_id="jx-2013-2004",
        fee={"A": D("19928.70"), "B": D("6425.69"),
             "M": D("26354.39")},
        status=PENDING,
    )
    # 2004 体系的恒等式必须有费用文件总造价行的依据（不得用写死字母式冒充）
    res.total_expr = "A+B"
    res.total_key = "M"
    return res


def _note(path: Path) -> dict:
    from openpyxl import load_workbook
    wb = load_workbook(path)
    ws = wb["出表说明"]
    out = {str(ws.cell(r, 1).value): str(ws.cell(r, 2).value or "")
           for r in range(1, ws.max_row + 1) if ws.cell(r, 1).value}
    wb.close()
    return out


def _rows(path: Path):
    from openpyxl import load_workbook
    wb = load_workbook(path)
    for name in wb.sheetnames:
        yield name, [list(r) for r in wb[name].iter_rows(values_only=True)]
    wb.close()


def test_notes_carry_both_calibers_each_labeled():
    """同时出现两套数时，各自带标签；本件自己的总价也必须标明口径。"""
    TMP.mkdir(parents=True, exist_ok=True)
    out = TMP / "dual.xlsx"
    build_pack(_project(), _result(), caliber="2013", out_path=out,
               project_name="19#楼样例", profession="金属结构制作安装工程",
               alt_calibers=ALT_SINGLES)

    note = _note(out)
    own = note["本件总造价（%s）" % QTY_BASIS_LIST]
    assert "26,354.39" in own or "26354.39" in own, own
    assert QTY_BASIS_LIST in own

    alt_keys = [k for k in note if QTY_BASIS_SINGLE in k]
    assert len(alt_keys) >= 2, "两组单条对照口径各占一行：%s" % list(note)
    alt_val = "\n".join(note[k] for k in alt_keys)
    # 库内基价三件套
    for piece in ("5,246.48", "744.48", "6,938.11"):
        assert piece in alt_val, alt_val
    # 接人工 64/78 后三件套
    for piece in ("6,529.52", "2,027.52", "8,634.87"):
        assert piece in alt_val, alt_val
    # 同一行不得跨组拼对：库内基价的 A 不得与接人工后的总价/人工同现
    for k in alt_keys:
        if "5,246.48" in note[k]:
            assert "8,634.87" not in note[k], note[k]
            assert "2,027.52" not in note[k], note[k]
    assert QTY_BASIS_SINGLE in alt_val or QTY_BASIS_SINGLE in "".join(alt_keys)


def test_notes_warn_against_mutual_refutation():
    """两套数各自闭合，不得互证互否 —— 这句必须是明文，不靠读者猜。"""
    TMP.mkdir(parents=True, exist_ok=True)
    out = TMP / "rule.xlsx"
    build_pack(_project(), _result(), caliber="2013", out_path=out,
               project_name="19#楼样例", profession="金属结构制作安装工程",
               alt_calibers=ALT_SINGLES)
    text = "\n".join("%s=%s" % kv for kv in _note(out).items())
    assert "不得" in text and ("互证" in text or "否" in text), text
    assert "量纲" in text or "口径不同" in text, text


def test_unlabeled_total_is_rejected_by_machine_check():
    """反例：未标口径的「总造价 26,354.39」必须被机检拒掉。"""
    with pytest.raises(AssertionError):
        assert_caliber_labeled([["总造价", 26354.39]], where="反例")
    with pytest.raises(AssertionError):
        assert_caliber_labeled([["工程总造价", "26,354.39"]], where="反例")
    # 正例：带口径标签即放行
    assert_caliber_labeled([["工程总造价（%s）" % QTY_BASIS_LIST, 26354.39]], where="正例")
    assert_caliber_labeled([["单条/按件口径：总价", "8,634.87"]], where="正例")


def test_pack_rows_all_totals_labeled():
    """整份件逐行机检：凡「总造价/总价」与金额同现的行，同格必须带口径标签。"""
    TMP.mkdir(parents=True, exist_ok=True)
    out = TMP / "rows.xlsx"
    build_pack(_project(), _result(), caliber="2013", out_path=out,
               project_name="19#楼样例", profession="金属结构制作安装工程",
               alt_calibers=ALT_SINGLES)
    for name, rows in _rows(out):
        for row in rows:
            assert_caliber_labeled([row], where="%s" % name)


def test_table04_and_t13_total_rows_are_labeled():
    """表-04 与表-13 的总价行必须带「按清单量折算口径」，不能只写「总造价」。"""
    TMP.mkdir(parents=True, exist_ok=True)
    out = TMP / "t0413.xlsx"
    build_pack(_project(), _result(), caliber="2013", out_path=out,
               project_name="19#楼样例", profession="金属结构制作安装工程")
    hits = []
    for name, rows in _rows(out):
        if name not in ("表-04", "表-13"):
            continue
        for row in rows:
            joined = " | ".join(str(v) for v in row if v not in (None, ""))
            if "总造价" in joined and any(isinstance(v, (int, float)) for v in row):
                hits.append((name, joined))
    assert hits, "样例件里应当有总价行；若布局变了，本测试须同步"
    for name, joined in hits:
        assert QTY_BASIS_LIST in joined, "%s 总价行未标口径：%s" % (name, joined)


def test_alt_single_groups_are_each_closed():
    """单条/按件对照数据必须分两组各自闭合：库内基价的 A 不得与接人工后的总价同组。"""
    by_a = {g["A"]: g for g in ALT_SINGLES}
    base = by_a["5,246.48"]
    labor = by_a["6,529.52"]
    assert (base["labor"], base["total"]) == ("744.48", "6,938.11"), base
    assert (labor["labor"], labor["total"]) == ("2,027.52", "8,634.87"), labor


def test_module_docstring_does_not_pair_base_a_with_labor_total():
    """模块文档不得把库内基价的 A 与接人工后的总价写成一对（T-20261123-001）。"""
    for line in (__doc__ or "").splitlines():
        if "5,246.48" in line:
            assert "8,634.87" not in line, line


def test_default_notes_disclose_other_caliber_without_numbers():
    """调用方没给对照数时，也必须说明「另一口径存在且不得互否」，不能装作只有一套。"""
    TMP.mkdir(parents=True, exist_ok=True)
    out = TMP / "single.xlsx"
    build_pack(_project(), _result(), caliber="2013", out_path=out,
               project_name="19#楼样例", profession="金属结构制作安装工程")
    note = _note(out)
    assert "本件总造价（%s）" % QTY_BASIS_LIST in note
    joined = "\n".join("%s=%s" % kv for kv in note.items())
    assert QTY_BASIS_SINGLE in joined, joined
    assert "不得" in joined
