# -*- coding: utf-8 -*-
"""工作台功能模块 API（供编制台外壳挂载）。

把「定额库推荐 / 人材机 / 造价指标 / 数据质量 / 分部分项树」等模块暴露为
独立路由，前缀 /mod，既可挂在 app.main 也可挂在 tools.web.app。
"""
from __future__ import annotations

from fastapi import APIRouter, HTTPException

from app import service

router = APIRouter(prefix="/mod", tags=["modules"])


@router.get("/projects")
def mod_projects():
    """本模块可选的工程（app.service 的工程库，与编制台 v1 库分开）。"""
    try:
        return {"items": service.list_projects()}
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
        return service.project_tree(pid)
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc))


@router.get("/{pid}/indicators")
def mod_indicators(pid: str, area: float = 0.0):
    try:
        return service.indicators(pid, area)
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc))


@router.get("/{pid}/resources")
def mod_resources(pid: str):
    try:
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
        return {"items": items, "note": "措施费按费用定额费率计取"}
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc))


@router.get("/{pid}/other")
def mod_other(pid: str):
    try:
        return service.other_items(pid)
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc))


@router.get("/{pid}/suggest")
def mod_suggest(pid: str, code: str = "", k: int = 5, edition: str = ""):
    try:
        return service.suggest(pid, code, k=k, edition=edition)
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc))
