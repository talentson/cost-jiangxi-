# -*- coding: utf-8 -*-
"""存量扫描：全库 fee_result.payload 里 sources 的值域违规有多少。

派工背景（Chief 2026-11-16）：`sources` 只许装语义（有源/无源），不许装数值。
现场 bug 是 `"单价措施人工额": "0"` —— 它让 B1 恒为 0 且缺源检测永不触发。
新代码已修，但**已经写进库的 payload 还在**；这里量化污染面。

用法：
    python tools\\qa\\scan_sources_vocab.py            # 全库
    python tools\\qa\\scan_sources_vocab.py --json out\\qa\\sources值域_存量.json
退出码：0 = 无违规；1 = 有违规；2 = 用法错误。
"""
import argparse
import json
import os
import sqlite3
import sys
from pathlib import Path

WS = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(WS, "tools", "qa"))
from total_gate import check_sources  # noqa: E402

SCAN_ROOTS = ("out", "_tmp")
SKIP_DIRS = ("__pycache__", ".git", "node_modules", "pylibs")


def _rel(p):
    try:
        return os.path.relpath(p, WS).replace("\\", "/")
    except ValueError:
        return os.path.abspath(p).replace("\\", "/")


def _iter_dbs(roots):
    for root in roots:
        base = os.path.join(WS, root)
        if not os.path.isdir(base):
            continue
        for d, dirs, files in os.walk(base):
            dirs[:] = [x for x in dirs if x not in SKIP_DIRS]
            for f in files:
                if f.lower().endswith((".db", ".sqlite", ".sqlite3")):
                    yield os.path.join(d, f)


def scan(roots=None):
    roots = roots or SCAN_ROOTS
    bad, seen, dbs_with_fee = [], 0, 0
    for db in _iter_dbs(roots):
        try:
            con = sqlite3.connect(Path(os.path.abspath(db)).as_uri() + "?mode=ro", uri=True)
        except sqlite3.DatabaseError:
            continue
        try:
            tabs = {r[0] for r in con.execute("select name from sqlite_master where type='table'")}
            if "fee_result" not in tabs:
                continue
            dbs_with_fee += 1
            for rid, payload, total in con.execute("select rowid, payload, total from fee_result"):
                seen += 1
                try:
                    p = json.loads(payload)
                except (TypeError, ValueError):
                    continue
                for f in check_sources(p):
                    bad.append({"db": _rel(db), "rowid": rid, "total": total,
                                "code": f["code"], "msg": f["msg"]})
        except sqlite3.DatabaseError:
            pass
        finally:
            con.close()
    return bad, seen, dbs_with_fee


def main(argv=None):
    ap = argparse.ArgumentParser(description="sources 值域存量扫描")
    ap.add_argument("--json", default=None)
    a = ap.parse_args(argv)
    bad, seen, n_db = scan()
    print("== sources 值域存量扫描 ==")
    print("  含 fee_result 的库：%d ｜ payload 行：%d ｜ 违规：%d" % (n_db, seen, len(bad)))
    for b in bad[:15]:
        print("   !! %s rowid=%s total=%s  %s" % (b["db"], b["rowid"], b["total"], b["msg"]))
    if len(bad) > 15:
        print("   …… 另有 %d 条" % (len(bad) - 15))
    if a.json:
        outp = a.json if os.path.isabs(a.json) else os.path.join(WS, a.json)
        os.makedirs(os.path.dirname(outp), exist_ok=True)
        with open(outp, "w", encoding="utf-8") as fh:
            json.dump({"违规": bad, "payload行": seen, "含fee_result库": n_db},
                      fh, ensure_ascii=False, indent=1)
        print("  落盘：%s" % outp)
    print("SOURCES_VOCAB_RESULT=%s 违规=%d" % ("FAIL" if bad else "PASS", len(bad)))
    return 1 if bad else 0


if __name__ == "__main__":
    raise SystemExit(main())
