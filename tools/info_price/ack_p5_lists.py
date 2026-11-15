# -*- coding: utf-8 -*-
"""回执核对：两份 P5 待定位清单表头/行数 + info_meta 六条现值 + 事实表两处已改。"""
import csv, sqlite3, sys
sys.stdout.reconfigure(encoding="utf-8")
GATE = r"D:\dsh\计价软件\out\信息价\_gate"
for f in ("P5_2021-04_待定位.csv", "P5_2021-06_待定位.csv"):
    rows = list(csv.DictReader(open(GATE + "\\" + f, encoding="utf-8-sig")))
    print("%s：%d 行｜列=%s" % (f, len(rows), ",".join(rows[0].keys())))
    have = sum(1 for r in rows if r["是否已有OCR blocks"] == "有")
    print("   有 blocks %d 行 / 无 %d 行；涉及页 %d" % (have, len(rows) - have, len({r["页"] for r in rows})))

c = sqlite3.connect(r"D:\dsh\计价软件\out\信息价\info_price.sqlite")
print("\ninfo_meta：")
for k in ("2021_06_two_levels", "ocr_repair_2021_06", "hard_gate_all", "hard_gate_2021",
          "hard_gate_2023_26", "hard_gate_two_numbers"):
    v = c.execute("select value from info_meta where key=?", (k,)).fetchone()
    print("  %-22s %s" % (k, v[0][:90] if v else "（缺）"))
c.close()
