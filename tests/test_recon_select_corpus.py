# -*- coding: utf-8 -*-
"""Phase 0 语料筛选（tools/qa/recon/select_corpus.py）——版本键 + 排除 + superseded。

Round A：task-4-brief.md Step 1 的两条测试**逐字照抄**（原样保留，不改一字符）：
  ① `version_key` 的排序口径：编制日期 → mtime → 字节数，取最大；
  ② `select` 排除 `priced==0` / 无 `t04_total` 的书，同组多副本只取版本最大的一本，
     其余进 `superseded`。

Round B：简报正文写了、但 Step 1 片段没锁的规则（先红后绿，见报告 §4）：
  工程名去扩展名与 `_xxxxxxxx` 副本后缀；专业轮转（建筑/装饰/安装/市政）+「其他」补足；
  可用书不足 `limit` 返回实际数量；每本被排除的书都有非空 `exclude_reason`；
  `sha256` / `book_id` 可复现；版本并列整组排除（spec §4.2 ④）；两跑一致且不改入参。
"""
from __future__ import annotations


def test_version_key_prefers_latest_date_then_mtime_then_size():
    from tools.qa.recon.select_corpus import version_key
    assert version_key(1, 10, "2020-05") > version_key(9, 99, "2020-04")
    assert version_key(9, 10, "2020-05") > version_key(1, 99, "2020-05")
    assert version_key(1, 99, "2020-05") > version_key(1, 10, "2020-05")


def test_select_excludes_unpriced_and_keeps_superseded():
    from tools.qa.recon.select_corpus import select
    books = [
        {"path": "a.xlsx", "name": "A", "family": "取费表族", "priced": 5, "t04_total": "100", "mtime": 1, "size": 10, "compile_date": "2020-05", "errors": []},
        {"path": "a2.xlsx", "name": "A", "family": "取费表族", "priced": 5, "t04_total": "200", "mtime": 9, "size": 20, "compile_date": "2020-05", "errors": []},
        {"path": "empty.xlsx", "name": "E", "family": "清单族", "priced": 0, "t04_total": None, "mtime": 1, "size": 1, "compile_date": None, "errors": []},
    ]
    got = select(books, limit=10)
    assert [x["path"] for x in got] == ["a2.xlsx"]
    assert got[0]["superseded"] == ["a.xlsx"]


# ---------------------------------------------------------------------------
# Round B：简报正文里写了、但 Step 1 片段没锁的规则（补覆盖）
# ---------------------------------------------------------------------------


def _book(path, name=None, **kw):
    """造一本「可用」的书（priced>0、有 t04_total、无错误）。"""
    b = {"path": path, "name": name or path, "family": "取费表族", "priced": 5,
         "t04_total": "100", "mtime": 1, "size": 10, "compile_date": "2020-05",
         "errors": []}
    b.update(kw)
    return b


def test_project_name_strips_extension_and_copy_suffix():
    from tools.qa.recon.select_corpus import project_name
    assert project_name({"path": "d/主体(建筑工程)_635ee79b.xlsx"}) == "主体(建筑工程)"
    assert project_name({"path": "d/x.xls"}) == "x"
    assert project_name({"name": "兴丰丽园17#地下室(建筑工程)主体部分",
                         "path": "d/兴丰丽园17#地下室(建筑工程)主体部分.xlsx"}) \
        == "兴丰丽园17#地下室(建筑工程)主体部分"


def test_copies_with_hash_suffix_group_into_one_project():
    from tools.qa.recon.select_corpus import select
    books = [
        _book("d/主体(建筑工程)_635ee79b.xlsx", name="主体(建筑工程)_635ee79b", mtime=5, size=50),
        _book("d/主体(建筑工程)_9f8e7d6c.xlsx", name="主体(建筑工程)_9f8e7d6c", mtime=7, size=70),
    ]
    got = select(books, limit=20)
    assert [x["path"] for x in got] == ["d/主体(建筑工程)_9f8e7d6c.xlsx"]
    assert got[0]["superseded"] == ["d/主体(建筑工程)_635ee79b.xlsx"]


def test_select_round_robins_by_profession_and_fills_other_last():
    from tools.qa.recon.select_corpus import select
    books = [
        _book("建筑A.xlsx", name="建筑A"),
        _book("建筑B.xlsx", name="建筑B"),
        _book("装饰A.xlsx", name="装饰A"),
        _book("安装A.xlsx", name="安装A"),
        _book("市政A.xlsx", name="市政A"),
        _book("某工程A.xlsx", name="某工程A"),
    ]
    got = select(books, limit=20)
    assert [x["name"] for x in got] == ["建筑A", "装饰A", "安装A", "市政A", "建筑B", "某工程A"]
    assert [x["profession"] for x in got] == ["建筑", "装饰", "安装", "市政", "建筑", "其他"]


def test_select_returns_what_exists_when_fewer_than_limit():
    from tools.qa.recon.select_corpus import select
    books = [_book("a.xlsx"), _book("b.xlsx"), _book("bad.xlsx", priced=0, t04_total=None)]
    got = select(books, limit=20)
    assert [x["path"] for x in got] == ["a.xlsx", "b.xlsx"]


def test_every_excluded_book_has_exclude_reason():
    from tools.qa.recon.select_corpus import evaluate
    books = [
        _book("ok.xlsx", name="工程X"),
        _book("npriced.xlsx", priced=0),
        _book("err.xlsx", errors=["boom"]),
        _book("nototal.xlsx", t04_total=None),
        _book("old.xlsx", name="工程X", mtime=0, size=1),
    ]
    items = evaluate(books)
    assert len(items) == len(books)
    by_path = {x["path"]: x for x in items}
    assert by_path["ok.xlsx"]["usable"] is True
    assert by_path["ok.xlsx"]["exclude_reason"] == ""
    for p, frag in (("npriced.xlsx", "priced=0"),
                    ("err.xlsx", "errors"),
                    ("nototal.xlsx", "t04_total=None"),
                    ("old.xlsx", "superseded")):
        assert by_path[p]["usable"] is False, p
        assert by_path[p]["exclude_reason"], p
        assert frag in by_path[p]["exclude_reason"], (p, by_path[p]["exclude_reason"])


def test_sha256_and_book_id_are_reproducible(tmp_path):
    import hashlib
    from tools.qa.recon.select_corpus import select
    p = tmp_path / "建筑A.xlsx"
    p.write_bytes(b"hello-phase0")
    want = hashlib.sha256(b"hello-phase0").hexdigest()
    books = [_book(str(p), name="建筑A")]
    got = select(books, limit=20)
    assert got[0]["sha256"] == want
    assert got[0]["book_id"] == f"建筑A_{want[:8]}"
    again = select(books, limit=20)
    assert [x["book_id"] for x in again] == [x["book_id"] for x in got]


def test_version_tie_excludes_whole_group():
    from tools.qa.recon.select_corpus import evaluate, select
    books = [
        _book("d/x1.xlsx", name="x", mtime=5, size=50),
        _book("d/x2.xlsx", name="x", mtime=5, size=50),
    ]
    got = select(books, limit=20)
    assert got == []
    items = evaluate(books)
    assert all(x["usable"] is False for x in items)
    assert all("version_ambiguous" in x["exclude_reason"] for x in items)


def test_select_is_deterministic_and_does_not_mutate_input():
    from tools.qa.recon.select_corpus import select
    books = [
        _book("建筑A.xlsx", name="建筑A"),
        _book("装饰A.xlsx", name="装饰A"),
        _book("安装A.xlsx", name="安装A"),
    ]
    snapshot = [dict(b) for b in books]
    first = select(books, limit=20)
    second = select(list(reversed(books)), limit=20)
    assert [x["path"] for x in first] == [x["path"] for x in second]
    assert first == second
    assert books == snapshot
