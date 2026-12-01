# -*- coding: utf-8 -*-
"""工作台功能模块 API（供编制台外壳挂载）。

把「定额库推荐 / 人材机 / 造价指标 / 数据质量 / 分部分项树」等模块暴露为
独立路由，前缀 /mod，既可挂在 app.main 也可挂在 tools.web.app。
"""
from __future__ import annotations

import os

from fastapi import APIRouter, HTTPException

from app import service

router = APIRouter(prefix="/mod", tags=["modules"])


@router.get("/projects")
def mod_projects():
    """可选工程：app 工程库（project.db）+ 编制台 v1 工程（project.json）。"""
    try:
        items = [dict(x, store="db") for x in service.list_projects()]
        try:
            from app import v1_bridge
            items += v1_bridge.list_v1()
        except Exception:
            pass
        return {"items": items}
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc))


@router.get("/health")
def mod_health():
    try:
        return service.health()
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc))


@router.get("/quota-quality")
def mod_quota_quality():
    try:
        return service.quota_quality()
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc))


@router.get("/{pid}/coverage")
def mod_coverage(pid: str):
    try:
        return service.project_coverage(pid)
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc))


@router.get("/{pid}/tree")
def mod_tree(pid: str):
    try:
        from app import v1_bridge
        v1 = v1_bridge.tree(pid)
        if v1 is not None:
            return v1
        return service.project_tree(pid)
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc))


@router.get("/{pid}/indicators")
def mod_indicators(pid: str, area: float = 0.0):
    try:
        from app import v1_bridge
        v1 = v1_bridge.indicators(pid, area)
        if v1 is not None:
            return v1
        return service.indicators(pid, area)
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc))


@router.get("/{pid}/resources")
def mod_resources(pid: str):
    try:
        from app import v1_bridge
        v1 = v1_bridge.resources(pid)
        if v1 is not None:
            return v1
        return service.project_resources(pid)
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc))


@router.get("/{pid}/measure")
def mod_measure(pid: str):
    """措施项目（读工程 measure_item 表）。"""
    import sqlite3 as _sq
    try:
        con = _sq.connect(f"file:{service._db(pid)}?mode=ro", uri=True)
        con.row_factory = _sq.Row
        try:
            items = [{"name": r["name"], "base": r["base"], "rate": r["rate"],
                      "amount": r["amount"], "src": r["src"]}
                     for r in con.execute("SELECT name, base, rate, amount, src FROM measure_item")]
        except _sq.OperationalError:
            items = []
        finally:
            con.close()
        # 单价措施（0411/0413 清单）单列，避免在可用率里被隐形
        unit_measure = []
        try:
            from app import v1_bridge
            t = v1_bridge.tree(pid) or service.project_tree(pid)
            for ch in (t or {}).get("chapters", []):
                for b in ch.get("items", []):
                    if str(b.get("code", "")).startswith(("0411", "0413")):
                        unit_measure.append({"code": b.get("code"), "name": b.get("name"),
                                             "unit": b.get("unit"), "qty": b.get("qty"),
                                             "amount": b.get("amount")})
        except Exception:
            pass
        return {"items": items, "unit_measure": unit_measure,
                "note": "总价措施按费用定额费率计取；单价措施（0411/0413）按定额另行组价"}
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc))


@router.get("/{pid}/measure-check")
def mod_measure_check(pid: str):
    """措施金额自检：本系统合计 vs 取费结果措施金额（标注差异性质）。"""
    import json as _json
    import sqlite3 as _sq
    try:
        con = _sq.connect(f"file:{service._db(pid)}?mode=ro", uri=True)
        try:
            m_total = 0.0
            try:
                m_total = float(con.execute(
                    "SELECT ifnull(SUM(amount),0) FROM measure_item").fetchone()[0] or 0)
            except _sq.OperationalError:
                pass
            unit = 0.0
            try:
                unit = float(con.execute(
                    "SELECT ifnull(SUM(ifnull(ref_amount,0)),0) FROM boq_item "
                    "WHERE substr(code,1,4) IN ('0411','0413')").fetchone()[0] or 0)
            except _sq.OperationalError:
                pass
            fee = {}
            try:
                row = con.execute("SELECT payload FROM fee_result ORDER BY id DESC LIMIT 1").fetchone()
                if row:
                    fee = _json.loads(row[0]).get("fee") or {}
            except Exception:
                pass
            fee_unpriced = int(fee.get("unpriced") or 0)
            try:
                db_unpriced = int(con.execute(
                    "SELECT COUNT(*) FROM boq_item WHERE ifnull(ref_amount,0)=0").fetchone()[0])
            except _sq.OperationalError:
                db_unpriced = 0
            unpriced = max(fee_unpriced, db_unpriced)
        finally:
            con.close()
        f_measure = float(fee.get("措施") or 0)
        mine = round(m_total + unit, 2)
        diff = round(mine - f_measure, 2)
        if abs(diff) <= 0.01:
            verdict = "一致"
        elif f_measure == 0:
            verdict = "取费未计"
        elif unpriced > 0:
            verdict = "口径不同源（取费仅含已组价，未组价 %d 条）" % unpriced
        else:
            verdict = "不一致，需核查"
        return {"total_measure": round(m_total, 2), "unit_measure": round(unit, 2),
                "mine": mine, "fee_measure": f_measure, "diff": diff,
                "unpriced": unpriced, "fee_unpriced": fee_unpriced,
                "db_unpriced": db_unpriced, "verdict": verdict}
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc))


@router.post("/{pid}/detach")
def mod_detach(pid: str, code: str, quota: str):
    """撤销采用：v1 工程移除 project.json 里的该定额；工程库删除子目。"""
    try:
        from app import v1_bridge
        got = v1_bridge.detach(pid, code, quota)
        if got is not None:
            return got
        import sqlite3 as _sq
        con = _sq.connect(service._db(pid))
        try:
            con.execute("DELETE FROM boq_subitem WHERE quota_code=? AND item_id IN "
                        "(SELECT id FROM boq_item WHERE code=?)", (quota, code))
            con.commit()
        finally:
            con.close()
        try:
            from app import audit_log
            audit_log.write(pid, "detach-db", code, quota, "", "", "撤销")
        except Exception:
            pass
        return {"store": "db", "code": code, "quota": quota}
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc))


@router.post("/ops-log/{log_id}/undo")
def mod_undo(log_id: int):
    """按操作留痕撤销一次采用（只支持 attach 类记录）。"""
    try:
        from app import audit_log, v1_bridge
        rows = [r for r in audit_log.read("", 500) if r["id"] == int(log_id)]
        if not rows:
            raise HTTPException(status_code=404, detail="记录不存在")
        rec = rows[0]
        if not str(rec["action"]).startswith("attach"):
            raise HTTPException(status_code=400, detail="该记录不是采用动作，不能撤销")
        pid, code, quota = rec["pid"], rec["code"], rec["quota"]
        got = v1_bridge.detach(pid, code, quota)
        if got is None:
            import sqlite3 as _sq
            con = _sq.connect(service._db(pid))
            try:
                con.execute("DELETE FROM boq_subitem WHERE quota_code=? AND item_id IN "
                            "(SELECT id FROM boq_item WHERE code=?)", (quota, code))
                con.commit()
            finally:
                con.close()
            audit_log.write(pid, "detach-db", code, quota, "", "", "撤销(log %d)" % log_id)
        return {"ok": True, "undone": log_id, "pid": pid, "code": code, "quota": quota}
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc))


@router.get("/{pid}/suggest-all")
def mod_suggest_all(pid: str, limit: int = 50, only_missing: bool = True, k: int = 2):
    """批量建议：逐条清单给 Top-N 候选，供人工逐条确认（不自动写入）。"""
    try:
        from tools.engine.quota_suggest import suggest as _sug
        from app import v1_bridge
        tree = None
        try:
            tree = v1_bridge.tree(pid)
        except Exception:
            tree = None
        if tree is None:
            tree = service.project_tree(pid)
        out = []
        for ch in (tree or {}).get("chapters", []):
            for b in ch.get("items", []):
                code, name = str(b.get("code")), b.get("name") or ""
                if str(code).startswith(("0411", "0413")):
                    continue
                if only_missing and b.get("subitems"):
                    continue
                rows = _sug(code, name, k=k, unit_hint=b.get("unit") or "")
                out.append({"code": code, "name": name, "unit": b.get("unit") or "",
                            "candidates": [{"quota": r.quota, "name": r.name, "base": r.base,
                                            "score": r.score, "src": getattr(r, "src", ""),
                                            "priceable": bool(r.base and r.base > 0)}
                                           for r in rows]})
                if len(out) >= limit:
                    break
            if len(out) >= limit:
                break
        return {"items": out, "count": len(out)}
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc))


@router.post("/{pid}/export-tender")
def mod_export_tender(pid: str, file_no: str = ""):
    """生成成套投标报价报表（表-01/02/05/06/08/09/15），A4 排版。"""
    try:
        import datetime as _dt
        from tools.reports.tender_set import build as _build
        root = os.environ.get(
            "PRICING_ROOT",
            os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "out"))
        project_dir = os.path.join(root, pid)
        if not os.path.isfile(os.path.join(project_dir, "project.db")):
            raise HTTPException(status_code=400, detail="该工程不是工程量清单库工程（无 project.db）")
        name = "成套报表_%s.xlsx" % _dt.date.today().strftime("%Y%m%d")
        out_path = os.path.join(project_dir, "out", name)
        path = _build(project_dir, out_path, file_no=file_no)
        return {"path": path, "sheets": ["表-01", "表-02", "表-05", "表-06", "表-08", "表-09", "表-15"]}
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc))


@router.get("/{pid}/editions")
def mod_editions(pid: str):
    """工程所用定额版次构成（用于标注 2017/2023「仅总价参考」）。"""
    import collections
    import json as _json
    import sqlite3 as _sq
    try:
        con = _sq.connect(f"file:{service._db(pid)}?mode=ro", uri=True)
        con.row_factory = _sq.Row
        codes = []
        try:
            codes = [r["quota_code"] for r in con.execute("SELECT quota_code FROM boq_subitem")]
        except _sq.OperationalError:
            try:
                row = con.execute("SELECT payload FROM fee_result ORDER BY id DESC LIMIT 1").fetchone()
                if row:
                    payload = _json.loads(row[0])
                    for it in payload.get("items") or []:
                        for sb in it.get("subs") or []:
                            codes.append(sb.get("quota"))
            except Exception:
                pass
        con.close()

        def edition_of(code: str) -> str:
            c = str(code or "")
            if c.startswith("17") or "-2017-" in c:
                return "2017"
            if c.startswith("23") or "-2023-" in c:
                return "2023"
            if c[:2] in ("tj", "zs", "az", "sz", "yl"):
                return "2000-2006"
            if "2004" in c or "2001" in c or "2002" in c or "2006" in c:
                return "2000-2006"
            if c.startswith("C") or c[:1].isdigit():
                return "2000-2006"
            return "未识别"

        cnt = collections.Counter(edition_of(c) for c in codes if c)
        risky = cnt.get("2017", 0) + cnt.get("2023", 0)
        unknown = cnt.get("未识别", 0)
        if risky:
            note = "含 2017/2023 定额 %d 条：仅供总价参考，不作审定依据" % risky
        elif unknown:
            note = "含未识别版次 %d 条，需人工确认后方可出数" % unknown
        else:
            note = "全部为 2000–2006 序列定额，可按基价法出数"
        return {"counts": dict(cnt), "total": sum(cnt.values()),
                "risk": bool(risky), "unknown": unknown, "note": note}
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc))


@router.get("/{pid}/cost-summary")
def mod_cost_summary(pid: str):
    """统一造价口径：分部分项+措施+其他+材料价差+规费+税金，含状态标注。"""
    import json as _json
    import sqlite3 as _sq
    try:
        con = _sq.connect(f"file:{service._db(pid)}?mode=ro", uri=True)
        con.row_factory = _sq.Row
        try:
            def money(v):
                try:
                    return round(float(str(v).replace(",", "") or 0), 2)
                except (TypeError, ValueError):
                    return 0.0
            bill = 0.0
            measures = 0.0
            adjust = 0.0
            try:
                rows = con.execute("SELECT code, ref_amount FROM boq_item").fetchall()
                bill = sum(money(r["ref_amount"]) for r in rows)
            except _sq.OperationalError:
                pass
            try:
                measures = sum(money(r["amount"]) for r in con.execute("SELECT amount FROM measure_item"))
            except _sq.OperationalError:
                pass
            try:
                row = con.execute("SELECT IFNULL(SUM(diff_amount),0) FROM price_adjust_log").fetchone()
                adjust = money(row[0]) if row else 0.0
            except _sq.OperationalError:
                pass
            others = 0.0
            try:
                others = sum(money(r["amount"]) for r in con.execute("SELECT amount FROM other_item"))
            except _sq.OperationalError:
                pass
            fee = {}
            fee_items = []
            try:
                rr = con.execute("SELECT payload FROM fee_result ORDER BY id DESC LIMIT 1").fetchone()
                if rr:
                    payload = _json.loads(rr[0])
                    fee = payload.get("fee") or {}
                    fee_items = payload.get("items") or []
            except Exception:
                fee = {}
            if not bill and fee_items:          # 清单未回写金额时用取费结果的逐条合价
                bill = sum(money(i.get("amount")) for i in fee_items)
        finally:
            con.close()
        guifei = money(fee.get("规费"))
        shuijin = money(fee.get("税金"))
        subtotal = round(bill + measures + others + adjust, 2)
        total = round(subtotal + guifei + shuijin, 2) if (guifei or shuijin) else None
        return {"bill": bill, "measure": round(measures, 2), "other": round(others, 2),
                "price_adjust": round(adjust, 2), "subtotal_no_fee": subtotal,
                "guifei": guifei, "shuijin": shuijin, "total": total,
                "status": "含规费税金" if total else "缺规费税金（只给小计）"}
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc))


@router.get("/{pid}/tax-status")
def mod_tax_status(pid: str):
    """计税确认状态（未确认时导出审定件会被硬门禁阻断）。"""
    import sqlite3 as _sq
    try:
        con = _sq.connect(f"file:{service._db(pid)}?mode=ro", uri=True)
        con.row_factory = _sq.Row
        try:
            cols = {r[1] for r in con.execute("PRAGMA table_info(project)")}
            info = dict(con.execute("SELECT * FROM project LIMIT 1").fetchone() or {})
        except _sq.OperationalError:
            cols, info = set(), {}
        finally:
            con.close()
        by = info.get("tax_confirmed_by") if "tax_confirmed_by" in cols else None
        return {"confirmed": bool(by),
                "tax": info.get("tax") if "tax" in cols else None,
                "basis": info.get("tax_basis") if "tax_basis" in cols else None,
                "by": by,
                "at": info.get("tax_confirmed_at") if "tax_confirmed_at" in cols else None,
                "note": "未确认前不得导出电子标书与审定报表（硬门禁）"}
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc))


@router.post("/{pid}/tax-confirm")
def mod_tax_confirm(pid: str, tax: str, basis: str = "", by: str = ""):
    """确认计税方式（一般/简易），写 project 三列 + 操作留痕。"""
    import datetime as _dt
    import sqlite3 as _sq
    if tax not in ("一般", "简易"):
        raise HTTPException(status_code=400, detail="tax 只能是「一般」或「简易」")
    try:
        con = _sq.connect(service._db(pid))
        try:
            cols = {r[1] for r in con.execute("PRAGMA table_info(project)")}
            for col in ("tax_confirmed_by", "tax_confirmed_at", "tax_basis", "tax"):
                if col not in cols:
                    con.execute("ALTER TABLE project ADD COLUMN %s TEXT" % col)
            con.execute("UPDATE project SET tax=?, tax_basis=?, tax_confirmed_by=?, "
                        "tax_confirmed_at=?",
                        (tax, basis, by or "web", _dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S")))
            con.commit()
        finally:
            con.close()
        try:
            from app import audit_log
            audit_log.write(pid, "tax-confirm", "", "", "计税=%s" % tax, 0, basis or "")
        except Exception:
            pass
        return {"confirmed": True, "tax": tax, "basis": basis, "by": by or "web"}
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc))


@router.get("/timeshift/search")
def mod_timeshift_search(q: str = "", limit: int = 50):
    """台班参考价：机械/仪表台班条目 + 材料价库可匹配的租赁参考价（不进合计）。"""
    try:
        from tools.engine import timeshift as ts
        return ts.search(q, limit)
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc))


@router.get("/regs/docs")
def mod_regs_docs():
    """规范/费用定额条文库文档清单（来源：本地 OCR 与网页正文）。"""
    try:
        from tools.engine import regs
        return {"items": regs.docs()}
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc))


@router.get("/regs/for-quota")
def mod_regs_for_quota(name: str, limit: int = 3):
    """给定定额/清单名称，回推相关规范条文（用于组价依据留痕）。"""
    try:
        import re as _re
        from tools.engine import regs
        words = [w for w in _re.split(r"[\s,，、()（）]+", name or "")
                 if len(w) >= 3 and not _re.search(r"\d", w)][:3]
        hits, seen = [], set()
        for w in words:
            for it in regs.search(w, limit=limit)["items"]:
                key = (it["doc"], it["page"], it["body"][:30])
                if key in seen:
                    continue
                seen.add(key)
                hits.append({**it, "matched_word": w})
                if len(hits) >= limit:
                    break
            if len(hits) >= limit:
                break
        if not hits and words:                 # 兜底：用前两个汉字再搜一次
            short = words[0][:2]
            for it in regs.search(short, limit=limit)["items"]:
                hits.append({**it, "matched_word": short})
        # 计价规范优先（2024/2013 清单计价标准），其余按文档名排序
        hits.sort(key=lambda x: (0 if "清单计价" in x["doc"] else 1, x["doc"]))
        return {"items": hits[:limit], "words": words}
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc))


@router.get("/regs/search")
def mod_regs_search(q: str, doc: str = "", clause: str = "", limit: int = 30):
    """条文检索：返回文档/页码/条号/正文（可直接引用为计价依据）。"""
    try:
        from tools.engine import regs
        return regs.search(q, doc, clause, limit)
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc))


@router.get("/info/issues")
def mod_info_issues():
    """材料信息价期数与可靠性（全省，2021-04 起）。"""
    try:
        from tools.engine import info_price as ip
        if not ip.available():
            return {"issues": [], "usable_rows": 0, "note": "未发现 out/信息价/info_price.sqlite"}
        return ip.issues()
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc))


@router.get("/info/search")
def mod_info_search(name: str = "", spec: str = "", city: str = "", period: str = "",
                    limit: int = 50):
    try:
        from tools.engine import info_price as ip
        return ip.search(name, spec, city, period, limit)
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc))


@router.get("/info/series")
def mod_info_series(name: str, spec: str = "", unit: str = "", city: str = "",
                    limit: int = 60):
    """材料价格时序与指数（首期=100）。"""
    try:
        from tools.engine import info_price as ip
        return ip.series(name, spec, unit, city, limit)
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc))


@router.post("/info/trend.xlsx")
def mod_info_trend_xlsx(name: str, spec: str = "", unit: str = "", city: str = "",
                        movers_city: str = ""):
    """导出材料价格走势与涨跌幅榜（xlsx，A4 横向）。"""
    try:
        import datetime as _dt
        from tools.reports.price_trend import build as _build
        root = os.environ.get(
            "PRICING_ROOT",
            os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "out"))
        out = os.path.join(root, "reports",
                           "材料价格走势_%s_%s.xlsx"
                           % (name, _dt.date.today().strftime("%Y%m%d")))
        return {"path": _build(out, name=name, spec=spec, unit=unit, city=city,
                               movers_city=movers_city)}
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc))


@router.get("/info/movers")
def mod_info_movers(city: str = "", period_from: str = "", period_to: str = "",
                    limit: int = 15):
    """涨跌幅榜（同材料首末期对比，剔除极端错配）。"""
    try:
        from tools.engine import info_price as ip
        return ip.movers(city, period_from, period_to, limit)
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc))


@router.get("/{pid}/info-compare")
def mod_info_compare(pid: str, city: str = "", limit: int = 100):
    """工程人材机 ↔ 信息价对照（仅本系统工程库）。"""
    try:
        from tools.engine import info_price as ip
        res = service.project_resources(pid)
        got = ip.suggest_for_materials(res.get("items") or [], city=city, limit=limit)
        got["project_note"] = res.get("note")
        return got
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc))


@router.get("/{pid}/price-adjust")
def mod_price_adjust(pid: str, period: str = "", city: str = "", limit: int = 300):
    """信息价调价建议：工程人材机 ↔ 指定期数/城市信息价（只读建议）。"""
    try:
        from tools.engine import price_adjust as pa
        res = service.project_resources(pid)
        got = pa.plan(res.get("items") or [], period=period, city=city, limit=limit)
        got["project_note"] = res.get("note")
        return got
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc))


@router.post("/{pid}/price-adjust.xlsx")
def mod_price_adjust_xlsx(pid: str, period: str = "", city: str = ""):
    """导出调价建议表（xlsx，A4 横向排版）。"""
    try:
        import datetime as _dt
        from tools.engine import price_adjust as pa
        res = service.project_resources(pid)
        got = pa.plan(res.get("items") or [], period=period, city=city)
        root = os.environ.get(
            "PRICING_ROOT",
            os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "out"))
        out = os.path.join(root, pid, "out",
                           "调价建议表_%s.xlsx" % _dt.date.today().strftime("%Y%m%d"))
        pa.write_xlsx(pid, got["rows"], out,
                      title_note="%s 信息价 %s %s" % (pid, period or "最新", city or "全省"))
        return {"path": out, "matched": got["matched"], "total": got["total"],
                "delta_amount": got["delta_amount"]}
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc))


@router.post("/{pid}/price-adjust/apply")
def mod_price_adjust_apply(pid: str, rows: list[dict], period: str = "", city: str = ""):
    """把调价建议落地到工程（写 price_adjust_log，可撤销；不改定额库）。"""
    import sqlite3 as _sq
    import datetime as _dt
    try:
        con = _sq.connect(service._db(pid))
        try:
            con.execute("""CREATE TABLE IF NOT EXISTS price_adjust_log(
                id INTEGER PRIMARY KEY AUTOINCREMENT, ts TEXT, period TEXT, city TEXT,
                name TEXT, unit TEXT, qty REAL, old_price REAL, new_price REAL,
                diff_amount REAL, note TEXT)""")
            ts = _dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            n, delta = 0, 0.0
            for r in rows or []:
                try:
                    old = float(r.get("old") or 0)
                    new = float(r.get("new") or 0)
                except (TypeError, ValueError):
                    continue
                if new <= 0:
                    continue                      # 未匹配/无价不落地
                qty = float(r.get("qty") or 0)
                d = round((new - old) * qty, 2)
                con.execute("INSERT INTO price_adjust_log(ts, period, city, name, unit, qty, "
                            "old_price, new_price, diff_amount, note) VALUES (?,?,?,?,?,?,?,?,?,?)",
                            (ts, period, city, r.get("name"), r.get("unit"), qty, old, new, d,
                             r.get("note") or ""))
                n += 1
                delta += d
            con.commit()
        finally:
            con.close()
        try:
            from app import audit_log
            audit_log.write(pid, "price-adjust", "", "", "材料调价 %d 条" % n, round(delta, 2),
                            "%s %s" % (period or "最新", city or "全省"))
        except Exception:
            pass
        return {"applied": n, "delta_amount": round(delta, 2)}
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc))


@router.get("/{pid}/price-adjust/log")
def mod_price_adjust_log(pid: str, limit: int = 200):
    import sqlite3 as _sq
    try:
        con = _sq.connect(f"file:{service._db(pid)}?mode=ro", uri=True)
        con.row_factory = _sq.Row
        try:
            rows = [dict(r) for r in con.execute(
                "SELECT * FROM price_adjust_log ORDER BY id DESC LIMIT ?", (int(limit),))]
        except _sq.OperationalError:
            rows = []
        finally:
            con.close()
        return {"items": rows, "count": len(rows),
                "delta_total": round(sum(r["diff_amount"] or 0 for r in rows), 2)}
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc))


@router.delete("/{pid}/price-adjust/log/{log_id}")
def mod_price_adjust_undo(pid: str, log_id: int):
    import sqlite3 as _sq
    try:
        con = _sq.connect(service._db(pid))
        try:
            cur = con.execute("DELETE FROM price_adjust_log WHERE id=?", (int(log_id),))
            con.commit()
        finally:
            con.close()
        if cur.rowcount == 0:
            raise HTTPException(status_code=404, detail="记录不存在")
        return {"undone": log_id}
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc))


@router.get("/indicator-lib")
def mod_indicator_lib(code: str = "", limit: int = 20):
    """造价指标库：按清单编码前 9 位统计「综合单价」区间（Σ 基价×折算含量）。

    剔除：夹具来源（test/demo/fixture）、单位折算离群值（>10 万）。
    """
    try:
        import sqlite3 as _sq
        import statistics as _st
        root = os.environ.get(
            "PRICING_ROOT",
            os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "out"))
        con = _sq.connect(f"file:{os.path.join(root, 'sjms_quota.sqlite')}?mode=ro", uri=True)
        try:
            key = (code or "")[:9]
            sql = ("SELECT r.清单编码, ifnull(r.折算含量, r.含量) AS k, q.基价, r.来源文件 AS src, "
                   "r.定额编号 AS no FROM bill_quota_ref_all r LEFT JOIN quota q ON q.编号=r.定额编号")
            args: list = []
            if key:
                sql += " WHERE r.清单编码 LIKE ?"
                args.append(key + "%")
            rows = con.execute(sql, args).fetchall()
            flagged = set()
            try:
                flagged = {(r[0], r[1]) for r in con.execute(
                    "SELECT code, quota FROM ref_pair_flags")}
            except _sq.OperationalError:
                flagged = set()
        finally:
            con.close()

        fixture = ("test", "demo", "fixture")
        unit: dict[str, float] = {}
        proj_unit: dict[tuple[str, str], float] = {}
        skipped_fixture = 0
        skipped_flag = 0
        for c_, k, base, src, no in rows:
            if any(f in str(src or "").lower() for f in fixture):
                skipped_fixture += 1
                continue
            if (str(c_), str(no)) in flagged:      # 口径核对标记的可疑配对不进指标
                skipped_flag += 1
                continue
            try:
                kk = float(k or 0)
                bb = float(base or 0)
            except (TypeError, ValueError):
                continue
            if kk <= 0 or bb <= 0:
                continue
            unit[str(c_)] = unit.get(str(c_), 0.0) + kk * bb
            proj_unit[(str(c_), str(src or ""))] = proj_unit.get((str(c_), str(src or "")), 0.0) + kk * bb

        dropped = sum(1 for v in unit.values() if v > 100000)
        unit = {k2: v for k2, v in unit.items() if 0 < v <= 100000}
        buckets: dict[str, list] = {}
        for c_, v in unit.items():
            buckets.setdefault(c_[:9], []).append(v)
        # 稳健修剪：先取中位数，再剔除超出 [中位/5, 中位×5] 的样本（历史套法里含少量口径错配）
        trimmed = 0
        for k2, vals in list(buckets.items()):
            if len(vals) >= 5:
                med = _st.median(vals)
                keep = [v for v in vals if med / 5 <= v <= med * 5]
                trimmed += len(vals) - len(keep)
                buckets[k2] = keep
        items = [{"code": k2, "count": len(v), "min": round(min(v), 2),
                  "max": round(max(v), 2), "median": round(_st.median(v), 2)}
                 for k2, v in buckets.items()]
        items.sort(key=lambda x: -x["count"])
        by_project = [{"code": k2[0][:9], "project": k2[1][:40], "value": round(v, 2)}
                      for k2, v in proj_unit.items() if 0 < v <= 100000]
        by_project.sort(key=lambda x: (x["code"], x["project"]))
        return {"items": items[:limit], "by_project": by_project[:limit * 5],
                "dropped_outliers": dropped, "skipped_fixture": skipped_fixture,
                "skipped_flagged": skipped_flag,
                "trimmed_samples": trimmed,
                "source": "bill_quota_ref_all × quota.基价（历史套法反算综合单价）",
                "note": "已剔除夹具来源与 >10 万离群值；仅作分布参考，不作审定依据"}
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc))


@router.get("/ops-log")
def mod_ops_log(pid: str = "", limit: int = 100):
    """操作留痕：定额采用/手录记录。"""
    try:
        from app import audit_log
        return {"items": audit_log.read(pid, limit)}
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc))


@router.get("/{pid}/other")
def mod_other(pid: str):
    try:
        return service.other_items(pid)
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc))


@router.post("/{pid}/attach")
def mod_attach(pid: str, code: str, quota: str, qty: str = "", name: str = "",
               unit: str = "", price: str = ""):
    """采用定额：v1 工程写 project.json，工程库写 boq_subitem。"""
    try:
        from app import v1_bridge
        got = v1_bridge.attach(pid, code, quota, qty, name, unit, price)
        if got is not None:
            return got
        return service.attach(pid, code, quota, float(qty or 1))
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc))


@router.get("/suggest-2017")
def mod_suggest_2017(code: str = "", name: str = "", unit: str = "", k: int = 5):
    """2017/2023 定额检索（带基价/人工费/机械费，来自文本层直取）。"""
    try:
        from tools.engine.quota_suggest import suggest_2017
        rows = suggest_2017(code or "", name or "", k=k, unit_hint=unit)
        return {"items": [{"quota": r.quota, "name": r.name, "unit": r.unit,
                           "base": r.base, "labor": r.labor, "mech": r.mech,
                           "score": r.score, "src": r.src} for r in rows]}
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc))


@router.get("/search")
def mod_search(name: str, code: str = "", unit: str = "", k: int = 5, edition: str = ""):
    """不依赖工程的定额检索：按清单名称/编码直接查定额库（推荐·待确认）。"""
    try:
        from tools.engine.quota_suggest import suggest as _sug
        rows = _sug(code or "000000000", name or "", k=k, unit_hint=unit, edition=edition)
        return {"items": [{"quota": r.quota, "name": r.name, "unit": r.unit, "base": r.base,
                           "score": r.score, "src": getattr(r, "src", ""),
                           "priceable": bool(r.base and r.base > 0),
                           "reference": str(getattr(r, "src", "")).startswith("参照(异版)")}
                          for r in rows]}
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc))


@router.get("/{pid}/suggest")
def mod_suggest(pid: str, code: str = "", k: int = 5, edition: str = ""):
    try:
        return service.suggest(pid, code, k=k, edition=edition)
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc))

# ---------------------------------------------------------------- 造价引擎（多专业 / 单专业）

@router.post("/cost/compute")
def mod_cost_compute(payload: dict):
    """按 project.json 结构算造价：支持「单位工程[]」多专业或「专业」单专业。"""
    import importlib.util as _iu
    import os as _os
    here = _os.path.dirname(_os.path.dirname(_os.path.abspath(__file__)))
    path = _os.path.join(here, "tools", "engine", "cost_cli.py")
    spec = _iu.spec_from_file_location("cost_cli", path)
    mod = _iu.module_from_spec(spec)
    spec.loader.exec_module(mod)
    try:
        return mod.run(payload)
    except Exception as e:                                   # noqa: BLE001
        raise HTTPException(status_code=400, detail="造价计算失败：%s" % e) from e


@router.get("/cost/majors")
def mod_cost_majors():
    """可用的取费专业与其费率汇总（供前端下拉）。"""
    import importlib.util as _iu
    import os as _os
    here = _os.path.dirname(_os.path.dirname(_os.path.abspath(__file__)))
    spec = _iu.spec_from_file_location(
        "fee_engine", _os.path.join(here, "tools", "engine", "fee_engine.py"))
    fe = _iu.module_from_spec(spec)
    spec.loader.exec_module(fe)
    out = []
    for m in fe.MAJORS:
        r = fe.load_rates(m)
        out.append({"专业": m,
                    "规费": round(sum(x["费率"] for x in r.get("规费", [])), 2),
                    "管理费": round(sum(x["费率"] for x in r.get("企业管理费", [])), 2),
                    "利润": round(sum(x["费率"] for x in r.get("利润", [])), 2),
                    "总价措施": round(sum(x["费率"] for x in r.get("总价措施费", [])), 2)})
    return {"专业": out}
