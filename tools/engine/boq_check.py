"""清单体检（规则源自 MIT 许可的 costing-master/references/boq-check-rules.md，本地化为可机检实现）。

只输出「疑似」与依据，不改数据、不出金额。
"""
from __future__ import annotations

import re
import statistics
from dataclasses import dataclass, field
from decimal import Decimal

CODE_RE = re.compile(r"^(?:\d{9}|\d{12}|\d{2}[A-Z]\d{3})$")

# 第二节「常见项目特征必查字段」→ 关键词（命中任一即算覆盖）
FEATURE_KEYS = {
    "土方": ["土类别", "土壤", "挖", "填", "运距", "回填", "地下水"],
    "混凝土": ["强度", "C1", "C2", "C3", "C4", "C5", "部位", "泵送", "预拌", "抗渗", "抗冻"],
    "钢筋": ["HRB", "HPB", "规格", "连接", "抗震", "措施筋"],
    "砌体": ["砌", "砂浆", "强度", "墙厚", "规格"],
    "防水": ["防水", "厚度", "道数", "部位", "附加层", "保护层"],
    "门窗": ["材质", "开启", "玻璃", "五金", "洞口", "耐火", "节能"],
    "装饰面层": ["基层", "面层", "厚度", "规格", "做法", "部位"],
    "管道": ["材质", "规格", "连接", "压力", "保温", "防腐", "管径", "DN"],
    "电缆电线": ["型号", "规格", "敷设", "防火", "桥架", "配管"],
    "风管": ["材质", "厚度", "规格", "保温", "防火", "连接"],
}

# 第八节量价交叉阈值
CV_LIMIT = Decimal("0.30")
TOP20_LOW = Decimal("0.50")
TOP20_HIGH = Decimal("0.85")
SINGLE_HIGH = Decimal("0.20")


@dataclass
class Finding:
    level: str          # 疑似 / 提示
    rule: str           # 规则号
    code: str
    message: str
    evidence: str = ""


@dataclass
class Report:
    total: int = 0
    findings: list[Finding] = field(default_factory=list)

    def add(self, *a, **kw):
        self.findings.append(Finding(*a, **kw))

    def by_rule(self) -> dict[str, int]:
        out: dict[str, int] = {}
        for f in self.findings:
            out[f.rule] = out.get(f.rule, 0) + 1
        return out


def _d(x) -> Decimal:
    try:
        return Decimal(str(x or 0))
    except Exception:
        return Decimal("0")


def _keyword_hits(text: str) -> list[str]:
    hits = []
    for prof, kws in FEATURE_KEYS.items():
        if any(k in (text or "") for k in kws):
            hits.append(prof)
    return hits


UNIT_ALIAS = {"㎡": "m2", "m²": "m2", "m2": "m2", "平方米": "m2",
              "m³": "m3", "m3": "m3", "立方米": "m3",
              "米": "m", "m": "m", "吨": "t", "t": "t", "kg": "kg", "千克": "kg",
              "个": "个", "套": "套", "组": "组", "台": "台", "座": "座", "根": "根",
              "块": "块", "樘": "樘", "批": "批", "项": "项"}


def norm_unit(u: str) -> str:
    u = (u or "").strip().replace(" ", "")
    return UNIT_ALIAS.get(u, u)


def unit_comparable(std_unit: str) -> bool:
    """标准单位里常见「1.m 2.根」这类多值写法，无法单值比对，跳过。"""
    s = (std_unit or "").strip()
    return bool(s) and not any(ch in s for ch in "123456789、，,/；;")


def check_items(items: list[dict], std_codes: set[str] | None = None,
                std_units: dict[str, str] | None = None) -> Report:
    """items: [{code,name,unit,qty,feature,amount}]

    std_codes：标准清单编码集合（std13_bill ∪ std13_bill_std），给了才做「编码不在标准表」检查。
    """
    rep = Report(total=len(items))
    seen: dict[str, int] = {}
    for it in items:
        code = str(it.get("code") or "").strip()
        name = str(it.get("name") or "").strip()
        unit = str(it.get("unit") or "").strip()
        feat = str(it.get("feature") or "").strip()
        qty = _d(it.get("qty"))
        amount = _d(it.get("amount"))

        # C1 编码
        if not code:
            rep.add("疑似", "C1-编码为空", code, "项目编码为空")
        elif not CODE_RE.match(code):
            rep.add("疑似", "C1-编码格式", code, f"编码 {code} 不符合 9/12 位或补充编码格式")
        if code:
            seen[code] = seen.get(code, 0) + 1
            # 补充清单编码（xxBxxx：前两位数字+字母+三位）属合法补充项，不参与标准表比对
            is_supplement = bool(re.match(r"^\d{2}[A-Z]\d{3}", code[:6]))
            if (std_codes and not is_supplement and len(code) >= 9
                    and code[:9] not in std_codes):
                rep.add("疑似", "C1-编码不在标准表", code,
                        "9 位编码不在 13 清单标准库（std13_bill/std13_bill_std）")
        # C7 名称与编码专业疑似不匹配（编码前两位 vs 名称关键词）
        if len(code) >= 2 and name:
            prof = code[:2]
            expect = {"01": ("土", "石", "砌", "混凝", "钢", "门", "窗", "屋面", "防水", "楼地", "墙", "柱", "梁", "板", "桩"),
                      "02": ("装", "饰", "涂", "抹", "油", "门", "窗"),
                      "03": ("管", "线", "缆", "电", "风", "水", "暖", "通", "消")}.get(prof)
            # 04 市政专业词过杂（注浆/基层/沥青/结构…），不做此检查，避免误报
            if expect and not any(k in name for k in expect):
                rep.add("提示", "C7-名称与专业疑似不符", code,
                        f"编码前两位 {prof} 对应的专业词未在名称「{name[:12]}」中出现")
        # C2 名称
        if len(name) < 2:
            rep.add("疑似", "C2-名称为空", code, "项目名称为空或过短")
        # C3 特征
        if not feat:
            rep.add("疑似", "C3-特征为空", code, "项目特征为空，无法组价/核价")
        else:
            profs = _keyword_hits(name + " " + feat)
            if not profs:
                rep.add("疑似", "C3-特征字段不足", code,
                        "特征未覆盖该专业必查字段（规格/材质/强度/厚度等）", feat[:60])
        # C4 单位
        if not unit:
            rep.add("疑似", "C4-单位为空", code, "计量单位为空")
        elif std_units and len(code) >= 9:
            su = std_units.get(code[:9])
            if su and unit_comparable(su) and norm_unit(su) != norm_unit(unit):
                rep.add("疑似", "C4-单位与标准不一致", code,
                        f"清单单位“{unit}”与标准单位“{su}”不一致")
        # C5 工程量
        if qty <= 0:
            rep.add("疑似", "C5-工程量为零/负", code, f"工程量 {qty}")
        elif qty != qty.quantize(Decimal("0.001")):
            rep.add("提示", "C5-小数位过多", code, f"工程量 {qty} 精度异常")

        if amount > 0 and qty > 0 and not feat:
            rep.add("提示", "C6-有价无特征", code, "有合价但无项目特征，无法复核组价依据")

    for code, n in seen.items():
        if n > 1:
            rep.add("疑似", "C1-编码重复", code, f"同一单位工程内编码重复 {n} 次")

    # 第八节：量价交叉
    priced = [(_d(it.get("amount")), str(it.get("code"))) for it in items if _d(it.get("amount")) > 0]
    total_amount = sum((a for a, _ in priced), Decimal("0"))
    if priced and total_amount > 0:
        # 8.3 集中度
        top = sorted(priced, key=lambda x: -x[0])[:20]
        share = sum((a for a, _ in top), Decimal("0")) / total_amount
        if share < TOP20_LOW:
            rep.add("提示", "V3-集中度偏低", "", f"TOP20 合价占比 {share:.1%} < 50%，清单过于分散")
        elif share > TOP20_HIGH:
            rep.add("提示", "V3-集中度偏高", "", f"TOP20 合价占比 {share:.1%} > 85%，集中度异常")
        for a, code in priced:
            r = a / total_amount
            if r > SINGLE_HIGH:
                rep.add("疑似", "V3-单项占比过高", code, f"单项占分部分项 {r:.1%} > 20%，重点核实量与价")
        # 8.1 同类项离散（按编码前 9 位分组，组内 ≥3 条）
        groups: dict[str, list[Decimal]] = {}
        for it in items:
            amount = _d(it.get("amount"))
            qty = _d(it.get("qty"))
            code = str(it.get("code") or "")
            if amount > 0 and qty > 0 and len(code) >= 9:
                groups.setdefault(code[:9], []).append(amount / qty)
        for key, prices in groups.items():
            if len(prices) < 3:
                continue
            mean = statistics.fmean(float(p) for p in prices)
            if mean <= 0:
                continue
            cv = statistics.pstdev(float(p) for p in prices) / mean
            if Decimal(str(cv)) > CV_LIMIT:
                rep.add("疑似", "V1-同类项离散", key, f"同编码前9位组内综合单价 CV={cv:.1%} > 30%")
    return rep


def check_db(con) -> Report:
    """从 project.db 读清单行（兼容有无 feature/ref_amount 的旧库）。

    强制 row_factory=Row：调用方可能传普通连接（Web/服务层），不能假定已设 Row。
    """
    import sqlite3 as _sq
    if getattr(con, "row_factory", None) is not _sq.Row:
        con.row_factory = _sq.Row
    cols = {r[1] for r in con.execute("PRAGMA table_info(boq_item)")}
    feat = "feature" if "feature" in cols else "''"
    amount = "ref_amount" if "ref_amount" in cols else "0"
    rows = con.execute(
        f"select code, name, unit, qty, {feat} as feature, {amount} as amount from boq_item"
    ).fetchall()
    items = [{"code": r["code"], "name": r["name"], "unit": r["unit"], "qty": r["qty"],
              "feature": r["feature"], "amount": r["amount"]} for r in rows]
    std: set[str] = set()
    units: dict[str, str] = {}
    for tbl, col in (("std13_bill", '"项目编码"'), ("std13_bill_std", "项目编码")):
        try:
            std.update(str(r[0])[:9] for r in con.execute(f"SELECT {col} FROM {tbl}") if r[0])
        except Exception:
            continue
    try:
        for code, u in con.execute('SELECT "项目编码","计量单位" FROM std13_bill'):
            if code:
                units.setdefault(str(code)[:9], (u or "").strip())
    except Exception:
        units = {}
    return check_items(items, std or None, units or None)
