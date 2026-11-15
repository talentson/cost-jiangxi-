# -*- coding: utf-8 -*-
"""⚠ 已停用：逐期 18 列 CSV 的**唯一生成器**是 `gen_period_csv_18col.py`（Chief 维护）。

本文件原先自己写 `_gate/逐期隔离与推断.csv`，与权威版反复冲突（hard_error_rows 含/不含 H5 三次口径漂移）。
现改为只做校验、不写库不写 CSV：读权威 CSV，断言
    六项之和 + (note_misread_rows − 重叠) == unusable
其中「重叠」= 同时含 H3 与 H5 的行（全库 1 行）。
"""
import csv, os, sqlite3, sys
sys.stdout.reconfigure(encoding="utf-8")
DB = r"D:\dsh\计价软件\out\信息价\info_price.sqlite"
CSV = r"D:\dsh\计价软件\out\信息价\_gate\逐期隔离与推断.csv"

con = sqlite3.connect(DB)
ov_all = con.execute("""select count(*) from info_price where hard_error like '%H3_%'
                        and hard_error like '%H5_%'""").fetchone()[0]
ov_by = dict(con.execute("""select period, count(*) from info_price where hard_error like '%H3_%'
                            and hard_error like '%H5_%' group by period""").fetchall())
con.close()
rows = list(csv.DictReader(open(CSV, encoding="utf-8-sig")))
print("权威 CSV：%d 期；H3∩H5 重叠 %d 行（分布：%s）" % (len(rows), ov_all, ov_by))
bad = 0
for r in rows:
    six = sum(int(r[k]) for k in ("hard_error_rows", "unit_missing_rows", "unit_wrong_rows",
                                  "seq_shift_rows", "city_unknown_rows", "no_reason_rows"))
    note = int(r["note_misread_rows"]); unus = int(r["unusable"])
    pure = note - ov_by.get(r["period"], 0)          # 只在本期有组合标记行时才减重叠
    ok = (six + max(0, pure) == unus)
    if not ok:
        bad += 1
        print("  不一致 %s：六项 %d + 纯注记 %d = %d ≠ unusable %d" % (r["period"], six, max(0, pure), six + max(0, pure), unus))
print("逐期恒等式校验：%s（%d/%d 期通过）" % ("PASS" if bad == 0 else "FAIL", len(rows) - bad, len(rows)))
T = lambda k: sum(int(r[k]) for r in rows)
print("合计：六项 %d + note %d − 重叠 %d = %d；unusable %d"
      % (T("hard_error_rows") + T("unit_missing_rows") + T("unit_wrong_rows") + T("seq_shift_rows")
         + T("city_unknown_rows") + T("no_reason_rows"), T("note_misread_rows"), ov_all,
         T("hard_error_rows") + T("unit_missing_rows") + T("unit_wrong_rows") + T("seq_shift_rows")
         + T("city_unknown_rows") + T("no_reason_rows") + T("note_misread_rows") - ov_all, T("unusable")))
