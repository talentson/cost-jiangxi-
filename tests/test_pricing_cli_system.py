# -*- coding: utf-8 -*-
"""Task 8：`pricing_cli.py price` 的体系契约（界面侧）。

覆盖 Chief 2026-11-17 派工的四条：
  ① 表-04 表头写体系 id／清单标准／定额序列／费用文件／status；2024 必须「待核实」
  ② `--system` 与 JSON 内 `system_id` 不一致 → 退出 1，不覆盖不混算
  ③ 缺体系 → 退出 1
  ④ 缺定额、费率缺源、体系混用、恒等式不闭合 → 退出 1，**原因写 stderr**，不吐 Python 栈

为什么单独一个文件：`tests/test_pricing_cli_gbq_import.py` 此刻由数据侧改（Task 1 换样本），
`tests/test_pricing_cli.py` 由引擎侧在用，同一文件两头写必冲突。
"""
from __future__ import annotations

import json
import subprocess
import sys
from decimal import Decimal
from pathlib import Path

import openpyxl
import pytest

from tools.engine.pricing import FeeProgramError
from tools.model.project import BillItem, Project, QuotaItem, Section, Unit

ROOT = Path(__file__).resolve().parents[1]
CLI = ROOT / "tools" / "pricing_cli.py"
PYTHON = sys.executable


def _run(args: list[str]) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [PYTHON, str(CLI), *args],
        cwd=str(ROOT),
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )


def _payload(quotas: bool = True, **extra) -> dict:
    bill = BillItem(
        code="010101001001", name="平整场地", feature="", unit="m2",
        qty=Decimal("100"), price=Decimal("0"), amount=Decimal("0"),
    )
    if quotas:
        bill.quotas.append(QuotaItem(
            no="A1-1", name="人工平整场地", unit="100m2",
            qty=Decimal("100"), price=Decimal("0"), amount=Decimal("0"),
        ))
    project = Project(
        name="算例",
        units=[Unit(name="单位工程", sections=[Section(name="土石方工程", bills=[bill])])],
    )
    units = []
    for unit in project.units:
        sections = []
        for section in unit.sections:
            bills = []
            for b in section.bills:
                quotas = []
                for q in b.quotas:
                    quotas.append({
                        "no": q.no, "name": q.name, "unit": q.unit,
                        "qty": str(q.qty), "price": str(q.price),
                        "amount": str(q.amount),
                    })
                bills.append({
                    "code": b.code, "name": b.name, "feature": b.feature,
                    "unit": b.unit, "qty": str(b.qty), "price": str(b.price),
                    "amount": str(b.amount), "quotas": quotas,
                })
            sections.append({"name": section.name, "bills": bills})
        units.append({"name": unit.name, "sections": sections})
    payload = {"name": project.name, "units": units}
    payload.update(extra)
    return payload


def _write(path: Path, payload: dict) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    return path


def _header_pairs(path: Path) -> dict[str, str]:
    """表-04 抬头：第 1 列是标签、第 2 列是值、第 3 列为空的行。"""
    wb = openpyxl.load_workbook(path, data_only=True)
    try:
        ws = wb["表-04"]
        out = {}
        for row in ws.iter_rows(values_only=True):
            if row and row[0] and row[1] is not None and (len(row) < 3 or row[2] is None):
                out[str(row[0]).strip()] = str(row[1]).strip()
        return out
    finally:
        wb.close()


def _workbook_text(path: Path) -> str:
    wb = openpyxl.load_workbook(path, data_only=True)
    try:
        parts: list[str] = []
        for ws in wb.worksheets:
            parts.append(ws.title or "")
            for row in ws.iter_rows(values_only=True):
                for value in row:
                    if value is not None:
                        parts.append(str(value))
        return "\n".join(parts)
    finally:
        wb.close()


# ---------------------------------------------------------------- ② 不一致
def test_system_mismatch_exits_1_and_writes_no_table(tmp_path: Path):
    src = _write(tmp_path / "p2024.json", _payload(system_id="jx-2024-pending",
                                                   caliber="2024"))
    out = tmp_path / "mismatch.xlsx"
    r = _run(["price", str(src), "--system", "jx-2008-2004",
              "--profession", "建筑工程", "--out", str(out)])
    assert r.returncode == 1, r.stdout + r.stderr
    assert "不一致" in r.stderr, r.stderr
    assert "jx-2008-2004" in r.stderr and "jx-2024-pending" in r.stderr, r.stderr
    assert not out.exists(), "不一致时不得写表：写出来的会被当成那次组价的结论"


# ---------------------------------------------------------------- ③ 缺体系
def test_missing_system_exits_1(tmp_path: Path):
    src = _write(tmp_path / "nosys.json", _payload(caliber="2016"))
    out = tmp_path / "nosys.xlsx"
    r = _run(["price", str(src), "--profession", "建筑工程", "--out", str(out)])
    assert r.returncode == 1, r.stdout + r.stderr
    assert "未绑定体系" in r.stderr, r.stderr
    assert "jx-2024-pending" in r.stderr, "提示里必须列出合法 id，否则用户不知道能填什么"
    assert not out.exists()


# ---------------------------------------------------------------- ④ 缺定额价
def test_missing_quota_price_writes_reason_to_stderr(tmp_path: Path):
    """2017 序列无基价：A1-1 不在 jx-2017 —— 必须 rc=1 且把原因写到 stderr。"""
    src = _write(tmp_path / "p2017.json", _payload(system_id="jx-2013-2017"))
    out = tmp_path / "p2017.xlsx"
    r = _run(["price", str(src), "--system", "jx-2013-2017",
              "--profession", "建筑工程", "--out", str(out)])
    assert r.returncode == 1, r.stdout + r.stderr
    assert r.stderr.strip(), "rc=1 却不写原因：用户只会看到「失败」，不知道该找谁"
    assert "缺定额价" in r.stderr or "缺定额" in r.stderr, r.stderr
    assert "Traceback" not in r.stderr
    # 表仍写：缺项要在件里看得见，但抬头状态不得写成「可用」
    assert out.exists()
    # 同一件事同一措辞（Chief 2026-11-18）：2013 与 2024 都带原因
    assert _header_pairs(out).get("状态") == "缺定额价（该体系未取到任何定额价）", \
        _header_pairs(out).get("状态")


def test_stderr_header_status_matches_the_file(tmp_path: Path):
    """stderr 里那句「表-04 抬头状态=…」必须与件里抬头**同一个值**（防两个真相）。

    Chief 2026-11-18 实测抓到过：stderr 打「抬头状态=None」，而件里写的是「缺定额价」——
    命令行的说法与交付件不一致，用户按哪个核都说不清。
    """
    src = _write(tmp_path / "p2017.json", _payload(system_id="jx-2013-2017"))
    out = tmp_path / "p2017.xlsx"
    r = _run(["price", str(src), "--system", "jx-2013-2017",
              "--profession", "建筑工程", "--out", str(out)])
    assert r.returncode == 1, r.stdout + r.stderr
    in_file = _header_pairs(out).get("状态")
    line = [x for x in r.stderr.splitlines() if "表-04 抬头状态=" in x]
    assert line, r.stderr
    in_stderr = (line[0].split("表-04 抬头状态=", 1)[1]
                 .replace("（缺项明细见「缺项」页）。", "").strip())
    assert in_stderr != "None", "stderr 打了 None：那句话没取件里的值"
    assert in_stderr == in_file, "两个真相：stderr=%r 件里=%r" % (in_stderr, in_file)


def test_failure_output_separates_reason_from_note_and_caps_missing(tmp_path: Path):
    """原因与说明分开标注；缺项不逐条刷屏（12 条压到 10 条 + 余数 + 指路）。"""
    # 12 条挂不上的定额：走「全缺 → rc=1 → 表照落」这条，且必然触发截断
    quotas = [{"no": "A1-%d" % i, "name": "算例定额%d" % i, "unit": "m2",
               "qty": "1", "price": "0", "amount": "0"} for i in range(1, 13)]
    payload = {
        "name": "算例", "system_id": "jx-2013-2017", "caliber": "2013",
        "units": [{"name": "单位工程", "sections": [{"name": "土石方工程", "bills": [{
            "code": "010101001001", "name": "平整场地", "feature": "", "unit": "m2",
            "qty": "100", "price": "0", "amount": "0", "quotas": quotas}]}]}],
    }
    src = _write(tmp_path / "many.json", payload)
    out = tmp_path / "many.xlsx"
    r = _run(["price", str(src), "--system", "jx-2013-2017",
              "--profession", "建筑工程", "--out", str(out)])
    assert r.returncode == 1, r.stdout + r.stderr
    err = r.stderr
    assert "原因=" in err, err
    assert "说明=" in err, "note 是描述，要与失败原因分开标注"
    assert any(x.startswith("说明=2017 费用定额") for x in err.splitlines()), err
    assert not any("2017 费用定额" in x for x in err.splitlines() if x.startswith("原因=")), \
        "费用定额出处是说明，不该标成原因：%s" % err
    assert "缺项 12 条" in err or "缺项=12" in r.stdout, err
    assert err.count("  缺项 ") == 10, "明细只打 10 条：\n%s" % err
    assert "见件内「缺项」页" in err, "被截掉的缺项要指路"
    assert "（其余 2 条见件内「缺项」页）" in err, err
    assert "见件内「缺项」页" in r.stdout, "stdout 报告同样要指路：\n%s" % r.stdout


# ---------------------------------------------------------------- ① 2024
def test_2024_header_is_pending_and_has_no_regulation_fee(tmp_path: Path):
    """2024：整个体系取不到定额价 → rc=1（Chief 2026-11-18 裁决），但表仍如实标「待核实」。

    判据是**事实**（取到价 0 条），不是状态名；所以这里同时钉住两件事：
    退 1，且抬头不得说「可用」、不得出现「规费」。
    """
    src = _write(tmp_path / "p2024.json", _payload(system_id="jx-2024-pending",
                                                   caliber="2024"))
    out = tmp_path / "p2024.xlsx"
    r = _run(["price", str(src), "--system", "jx-2024-pending",
              "--profession", "建筑工程", "--out", str(out)])
    assert r.returncode == 1, ("2024 取不到任何定额价却退 0：\n" + r.stdout + r.stderr)
    assert r.stderr.strip(), "退 1 必须写出原因"
    head = _header_pairs(out)
    assert head.get("计价体系") == "jx-2024-pending"
    assert head.get("清单标准") == "GBT50500-2024"
    assert head.get("费用文件") == "gbt50500-2024-vat"
    assert "定额序列" in head, "报表必须有定额序列一行；2024 没有也要显式说明是空"
    assert head.get("状态", "").startswith("待核实"), head.get("状态")
    assert "未取到任何定额价" in head.get("状态", ""), \
        "抬头要说明为什么退 1，不能只写「待核实」让人以为是流程未走完"
    assert head.get("状态") != "可用"
    text = _workbook_text(out)
    assert "规费" not in text, "2024 口径没有「规费」这一项"
    assert "审定" not in text


# ---------------------------------------------------------------- ④ 体系混用
def test_fee_program_error_is_a_message_not_a_traceback(tmp_path: Path, monkeypatch):
    """引擎判体系混用会抛 FeeProgramError；CLI 必须转成 rc=1 + 中文原因。"""
    src = _write(tmp_path / "p2008.json", _payload(system_id="jx-2008-2004"))
    out = tmp_path / "boom.xlsx"

    import tools.pricing_cli as cli

    def _boom(*args, **kwargs):
        raise FeeProgramError("jx-2024-pending 出现本体系之外的费用键：规费")

    monkeypatch.setattr(cli, "price_project", _boom)
    code = cli.main(["price", str(src), "--system", "jx-2008-2004",
                     "--profession", "建筑工程", "--out", str(out)])
    assert code == 1, "体系混用必须退出 1"
    assert not out.exists(), "混用时不得留下半套表"


# ------------------------------------------------- ④ 不写半套假报表（真的那半截）
def test_identity_not_closing_writes_no_table(tmp_path: Path, monkeypatch, capsys):
    """恒等式不闭合 = 表里的数本身是错的；这种表落盘就是「半套假报表」。"""
    from tools.engine.pricing import PriceResult

    src = _write(tmp_path / "p2008.json", _payload(system_id="jx-2008-2004"))
    out = tmp_path / "no_close.xlsx"

    import tools.pricing_cli as cli

    def _bad(*args, **kwargs):
        # 2026-11-18 契约变更（引擎）：2008 的 check() 按**费用文件总造价行的 base 原文**重放，
        # 不再写死字母式（市政/园林那族是 `…+I−J+K`）。手工构造的 PriceResult 必须给出依据，
        # 否则 check() 显性报「没有依据」而不是返回一个假数字。
        r = PriceResult(profession="建筑工程", system_id="jx-2008-2004", total_key="M",
                        total_expr="A + B + C + D + E + F + G + H + I + J - K + L")
        r.fee = {"M": Decimal("100.00")}          # Σ组成项=0 → check=+100.00 不闭合
        r.status = "可用"
        return r

    monkeypatch.setattr(cli, "price_project", _bad)
    code = cli.main(["price", str(src), "--system", "jx-2008-2004",
                     "--profession", "建筑工程", "--out", str(out)])
    err = capsys.readouterr().err
    assert code == 1
    assert not out.exists(), "恒等式不闭合却落表：数与件都在，看起来就是一次成功组价"
    assert "恒等式不闭合" in err, err
    assert "check=100.00" in err, err


def test_missing_rate_source_writes_no_table(tmp_path: Path, monkeypatch, capsys):
    """费率缺源 → 费用行的数没有依据，不得落表。"""
    from tools.engine.pricing import PriceResult

    src = _write(tmp_path / "p2008.json", _payload(system_id="jx-2008-2004"))
    out = tmp_path / "norate.xlsx"

    import tools.pricing_cli as cli

    def _norate(*args, **kwargs):
        r = PriceResult(profession="建筑工程", system_id="jx-2008-2004", total_key="M",
                        total_expr="A + B + C + D + E + F + G + H + I + J - K + L")
        r.fee = {"A": Decimal("0.00"), "M": Decimal("0.00")}
        r.status = "费率缺源"
        r.note = "jx-2004-fee 未取到"
        return r

    monkeypatch.setattr(cli, "price_project", _norate)
    code = cli.main(["price", str(src), "--system", "jx-2008-2004",
                     "--profession", "建筑工程", "--out", str(out)])
    err = capsys.readouterr().err
    assert code == 1
    assert not out.exists(), "费率缺源的费用行不得落成报表"
    assert "费率缺源" in err, err
    assert "jx-2004-fee 未取到" in err, err


def test_no_quota_header_status_is_not_usable(tmp_path: Path):
    """清单未挂定额（无可组价项）：rc=1，且抬头不得写「可用」。

    表仍要落（既有契约：`tests/test_pricing_cli.py::test_import_and_price_roundtrip_fengyuan`
    要求 rc!=0 时件存在、且总造价行 == 引擎值），但抬头状态必须把「没算」写出来——
    rc=1 而件里写「可用」，就是让一个失败看起来像成功。
    """
    src = _write(tmp_path / "noquota.json", _payload(system_id="jx-2008-2004",
                                                     quotas=False))
    out = tmp_path / "noquota.xlsx"
    r = _run(["price", str(src), "--system", "jx-2008-2004",
              "--profession", "建筑工程", "--out", str(out)])
    assert r.returncode == 1, r.stdout + r.stderr
    assert out.exists(), "既有契约要求失败时件仍在（缺项页给人看）"
    st = _header_pairs(out).get("状态", "")
    assert st != "可用", "rc=1 却把抬头写成「可用」：件会冒充成功组价"
    assert ("无" in st) or ("缺" in st) or ("待" in st), st


# ------------------------------------------- 判事实不判状态名（Chief 2026-11-18）
def test_whole_system_unpriced_exits_1_in_both_systems(tmp_path: Path):
    """同一份工程（挂 1 条定额）以 2013 与 2024 跑：**两者都必须退 1**。

    旧判据认的是两个状态字符串（缺定额价／费率缺源），2024 的 status 是「待核实」，
    于是同一件事（整个体系取不到一条定额价）在 2013 退 1、在 2024 退 0。
    这条用例绑的是「取不到价」这个事实，不是状态名——所以换体系它照样红。
    """
    src = _write(tmp_path / "one.json", _payload(system_id="jx-2013-2017"))
    got = {}
    for sid in ("jx-2013-2017", "jx-2024-pending"):
        data = json.loads(src.read_text(encoding="utf-8"))
        data["system_id"] = sid
        data["caliber"] = "2013" if sid == "jx-2013-2017" else "2024"
        p = _write(tmp_path / ("one_%s.json" % sid), data)
        out = tmp_path / ("one_%s.xlsx" % sid)
        r = _run(["price", str(p), "--system", sid,
                  "--profession", "建筑工程", "--out", str(out)])
        got[sid] = (r.returncode, r.stderr)
    assert got["jx-2013-2017"][0] == 1, got["jx-2013-2017"][1]
    assert got["jx-2024-pending"][0] == 1, (
        "2024 一条价都没取到却退 0：同一件事两种结果。stderr=%s" % got["jx-2024-pending"][1])
    assert got["jx-2024-pending"][1].strip(), "退 1 必须给出原因"


def test_partial_missing_still_exits_0(tmp_path: Path):
    """部分缺项不退 1：只有「整个体系一条价都取不到」才算失败。

    这条是上一条的反面，防止有人把判据改成「只要 missing 非空就退 1」——
    那会让一条清单缺定额的工程全盘失败（缺项表本来就是给人看这个的）。
    """
    bill = BillItem(code="010101001001", name="平整场地", feature="", unit="m2",
                    qty=Decimal("100"), price=Decimal("0"), amount=Decimal("0"))
    bill.quotas.append(QuotaItem(no="A1-1", name="人工平整场地", unit="100m2",
                                 qty=Decimal("100"), price=Decimal("0"),
                                 amount=Decimal("0")))
    bill.quotas.append(QuotaItem(no="ZZ-999", name="不存在的定额", unit="m2",
                                 qty=Decimal("1"), price=Decimal("0"),
                                 amount=Decimal("0")))
    project = Project(name="算例", units=[Unit(name="单位工程", sections=[
        Section(name="土石方工程", bills=[bill])])])
    payload = {"name": project.name, "system_id": "jx-2008-2004",
               "units": [{"name": "单位工程", "sections": [{"name": "土石方工程", "bills": [{
                   "code": bill.code, "name": bill.name, "feature": bill.feature,
                   "unit": bill.unit, "qty": str(bill.qty), "price": "0",
                   "amount": "0", "quotas": [
                       {"no": q.no, "name": q.name, "unit": q.unit,
                        "qty": str(q.qty), "price": "0", "amount": "0"}
                       for q in bill.quotas]}]}]}]}
    src = _write(tmp_path / "partial.json", payload)
    out = tmp_path / "partial.xlsx"
    r = _run(["price", str(src), "--system", "jx-2008-2004",
              "--profession", "建筑工程", "--out", str(out)])
    assert r.returncode == 0, ("取到价的部分不该被判成体系失败：%s" % r.stderr)
    assert "缺项=1" in r.stdout, r.stdout


def test_table04_uses_fee_labels_and_order_from_result(tmp_path: Path):
    """表-04 的行名与行序必须取**该体系费用文件的原文**，不能查 CLI 里写死的代号表。

    根因（引擎 2026-11-19 查清）：`FEE_LABELS` 是照「建筑族·一般计税」那一份文件写死的，
    市政族 I/J/L 三行的原文名与它不同；44 个「专业×计税」组合里 35 个是真错位。
    引擎现在把行名随结果带出（`fee_labels` / `fee_order`），出件层照抄即可。
    """
    from tools.pricing_cli import write_table04
    from tools.engine.pricing import PriceResult

    r = PriceResult(profession="市政建筑工程", system_id="jx-2008-2004", total_key="M")
    r.fee = {"A": Decimal("100.00"), "I": Decimal("7.00"), "M": Decimal("107.00")}
    r.status = "可用"
    r.fee_labels = {"A": "直接工程费（市政）", "I": "安全文明施工费（市政原文）",
                    "M": "工程造价（市政原文）"}
    r.fee_order = ["I", "A", "M"]          # 行序也按文件，不按字母
    out = tmp_path / "labels.xlsx"
    write_table04(out, r, project_name="算例", profession="市政建筑工程",
                  caliber="2013", status=None)

    wb = openpyxl.load_workbook(out, data_only=True)
    ws = wb["表-04"]
    got = []
    for row in ws.iter_rows(values_only=True):
        if row and row[0] in ("A", "I", "M") and row[2] is not None:
            got.append((row[0], row[1]))
    wb.close()
    assert got == [("I", "安全文明施工费（市政原文）"),
                   ("A", "直接工程费（市政）"),
                   ("M", "工程造价（市政原文）")], got


def test_cross_lib_hit_is_disclosed_in_report_and_header(tmp_path: Path):
    """跨库取价必须披露（Chief 2026-11-19）：映射库≠命中库时，报告与表-04 抬头都要说出来。

    引擎侧 `_price_2008` 有跨库 fallback（主库取不到就按序试其余 4 库），
    5 库编号当前不交叠，所以不会「撞名取错」，但会「拿别的专业的价顶上来」——
    这正是禁止跨套借价要防的形态，因此只能进状态、不许静默。
    """
    from tools.pricing_cli import write_table04, format_price_report
    from tools.engine.pricing import PriceResult

    class _Fake(PriceResult):
        """只为测「披露」：引擎 2026-11-19 起 2008 的 check() 要求费用文件给出 total_expr，
        假结果没有程序上下文，这里把恒等式钉成 0（这条用例不判恒等式）。"""

        def check(self):
            return Decimal("0.00")

    r = _Fake(profession="建筑工程", system_id="jx-2008-2004", total_key="M")
    r.fee = {"A": Decimal("100.00"), "M": Decimal("100.00")}
    r.status = "可用"
    r.cross_lib_hits = [("010101001001", "A1-1", "tj2005", "zs2005")]
    out = tmp_path / "cross.xlsx"
    write_table04(out, r, project_name="算例", profession="建筑工程",
                  caliber="2013", status=None)

    head = _header_pairs(out)
    assert "跨库取价" in head, "表-04 抬头必须写出跨库取价，不能静默：%s" % head
    assert "tj2005" in head["跨库取价"] and "zs2005" in head["跨库取价"], head["跨库取价"]
    assert "跨库取价" in format_price_report(r), format_price_report(r)

    # 反向：没有跨库命中时不许出现这一行（否则每次出件都挂一句噪声）
    r2 = _Fake(profession="建筑工程", system_id="jx-2008-2004", total_key="M")
    r2.fee = {"A": Decimal("100.00"), "M": Decimal("100.00")}
    r2.status = "可用"
    out2 = tmp_path / "no_cross.xlsx"
    write_table04(out2, r2, project_name="算例", profession="建筑工程",
                  caliber="2013", status=None)
    assert "跨库取价" not in _header_pairs(out2)
    assert "跨库取价" not in format_price_report(r2)


def test_mixed_system_error_is_caught_not_a_traceback(tmp_path: Path, monkeypatch, capsys):
    """`MixedSystemError` 不是 `FeeProgramError` 的子类（它是 ValueError），必须单独接住。

    引擎 2026-11-19 在 `pricing.py:497` / `system_registry.py:85` 会抛它（清单/定额/费用不是
    一套合法组合、或工程已绑别的体系）。只 `except FeeProgramError` 会漏 → 甩 Python 栈。
    与 D2 同一类：异常类型不统一，「接住了」只对一半的病因成立。
    """
    from tools.engine.system_registry import MixedSystemError

    import tools.pricing_cli as cli

    src = _write(tmp_path / "p.json", _payload(system_id="jx-2008-2004"))
    out = tmp_path / "mixed.xlsx"

    def _boom(*a, **k):
        raise MixedSystemError("三元组不是一套合法组合：jx-2008-2004 + GB50500-2013 + jx-2017")
    monkeypatch.setattr(cli, "price_project", _boom)
    code = cli.main(["price", str(src), "--system", "jx-2008-2004",
                     "--profession", "建筑工程", "--out", str(out)])
    err = capsys.readouterr().err
    assert code == 1, "混体系必须退 1，不能崩"
    assert "Traceback" not in err, err
    assert "体系混用" in err, err
    assert not out.exists()


def test_program_errors_are_classified_three_ways(tmp_path: Path, monkeypatch, capsys):
    """体系级失败必须按**病因**出三种不同的尾巴（外援 D3，2026-11-19）。

    原来一句「未出表：混体系或费率缺源的数不能落成报表」同时盖三种病：
    ① 体系混用 ② 费率缺源 ③ **专业没有定额库映射**。
    第三种被归错类最要命——界面会当成「费率缺口」去补数据，而真正缺的是一条 PROFESSION_LIB 映射键。
    """
    from tools.engine.fee_program import FeeProgramError

    import tools.pricing_cli as cli
    from tools.engine import pricing as P

    src = _write(tmp_path / "p.json", _payload(system_id="jx-2008-2004"))

    def run_with(exc, profession):
        def _boom(*a, **k):
            raise exc
        monkeypatch.setattr(cli, "price_project", _boom)
        code = cli.main(["price", str(src), "--system", "jx-2008-2004",
                         "--profession", profession,
                         "--out", str(tmp_path / ("x_%d.xlsx" % abs(hash(profession))))])
        err = capsys.readouterr().err
        return code, err

    # ① 体系混用（引擎真类：MixedSystemError，不是 FeeProgramError 的子类）
    from tools.engine.system_registry import MixedSystemError
    c1, e1 = run_with(MixedSystemError("三元组不是一套合法组合：清单2008 + 定额2017"), "建筑工程")
    # ② 费率缺源
    c2, e2 = run_with(FeeProgramError("缺少 2004 取费程序：out\\取费程序_江西2004.csv（不得改用 2017 费率）"),
                      "建筑工程")
    # ③ 专业无映射（引擎真类：UnmappedProfessionError，cause=unmapped_profession）
    from tools.engine.pricing import UnmappedProfessionError
    assert "明挖工程" not in P.PROFESSION_LIB
    c3, e3 = run_with(UnmappedProfessionError(
        "明挖工程", "专业「明挖工程」尚无定额库映射（PROFESSION_LIB 未配置）"), "明挖工程")

    assert (c1, c2, c3) == (1, 1, 1)
    for e in (e1, e2, e3):
        assert "Traceback" not in e
    assert "体系混用" in e1, e1
    assert "费率缺源" in e2, e2
    assert "专业无映射" in e3, e3
    # 三种文案互不相同，且互不串味
    assert "专业无映射" not in e1 and "体系混用" not in e3
    assert "混体系或费率缺源" not in (e1 + e2 + e3), "那句盖三种病的旧尾巴必须消失"
    assert "PROFESSION_LIB" in e3, "第三种要说清缺的是映射键，不是费率数据"


def test_no_written_table_on_any_program_error(tmp_path: Path, monkeypatch):
    """三种病因都不许留半套表（沿用 2026-11-18 的判据，防止分类改动把这条丢了）。"""
    from tools.engine.fee_program import FeeProgramError

    import tools.pricing_cli as cli

    src = _write(tmp_path / "p.json", _payload(system_id="jx-2008-2004"))
    for i, msg in enumerate(("jx-2024-pending 出现本体系之外的费用键：规费",
                             "缺少 2004 取费程序：x",
                             "专业「明挖工程」尚无定额库映射（PROFESSION_LIB 未配置）")):
        out = tmp_path / ("n%d.xlsx" % i)

        def _boom(*a, **k):
            raise FeeProgramError(msg)
        monkeypatch.setattr(cli, "price_project", _boom)
        code = cli.main(["price", str(src), "--system", "jx-2008-2004",
                         "--profession", "建筑工程", "--out", str(out)])
        assert code == 1
        assert not out.exists(), "体系级失败却落了表：%s" % msg


def test_classifier_prefers_cause_over_profession_membership(tmp_path: Path, monkeypatch, capsys):
    """分类器要认 `exc.cause`，不能用「专业在不在 PROFESSION_LIB 键里」判事实。

    引擎 2026-11-19 给 PROFESSION_LIB 接了别名表：`园林工程` 不在键里，但经别名有库。
    于是「不在键里 ⇒ 无映射」会把「费率缺源」误归成「无映射」——又回到拿错对象归类。
    """
    from tools.engine.fee_program import FeeProgramError
    from tools.engine.pricing import PROFESSION_LIB, UnmappedProfessionError

    import tools.pricing_cli as cli

    src = _write(tmp_path / "p.json", _payload(system_id="jx-2008-2004"))

    # ① 别名专业（不在键里）＋费率缺源 → 必须归「费率缺源」，不是「专业无映射」
    assert "园林工程" not in PROFESSION_LIB
    def _rates(*a, **k):
        raise FeeProgramError("缺少 2004 取费程序：out\\取费程序_江西2004.csv（不得改用 2017 费率）")
    monkeypatch.setattr(cli, "price_project", _rates)
    cli.main(["price", str(src), "--system", "jx-2008-2004", "--profession", "园林工程",
              "--out", str(tmp_path / "a.xlsx")])
    e = capsys.readouterr().err
    assert "费率缺源" in e, e
    assert "专业无映射" not in e, "别名专业有库，不能因为不在键里就判无映射：%s" % e

    # ② 真无映射（专用异常带 cause）→ 必须归「专业无映射」
    def _unmapped(*a, **k):
        raise UnmappedProfessionError("明挖工程", "专业「明挖工程」尚无定额库映射（PROFESSION_LIB 未配置）")
    monkeypatch.setattr(cli, "price_project", _unmapped)
    cli.main(["price", str(src), "--system", "jx-2008-2004", "--profession", "明挖工程",
              "--out", str(tmp_path / "b.xlsx")])
    e2 = capsys.readouterr().err
    assert "专业无映射" in e2, e2


def test_partial_fee_items_are_disclosed_not_refused(tmp_path: Path, monkeypatch, capsys):
    """`missing_items` 非空 → **披露、不拒出件**（Chief 2026-11-19 09:58 裁决）。

    我上一版曾按 `total_complete()` 把它当闸门（退 1、不出件），那是过度：
    市政/园林那三项是源件空行，拒出会把该出件的族一律挡掉。
    现在：rc 仍由 `fee_missing`/恒等式/费率缺源决定，`missing_items` 只披露。
    """
    from tools.engine.pricing import PriceResult

    import tools.pricing_cli as cli

    src = _write(tmp_path / "p.json", _payload(system_id="jx-2008-2004"))
    out = tmp_path / "partial.xlsx"

    class _Partial(PriceResult):
        def check(self):
            return Decimal("0.00")

    def _partial(*a, **k):
        r = _Partial(profession="建筑工程", system_id="jx-2008-2004", total_key="M")
        r.fee = {"A": Decimal("100.00"), "M": Decimal("100.00")}
        r.status = "费率部分缺源"
        r.missing_items = ["其他组织措施项目费", "工程排污费、其他规费"]
        return r

    monkeypatch.setattr(cli, "price_project", _partial)
    code = cli.main(["price", str(src), "--system", "jx-2008-2004",
                     "--profession", "建筑工程", "--out", str(out)])
    captured = capsys.readouterr()
    assert code == 0, "源件空行不该拒出件：%s" % captured.err
    assert out.exists()
    assert "按0计" in captured.out, captured.out


def test_complete_result_still_exits_0_and_writes_table(tmp_path: Path, monkeypatch):
    """反面：组成项齐全（total_complete=True）→ 照旧 rc=0、照旧出件。"""
    from tools.engine.pricing import PriceResult

    import tools.pricing_cli as cli

    src = _write(tmp_path / "p.json", _payload(system_id="jx-2008-2004"))
    out = tmp_path / "ok.xlsx"

    class _OK(PriceResult):
        def check(self):
            return Decimal("0.00")

    def _ok(*a, **k):
        r = _OK(profession="建筑工程", system_id="jx-2008-2004", total_key="M")
        r.fee = {"A": Decimal("100.00"), "M": Decimal("100.00")}
        r.status = "可用"
        return r

    monkeypatch.setattr(cli, "price_project", _ok)
    code = cli.main(["price", str(src), "--system", "jx-2008-2004",
                     "--profession", "建筑工程", "--out", str(out)])
    assert code == 0, code
    assert out.exists()


def test_source_empty_rows_are_zero_with_backing_not_missing(tmp_path: Path):
    """源件空行 → 按 0 计 + 背书，**不是缺源、不拒出件**（Chief 2026-11-19 09:58 裁决）。

    市政/园林这三项（其他组织措施项目费／工程排污费／其他规费）在费用程序里有行，
    源件该行 rate 与 base 都是空的；写成「缺源·不出数」等于把源件的空行说成我们的缺口。
    """
    src = _write(tmp_path / "p.json", _payload(system_id="jx-2008-2004"))
    out = tmp_path / "sz.xlsx"
    r = _run(["price", str(src), "--system", "jx-2008-2004",
              "--profession", "市政建筑工程", "--out", str(out)])
    assert r.returncode == 0, r.stdout + r.stderr
    assert out.exists(), "源件空行不该拒出件"
    assert "按0计" in r.stdout, r.stdout
    # 判定落在「披露行」与「行值标记」上：引擎的 status 名本身含「费率部分缺源」，不能当措辞判据
    clue = [l for l in r.stdout.splitlines() if "按0计" in l][0]
    assert "缺源" not in clue, "把源件空行说成缺源：%s" % clue
    assert "缺源·不出数" not in r.stdout, r.stdout

    wb = openpyxl.load_workbook(out, data_only=True)
    ws = wb["表-04"]
    rows = {}
    for row in ws.iter_rows(values_only=True):
        if row and row[0] and row[2] is not None and str(row[0]) != "金额":
            rows[str(row[1])] = str(row[2])
    wb.close()
    hit = [k for k in rows if "其他组织措施" in k or "排污" in k]
    assert hit, "这三项的行必须还在件里（按 0 计，不是删掉）：%s" % list(rows)[:12]
    for k in hit:
        assert rows[k] == "0.00", "源件空行应写 0.00：%s=%s" % (k, rows[k])
        assert "缺源" not in rows[k]


def test_whitelisted_cross_lib_is_not_disclosed(tmp_path: Path):
    """白名单内的跨专业分册：件里不出「跨库取价」行，也不把可信度压成「受限」。

    Chief 2026-11-19 定的形态（前缀判据 + 专业允许的定额族白名单）：
    建筑工程套 B5-259（刷防锈漆）、B1-1（找平层）本来就该去装饰分册取——B 系只存在于 zs2005，
    这是分册分工，不是借价。所以：
      · `cross_lib_hits` 对白名单内**不报**；
      · `trust_level` 不再因它降到「受限」，只剩「进项未回填」这一条（→ 可用·含已知偏差（进项））。
    判据跑真实件（nas 样本），不是构造出来的假结果。
    """
    sample = ROOT / "samples" / "nas_工程样本" / "建筑工程.xls"
    if not sample.is_file():
        pytest.skip("缺真实样本：%s" % sample)
    j = tmp_path / "w.json"
    x = tmp_path / "w.xlsx"
    imp = _run(["import", str(sample), "--out", str(j), "--system", "jx-2008-2004"])
    assert imp.returncode == 0, imp.stderr
    r = _run(["price", str(j), "--system", "jx-2008-2004",
              "--profession", "建筑工程", "--out", str(x)])
    assert r.returncode == 0, r.stdout + r.stderr

    head = _header_pairs(x)
    assert head.get("金额可信度") == "可用·含已知偏差（进项）", \
        "白名单内的分册分工不该把可信度压成受限：%s" % head.get("金额可信度")
    assert "跨库取价" not in head, "白名单内不该再报跨库：%s" % head.get("跨库取价")
    assert "跨库取价" not in r.stdout, r.stdout
    # 进项那一条仍必须在（判据只该废掉「跨库压档」，不能连带把进项披露也弄没）
    assert "税务披露" in head and "进项税额未计取" in head["税务披露"], head


def test_real_rates_are_not_zero_for_professions_that_have_them(tmp_path: Path):
    """反向守卫（Chief 2026-11-19 09:58 ③）：建筑族「工程排污费」有真费率 ⇒ 出件里不许是 0.00。

    一旦有人「把三项统一按 0 计」，这条会红——这正是那个改动会踩的边。
    用真实样本（48 清单）跑，小算例只有 2 元时会被四舍五入成 0.00，不能当判据。
    """
    sample = ROOT / "samples" / "nas_工程样本" / "建筑工程.xls"
    if not sample.is_file():
        pytest.skip("缺真实样本：%s" % sample)
    j = tmp_path / "real.json"
    x = tmp_path / "real.xlsx"
    imp = _run(["import", str(sample), "--out", str(j), "--system", "jx-2008-2004"])
    assert imp.returncode == 0, imp.stderr
    r = _run(["price", str(j), "--system", "jx-2008-2004",
              "--profession", "建筑工程", "--out", str(x)])
    assert r.returncode == 0, r.stdout + r.stderr

    wb = openpyxl.load_workbook(x, data_only=True)
    ws = wb["表-04"]
    got = {}
    for row in ws.iter_rows(values_only=True):
        if row and row[0] and row[2] is not None and str(row[0]) != "金额":
            got[str(row[1])] = row[2]
    wb.close()
    val = next((v for k, v in got.items() if "排污" in k), None)
    assert val is not None, "建筑族的「工程排污费」行不该消失：%s" % list(got)[:15]
    assert Decimal(str(val)) != Decimal("0.00"), \
        "建筑族有真费率（Chief 实测 0.05），这行写 0.00 就是把它跟着市政一起按空行处理了"


def test_tax_note_and_trust_level_are_disclosed(tmp_path: Path):
    """进项披露 + 金额可信度四档（Chief 2026-11-19 裁决；引擎 `trust_level()`）。

    四档：可用 ／ 可用·含已知偏差（进项）／ 受限 ／ 不可用。
    **只差进项**时不再一律判「不可用」——那是已知偏差、方向与上限可给出；
    未知缺口（`missing_items` 去掉源件空行后仍非空）才算不可用。
    反向：都没有时落「可用」，且不出现「税务披露」行（每份件挂两句噪声也是错）。
    """
    from tools.pricing_cli import write_table04, format_price_report
    from tools.engine.pricing import PriceResult

    class _Tax(PriceResult):
        def check(self):
            return Decimal("0.00")

    # ① 只差进项 → 可用·含已知偏差（进项）
    r = _Tax(profession="建筑工程", system_id="jx-2008-2004", total_key="M")
    r.fee = {"A": Decimal("100.00"), "M": Decimal("100.00")}
    r.status = "可用"
    r.tax_input_missing = ["CLJXSJ", "ZCJXSJ", "SBJXSJ", "JXJXSJ"]
    out = tmp_path / "tax.xlsx"
    write_table04(out, r, project_name="算例", profession="建筑工程", caliber="2013",
                  status=None)
    head = _header_pairs(out)
    assert head.get("金额可信度") == "可用·含已知偏差（进项）", head.get("金额可信度")
    assert "进项税额" in head.get("税务披露", ""), head.get("税务披露")
    assert "结构性偏高" in head["税务披露"], head["税务披露"]
    rep = format_price_report(r)
    assert "金额可信度=可用·含已知偏差（进项）" in rep, rep

    # ② 有未解决缺源费项 → 不可用（源件空行要扣掉，那条已由 Chief 裁决为「按 0 计」）
    r2 = _Tax(profession="建筑工程", system_id="jx-2008-2004", total_key="M")
    r2.fee = {"A": Decimal("100.00"), "M": Decimal("100.00")}
    r2.status = "费率缺源"
    r2.missing_items = ["其他组织措施项目费"]
    out2 = tmp_path / "bad.xlsx"
    write_table04(out2, r2, project_name="算例", profession="建筑工程", caliber="2013",
                  status=None)
    assert _header_pairs(out2).get("金额可信度") == "不可用", _header_pairs(out2)

    # ③ 什么都没有 → 可用，且不加「税务披露」行
    r3 = _Tax(profession="建筑工程", system_id="jx-2008-2004", total_key="M")
    r3.fee = {"A": Decimal("100.00"), "M": Decimal("100.00")}
    r3.status = "可用"
    out3 = tmp_path / "clean.xlsx"
    write_table04(out3, r3, project_name="算例", profession="建筑工程", caliber="2013",
                  status=None)
    head3 = _header_pairs(out3)
    assert "税务披露" not in head3
    assert head3.get("金额可信度") == "可用", head3.get("金额可信度")


def test_trust_level_is_rendered_not_hardcoded(tmp_path: Path):
    """出件层只**渲染**引擎给的档位，不许自己写死「受限」或「可用」。

    背景（外援 2026-11-19）：`cross_lib_hits` 的判据说要改成按编码前缀分档——
    建筑工程套 B5-259（刷防锈漆）本来就该去装饰分册取，属分册分工、不是借价。
    判据一改，同一种工程的可信度就会从「受限」变成「可用·含已知偏差（进项）」。
    **出件层若把档位写死，判据改对了这边还报旧话**——所以这里逐个档位都摆一遍。
    """
    from tools.pricing_cli import write_table04
    from tools.engine.pricing import PriceResult

    levels = ["可用", "可用·含已知偏差（进项）", "受限", "不可用"]
    for i, lv in enumerate(levels):
        class _R(PriceResult):
            def check(self):
                return Decimal("0.00")

            def trust_level(self, _lv=lv):
                return _lv

        r = _R(profession="建筑工程", system_id="jx-2008-2004", total_key="M")
        r.fee = {"A": Decimal("1.00"), "M": Decimal("1.00")}
        r.status = "可用"
        out = tmp_path / ("lv%d.xlsx" % i)
        write_table04(out, r, project_name="算例", profession="建筑工程",
                      caliber="2013", status=None)
        assert _header_pairs(out).get("金额可信度") == lv, (lv, _header_pairs(out))


def test_price_diff_note_and_its_retirement(tmp_path: Path):
    """价差口径披露：引擎没接线时用界面侧临时口径；引擎给了 `price_diff_note()` 就照抄。

    为什么这条要能自己红：`PRICE_DIFF_FALLBACK` 说的是「未接入价差」。
    哪天引擎把价差接进 `price_project` 却没提供 `price_diff_note()`，这句话就变成假话——
    所以第三个断言直接读引擎源码：**接线一出现，这条用例就红**，逼着把它换掉。
    """
    from tools.pricing_cli import write_table04, format_price_report, PRICE_DIFF_FALLBACK
    from tools.engine.pricing import PriceResult

    class _R(PriceResult):
        def check(self):
            return Decimal("0.00")

    # ① 引擎未接线（当前状态）→ 2008 件里出临时口径
    r = _R(profession="建筑工程", system_id="jx-2008-2004", total_key="M")
    r.fee = {"A": Decimal("1.00"), "M": Decimal("1.00")}
    out = tmp_path / "d1.xlsx"
    write_table04(out, r, project_name="算例", profession="建筑工程", caliber="2013",
                  status=None)
    head = _header_pairs(out)
    assert head.get("价差口径") == PRICE_DIFF_FALLBACK, head.get("价差口径")
    assert "未接入价差" in head["价差口径"]
    assert "价差口径=未接入价差" in format_price_report(r)

    # ② 引擎给了就照抄（临时口径自动让位）
    class _R2(_R):
        def price_diff_note(self):
            return "人工价差已接入（×2.5532），材料/机械未接"

    r2 = _R2(profession="建筑工程", system_id="jx-2008-2004", total_key="M")
    r2.fee = {"A": Decimal("1.00"), "M": Decimal("1.00")}
    out2 = tmp_path / "d2.xlsx"
    write_table04(out2, r2, project_name="算例", profession="建筑工程", caliber="2013",
                  status=None)
    head2 = _header_pairs(out2)
    assert head2.get("价差口径") == "人工价差已接入（×2.5532），材料/机械未接", head2.get("价差口径")
    assert "未接入价差" not in head2["价差口径"], "引擎给了就不许再叠加旧口径"

    # ③ 自毁开关：引擎源码里出现价差接线，而本处仍用回退 → 红
    import inspect
    from tools.engine import pricing as P
    src = inspect.getsource(P.price_project)
    wired = "price_diff" in src
    if wired:
        assert hasattr(P.PriceResult, "price_diff_note"), (
            "引擎已把价差接进 price_project，但没提供 price_diff_note()："
            "出件层会继续打「未接入价差」这句假话——请引擎补字段，界面删回退")


# ---------------------------------------------------------------- 表头五项
def test_2008_header_records_system_fields(tmp_path: Path):
    src = _write(tmp_path / "p2008.json", _payload(system_id="jx-2008-2004"))
    out = tmp_path / "p2008.xlsx"
    r = _run(["price", str(src), "--system", "jx-2008-2004",
              "--profession", "建筑工程", "--out", str(out)])
    assert r.returncode == 0, r.stdout + r.stderr
    head = _header_pairs(out)
    assert head.get("计价体系") == "jx-2008-2004"
    assert head.get("清单标准") == "GB50500-2008"
    assert head.get("定额序列") == "jx-2004"
    assert head.get("费用文件") == "jx-2004-fee"
    assert head.get("状态"), "状态行不能为空"
