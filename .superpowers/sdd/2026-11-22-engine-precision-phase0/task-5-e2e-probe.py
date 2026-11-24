# -*- coding: utf-8 -*-
"""Task 5 端到端探针：scan_dir → select → write_tsv → read_tsv（只读，不写库）。"""
import os
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..")))

from tests._recon_fixtures import make_xlsx
from tools.qa.recon.scan_corpus import scan_dir
from tools.qa.recon.select_corpus import select
from tools.qa.recon.write_manifest import COLUMNS, read_tsv, write_tsv

tmp = Path(tempfile.mkdtemp(dir=os.environ["TEMP"]))
root = tmp / "corpus"
root.mkdir()
make_xlsx(root, "a.xlsx", {
    "(3)工程预（结）算表": [
        ["1", "A1-1", "x", "m2", "1", "238.53", "", "238.53", ""],
        ["2", "A1-2", "y", "m2", "2", "100.00", "", "200.00", ""],
    ],
    "(1)工程造价取费表": [
        ["一", "直接工程费", "", "", "438.53"],
        ["六", "总造价", "", "", "500.00"],
    ],
})
make_xlsx(root, "b_装饰工程.xlsx", {
    "(3)工程预（结）算表": [
        ["1", "B1-1", "x", "m2", "1", "12.50", "", "12.50", ""],
    ],
    "(1)工程造价取费表": [
        ["一", "直接工程费", "", "", "12.50"],
        ["六", "总造价", "", "", "20.00"],
    ],
})

books = scan_dir(str(root))
sel = select(books, limit=5)
out = tmp / "corpus.tsv"
n = write_tsv(sel, str(out))
raw = out.read_bytes()
print("scanned=%d selected=%d rows_written=%d" % (len(books), len(sel), n))
print("BOM=%s CRLF=%s tabs_per_line=%s" % (
    raw.startswith(b"\xef\xbb\xbf"), b"\r\n" in raw,
    [ln.count(b"\t") for ln in raw.split(b"\n") if ln]))
print("--- corpus.tsv ---")
print(raw.decode("utf-8"))
back = read_tsv(str(out))
print("keys == COLUMNS: %s" % (list(back[0].keys()) == list(COLUMNS)))
for row, src in zip(back, sel):
    print("%s | rows_col=%s scan_rows_len=%d | profession_block=%r | usable=%r | t04_total=%r | priced=%r" % (
        row["book_id"], row["rows"], len(src["rows"]), row["profession_block"],
        row["usable"], row["t04_total"], row["priced"]))
print("两跑一致:", write_tsv(sel, str(tmp / "corpus2.tsv")) == n
      and (tmp / "corpus2.tsv").read_bytes() == raw)
