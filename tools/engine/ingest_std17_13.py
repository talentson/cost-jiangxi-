# -*- coding: utf-8 -*-
"""把用户既有的 17 定额（索引）与 13 清单导出件入库，供编制/匹配使用。

来源：
  std17\\江西省2017定额（OCR索引）.xlsx   房建装饰定额 974 行 / 机械台班 461 行（索引级，无基价/消耗量）
  std13\\江西13清单（2013清单计价规范…）.xlsx  清单项目 2,409 行（含项目特征/计量单位/计算规则/工作内容/页码）
产物：out\\sjms_quota.sqlite 追加 tables: std13_bill, std17_quota, std17_mech
"""
import os
import sqlite3
import sys

sys.stdout.reconfigure(encoding="utf-8")
import openpyxl  # noqa: E402

SRC = r"C:\Users\admin\Documents\deepseek-harness\default-workspace\sjms-re\out"
DB = r"D:\dsh\计价软件\out\sjms_quota.sqlite"
P17 = os.path.join(SRC, "std17", "江西省2017定额（OCR索引）.xlsx")
P13 = os.path.join(SRC, "std13", "江西13清单（2013清单计价规范与计量规范）.xlsx")

con = sqlite3.connect(DB)
cur = con.cursor()


def table_from_sheet(ws, name):
    rows = list(ws.iter_rows(values_only=True))
    # 找表头：前 5 行里非空最多
    hdr_i, best = 0, 0
    for i, r in enumerate(rows[:5]):
        n = sum(1 for v in r if v not in (None, ""))
        if n > best:
            best, hdr_i = n, i
    header = [("" if v is None else str(v).strip()) for v in rows[hdr_i]]
    while header and not header[-1]:
        header.pop()
    body = [r[: len(header)] for r in rows[hdr_i + 1:] if any(v not in (None, "") for v in r)]
    cur.execute(f"DROP TABLE IF EXISTS {name}")
    cols = ", ".join('"%s"' % h.replace('"', '""') for h in header)
    cur.execute(f"CREATE TABLE {name} ({cols})")
    ph = ",".join(["?"] * len(header))
    cur.executemany(f"INSERT INTO {name} VALUES ({ph})", [tuple(r) for r in body])
    print(f"  {name}: {len(body)} 行, 列={header}")
    return len(body)


print("== 13 清单 ==")
wb = openpyxl.load_workbook(P13, read_only=True, data_only=True)
n13 = table_from_sheet(wb["清单项目"], "std13_bill")
wb.close()

print("== 17 定额索引 ==")
wb = openpyxl.load_workbook(P17, read_only=True, data_only=True)
nq = table_from_sheet(wb["房建装饰定额"], "std17_quota")
nm = table_from_sheet(wb["机械台班定额"], "std17_mech")
wb.close()

cur.executescript("""
CREATE INDEX IF NOT EXISTS idx13_code ON std13_bill("项目编码");
CREATE INDEX IF NOT EXISTS idx13_name ON std13_bill("项目名称");
""")
con.commit()

print("\n== 校验 ==")
for t in ("std13_bill", "std17_quota", "std17_mech"):
    print(" ", t, cur.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0])
print(" 13清单 唯一编码:", cur.execute('SELECT COUNT(DISTINCT "项目编码") FROM std13_bill').fetchone()[0])
con.close()
