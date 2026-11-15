# -*- coding: utf-8 -*-
"""gcs 盲解 v3：费用标签(+179 取值) + 表-01 行盲扫（去重、覆盖率诊断）+ 40# 七本批量。"""
import struct, re, json, os, sys, glob

OUT = r'D:\dsh\计价软件\out\real_xingfeng'
XF = r'D:\dsh\计价软件\samples\兴丰和园5#\兴丰和园5#基础以上部分建筑.gcs'
XLS = r'D:\dsh\计价软件\samples\兴丰和园5#\兴丰和园5#基础以上建筑.xls'
UNITS = {'m', 'm2', 'm3', 'kg', 't', '个', '台', '套', '组', '根', '块', '座', '樘',
         '10m3', '100m2', '100m', '台班', '工日', '项', '处', '100m3', '10m2'}
FEES = ['直接工程费', '技术措施费', '组织措施费', '价差', '企业管理费', '利润',
        '社保等四项', '上级(行业)管理费', '环保安全文明措施费', '安全防护文明措施费',
        '规费', '税金', '工程费用', '让利', '临时设施费', '检验试验费等六项']


def gbk_at(d, off, maxlen=60):
    if off >= len(d):
        return ''
    ln = d[off]
    if not (1 <= ln <= maxlen) or off + 1 + ln > len(d):
        return ''
    try:
        t = d[off + 1:off + 1 + ln].decode('gbk')
    except Exception:
        return ''
    return t if all(ord(c) >= 32 for c in t) else ''


def cjk(t):
    return t and any('\u4e00' <= c <= '\u9fff' for c in t)


def fee_values(d):
    """找表-04 费用：标签串位置 +179 处的 double。"""
    out = {}
    for name in FEES:
        b = name.encode('gbk')
        i = 7_000_000
        vals = []
        while True:
            k = d.find(b, i)
            if k < 0:
                break
            i = k + 1
            # 标签可能是「u8 长度 + GBK」（则 k-1 是长度字节）
            for base in (k - 1, k):
                p = base + 179
                if 0 <= p < len(d) - 8:
                    v = struct.unpack_from('<d', d, p)[0]
                    if v == v and -1e9 < v < 1e9 and abs(v) > 0.001:
                        vals.append(round(v, 2))
                        break
            if len(vals) >= 8:
                break
        if vals:
            out[name] = vals
    return out


def scan_rows(d, lo, hi):
    rows = {}
    for off in range(lo, min(len(d), hi)):
        ln = d[off]
        if not (3 <= ln <= 24):
            continue
        raw = d[off + 1:off + 1 + ln]
        if not raw[:1].isalpha():
            continue
        try:
            code = raw.decode('gbk')
        except Exception:
            continue
        if not re.fullmatch(r'[A-Z]{1,2}\d{1,2}-\d{1,3}[^\x00-\x20]{0,8}', code):
            continue
        name = unit = ''
        for k in range(off + 1 + ln, min(off + 1 + ln + 60, len(d) - 2)):
            t = gbk_at(d, k)
            if cjk(t) and 2 <= len(t) <= 40:
                name = t
                nb = k + 1 + len(t.encode('gbk'))
                for q in range(nb, min(nb + 30, len(d) - 2)):
                    u = gbk_at(d, q)
                    if u in UNITS:
                        unit = u
                        break
                break
        triple = None
        for p in range(off + 1 + ln, min(off + 1 + ln + 760, len(d) - 24)):
            pr = struct.unpack_from('<d', d, p)[0]
            if not (1e-4 < pr < 1e7):
                continue
            qt = struct.unpack_from('<d', d, p + 8)[0]
            tt = struct.unpack_from('<d', d, p + 16)[0]
            if 1e-4 < qt < 1e7 and 1e-3 < tt < 1e9 and abs(pr * qt - tt) <= max(0.05, abs(tt) * 0.002):
                triple = (p, pr, qt, tt)
                break
        if not triple:
            continue
        key = round(triple[3], 2)
        rec = dict(code=code, name=name, unit=unit, price=round(triple[1], 6),
                   qty=round(triple[2], 6), total=key, off=off)
        # 同一总价：保留编号更长（换算行）的那条
        if key not in rows or len(code) > len(rows[key]['code']):
            rows[key] = rec
    return list(rows.values())


# ---- 兴丰标定 ----
d = open(XF, 'rb').read()
fv = fee_values(d)
print('== 兴丰费用标签取值 ==')
for k, v in fv.items():
    print('  %-16s %s' % (k, v[:3]))
rows = scan_rows(d, 7_000_000, 7_560_000)
print('\n兴丰盲扫 %d 行，Σ总价 %.2f' % (len(rows), round(sum(r['total'] for r in rows), 2)))
# xls 对照
sys.path.insert(0, r'D:\dsh\计价软件\tools')
import importlib.util
spec = importlib.util.spec_from_file_location('xl', r'D:\dsh\计价软件\tools\136_xls_read.py')
xl = importlib.util.module_from_spec(spec)
spec.loader.exec_module(xl)
book = xl.read_xls(XLS)
g1 = next(g for n, g in book.items() if any('表-01' in ' '.join(str(x) for x in r) for r in g))
xr = []
for r in g1:
    c = [str(x).strip() for x in r]
    if len(c) >= 8 and c[0].isdigit() and c[1] and isinstance(r[7], float):
        xr.append((c[1], round(r[7], 2)))
print('xls %d 行，Σ %.2f' % (len(xr), round(sum(t for _, t in xr), 2)))
xt = {t for _, t in xr}
rt = {r['total'] for r in rows}
print('总价集合：命中 %d/%d；缺失 %d；多出 %d' % (len(xt & rt), len(xt), len(xt - rt), len(rt - xt)))
print('缺失样例:', sorted(xt - rt)[:6])
print('多出样例:', sorted(rt - xt)[:6])
json.dump(rows, open(os.path.join(OUT, 'gcs_盲扫行_v3.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
json.dump(fv, open(os.path.join(OUT, 'gcs_费用取值.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
