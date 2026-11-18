"""CLI 2017 口径：有组价→出总造价（恒等式闭合）；全未组价→退出码 2，不出数。"""
import sqlite3
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CLI = ROOT / "tools" / "cli.py"


def _run(args):
    return subprocess.run([sys.executable, "-X", "utf8", str(CLI)] + args,
                          capture_output=True, text=True, encoding="utf-8", cwd=str(ROOT))


def _mk_project(tmp_path: Path, with_sub: bool) -> Path:
    d = tmp_path / "proj"
    r = _run(["init", "--dir", str(d), "--name", "2017测试", "--boq", "2013", "--tax", "一般"])
    assert r.returncode == 0, r.stderr
    con = sqlite3.connect(d / "project.db")
    con.execute("insert into boq_item(code,name,unit,qty) values(?,?,?,?)",
                ("041001001001", "拆除路面", "m2", 10))
    if with_sub:
        item_id = con.execute("select id from boq_item order by id desc limit 1").fetchone()[0]
        con.execute("insert into boq_subitem(item_id,quota_code) values(?,?)",
                    (item_id, "1-135"))
    con.commit()
    con.close()
    return d


def test_fee_2017_emits_total_with_identity(tmp_path):
    d = _mk_project(tmp_path, with_sub=True)
    r = _run(["fee", "--dir", str(d), "--regime", "2017"])
    assert r.returncode == 0, (r.stdout, r.stderr)
    assert "OK fee regime=2017" in r.stdout
    assert "恒等式 0.00" in r.stdout


def test_fee_2017_without_subitems_skips(tmp_path):
    d = _mk_project(tmp_path, with_sub=False)
    r = _run(["fee", "--dir", str(d), "--regime", "2017"])
    assert r.returncode == 2, (r.stdout, r.stderr)
    assert "SKIP" in r.stdout


def test_fee_2017_payload_has_items_and_rows(tmp_path):
    """报表要用的 items/rows 必须随 fee_result 落库（否则 report 会 KeyError）。"""
    import json
    d = _mk_project(tmp_path, with_sub=True)
    r = _run(["fee", "--dir", str(d), "--regime", "2017"])
    assert r.returncode == 0, (r.stdout, r.stderr)
    con = sqlite3.connect(d / "project.db")
    row = con.execute("select payload from fee_result order by id desc limit 1").fetchone()
    con.close()
    payload = json.loads(row[0])
    assert payload["items"], "payload.items 不能为空"
    assert len(payload["rows"]) == 6
    assert payload["items"][0]["unit_price"]


def test_suggest_quota_uses_reference_library():
    r = _run(["suggest-quota", "--code", "010101001001", "--name", "平整场地",
              "--feature", "土壤类别：三类土", "--limit", "3"])
    assert r.returncode == 0, (r.stdout, r.stderr)
    assert "A1-1" in r.stdout, r.stdout


def test_suggest_quota_uses_expanded_library():
    r = _run(["suggest-quota", "--code", "010101003001", "--name", "挖基础土方",
              "--feature", "三类土", "--limit", "3"])
    assert r.returncode == 0, (r.stdout, r.stderr)
    assert "同码历史套法" in r.stdout, r.stdout
