# -*- coding: utf-8 -*-
"""阶段 4 Task 4.2：导出包（tools/reports/export_pack.py）的单元验收。

只测「出表规格」，不测引擎算得对不对（那属于 tests/test_pricing*）：
  ① 2013 件：抬头含「待核实」，且整份工作簿不出现「可用」「审定」
  ② 缺项件（挂 3 条、取到价 0 条）：无可用总造价，表-08 合计写「缺源·不出数」，抬头带原因
  ③ 2008 件：门禁通过时按 result.status，不被强制成「待核实」
  ④ 表-09 人材机列不出（本次组价未按子目提供），表尾必须注明「不设该列」
"""
from decimal import Decimal as D
from pathlib import Path

import pytest

from tools.engine.pricing import PriceResult
from tools.model.project import BillItem, Project, QuotaItem, Section, Unit
from tools.reports.export_pack import MISSING, PENDING, build_pack, gate

TMP = Path("_tmp") / "export_pack_test"


def _project(quotas: bool = True, measure: bool = False) -> Project:
    qs = [QuotaItem(no="A1-1", name="人工挖土方", unit="100m3", qty=D("0.5"),
                    price=D("238.53"), amount=D("119.27"))] if quotas else []
    bills = [BillItem(code="010101001001", name="平整场地", feature="三类土", unit="m2",
                      qty=D("10"), price=D("12.50"), amount=D("125.00"), quotas=qs)]
    secs = [Section(name="分部分项", bills=bills)]
    if measure:
        secs.append(Section(name="措施项目", bills=[
            BillItem(code="011701001001", name="综合脚手架", feature="", unit="项",
                     qty=D("1"), price=D("1000"), amount=D("1000"))]))
    return Project(name="样例工程", units=[Unit(name="单项", sections=secs)],
                   system_id="jx-2013-2017", status=PENDING)


def _result_ok() -> PriceResult:
    return PriceResult(
        profession="建筑工程", system_id="jx-2013-2017",
        fee={"分部分项": D("125.00"), "措施": D("100.00"), "其他": D("0.00"),
             "规费": D("5.00"), "税金": D("20.00"), "总造价": D("250.00")},
        status=PENDING,
    )


def _result_all_missing() -> PriceResult:
    return PriceResult(
        profession="建筑工程", system_id="jx-2013-2017",
        fee={"分部分项": D("0.00"), "措施": D("0.00"), "其他": D("0.00"),
             "规费": D("0.00"), "税金": D("0.00"), "总造价": D("0.00")},
        missing=[("010101001001", "A1-1", "缺定额价")],
        status="缺定额价",
    )


def _texts(path: Path) -> str:
    from openpyxl import load_workbook
    wb = load_workbook(path)
    out = []
    for name in wb.sheetnames:
        for row in wb[name].iter_rows():
            for cell in row:
                if isinstance(cell.value, str):
                    out.append(cell.value)
    wb.close()
    return "\n".join(out)


def test_2013_header_is_pending_and_no_forbidden_word():
    """禁词范围＝**抬头状态那一格**，不是全簿。

    理由：引擎 `trust_level()` 的档位词本身就含「可用·含已知偏差（进项）」（§19 早有的
    「别让『可选』冒充『可信』」），全簿禁词会把合法披露一起禁掉。规格要求的是
    「导出抬头不得出现『可用』或『审定』」，落点就是状态格。
    """
    TMP.mkdir(parents=True, exist_ok=True)
    out = TMP / "p2013.xlsx"
    info = build_pack(_project(), _result_ok(), caliber="2013", out_path=out,
                      project_name="样例工程", profession="建筑工程")
    assert PENDING in info["status"], info["status"]
    assert info["total_ok"] is True
    text = _texts(out)
    for word in ("可用", "审定"):
        assert word not in info["status"], "抬头状态不得出现 %s：%r" % (word, info["status"])
    assert "审定" not in text, "2013 件任何位置都不得出现「审定」"
    assert PENDING in text
    for name in ("表-04", "表-08", "表-09", "表-13"):
        assert name in info["sheets"], info["sheets"]


def test_total_column_does_not_reuse_trust_vocabulary():
    """「总造价能否采信」这一行不许复用引擎档位词「可用」，避免与 trust_level 混淆。"""
    TMP.mkdir(parents=True, exist_ok=True)
    out = TMP / "pnote.xlsx"
    build_pack(_project(), _result_ok(), caliber="2013", out_path=out,
               project_name="样例工程", profession="建筑工程")
    from openpyxl import load_workbook
    wb = load_workbook(out)
    ws = wb["出表说明"]
    labels = [ws.cell(r, 1).value for r in range(1, ws.max_row + 1)]
    wb.close()
    assert "总造价能否采信" in labels
    assert all("是否可用" not in str(x) for x in labels)


def test_missing_price_has_no_usable_total():
    TMP.mkdir(parents=True, exist_ok=True)
    out = TMP / "pmiss.xlsx"
    info = build_pack(_project(), _result_all_missing(), caliber="2013", out_path=out,
                      project_name="样例工程", profession="建筑工程")
    assert info["total_ok"] is False
    assert info["gate"]["code"] != 0
    assert "缺定额价" in info["reason"] or "取不到任何一条定额价" in info["reason"], info["reason"]
    text = _texts(out)
    assert MISSING in text, "缺项件的金额格必须写「%s」，不得写 0.00" % MISSING
    assert "总造价能否采信" in text and "不能" in text


def test_2008_keeps_its_own_status():
    """2008 不在待核实口径里：门禁通过时必须保留 result.status，不被强制改写成「待核实」。"""
    TMP.mkdir(parents=True, exist_ok=True)
    proj = _project()
    proj.system_id = "jx-2008-2004"
    res = _result_ok()
    res.system_id = "jx-2008-2004"
    res.status = "可用"
    res.total_expr = "分部分项+措施+其他+规费+税金"
    out = TMP / "p2008.xlsx"
    info = build_pack(proj, res, caliber="2008", out_path=out,
                      project_name="样例工程", profession="建筑工程")
    assert info["status"] == "可用", info["status"]


def test_t09_states_breakdown_not_provided():
    TMP.mkdir(parents=True, exist_ok=True)
    out = TMP / "t09note.xlsx"
    build_pack(_project(), _result_ok(), caliber="2013", out_path=out,
               project_name="样例工程", profession="建筑工程")
    text = _texts(out)
    assert "人材机组成未由本次组价按子目提供" in text
    # 不得伪造人材机列名
    for col in ("人工费", "材料费", "机械费"):
        assert col not in text, "表-09 不得出现未提供的人材机列：%s" % col


def test_t09_quota_price_zero_is_missing_not_zero():
    """子目单价 0 表示「导入件没带价」，不是「算出来是 0」：必须写缺源，不得写 0.00。"""
    TMP.mkdir(parents=True, exist_ok=True)
    out = TMP / "t09zero.xlsx"
    # _project() 的 QuotaItem.price 是 238.53；再造一份 price/amount 全 0 的
    proj = _project()
    bill = proj.units[0].sections[0].bills[0]
    bill.quotas = [QuotaItem(no="A1-1", name="人工挖土方", unit="",
                             qty=D("0.5"), price=D("0"), amount=D("0"))]
    build_pack(proj, _result_ok(), caliber="2013", out_path=out,
               project_name="样例工程", profession="建筑工程")
    from openpyxl import load_workbook
    wb = load_workbook(out)
    ws = wb["表-09"]
    row = [ws.cell(2, c).value for c in range(1, 10)]
    wb.close()
    assert row[7] == MISSING and row[8] == MISSING, row


def test_gate_is_single_source_for_header_and_reason():
    """接口与抬头共用 gate()：抬头状态里的括注原因必须与 CLI 同一措辞（同源，不另造一句）。"""
    proj = _project()
    res = _result_all_missing()
    g = gate(proj, res, "2013")
    assert g["code"] != 0
    assert g["reason"], "退出 1 必须给得出原因"
    # 措辞取自 tools/pricing_cli.cmd_price：「%s（该体系未取到任何定额价）」
    assert "未取到任何定额价" in g["status"] or "未挂定额" in g["status"], g["status"]
    assert PENDING in g["status"]


def test_fee_vocabulary_follows_system_not_caliber():
    """混合口径（2013 清单 + 2004 定额）：表-13 必须印 2004 的 A–M 行名，不得印 2017 六项。"""
    from tools.reports.export_pack import fee_vocabulary
    mixed = PriceResult(profession="建筑工程", system_id="jx-2013-2004",
                        fee={"A": D("1"), "M": D("2")}, status=PENDING)
    labels, family = fee_vocabulary(mixed, "建筑工程")
    assert "2004" in family, family
    assert labels.get("A") == "直接工程费", labels.get("A")
    assert "分部分项工程费" not in labels.values(), "不得混入 2017 六项名"

    s2017 = PriceResult(profession="建筑工程", system_id="jx-2013-2017",
                        fee={"A": D("1")}, status=PENDING)
    labels17, family17 = fee_vocabulary(s2017, "建筑工程")
    assert "2017" in family17, family17
    # 关键对比：同一个键 A，2004 是「直接工程费」，2017 是「分部分项工程费」——
    # 这就是「行名族必须按体系分派」的实证，按 caliber 分派必然印错一个。
    assert labels17.get("A") == "分部分项工程费", labels17
    assert labels.get("A") != labels17.get("A")


def test_pack_records_fee_family_in_notes():
    """出表说明必须写明取费行名族，且表-13 用该族的行名（2004 分支：A＝直接工程费）。"""
    TMP.mkdir(parents=True, exist_ok=True)
    out = TMP / "fam.xlsx"
    res = PriceResult(profession="建筑工程", system_id="jx-2008-2004",
                      fee={"A": D("100"), "M": D("100"), "总造价": D("100")},
                      status="可用")
    res.total_expr = "A"           # 2008 恒等式必须有依据，不许留空（引擎会抛）
    # 清单口径给 2013：行名族必须跟体系（2004）走，不能跟口径（2013）走
    build_pack(_project(), res, caliber="2013", out_path=out,
               project_name="样例工程", profession="建筑工程")
    from openpyxl import load_workbook
    wb = load_workbook(out)
    note = {wb["出表说明"].cell(r, 1).value: wb["出表说明"].cell(r, 2).value
            for r in range(1, wb["出表说明"].max_row + 1)}
    t13 = "\n".join(str(c.value) for row in wb["表-13"].iter_rows() for c in row if c.value)
    t04_status = str(wb["表-04"].cell(9, 2).value or "")
    wb.close()
    assert note.get("取费行名族", "").startswith("2004"), note.get("取费行名族")
    assert "2004 取费 A–M" in t13, t13[:200]
    assert "直接工程费" in t13, t13[:200]
    assert "分部分项工程费" not in t13


def test_2017_composite_rows_are_named_not_blank():
    """2013 体系的 措施/总造价 在口径包里没有同名单行：必须写明组成，不许留空让人猜。"""
    from tools.reports.export_pack import fee_vocabulary
    res = PriceResult(profession="建筑工程", system_id="jx-2013-2017",
                      fee={"分部分项": D("1"), "措施": D("2"), "总造价": D("3")},
                      status=PENDING)
    labels, family = fee_vocabulary(res, "建筑工程")
    assert "2017" in family
    assert labels["分部分项"] == "分部分项工程费"
    assert labels["措施"] == "措施项目费（单价措施费＋总价措施费）"
    assert labels["总造价"] == "工程总造价"


def test_status_does_not_contradict_a_real_total():
    """已出数却写「该体系未取到任何定额价」= 披露与事实矛盾（测试 2026-11-20 的硬判据）。

    构造：3 条子目全部取到价（missing 为空），但有费项缺源（fee_missing={'K'}），
    于是 code=1、总造价是「缺源·不出数」，但**绝不能**说「未取到任何定额价」——
    那是另一回事，会让读者以为一条价都没取到。
    """
    proj = _project()
    bill = proj.units[0].sections[0].bills[0]
    bill.quotas = [
        QuotaItem(no="A1-1", name="人工挖土方", unit="100m3", qty=D("0.5"),
                  price=D("238.53"), amount=D("119.27")),
        QuotaItem(no="A1-2", name="人工挖淤泥", unit="100m3", qty=D("0.5"),
                  price=D("300.00"), amount=D("150.00")),
        QuotaItem(no="A1-3", name="人工运土", unit="100m3", qty=D("0.5"),
                  price=D("100.00"), amount=D("50.00")),
    ]
    res = PriceResult(
        profession="建筑工程", system_id="jx-2013-2017",
        fee={"分部分项": D("319.27"), "措施": D("0.00"), "其他": D("0.00"),
             "规费": D("5.00"), "税金": D("0.00"), "总造价": D("324.27")},
        fee_missing={"税金"},          # 有费项缺源 → code=1
        missing=[],                    # 但一条定额都不缺 → 不能说「未取到任何定额价」
        status=PENDING,
    )
    g = gate(proj, res, "2013")
    assert g["code"] != 0
    assert g["priced"] == 3, g["priced"]
    assert "未取到任何定额价" not in g["status"], g["status"]
    assert "缺源组成项" in g["status"], g["status"]
    assert PENDING in g["status"]


def test_notes_disclose_bill_rules_not_in_pricing():
    """02 §24.8：bill_rules 不在取价路径里 —— 出件必须披露，否则读者会以为清单规则参与过。"""
    TMP.mkdir(parents=True, exist_ok=True)
    out = TMP / "disc.xlsx"
    build_pack(_project(), _result_ok(), caliber="2013", out_path=out,
               project_name="样例工程", profession="建筑工程")
    from openpyxl import load_workbook
    wb = load_workbook(out)
    note = {wb["出表说明"].cell(r, 1).value: str(wb["出表说明"].cell(r, 2).value or "")
            for r in range(1, wb["出表说明"].max_row + 1)}
    wb.close()
    assert "清单规则是否参与本次取价" in note
    assert note["清单规则是否参与本次取价"].startswith("否")


def test_source_unpriced_discloses_no_anchor():
    """源件只出清单未组价（表-08 单价/合价全空）→ 抬头必须写「金额待核实」，出表说明单列一行。

    2026-11-20 实测：本机 81 个 GBQ4 导出件表-08 全不带价（导出方案不带价），
    我们组价出的数没有源件金额可对；只写「出数（定额价口径）」会被读成能拿去对账。
    """
    TMP.mkdir(parents=True, exist_ok=True)
    out = TMP / "noanchor.xlsx"
    proj = _project()
    for unit in proj.units:
        for sec in unit.sections:
            for b in sec.bills:
                b.price = D("0")
                b.amount = D("0")
    info = build_pack(proj, _result_ok(), caliber="2013", out_path=out,
                      project_name="样例工程", profession="建筑工程")
    assert info["gate"]["source_unpriced"] is True
    assert "金额待核实" in info["status"], info["status"]
    # 措辞红线（Chief 派活单 §七.5）：说「未组价」是越界定性 —— 导出方案天生不带价
    for banned in ("原件未组价", "源件未组价", "源工程未组价"):
        assert banned not in info["status"], "抬头不得出现「%s」：%r" % (banned, info["status"])
    assert "不含价" in info["status"] and "无锚可对" in info["status"]
    from openpyxl import load_workbook
    wb = load_workbook(out)
    note = {wb["出表说明"].cell(r, 1).value: str(wb["出表说明"].cell(r, 2).value or "")
            for r in range(1, wb["出表说明"].max_row + 1)}
    wb.close()
    assert note["导出件是否含价"].startswith("否")
    assert "不含价" in note["导出件是否含价"] and "无锚可对" in note["导出件是否含价"]


def test_priced_source_is_not_flagged():
    """反例：源件本来带价（正常件），不得凭空加「金额待核实」。"""
    TMP.mkdir(parents=True, exist_ok=True)
    out = TMP / "anchored.xlsx"
    info = build_pack(_project(), _result_ok(), caliber="2013", out_path=out,
                      project_name="样例工程", profession="建筑工程")
    assert info["gate"]["source_unpriced"] is False
    assert "金额待核实" not in info["status"], info["status"]
