# -*- coding: utf-8 -*-
"""表-07 人工材料机械汇总（2026-12-03 补表，先红后绿）。

口径（brief 给定，不许自创）：

1. **sheet 顺序**：``表-01 → 表-02 → 表-03 → 表-04 → 表-05 → 表-06 → 表-07 →
   表-08 → 表-09 → 表-10 → 表-11 → 表-12 → 表-13``。表-07 在表-06 之后、表-08 之前
   （表-01/02/05/06/10 于 2026-12-03 补齐，本文件只钉表-07 的内容，sheet 清单用来
   确认顺序没被打乱）。
2. **聚合键** = ``人材机名称 + 单位 + 类别``；``汇总数量 = Σ(定额量 × 消耗量)``；
   ``汇总金额 = Σ(汇总数量 × 单价)``；**单价取消耗量库 ``单价``，不由本模块自算**。
3. **按类别分段**（人工 / 材料 / 机械），段内按合价降序，每段小计，全表总计；
   小计与总计行的 ``source`` 写 ``合计``（下游按 source 过滤数据行不会重复加）。
4. **没有定额编号就没有表**：``清单明细`` 里没有定额编号时写「无清单明细，无法汇总」，
   金额列一律 ``NO_AMOUNT``——不写 0.00（0.00 是「算出来是零」，不是「没法算」）。
5. **未计价主材（类别 4/5）不入本表**：它们是占位单价（12.75），既不在定额基价里，
   也不进分部分项；混进来就是把假钱加进人材机合计。
6. **跨册同号必须锁定一册**：``3-3-23`` 在房建 2017 与市政 2017 都有，基价不同
   （4,770.00 / 3,060.00）；本表用「清单明细的基价」反查该用哪一册，不许两册相加。
7. **与分部分项的关系写在表脚**：人材机是直接费，分部分项含管理费与利润，
   两表**不要求相等**，但差额与占比必须实测写出来。

期望数字全部手算可得（见测试内注释），不从实现回读。
"""
from __future__ import annotations

import sqlite3

import pytest

from tests.fixtures_report import DEMO_RESULT

T07 = "表-07人工材料机械汇总"

#: 江西标准成果书的 13 张表（顺序即 sheet 顺序；表-01/02/05/06/10 于 2026-12-03 补入）
SHEETS = ("表-01封面", "表-02总说明",
          "表-03单项工程汇总", "表-04分部分项", "表-05措施项目汇总", "表-06其他项目",
          T07, "表-08清单汇总", "表-09综合单价", "表-10主要材料",
          "表-11措施", "表-12规费税金", "表-13税金")

#: 表-07 列头（``source`` 必须是最后一列，与其余各表同纪律）
COLS = ["序号", "类别", "名称", "规格型号", "单位", "数量", "单价", "合价",
        "备注", "source"]

BOOK_FJ = "江西2017序列定额 / 江西省房屋建筑与装饰工程消耗量定额及统一基价表(2017)"
BOOK_SZ = "江西2017序列定额 / 江西省市政工程消耗量定额及统一基价表(2017)"

# ---------------------------------------------------------------------------
# 夹具库：三子目、五个人材机、一条人工补价、一条未计价主材、一处跨册同号
#
#   1-1 人工挖土方 (100m3)  基价 = 78×3.0 + 5.5×2.0 + 12×1.5       = 263.00
#   1-2 回填土方   (100m3)  基价 = 78×2.0 + 4.0×5.0 + 12×1.0       = 188.00
#   3-3-23 矩形梁  (10m3)   房建：78×1.0 + 460×10.2               = 4,770.00
#                           市政：           300×10.2            = 3,060.00
#
# 清单明细给的定额量：1-1 → 2.5、1-2 → 1.0、3-3-23 → 1.2
#
#   综合工日   3.0×2.5 + 2.0×1.0 + 1.0×1.2 = 10.7 工日 × 78.00 = 834.60
#   混凝土C30              10.2×1.2 = 12.24 m3 × 460.00 = 5,630.40
#   镀锌铁丝   2.0×2.5 = 5.0 kg × 5.50 = 27.50
#   水         5.0×1.0 = 5.0 m3 × 5.00（补价）= 25.00
#   电动夯实机 1.5×2.5 + 1.0×1.0 = 4.75 台班 × 12.00 = 57.00
#   ---------------------------------------------------------------
#   人工小计 834.60 / 材料小计 5,682.90 / 机械小计 57.00 / 总计 6,574.50
#
#   定额单价口径的基价合计 = 263×2.5 + 188×1.0 + 4770×1.2 = 6,569.50
#   差 5.00 = 水按补价 5.00 替换定额价 4.00（5.0 m3 × 1.00）
# ---------------------------------------------------------------------------

FIXTURE_CONSUM = [
    (BOOK_FJ, "1-1", "人工挖土方", "100m3", 263.00, "10001", "综合工日", "工日", 78.00, 3.0, "1"),
    (BOOK_FJ, "1-1", "人工挖土方", "100m3", 263.00, "20001", "镀锌铁丝", "kg", 5.50, 2.0, "2"),
    (BOOK_FJ, "1-1", "人工挖土方", "100m3", 263.00, "30001", "电动夯实机", "台班", 12.00, 1.5, "3"),
    # 未计价主材：占位单价 12.75，不计入基价（真实库同此口径，实测基价=Σ类别1/2/3）
    (BOOK_FJ, "1-1", "人工挖土方", "100m3", 263.00, "50001", "主材占位", "根", 12.75, 1.0, "5"),
    (BOOK_FJ, "1-2", "回填土方", "100m3", 188.00, "10001", "综合工日", "工日", 78.00, 2.0, "1"),
    (BOOK_FJ, "1-2", "回填土方", "100m3", 188.00, "20002", "水", "m3", 4.00, 5.0, "2"),
    (BOOK_FJ, "1-2", "回填土方", "100m3", 188.00, "30001", "电动夯实机", "台班", 12.00, 1.0, "3"),
    (BOOK_FJ, "3-3-23", "现浇混凝土矩形梁", "10m3", 4770.00, "10001", "综合工日", "工日", 78.00, 1.0, "1"),
    (BOOK_FJ, "3-3-23", "现浇混凝土矩形梁", "10m3", 4770.00, "20003", "现浇混凝土 C30", "m3", 460.00, 10.2, "2"),
    (BOOK_SZ, "3-3-23", "现浇混凝土矩形梁", "10m3", 3060.00, "20003", "现浇混凝土 C30", "m3", 300.00, 10.2, "2"),
]

#: 人工补价：含税 5.65 ÷ (1+13%) = 5.00（除税价），与定额价 4.00 不同，便于验证「真的换了价」
FIXTURE_MANUAL = [("水", "m3", 5.65, 13.0, "2026-11 期信息价", "2026-11-20")]


def _make_db(path):
    """按 quota_consum_full 的真实字段建夹具库（列名与顺序与真库一致）。"""
    con = sqlite3.connect(str(path))
    con.execute("""CREATE TABLE quota_consum_full(
        册 TEXT, 子目编号 TEXT, 子目名称 TEXT, 子目单位 TEXT, 基价 REAL,
        人材机编号 TEXT, 人材机名称 TEXT, 人材机单位 TEXT, 单价 REAL,
        消耗量 REAL, 类别 TEXT)""")
    con.executemany("INSERT INTO quota_consum_full VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                    FIXTURE_CONSUM)
    con.execute("""CREATE TABLE material_price_manual(
        材料 TEXT, 单位 TEXT, 含税价 REAL, 税率 REAL, 来源 TEXT, 询价日期 TEXT,
        PRIMARY KEY (材料, 单位))""")
    con.executemany("INSERT INTO material_price_manual VALUES (?,?,?,?,?,?)",
                    FIXTURE_MANUAL)
    con.commit()
    con.close()
    return str(path)


def _bills():
    """清单明细：带定额编号 + 定额量 + 基价（assemble 的产出形态）。"""
    return [
        {"清单": "人工挖土方", "定额编号": "1-1", "定额量": 2.5, "基价": 263.00,
         "人工费": 234.00, "材料费": 11.00, "机械费": 18.00, "合价": 657.50,
         "状态": "OK"},
        {"清单": "回填土方", "定额编号": "1-2", "定额量": 1.0, "基价": 188.00,
         "人工费": 156.00, "材料费": 20.00, "机械费": 12.00, "合价": 188.00,
         "状态": "OK"},
        {"清单": "现浇混凝土矩形梁", "定额编号": "3-3-23", "定额量": 1.2, "基价": 4770.00,
         "人工费": 78.00, "材料费": 4692.00, "机械费": 0.0, "合价": 5724.00,
         "状态": "OK"},
    ]


def _result(bills=None, **extra):
    r = {"工程名称": "表07夹具工程", "计税方式": "一般计税",
         "清单明细": _bills() if bills is None else bills,
         "分部分项": {"金额": 8000.00, "source": "computed"},
         "税前造价": {"金额": 9000.00, "source": "computed"},
         "税金": {"计税基数": 9000.00, "税率%": 9.0, "税金": 810.00,
                  "合计": 9810.00, "source": "computed"},
         "工程总造价": {"金额": 9810.00, "source": "computed"}}
    r.update(extra)
    return r


def _wb(result, tmp_path, db_path, name="成果书.xlsx"):
    from openpyxl import load_workbook
    from tools.engine.cost_report import export_standard
    p = export_standard(result, str(tmp_path / name), resource_db=db_path)
    return load_workbook(p)


def _rows(ws):
    header = [c.value for c in ws[1]]
    return header, [dict(zip(header, r, strict=False))
                    for r in ws.iter_rows(min_row=2, values_only=True)]


def _data(rows):
    """数据行：排除小计/总计/表脚。"""
    return [r for r in rows if isinstance(r.get("序号"), int)]


def _subtotals(rows):
    return [r for r in rows if str(r.get("序号") or "").strip() == "小计"]


def _grand(rows):
    hits = [r for r in rows if r.get("source") == "合计" and str(r.get("序号")) == "合计"]
    return hits[-1]


def _notes(rows):
    return [r for r in rows if str(r.get("序号") or "").strip() == "注"]


# ============================================================ sheet 顺序

def test_table07_sheet_order(tmp_path):
    """表-07 在表-04 之后、表-08 之前（03 → 04 → 07 → 08 → 09 → 11 → 12 → 13）。"""
    wb = _wb(_result(), tmp_path, _make_db(tmp_path / "f.sqlite"))
    assert tuple(wb.sheetnames) == SHEETS
    names = wb.sheetnames
    assert (names.index("表-04分部分项") < names.index(T07) < names.index("表-08清单汇总"))


# ============================================================ 列头

def test_table07_header_and_source_last(tmp_path):
    wb = _wb(_result(), tmp_path, _make_db(tmp_path / "f.sqlite"))
    header, _ = _rows(wb[T07])
    assert header == COLS
    assert header[-1] == "source"
    assert header.count("source") == 1


# ============================================================ 三个子目手工核对

def test_three_subitems_quantity_chain():
    """抽 3 个子目核对：定额量 × 消耗量 = 该子目贡献数量；Σ = 汇总数量。"""
    from tools.engine.resource_summary import summarize

    r = summarize(_bills(), db=_tmp_db())
    trace = r["trace"]

    def contributions(code, name):
        return [t for t in trace if t["定额编号"] == code and t["名称"] == name]

    # 子目 1-1：综合工日 3.0 × 2.5 = 7.5
    c = contributions("1-1", "综合工日")
    assert len(c) == 1
    assert c[0]["消耗量"] == pytest.approx(3.0)
    assert c[0]["定额量"] == pytest.approx(2.5)
    assert c[0]["数量"] == pytest.approx(7.5)

    # 子目 1-2：镀锌…无；取电动夯实机 1.0 × 1.0 = 1.0
    c = contributions("1-2", "电动夯实机")
    assert c[0]["数量"] == pytest.approx(1.0)

    # 子目 3-3-23：现浇混凝土 C30 10.2 × 1.2 = 12.24
    c = contributions("3-3-23", "现浇混凝土 C30")
    assert c[0]["数量"] == pytest.approx(12.24)

    # 汇总数量 = 三个子目贡献之和
    items = {x["名称"]: x for x in r["items"]}
    assert items["综合工日"]["数量"] == pytest.approx(7.5 + 2.0 + 1.2)
    assert items["电动夯实机"]["数量"] == pytest.approx(1.5 * 2.5 + 1.0)
    assert items["现浇混凝土 C30"]["数量"] == pytest.approx(12.24)


_TMPDB = {}


def _tmp_db():
    """模块级夹具库（只建一次，避免重复建表开销）。"""
    if "p" not in _TMPDB:
        import tempfile
        d = tempfile.mkdtemp(prefix="t07_")
        _TMPDB["p"] = _make_db(__import__("os").path.join(d, "f.sqlite"))
    return _TMPDB["p"]


# ============================================================ 分组 / 小计 / 总计

def test_table07_groups_subtotals_and_grand_total(tmp_path):
    wb = _wb(_result(), tmp_path, _make_db(tmp_path / "f.sqlite"))
    _, rows = _rows(wb[T07])

    cats = [r["类别"] for r in _data(rows)]
    assert cats == ["人工", "材料", "材料", "材料", "机械"]

    subs = _subtotals(rows)
    assert [s["类别"] for s in subs] == ["人工", "材料", "机械"]
    assert subs[0]["合价"] == pytest.approx(834.60)
    assert subs[1]["合价"] == pytest.approx(5630.40 + 27.50 + 25.00)
    assert subs[2]["合价"] == pytest.approx(57.00)

    grand = _grand(rows)
    assert grand["合价"] == pytest.approx(834.60 + 5682.90 + 57.00)
    # 总计 = 各段小计之和 = 数据行之和（三条路径必须一致）
    assert grand["合价"] == pytest.approx(sum(s["合价"] for s in subs))
    assert grand["合价"] == pytest.approx(sum(r["合价"] for r in _data(rows)))


def test_table07_sorted_desc_within_group(tmp_path):
    wb = _wb(_result(), tmp_path, _make_db(tmp_path / "f.sqlite"))
    _, rows = _rows(wb[T07])
    mat = [r["合价"] for r in _data(rows) if r["类别"] == "材料"]
    assert mat == sorted(mat, reverse=True)


def test_table07_unit_price_taken_from_library(tmp_path):
    """单价必须在库里原样找得到，不由本模块算（综合工日 78.00，不是合价÷数量凑的）。"""
    wb = _wb(_result(), tmp_path, _make_db(tmp_path / "f.sqlite"))
    _, rows = _rows(wb[T07])
    item = {r["名称"]: r for r in _data(rows)}["综合工日"]
    assert item["单位"] == "工日"
    assert item["单价"] == pytest.approx(78.00)
    assert item["数量"] == pytest.approx(10.7)
    assert item["合价"] == pytest.approx(834.60)
    assert item["source"] == "computed"


def test_table07_copied_from_source_when_manual_price(tmp_path):
    """人工补价表有该材料 → source=copied_from_source，备注写清补价来源与换算。"""
    wb = _wb(_result(), tmp_path, _make_db(tmp_path / "f.sqlite"))
    _, rows = _rows(wb[T07])
    water = {r["名称"]: r for r in _data(rows)}["水"]
    assert water["source"] == "copied_from_source"
    assert water["单价"] == pytest.approx(5.00)          # 5.65 ÷ 1.13
    assert water["数量"] == pytest.approx(5.0)
    assert water["合价"] == pytest.approx(25.00)
    note = str(water["备注"])
    assert "人工补价" in note
    assert "2026-11 期信息价" in note


# ============================================================ 未计价主材

def test_unpriced_main_material_excluded_and_disclosed(tmp_path):
    """类别 5（未计价主材，占位单价 12.75）不进本表，但表脚要说有多少行被排除。"""
    wb = _wb(_result(), tmp_path, _make_db(tmp_path / "f.sqlite"))
    _, rows = _rows(wb[T07])
    assert "主材占位" not in {r["名称"] for r in _data(rows)}
    text = "".join(str(n.get("名称") or "") for n in _notes(rows))
    assert "未计价" in text
    assert "1" in text


# ============================================================ 与分部分项的关系

def test_table07_note_reconciles_with_fenbufenxiang(tmp_path):
    """表脚必须写出实测差额与占比：分部分项 8,000.00 − 人材机 6,574.50 = 1,425.50（17.82%）。"""
    wb = _wb(_result(), tmp_path, _make_db(tmp_path / "f.sqlite"))
    _, rows = _rows(wb[T07])
    text = "".join(str(n.get("名称") or "") for n in _notes(rows))
    assert "1,425.50" in text
    assert "17.82%" in text
    assert "6,574.50" in text
    assert "8,000.00" in text
    # 管理费与利润是差额的唯一来源时也要点明，不许让读者猜「是不是漏算了」
    assert "管理费" in text


def test_table07_note_states_manual_price_effect_on_direct_cost(tmp_path):
    """补价替换会让本表总计 ≠ Σ(基价×定额量)：差 5.00，必须在表脚说明。"""
    wb = _wb(_result(), tmp_path, _make_db(tmp_path / "f.sqlite"))
    _, rows = _rows(wb[T07])
    text = "".join(str(n.get("名称") or "") for n in _notes(rows))
    assert "6,569.50" in text          # 定额单价口径的基价合计
    assert "5.00" in text              # 差额


# ============================================================ 缺数据的两条路

def test_no_quota_code_writes_cannot_summarize(tmp_path):
    """清单明细没有定额编号（多专业汇总结果）→ 写「无清单明细，无法汇总」，不给空表也不给假数。"""
    bills = [{"清单": "挖沟槽土方", "合价": 2238.00, "状态": "OK"},
             {"清单": "基础垫层", "合价": 4602.00, "状态": "OK"}]
    wb = _wb(_result(bills=bills), tmp_path, _make_db(tmp_path / "f.sqlite"))
    header, rows = _rows(wb[T07])
    assert header == COLS
    text = " ".join(str(r.get("名称") or "") for r in rows)
    assert "无清单明细" in text
    assert "无法汇总" in text
    assert _data(rows) == []                       # 一行数据都不许编
    grand = [r for r in rows if r.get("source") == "合计"][-1]
    assert grand["合价"] == "—"                     # NO_AMOUNT
    assert grand["数量"] == "—"


def test_demo_result_without_quota_code_is_not_empty_table(tmp_path):
    """DEMO_RESULT（有清单、无定额编号）走同一条路：不是空表，是明确说不能汇总。"""
    wb = _wb(DEMO_RESULT, tmp_path, _make_db(tmp_path / "f.sqlite"))
    _, rows = _rows(wb[T07])
    assert len(rows) >= 2                          # 至少说明行 + 合计行
    assert any("无法汇总" in str(r.get("名称") or "") for r in rows)


def test_missing_quota_code_is_disclosed(tmp_path):
    """定额编号在库里查不到 → 不计入，但表脚必须点名哪个编号没查到。"""
    bills = _bills() + [{"清单": "未知子目", "定额编号": "9-9-9", "定额量": 1.0,
                         "基价": 100.00, "状态": "OK"}]
    wb = _wb(_result(bills=bills), tmp_path, _make_db(tmp_path / "f.sqlite"))
    _, rows = _rows(wb[T07])
    assert _grand(rows)["合价"] == pytest.approx(6574.50)   # 未命中不掺数
    text = "".join(str(n.get("名称") or "") for n in _notes(rows))
    assert "9-9-9" in text


def test_cross_book_same_code_uses_one_book(tmp_path):
    """3-3-23 跨两册：按清单明细的基价锁定房建册（460 元/m3），不许两册混加。"""
    from tools.engine.resource_summary import summarize
    r = summarize(_bills(), db=_make_db(tmp_path / "f.sqlite"))
    assert r["stats"]["锁册"]["3-3-23"] == BOOK_FJ
    conc = {x["名称"]: x for x in r["items"]}["现浇混凝土 C30"]
    assert conc["单价"] == pytest.approx(460.00)
    assert conc["合价"] == pytest.approx(5630.40)


# ============================================================ 真库集成

def test_table07_with_real_engine_result(tmp_path):
    """真跑 full_cost（真消耗量库）：表-07 出得来，合计 = 人材机三费之和。"""
    from tools.engine import full_cost
    from tools.engine.cost_report import export_standard
    from openpyxl import load_workbook

    project = {"专业": "建筑工程", "结构类型": "框架结构", "檐高": 45,
               "建筑面积": 8000, "层高": 4.2,
               "清单": [{"名称": "现浇混凝土矩形梁", "单位": "m3", "工程量": 12.5,
                         "定额": "FJ17-5-17"}]}
    r = full_cost.build(project, {"计税": "一般计税", "税率": 9})
    p = export_standard(r, str(tmp_path / "真库成果书.xlsx"))
    wb = load_workbook(p)
    assert tuple(wb.sheetnames) == SHEETS

    _, rows = _rows(wb[T07])
    data = _data(rows)
    assert data, "真库结果应当有逐条人材机：清单明细带定额编号 FJ17-5-17"
    assert {x["类别"] for x in data} <= {"人工", "材料", "机械"}
    grand = _grand(rows)
    assert grand["合价"] == pytest.approx(sum(x["合价"] for x in data), abs=0.05)
    # 三费自洽：本表合计应当等于 基价 × 定额量（定额单价口径，未换价时）
    line = r["清单明细"][0]
    assert grand["合价"] == pytest.approx(line["基价"] * line["定额量"], abs=0.05)
