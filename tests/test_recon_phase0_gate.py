import sqlite3
from tests._recon_fixtures import make_xlsx

def test_two_runs_are_byte_identical(tmp_path):
    from tools.qa.recon.phase0_gate import run_once
    root = tmp_path / "corpus"; root.mkdir()
    make_xlsx(root, "a.xlsx", {
        "(3)工程预（结）算表": [["1","A1-1","x","m2","1","238.53","","238.53",""]],
        "(1)工程造价取费表": [["一","直接工程费","","","238.53"],["六","总造价","","","300.00"]],
    })
    qdb = tmp_path / "q.sqlite"
    con = sqlite3.connect(qdb)
    con.execute("create table quota(库 text, 编号 text, 单位 text, 基价 text, 单位系数 text)")
    con.execute("insert into quota values('tj2005','A1-1','m2','238.53','1')")
    con.commit(); con.close()
    a = run_once(str(root), str(tmp_path / "a"), str(qdb), str(qdb))
    b = run_once(str(root), str(tmp_path / "b"), str(qdb), str(qdb))
    assert (tmp_path / "a" / "corpus.tsv").read_bytes() == (tmp_path / "b" / "corpus.tsv").read_bytes()
    assert a == b


# ---------------------------------------------------------------- Fix round 1：main() 门禁测试


def _make_corpus(tmp_path):
    """新用例共用的合成语料 + 临时定额库（金额来源同 brief 原用例，非跨组拼对）。"""
    root = tmp_path / "corpus"
    root.mkdir()
    make_xlsx(root, "a.xlsx", {
        "(3)工程预（结）算表": [["1", "A1-1", "x", "m2", "1", "238.53", "", "238.53", ""]],
        "(1)工程造价取费表": [["一", "直接工程费", "", "", "238.53"], ["六", "总造价", "", "", "300.00"]],
    })
    qdb = tmp_path / "q.sqlite"
    con = sqlite3.connect(qdb)
    con.execute("create table quota(库 text, 编号 text, 单位 text, 基价 text, 单位系数 text)")
    con.execute("insert into quota values('tj2005','A1-1','m2','238.53','1')")
    con.commit()
    con.close()
    return root, qdb


def _gate_args(root, qdb, out):
    return ["--corpus", str(root), "--out", str(out),
            "--quota-db", str(qdb), "--derived-db", str(qdb)]


def test_main_pass_prints_marker_and_copies_artifacts(tmp_path, capsys):
    from tools.qa.recon.phase0_gate import main

    root, qdb = _make_corpus(tmp_path)
    out = tmp_path / "gate-out"
    rc = main(_gate_args(root, qdb, out))
    captured = capsys.readouterr()

    assert rc == 0
    assert "PHASE0_GATE=PASS" in captured.out
    assert (out / "corpus.tsv").exists()
    assert (out / "metrics.json").exists()
    assert (out / "excluded.tsv").exists()                # 三产物均已拷贝
    assert not [p for p in out.iterdir() if p.is_dir()]   # 两个临时 run 目录已清理


def test_main_fail_when_runs_diverge(tmp_path, monkeypatch, capsys):
    import tools.qa.recon.phase0_gate as gate

    root, qdb = _make_corpus(tmp_path)
    real = gate.run_once
    calls = {"n": 0}

    def flaky(*args, **kwargs):
        calls["n"] += 1
        result = real(*args, **kwargs)
        if calls["n"] == 2:                 # 只让第二跑不同 → 触发 FAIL 分支
            result = dict(result)
            result["rows"] += 1
        return result

    monkeypatch.setattr(gate, "run_once", flaky)
    out = tmp_path / "gate-out-fail"
    rc = gate.main(_gate_args(root, qdb, out))
    captured = capsys.readouterr()

    assert calls["n"] == 2
    assert rc == 1
    assert "PHASE0_GATE=FAIL" in captured.out
    assert not (out / "corpus.tsv").exists()             # FAIL 不落产物
    assert not [p for p in out.iterdir() if p.is_dir()]   # 临时目录仍被清理


def test_main_prints_fail_when_out_dir_cannot_be_created(tmp_path, capsys):
    """Important 2：建 out 目录失败也要打印 FAIL（旧实现在 try 外，直接抛异常无标记）。"""
    from tools.qa.recon.phase0_gate import main

    root, qdb = _make_corpus(tmp_path)
    blocker = tmp_path / "not-a-dir"
    blocker.write_text("x", encoding="utf-8")            # 路径已被文件占用 → makedirs 必失败

    rc = main(_gate_args(root, qdb, blocker))
    captured = capsys.readouterr()

    assert rc == 1
    assert "PHASE0_GATE=FAIL" in captured.out
    assert "gate error:" in captured.err


# ------------------------------------------- Final review fix：空语料闸门 + excluded.tsv


def test_run_once_raises_on_empty_corpus(tmp_path):
    import pytest
    from tools.qa.recon.phase0_gate import EmptyCorpusError, run_once

    _root, qdb = _make_corpus(tmp_path)               # 只为拿临时定额库
    empty = tmp_path / "empty-corpus"
    empty.mkdir()
    with pytest.raises(EmptyCorpusError, match="空语料"):
        run_once(str(empty), str(tmp_path / "empty-out"), str(qdb), str(qdb))


def test_main_fails_on_empty_corpus(tmp_path, capsys):
    from tools.qa.recon.phase0_gate import main

    _root, qdb = _make_corpus(tmp_path)
    empty = tmp_path / "empty-corpus-2"
    empty.mkdir()
    out = tmp_path / "empty-gate-out"

    rc = main(_gate_args(empty, qdb, out))
    captured = capsys.readouterr()

    assert rc == 1
    assert "PHASE0_GATE=FAIL" in captured.out
    assert "PHASE0_GATE=PASS" not in captured.out
    assert "空语料：未选中任何书" in captured.out
    assert not (out / "corpus.tsv").exists()
    assert not (out / "excluded.tsv").exists()


def test_main_fails_when_all_books_unusable(tmp_path, capsys):
    """有书但全被排除（priced=0）也不得放行。"""
    from tools.qa.recon.phase0_gate import main

    _root, qdb = _make_corpus(tmp_path)
    bad = tmp_path / "unusable-corpus"
    bad.mkdir()
    make_xlsx(bad, "bad.xlsx", {
        "(1)工程造价取费表": [["六", "总造价", "", "", "300.00"]],
    })
    out = tmp_path / "unusable-gate-out"

    rc = main(_gate_args(bad, qdb, out))
    captured = capsys.readouterr()

    assert rc == 1
    assert "PHASE0_GATE=FAIL" in captured.out
    assert "PHASE0_GATE=PASS" not in captured.out
    assert "空语料：未选中任何书" in captured.out
    assert not (out / "corpus.tsv").exists()


def test_excluded_tsv_records_superseded_copy(tmp_path):
    import csv
    import os
    from tools.qa.recon.phase0_gate import run_once
    from tools.qa.recon.write_manifest import read_tsv

    _root, qdb = _make_corpus(tmp_path)
    dup = tmp_path / "dup-corpus"
    dup.mkdir()
    sheets = {
        "(3)工程预（结）算表": [["1", "A1-1", "x", "m2", "1", "238.53", "", "238.53", ""]],
        "(1)工程造价取费表": [["一", "直接工程费", "", "", "238.53"], ["六", "总造价", "", "", "300.00"]],
    }
    winner_path = make_xlsx(dup, "dup.xlsx", sheets)
    loser_path = make_xlsx(dup, "dup_deadbeef.xlsx", {**sheets, "备注": [["副本"]]})
    os.utime(winner_path, (1_700_000_100, 1_700_000_100))   # newer mtime → 胜者
    os.utime(loser_path, (1_700_000_000, 1_700_000_000))

    out = tmp_path / "dup-out"
    info = run_once(str(dup), str(out), str(qdb), str(qdb))
    assert info["books_selected"] == 1
    assert info["excluded"] == 1

    with open(out / "excluded.tsv", encoding="utf-8", newline="") as fh:
        reader = csv.DictReader(fh, delimiter="\t")
        assert reader.fieldnames == ["book_id", "path", "exclude_reason", "superseded_by"]
        rows = list(reader)
    superseded = [r for r in rows if r["exclude_reason"] == "superseded"]
    assert len(superseded) == 1
    winner_id = read_tsv(str(out / "corpus.tsv"))[0]["book_id"]
    assert superseded[0]["superseded_by"] == winner_id
    assert superseded[0]["book_id"] != winner_id
    assert superseded[0]["path"] == loser_path
