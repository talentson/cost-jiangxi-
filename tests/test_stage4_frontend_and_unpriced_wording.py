# -*- coding: utf-8 -*-
"""阶段 4 收口（T-20261122-001）三个可验收缺口的回归测试。

覆盖三件事，全部只读断言，不写库、不跑组价：

1. 导入页体系下拉必须列出已登记的 `jx-2013-2004`（2013 清单 / 2004 定额），
   且原有三项不许被替换掉；
2. 组价结果里 `flag="unpriced"` 的清单必须在页面**可见标黄**（不是只写在注释里）；
3. `ST_UNPRICED` 的定性不许再写成「源工程未组价」——导出件是工程量清单方案、
   本身不含价，不能据此判断工程未组价（11-20 终态口径）。

为什么用文本断言：`tools/web/static/index.html` 是单文件静态页，仓库里没有
JS 运行时测试栈；这三条都是「文案/标记有没有出现」的性质，按字符直读最省事，
也最能防止「改了后端没改页面」这类假通过。
"""
import importlib.util
import pathlib
import re

import pytest

BASE = pathlib.Path(__file__).resolve().parent.parent
INDEX = BASE / "tools" / "web" / "static" / "index.html"
GBQ4_REPORTS = BASE / "tools" / "engine" / "38_import_gbq4_reports.py"


def _index_text() -> str:
    assert INDEX.is_file(), "前端静态页缺失：%s" % INDEX
    return INDEX.read_text(encoding="utf-8")


def _imp_system_block() -> str:
    """取出 `<select id="imp-system">…</select>` 这一段，别在整个文件里瞎匹配。"""
    html = _index_text()
    m = re.search(r'<select id="imp-system">(.*?)</select>', html, re.S)
    assert m, "导入对话框里找不到 <select id=\"imp-system\">"
    return m.group(1)


def _option_values(block: str) -> list:
    return re.findall(r'<option value="([^"]*)"', block)


# ---------------------------------------------------------------- ① 体系下拉

def test_import_dialog_lists_jx_2013_2004():
    block = _imp_system_block()
    assert "jx-2013-2004" in _option_values(block), (
        "导入页体系下拉缺 jx-2013-2004；现有选项：%s" % _option_values(block)
    )
    # 文案必须同时写明两条轴，不许只写 2013 或只写 2004
    line = [ln for ln in block.splitlines() if 'value="jx-2013-2004"' in ln]
    assert line, "jx-2013-2004 选项没有独立 <option> 行"
    label = line[0]
    assert "2013 清单" in label, "选项文案缺「2013 清单」：%s" % label
    assert "2004 定额" in label, "选项文案缺「2004 定额」：%s" % label


def test_import_dialog_keeps_existing_three_systems():
    values = _option_values(_imp_system_block())
    for must in ("jx-2013-2017", "jx-2008-2004", "jx-2024-pending"):
        assert must in values, "原有选项被删：%s（现有 %s）" % (must, values)


def test_import_dialog_system_values_are_registered():
    """下拉里出现的每个取值都必须是 system_registry 登记过的体系。"""
    from tools.engine import system_registry

    registered = set(system_registry.SYSTEMS)
    for val in _option_values(_imp_system_block()):
        assert val in registered, "下拉里有未登记体系 %s（已登记：%s）" % (val, sorted(registered))


# ------------------------------------------------------- ② 未取到价标黄

def test_price_panel_renders_and_calls_price_api():
    html = _index_text()
    assert "/price" in html, "页面没有任何调用 /api/v1/projects/{id}/price 的地方，组价结果无处可见"
    # URL 是拼出来的（base + encodeURIComponent(pid) + "/price"），分别断言两段更稳
    assert "/api/v1/projects/" in html, "找不到组价接口的 base 路径"
    assert re.search(r'class="[^"]*v1-price', html), "没有触发组价的按钮"
    assert 'id="v1-price-out"' in html, "没有放组价结果的位置"
    assert "function renderV1Price" in html, "没有渲染组价结果的函数"


def test_unpriced_bills_are_visibly_highlighted():
    html = _index_text()
    # 判据：必须按后端给的 flag 判断（后端在 unpriced_bills 上写 flag="unpriced"）
    assert re.search(r'flag\s*===?\s*"unpriced"', html), (
        "页面没有按 flag=\"unpriced\" 分支渲染——后端标了，前端不认"
    )
    # 可见性：要落到 class 上，且这个 class 在 <style> 里有底色/边框
    assert "v1-unpriced" in html, "没有 v1-unpriced 标记，无法看出哪条未取到价"
    css = re.search(r"\.v1-unpriced\s*\{[^}]*\}", html)
    assert css, "v1-unpriced 没有对应 CSS 规则，标了也不显眼"
    assert ("background" in css.group(0)) or ("border" in css.group(0)), (
        "v1-unpriced 的样式里没有底色/边框：%s" % css.group(0)
    )


# ------------------------------------------------------- ③ 空价定性

def _load_gbq4_reports():
    spec = importlib.util.spec_from_file_location("_gbq4_reports_uut", GBQ4_REPORTS)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)          # 顶层只有常量与函数定义，无副作用
    return mod


def test_st_unpriced_does_not_blame_source_project():
    mod = _load_gbq4_reports()
    assert "源工程未组价" not in mod.ST_UNPRICED, (
        "ST_UNPRICED 仍在给源工程定性：%r" % mod.ST_UNPRICED
    )
    assert "不含价" in mod.ST_UNPRICED or "无价" in mod.ST_UNPRICED, (
        "空价状态必须仍然是第一性状态（要能看出「无价」），现在：%r" % mod.ST_UNPRICED
    )


def test_module_has_no_source_project_unpriced_legacy_wording():
    src = GBQ4_REPORTS.read_text(encoding="utf-8")
    hits = [i + 1 for i, ln in enumerate(src.splitlines()) if "源工程未组价" in ln]
    assert not hits, "这些行仍在写「源工程未组价」：%s" % hits


def test_unpriced_note_states_the_export_cannot_prove_unpriced():
    """定性必须落成一句可引用的说明，而不是只把词换掉。"""
    mod = _load_gbq4_reports()
    note = getattr(mod, "ST_UNPRICED_NOTE", "")
    assert note, "缺少 ST_UNPRICED_NOTE：换了词却没留定性说明"
    assert "工程量清单" in note, "说明里要写明导出件是工程量清单方案：%r" % note
    assert "不含价" in note, "说明里要写明导出件本身不含价：%r" % note
    assert ("不能" in note) and ("未组价" in note), (
        "说明里要写明不能据此判断工程未组价：%r" % note
    )


# ------------------------------------ ②c 组价结果区：口径标签不许盖住接口原文

def _render_price_region() -> str:
    """取出 `renderV1Price` 函数体，别让别的面板的文字冒充通过。"""
    html = _index_text()
    m = re.search(r"function renderV1Price\(r\)\{(.*?)\n\}", html, re.S)
    assert m, "找不到 renderV1Price 函数体"
    return m.group(1)


def test_price_area_does_not_hardcode_total_caliber_label():
    """原来写死的「总造价（定额价口径）」会盖住接口的 total_status，必须消失。"""
    html = _index_text()
    for banned in ("总造价（定额价口径）", "总造价(定额价口径)"):
        assert banned not in html, "页面仍在写死口径标签：%s" % banned


def test_price_area_amount_is_labelled_by_interface_total_status():
    body = _render_price_region()
    # 金额行必须有稳定钩子，且标签取接口原文（缺失时写「口径未标注·待核实」，不许自己编）
    assert 'id="v1-amount"' in body, "金额行没有 v1-amount 钩子"
    assert re.search(r'id="v1-amount"[\s\S]{0,300}r\.total_status', body), (
        "金额行的标签不是接口 total_status 原文"
    )
    assert "口径未标注·待核实" in body, "接口没给 total_status 时必须有「口径未标注·待核实」兜底"


def test_price_area_shows_interface_note_verbatim():
    body = _render_price_region()
    assert re.search(r"r\.note", body), "接口的 note（定额价口径/未含价差）没有原样展示"


def test_price_area_separates_quantity_caliber_from_price_caliber():
    """数量口径只许来自接口字段；接口没给就写「未标注·待核实」，不许用一段泛泛的话代替。"""
    body = _render_price_region()
    assert 'id="v1-quantity"' in body or "v1-quantity" in body, "数量口径缺稳定钩子"
    assert re.search(r"r\.quantity_caliber", body), "没有读接口的 quantity_caliber"
    assert re.search(r"r\.qty_basis", body), "没有读接口的 qty_basis"
    assert "未标注·待核实" in body, "接口没给数量口径时必须写「未标注·待核实」"
    # 004 那句「不做折算也不改口径…」说不出本件到底是哪套数，已被接口字段取代
    assert "不做折算也不改口径" not in html_all(), (
        "仍在用泛泛的一句代替接口的数量口径字段"
    )


def html_all() -> str:
    return _index_text()


def test_alt_calibers_are_listed_verbatim_when_returned():
    body = _render_price_region()
    assert "alt_calibers" in body, "接口给了 alt_calibers 却没渲染，等于把对照口径丢了"
    assert re.search(r'id="v1-alt-calibers"', body), "对照口径缺稳定钩子"


# ------------------------------------- ③ 冷启动竞态与引导层遮挡（T-20261122-006）

def test_import_panel_is_not_wiped_when_dialog_reopens():
    """`?import=1` 的自动打开写在启动 IIFE 末尾，会重开对话框；
    它不许把已经出来的导入结果清掉。"""
    html = _index_text()
    assert "V1_IMPORTED" in html, "没有「面板里已有结果」的状态位"
    assert re.search(r'if\s*\(\s*!\s*V1_IMPORTED\s*\)', html), (
        "打开导入对话框时没有按 V1_IMPORTED 决定要不要清面板"
    )
    # 清空必须发生在守卫之内：紧跟在 if(!V1_IMPORTED){ 后面的第一个动作才是清空
    m = re.search(r'if\s*\(\s*!\s*V1_IMPORTED\s*\)\s*\{(.{0,200})', html, re.S)
    assert m and '#imp-result' in m.group(1), "守卫里没有包住 #imp-result 的清空"


def test_auto_open_is_gated_by_imported_flag():
    html = _index_text()
    assert re.search(r'QS\.get\("import"\)\s*===\s*"1"\s*&&\s*!\s*V1_IMPORTED', html), (
        "自动打开对话框没有用 V1_IMPORTED 拦住"
    )


def test_import_result_sets_the_flag():
    """导入成功（renderV1Workbench 渲染结果）后必须把状态位立起来。"""
    html = _index_text()
    m = re.search(r"function renderV1Workbench\(r, bills\)\{(.{0,300})", html, re.S)
    assert m and "V1_IMPORTED = true" in m.group(1), "渲染结果后没有置 V1_IMPORTED"


def test_import_dialog_stacks_above_welcome_overlay():
    """`.ovl` 基线 z-index 是 60；导入对话框必须更高，否则冷启动引导层会盖住它。"""
    html = _index_text()
    m = re.search(r"#impdlg\s*\{[^}]*z-index\s*:\s*(\d+)", html)
    assert m, "没有给 #impdlg 单独设 z-index，等于沿用 .ovl 的 60 并与 #welcome 抢叠放次序"
    base = re.search(r"\.ovl\s*\{[^}]*z-index\s*:\s*(\d+)", html)
    assert base, "找不到 .ovl 的 z-index 基线"
    assert int(m.group(1)) > int(base.group(1)), (
        "#impdlg 的 z-index（%s）没有高于 .ovl 基线（%s）" % (m.group(1), base.group(1))
    )


# ------------------------------------------- ②b 标黄对象是真的会出现的

SAMPLE_2013 = "samples/导出/gbq_all/19#楼室外钢梯/19#楼室外钢梯.xls"
SYS13 = "jx-2013-2004"


def test_backend_actually_flags_unpriced_for_page_to_highlight(tmp_path, monkeypatch):
    """页面按 flag="unpriced" 标黄——这里证明该 flag 在真实工程上真的会产出。

    做法：导入 19#楼样例，给一条清单挂一个不存在的定额号，组价后这条必须
    `status="未取到价"` + `flag="unpriced"`，且 `unpriced` 里带原因码。
    否则「页面标黄」就是给一个永不出现的分支写样式。

    环境说明：本机 python 目前没有 fastapi，接口层用例会 skip（不是新问题：
    既有的 `tests/test_web_v1_price.py` 同一原因也收集不了）。有 fastapi 的机器上必须真跑。
    """
    pytest.importorskip("fastapi", reason="接口层用例需要 fastapi（本机当前未安装）")
    from fastapi.testclient import TestClient

    from tools.web.app import app

    monkeypatch.setenv("JX_V1_PROJECT_ROOT", str(tmp_path / "v1_projects"))
    client = TestClient(app)
    r = client.post("/api/v1/import", json={"path": SAMPLE_2013, "system_id": SYS13})
    assert r.status_code == 200, r.text
    pid = r.json()["project_id"]

    bills = client.get("/api/v1/projects/%s/bills" % pid).json()["bills"]
    target = next(b for b in bills if b["quotas"])       # 挑一条已有套法的清单
    code = target["code"]
    put = client.put("/api/v1/projects/%s/bills/%s/quotas" % (pid, code),
                     json={"system_id": SYS13,
                           "quotas": [{"no": "ZZ-999", "name": "不存在的定额", "qty": "1"}]})
    assert put.status_code == 200, put.text

    got = client.post("/api/v1/projects/%s/price" % pid,
                      json={"system_id": SYS13, "profession": "金属结构制作安装工程"})
    assert got.status_code == 200, got.text
    body = got.json()
    row = next(b for b in body["bills"] if b["code"] == code)
    assert row["status"] == "未取到价", row
    assert row.get("flag") == "unpriced", row
    assert any(u["bill"] == code for u in body["unpriced"]), body["unpriced"]
    # 原因码要能定位（页面按码标注），不许只有一句中文
    assert any(u["reason_code"] for u in body["unpriced"]), body["unpriced"]


if __name__ == "__main__":       # pragma: no cover
    raise SystemExit(pytest.main([__file__, "-v"]))