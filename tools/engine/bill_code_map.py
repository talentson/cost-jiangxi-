# -*- coding: utf-8 -*-
"""清单编码 → 专业 → 推荐定额册（前缀）。

GB 50854/50855/50856/50857 等专业划分：
  01 房屋建筑与装饰  02 仿古建筑  03 通用安装  04 市政  05 园林绿化
  06 矿山  07 构筑物  08 城市轨道交通  09 爆破
"""
from __future__ import annotations

import os
import re
import sqlite3

ROOT = os.environ.get(
    "PRICING_ROOT",
    os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "out"))
DB = os.path.join(ROOT, "sjms_quota.sqlite")

BOOK_BY_MAJOR = {
    "01": [("房屋建筑与装饰", "FJ")],
    "02": [("仿古建筑", "FG")],
    "03": [("通用安装", "AZ")],
    "04": [("市政", "SZ")],
    "05": [("园林绿化", "YL")],
    "08": [("城市轨道交通", "GD")],
}

NAMES = {"01": "房屋建筑与装饰", "02": "仿古建筑", "03": "通用安装工程", "04": "市政工程",
         "05": "园林绿化", "06": "矿山工程", "07": "构筑物", "08": "城市轨道交通", "09": "爆破"}


def parse(bill_code: str) -> dict:
    """解析清单编码：返回专业、推荐册前缀候选、说明。"""
    c = re.sub(r"\D", "", str(bill_code or ""))
    if len(c) < 2:
        return {"专业": "", "前缀候选": [], "说明": "编码过短"}
    major = c[:2]
    cands = BOOK_BY_MAJOR.get(major)
    if not cands:
        return {"专业": NAMES.get(major, "未知"),
                "前缀候选": [],
                "说明": "该专业本地无对应定额册（%s）" % NAMES.get(major, major)}
    out = []
    for kw, pre in cands:
        # 年份按已有册给候选
        out.append({"册关键词": kw, "前缀": pre + "17"})
        out.append({"册关键词": kw, "前缀": pre + "04"})
    return {"专业": NAMES.get(major, major), "前缀候选": out,
            "说明": "按清单编码前两位判定专业，再用前缀在对应册里找定额"}


def available_prefixes(db: str = DB) -> set:
    """索引里实际存在的前缀集合。"""
    if not os.path.isfile(db):
        return set()
    con = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
    try:
        rows = con.execute(
            "SELECT DISTINCT substr(前缀编号,1,instr(前缀编号,'-')-1) FROM quota_index_merged "
            "WHERE 前缀编号 IS NOT NULL").fetchall()
        return {r[0] for r in rows if r[0]}
    except sqlite3.OperationalError:
        return set()
    finally:
        con.close()


def recommend_prefix(bill_code: str, db: str = DB) -> str:
    """给出建议前缀：优先该专业最新年份，且必须真实存在于索引。"""
    info = parse(bill_code)
    have = available_prefixes(db)
    maj = (info.get("专业") or "")[:2]
    cands = [c["前缀"] for c in info.get("前缀候选", [])]
    # 只保留真实存在的
    real = [c for c in cands if c in have]
    if real:
        return sorted(real)[-1]        # 年份大的优先（FJ17 > FJ04）
    # 退化：按专业缩写模糊找存在的
    for pre in cands:
        prefix = pre[:2]
        hit = sorted(p for p in have if p.startswith(prefix))
        if hit:
            return hit[-1]
    return ""


def main() -> int:
    for code in ("011503001001", "040203001001", "031001001001", "050101001001", "010606008001"):
        i = parse(code)
        print("   %-14s %-12s 建议前缀 %s" % (code, i["专业"], recommend_prefix(code)))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
