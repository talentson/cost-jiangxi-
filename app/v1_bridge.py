# -*- coding: utf-8 -*-
"""v1 编制台工程（project.json）到模块结构的适配层。

模块页（分部分项树/造价指标/人材机/推荐）统一吃这一层，使编制台工程可直接被模块使用。
"""
from __future__ import annotations

import glob
import json
import os
import sqlite3

ROOT = os.environ.get(
    "PRICING_ROOT",
    os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "out"))
V1_ROOT = os.path.join(ROOT, "projects", "v1")
CHAPTER = {"0101": "土石方工程", "0102": "地基处理", "0103": "桩基工程", "0104": "砌筑工程",
           "0105": "混凝土及钢筋混凝土", "0106": "金属结构", "0107": "木结构", "0108": "门窗",
           "0109": "屋面及防水", "0110": "保温隔热防腐", "0111": "楼地面装饰",
           "0112": "墙柱面装饰", "0113": "天棚", "0114": "油漆涂料", "0115": "其他装饰",
           "0116": "拆除", "0117": "措施项目", "0401": "土石方工程", "0402": "道路工程",
           "0403": "桥涵工程", "0404": "隧道工程", "0405": "市政管网", "0406": "水处理",
           "0408": "路灯工程", "0409": "钢筋工程", "0410": "拆除工程"}


def list_v1() -> list[dict]:
    out = []
    for d in sorted(glob.glob(os.path.join(V1_ROOT, "*"))):
        pj = os.path.join(d, "project.json")
        if not os.path.isfile(pj):
            continue
        try:
            data = json.load(open(pj, encoding="utf-8"))
        except Exception:
            continue
        bills = sum(len(sec.get("bills", []))
                    for u in data.get("project", {}).get("units", [])
                    for sec in u.get("sections", []))
        name = (data.get("project") or {}).get("name") or os.path.basename(d)
        out.append({"id": os.path.basename(d), "name": name, "bills": bills, "store": "v1"})
    return out


def _load(pid: str) -> dict | None:
    pj = os.path.join(V1_ROOT, pid, "project.json")
    if not os.path.isfile(pj):
        return None
    return json.load(open(pj, encoding="utf-8"))


def _num(v) -> float:
    try:
        return float(str(v).replace(",", "").strip() or 0)
    except ValueError:
        return 0.0


def tree(pid: str) -> dict | None:
    data = _load(pid)
    if data is None:
        return None
    proj = data.get("project", {})
    chapters: dict[str, dict] = {}
    bills = subitems = 0
    for u in proj.get("units", []):
        for sec in u.get("sections", []):
            for b in sec.get("bills", []):
                code = str(b.get("code") or "")
                key = code[:4] or "0000"
                ch = chapters.setdefault(key, {"chapter": CHAPTER.get(key, sec.get("name") or "其他"),
                                               "code": key, "items": []})
                subs = [{"quota": q.get("no", ""), "content": q.get("qty", "")}
                        for q in b.get("quotas", [])]
                bills += 1
                subitems += len(subs)
                ch["items"].append({"id": code, "code": code, "name": b.get("name", ""),
                                    "unit": b.get("unit", ""), "qty": b.get("qty", ""),
                                    "amount": _num(b.get("amount")), "subitems": subs})
    return {"project": proj.get("name") or pid, "chapters": sorted(chapters.values(), key=lambda c: c["code"]),
            "counts": {"chapters": len(chapters), "bills": bills, "subitems": subitems},
            "store": "v1"}


def indicators(pid: str, area: float = 0.0) -> dict | None:
    t = tree(pid)
    if t is None:
        return None
    rows, total = [], 0.0
    for ch in t["chapters"]:
        amt = sum(float(b.get("amount") or 0) for b in ch["items"])
        total += amt
        rows.append({"chapter": ch["chapter"], "code": ch["code"],
                     "bills": len(ch["items"]), "amount": round(amt, 2)})
    for r in rows:
        r["ratio"] = round(r["amount"] / total, 4) if total else 0
    rows.sort(key=lambda r: -r["amount"])
    return {"total": round(total, 2), "rows": rows, "area": area,
            "unit_cost": round(total / area, 2) if area else None, "store": "v1"}


def attach(pid: str, code: str, quota: str, qty: str | float = "", name: str = "",
           unit: str = "", price: str | float = "") -> dict | None:
    """把定额写入 v1 工程指定清单（同编号覆盖）。返回 None 表示不是 v1 工程。"""
    data = _load(pid)
    if data is None:
        return None
    hit = None
    for u in data.get("project", {}).get("units", []):
        for sec in u.get("sections", []):
            for b in sec.get("bills", []):
                if str(b.get("code")) == str(code):
                    hit = b
                    break
            if hit:
                break
        if hit:
            break
    if hit is None:
        raise ValueError("清单不存在：%s" % code)
    quotas = hit.setdefault("quotas", [])
    quotas[:] = [q for q in quotas if str(q.get("no")) != str(quota)]
    quotas.append({"no": str(quota), "name": name, "unit": unit,
                   "qty": str(qty or ""), "price": str(price or ""), "amount": ""})
    pj = os.path.join(V1_ROOT, pid, "project.json")
    tmp = pj + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(data, fh, ensure_ascii=False, indent=1)
    os.replace(tmp, pj)
    try:
        from app import audit_log
        audit_log.write(pid, "attach-v1", code, quota, name, price, "手工/推荐")
    except Exception:
        pass
    return {"store": "v1", "code": code, "quota": quota, "subitems": len(quotas)}


def detach(pid: str, code: str, quota: str) -> dict | None:
    """撤销一次采用：从指定清单移除该定额（同编号）。"""
    data = _load(pid)
    if data is None:
        return None
    hit = None
    for u in data.get("project", {}).get("units", []):
        for sec in u.get("sections", []):
            for b in sec.get("bills", []):
                if str(b.get("code")) == str(code):
                    hit = b
                    break
            if hit:
                break
        if hit:
            break
    if hit is None:
        raise ValueError("清单不存在：%s" % code)
    quotas = hit.get("quotas") or []
    kept = [q for q in quotas if str(q.get("no")) != str(quota)]
    if len(kept) == len(quotas):
        raise ValueError("该清单下没有这条定额：%s" % quota)
    hit["quotas"] = kept
    pj = os.path.join(V1_ROOT, pid, "project.json")
    tmp = pj + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(data, fh, ensure_ascii=False, indent=1)
    os.replace(tmp, pj)
    try:
        from app import audit_log
        audit_log.write(pid, "detach-v1", code, quota, "", "", "撤销")
    except Exception:
        pass
    return {"store": "v1", "code": code, "quota": quota, "subitems": len(kept)}


def resources(pid: str) -> dict | None:
    t = tree(pid)
    if t is None:
        return None
    con = sqlite3.connect(f"file:{os.path.join(ROOT, 'sjms_quota.sqlite')}?mode=ro", uri=True)
    agg: dict[tuple[str, str], dict] = {}
    missing = 0
    try:
        for ch in t["chapters"]:
            for b in ch["items"]:
                for s in b["subitems"]:
                    q = str(s["quota"] or "")
                    lib = con.execute("SELECT 库 FROM quota WHERE 编号=? LIMIT 1", (q,)).fetchone()
                    if not lib:
                        missing += 1
                        continue
                    factor = _num(s["content"]) or 1
                    for c in con.execute(
                            "SELECT 名称, 单位, 单价, 数量 FROM consumption WHERE 库=? AND 定额编号=?",
                            (lib[0], q)):
                        key = (c[0] or "", c[1] or "")
                        d = agg.setdefault(key, {"name": key[0], "unit": key[1],
                                                 "price": float(c[2] or 0), "qty": 0.0})
                        d["qty"] += float(c[3] or 0) * factor
    finally:
        con.close()
    items = []
    for d in agg.values():
        d["amount"] = round(d["qty"] * d["price"], 2)
        d["qty"] = round(d["qty"], 3)
        items.append(d)
    items.sort(key=lambda x: -x["amount"])
    return {"items": items[:200], "count": len(items),
            "note": "按编制台已套定额汇总；缺消耗量明细 %d 条" % missing, "store": "v1"}
