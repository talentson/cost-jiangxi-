# -*- coding: utf-8 -*-
"""Task 5：造价成果书导出（先红后绿；2026-12-03 补表-03/表-12，再补表-07，
再补表-01/02/05/06/10，共十三表）。

钉死的口径（brief 与 lead 裁定）：
1. 十三张表 sheet 名一字不改（顺序即江西标准顺序）：``表-01封面`` / ``表-02总说明`` /
   ``表-03单项工程汇总`` / ``表-04分部分项`` / ``表-05措施项目汇总`` /
   ``表-06其他项目`` / ``表-07人工材料机械汇总`` / ``表-08清单汇总`` /
   ``表-09综合单价`` / ``表-10主要材料`` / ``表-11措施`` / ``表-12规费税金`` /
   ``表-13税金``。
2. 每表**最后一列**名为 ``source``，取值只有 ``computed`` / ``copied_from_source``。
3. 每表**最后一行**是合计，其 ``source`` 写 ``合计``——下游按 ``source`` 过滤数据行时
   不会把合计当成某一项再加一遍。
4. ``copied_from_source`` 必须原样活到报表里：报表不许把引用源表的值洗成 ``computed``。
"""
import pytest

from tests.fixtures_report import DEMO_RESULT

SHEETS = ("表-01封面", "表-02总说明",
          "表-03单项工程汇总", "表-04分部分项", "表-05措施项目汇总", "表-06其他项目",
          "表-07人工材料机械汇总", "表-08清单汇总", "表-09综合单价", "表-10主要材料",
          "表-11措施", "表-12规费税金", "表-13税金")
#: 「有表头、最后一列 source、末行合计」的数据表 = 13 表去掉封面。
#: 表-01 是封面页（无表头、无 source 列），拿数据表的纪律套它只会逼出假列头；
#: 它的内容由 tests/test_report_tables_rest.py 单独断言。
SOURCE_SHEETS = tuple(n for n in SHEETS if n != "表-01封面")
ENUM = ("computed", "copied_from_source")


def _wb(result=DEMO_RESULT, tmp_path=None):
    from openpyxl import load_workbook
    from tools.engine.cost_report import export_standard
    p = export_standard(result, str(tmp_path / "成果书.xlsx"))
    return load_workbook(p)


def _rows(ws):
    """表头在**第 1 行**（brief 的断言取 ``ws[1]``），数据从第 2 行起，末行为合计。"""
    header = [c.value for c in ws[1]]
    rows = []
    for r in ws.iter_rows(min_row=2, values_only=True):
        rows.append(dict(zip(header, r)))
    return header, rows


def _num(v):
    return float(v or 0)


def test_export_standard_has_all_standard_sheets(tmp_path):
    from tools.engine.cost_report import export_standard
    p = export_standard(DEMO_RESULT, str(tmp_path / "成果书.xlsx"))
    from openpyxl import load_workbook
    wb = load_workbook(p)
    for name in ("表-03单项工程汇总", "表-04分部分项", "表-08清单汇总",
                 "表-09综合单价", "表-11措施", "表-12规费税金", "表-13税金"):
        assert name in wb.sheetnames
    assert "source" in [c.value for c in wb["表-11措施"][1]]
    # 不多不少，且顺序固定：不留下 Workbook 默认空表
    assert wb.sheetnames == list(SHEETS)
    assert p.endswith(".xlsx")


def test_source_is_last_column(tmp_path):
    wb = _wb(tmp_path=tmp_path)
    for name in SOURCE_SHEETS:
        header, rows = _rows(wb[name])
        assert header[-1] == "source", name
        assert header.count("source") == 1, name
        assert len(rows) >= 2, name                      # 至少一数据行 + 合计行


def _is_note_row(r, header):
    """表脚注行：首列写「注」，``source`` 留空（不是数据行，也不是合计行）。"""
    return (str(r.get(header[0]) or "").strip() == "注"
            and str(r.get("source") or "").strip() == "")


def test_data_rows_source_enum_and_heji_row(tmp_path):
    wb = _wb(tmp_path=tmp_path)
    for name in SOURCE_SHEETS:
        header, rows = _rows(wb[name])
        total = [r for r in rows
                 if r.get("source") == "合计"
                 and str(r.get(header[0])).strip() != "小计"]
        assert len(total) == 1, name
        total = total[0]
        data = [r for r in rows if r.get("source") in ENUM]
        for r in data:
            assert r["source"] in ENUM, (name, r)
        assert total["source"] == "合计", name
        # 合计行不冒充某一项：首列写「合计」
        assert str(total[header[0]]).strip() == "合计", name
        # 除数据行/合计行外只允许表脚注行（表-03/表-12 各带一句口径说明）
        for r in rows:
            # 表-07 的分段小计行：首列「小计」、source 也是「合计」（同一笔钱不许被再加
            # 一遍）——它既不是数据行也不是合计行，单独认这一种，别的表没有这种行。
            assert (r is total or r in data or _is_note_row(r, header)
                    or str(r.get(header[0])).strip() == "小计"), (name, r)


def test_table04_lists_items_with_amounts(tmp_path):
    wb = _wb(tmp_path=tmp_path)
    header, rows = _rows(wb["表-04分部分项"])
    for col in ("清单编码", "清单名称", "单位", "工程量", "综合单价", "合价", "source"):
        assert col in header, col
    data, total = rows[:-1], rows[-1]
    assert len(data) == 2
    assert data[0]["清单编码"] == "010101003001"
    assert data[0]["合价"] == pytest.approx(2238.00)
    # 合价必须与工程量×综合单价 自洽（120 × 18.65 = 2238.00）
    assert data[0]["工程量"] * data[0]["综合单价"] == pytest.approx(data[0]["合价"])
    assert total["合价"] == pytest.approx(6840.00)


def test_table09_one_row_per_item(tmp_path):
    wb = _wb(tmp_path=tmp_path)
    header, rows = _rows(wb["表-09综合单价"])
    for col in ("清单编码", "清单名称", "单位", "工程量", "综合单价", "合价", "source"):
        assert col in header, col
    data = rows[:-1]
    assert len(data) == len(DEMO_RESULT["清单明细"])      # 一行一个清单项，不展开人材机
    assert [r["清单编码"] for r in data] == ["010101003001", "010501001001"]
    assert rows[-1]["合价"] == pytest.approx(6840.00)


def test_measure_copied_source_survives(tmp_path):
    """报表不许把「引用源表」洗成「引擎算得」——这是本表存在的理由。"""
    wb = _wb(tmp_path=tmp_path)
    header, rows = _rows(wb["表-11措施"])
    for col in ("项目名称", "单位", "合价", "source"):
        assert col in header, col
    data, total = rows[:-1], rows[-1]
    by_name = {r["项目名称"]: r for r in data}
    assert by_name["综合脚手架"]["source"] == "computed"
    assert by_name["安全文明施工费"]["source"] == "copied_from_source"
    assert by_name["安全文明施工费"]["合价"] == pytest.approx(3000.00)
    assert total["合价"] == pytest.approx(4200.00)


def test_table08_flags_source_dependency(tmp_path):
    """汇总行只要混进一笔源表值，就不能标 computed。"""
    wb = _wb(tmp_path=tmp_path)
    header, rows = _rows(wb["表-08清单汇总"])
    for col in ("分部分项", "措施项目", "其他项目", "规费", "税前工程造价",
                "税金", "合计", "source"):
        assert col in header, col
    data, total = rows[:-1], rows[-1]
    assert len(data) == 1                                # 无分专业时整册一行
    r = data[0]
    assert r["分部分项"] == pytest.approx(6840.00)
    assert r["措施项目"] == pytest.approx(4200.00)
    assert r["税前工程造价"] == pytest.approx(13540.00)
    assert r["税金"] == pytest.approx(1218.60)
    assert r["合计"] == pytest.approx(14758.60)
    assert r["source"] == "copied_from_source"           # 措施费里有源表值 → 不许标 computed
    assert total["合计"] == pytest.approx(14758.60)


def test_table13_tax_fields(tmp_path):
    wb = _wb(tmp_path=tmp_path)
    header, rows = _rows(wb["表-13税金"])
    for col in ("计税基数", "税率%", "税金", "合计", "source"):
        assert col in header, col
    data, total = rows[:-1], rows[-1]
    assert len(data) == 1
    r = data[0]
    assert r["计税基数"] == pytest.approx(13540.00)
    assert r["税率%"] == pytest.approx(9.0)
    assert r["税金"] == pytest.approx(1218.60)
    assert r["合计"] == pytest.approx(14758.60)
    assert r["合计"] == pytest.approx(r["计税基数"] + r["税金"])   # 自洽，不手填
    assert r["source"] == "computed"
    assert "/" not in str(r["source"])                   # source 列只装两个取值
    assert total["税金"] == pytest.approx(1218.60)


def test_table13_flags_source_dependency(tmp_path):
    """终审 fix 2：税金「source=computed」但计税基数含源表覆盖值，必须另有标记。

    单独拿表-13 给审计看时，``source=computed`` 会被读成「税金全部由引擎复算」。
    夹具里税前造价带 ``depends_on_source=True``（计税基数混进了源表的措施费），
    金额确实是引擎按 9% 算的，所以 source 仍应是 computed —— 但必须有一列把
    「含源表依赖」说出来，否则这张表的读者无从分辨。
    """
    wb = _wb(tmp_path=tmp_path)
    header, rows = _rows(wb["表-13税金"])
    assert "含源表依赖" in header, header
    assert header[-1] == "source"                        # source 仍是最后一列
    data, total = rows[:-1], rows[-1]
    assert data[0]["source"] == "computed"               # 金额是引擎算的，不改口径
    assert data[0]["含源表依赖"] is True                  # 但基数里有源表值
    assert total["含源表依赖"] is True                    # 合计行也要表态


def test_table08_flags_source_dependency(tmp_path):
    """表-08 同样：合计行必须把「含源表依赖」带出来（结构化、可机检）。"""
    wb = _wb(tmp_path=tmp_path)
    header, rows = _rows(wb["表-08清单汇总"])
    assert "含源表依赖" in header, header
    assert header[-1] == "source"
    data, total = rows[:-1], rows[-1]
    assert data[0]["含源表依赖"] is True
    assert total["含源表依赖"] is True


def test_table13_dependency_false_when_no_source_override(tmp_path):
    """没有任何源表依赖时不许乱标 True——凭空造污染指控和凭空洗白一样坏。"""
    result = {"税金": {"计税基数": 1000.00, "税率%": 9.0, "税金": 90.00,
                       "合计": 1090.00, "source": "computed"},
              "税前造价": {"金额": 1000.00, "source": "computed"}}
    wb = _wb(result=result, tmp_path=tmp_path)
    _, rows = _rows(wb["表-13税金"])
    assert rows[0]["含源表依赖"] is False
    assert rows[0]["source"] == "computed"


def test_no_item_detail_writes_no_fake_zero(tmp_path):
    """终审 fix 1：多专业工程没有逐条清单明细时，表-04/09 不许写「合计 0.00」。

    0.00 会被读成「分部分项为零/漏算」，而同本成果书表-08 的分部分项是
    9,083,195.18 —— 两表直接矛盾。没有明细就写「没有明细」：金额列占位符 +
    一行说明指向表-08。
    """
    from tools.engine import full_cost  # noqa: F401  （确保同包可导入）
    result = {
        "分专业": [{"单位工程": "市政建筑", "分部分项": 9083195.18,
                    "总价措施费": 115821.65, "规费": 217391.32,
                    "税前工程造价": 9416408.15}],
        "总价措施费": 115821.65, "规费": 217391.32, "其他项目": 0.0,
        "税前工程造价": 9416408.15, "税金": 847476.73, "费用合计": 10263884.88,
    }
    wb = _wb(result=result, tmp_path=tmp_path)
    for name, amount_col in (("表-04分部分项", "合价"), ("表-09综合单价", "合价")):
        header, rows = _rows(wb[name])
        total = rows[-1]
        assert total["source"] == "合计"
        # 金额不是数字 0，也不是 0.00 的字符串
        assert not isinstance(total[amount_col], (int, float)), (name, total)
        assert str(total[amount_col]).strip() not in ("0", "0.00", ""), (name, total)
        assert str(total[amount_col]).strip() == "—"
        # 说明行必须在：让人看出「没有明细」而不是「金额为零」
        note = [r for r in rows[:-1] if "无逐条清单明细" in str(r.get("清单名称") or "")]
        assert len(note) == 1, (name, rows)
        assert note[0][amount_col] == "—"
        assert "表-08" in note[0]["清单名称"]
        # 说明行没有金额，不参与来源统计
        assert note[0]["source"] in ("", None)


def test_item_detail_present_keeps_numeric_total(tmp_path):
    """有明细时合计照旧是真数字——占位符不许把正常表也变成「—」。"""
    wb = _wb(tmp_path=tmp_path)
    for name in ("表-04分部分项", "表-09综合单价"):
        _, rows = _rows(wb[name])
        assert rows[-1]["合价"] == pytest.approx(6840.00), name


def test_missing_source_defaults_to_computed(tmp_path):
    """未标来源的行不许静默变成「引用源表」（那会凭空造出污染指控）。"""
    result = {"清单明细": [{"清单编码": "A", "清单名称": "未标来源项", "单位": "m2",
                          "工程量": 2.0, "综合单价": 5.0, "合价": 10.0}]}
    wb = _wb(result=result, tmp_path=tmp_path)
    _, rows = _rows(wb["表-04分部分项"])
    assert rows[0]["source"] == "computed"
    assert rows[-1]["合价"] == pytest.approx(10.00)


def test_table08_foots_to_pretax(tmp_path):
    """汇总表必须能加出税前工程造价——加不出来这张表就是假的。"""
    wb = _wb(tmp_path=tmp_path)
    _, rows = _rows(wb["表-08清单汇总"])
    r = rows[0]
    parts = (r["分部分项"] + r["材料价差"] + r["管理费与利润"] +
             r["措施项目"] + r["其他项目"] + r["规费"] + r["未归属差额"])
    assert parts == pytest.approx(r["税前工程造价"])
    assert r["未归属差额"] == pytest.approx(0.0)
    assert r["合计"] == pytest.approx(r["税前工程造价"] + r["税金"])


def test_measures_cover_total_measures_residual(tmp_path):
    """措施明细只给了单价措施时，总价措施（组织措施）不得从表-11 里消失。"""
    result = {
        "措施一明细": {"措施项目": [{"名称": "综合脚手架", "合价": 1000.00}]},
        "措施二明细": {"措施二": [{"项": "垂直运输", "合价": 500.00}]},
        "措施项目合计": 1800.00,                     # 多了 300.00 的组织措施
    }
    wb = _wb(result=result, tmp_path=tmp_path)
    _, rows = _rows(wb["表-11措施"])
    data, total = rows[:-1], rows[-1]
    assert [r["项目名称"] for r in data] == ["综合脚手架", "垂直运输",
                                            "总价措施费（组织措施，未展开明细）"]
    assert data[-1]["合价"] == pytest.approx(300.00)
    # M2：减法残差不是独立复算，不许标 computed
    assert data[-1]["source"] == "copied_from_source"
    assert "减法残差" in data[-1]["依据"]
    assert total["合价"] == pytest.approx(1800.00)


def test_integrates_with_real_engine_result(tmp_path):
    """真跑一遍 full_cost：五表出得来、`表-08` 能加平、合计等于引擎总造价。"""
    from tools.engine import full_cost
    from openpyxl import load_workbook
    from tools.engine.cost_report import export_standard

    project = {"专业": "建筑工程", "结构类型": "框架结构", "檐高": 45, "建筑面积": 8000,
               "层高": 4.2,
               "清单": [{"名称": "现浇混凝土矩形梁", "单位": "m3", "工程量": 120,
                        "定额": "FJ17-5-17"}],
               "混凝土": [{"构件": "梁", "体积": 120, "b": 0.3, "h": 0.6}],
               "大型机械": [{"机型": "自升式塔式起重机", "台次": 1}]}
    r = full_cost.build(project, {"计税": "一般计税", "税率": 9})
    p = export_standard(r, str(tmp_path / "真引擎成果书.xlsx"))
    wb = load_workbook(p)
    assert wb.sheetnames == list(SHEETS)

    _, rows = _rows(wb["表-08清单汇总"])
    row = rows[0]
    parts = (row["分部分项"] + row["材料价差"] + row["管理费与利润"] +
             row["措施项目"] + row["其他项目"] + row["规费"] + row["未归属差额"])
    assert parts == pytest.approx(row["税前工程造价"])
    assert row["未归属差额"] == pytest.approx(0.0)
    assert row["税前工程造价"] == pytest.approx(r["税前造价"])
    assert row["合计"] == pytest.approx(r["工程总造价"])

    _, mrows = _rows(wb["表-11措施"])
    assert mrows[-1]["合价"] == pytest.approx(r["措施项目合计"])
    _, trows = _rows(wb["表-13税金"])
    assert trows[0]["税金"] == pytest.approx(r["税金"])
    assert trows[0]["合计"] == pytest.approx(r["工程总造价"])


def test_multi_unit_residual_is_reported_not_zeroed(tmp_path):
    """评审 I1：分专业行的残差必须真算，不许硬写 0.0 造「假平衡」。"""
    result = {
        "分专业": [
            {"单位工程": "市政建筑", "分部分项": 100000.00, "措施项目": 0.0,
             "规费": 0.0, "税前工程造价": 108849.00},        # gap 8,849.00
            {"单位工程": "建筑", "分部分项": 50000.00, "措施项目": 2000.00,
             "规费": 1000.00, "税前工程造价": 53000.00,      # 加得平
             "税金": 4770.00, "合计": 57770.00, "source": "computed"},
        ],
        "税前工程造价": 161849.00, "税金": 14566.41, "费用合计": 176415.41,
    }
    wb = _wb(result=result, tmp_path=tmp_path)
    _, rows = _rows(wb["表-08清单汇总"])
    # 表脚注行（首列「注」）排在合计之后：既不是数据行，也不是合计行
    data = [r for r in rows if r.get("source") in ENUM]
    total = _total_row(rows)
    assert data[0]["未归属差额"] == pytest.approx(8849.00)   # 是 8849.00，不是 0.0
    assert data[1]["未归属差额"] == pytest.approx(0.0)
    # 多专业必有「分专业明细合计（逐行相加）」小计行：跨行加总也要摆在表上
    assert len(data) == 3
    assert data[2]["单位工程"] == "分专业明细合计（逐行相加）"
    assert data[2]["税前工程造价"] == pytest.approx(161849.00)
    assert data[2]["未归属差额"] == pytest.approx(8849.00)   # 两行残差之和
    # 本例项目级税前与小计一致 → 不出调整行
    assert not any("调整" in str(r["单位工程"]) for r in data)
    # 合计行用项目级权威值，不把两行相加（相加会把 8,849 摊没）
    assert total["税前工程造价"] == pytest.approx(161849.00)
    assert total["合计"] == pytest.approx(176415.41)


def test_multi_unit_total_row_uses_project_totals(tmp_path):
    result = {
        "分专业": [{"单位工程": "A", "分部分项": 100000.00, "总价措施费": 5000.00,
                    "规费": 3000.00, "税前工程造价": 108000.00},
                   {"单位工程": "B", "分部分项": 50000.00, "总价措施费": 1000.00,
                    "规费": 1000.00, "税前工程造价": 52000.00}],
        "总价措施费": 6000.00, "规费": 4000.00, "其他项目": 0.0,
        "税前工程造价": 160000.00, "税金": 14400.00, "费用合计": 174400.00,
    }
    wb = _wb(result=result, tmp_path=tmp_path)
    _, rows = _rows(wb["表-08清单汇总"])
    total = _total_row(rows)
    rows = [r for r in rows if r.get("source") in ENUM] + [total]
    assert total["分部分项"] == pytest.approx(150000.00)
    assert total["措施项目"] == pytest.approx(6000.00)
    assert total["规费"] == pytest.approx(4000.00)
    assert total["税前工程造价"] == pytest.approx(160000.00)
    assert total["税金"] == pytest.approx(14400.00)
    assert total["合计"] == pytest.approx(174400.00)
    assert total["未归属差额"] == pytest.approx(0.0)
    # 行序：A / B / 分专业明细合计 / 合计
    labels = [str(r["单位工程"]) for r in rows]
    assert labels[2] == "分专业明细合计（逐行相加）"
    assert labels[-1] == "项目级合计"
    subtotal = rows[2]
    assert subtotal["税前工程造价"] == pytest.approx(160000.00)
    assert subtotal["措施项目"] == pytest.approx(6000.00)


def test_measure_list_incomplete_still_gets_residual(tmp_path):
    """评审 I2：调用方给了 `措施项目` 列表也不许无条件关掉残差保护。"""
    result = {"措施项目": [{"名称": "综合脚手架", "合价": 1000.00}],
              "措施项目合计": 1800.00}
    wb = _wb(result=result, tmp_path=tmp_path)
    _, rows = _rows(wb["表-11措施"])
    data, total = rows[:-1], rows[-1]
    assert len(data) == 2
    assert "未展开明细" in data[-1]["项目名称"]
    assert data[-1]["合价"] == pytest.approx(800.00)
    assert "1,000.00" in data[-1]["依据"] and "1,800.00" in data[-1]["依据"]
    assert "减法残差" in data[-1]["依据"]
    assert data[-1]["source"] == "copied_from_source"     # M2：不许冒充引擎算得
    assert total["合价"] == pytest.approx(1800.00)


def test_measure_list_complete_needs_no_residual(tmp_path):
    result = {"措施项目": [{"名称": "综合脚手架", "合价": 1000.00},
                         {"名称": "安全文明施工费", "合价": 800.00}],
              "措施项目合计": 1800.00}
    wb = _wb(result=result, tmp_path=tmp_path)
    _, rows = _rows(wb["表-11措施"])
    data = rows[:-1]
    assert [r["项目名称"] for r in data] == ["综合脚手架", "安全文明施工费"]
    assert rows[-1]["合价"] == pytest.approx(1800.00)


def test_heshenglu_multispecialty_export(tmp_path):
    """合盛路三专业（Task 3 夹具）真跑：分专业行逐行加平，合计对源表值。

    覆盖口径（`措施费覆盖` = 源表 115,821.65）下，各专业行自身加平（gap 0.00），
    但「各专业税前之和 9,435,116.90」≠「项目税前 9,416,408.15」——差的 18,708.75
    正是那个覆盖差额。合计行取项目级权威值，差额在表-11 里以覆盖行显式出现。
    """
    from tools.engine import fee_engine
    from openpyxl import load_workbook
    from tools.engine.cost_report import export_standard
    from tests.fixtures_heshenglu import HESHENGLU_PROJECT as P, HESHENGLU_TARGET as T

    r = fee_engine.compute_multi(P["units"], tax_mode="一般计税", region="在市区",
                                 tax_rate_override=9.0,
                                 measure_override=P["措施费覆盖"], standard="2017")
    p = export_standard(r, str(tmp_path / "合盛路成果书.xlsx"))
    wb = load_workbook(p)
    assert wb.sheetnames == list(SHEETS)

    _, rows = _rows(wb["表-08清单汇总"])
    data, total = [r for r in rows if r.get("source") in ENUM], _total_row(rows)
    units = [x for x in data if x["单位工程"] in ("市政建筑", "建筑", "市政安装")]
    assert len(units) == 3                                 # 三专业一专业一行
    for row in units:
        assert row["未归属差额"] == pytest.approx(0.0), row
        parts = (row["分部分项"] + row["材料价差"] + row["管理费与利润"] +
                 row["措施项目"] + row["其他项目"] + row["规费"] + row["未归属差额"])
        assert parts == pytest.approx(row["税前工程造价"])
    # 小计行与调整行也必须自己加得平
    for row in data:
        parts = (row["分部分项"] + row["材料价差"] + row["管理费与利润"] +
                 row["措施项目"] + row["其他项目"] + row["规费"] + row["未归属差额"])
        assert parts == pytest.approx(row["税前工程造价"]), row
    assert total["税前工程造价"] == pytest.approx(T["税前"])
    assert total["税金"] == pytest.approx(T["税金"])
    assert total["合计"] == pytest.approx(T["工程总造价"])
    assert total["未归属差额"] == pytest.approx(0.0)

    # 措施费覆盖差额在表-11 显式出现（-18,708.75），合计对齐项目级总价措施费
    _, mrows = _rows(wb["表-11措施"])
    mdata, mtotal = mrows[:-1], mrows[-1]
    cover = [x for x in mdata if "覆盖" in x["项目名称"]]
    assert len(cover) == 1
    unit_measures = round(sum(float(u["总价措施费"]) for u in r["分专业"]), 2)
    assert cover[0]["合价"] == pytest.approx(round(P["措施费覆盖"] - unit_measures, 2))
    assert cover[0]["source"] == "copied_from_source"
    assert mtotal["合价"] == pytest.approx(T["措施费"])

    _, trows = _rows(wb["表-13税金"])
    assert trows[0]["税金"] == pytest.approx(T["税金"])
    assert trows[0]["合计"] == pytest.approx(T["工程总造价"])


def test_cross_unit_gap_is_visible_not_smoothed(tmp_path):
    """fix 第 2 轮：分专业之和 ≠ 项目级合计时，差额必须自己在表上占一行。

    上一轮的分专业残差只保证「每行内部自平」，跨行汇总仍不平：三专业税前之和
    9,435,116.90 vs 合计行 9,416,408.15，差 18,708.75（措施费源表覆盖）。
    若四行残差全写 0，这个差在表上无处可见 = 换个位置的假平衡。
    """
    from tools.engine import fee_engine
    from openpyxl import load_workbook
    from tools.engine.cost_report import export_standard
    from tests.fixtures_heshenglu import HESHENGLU_PROJECT as P, HESHENGLU_TARGET as T

    r = fee_engine.compute_multi(P["units"], tax_mode="一般计税", region="在市区",
                                 tax_rate_override=9.0,
                                 measure_override=P["措施费覆盖"], standard="2017")
    wb = load_workbook(export_standard(r, str(tmp_path / "跨行差额.xlsx")))
    _, rows = _rows(wb["表-08清单汇总"])
    units = [x for x in rows if x["单位工程"] in ("市政建筑", "建筑", "市政安装")]
    subtotal = [x for x in rows if str(x["单位工程"]).startswith("分专业明细合计")][0]
    adj = [x for x in rows if "调整" in str(x["单位工程"])]
    total = _total_row(rows)

    assert len(units) == 3 and len(adj) == 1
    unit_sum = round(sum(x["税前工程造价"] for x in units), 2)
    assert unit_sum == pytest.approx(9435116.90)
    assert subtotal["税前工程造价"] == pytest.approx(unit_sum)
    assert total["税前工程造价"] == pytest.approx(T["税前"])

    # 事实本身：两个数不相等，差额 18,708.75 —— 不抹平、不摊进任何列
    gap = round(unit_sum - total["税前工程造价"], 2)
    assert gap == pytest.approx(18708.75)
    assert gap != pytest.approx(0.0)

    # 差额自成一行，且写清来源（源表 115,821.65 vs 引擎 134,530.40）
    assert adj[0]["税前工程造价"] == pytest.approx(-18708.75)
    assert adj[0]["措施项目"] == pytest.approx(-18708.75)
    assert adj[0]["source"] == "copied_from_source"
    label = str(adj[0]["单位工程"])
    assert "115,821.65" in label and "134,530.40" in label

    # 小计 + 调整 = 合计，按列对得上
    assert round(subtotal["措施项目"] + adj[0]["措施项目"], 2) == \
        pytest.approx(total["措施项目"])
    assert round(subtotal["税前工程造价"] + adj[0]["税前工程造价"], 2) == \
        pytest.approx(total["税前工程造价"])


def test_existing_export_still_works(tmp_path):
    """回归护栏：新增 export_standard 不许动坏既有 export()。"""
    from openpyxl import load_workbook
    from tools.engine.cost_report import export
    p = export({}, str(tmp_path / "旧报表.xlsx"))
    wb = load_workbook(p)
    assert wb.sheetnames == ["造价汇总"]
    assert "source" not in [c.value for c in wb["造价汇总"][2]]


# ============================================================ 终审补修（问题 1）
# `_std_merge` 对未知 source 静默降级成 computed
#
# 实测旧行为（2026-12-03，./.venv/Scripts/python.exe 3.12.15）：
#     _std_merge(["unknown_third_value"]) -> "computed"
# 后果：将来 provenance 新增第三种取值（estimated / manual / …）时，成果书会把它
# **静默标成「引擎算得」**。这不是说谎（没人改过那个值），但确实说了错话——
# 正是项目纪律里最忌讳的那一类。裁定做法 c：原样透传 + 表脚可见。


def test_std_merge_passes_unknown_source_through():
    """未知 source 必须原样透传，不许被吞成 computed。"""
    from tools.engine.cost_report import _std_merge

    assert _std_merge(["unknown_third_value"]) == "unknown_third_value"
    assert _std_merge(["estimated"]) == "estimated"
    # 大小写也照原样，实现不替调用方做归一（归一=换词=又一个口径）
    assert _std_merge(["Manual"]) == "Manual"


def test_std_merge_known_values_unchanged():
    """透传不许把两个既有取值的口径改坏。"""
    from tools.engine.cost_report import _std_merge

    assert _std_merge(["computed", "computed"]) == "computed"
    assert _std_merge(["computed", "copied_from_source"]) == "copied_from_source"
    assert _std_merge(["copied_from_source"]) == "copied_from_source"
    # 没有任何输入 = 未标来源，沿用「不凭空指控」的既有约定（与 _std_amount 一致）
    assert _std_merge([]) == "computed"
    assert _std_merge([None, ""]) == "computed"


def test_std_merge_unknown_mixed_with_known_keeps_both_facts():
    """未知值与已知值混在一行时，两种事实都要留在列里。"""
    from tools.engine.cost_report import _std_merge

    got = _std_merge(["computed", "estimated"])
    assert got != "computed", "混合行被洗成了「引擎算得」：%r" % (got,)
    assert "estimated" in got

    got = _std_merge(["copied_from_source", "estimated"])
    assert "copied_from_source" in got and "estimated" in got


def test_third_source_value_is_visible_in_row_and_footnote(tmp_path):
    """透传之后必须**可见**：行里原样保留，表脚给一句核验说明。

    透传最大的风险是「看得见但没人看」——一行 estimated 混在几十行 computed 里，
    没人会逐行比对。所以只要出现非枚举取值，该表末行补一句表脚。
    """
    from openpyxl import load_workbook

    from tools.engine.cost_report import export_standard

    result = {"清单明细": [
        {"清单编码": "A1", "清单名称": "引擎算得项", "单位": "m2", "工程量": 1.0,
         "综合单价": 10.0, "合价": 10.0, "source": "computed"},
        {"清单编码": "A2", "清单名称": "估算项", "单位": "m2", "工程量": 1.0,
         "综合单价": 20.0, "合价": 20.0, "source": "estimated"},
    ]}
    p = export_standard(result, str(tmp_path / "第三取值.xlsx"))
    wb = load_workbook(p)
    for name in ("表-04分部分项", "表-09综合单价"):
        _, rows = _rows(wb[name])
        # 1) 数据行原样保留那个取值（不许洗成 computed）
        assert [r["source"] for r in rows[:2]] == ["computed", "estimated"], name
        # 2) 合计行仍在、仍是「合计」，且不是末行（表脚在它后面）
        assert rows[-2]["source"] == "合计", name
        # 3) 末行是表脚说明：点名两个合法取值，让人去核验来源
        text = " ".join(str(v) for v in rows[-1].values() if v not in (None, ""))
        assert "computed" in text and "copied_from_source" in text, (name, text)
        assert "核验" in text or "核实" in text, (name, text)


def test_no_footnote_when_all_sources_are_enum(tmp_path):
    """只有两个合法取值时不许出现**来源核验表脚**（表-03/12 自带的口径表脚不算）。

    口径表脚（与表-08/表-13 的关系）首列写「注」、``source`` 留空，且不提
    「非 computed/copied_from_source 的取值」；来源核验表脚则必须点名第三个取值。
    """
    wb = _wb(tmp_path=tmp_path)
    for name in SOURCE_SHEETS:
        header, rows = _rows(wb[name])
        assert [r for r in rows if r.get("source") == "合计"], name
        for r in rows:
            if _is_note_row(r, header):
                text = " ".join(str(v) for v in r.values() if v not in (None, ""))
                assert "非 computed/copied_from_source" not in text, (name, text)


def test_cost_report_imports_source_enum_from_provenance():
    """source 的取值定义只能有一个事实源（provenance），本模块不许自己再写一遍。"""
    import inspect
    import re

    from tools.engine import cost_report, provenance

    assert cost_report.COMPUTED == provenance.COMPUTED
    assert cost_report.COPIED == provenance.COPIED
    assert tuple(cost_report.SOURCES) == tuple(provenance.SOURCES)
    # 真正的护栏：模块里不许再有字面量赋值（字符串相等不足以证明「同一个事实源」）
    src = inspect.getsource(cost_report)
    for name in ("COMPUTED", "COPIED", "SOURCES"):
        literal = re.search(r"^\s*%s\s*=\s*[\"']" % name, src, re.M)
        assert literal is None, "cost_report 又自己写了 %s 的字面量：%r" % (
            name, literal.group(0) if literal else "")


# ============================================================ 表-08 分专业税金分摊
# 现象（2026-12-03 实测）：compute_multi 只在**项目级**计税，分专业行 税金/合计 空白，
# 甲方看分专业造价时是「有税前、没税、没合计」。
# 口径（lead 裁定，不许自己换算法）：
#     某专业税金 = 项目级税金 × (该专业税前 / 各专业税前之和)
# 且表脚必须写明「分摊，非各专业独立计税」——否则这组数字看起来就是独立计税结果。


def _heshenglu_result():
    from tools.engine import fee_engine
    from tests.fixtures_heshenglu import HESHENGLU_PROJECT as P
    return fee_engine.compute_multi(
        P["units"], tax_mode="一般计税", region="在市区", tax_rate_override=9.0,
        measure_override=P["措施费覆盖"], standard="2017")


def _total_row(rows):
    """合计行按 ``source == 合计`` 取，不按「最后一行」取：表脚注行排在它后面。"""
    return [r for r in rows if r.get("source") == "合计"][-1]


def _footnotes(rows):
    """表脚注行：首列写「注」，且不属于任何来源枚举（``source`` 留空）。"""
    return [r for r in rows if str(r.get("序号") or "") == "注"]


def test_heshenglu_unit_rows_carry_allocated_tax(tmp_path):
    """三专业真数据：分专业行必须带税金与合计，且税金之和 == 项目级税金。"""
    from openpyxl import load_workbook
    from tools.engine.cost_report import export_standard

    wb = load_workbook(export_standard(_heshenglu_result(),
                                       str(tmp_path / "分摊税金.xlsx")))
    _, rows = _rows(wb["表-08清单汇总"])
    units = [r for r in rows if r["单位工程"] in ("市政建筑", "建筑", "市政安装")]
    assert len(units) == 3

    for r in units:
        assert r["税金"] not in (None, ""), r
        assert r["合计"] not in (None, ""), r
        # 行内自洽：合计 = 税前 + 分摊税金（不是另算一个数）
        assert float(r["合计"]) == pytest.approx(
            float(r["税前工程造价"]) + float(r["税金"]), abs=0.005)

    # 手算值（Decimal 按占比分摊、0.01 四舍五入）：683,454.88 / 93,360.98 / 70,660.87
    assert [float(r["税金"]) for r in units] == pytest.approx(
        [683454.88, 93360.98, 70660.87], abs=0.01)
    assert [float(r["合计"]) for r in units] == pytest.approx(
        [8292485.87, 1132766.21, 857341.55], abs=0.01)
    # 硬约束：Σ专业税金 == 项目级税金（容差 0.02）
    assert round(sum(float(r["税金"]) for r in units), 2) == pytest.approx(
        847476.73, abs=0.02)

    # 分摊税率列：分摊税金÷该专业税前，不是照抄 9%（分母是各专业税前之和）
    for r in units:
        assert r["分摊税率%"] not in (None, ""), r
        assert float(r["分摊税率%"]) == pytest.approx(
            float(r["税金"]) / float(r["税前工程造价"]) * 100, abs=0.01)
    assert float(units[0]["分摊税率%"]) == pytest.approx(8.98, abs=0.01)

    # 本例尾差为 0.00：不许无中生有写「分摊尾差调整」
    assert all(r["备注"] in (None, "") for r in units), [r["备注"] for r in units]


def test_table08_footnote_declares_allocation_not_independent_tax(tmp_path):
    """表脚一句话必须把「分摊」说死，并给出分摊税率口径。"""
    from openpyxl import load_workbook
    from tools.engine.cost_report import export_standard

    wb = load_workbook(export_standard(_heshenglu_result(),
                                       str(tmp_path / "分摊表脚.xlsx")))
    _, rows = _rows(wb["表-08清单汇总"])
    notes = _footnotes(rows)
    assert notes, "表-08 缺分摊表脚：分专业税金会被读成独立计税结果"
    text = " ".join(str(v) for r in notes for v in r.values() if v not in (None, ""))
    assert "分专业税金按税前工程造价占比分摊" in text
    assert "非各专业独立计税" in text
    assert "以项目级合计为准" in text
    assert "分摊税率" in text and "9%" in text


def test_allocate_tax_false_keeps_blank_unit_tax(tmp_path):
    """``allocate_tax=False`` 与改动前完全一致：没有税、没有合计、没有新列、没有表脚。"""
    from openpyxl import load_workbook
    from tools.engine.cost_report import export_standard

    r = _heshenglu_result()
    wb = load_workbook(export_standard(r, str(tmp_path / "关闭分摊.xlsx"),
                                       allocate_tax=False))
    header, rows = _rows(wb["表-08清单汇总"])
    assert header == ["序号", "单位工程", "清单项数", "分部分项", "材料价差",
                      "管理费与利润", "措施项目", "其他项目", "规费", "未归属差额",
                      "税前工程造价", "税金", "合计", "含源表依赖", "source"]
    units = [x for x in rows if x["单位工程"] in ("市政建筑", "建筑", "市政安装")]
    assert len(units) == 3
    for x in units:
        # 空单元格 openpyxl 读回来是 None——「没分摊」与「分摊为 0」都必须是空白
        assert x["税金"] in (None, "") and x["合计"] in (None, ""), x
    assert not _footnotes(rows)
    total = _total_row(rows)
    assert float(total["税金"]) == pytest.approx(847476.73)
    assert float(total["合计"]) == pytest.approx(10263884.88)


def test_unit_tax_rounding_tail_is_explicit_on_last_unit(tmp_path):
    """尾差不许靠浮点数自己凑：整笔落在最后一个有税前造价的专业，并写明「分摊尾差调整」。"""
    from openpyxl import load_workbook
    from tools.engine.cost_report import export_standard

    result = {
        "分专业": [
            {"单位工程": "A", "分部分项": 100.00, "税前工程造价": 100.00},
            {"单位工程": "B", "分部分项": 100.00, "税前工程造价": 100.00},
            {"单位工程": "C", "分部分项": 100.00, "税前工程造价": 100.00},
        ],
        "税前工程造价": 300.00, "税金": 100.00, "费用合计": 400.00,
    }
    wb = load_workbook(export_standard(result, str(tmp_path / "尾差.xlsx")))
    _, rows = _rows(wb["表-08清单汇总"])
    units = [x for x in rows if x["单位工程"] in ("A", "B", "C")]
    # 占比 1/3、税金 100.00 → 33.33 / 33.33 / 33.33 之和 99.99，尾差 0.01 落在 C
    assert [float(x["税金"]) for x in units] == pytest.approx(
        [33.33, 33.33, 33.34], abs=0.005)
    assert round(sum(float(x["税金"]) for x in units), 2) == pytest.approx(100.00)
    assert [x["备注"] for x in units] == [None, None, "分摊尾差调整"]
    assert [float(x["合计"]) for x in units] == pytest.approx(
        [133.33, 133.33, 133.34], abs=0.005)


def test_no_project_tax_leaves_unit_rows_blank(tmp_path):
    """项目级没税金（缺源不出数）时不许凭空分摊，也不许加表脚。"""
    from openpyxl import load_workbook
    from tools.engine.cost_report import export_standard

    result = {"分专业": [{"单位工程": "A", "分部分项": 100.00, "税前工程造价": 100.00},
                         {"单位工程": "B", "分部分项": 50.00, "税前工程造价": 50.00}]}
    wb = load_workbook(export_standard(result, str(tmp_path / "无税金.xlsx")))
    _, rows = _rows(wb["表-08清单汇总"])
    for x in [x for x in rows if x["单位工程"] in ("A", "B")]:
        assert x["税金"] in (None, "") and x["合计"] in (None, ""), x
    assert not _footnotes(rows)


def test_existing_unit_tax_is_not_overwritten_by_allocation(tmp_path):
    """专业行本来就有税金（真实独立计税结果）时，分摊不许覆盖它——也不许只补一半。"""
    from openpyxl import load_workbook
    from tools.engine.cost_report import export_standard

    result = {
        "分专业": [
            {"单位工程": "A", "分部分项": 100.00, "税前工程造价": 100.00},
            {"单位工程": "B", "分部分项": 200.00, "税前工程造价": 200.00,
             "税金": 18.00, "合计": 218.00},
        ],
        "税前工程造价": 300.00, "税金": 27.00, "费用合计": 327.00,
    }
    wb = load_workbook(export_standard(result, str(tmp_path / "已有专业税.xlsx")))
    _, rows = _rows(wb["表-08清单汇总"])
    by = {x["单位工程"]: x for x in rows if x["单位工程"] in ("A", "B")}
    assert by["A"]["税金"] in (None, "") and by["A"]["合计"] in (None, ""), by["A"]
    assert float(by["B"]["税金"]) == pytest.approx(18.00)
    assert float(by["B"]["合计"]) == pytest.approx(218.00)
    assert not _footnotes(rows)
