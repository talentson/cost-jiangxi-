# -*- coding: utf-8 -*-
"""对 conv_norm_link.csv 做恒等映射检验：若 sid == norm_rec_id 占绝大多数，即为自增序撞号。"""
import csv
import json
import os

ROOT = r"D:\dsh\计价软件"
fp = os.path.join(ROOT, "out", "换算与组价", "conv_norm_link.csv")
rows = 0
linked = 0
identity = 0
non_identity = []
by_book = {}
with open(fp, encoding="utf-8-sig", newline="") as f:
    for r in csv.DictReader(f):
        rows += 1
        bk = r["书册"]
        st = by_book.setdefault(bk, {"rows": 0, "linked": 0, "identity": 0})
        st["rows"] += 1
        is_linked = (r.get("已关联") or "").strip().upper().startswith("Y")
        if not is_linked:
            continue
        linked += 1
        st["linked"] += 1
        if str(r.get("sid")) == str(r.get("norm_rec_id")):
            identity += 1
            st["identity"] += 1
        elif len(non_identity) < 10:
            non_identity.append({k: r[k] for k in ("书册", "sid", "norm_rec_id", "norm_code", "norm_name")})
rep = {
    "rows": rows, "linked": linked, "identity_linked": identity,
    "pct_identity_of_linked": round(100.0 * identity / linked, 2) if linked else 0,
    "non_identity_sample": non_identity,
    "by_book": by_book,
}
out = os.path.join(ROOT, "out", "engine", "conv_link_csv_identity.json")
with open(out, "w", encoding="utf-8") as f:
    json.dump(rep, f, ensure_ascii=False, indent=1)
print("WROTE", out)
print("rows=%d linked=%d identity=%d pct=%.2f%%" % (
    rows, linked, identity, rep["pct_identity_of_linked"]))
for bk, st in list(by_book.items()):
    if st["linked"]:
        print("%-52s rows=%-5d linked=%-5d identity=%-5d pct=%.1f%%" % (
            bk[:52], st["rows"], st["linked"], st["identity"],
            100.0 * st["identity"] / st["linked"]))
print("non_identity_sample:", json.dumps(non_identity, ensure_ascii=False))
