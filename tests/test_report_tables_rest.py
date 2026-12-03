# -*- coding: utf-8 -*-
"""补最后 5 张表：表-01 封面 / 表-02 总说明 / 表-05 措施项目汇总 /
表-06 其他项目 / 表-10 主要材料 —— 让成果书成为完整的江西标准 13 表。

钉死的口径（brief 与既有八表纪律）：

1. **13 张 sheet，名字一字不改，顺序固定**：
   ``01封面 → 02总说明 → 03单项工程汇总 → 04分部分项 → 05措施项目汇总 →
   06其他项目 → 07人材机汇总 → 08清单汇总 → 09综合单价 → 10主要材料 →
   11措施 → 12规费税金 → 13税金``。
2. **表-05 必须两段分开**（用户明确强调过的口径）：单价措施段 + 组织措施段，
   各段小计，合计 = 两段之和 = ``措施项目合计``。
3. **表-06 五类分别列**，专业工程暂估价单独标「计税时扣除」。
4. **表-10 是表-07 材料段的前 N 条**（N 默认 30，可参数化），占比分母是材料小计，
   表脚必须写「非全部材料」——把「前 30 条」读成「全部材料」是最容易发生的事故。
5. **表-02 的第 4 条是这张表存在的意义**：凡 ``source=copied_from_source`` 的项，
   逐条列出「哪一项、多少金额、为什么引用源表」，不许藏在明细里。
6. **不许伪造**：取不到写 ``NO_AMOUNT`` / 「未提供」；**不许写死金额**——全部从
   ``result`` 取（``test_cover_follows_result_not_hardcoded`` 是这条的钉子）。

表-01 是封面页（无表头、无 source 列），其余四表沿用「最后一列 source、
最后一行合计」的既有纪律，故断言分两组：``SHEETS`` 判顺序，``SOURCE_SHEETS``
判列与合计行。
"""
from __future__ import annotations

import sqlite3

import pytest

from tests.fixtures_report import DEMO_RESULT

COVER = "表-01封面"
T02 = "表-02总说明"
T05 = "表-05措施项目汇总"
T06 = "表-06其他项目"
T10 = "表-10主要材料"

#: 13 张表（顺序即 sheet 顺序）
SHEETS = (COVER, T02,
          "表-03单项工程汇总", "表-04分部分项", T05, T06,
          "表-07人工材料机械汇总", "表-08清单汇总", "表-09综合单价", T10,
          "表-11措施", "表-12规费税金", "表-13税金")

#: 有表头、且最后一列必须是 source 的表（封面页不是数据表，单列一组断言）
SOURCE_SHEETS = tuple(n for n in SHEETS if n != COVER)

ENUM = ("computed", "copied_from_source")

#: DEMO_RESULT 的金额链（见 tests/fixtures_report.py）：
#: 分部分项 6,840.00 + 措施 4,200.00 + 其他项目 1,000.00 + 规费 1,500.00 = 13,540.00
#: 税金 9% = 1,218.60 → 工程总造价 14,758.60
DEMO_TOTAL = 14758.60
DEMO_TOTAL_UPPER = "壹万肆仟柒佰伍拾捌元陆角整"
DEMO_MEASURE_TOTAL = 4200.00

#: 表-06 的五类（顺序即成果书顺序）
OTHER_KINDS = ("暂列金额", "材料暂估价", "专业工程暂估价", "计日工", "总承包服务费")

#: 带明细的五类（合计 1,000.00，与 DEMO_RESULT["其他项目"]["金额"] 对齐）
OTHER_DETAIL = {
    "明细": [
        {"类别": "暂列金额", "名称": "不可预见费", "金额": 400.00,
         "计算式": "直接金额", "计税": True, "计税扣除": False, "备注": "发包人掌握"},
        {"类别": "材料暂估价", "名称": "钢材暂估", "金额": 100.00,
         "计算式": "直接金额", "计税": False, "计税扣除": False, "备注": "已含在综合单价"},
        {"类别": "专业工程暂估价", "名称": "弱电工程", "金额": 300.00,
         "计算式": "直接金额", "计税": True, "计税扣除": True, "备注": "计税基数中扣除"},
        {"类别": "计日工", "名称": "零星用工", "金额": 100.00,
         "计算式": "直接金额", "计税": True, "计税扣除": False, "备注": "按签证"},
        {"类别": "总承包服务费", "名称": "总包管理", "金额": 100.00,
         "计算式": "2000 × 5%", "计税": True, "计税扣除": False, "备注": ""},
    ],
    "合计": 1000.00, "参与计税部分": 900.00, "计税时扣除": 300.00,
}


# ---------------------------------------------------------------------------
# 夹具库：只为人材机/主要材料服务。一个子目、五条人材机。
#
#   1-1 人工挖土方（100m3），清单定额量 1.0 →
#     综合工日   3.0 工日 × 78.00 =   234.00（人工）
#     现浇混凝土 C30 10.2 m3 × 460.00 = 4,692.00（材料）
#     镀锌铁丝   2.0 kg   × 5.50  =    11.00（材料）
#     水         5.0 m3   × 4.00  =    20.00（材料）
#     电动夯实机 1.5 台班 × 12.00 =    18.00（机械）
#   材料小计 4,723.00；人工 234.00；机械 18.00；全表 4,975.00
#   占比：4,692.00/4,723.00 = 99.34%、11.00 → 0.23%、20.00 → 0.42%
# ---------------------------------------------------------------------------

BOOK_FJ = ("江西2017序列定额 / 江西省房屋建筑与装饰工程消耗量定额及统一基价表(2017)")

FIXTURE_CONSUM = [
    (BOOK_FJ, "1-1", "人工挖土方", "100m3", 4975.00, "10001", "综合工日", "工日", 78.00, 3.0, "1"),
    (BOOK_FJ, "1-1", "人工挖土方", "100m3", 4975.00, "20003", "现浇混凝土 C30", "m3", 460.00, 10.2, "2"),
    (BOOK_FJ, "1-1", "人工挖土方", "100m3", 4975.00, "20001", "镀锌铁丝", "kg", 5.50, 2.0, "2"),
    (BOOK_FJ, "1-1", "人工挖土方", "100m3", 4975.00, "20002", "水", "m3", 4.00, 5.0, "2"),
    (BOOK_FJ, "1-1", "人工挖土方", "100m3", 4975.00, "30001", "电动夯实机", "台班", 12.00, 1.5, "3"),
]


def _make_db(path):
    """建夹具库。可重复调用（同一 tmp_path 里连续 _wb 两次时不会撞表）。"""
    con = sqlite3.connect(str(path))
    con.execute("DROP TABLE IF EXISTS quota_consum_full")
    con.execute("""CREATE TABLE quota_consum_full(
        册 TEXT, 子目编号 TEXT, 子目名称 TEXT, 子目单位 TEXT, 基价 REAL,
        人材机编号 TEXT, 人材机名称 TEXT, 人材机单位 TEXT, 单价 REAL,
        消耗量 REAL, 类别 TEXT)""")
    con.executemany("INSERT INTO quota_consum_full VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                    FIXTURE_CONSUM)
    con.commit()
    con.close()
    return str(path)


def _bills():
    """带定额编号 + 定额量的清单明细（assemble 的产出形态）。"""
    return [{"清单": "人工挖土方", "定额编号": "1-1", "定额量": 1.0, "基价": 4975.00,
             "人工费": 234.00, "材料费": 4723.00, "机械费": 18.00,
             "合价": 4975.00, "状态": "OK"}]


def _resource_result(**extra):
    """有定额编号的结果：表-07/表-10 才有内容。"""
    r = {"工程名称": "主要材料夹具工程", "计税方式": "一般计税",
         "口径": "2017", "清单明细": _bills(),
         "分部分项": {"金额": 4975.00, "source": "computed"},
         "税前造价": {"金额": 6000.00, "source": "computed"},
         "税金": {"计税基数": 6000.00, "税率%": 9.0, "税金": 540.00,
                  "合计": 6540.00, "source": "computed"},
         "工程总造价": {"金额": 6540.00, "source": "computed"}}
    r.update(extra)
    return r


def _wb(result, tmp_path, *, name="成果书.xlsx", db=None, **kw):
    from openpyxl import load_workbook

    from tools.engine.cost_report import export_standard
    p = export_standard(result, str(tmp_path / name),
                        resource_db=db or _make_db(tmp_path / "_unused.sqlite"), **kw)
    return load_workbook(p)


def _rows(ws):
    header = [c.value for c in ws[1]]
    return header, [dict(zip(header, r, strict=False))
                    for r in ws.iter_rows(min_row=2, values_only=True)]


def _data(rows):
    """数据行：source 是枚举值。"""
    return [r for r in rows if r.get("source") in ENUM]


def _total(rows):
    """合计行：source == 合计，且首列不是「小计」（小计是同一笔钱的另一种说法）。"""
    hit = [r for r in rows
           if r.get("source") == "合计"
           and str(list(r.values())[0]).strip() != "小计"]
    assert len(hit) == 1, hit
    return hit[0]


def _notes(rows):
    return [r for r in rows if str(list(r.values())[0]).strip() == "注"]


def _text(ws):
    """整张表的所有单元格文本（封面这类没有表头的页用）。"""
    return "\n".join(str(c.value) for row in ws.iter_rows() for c in row
                     if c.value not in (None, ""))


def _amount(v):
    """单元格 → float（``NO_AMOUNT`` 之类的占位符直接判失败，便于定位）。"""
    assert isinstance(v, (int, float)), "该格应为数值，实际是 %r" % (v,)
    return float(v)


# ============================================================ 结构

def test_thirteen_sheets_in_required_order(tmp_path):
    """13 张表，名字与顺序一字不差；不留 Workbook 默认空表。"""
    wb = _wb(DEMO_RESULT, tmp_path)
    assert tuple(wb.sheetnames) == SHEETS


def test_new_tables_keep_source_as_last_column(tmp_path):
    """表-02/05/06/10 沿用既有纪律：最后一列 source，且只出现一次。"""
    wb = _wb(DEMO_RESULT, tmp_path)
    for name in (T02, T05, T06, T10):
        header, rows = _rows(wb[name])
        assert header[-1] == "source", name
        assert header.count("source") == 1, name
        assert len(rows) >= 2, name                      # 至少数据行 + 合计行


def test_cover_is_not_a_data_table(tmp_path):
    """封面页没有表头行、没有 source 列——它不是数据表，硬套列头就是把封面做成明细。"""
    ws = _wb(DEMO_RESULT, tmp_path)[COVER]
    cells = [str(c.value) for row in ws.iter_rows() for c in row if c.value not in (None, "")]
    assert "source" not in cells
    assert ws.title == COVER


# ============================================================ 表-01 封面

def test_cover_shows_project_and_uppercase_total(tmp_path):
    """封面的五项必填：工程名 / 成果书 / 项目名称 / 编制日期 / 造价（含真转大写）。"""
    from datetime import date
    text = _text(_wb(DEMO_RESULT, tmp_path)[COVER])
    assert "演示工程（框架结构 6 层）" in text
    assert "工程造价成果书" in text
    assert "项目名称：演示工程（框架结构 6 层）" in text
    assert "建设单位：" in text
    assert "编制单位：" in text
    assert "编制日期：" + date.today().strftime("%Y年%m月%d日") in text
    assert "14,758.60" in text
    # 大写必须是算出来的：不许「待填」，也不许只到元
    assert DEMO_TOTAL_UPPER in text


def test_cover_uppercase_equals_cn_amount_of_total(tmp_path):
    """封面的括号里那串 = ``cn_amount.to_upper(工程总造价)``，一字不差。"""
    from tools.engine.cn_amount import to_upper
    text = _text(_wb(DEMO_RESULT, tmp_path)[COVER])
    assert to_upper(DEMO_TOTAL) == DEMO_TOTAL_UPPER
    assert "（大写：%s）" % to_upper(DEMO_TOTAL) in text


def test_cover_follows_result_not_hardcoded(tmp_path):
    """换一个总造价，封面跟着变——钉住「不许写死金额」。"""
    from tools.engine.cn_amount import to_upper
    r = dict(DEMO_RESULT, 费用合计={"金额": 88888.80, "source": "computed"})
    text = _text(_wb(r, tmp_path, name="换数.xlsx")[COVER])
    assert "88,888.80" in text
    assert to_upper(88888.80) == "捌万捌仟捌佰捌拾捌元捌角整"
    assert "捌万捌仟捌佰捌拾捌元捌角整" in text
    assert DEMO_TOTAL_UPPER not in text


def test_cover_placeholders_when_missing(tmp_path):
    """取不到就留下划线占位（纸质件可直接手写补），金额写占位符——不许编名字或写零。"""
    from tools.engine.cost_report import NO_AMOUNT
    text = _text(_wb({"计税方式": "一般计税"}, tmp_path, name="空.xlsx")[COVER])
    UNDERSCORE = "＿＿＿＿＿＿＿＿＿＿"
    assert "项目名称：" + UNDERSCORE in text
    assert "建设单位：" + UNDERSCORE in text
    assert "编制单位：" + UNDERSCORE in text
    assert NO_AMOUNT in text
    assert "大写：未提供" in text
    # 反证：取不到时不得出现「未提供」三个字冒充填写内容
    assert "项目名称：未提供" not in text


def test_cover_reads_unit_name_from_result(tmp_path):
    """result 给了建设单位/编制单位就照写，不许仍写「未提供」。"""
    r = dict(DEMO_RESULT, 建设单位="江西某建设投资有限公司", 编制单位="江西某工程造价咨询公司")
    text = _text(_wb(r, tmp_path, name="有单位.xlsx")[COVER])
    assert "建设单位：江西某建设投资有限公司" in text
    assert "编制单位：江西某工程造价咨询公司" in text
    assert "建设单位：未提供" not in text


# ============================================================ 表-02 总说明

def _t02_rows(wb):
    return _rows(wb[T02])[1]


def test_table02_has_the_five_required_blocks(tmp_path):
    """编制依据 / 计价方式 / 复算构成与材料价格来源 / 重要提示 / 未包含内容，五项都在。"""
    rows = _t02_rows(_wb(DEMO_RESULT, tmp_path))
    names = " ".join(str(r.get("说明项目") or "") for r in rows)
    for block in ("编制依据", "计价方式", "复算构成与材料价格来源", "重要提示", "未包含内容"):
        assert block in names, block


def test_table02_lists_every_copied_item_with_amount_and_reason(tmp_path):
    """第 4 条是这张表的意义：哪一项、多少金额、为什么引用源表——三样缺一不可。

    DEMO_RESULT 里只有一个 copied_from_source：措施项目「安全文明施工费」3,000.00，
    备注写的正是原因（「取源表 3,000.00，未按费率复算」）。
    """
    rows = _t02_rows(_wb(DEMO_RESULT, tmp_path))
    copied = [r for r in rows if r.get("source") == "copied_from_source"]
    assert len(copied) == 1, copied
    row = copied[0]
    assert "安全文明施工费" in str(row["说明项目"])
    assert "3,000.00" in str(row["内容"])
    assert "取源表" in str(row["内容"])                 # 为什么引用源表
    assert "表-11" in str(row["依据"])                  # 指得出在哪张表


def test_table05_serial_skips_subtotal_rows(tmp_path):
    """序号连号：小计行不占号（否则读者看到「1、2、小计、4」会以为漏了一项）。

    真实现场：full_cost 结果的措施一明细有脚手架、垂直运输两项，两段小计各一行，
    序号一度跳成 1、2、小计、4。
    """
    r = dict(DEMO_RESULT, 措施项目=[
        {"名称": "综合脚手架", "单位": "m2", "工程量": 800.0, "合价": 1200.00,
         "依据": "定额 FJ17-12-1", "source": "computed"},
        {"名称": "垂直运输", "单位": "项", "工程量": 1.0, "合价": 400.00,
         "依据": "定额 FJ17-13-1", "source": "computed"},
        {"名称": "安全文明施工费", "单位": "项", "工程量": 1.0, "合价": 3000.00,
         "依据": "赣建价〔2017〕6 号", "source": "computed"}])
    rows = _t05(_wb(r, tmp_path, name="序号.xlsx"))
    serials = [x["序号"] for x in _data(rows)]
    assert serials == [1, 2, 3], serials


def test_table02_material_note_distinguishes_no_items_from_no_reprice(tmp_path):
    """「有材料明细但没补价」与「根本没有材料明细」是两件事，不能一句话糊过去。"""
    # 有明细、无补价
    rows = _t02_rows(_wb(_resource_result(), tmp_path, name="有明细.xlsx"))
    row = [x for x in rows if "材料价格来源" in str(x.get("说明项目") or "")][0]  # 标题已含「复算构成与」前缀
    content = str(row["内容"])
    assert "逐条人材机" in content
    assert "无逐条人材机" not in content
    # 无明细（DEMO_RESULT 没有定额编号）
    rows = _t02_rows(_wb(DEMO_RESULT, tmp_path, name="无明细.xlsx"))
    row = [x for x in rows if "材料价格来源" in str(x.get("说明项目") or "")][0]  # 标题已含「复算构成与」前缀
    assert "无逐条人材机" in str(row["内容"])


def test_table02_quotes_reason_for_copied_bill_row(tmp_path):
    """引用源表的**清单项**也要说出「为什么引用」——原因取自该项的 note。"""
    bills = [dict(DEMO_RESULT["清单明细"][0]),
             dict(DEMO_RESULT["清单明细"][1],
                  source="copied_from_source",
                  note="单价取源表 460.20，未按定额 FJ17-5-1 复算")]
    r = dict(DEMO_RESULT, 清单明细=bills)
    rows = _t02_rows(_wb(r, tmp_path, name="抄清单.xlsx"))
    copied = [x for x in rows if x.get("source") == "copied_from_source"]
    hit = [x for x in copied if "基础垫层" in str(x.get("说明项目"))]
    assert len(hit) == 1, copied
    assert "4,602.00" in str(hit[0]["内容"])
    assert "单价取源表 460.20" in str(hit[0]["内容"])
    assert str(hit[0]["依据"]) == "表-04"


def test_table02_says_none_when_everything_is_computed(tmp_path):
    """全 computed 的结果也要表态：「无引用源表项」，不是留空让人猜。"""
    r = dict(DEMO_RESULT,
             措施项目=[{"名称": "综合脚手架", "单位": "m2", "工程量": 800.0,
                       "计算基础": "建筑面积", "合价": 1200.00,
                       "依据": "定额 FJ17-12-1", "source": "computed"},
                      {"名称": "安全文明施工费", "单位": "项", "工程量": 1.0,
                       "计算基础": "分部分项工程费", "费率%": 43.86, "合价": 3000.00,
                       "依据": "赣建价〔2017〕6 号", "source": "computed"}])
    rows = _t02_rows(_wb(r, tmp_path, name="全复算.xlsx"))
    copied = [x for x in rows if x.get("source") == "copied_from_source"]
    assert copied == []
    text = " ".join(str(x.get("内容") or "") for x in rows)
    assert "无引用源表项" in text


def test_table02_provenance_split_matches_result(tmp_path):
    """材料价格来源按 provenance 拆分：引擎复算 10,540.00 / 引用源表 3,000.00。

    手算：分部分项 6,840.00 + 脚手架 1,200.00 + 其他项目 1,000.00 + 规费 1,500.00
    = 10,540.00（computed）；安全文明施工费 3,000.00（copied）；合计 13,540.00
    —— 正好等于 result 的税前造价，这条自洽是这一行的价值所在。
    """
    rows = _t02_rows(_wb(DEMO_RESULT, tmp_path))
    row = [r for r in rows if "材料价格来源" in str(r.get("说明项目") or "")][0]
    content = str(row["内容"])
    assert "10,540.00" in content
    assert "3,000.00" in content
    assert "13,540.00" in content


def test_table02_total_row_counts_entries(tmp_path):
    """末行是「合计」行，写明条目数与其中引用源表条数。"""
    rows = _t02_rows(_wb(DEMO_RESULT, tmp_path))
    total = _total(rows)
    assert str(total["序号"]).strip() == "合计"
    assert "条" in str(total["内容"])
    assert "1 条" in str(total["内容"])


def test_table02_discloses_list_rule_not_used(tmp_path):
    """未包含内容必须披露「清单规则未参与本次取价」（既有出件口径，见 export_pack）。"""
    rows = _t02_rows(_wb(DEMO_RESULT, tmp_path))
    text = " ".join(str(r.get("内容") or "") for r in rows
                    if "未包含内容" in str(r.get("说明项目") or "")
                    or str(r.get("序号") or "").startswith("5"))
    assert "清单规则" in text


# ============================================================ 表-05 措施项目汇总

def _t05(wb):
    return _rows(wb[T05])[1]


def test_table05_splits_unit_and_org_measures(tmp_path):
    """两段必须分开（用户明确强调的口径）：单价措施 1,200.00 / 组织措施 3,000.00。

    行名用**类别**（脚手架/安全文明施工），具体措施项名写在备注里——读者要的是
    「脚手架花了多少」，不是「综合脚手架这一个子目花了多少」。
    """
    rows = _t05(_wb(DEMO_RESULT, tmp_path))
    by_name = {}
    for r in rows:
        by_name.setdefault(str(r.get("项目名称") or ""), []).append(r)
    assert _amount(by_name["脚手架"][0]["金额"]) == pytest.approx(1200.00)
    assert "综合脚手架" in str(by_name["脚手架"][0]["备注"])
    assert _amount(by_name["安全文明施工"][0]["金额"]) == pytest.approx(3000.00)
    assert "安全文明施工费" in str(by_name["安全文明施工"][0]["备注"])

    unit_sub = [r for r in rows if str(r.get("序号")).strip() == "小计"
                and "单价" in str(r.get("措施类别") or "")]
    org_sub = [r for r in rows if str(r.get("序号")).strip() == "小计"
               and "组织" in str(r.get("措施类别") or "")]
    assert len(unit_sub) == 1 and len(org_sub) == 1
    assert _amount(unit_sub[0]["金额"]) == pytest.approx(1200.00)
    assert _amount(org_sub[0]["金额"]) == pytest.approx(3000.00)


def test_table05_segments_add_up_to_measure_total(tmp_path):
    """单价小计 + 组织小计 = 合计 = 表-11 各行之和 = 4,200.00。"""
    wb = _wb(DEMO_RESULT, tmp_path)
    rows = _t05(wb)
    unit_sub = [r for r in rows if str(r.get("序号")).strip() == "小计"
                and "单价" in str(r.get("措施类别") or "")][0]
    org_sub = [r for r in rows if str(r.get("序号")).strip() == "小计"
               and "组织" in str(r.get("措施类别") or "")][0]
    total = _total(rows)
    assert _amount(unit_sub["金额"]) + _amount(org_sub["金额"]) == pytest.approx(
        _amount(total["金额"]), abs=0.01)
    assert _amount(total["金额"]) == pytest.approx(DEMO_MEASURE_TOTAL)

    _, t11 = _rows(wb["表-11措施"])
    assert _amount(_total(t11)["合价"]) == pytest.approx(DEMO_MEASURE_TOTAL)


def test_table05_follows_measure_total_key(tmp_path):
    """给了 ``措施项目合计`` 5,000.00（明细只到 4,200.00）时，合计跟权威值走。

    差额 800.00 由表-11 的残差行带出（减法残差，标 copied_from_source），
    表-05 把它归到组织措施段——单价措施只有那 6 类，名称里不含这 6 类关键词的
    一律进组织段，原项目名照写，读者可核。
    """
    r = dict(DEMO_RESULT, 措施项目合计=5000.00)
    rows = _t05(_wb(r, tmp_path, name="残差.xlsx"))
    total = _total(rows)
    assert _amount(total["金额"]) == pytest.approx(5000.00)
    unit_sub = [x for x in rows if str(x.get("序号")).strip() == "小计"
                and "单价" in str(x.get("措施类别") or "")][0]
    org_sub = [x for x in rows if str(x.get("序号")).strip() == "小计"
               and "组织" in str(x.get("措施类别") or "")][0]
    assert _amount(unit_sub["金额"]) + _amount(org_sub["金额"]) == pytest.approx(5000.00)
    assert _amount(org_sub["金额"]) == pytest.approx(3800.00)   # 3,000 + 800 残差


def test_table05_keeps_both_segments_even_when_one_is_empty(tmp_path):
    """某段没有项时，该段小计行仍出现（金额写占位符）。

    两段分开是本表的立表口径。若空段整段消失，读者只会看到「组织措施小计」，
    会以为这版成果书只做了组织措施——真实多专业结果正是这一支（compute_multi
    只给总价措施费，没有单价措施明细）。
    """
    from tools.engine.cost_report import NO_AMOUNT
    r = {k: v for k, v in DEMO_RESULT.items() if k != "措施项目"}
    r = dict(r, 措施项目=[{"名称": "安全文明施工费", "单位": "项", "工程量": 1.0,
                         "计算基础": "分部分项工程费", "费率%": 43.86, "合价": 3000.00,
                         "依据": "赣建价〔2017〕6 号", "source": "computed"}])
    rows = _t05(_wb(r, tmp_path, name="只有组织措施.xlsx"))
    subs = [x for x in rows if str(x.get("序号")).strip() == "小计"]
    assert len(subs) == 2, subs
    unit = [x for x in subs if "单价" in str(x.get("措施类别"))][0]
    org = [x for x in subs if "组织" in str(x.get("措施类别"))][0]
    assert unit["金额"] == NO_AMOUNT
    assert "本段无此项" in str(unit.get("备注"))
    assert _amount(org["金额"]) == pytest.approx(3000.00)
    assert _amount(_total(rows)["金额"]) == pytest.approx(3000.00)


def test_table02_explains_negative_copied_amount(tmp_path):
    """引用源表为负（表-11 负数残差）时，占比会超 100%，必须在同一句里解释。

    真实现场：合盛路源表措施费 115,821.65 低于引擎明细 134,530.40，残差 -18,708.75，
    结果「引擎复算占比 105.61%」。不解释一句，读者会当成算错。

    构造：明细 1,200.00(computed) + 3,000.00(copied)，措施项目合计 0.00
    → 残差 -4,200.00(copied) → 引用源表合计 3,000 − 4,200 = -1,200.00；
    引擎复算 10,540.00；四项互斥费 9,340.00 → 占比 112.85%。
    """
    r = dict(DEMO_RESULT, 措施项目合计=0.0)
    rows = _t02_rows(_wb(r, tmp_path, name="负残差.xlsx"))
    row = [x for x in rows if "材料价格来源" in str(x.get("说明项目") or "")][0]  # 标题已含「复算构成与」前缀
    content = str(row["内容"])
    assert "-1,200.00" in content
    assert "9,340.00" in content                     # 10,540 − 1,200
    assert "超过 100%" in content
    copied = [x for x in rows if x.get("source") == "copied_from_source"]
    assert len(copied) == 2                          # 残差行 + 安全文明施工费


def test_table05_names_the_six_unit_measure_kinds_in_footnote(tmp_path):
    """本工程没有的单价措施要**点名说没有**（不是金额为零，也不是悄悄不写）。"""
    rows = _t05(_wb(DEMO_RESULT, tmp_path))
    foot = " ".join(str(n.get("项目名称") or "") + str(n.get("备注") or "")
                    for n in _notes(rows))
    for kind in ("模板", "垂直运输", "机械进出场", "安拆", "降水"):
        assert kind in foot, kind
    assert "本工程无此项" in foot


def test_table05_footnote_names_table11(tmp_path):
    """表脚写清与表-11 的关系：本表是汇总视角，明细在表-11。"""
    rows = _t05(_wb(DEMO_RESULT, tmp_path))
    foot = " ".join(str(n.get("项目名称") or "") for n in _notes(rows))
    assert "表-11" in foot


def test_table05_without_measures_is_not_zero(tmp_path):
    """一个措施项都没有：金额全是占位符，不写 0.00。"""
    from tools.engine.cost_report import NO_AMOUNT
    r = {k: v for k, v in DEMO_RESULT.items() if k != "措施项目"}
    rows = _t05(_wb(r, tmp_path, name="无措施.xlsx"))
    total = _total(rows)
    assert total["金额"] == NO_AMOUNT
    assert all(str(x.get("项目名称") or "") for x in rows)     # 仍然说清为什么


# ============================================================ 表-06 其他项目

def _t06(wb):
    return _rows(wb[T06])[1]


def test_table06_five_kinds_sum_to_other_total(tmp_path):
    """五类分别列，五类之和 = 合计行 = ``其他项目`` 合计 1,000.00。"""
    r = dict(DEMO_RESULT, 其他项目明细=OTHER_DETAIL)
    rows = _t06(_wb(r, tmp_path, name="五类.xlsx"))
    kinds = [str(x.get("项目") or "") for x in _data(rows)]
    for kind in OTHER_KINDS:
        assert kind in kinds, kind
    per_kind = {str(x["项目"]): _amount(x["金额"]) for x in _data(rows)}
    assert per_kind["暂列金额"] == pytest.approx(400.00)
    assert per_kind["材料暂估价"] == pytest.approx(100.00)
    assert per_kind["专业工程暂估价"] == pytest.approx(300.00)
    assert per_kind["计日工"] == pytest.approx(100.00)
    assert per_kind["总承包服务费"] == pytest.approx(100.00)
    assert sum(per_kind.values()) == pytest.approx(1000.00)
    assert _amount(_total(rows)["金额"]) == pytest.approx(1000.00)


def test_table06_marks_professional_provisional_as_deducted(tmp_path):
    """专业工程暂估价单独标「计税时扣除」；材料暂估价不计税（已含在综合单价）。"""
    r = dict(DEMO_RESULT, 其他项目明细=OTHER_DETAIL)
    rows = _t06(_wb(r, tmp_path, name="扣除.xlsx"))
    by = {str(x["项目"]): x for x in _data(rows)}
    assert str(by["专业工程暂估价"]["计税时扣除"]).strip() in ("是", True)
    assert str(by["专业工程暂估价"]["计税"]).strip() in ("是", True)
    assert str(by["材料暂估价"]["计税"]).strip() in ("否", False)
    assert str(by["暂列金额"]["计税时扣除"]).strip() in ("否", False, "")


def test_table06_note_explains_deduction_and_no_charge(tmp_path):
    """表脚：暂列金额不参与取费、专业暂估计税时扣除（金额写出来，不空口说）。"""
    r = dict(DEMO_RESULT, 其他项目明细=OTHER_DETAIL)
    rows = _t06(_wb(r, tmp_path, name="表脚.xlsx"))
    foot = " ".join(str(n.get("项目") or "") for n in _notes(rows))
    assert "暂列金额" in foot and "不参与取费" in foot
    assert "计税" in foot and "扣除" in foot
    assert "300.00" in foot                       # 扣除额真写出来


def test_table06_without_detail_is_not_zero(tmp_path):
    """只有合计金额、没有分类明细：五类金额写占位符，合计仍是 1,000.00。"""
    from tools.engine.cost_report import NO_AMOUNT
    rows = _t06(_wb(DEMO_RESULT, tmp_path, name="无明细.xlsx"))
    kinds = [str(x.get("项目") or "") for x in _data(rows)]
    for kind in OTHER_KINDS:
        assert kind in kinds, kind
    for x in _data(rows):
        assert x["金额"] == NO_AMOUNT, x
        assert "明细未提供" in str(x.get("备注") or ""), x
    assert _amount(_total(rows)["金额"]) == pytest.approx(1000.00)


# ============================================================ 表-10 主要材料

def _t10(wb):
    return _rows(wb[T10])[1]


def test_table10_lists_materials_desc_with_share(tmp_path):
    """只列材料（人工/机械不进），按合价降序，占比分母是材料小计 4,723.00。

    合价：混凝土 10.2×460 = 4,692.00 ＞ 水 5.0×4.00 = 20.00 ＞ 镀锌铁丝 2.0×5.50 = 11.00
    占比：4,692.00/4,723.00 = 99.34%、20.00 → 0.42%、11.00 → 0.23%
    """
    wb = _wb(_resource_result(), tmp_path, name="主要材料.xlsx")
    rows = _t10(wb)
    data = _data(rows)
    assert [x["材料名称"] for x in data] == ["现浇混凝土 C30", "水", "镀锌铁丝"]
    assert _amount(data[0]["合价"]) == pytest.approx(4692.00)
    assert _amount(data[0]["占材料费%"]) == pytest.approx(99.34)
    assert _amount(data[1]["占材料费%"]) == pytest.approx(0.42)
    assert _amount(data[2]["占材料费%"]) == pytest.approx(0.23)
    assert _amount(_total(rows)["合价"]) == pytest.approx(4723.00)


def test_table10_matches_table07_material_segment(tmp_path):
    """表-10 的前几条必须与表-07 材料段逐行对得上（名称、合价、单价、数量）。"""
    wb = _wb(_resource_result(), tmp_path, name="对表07.xlsx")
    t07 = [x for x in _data(_rows(wb["表-07人工材料机械汇总"])[1])
           if x.get("类别") == "材料"]
    t10 = _data(_t10(wb))
    assert len(t10) == len(t07)
    for a, b in zip(t10, t07, strict=True):
        assert a["材料名称"] == b["名称"]
        assert _amount(a["合价"]) == pytest.approx(_amount(b["合价"]))
        assert _amount(a["单价"]) == pytest.approx(_amount(b["单价"]))
        assert _amount(a["数量"]) == pytest.approx(_amount(b["数量"]))


def test_table10_top_n_is_parameterised(tmp_path):
    """N 可参数化：top_materials=2 → 只出两条（混凝土 4,692.00 + 水 20.00 = 4,712.00）。"""
    wb = _wb(_resource_result(), tmp_path, name="前两条.xlsx", top_materials=2)
    rows = _t10(wb)
    assert len(_data(rows)) == 2
    assert [x["材料名称"] for x in _data(rows)] == ["现浇混凝土 C30", "水"]
    assert _amount(_total(rows)["合价"]) == pytest.approx(4712.00)
    foot = " ".join(str(n.get("材料名称") or "") for n in _notes(rows))
    assert "前 2 条" in foot


def test_table10_footnote_says_not_all_materials(tmp_path):
    """表脚必须写「本表为表-07 材料段前 N 条，非全部材料」，并给出覆盖率。"""
    rows = _t10(_wb(_resource_result(), tmp_path, name="表脚.xlsx"))
    foot = " ".join(str(n.get("材料名称") or "") for n in _notes(rows))
    assert "表-07" in foot
    assert "非全部材料" in foot
    assert "4,723.00" in foot                       # 材料费合计
    assert "100.00%" in foot                        # 3 条就是全部 → 覆盖率 100%


def test_table10_without_quantities_is_not_zero(tmp_path):
    """没有定额编号（DEMO_RESULT）：说明行 + 占位符，不写 0.00、不编材料。"""
    from tools.engine.cost_report import NO_AMOUNT
    rows = _t10(_wb(DEMO_RESULT, tmp_path, name="无材料.xlsx"))
    assert _data(rows) == []
    total = _total(rows)
    assert total["合价"] == NO_AMOUNT
    assert any("无法汇总" in str(n.get("材料名称") or "") for n in _notes(rows))


def test_table10_spec_column_is_blank_not_invented(tmp_path):
    """消耗量库没有「规格型号」字段：留空 + 表脚说明，不编一个规格出来。"""
    rows = _t10(_wb(_resource_result(), tmp_path, name="规格.xlsx"))
    for x in _data(rows):
        assert x["规格型号"] in (None, "")
    foot = " ".join(str(n.get("材料名称") or "") for n in _notes(rows))
    assert "规格型号" in foot
