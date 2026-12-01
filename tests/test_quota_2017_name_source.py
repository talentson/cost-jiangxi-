# -*- coding: utf-8 -*-
"""T-20261201-001：quota_2017_full 名称来源必须可回表（书↔库+同号+同名）。

失败先于实现：本文件先落测试，`tools/engine/quota_2017_source.py` 随后补。
"""
from __future__ import annotations

import os
import sqlite3

import pytest

LEDGER = "PDF文本层直取 + OCR名称(同页同编号)"
GLODON = "PDF文本层直取三费 + 名称:广联达2017明文索引(同书同号同名)"


def _mem_db():
    con = sqlite3.connect(":memory:")
    con.execute("CREATE TABLE quota_2017_glodon(库 TEXT, 编号 TEXT, 名称 TEXT, 来源 TEXT)")
    con.execute("""CREATE TABLE quota_2017_full(
        书 TEXT, 册 TEXT, 页 INT, 编号 TEXT, 名称 TEXT, 单位 TEXT,
        基价 REAL, 人工费 REAL, 材料费 REAL, 机械费 REAL, 来源 TEXT)""")
    glodon = [
        ("江西省房屋建筑与装饰工程消耗量定额及统一基价表(2017)", "1-1", "天沟板", "广联达2017索引"),
        ("江西省房屋建筑与装饰工程消耗量定额及统一基价表(2017)", "1-2", "现浇混凝土矩形梁", "广联达2017索引"),
        ("江西省房屋建筑与装饰工程消耗量定额及统一基价表(2017)", "1-3", "现浇混凝土直形墙A", "广联达2017索引"),
        ("江西省市政工程消耗量定额及统一基价表(2017)", "2-1", "水泥混凝土路面", "广联达2017索引"),
        ("江西省市政工程消耗量定额及统一基价表(2017)", "1-4", "某名称共六字", "广联达2017索引"),
        ("江西省通用安装工程消耗量定额及统一基价表(2017)", "3-1", "室内给水管道", "广联达2017索引"),
        ("江西省园林绿化工程消耗量定额及统一基价表(2023)", "4-1", "某名称共六字", "广联达2017索引"),
    ]
    con.executemany("INSERT INTO quota_2017_glodon VALUES (?,?,?,?)", glodon)
    full = [
        # 3 字同名：导入 UPDATE 的 length>3 不写它 → 不算广联达覆盖
        ("房建", "一", 1, "1-1", "天沟板", "m3", 1.0, 0.5, 0.3, 0.2, LEDGER),
        # 同号同名（≥4 字）→ 覆盖
        ("房建", "一", 2, "1-2", "现浇混凝土矩形梁", "m3", 1.0, 0.5, 0.3, 0.2, LEDGER),
        # 同号异名 → 不算
        ("房建", "一", 3, "1-3", "现浇混凝土直形墙", "m3", 1.0, 0.5, 0.3, 0.2, LEDGER + "+std17名称"),
        # 房建书无映射，别库同名不算
        ("房建", "一", 4, "1-4", "某名称共六字", "m3", 1.0, 0.5, 0.3, 0.2, LEDGER),
        # 市政同号同名 → 覆盖
        ("市政", "二", 5, "2-1", "水泥混凝土路面", "m2", 1.0, 0.5, 0.3, 0.2, LEDGER + "+OCR页"),
        # 安装同号同名 → 覆盖
        ("安装", "三", 6, "3-1", "室内给水管道", "m", 1.0, 0.5, 0.3, 0.2, LEDGER),
        # 园林无映射 → 不算
        ("园林", "四", 7, "4-1", "某名称共六字", "m2", 1.0, 0.5, 0.3, 0.2, LEDGER),
    ]
    con.executemany(
        "INSERT INTO quota_2017_full(书,册,页,编号,名称,单位,基价,人工费,材料费,机械费,来源)"
        " VALUES (?,?,?,?,?,?,?,?,?,?,?)", full)
    con.commit()
    return con


def test_classify_uses_book_lib_same_code_same_name():
    from tools.engine.quota_2017_source import classify

    con = _mem_db()
    matched, unmatched = classify(con)
    got = {con.execute("SELECT 编号 FROM quota_2017_full WHERE rowid=?", (r,)).fetchone()[0]
           for r in matched}
    assert got == {"1-2", "2-1", "3-1"}, got
    assert len(unmatched) == 4


def test_recompute_sets_source_and_is_idempotent():
    from tools.engine.quota_2017_source import GLODON_SOURCE, recompute

    con = _mem_db()
    first = recompute(con)
    assert first["matched"] == 3 and first["changed"] == 3
    assert con.execute("SELECT COUNT(*) FROM quota_2017_full WHERE 来源=?", (GLODON_SOURCE,)).fetchone()[0] == 3
    # 未匹配的行保持原来源（含 OCR名称，属实）
    assert con.execute("SELECT COUNT(*) FROM quota_2017_full WHERE 来源 LIKE '%OCR名称%'").fetchone()[0] == 4
    second = recompute(con)
    assert second["changed"] == 0, second


def test_counts_and_note_share_numbers():
    from tools.engine.quota_2017_source import counts, note

    con = _mem_db()
    c = counts(con)
    assert c == {"from_glodon": 3, "other": 4}, c
    text = note(7, 7, c["from_glodon"])
    for token in ("7", "3", "4", "广联达"):
        assert token in text, text
    assert "名称取自同页 OCR" not in text


REAL_DB = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                       "out", "sjms_quota.sqlite")


@pytest.mark.skipif(not os.path.isfile(REAL_DB), reason="缺库")
def test_real_db_source_column_is_traceable():
    """现库：声明「广联达索引」的行必须能按书↔库+同号+同名回表；OCR 只留给无同号行。"""
    import tools.engine.quota_2017_source as q
    con = sqlite3.connect(f"file:{REAL_DB}?mode=ro", uri=True)
    matched, unmatched = q.classify(con)
    c = q.counts(con)
    assert c["from_glodon"] == len(matched)
    assert c["from_glodon"] + c["other"] == con.execute("SELECT COUNT(*) FROM quota_2017_full").fetchone()[0]

    bad = con.execute("""
        SELECT COUNT(*) FROM quota_2017_full f
         WHERE f.来源 = ?
           AND NOT EXISTS (
                 SELECT 1 FROM quota_2017_glodon g
                  WHERE g.编号 = f.编号 AND trim(g.名称) = trim(f.名称)
                    AND length(trim(g.名称)) > 3
                    AND ((f.书 LIKE '房建%' AND g.库 LIKE '%房屋建筑%(2017)%')
                      OR (f.书 LIKE '市政%' AND g.库 LIKE '%市政工程消耗量%(2017)%')
                      OR (f.书 LIKE '安装%' AND g.库 LIKE '%通用安装%(2017)%')))
    """, (q.GLODON_SOURCE,)).fetchone()[0]
    assert bad == 0, f"{bad} 行声称广联达来源但回不了表"

    still_ocr = con.execute(
        "SELECT COUNT(*) FROM quota_2017_full WHERE 来源 LIKE '%OCR名称%'").fetchone()[0]
    assert still_ocr == len(unmatched), (still_ocr, len(unmatched))


@pytest.mark.skipif(not os.path.isfile(REAL_DB), reason="缺库")
def test_health_note_matches_data():
    from app import service

    h = service.health()["quota2017"]
    n = h["full_name_from_glodon"]
    assert n > 0
    assert str(n) in h["note"], h["note"]
    assert "名称取自同页 OCR" not in h["note"]
    assert "广联达" in h["note"]
