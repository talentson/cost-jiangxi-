# -*- coding: utf-8 -*-
"""按「已证布局」重解 标准换算数据.dat（2017 房建装饰），拿到可信记录数/子目ID/系数，
再算该册「有换算子目占比」。

布局（文档 §9 实测）：
  u32 版本 | u32 子目ID | u8 len+基础名 | u32 1 | u32 1 | u8 len+换算说明 |
  8×00 | u32 1 | u32 1 | double 系数 | 8×00
"""
import struct, os, collections, sqlite3

BASE = r"D:\Program Files\Glodon\数据库30.0\江西\定额库\江西2017序列定额\定额库\江西省房屋建筑与装饰工程消耗量定额及统一基价表(2017)\数据"
DB = r"D:\dsh\计价软件\out\gld.sqlite"

def u32(b, o): return struct.unpack_from('<I', b, o)[0]
def dbl(b, o): return struct.unpack_from('<d', b, o)[0]

def parse(path):
    d = open(path, 'rb').read()
    n = len(d)
    pos = 0
    recs = []
    errs = 0
    while pos + 40 < n:
        ok = False
        ver = u32(d, pos)
        if 1 <= ver <= 32:
            sid = u32(d, pos + 4)
            l1 = d[pos + 8]
            if 0 < l1 < 80 and pos + 9 + l1 + 8 < n:
                try:
                    name1 = d[pos+9:pos+9+l1].decode('gbk')
                except Exception:
                    name1 = None
                if name1:
                    q = pos + 9 + l1
                    a, b = u32(d, q), u32(d, q + 4)
                    l2 = d[q + 8]
                    if 0 < l2 < 120 and q + 9 + l2 + 32 < n:
                        try:
                            desc = d[q+9:q+9+l2].decode('gbk')
                        except Exception:
                            desc = None
                        if desc:
                            r = q + 9 + l2
                            if d[r:r+8] == b'\0'*8:
                                u1, u2 = u32(d, r + 8), u32(d, r + 12)
                                coef = dbl(d, r + 16)
                                if u1 == 1 and u2 == 1 and d[r+24:r+32] == b'\0'*8 and 0 < coef < 100:
                                    recs.append(dict(off=pos, ver=ver, sid=sid, name=name1,
                                                     a=a, b=b, desc=desc, coef=round(coef, 4)))
                                    pos = r + 32
                                    ok = True
        if not ok:
            pos += 1
            errs += 1
    return recs, pos, n, errs

p = os.path.join(BASE, '标准换算数据.dat')
recs, pos, n, errs = parse(p)
print('文件 %s  size=%d' % (os.path.basename(p), n))
print('结构化解出 %d 条；结束 %d/%d；滑窗让步 %d 次' % (len(recs), pos, n, errs))
if recs:
    sids = set(r['sid'] for r in recs)
    print('涉及子目 ID %d 个；ID 范围 %d..%d' % (len(sids), min(sids), max(sids)))
    print('样例 5:', [(r['sid'], r['desc'][:24], r['coef']) for r in recs[:5]])
    con = sqlite3.connect(DB); con.row_factory = sqlite3.Row
    ids = set(r['rec_id'] for r in con.execute(
        "SELECT rec_id FROM norm_item WHERE book LIKE '%房屋建筑与装饰%' AND series LIKE '%2017%'"))
    hit = sids & ids
    print('该册子目唯一 ID %d 个；换算命中 %d → 有换算子目占比 %.2f%%'
          % (len(ids), len(hit), 100.0*len(hit)/max(1, len(ids))))
    # 落库
    con.execute('DROP TABLE IF EXISTS conversion_rule_fj2017')
    con.execute('''CREATE TABLE conversion_rule_fj2017(byte_off INTEGER PRIMARY KEY, ver INTEGER,
      sid INTEGER, base_name TEXT, conv_name TEXT, coef REAL, a INTEGER, b INTEGER, in_norm INTEGER,
      src TEXT)''')
    con.executemany('INSERT OR REPLACE INTO conversion_rule_fj2017 VALUES(?,?,?,?,?,?,?,?,?,?)',
                    [(r['off'], r['ver'], r['sid'], r['name'], r['desc'], r['coef'], r['a'], r['b'],
                      1 if r['sid'] in ids else 0, '2017房建装饰/标准换算数据.dat') for r in recs])
    con.commit()
    print('已入库 conversion_rule_fj2017')
    con.close()
