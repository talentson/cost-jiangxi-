# -*- coding: utf-8 -*-
from __future__ import annotations

import sqlite3

from tools.engine import plan_price


def _make_db(path):
    con = sqlite3.connect(path)
    con.executescript(
        """
        CREATE TABLE quota(编号 TEXT, 编号2 TEXT, 基价 REAL);
        CREATE TABLE bill_quota_ref_all(
            清单编码 TEXT, 定额编号 TEXT, 定额名称 TEXT,
            含量 REAL, 折算含量 REAL, 来源文件 TEXT
        );
        INSERT INTO quota VALUES('A', NULL, 10), ('D', NULL, 20), ('C', NULL, 30);
        INSERT INTO bill_quota_ref_all VALUES
          ('0101-01','A','人工','1','1','S1'),
          ('0101-01','A','人工','1','1','S1'),
          ('010101','B','材料','2','20','S2'),
          ('010102','C','机械','3','3','S3'),
          ('0101 03','D','措施','0.5','0.5','S4'),
          ('010104','E','缺价','1','1','S5');
        """
    )
    con.commit()
    con.close()


def test_plans_for_codes_matches_single_code_calls(tmp_path, monkeypatch):
    db = tmp_path / "quota.sqlite"
    _make_db(db)
    calls = []
    connect_calls = []
    original = plan_price.load_base
    original_connect = plan_price.sqlite3.connect

    def counted(con):
        calls.append(1)
        return original(con)

    def traced_connect(database, *args, **kwargs):
        con = original_connect(database, *args, **kwargs)
        if not connect_calls:
            statements = []
            con.set_trace_callback(statements.append)
            connect_calls.append((database, kwargs, statements))
        return con

    monkeypatch.setattr(plan_price, "load_base", counted)
    monkeypatch.setattr(plan_price.sqlite3, "connect", traced_connect)
    codes = ["010101", "010102", "010103", "010104", "010105", "010101"]
    result = plan_price.plans_for_codes(codes, db=str(db), limit_sources=1)

    assert len(calls) == 1
    assert len(connect_calls) == 1
    database, kwargs, statements = connect_calls[0]
    assert "mode=ro" in database
    assert kwargs.get("uri") is True
    assert sum("FROM bill_quota_ref_all" in sql for sql in statements) == 1
    assert list(result) == list(dict.fromkeys(codes))
    for code in dict.fromkeys(codes):
        assert result[code] == plan_price.plans_for(code, db=str(db), limit_sources=1)
    assert plan_price.plans_for_codes([], db=str(db)) == {}
