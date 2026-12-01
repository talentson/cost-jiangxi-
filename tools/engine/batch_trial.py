# -*- coding: utf-8 -*-
"""批量试算：读工程库清单，逐条用关联定额重算，与源表逐条对比。

用途：定位系统差异（哪些是主材价差、哪些是定额口径不同），而不是逐条纠缠。
"""
from __future__ import annotations

import glob
import importlib.util
import json
import os
import sys

sys.stdout.reconfigure(encoding="utf-8")
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.environ.get(
    "PRICING_ROOT",
    os.path.join(os.path.dirname(os.path.dirname(HERE)), "out"))
OUT_XLSX = os.path.join(ROOT, "造价资料采集-江西", "00_清单", "清单批量试算对比.xlsx")

spec = importlib.util.spec_from_file_location("asm", os.path.join(HERE, "assemble.py"))
asm = importlib.util.module_from_spec(spec)
spec.loader.exec_module(asm)

try:
    _ip_spec = importlib.util.spec_from_file_location("ip", os.path.join(HERE, "info_price.py"))
    ip = importlib.util.module_from_spec(_ip_spec)
    _ip_spec.loader.exec_module(ip)
except Exception:                                            # noqa: BLE001
    ip = None

STEEL_KW = ("钢板", "型钢", "角钢", "槽钢", "工字钢", "圆钢", "钢筋", "钢管", "钢")


def _steel_overrides(quotas: list) -> dict:
    """按信息价替换钢材类材料单价（金属构件类才需要）。"""
    if ip is None:
        return {}
    out = {}
    for q in quotas:
        it = asm.q17.load_norm_any(str(q.get("编号") or ""), qty=1.0,
                                   book=str(q.get("book") or "2004"))
        if not it:
            continue
        for c in it.consumptions:
            if c.kind != "材料" or not c.unit:
                continue
            if not any(k in c.name for k in STEEL_KW):
                continue
            h = ip.latest(c.name, unit=c.unit)
            if not (h and h.get("price")):
                continue
            # 单位必须一致：钢材常按 t / kg / m，混用会把单价放大几百倍
            iu = str(h.get("unit") or "").strip().lower()
            cu = str(c.unit or "").strip().lower()
            if iu and cu and iu != cu:
                continue
            newp = float(h["price"])
            oldp = float(c.price or 0)
            # 变动超过 3 倍视为口径异常，不替换
            if oldp > 0 and (newp / oldp > 3 or newp / oldp < 1 / 3):
                continue
            out[c.name] = newp
    return out


def _num(v, default=0.0) -> float:
    try:
        return float(str(v).replace(",", ""))
    except (TypeError, ValueError):
        return default


def load_bills(pid_or_path: str) -> tuple[str, list]:
    p = pid_or_path
    if not p.endswith(".json"):
        p = os.path.join(ROOT, "projects", "v1", pid_or_path, "project.json")
    if not os.path.isfile(p):
        return "", []
    d = json.load(open(p, encoding="utf-8"))
    bills = []
    for u in d.get("project", {}).get("units", []):
        for sec in u.get("sections", []):
            for b in sec.get("bills", []):
                bills.append(b)
    return d.get("project", {}).get("name", ""), bills


def run(pid_or_path: str, manage: float = 8.0, profit: float = 5.0,
        with_info_price: bool = False, with_diff: bool = False) -> dict:
    name, bills = load_bills(pid_or_path)
    if not bills:
        return {"状态": "无清单"}
    rows, ok, skip = [], 0, 0
    for b in bills:
        quotas = []
        for q in (b.get("quotas") or []):
            code = str(q.get("no") or "")
            if not code:
                continue
            qty = _num(q.get("qty"))
            ratio = (qty / _num(b.get("qty"))) if _num(b.get("qty")) else 1.0
            quotas.append({"编号": code, "book": "2004", "系数": round(ratio, 6),
                           "已是定额量": True})
        if not quotas:
            skip += 1
            rows.append({"清单编码": b.get("code"), "名称": b.get("name"),
                         "单位": b.get("unit"), "工程量": _num(b.get("qty")),
                         "源合价": _num(b.get("amount")), "试算合价": None,
                         "比值": None, "状态": "无定额"})
            continue
        overrides = _steel_overrides(quotas) if with_info_price else {}
        if overrides:
            for q in quotas:
                q["swaps"] = [{"规则": "材料换价", "参数": overrides}]
        r = asm.assemble_multi({"名称": b.get("name"), "单位": b.get("unit"),
                                "工程量": _num(b.get("qty")), "算价差": with_diff}, quotas,
                               rate_manage=manage, rate_profit=profit)
        src = _num(b.get("amount"))
        calc = r.get("定额合价") or 0
        ratio = round(calc / src, 3) if src else None
        rows.append({"清单编码": b.get("code"), "名称": b.get("name"),
                     "单位": b.get("unit"), "工程量": _num(b.get("qty")),
                     "源合价": src, "试算合价": calc, "综合单价": r.get("综合单价"),
                     "定额条数": len(quotas), "比值": ratio,
                     "状态": r.get("状态"),
                     "材料价差": sum((p.get("材料价差") or 0) for p in (r.get("分项") or []))})
        ok += 1 if r.get("状态") == "OK" else 0
    diff_total = round(sum(x.get("材料价差") or 0 for x in rows), 2)
    return {"状态": "OK", "工程": name, "清单数": len(bills), "成功": ok, "无定额": skip,
            "材料价差合计": diff_total,
            "源合价合计": round(sum(x["源合价"] for x in rows), 2),
            "试算合价合计": round(sum(x["试算合价"] or 0 for x in rows), 2),
            "明细": rows}


def main() -> int:
    pids = [os.path.basename(os.path.dirname(p))
            for p in sorted(glob.glob(os.path.join(ROOT, "projects", "v1", "*", "project.json")))]
    args = [a for a in sys.argv[1:] if not a.startswith("-")]
    flags = [a for a in sys.argv[1:] if a.startswith("-")]
    target = args[0] if args else (pids[0] if pids else "")
    with_info = "--with-info-price" in flags or "-i" in flags
    with_diff = "--with-diff" in flags or "-d" in flags
    r = run(target, with_info_price=with_info, with_diff=with_diff)
    if with_info:
        print("（已按省信息价替换钢材类材料单价）")
    if r.get("状态") != "OK":
        print("试算失败：", r.get("状态"))
        return 1
    print("工程 %s：清单 %d 条，成功 %d，无定额 %d"
          % (r["工程"], r["清单数"], r["成功"], r["无定额"]))
    print("源合价合计 %s｜试算合计 %s｜总体比值 %.3f"
          % (format(r["源合价合计"], ",.2f"), format(r["试算合价合计"], ",.2f"),
             (r["试算合价合计"] / r["源合价合计"]) if r["源合价合计"] else 0))
    if r.get("材料价差合计"):
        print("材料价差合计 %s（只计税金）" % format(r["材料价差合计"], ",.2f"))
    # 导出 xlsx
    try:
        from openpyxl import Workbook
        sys.path.insert(0, os.path.dirname(os.path.dirname(HERE)))
        from tools.engine.cost_collect import _sheet
        wb = Workbook()
        wb.remove(wb.active)
        _sheet(wb, "清单试算对比", r["明细"],
               ["清单编码", "名称", "单位", "工程量", "源合价", "试算合价", "综合单价",
                "定额条数", "比值", "状态", "材料价差"])
        os.makedirs(os.path.dirname(OUT_XLSX), exist_ok=True)
        wb.save(OUT_XLSX)
        print("  → %s" % OUT_XLSX)
    except Exception as e:                                   # noqa: BLE001
        print("  导出失败：%s" % e)
    for x in r["明细"]:
        print("   %-14s %-14s 量 %-8.3f 源 %10s 试算 %10s 比值 %s %s"
              % (str(x["清单编码"])[:12], str(x["名称"])[:12], x["工程量"],
                 format(x["源合价"], ",.0f"), format(x["试算合价"] or 0, ",.0f"),
                 x["比值"], "" if x["状态"] == "OK" else "[" + str(x["状态"]) + "]"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
