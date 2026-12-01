# -*- coding: utf-8 -*-
"""Web 层服务函数：把引擎能力包成 JSON 友好的结构（只读工程库 + 调引擎）。"""
from __future__ import annotations

import os
import shutil
import sqlite3
import subprocess
import sys
import tempfile
from decimal import Decimal

from tools.engine.boq_check import check_db
from tools.engine.export_pack import export_pack
from tools.engine.audit_diff import diff_projects
from tools.engine.audit_export import export_audit_xlsx
from tools.engine.fee_trace import fee_trace as _fee_trace
import glob
from tools.engine.plan_price import plans_for
from tools.engine.quota_suggest import suggest as _suggest
from app.soffice_convert import convert as _convert_office

D = Decimal
ROOT = os.environ.get("PRICING_ROOT", os.path.join(os.path.dirname(os.path.dirname(
    os.path.abspath(__file__))), "out"))


def _db(pid: str) -> str:
    return os.path.join(ROOT, pid, "project.db")


def list_projects() -> list[dict]:
    out = []
    if not os.path.isdir(ROOT):
        return out
    for name in sorted(os.listdir(ROOT)):
        if name.startswith("_") or "gatetest" in name:   # 隐藏门禁/测试夹具工程
            continue
        db = os.path.join(ROOT, name, "project.db")
        if not os.path.isfile(db):
            continue
        try:
            con = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
            row = con.execute("SELECT name FROM project LIMIT 1").fetchone()
            n = con.execute("SELECT COUNT(*) FROM boq_item").fetchone()[0]
            con.close()
        except Exception:
            continue
        out.append({"id": name, "name": (row[0] if row else name), "bills": n})
    return out


def bills(pid: str) -> list[dict]:
    db = _db(pid)
    con = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
    con.row_factory = sqlite3.Row
    cols = {r[1] for r in con.execute("PRAGMA table_info(boq_item)")}
    amt = "ref_amount" if "ref_amount" in cols else "0"
    feat = "feature" if "feature" in cols else "''"
    rows = con.execute(
        f"SELECT code,name,unit,qty,{feat} AS feature,{amt} AS amount FROM boq_item ORDER BY id").fetchall()
    con.close()
    return [{"code": r["code"], "name": r["name"] or "", "unit": r["unit"] or "",
             "qty": None if r["qty"] is None else float(r["qty"]),
             "feature": r["feature"] or "", "amount": r["amount"]} for r in rows]


def plans(pid: str, code: str, k: int = 3) -> list[dict]:
    out = []
    for p in plans_for(code)[:k]:
        out.append({"source": p.source, "cost": float(p.cost), "confidence": p.confidence,
                    "rows": [{"quota": r.quota, "name": r.name, "content": float(r.content),
                              "norm": float(getattr(r, "norm", r.content)),
                              "base": float(r.base), "cost": float(r.cost)} for r in p.rows]})
    return out


def suggest(pid: str, code: str, k: int = 5, edition: str = "") -> dict:
    """无历史套法时的定额推荐（推荐·待确认）。"""
    db = _db(pid)
    con = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
    con.row_factory = sqlite3.Row
    row = con.execute("SELECT name, unit FROM boq_item WHERE code=? LIMIT 1", (code,)).fetchone()
    feat = ""
    cols = {r[1] for r in con.execute("PRAGMA table_info(boq_item)")}
    if "feature" in cols:
        f2 = con.execute("SELECT feature FROM boq_item WHERE code=? LIMIT 1", (code,)).fetchone()
        feat = (f2[0] or "") if f2 else ""
    con.close()
    if not row:
        return {"items": [], "note": "清单不存在"}
    rows = _suggest(code, row["name"] or "", feat, k=k, unit_hint=row["unit"] or "",
                    edition=edition)
    return {"items": [{"quota": r.quota, "name": r.name, "unit": r.unit,
                       "base": r.base, "score": r.score,
                       "priceable": bool(r.base and r.base > 0),
                       "reference": str(getattr(r, "src", "")).startswith("参照(异版)"),
                       "src": getattr(r, "src", "")} for r in rows],
            "note": "" if rows else "无匹配候选（该专业定额名称可能不可用）"}


def attach(pid: str, code: str, quota: str, content: float = 1.0) -> dict:
    """把推荐定额写入该清单（人工确认后调用）。同一定额重复写入视为覆盖。"""
    db = _db(pid)
    con = sqlite3.connect(db)
    try:
        row = con.execute("SELECT id FROM boq_item WHERE code=? LIMIT 1", (code,)).fetchone()
        if not row:
            raise ValueError("清单不存在：%s" % code)
        item_id = row[0]
        con.execute("DELETE FROM boq_subitem WHERE item_id=? AND quota_code=?", (item_id, quota))
        con.execute("INSERT INTO boq_subitem(item_id, quota_code, content) VALUES (?,?,?)",
                    (item_id, quota, content))
        con.commit()
        n = con.execute("SELECT COUNT(*) FROM boq_subitem WHERE item_id=?", (item_id,)).fetchone()[0]
    finally:
        con.close()
    try:
        from app import audit_log
        audit_log.write(pid, "attach-db", code, quota, "", "", "工程库")
    except Exception:
        pass
    return {"code": code, "quota": quota, "content": content, "subitems": n}


def update_bill(pid: str, item_id: int, fields: dict) -> dict:
    """行内编辑清单：名称/单位/工程量/特征（仅改非空字段）。"""
    allow = {"name", "unit", "qty", "feature"}
    sets, args = [], []
    for k, v in (fields or {}).items():
        if k in allow and v is not None:
            sets.append("%s=?" % k)
            args.append(v)
    if not sets:
        raise ValueError("无可更新字段")
    con = sqlite3.connect(_db(pid))
    try:
        args.append(int(item_id))
        cur = con.execute("UPDATE boq_item SET %s WHERE id=?" % ",".join(sets), args)
        con.commit()
        if cur.rowcount == 0:
            raise ValueError("清单不存在：%s" % item_id)
        r = con.execute("SELECT id, code, name, unit, qty, feature FROM boq_item WHERE id=?",
                        (int(item_id),)).fetchone()
    finally:
        con.close()
    return {"id": r[0], "code": r[1], "name": r[2], "unit": r[3], "qty": r[4],
            "feature": r[5]}


def add_bill(pid: str, code: str, name: str, unit: str = "", qty: float = 0.0,
             feature: str = "") -> dict:
    """新增清单（补录/漏项）。"""
    if not (code or "").strip() or not (name or "").strip():
        raise ValueError("编码与名称必填")
    con = sqlite3.connect(_db(pid))
    try:
        cur = con.execute(
            "INSERT INTO boq_item(code, name, unit, qty, feature) VALUES (?,?,?,?,?)",
            (code.strip(), name.strip(), unit, qty, feature))
        con.commit()
        return {"id": cur.lastrowid, "code": code, "name": name, "unit": unit, "qty": qty}
    finally:
        con.close()


def delete_bill(pid: str, item_id: int) -> dict:
    """删除清单及其子目。"""
    con = sqlite3.connect(_db(pid))
    try:
        con.execute("DELETE FROM boq_subitem WHERE item_id=?", (int(item_id),))
        cur = con.execute("DELETE FROM boq_item WHERE id=?", (int(item_id),))
        con.commit()
        if cur.rowcount == 0:
            raise ValueError("清单不存在：%s" % item_id)
    finally:
        con.close()
    return {"deleted": item_id}


def update_subitem(pid: str, sub_id: int, content: float | None = None,
                   quota: str | None = None) -> dict:
    """调整子目含量/换算（content 为含量系数）。"""
    con = sqlite3.connect(_db(pid))
    try:
        row = con.execute("SELECT item_id, quota_code, content FROM boq_subitem WHERE id=?",
                          (int(sub_id),)).fetchone()
        if not row:
            raise ValueError("子目不存在：%s" % sub_id)
        new_content = float(content) if content is not None else (row[2] or 1)
        new_quota = quota or row[1]
        con.execute("UPDATE boq_subitem SET content=?, quota_code=? WHERE id=?",
                    (new_content, new_quota, int(sub_id)))
        con.commit()
    finally:
        con.close()
    return {"id": sub_id, "quota": new_quota, "content": new_content}


def subitems(pid: str, item_id: int) -> dict:
    con = sqlite3.connect(f"file:{_db(pid)}?mode=ro", uri=True)
    con.row_factory = sqlite3.Row
    try:
        rows = [dict(r) for r in con.execute(
            "SELECT id, item_id, quota_code, content FROM boq_subitem WHERE item_id=?",
            (int(item_id),))]
    finally:
        con.close()
    return {"items": rows, "count": len(rows)}


def quota_quality() -> dict:
    """定额库数据质量概览：生产表（严格校验）与隔离表条数，按书分组。"""
    db = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                      "out", "sjms_quota.sqlite")
    con = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
    try:
        ok = dict(con.execute("SELECT 书, COUNT(*) FROM quota_book GROUP BY 书").fetchall())
        bad = dict(con.execute("SELECT 书, COUNT(*) FROM quota_book_quarantine GROUP BY 书").fetchall())
    finally:
        con.close()
    rows = [{"book": b, "ok": ok.get(b, 0), "quarantined": bad.get(b, 0)}
            for b in sorted(set(ok) | set(bad), key=lambda x: -ok.get(x, 0))]
    return {"total_ok": sum(ok.values()), "total_quarantined": sum(bad.values()), "books": rows}


def quota_candidates(book: str = "", q: str = "", limit: int = 30) -> dict:
    """候选层检索（待人工核对后升级为生产条目）。"""
    db = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                      "out", "sjms_quota.sqlite")
    con = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
    con.row_factory = sqlite3.Row
    sql = "SELECT 书,册,页,编号,名称,单位 FROM quota_book_cand WHERE 1=1"
    args: list = []
    if book:
        sql += " AND 书=?"
        args.append(book)
    if q:
        sql += " AND 名称 LIKE ?"
        args.append("%" + q + "%")
    sql += " LIMIT ?"
    args.append(limit)
    rows = [dict(r) for r in con.execute(sql, args).fetchall()]
    con.close()
    return {"items": rows, "count": len(rows)}


def quota_promote(book: str, name: str, unit: str = "", code: str = "",
                  vol: str = "", page: int = 0) -> dict:
    """人工确认：把候选条目升级进生产表（记录来源为「人工确认」）。"""
    db = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                      "out", "sjms_quota.sqlite")
    if len((name or "").strip()) < 4:
        raise ValueError("名称太短，拒绝升级")
    con = sqlite3.connect(db)
    try:
        con.execute("INSERT INTO quota_book(书,册,页,编号,名称,单位) VALUES (?,?,?,?,?,?)",
                    (book, vol, page, code, name.strip(), unit))
        con.execute("DELETE FROM quota_book_cand WHERE 书=? AND 名称=? AND ifnull(单位,'')=?",
                    (book, name.strip(), unit))
        con.commit()
        n = con.execute("SELECT COUNT(*) FROM quota_book").fetchone()[0]
    finally:
        con.close()
    return {"book": book, "name": name, "production_total": n}


def health() -> dict:
    """数据健康总览：生产/候选/隔离、可计价、消耗量闭合。"""
    db = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                      "out", "sjms_quota.sqlite")
    con = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
    try:
        # 只读库上做 GROUP BY 时，部分 SQLite 构建（.venv 3.53.1）无法落临时文件；
        # 内存临时表既避开该问题，也避免健康检查写盘。
        con.execute("PRAGMA temp_store=MEMORY")
        prod = con.execute("SELECT COUNT(*) FROM quota_book").fetchone()[0]
        priced = con.execute("SELECT COUNT(*) FROM quota_book WHERE ifnull(基价,0)>0").fetchone()[0]
        cand = con.execute("SELECT COUNT(*) FROM quota_book_cand").fetchone()[0]
        quar = con.execute("SELECT COUNT(*) FROM quota_book_quarantine").fetchone()[0]
        consum = dict(con.execute(
            "SELECT 状态, COUNT(*) FROM quota_consum_check GROUP BY 状态").fetchall())
        priceable = dict(con.execute(
            "SELECT 状态, COUNT(*) FROM quota_price_calc GROUP BY 状态").fetchall())
        q17 = con.execute(
            "SELECT COUNT(*), SUM(ifnull(基价,0)>0), SUM(ifnull(人工费,0)>0) FROM std17_item_v2"
        ).fetchone()
        # 2017 三费：以文本层直取结果（quota_book_fee, OK）按编号串拆分后计覆盖
        fee_codes = set()
        try:
            fee_codes = {r[0] for r in con.execute(
                "SELECT 编号 FROM quota_book_fee WHERE 状态='OK'")}
        except sqlite3.OperationalError:
            fee_codes = set()
        full_items = full_labor = 0
        try:
            row = con.execute(
                "SELECT COUNT(*), SUM(CASE WHEN 人工费>0 THEN 1 ELSE 0 END) FROM quota_2017_full"
            ).fetchone()
            full_items, full_labor = int(row[0] or 0), int(row[1] or 0)
        except sqlite3.OperationalError:
            pass
        consum_rows = consum_2017 = 0
        try:
            consum_rows = con.execute("SELECT COUNT(*) FROM quota_consum_full").fetchone()[0]
            consum_2017 = con.execute(
                "SELECT COUNT(DISTINCT 子目编号) FROM quota_consum_full "
                "WHERE 册 LIKE '%2017%'").fetchone()[0]
        except sqlite3.OperationalError:
            pass
        name_real = 0
        try:
            import re as _re3
            BAD = ("工作内容", "额编", "定额编", "元）", "元)", "项目名称", "计量单位",
                   "单价", "合价", "序号", "说明", "其中", "价差")
            for (nm,) in con.execute("SELECT 名称 FROM quota_2017_full"):
                t = (nm or "").strip()
                if len(t) < 4 or any(k in t for k in BAD):
                    continue
                if _re3.match(r"^[0-9A-Za-z×xX*.\-/（）()\s]+$", t):
                    continue
                if len(_re3.findall(r"[\u4e00-\u9fff]", t)) >= 3:
                    name_real += 1
        except sqlite3.OperationalError:
            pass
        full_name_ok = 0
        try:
            import re as _re2
            for (nm,) in con.execute("SELECT 名称 FROM quota_2017_full"):
                t = (nm or "").strip()
                if len(_re2.findall(r"[\u4e00-\u9fff]", t)) >= 4 and not t.startswith(("定额", "项目", "单价")):
                    full_name_ok += 1
        except sqlite3.OperationalError:
            pass
        full_name_glodon = 0
        try:
            from tools.engine.quota_2017_source import counts as _q17_counts, note as _q17_note
            full_name_glodon = int(_q17_counts(con)["from_glodon"])
            q17_note = _q17_note(full_items, full_labor, full_name_glodon)
        except (ImportError, sqlite3.OperationalError):
            q17_note = ("2017/2023 全量条目 %d 条（其中 %d 条带人工费）：三费由 PDF 文本层直取并自校验；"
                        "名称来源未统计" % (full_items, full_labor))
        import re as _re
        std_rows = con.execute("SELECT 定额编号 FROM std17_item_v2").fetchall()
        covered = 0
        for (code,) in std_rows:
            codes = [x.strip() for x in _re.split(r"[、,，;；\s]+", str(code or "")) if x.strip()]
            if any(c in fee_codes for c in codes):
                covered += 1
    finally:
        con.close()
    return {"production": prod, "priced": priced, "price_ratio": round(priced / max(prod, 1), 3),
            "candidates": cand, "quarantined": quar,
            "consumption": consum, "priceable": priceable,
            "quota2017": {"items": q17[0], "with_price": q17[1] or 0,
                          "with_labor": q17[2] or 0,
                          "fee_covered": covered,
                          "fee_coverage": round(covered / max(q17[0], 1), 3),
                          "fee_verified_rows": len(fee_codes),
                          "full_items": full_items,
                          "full_with_labor": full_labor,
                          "full_name_ok": full_name_ok,
                          "full_name_real": name_real,
                          "full_name_real_ratio": round(name_real / max(full_items, 1), 3),
                          "full_name_from_glodon": full_name_glodon,
                          "usable": bool(full_labor / max(full_items, 1) > 0.5
                                         and name_real / max(full_items, 1) > 0.8),
                          "consum_rows": consum_rows,
                          "consum_items_2017": consum_2017,
                          "consum_source": "GBQ4 批量导出（消耗量按册 CSV）",
                          "note": q17_note}}


def project_profile(pid: str) -> dict:
    """工程数据说明：口径、版次分布、可计价占比（供界面与导出共用）。"""
    cov = project_coverage(pid)
    con = sqlite3.connect(f"file:{_db(pid)}?mode=ro", uri=True)
    con.row_factory = sqlite3.Row
    rows = con.execute("SELECT quota_code FROM subitem").fetchall() \
        if con.execute("SELECT COUNT(*) FROM sqlite_master WHERE name='subitem'").fetchone()[0] else []
    con.close()
    editions = {}
    for r in rows:
        code = str(r["quota_code"] or "")
        ed = "2017" if code.startswith("17") else ("2023" if code.startswith("23") else "2000-2012")
        editions[ed] = editions.get(ed, 0) + 1
    return {"coverage": cov, "adopted_by_edition": editions,
            "note": "基价法计价；无基价条目不出数；2017 仅总价参考"}


CHAPTER = {"0101": "土石方工程", "0102": "地基处理与边坡支护", "0103": "桩基工程",
           "0104": "砌筑工程", "0105": "混凝土及钢筋混凝土", "0106": "金属结构",
           "0107": "木结构", "0108": "门窗", "0109": "屋面及防水", "0110": "保温隔热防腐",
           "0111": "楼地面装饰", "0112": "墙柱面装饰", "0113": "天棚", "0114": "油漆涂料裱糊",
           "0115": "其他装饰", "0116": "拆除", "0117": "措施项目",
           "0301": "机械设备安装", "0302": "电气设备安装", "0303": "热力设备安装",
           "0304": "炉窑砌筑", "0305": "静置设备与工艺金属结构", "0306": "工业管道",
           "0307": "消防工程", "0308": "给排水采暖燃气", "0309": "通风空调",
           "0310": "自动化控制仪表", "0313": "措施项目",
           "0401": "土石方工程", "0402": "道路工程", "0403": "桥涵工程", "0404": "隧道工程",
           "0405": "市政管网工程", "0406": "水处理工程", "0407": "生活垃圾处理",
           "0408": "路灯工程", "0409": "钢筋工程", "0410": "拆除工程", "0411": "措施项目",
           "0501": "绿化工程", "0502": "园路园桥假山", "0503": "园林景观工程"}


OTHER_DEFAULT = [
    ("一", "暂列金额", 0.0, "招标文件规定（一般按分部分项 10%~15%）"),
    ("二", "暂估价", 0.0, "材料暂估价 + 专业工程暂估价"),
    ("三", "计日工", 0.0, "人工/材料/机械按实计取"),
    ("四", "总承包服务费", 0.0, "按分包工程造价 1.5%~3%"),
]


def init_other(pid: str) -> dict:
    """按 GBQ4 默认模板初始化其他项目（幂等）。"""
    import sqlite3 as _sq
    con = _sq.connect(_db(pid))
    try:
        con.execute("""CREATE TABLE IF NOT EXISTS other_item(
            id INTEGER PRIMARY KEY AUTOINCREMENT, seq TEXT, name TEXT,
            amount REAL, src TEXT)""")
        n = con.execute("SELECT COUNT(*) FROM other_item").fetchone()[0]
        if n == 0:
            con.executemany("INSERT INTO other_item(seq, name, amount, src) VALUES (?,?,?,?)",
                            [(s_, nm, amt, "默认模板") for s_, nm, amt, _ in OTHER_DEFAULT])
            con.commit()
    finally:
        con.close()
    return other_items(pid)


def save_other(pid: str, rows: list[dict]) -> dict:
    """保存其他项目金额（按 seq 更新）。"""
    import sqlite3 as _sq
    con = _sq.connect(_db(pid))
    try:
        for r in rows:
            con.execute("UPDATE other_item SET amount=? WHERE seq=?",
                        (float(r.get("amount") or 0), str(r.get("seq") or "")))
        con.commit()
    finally:
        con.close()
    return other_items(pid)


def other_items(pid: str) -> dict:
    import sqlite3 as _sq
    con = _sq.connect(f"file:{_db(pid)}?mode=ro", uri=True)
    con.row_factory = _sq.Row
    try:
        items = [{"seq": r["seq"], "name": r["name"], "amount": r["amount"], "src": r["src"]}
                 for r in con.execute("SELECT seq, name, amount, src FROM other_item ORDER BY id")]
    except _sq.OperationalError:
        items = []
    finally:
        con.close()
    return {"items": items, "total": round(sum(i["amount"] or 0 for i in items), 2)}


def indicators(pid: str, area: float = 0.0) -> dict:
    """造价指标：按章汇总、占比、单方造价（面积由调用方给）。"""
    tree = project_tree(pid)
    rows = []
    total = 0.0
    for ch in tree["chapters"]:
        amt = sum(float(b.get("amount") or 0) for b in ch["items"])
        total += amt
        rows.append({"chapter": ch["chapter"], "code": ch["code"],
                     "bills": len(ch["items"]), "amount": round(amt, 2)})
    for r in rows:
        r["ratio"] = round(r["amount"] / total, 4) if total else 0
    rows.sort(key=lambda r: -r["amount"])
    return {"total": round(total, 2), "rows": rows,
            "area": area, "unit_cost": round(total / area, 2) if area else None}


def project_resources(pid: str) -> dict:
    """人材机汇总：按已采用子目的消耗量 × 含量 × 清单工程量 汇总（仅神机妙算库有明细）。"""
    proj = sqlite3.connect(f"file:{_db(pid)}?mode=ro", uri=True)
    proj.row_factory = sqlite3.Row
    try:
        rows = proj.execute(
            "SELECT b.code AS bcode, b.qty AS qty, s.quota_code AS quota, ifnull(s.content,1) AS content "
            "FROM boq_subitem s JOIN boq_item b ON b.id=s.item_id").fetchall()
    except sqlite3.OperationalError:
        rows = []
    finally:
        proj.close()
    if not rows:
        return {"items": [], "note": "尚未采用定额，无法汇总人材机"}
    qdb = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                       "out", "sjms_quota.sqlite")
    con = sqlite3.connect(f"file:{qdb}?mode=ro", uri=True)
    con.row_factory = sqlite3.Row
    agg: dict[tuple[str, str], dict] = {}
    missing = 0
    try:
        for r in rows:
            q = str(r["quota"] or "")
            lib = con.execute("SELECT 库 FROM quota WHERE 编号=? LIMIT 1", (q,)).fetchone()
            if not lib:
                missing += 1
                continue
            factor = float(r["content"] or 1) * float(r["qty"] or 1)
            for c in con.execute(
                    "SELECT 名称, 单位, 单价, 数量 FROM consumption WHERE 库=? AND 定额编号=?",
                    (lib["库"], q)):
                key = (c["名称"] or "", c["单位"] or "")
                d = agg.setdefault(key, {"name": key[0], "unit": key[1],
                                         "price": float(c["单价"] or 0), "qty": 0.0})
                d["qty"] += float(c["数量"] or 0) * factor
    finally:
        con.close()
    items = []
    for d in agg.values():
        d["amount"] = round(d["qty"] * d["price"], 2)
        d["qty"] = round(d["qty"], 3)
        items.append(d)
    items.sort(key=lambda x: -x["amount"])
    return {"items": items[:200], "count": len(items),
            "note": "仅统计有消耗量明细的定额；缺明细 %d 条" % missing}


def project_tree(pid: str) -> dict:
    """分部分项树：工程 → 章 → 清单 → 已采用子目。"""
    con = sqlite3.connect(f"file:{_db(pid)}?mode=ro", uri=True)
    con.row_factory = sqlite3.Row
    name = (con.execute("SELECT name FROM project LIMIT 1").fetchone() or [""])[0]
    bills = con.execute("SELECT id, code, name, unit, qty, ref_amount FROM boq_item ORDER BY id").fetchall()
    subs: dict[int, list] = {}
    try:
        for r in con.execute("SELECT item_id, quota_code, content FROM boq_subitem"):
            subs.setdefault(r["item_id"], []).append(
                {"quota": r["quota_code"], "content": r["content"] or ""})
    except sqlite3.OperationalError:
        pass
    con.close()
    chapters: dict[str, dict] = {}
    for b in bills:
        key = str(b["code"])[:4]
        ch = chapters.setdefault(key, {"chapter": CHAPTER.get(key, "其他项目"),
                                       "code": key, "items": []})
        ch["items"].append({"id": b["id"], "code": b["code"], "name": b["name"],
                            "unit": b["unit"], "qty": b["qty"],
                            "amount": b["ref_amount"], "subitems": subs.get(b["id"], [])})
    nodes = sorted(chapters.values(), key=lambda c: c["code"])
    return {"project": name or pid, "chapters": nodes,
            "counts": {"chapters": len(nodes), "bills": len(bills),
                       "subitems": sum(len(v) for v in subs.values())}}


def project_coverage(pid: str) -> dict:
    """本工程可组价占比：有历史套法 / 有可计价推荐 / 都没有。"""
    db = _db(pid)
    con = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
    con.row_factory = sqlite3.Row
    bills = con.execute("SELECT code, name FROM boq_item").fetchall()
    con.close()
    hist = sug = unpriced = gap = measure = 0
    FEE_WORDS = ("安全文明施工", "临时设施", "夜间施工", "二次搬运", "冬雨季", "已完工程保护",
                 "赶工", "检验试验", "工程定位", "特殊地区")
    REAL_WORDS = ("签证", "暂估", "认价", "索赔", "零星")
    for b in bills:
        code_s, name_s = str(b["code"]), (b["name"] or "")
        if code_s.startswith(("0413", "0411")) or any(w in name_s for w in FEE_WORDS):
            measure += 1                            # 措施费/措施项目：走费率，不进可用率
            continue
        if any(w in name_s for w in REAL_WORDS) or "B" in code_s:
            measure += 1                            # 签证/补充项：按实计价
            continue
        if plans_for(b["code"], limit_sources=1):
            hist += 1
            continue
        cand = _suggest(b["code"], b["name"] or "", k=3)
        if any((c.score >= 50 and c.base and c.base > 0) for c in cand):
            sug += 1
        elif any(c.score >= 50 for c in cand):
            unpriced += 1          # 有方案但缺基价：需补价后再用
        else:
            gap += 1
    n = len(bills) - measure
    return {"bills": len(bills), "measure": measure,
            "history": hist, "suggested": sug,
            "suggested_unpriced": unpriced, "gap": gap,
            "usable": hist + sug,
            "usable_ratio": round((hist + sug) / n, 3) if n else 0.0}


def check(pid: str) -> dict:
    con = sqlite3.connect(f"file:{_db(pid)}?mode=ro", uri=True)
    try:
        rep = check_db(con)
    finally:
        con.close()
    return {"total": rep.total,
            "issues": [{"level": f.level, "rule": f.rule, "code": f.code,
                        "message": f.message} for f in rep.findings]}


def check_summary(pid: str) -> dict:
    """体检汇总：按规则号计数 + 按专业计数，供界面概览。"""
    con = sqlite3.connect(f"file:{_db(pid)}?mode=ro", uri=True)
    try:
        rep = check_db(con)
    finally:
        con.close()
    by_rule: dict[str, int] = {}
    for f in rep.findings:
        by_rule[f.rule] = by_rule.get(f.rule, 0) + 1
    return {"total": rep.total, "issues": len(rep.findings),
            "by_rule": dict(sorted(by_rule.items(), key=lambda kv: -kv[1]))}


def audit_export_formats(send_id: str, audit_id: str, formats: tuple[str, ...] = ("xlsx",)) -> dict:
    """审减表：xlsx 必出，另可按需转 ods/pdf；转换失败显式报错，不静默缺件。"""
    xlsx = export_audit_xlsx(os.path.join(ROOT, send_id), os.path.join(ROOT, audit_id))
    outs = [xlsx]
    for fmt in ("ods", "pdf"):
        if fmt not in formats:
            continue
        outs.append(_convert_office(xlsx, fmt, os.path.dirname(xlsx)))
    return {"files": outs}


def export(pid: str, sheets: tuple[str, ...] | None = None) -> str:
    """导出包；sheets 为空则按默认五表。"""
    kw = {"sheets": sheets} if sheets else {}
    return export_pack(os.path.join(ROOT, pid), **kw)


def delete_project(pid: str) -> dict:
    """非破坏性删除：移到 out/_trash/<pid>_<时间戳>，可手工恢复。"""
    import datetime
    src = os.path.join(ROOT, pid)
    if not os.path.isdir(src):
        raise FileNotFoundError(pid)
    trash = os.path.join(ROOT, "_trash")
    os.makedirs(trash, exist_ok=True)
    dest = os.path.join(trash, "%s_%s" % (pid, datetime.datetime.now().strftime("%Y%m%d_%H%M%S")))
    shutil.move(src, dest)
    return {"moved_to": dest}


def fee_trace(pid: str, profession: str = "建筑工程") -> dict:
    return _fee_trace(os.path.join(ROOT, pid), profession)


def audit_compare(send_id: str, audit_id: str) -> dict:
    return diff_projects(os.path.join(ROOT, send_id), os.path.join(ROOT, audit_id))


def audit_export(send_id: str, audit_id: str) -> str:
    return export_audit_xlsx(os.path.join(ROOT, send_id), os.path.join(ROOT, audit_id))


def import_boq(upload_bytes: bytes, filename: str, name: str) -> dict:
    """把上传的清单 xlsx 导入为新工程（调用 CLI，保持单一实现）。"""
    base = os.path.splitext(os.path.basename(filename))[0][:24]
    safe = "".join(ch for ch in base if ch.isalnum() or ch in "-_") or "upload"
    pid = "imp_" + safe
    target = os.path.join(ROOT, pid)
    if os.path.isdir(target):
        shutil.rmtree(target)
    tmp = os.path.join(tempfile.gettempdir(), os.path.basename(filename))
    with open(tmp, "wb") as f:
        f.write(upload_bytes)
    py = sys.executable
    cli = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "tools", "cli.py")
    init = subprocess.run([py, "-B", "-X", "utf8", cli, "init", "--dir", target, "--name", name,
                           "--boq", "2013", "--tax", "一般"],
                          capture_output=True, text=True, encoding="utf-8")
    if init.returncode != 0:
        raise RuntimeError("init 失败：" + (init.stderr or init.stdout)[-300:])
    fmt = "gbq-xls" if filename.lower().endswith(".xls") else "xlsx"
    imp = subprocess.run([py, "-B", "-X", "utf8", cli, "import-boq-xlsx", "--dir", target,
                          "--xlsx", tmp, "--fmt", fmt],
                         capture_output=True, text=True, encoding="utf-8")
    if imp.returncode != 0:
        raise RuntimeError("导入失败：" + (imp.stderr or imp.stdout)[-300:])
    con = sqlite3.connect(f"file:{os.path.join(target, 'project.db')}?mode=ro", uri=True)
    n = con.execute("SELECT COUNT(*) FROM boq_item").fetchone()[0]
    con.close()
    out = {"id": pid, "bills": n}
    # 导入即试算：能算出总造价就一并返回（缺源则给原因，不编数）
    try:
        tr = _fee_trace(target)
        fenbu = next((i["amount"] for i in tr["items"] if i["name"] == "分部分项工程费"), "0")
        if float(fenbu) <= 0:
            out["total"] = None
            out["note"] = "清单未组价（无定额子目），不出总造价"
        else:
            out["total"] = tr["total"]
            out["balanced"] = tr["balanced"]
    except Exception as exc:
        out["total"] = None
        out["note"] = "未能计价：%s" % str(exc)[:80]
    return out


def pipeline(pid: str, profession: str = "建筑工程", formats: tuple[str, ...] = ("xlsx",)) -> dict:
    """一键：取费 → 导出包 → 可选转 ods/pdf；转换失败显式报错，不静默缺件。"""
    d = os.path.join(ROOT, pid)
    trace = _fee_trace(d, profession)
    xlsx = export_pack(d, profession=profession)
    outs = [xlsx]
    for fmt in ("ods", "pdf"):
        if fmt not in formats:
            continue
        outs.append(_convert_office(xlsx, fmt, os.path.dirname(xlsx)))
    return {"project": pid, "total": trace["total"], "balanced": trace["balanced"],
            "files": outs}

def _annotate_prefix(bills: list) -> None:
    """给清单定额补「专业前缀 / 候选册 / 歧义」标注（原地修改）。

    - 已带前缀：标为 exact；
    - 唯一命中：自动补前缀建议；
    - 多册同名编号：标 ambiguous 并列出候选，绝不擅自选一个。
    """
    import importlib.util as _iu
    here = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    try:
        spec = _iu.spec_from_file_location("qp", os.path.join(here, "tools", "engine", "quota_prefix.py"))
        qp = _iu.module_from_spec(spec)
        spec.loader.exec_module(qp)
    except Exception:                                        # noqa: BLE001
        return
    try:
        spec2 = _iu.spec_from_file_location(
            "bcm", os.path.join(here, "tools", "engine", "bill_code_map.py"))
        bcm = _iu.module_from_spec(spec2)
        spec2.loader.exec_module(bcm)
    except Exception:                                        # noqa: BLE001
        bcm = None
    for b in bills:
        if bcm:
            info = bcm.parse(b.get("编码") or "")
            b["专业"] = info.get("专业") or ""
            b["建议前缀"] = bcm.recommend_prefix(b.get("编码") or "")
        for q in b.get("定额") or []:
            code = str(q.get("编号") or "")
            if not code:
                continue
            info = qp.resolve(code)
            if info.get("状态") == "OK":
                q["前缀状态"] = "exact"
                q["前缀建议"] = code
                continue
            cands = info.get("候选") or []
            if len(cands) == 1:
                pre = qp.book_prefix(cands[0]["册"])
                q["前缀状态"] = "suggest"
                q["前缀建议"] = pre + "-" + code
                q["册"] = cands[0]["册"]
            elif len(cands) > 1:
                names = {(c.get("名称") or "").strip() for c in cands}
                if len(names) == 1:
                    # 同名多来源（广联达导出 + 老库重复），不是真歧义，取广联达优先
                    pref = next((c for c in cands if not str(c["册"]).startswith("老库")), cands[0])
                    q["前缀状态"] = "duplicate"
                    q["前缀建议"] = qp.book_prefix(pref["册"]) + "-" + code
                    q["册"] = pref["册"]
                else:
                    q["前缀状态"] = "ambiguous"
                    q["候选册"] = [{"册": c["册"], "名称": c["名称"],
                                    "前缀": qp.book_prefix(c["册"])} for c in cands[:5]]
            else:
                q["前缀状态"] = "unknown"


def project_cost_basis(pid: str) -> dict:
    """从工程库取「造价取费基数」：分部分项合价、清单条数、可用的定额清单。

    人工费/机械费：若工程内有定额子目且能在消耗量库中匹配到，则汇总给出；否则为 None，
    由使用方补录（不臆造）。
    """
    import json as _json
    import sqlite3 as _sq
    path = os.path.join(ROOT, "projects", "v1", pid, "project.json")
    if not os.path.isfile(path):
        return {"状态": "无此工程"}
    d = _json.load(open(path, encoding="utf-8"))
    total = 0.0
    bills_n = 0
    quota_codes = []
    for u in d.get("project", {}).get("units", []):
        for sec in u.get("sections", []):
            for b in sec.get("bills", []):
                bills_n += 1
                try:
                    total += float(str(b.get("amount") or 0).replace(",", ""))
                except ValueError:
                    pass
                for q in b.get("quotas") or []:
                    if q.get("no"):
                        quota_codes.append(str(q["no"]))
    labor = mech = None
    matched = 0
    if quota_codes:
        qdb = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                           "out", "sjms_quota.sqlite")
        if os.path.isfile(qdb):
            con = _sq.connect(f"file:{qdb}?mode=ro", uri=True)
            try:
                lab = mac = 0.0
                for code in set(quota_codes):
                    rows = con.execute(
                        "SELECT 单价, 消耗量, 类别 FROM quota_consum_full WHERE 子目编号=? LIMIT 500",
                        (code,)).fetchall()
                    if not rows:
                        continue
                    matched += 1
                    for price, qty, kind in rows:
                        amt = float(price or 0) * float(qty or 0)
                        if str(kind) == "1":
                            lab += amt
                        elif str(kind) == "3":
                            mac += amt
                if matched:
                    labor, mech = round(lab, 2), round(mac, 2)
            finally:
                con.close()
    # 清单明细（供清单级组价）
    bills_out = []
    for u in d.get("project", {}).get("units", []):
        for sec in u.get("sections", []):
            for b in sec.get("bills", []):
                bills_out.append({
                    "编码": str(b.get("code") or ""),
                    "名称": str(b.get("name") or ""),
                    "单位": str(b.get("unit") or ""),
                    "工程量": float(b.get("qty") or 0) if str(b.get("qty") or "0").replace(".", "", 1).isdigit() else 0.0,
                    "综合单价": float(b.get("price") or 0) if str(b.get("price") or "0").replace(".", "", 1).isdigit() else 0.0,
                    "合价": float(str(b.get("amount") or 0).replace(",", "")) if str(b.get("amount") or "0").replace(".", "", 1).replace(",", "").isdigit() else 0.0,
                    "定额": [{"编号": str(q.get("no") or ""), "名称": str(q.get("name") or ""),
                              "工程量": str(q.get("qty") or "")} for q in (b.get("quotas") or [])],
                })
    _annotate_prefix(bills_out)
    return {"状态": "OK", "工程": d.get("project_id", pid),
            "清单": bills_out,
            "名称": d.get("project", {}).get("name", ""),
            "口径": (d.get("source_meta") or {}).get("caliber", ""),
            "分部分项": round(total, 2), "清单条数": bills_n,
            "定额条数": len(set(quota_codes)), "匹配消耗量定额": matched,
            "人工费": labor, "机械费": mech,
            "说明": ("人工/机械费按定额消耗量汇总" if matched
                     else "工程内定额未匹配到消耗量库，人工/机械费需补录")}
