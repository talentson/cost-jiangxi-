# -*- coding: utf-8 -*-
"""样板工程全复算对账：把「含覆盖差额」与「全复算差额」分成两个数说清楚。

## 为什么必须这样对账

项目曾对外给出「合盛路项目对账差 0.00」。那个 0.00 的成立条件是：把源表的措施费
115,821.65 以 ``compute_multi(measure_override=...)`` 覆盖进引擎。换句话说，
**用源表数据对齐了源表**——金额对上，不等于引擎独立复算一致。

本模块对同一份工程跑两遍并逐项比对::

    ① 含覆盖跑（measure_override = project["措施费覆盖"]）
       → 「合计差额」：允许引用源表值时的逐项差额绝对值之和。合盛路为 0.00。
    ② 全复算跑（measure_override = None）
       → 「全复算差额」：只统计 source == "computed" 的互斥项。合盛路为 18,708.75。

两个数必须同时出现。只看 ① 会把「引用源表」误读成「引擎复算一致」；只看 ② 又说不清
源表的 0.00 是怎么来的。``provenance`` 层负责钉死每一笔出数的来源，本模块负责把两个
口径摆在一起并给出结论句。

## 口径（2026-12-02 裁定）

- 返回结构：``{"各项", "合计差额", "全复算差额", "引用项数", "结论"}``；
  另附两个审计用键 ``"全复算各项"``、``"全复算工程造价差额"``，便于任何人自行复核
  全复算口径的逐项数与造价层面的总差（见下"为什么多两个键"）。
- ``各项`` 行结构：``{"项", "算得", "目标", "差额", "source"}``，``source`` 只有
  ``"computed"`` / ``"copied_from_source"`` 两个取值（由 ``provenance`` 层产出）。
  表里列的是该口径跑出的**全部**项，不只目标里有的项——「哪一项引用了源表」这个信息
  在引擎的 provenance 里，不在目标里；只按目标项出行会把污染源从表上抹掉。
  目标未给值的行记 ``目标=None``、``差额=None``（未对账），不拿 0 当目标凑假差额。
- ``合计差额`` = ``各项`` 差额绝对值之和（含覆盖口径，按裁定字面执行）。
- ``全复算差额`` = 全复算跑里 ``source == "computed"`` 的**互斥项**（分部分项 /
  措施费 / 其他项目 / 规费）差额绝对值之和。**不累加**税前工程造价 / 税金 /
  费用合计三个汇总层级——它们与互斥项是同一笔钱的不同层级表述，一起加会把同一笔
  差额数三遍（这也是 ``provenance.summary()`` 只接受互斥项的同一条纪律）。
- 目标项名支持别名（``税前`` → ``税前工程造价``、``工程总造价`` → ``费用合计`` 等），
  不认识的项名一律 ``ValueError``，不许静默忽略。

## 为什么多两个键

``全复算差额`` 按互斥项口径只有措施费那一笔 18,708.75，但工程造价层面（含 9% 税金的
放大）实际差 20,392.54。两个数回答的是两个不同的问题，都写出来才不会挑对自己有利的
那个。``"全复算各项"`` 是全复算跑的全部逐项明细（含汇总层级），
``"全复算工程造价差额"`` 是费用合计一层的差额，两者都可独立复算。

## 实测（2026-12-02，``./.venv/Scripts/python.exe`` Python 3.12.15）

合盛路三专业 / 2017 口径 / 一般计税 / 税率覆盖 9%::

    含覆盖  措施费 115,821.65(引用) 规费 217,391.32 税前 9,416,408.15
            税金 847,476.73        合计 10,263,884.88     → 合计差额 0.00
    全复算  措施费 134,530.40       规费 217,391.32 税前 9,435,116.90
            税金 849,160.52        合计 10,284,277.42
            → 全复算差额 18,708.75；全复算工程造价差额 20,392.54

这两个差额都是实测值，不为凑平调过任何参数。
"""
from __future__ import annotations

__all__ = ["reconcile", "TOLERANCE"]

from . import fee_engine, provenance

#: 对账容差：源表金额保留两位小数，允许分位舍入
TOLERANCE = 0.02

#: 目标项名 → provenance 项名。别名只做同义归并，不做金额口径变换。
ALIASES = {
    "分部分项": "分部分项", "分部分项合价": "分部分项",
    "措施费": "措施费", "总价措施费": "措施费", "措施项目费": "措施费",
    "其他项目": "其他项目", "其他项目费": "其他项目",
    "规费": "规费",
    "税前": "税前工程造价", "税前造价": "税前工程造价", "税前工程造价": "税前工程造价",
    "税金": "税金", "税金及附加": "税金", "增值税": "税金",
    "合计": "费用合计", "费用合计": "费用合计", "总造价": "费用合计",
    "工程总造价": "费用合计",
}

#: 对比表输出顺序：先互斥项，再汇总层级
ORDER = provenance.MUTUALLY_EXCLUSIVE + provenance.SUMMARY_LEVELS


def _target_map(target: dict | None) -> dict:
    """目标值归一：``{provenance 项名: (原始项名, 目标金额或 None)}``。

    项名不认识 → ``ValueError``；两个别名指向同一项却给了不同金额 → ``ValueError``
    （同一条数据两个值本身就是矛盾，不许挑一个用）。

    **值为 ``None`` 等同于「这个键没给值」**（评审 fix 2）：目标表里
    ``{"措施费": None}`` 与 ``{}`` 必须一样处理 —— 记 ``None``、不参与任何差额统计。
    旧实现走 ``float(value or 0)``，会把 ``None`` 变成 0.0 再算出一条
    ``115,821.65 − 0`` 的假差额，与本模块「缺值不落 0」的声明直接冲突。
    同一项若有别名给了 ``None``、另一个给了数值，以数值为准（``None`` 只是"没给"，
    不是"给了 0"）；两个数值不同仍然 ``ValueError``。
    """
    out: dict = {}
    for raw, value in (target or {}).items():
        key = str(raw).strip()
        if key not in ALIASES:
            raise ValueError(
                "对账目标项名不认识：%r；可用的写法见 reconcile.ALIASES（%s）"
                % (raw, " / ".join(sorted(ALIASES))))
        name = ALIASES[key]
        amount = None if value is None else float(value)
        if name in out:
            prev_raw, prev_amount = out[name]
            if amount is None:
                continue                                  # 没给值，不覆盖已有数值
            if prev_amount is None:
                out[name] = (key, amount)                 # 先前是"没给"，这次给了数值
                continue
            if abs(prev_amount - amount) > 1e-9:
                raise ValueError(
                    "目标项 %r（=%s）给了两个不同金额：%s（来自 %r）与 %s（来自 %r）"
                    % (name, name, format(prev_amount, ",.2f"), prev_raw,
                       format(amount, ",.2f"), raw))
            continue
        out[name] = (key, amount)
    return out


def _rows(run: dict, tmap: dict) -> list[dict]:
    """生成对比行：**该口径跑出的每一项都要列出来**，不只列目标里有的项。

    为什么列全：目标常常只给三五个核对值（例如只给规费/税前/税金），而「哪一项是
    引用源表」这个信息不在目标里、在引擎的 provenance 里。若只按目标项出行，措施费
    这笔 ``copied_from_source`` 就会在表里消失，读者看不到污染源。

    没有目标值的行（目标里没这个键，或键的值就是 ``None``）：``目标`` 与 ``差额``
    记 ``None``（= 源表未给该值、未对账），不参与任何差额统计——不许拿 0 当目标
    凑出一个假差额。
    """
    prov = run.get("provenance") or {}
    names = [n for n in ORDER if n in prov]
    names += [n for n in prov if n not in names]
    rows = []
    for name in names:
        item = prov.get(name) or {}
        got = round(float(item.get("金额") or 0), 2)
        entry = tmap.get(name)                       # (原始项名, 金额或 None)
        want = round(entry[1], 2) if entry and entry[1] is not None else None
        rows.append({"项": name, "算得": got, "目标": want,
                     "差额": None if want is None else round(got - want, 2),
                     "source": item.get("source") or provenance.COMPUTED})
    return rows


def _abs_sum(rows: list[dict]) -> float:
    """差额绝对值之和。空集返回 ``0.0``（float）——契约声明是 float，不给 int。"""
    return round(float(sum(abs(r["差额"]) for r in rows if r["差额"] is not None)), 2)


def _conclusion(gap_all: float, gap_full: float, n_copied: int,
                project_gap: float | None, measure_got: float,
                measure_want: float | None, unmeasured: list[str],
                missing: list[str]) -> str:
    """结论句：必须让读者一眼看出「0.00 是怎么来的、全复算差多少」。

    硬约束（评审 fix 1 / fix 2 之后）：
    1. 引用项缺目标值时只能说「无法评估」，不许因为统计不到就写「一致」。
    2. ``project_gap is None``（目标缺费用合计）时，**不许**出现「造价层面差 0.00」
       这种把"没算"写成"已经平了"的句式。
    3. 目标里给了键但值为 ``None`` 的项，要在结论里点明「N 项目标值缺失」。
    """
    money = lambda v: format(float(v), ",.2f")            # noqa: E731

    def tail(gap_text: str, sep: str) -> str:
        """工程造价层面那句话：有目标值才谈差额，没有就说无法评估。"""
        if project_gap is None:
            return sep + "工程造价层面无法评估（目标缺费用合计）。"
        return sep + "工程造价层面差 %s。" % money(project_gap)

    head_missing = ("%d 项目标值缺失（%s），按未对账处理。"
                    % (len(missing), "、".join(missing)) if missing else "")

    if not n_copied:
        if gap_full <= TOLERANCE:
            return ("全复算一致：无引用源表项，逐项差额合计 %s。" % money(gap_all)
                    + head_missing)
        return ("全复算有差：无引用源表项，互斥项差额合计 %s" % money(gap_full)
                + tail("", "，") + "差额来自引擎费率与源表口径不同，不是舍入。"
                + head_missing)

    parts = ["含覆盖差额 %s 是靠 %d 项引用源表换来的，不能作为引擎复算一致的证据。"
             % (money(gap_all), n_copied)]
    if measure_want is not None:
        parts.append("措施费引擎自算 %s、源表 %s，差 %s。"
                     % (money(measure_got), money(measure_want), money(measure_got - measure_want)))
    else:
        parts.append("目标未给措施费核对值，引擎自算 %s 无处对账。" % money(measure_got))
    if gap_full > TOLERANCE:
        parts.append("全复算差额 %s（互斥项，不重复计汇总层级）" % money(gap_full)
                     + tail("", "；"))
    elif unmeasured:
        parts.append("全复算差额无法评估：引用项 %s 缺目标值，不得据此认为一致。"
                     % "、".join(unmeasured))
    else:
        parts.append("全复算差额 %s 在容差内" % money(gap_full) + tail("", "；"))
    parts.append(head_missing)
    return "".join(parts)


def reconcile(project: dict, target: dict | None = None, *, tax_mode: str | None = None,
              region: str | None = None, tax_rate_override: float | None = None,
              standard: str | None = None,
              bill_includes_manage: bool = True) -> dict:
    """样板工程全复算对账。

    project  建设项目：``{"units": [...]}``（别名 ``"单位工程"``）、可选的
             ``"措施费覆盖"``（源表措施费；有它才谈得上「含覆盖口径」）、
             可选的 ``"target"``（源表核对值，``target`` 参数为 None 时回落到它）、
             以及 ``"计税"`` / ``"地区"`` / ``"税率"`` / ``"标准"`` 默认口径。
    target   源表核对值：``{"规费": …, "税前": …, "税金": …}``（键名支持别名）。
             **不传（None）时回落到 ``project["target"]``**，两处都没有则视为无目标值、
             全部项记为未对账（见评审 Minor 2：旧实现会静默只对账显式传入的那几项）。
    tax_mode / region / tax_rate_override / standard / bill_includes_manage
             显式口径；不传则取 project 里的同名键，再退回引擎默认。

    返回 ``{"各项", "合计差额", "全复算差额", "引用项数", "结论",
    "全复算各项", "全复算工程造价差额"}`` —— 前五个是裁定结构，后两个是
    供独立复核的附加明细（全复算口径的逐项数与造价层面总差）。

    ``合计差额`` 语义：``各项`` 里**所有有目标值的行**的差额**绝对值之和**（含覆盖口径）。
    取绝对值意味着超算与少算不会互相抵消——对账表要的是"错了多少"，不是"净差多少"。
    ``全复算工程造价差额``：目标缺「费用合计」（或该键值为 None）时返回 ``None``
    （= 无法评估），**不是 0.0**——"没对账"和"已对平"是两件事。

    只读：不改动 project / target。
    """
    project = dict(project or {})
    if target is None:
        target = project.get("target")
    units = project.get("units") or project.get("单位工程") or []
    override = project.get("措施费覆盖")
    common = {
        "tax_mode": tax_mode or project.get("计税") or "一般计税",
        "region": region or project.get("地区") or "在市区",
        "tax_rate_override": (tax_rate_override if tax_rate_override is not None
                              else project.get("税率")),
        "standard": standard or project.get("标准") or "2017",
        "bill_includes_manage": bool(bill_includes_manage),
    }
    covered = fee_engine.compute_multi(list(units), measure_override=override, **common)
    full = fee_engine.compute_multi(list(units), measure_override=None, **common)

    tmap = _target_map(target)
    rows = _rows(covered, tmap)
    full_rows = _rows(full, tmap)

    gap_all = _abs_sum(rows)
    gap_full = round(float(sum(abs(r["差额"]) for r in full_rows
                               if r["项"] in provenance.MUTUALLY_EXCLUSIVE
                               and r["source"] == provenance.COMPUTED
                               and r["差额"] is not None)), 2)
    n_copied = sum(1 for r in rows if r["source"] == provenance.COPIED)
    # 引用项里没有目标值的（对账表上看不出差，不是差为 0）——结论句里必须点出来
    unmeasured = [r["项"] for r in rows
                  if r["source"] == provenance.COPIED and r["差额"] is None]
    # 目标里给了键、值却是 None 的项：按「没给」处理，并在结论里点明条数
    missing = [name for name, (_raw, val) in tmap.items() if val is None]

    full_total = next((r for r in full_rows if r["项"] == "费用合计"), None)
    # 缺「费用合计」目标 → None（无法评估），不许 0.0 冒充「造价层面已平」
    project_gap = (round(abs(full_total["差额"]), 2)
                   if full_total and full_total["差额"] is not None else None)
    measure_full = next((r for r in full_rows if r["项"] == "措施费"), None)
    measure_want = tmap["措施费"][1] if "措施费" in tmap else None

    return {
        "各项": rows,
        "合计差额": gap_all,
        "全复算差额": gap_full,
        "引用项数": n_copied,
        "结论": _conclusion(gap_all, gap_full, n_copied, project_gap,
                          float(measure_full["算得"]) if measure_full else 0.0,
                          measure_want, unmeasured, missing),
        "全复算各项": full_rows,
        "全复算工程造价差额": project_gap,
    }
