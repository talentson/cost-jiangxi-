# -*- coding: utf-8 -*-
"""一周演示：一条命令跑通「环境自检 → 对账 → 归因 → 成果书 → 送审审定对比」。

给客户/审计组演示时只敲一句::

    TEMP=D:/dsh/_pt TMP=D:/dsh/_pt PYTHONUTF8=1 ./.venv/Scripts/python.exe -c \
        "from tools.demo_week import run; print(run('out/演示'))"

或在页面上点「一键演示」（``POST /api/cost/demo``）。

设计口径（为什么这样串）
------------------------
1. **五步顺序固定**：``doctor → reconcile → explain → report → compare``。
   前一步的输出是后一步的输入，链条断了后面的数就没有意义。
2. **任一步 FAIL 立刻停**：后续步骤既不执行、也不出现在 ``步骤`` 里——
   演示的价值是「坏在哪一步、为什么」，不是跑完一堆脏数据再宣布全绿。
   异常同样转成 FAIL 并原样带出异常文本（不静默吞掉）。
3. **每一步都要给结论，不写「OK」了事**：摘要里必须是能被人复算的数字
   （差额、项数、合计、行数），否则演示等于念了一遍函数名。
4. **数字是什么就写什么**：合盛路含覆盖口径下合计差额 0.00 是「引用源表 1 项」
   换来的，所以摘要必须同时给出全复算差额 18,708.75 与造价层面 20,392.54；
   只报 0.00 就是把「引用」说成「复算一致」。
   同理，第 3 步归因摘要**必须写明口径**（「归因（全复算口径）…」）：它的
   20,392.54 与第 2 步的 0.00 不是同一个账算出来的，不写口径就是自相矛盾。
5. **``可盖章`` 不是合规结论**：它只代表「没有行因缺数被排除」。对比表里这一句
   写进口径行，页面与报告都沿用同一措辞。
6. **演示数据固定取夹具**：``tests/fixtures_heshenglu.py`` 的合盛路三专业工程做对账，
   ``tests/fixtures_audit.py`` 的 MIXED 六种情形做送审/审定对比。演示不许依赖
   现场数据，否则「给我看一遍」每次都看不一样的东西。

产物（都落在 ``demo_dir`` 下）::

    doctor     → 无
    reconcile  → 无（数字在摘要里）
    explain    → 无（归因在摘要里，逐行依据见 Task 4 的报告）
    report     → 造价成果书.xlsx（八表：表-03/04/07/08/09/11/12/13）
    compare    → 送审审定对比.xlsx（逐项对比 / 合计 / TOP审减）

``材料询价单.xlsx`` 不在本链里出：它要走 ``pending_materials`` 全表扫描，
慢且依赖现场库状态，放进演示会让「一条命令跑通」变成「一条命令等三分钟」。
需要询价单就走 ``/api/cost/inquiry-sheet``（页面「导出询价单」）。
"""
from __future__ import annotations

import importlib.util
import os
import time

from tools.engine import fee_engine
from tools.engine.audit_compare import compare
from tools.engine.cost_report import export_standard
from tools.engine.diff_cause import explain
from tools.engine.doctor import check
from tools.engine.reconcile import reconcile

__all__ = ["run", "STEPS", "PENDING"]

#: 步骤名与顺序（lead 裁定；测试按这个列表断言，改一个字都会红）
STEPS = ("doctor", "reconcile", "explain", "report", "compare")

#: 归因模块里「证据不足」的取值，用来数待核行数
PENDING = "待核"

#: 仓库根（本文件位于 tools/demo_week.py）
REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

#: 演示产物文件名
REPORT_NAME = "造价成果书.xlsx"
COMPARE_NAME = "送审审定对比.xlsx"

#: 对比表 sheet 名
COMPARE_SHEETS = ("逐项对比", "合计", "TOP审减")

#: 对比表口径行（``可盖章`` 的边界必须写在表上，不能只写在文档里）
COMPARE_SCOPE_NOTE = (
    "审减额 = 送审金额 − 审定金额，一律带符号：正数=审减，负数=审增；"
    "审减率% = 审减额 ÷ 送审金额 × 100；"
    "「可盖章」只表示没有行因金额缺失被排除，不代表数字真实或结论正确。"
)


# ---------------------------------------------------------------- 小工具

def _money(value) -> str:
    """金额显示：None 显式写成「—」，不冒充 0.00。"""
    if value is None:
        return "—"
    return "{:,.2f}".format(float(value))


def _load_fixture(name: str):
    """按路径加载 ``tests/<name>.py``。

    ``tests/`` 不是包（没有 ``__init__.py``，靠命名空间包也能导入，但那依赖
    sys.path 的当前状态），演示链不该被这种环境细节搞崩，所以直接按文件路径加载。
    """
    path = os.path.join(REPO_ROOT, "tests", name + ".py")
    spec = importlib.util.spec_from_file_location("_demo_fixture_" + name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _doctor_summary(reading: dict) -> str:
    """自检摘要：点名解释器版本与四项读数。"""
    interp = reading.get("解释器") or {}
    libs = reading.get("库") or {}
    dbs = reading.get("数据库") or {}
    temp = reading.get("临时目录") or {}
    missing = [k for k, v in libs.items() if v == "缺失" or v is None]
    db_ok = sum(1 for v in dbs.values() if v)
    return ("解释器 %s（下限 %d.%d %s）；库 %d 项%s；数据库 %d/%d 可读；临时目录 %s 可写" % (
        interp.get("版本") or "未知",
        3, 12,
        "满足" if interp.get("满足下限") else "不满足",
        len(libs),
        "（缺失：%s）" % "、".join(missing) if missing else "全在",
        db_ok, len(dbs),
        (temp.get("路径") or "未设置") if temp.get("可写") else "不可写",
    ))


def _doctor_failure(reading: dict) -> str:
    """不全绿时点名是哪件硬项坏了——「自检没过」这句话没有可操作性。"""
    why = []
    interp = reading.get("解释器") or {}
    if not interp.get("满足下限"):
        why.append("解释器 %s 低于 3.12 下限" % (interp.get("版本") or "未知"))
    temp = reading.get("临时目录") or {}
    if not temp.get("可写"):
        why.append("临时目录不可写（%s）" % (temp.get("路径") or "TEMP/TMP 未设置"))
    for rel, ok in (reading.get("数据库") or {}).items():
        if not ok:
            why.append("数据库不可读 %s" % rel)
    return "环境自检不合格：" + ("；".join(why) or "全绿=False 但未列出坏项")


def _reconcile_summary(result: dict) -> str:
    """对账摘要：含覆盖差额 + 全复算差额 + 造价层面差额，三个数一个不许藏。"""
    return ("对账 %d 项：合计差额 %s（含源表措施费覆盖），全复算差额 %s，"
            "工程造价层面差 %s；引用源表 %d 项。%s" % (
                len(result.get("各项") or []),
                _money(result.get("合计差额")),
                _money(result.get("全复算差额")),
                _money(result.get("全复算工程造价差额")),
                int(result.get("引用项数") or 0),
                str(result.get("结论") or "").strip(),
            ))


def _explain_summary(causes: list) -> str:
    """归因摘要：口径 + 行数、待核行数、最大差额项——审计组长只问这几件事。

    口径必须写：第 2 步的「合计差额 0.00」是含覆盖口径、这一步的「最大差额
    20,392.54」是全复算口径。两个数口径不同，不写口径就是让读者以为系统自己
    前后矛盾（终审补修问题 2）。口径取 ``explain()`` 每条记录自带的那个字段，
    不在这里另算一遍 —— 另算一遍就是又一个事实源。
    """
    pending = [c for c in causes if c.get("可能原因") == PENDING]
    moved = [c for c in causes if c.get("差额")]
    biggest = max(moved, key=lambda c: abs(float(c["差额"])), default=None)
    calibers = list(dict.fromkeys(str(c.get("口径") or "") for c in causes))
    calibers = [c for c in calibers if c]
    if len(calibers) == 1:
        caliber = "%s口径" % calibers[0]
    elif calibers:
        caliber = "口径不一（%s）" % "、".join(calibers)
    else:
        # 取不到就明说，不默认成「全复算」——那正是这次要修的那个病
        caliber = "口径未标（explain 未返回口径字段）"
    head = "归因（%s）%d 行：有差额 %d 行、待核 %d 行" % (
        caliber, len(causes), len(moved), len(pending))
    if biggest is not None:
        head += "；最大差额 %s %s（%s）" % (
            biggest.get("项") or "", _money(biggest.get("差额")),
            biggest.get("可能原因") or PENDING)
    if pending:
        head += "；待核项：%s" % "、".join(str(c.get("项") or "") for c in pending)
    return head


def _measure_self_computed(result: dict):
    """从全复算明细里取「措施费 引擎自算值」，取不到就返回 None（不猜）。"""
    for row in result.get("全复算各项") or []:
        if str(row.get("项") or "") == "措施费":
            got = row.get("算得")
            return None if got is None else float(got)
    return None


# ---------------------------------------------------------------- 对比表

def _write_compare_xlsx(result: dict, path: str) -> str:
    """把 ``compare()`` 的结果写成三张表。数字写数值，不写格式化字符串。"""
    from openpyxl import Workbook

    wb = Workbook()

    ws = wb.active
    ws.title = COMPARE_SHEETS[0]
    ws.append(["编码", "名称", "送审金额", "审定金额", "审减额", "审减率%", "原因"])
    for row in result.get("明细") or []:
        ws.append([row.get("编码"), row.get("名称"), row.get("送审金额"),
                   row.get("审定金额"), row.get("审减额"), row.get("审减率%"),
                   row.get("原因")])

    ws = wb.create_sheet(COMPARE_SHEETS[1])
    ws.append(["指标", "数值"])
    excluded = result.get("未计入金额") or {}
    for key, value in (
        ("送审合计", result.get("送审合计")),
        ("审定合计", result.get("审定合计")),
        ("审减合计", result.get("审减合计")),
        ("审增合计", result.get("审增合计")),
        ("审增行数", int(result.get("审增行数") or 0)),
        ("未计入合计行数", int(result.get("未计入合计行数") or 0)),
        ("未计入金额-送审", excluded.get("送审")),
        ("未计入金额-审定", excluded.get("审定")),
        ("可盖章", bool(result.get("可盖章"))),
        ("TOP候选行数", int(result.get("TOP候选行数") or 0)),
        ("TOP已截断", bool(result.get("TOP已截断"))),
    ):
        ws.append([key, value])
    ws.append(["口径", COMPARE_SCOPE_NOTE])

    ws = wb.create_sheet(COMPARE_SHEETS[2])
    ws.append(["名次", "编码", "名称", "审减额", "审减率%", "原因"])
    for i, row in enumerate(result.get("TOP") or [], 1):
        ws.append([i, row.get("编码"), row.get("名称"), row.get("审减额"),
                   row.get("审减率%"), row.get("原因")])

    wb.save(path)
    return path


def _compare_summary(result: dict) -> str:
    """对比摘要：三个合计 + 审增 + 未计入行数 + 可盖章的正确读法。"""
    return ("送审 %s / 审定 %s → 审减 %s（审增合计 %s，审增 %d 行）；"
            "未计入合计 %d 行（金额缺失，不计入但仍列出）；可盖章=%s"
            "（只表示无行因缺数被排除，不是合规结论）；TOP候选 %d 条%s" % (
                _money(result.get("送审合计")),
                _money(result.get("审定合计")),
                _money(result.get("审减合计")),
                _money(result.get("审增合计")),
                int(result.get("审增行数") or 0),
                int(result.get("未计入合计行数") or 0),
                "是" if result.get("可盖章") else "否",
                int(result.get("TOP候选行数") or 0),
                "（已截断）" if result.get("TOP已截断") else "",
            ))


# ---------------------------------------------------------------- 主链

def run(demo_dir: str) -> dict:
    """依次跑五步，返回 ``{"步骤": [...], "全绿": bool, "耗时秒": float}``。

    每条步骤记录：``{"步骤", "状态", "摘要", "产物"}``；``状态`` 只有 ``OK`` / ``FAIL``，
    ``产物`` 是文件绝对路径或 ``None``。任一步 FAIL 立即返回，``步骤`` 里不再出现
    后续步骤，也不会生成任何后续产物。
    """
    started = time.perf_counter()
    root = os.path.abspath(str(demo_dir))
    steps: list[dict] = []

    def stop(name: str, reason: str) -> dict:
        steps.append({"步骤": name, "状态": "FAIL", "摘要": reason, "产物": None})
        return {"步骤": steps, "全绿": False,
                "耗时秒": round(time.perf_counter() - started, 3)}

    def ok(name: str, summary: str, artifact=None) -> None:
        steps.append({"步骤": name, "状态": "OK", "摘要": summary, "产物": artifact})

    # ---- 1/5 环境自检 -------------------------------------------------
    try:
        reading = check()
    except Exception as exc:                                  # noqa: BLE001
        return stop("doctor", "环境自检抛异常：%s: %s" % (type(exc).__name__, exc))
    if not reading.get("全绿"):
        return stop("doctor", _doctor_failure(reading))
    ok("doctor", _doctor_summary(reading))

    # ---- 2/5 全复算对账 -----------------------------------------------
    # 夹具加载也必须在 try 里：夹具丢了/语法错时异常不许逃出 run()，否则调用方
    # 拿到的是堆栈而不是「坏在哪一步」——契约是无论如何都返回 dict。
    try:
        fixture = _load_fixture("fixtures_heshenglu")
        project = fixture.HESHENGLU_PROJECT
        target = getattr(fixture, "HESHENGLU_TARGET", None)
    except Exception as exc:                                  # noqa: BLE001
        return stop("reconcile", "夹具加载失败（fixtures_heshenglu）：%s: %s"
                    % (type(exc).__name__, exc))
    if not isinstance(project, dict) or not project.get("units"):
        return stop("reconcile", "夹具 fixtures_heshenglu 里没有可对账的 HESHENGLU_PROJECT/units")
    try:
        result = reconcile(project, target)
    except Exception as exc:                                  # noqa: BLE001
        return stop("reconcile", "对账抛异常：%s: %s" % (type(exc).__name__, exc))
    if not result.get("各项"):
        return stop("reconcile", "对账没有产出任何行：对账表为空，后面三步无从谈起")
    ok("reconcile", _reconcile_summary(result))

    # ---- 3/5 差额归因 -------------------------------------------------
    try:
        causes = explain(result)
    except Exception as exc:                                  # noqa: BLE001
        return stop("explain", "归因抛异常：%s: %s" % (type(exc).__name__, exc))
    if not causes:
        return stop("explain", "归因结果为空：对账有 %d 行却一行都没归因"
                    % len(result.get("各项") or []))
    ok("explain", _explain_summary(causes))

    # ---- 4/5 造价成果书 -----------------------------------------------
    try:
        os.makedirs(root, exist_ok=True)
        computed = fee_engine.compute_multi(
            list(project.get("units") or []),
            tax_mode=project.get("计税") or "一般计税",
            region=project.get("地区") or "在市区",
            tax_rate_override=project.get("税率"),
            standard=project.get("标准") or "2017",
            measure_override=project.get("措施费覆盖"),
        )
        report_path = os.path.join(root, REPORT_NAME)
        export_standard(computed, report_path)
    except Exception as exc:                                  # noqa: BLE001
        return stop("report", "成果书导出抛异常：%s: %s" % (type(exc).__name__, exc))
    if not os.path.isfile(report_path):
        return stop("report", "成果书导出后文件不存在：%s" % report_path)

    measure_src = project.get("措施费覆盖")
    measure_self = _measure_self_computed(result)
    if measure_src is not None and measure_self is not None:
        # 方向写清楚：引擎自算值比源表多出来的那部分，就是全复算差额
        caveat = ("；表-11 措施费 %s 标 copied_from_source（引擎自算 %s，比源表多 %s）" % (
            _money(measure_src), _money(measure_self),
            _money(round(float(measure_self) - float(measure_src), 2))))
    else:
        # 算不出来就明说：静默省略会让读者以为「没有差额」，比报错更坏
        caveat = "；⚠ 无法计算全复算差额：%s" % (
            "全复算明细里没有措施费行，引擎自算值取不到"
            if measure_self is None else "项目未给「措施费覆盖」，本次不是覆盖口径")
    ok("report", "八表已出（表-03/04/07/08/09/11/12/13）：工程总造价 %s 元"
                 "（税前 %s + 税金 %s）%s" % (
                     _money(computed.get("费用合计")),
                     _money(computed.get("税前工程造价")),
                     _money(computed.get("税金")),
                     caveat),
       report_path)

    # ---- 5/5 送审审定对比 ---------------------------------------------
    try:
        audit_fixture = _load_fixture("fixtures_audit")
        compared = compare(list(audit_fixture.MIXED_SEND), list(audit_fixture.MIXED_AUDIT))
        compare_path = os.path.join(root, COMPARE_NAME)
        _write_compare_xlsx(compared, compare_path)
    except Exception as exc:                                  # noqa: BLE001
        return stop("compare", "送审审定对比抛异常：%s: %s" % (type(exc).__name__, exc))
    if not os.path.isfile(compare_path):
        return stop("compare", "对比表写出后文件不存在：%s" % compare_path)
    ok("compare", _compare_summary(compared), compare_path)

    return {"步骤": steps, "全绿": True,
            "耗时秒": round(time.perf_counter() - started, 3)}
