# -*- coding: utf-8 -*-
"""验证：标准换算记录（定长语法）里的第一个 u32 是否为子目记录 ID。
   已知 record1 在 房建2017 解出 名称「挡土板内人工挖槽坑」、u32=651。
"""
import sqlite3, struct

DAT = (r"D:\Program Files\Glodon\数据库30.0\江西\定额库\江西2017序列定额\定额库"
       r"\江西省房屋建筑与装饰工程消耗量定额及统一基价表(2017)\数据\标准换算数据.dat")
BOOK = "江西省房屋建筑与装饰工程消耗量定额及统一基价表(2017)"

d = open(DAT, "rb").read()
# 定长语法：<u32 版本> 之后 <u32 id><str 名称><u32 1><u32 1><str 说明><8B><u32><u32><double><8B>
pos = 4
recs = []
while pos < len(d) and len(recs) < 12:
    start = pos
    try:
        rid = struct.unpack_from("<I", d, pos)[0]; pos += 4
        n1 = d[pos]; pos += 1
        name = d[pos:pos + n1].decode("gbk"); pos += n1
        pos += 4 + 4
        n2 = d[pos]; pos += 1
        desc = d[pos:pos + n2].decode("gbk"); pos += n2
        pos += 8 + 4 + 4
        coef = struct.unpack_from("<d", d, pos)[0]; pos += 8
        pos += 8
        recs.append((start, rid, name, coef))
    except Exception as e:
        print("定长解析中断 @%d: %s" % (start, e)); break

print("定长语法前 %d 条：%s" % (len(recs), recs[:5]))
print("")

c = sqlite3.connect(r"D:\dsh\计价软件\out\gld.sqlite")
for start, rid, name, coef in recs[:6]:
    row = c.execute("SELECT code, name FROM norm_item WHERE book=? AND rec_id=?", (BOOK, rid)).fetchone()
    print("  换算 rec_id=%-6d 规则名=%-16s coef=%-5s → norm_item: %s" % (rid, name[:14], coef, row))
print("")
print("norm_item(房建2017) rec_id 范围:", c.execute(
    "SELECT MIN(rec_id), MAX(rec_id), COUNT(*) FROM norm_item WHERE book=?", (BOOK,)).fetchone())
c.close()
