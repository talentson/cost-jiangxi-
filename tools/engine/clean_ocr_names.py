# -*- coding: utf-8 -*-
"""清洗 OCR 定额名称：剥离「材料/机械」前缀，保留子目主体。

例：`干混砌筑砂浆M10 干混砂浆罐式搅拌机 清水砖方柱 普通砖` → `清水砖方柱 普通砖`
"""
from __future__ import annotations

import re
import sqlite3
import sys

sys.stdout.reconfigure(encoding="utf-8")
DB = r"D:/dsh/计价软件/out/sjms_quota.sqlite"

MAT = re.compile(r"砂浆|混凝土|水泥|钢筋|钢管|型钢|焊条|焊丝|铁丝|螺栓|沥青|碎石|砂$|块石|"
                 r"砖$|瓦$|玻璃|涂料|油漆|胶|板$|管$|电缆|导线|保温|防水卷材")
MACH = re.compile(r"机$|机[（(]|起重机|搅拌机|泵|车$|焊机|切割机|振动|夯|钻|塔吊|升降机|"
                  r"卷扬|空压|发电机|压缩机|拖拉机|推土机|挖掘机|压路机|摊铺机")


def clean(name: str) -> str:
    txt = re.sub(r"\s*[.。·]+\s*$", "", (name or "").strip())
    parts = [p.strip(" .。·，,") for p in re.split(r"\s{1,}", txt) if p.strip(" .。·，,")]
    parts = [p for p in parts if len(p) > 1 or re.match(r"[\u4e00-\u9fff]", p)]
    if len(parts) <= 1:
        return parts[0] if parts else ""
    kept = [p for p in parts if not (MAT.search(p) or MACH.search(p))]
    if not kept:
        return parts[-1]
    if len(" ".join(kept)) < 3:          # 剥太狠就退回最后两段
        return " ".join(parts[-2:])
    return " ".join(kept)


def main() -> int:
    con = sqlite3.connect(DB)
    rows = con.execute("SELECT rowid, 名称 FROM quota_book_ocr").fetchall()
    n = 0
    for rid, nm in rows:
        c = clean(nm or "")
        if c and c != nm:
            con.execute("UPDATE quota_book_ocr SET 名称=? WHERE rowid=?", (c, rid))
            n += 1
    con.commit()
    print("清洗", n, "条 / 共", len(rows))
    for sample in con.execute("SELECT 名称 FROM quota_book_ocr WHERE 书='房建' LIMIT 5"):
        print("  ", sample[0][:40])
    con.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
