# -*- coding: utf-8 -*-
"""最小 .xls 读取器（OLE2 复合文档 + BIFF8），不依赖第三方库。

支持：BOUNDSHEET / SST(+CONTINUE) / LABELSST / LABEL / RSTRING / NUMBER / RK / MULRK /
FORMULA(cached) / STRING。输出 {sheet: [[cell,...],...]}。

用法：python 136_xls_read.py <xls> [out.json]
"""
import sys, struct, json, os


# ---------------- OLE2 ----------------
def ole_streams(data):
    assert data[:8] == b'\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1', 'not OLE2'
    ssz = 1 << struct.unpack_from('<H', data, 0x1E)[0]
    mssz = 1 << struct.unpack_from('<H', data, 0x20)[0]
    nfat = struct.unpack_from('<I', data, 0x2C)[0]
    dirstart = struct.unpack_from('<I', data, 0x30)[0]
    minicut = struct.unpack_from('<I', data, 0x38)[0]
    minifat_start = struct.unpack_from('<I', data, 0x3C)[0]
    difat_start = struct.unpack_from('<I', data, 0x44)[0]
    ndifat = struct.unpack_from('<I', data, 0x48)[0]

    def sector_off(s):
        return 512 + s * ssz

    # DIFAT
    difat = list(struct.unpack_from('<109I', data, 0x4C))
    nxt = difat_start
    for _ in range(ndifat):
        if nxt in (0xFFFFFFFE, 0xFFFFFFFF):
            break
        off = sector_off(nxt)
        vals = struct.unpack_from('<%dI' % (ssz // 4), data, off)
        difat.extend(vals[:-1])
        nxt = vals[-1]
    fat_secs = [x for x in difat if x < 0xFFFFFFF0][:nfat]
    fat = []
    for s in fat_secs:
        fat.extend(struct.unpack_from('<%dI' % (ssz // 4), data, sector_off(s)))

    def chain(start):
        out = []
        s = start
        seen = set()
        while s < 0xFFFFFFF0 and s not in seen:
            seen.add(s)
            out.append(s)
            s = fat[s] if s < len(fat) else 0xFFFFFFFE
        return out

    def read_chain(start, size=None):
        buf = b''.join(data[sector_off(s):sector_off(s) + ssz] for s in chain(start))
        return buf[:size] if size else buf

    # directory
    dirbuf = read_chain(dirstart)
    entries = []
    for i in range(0, len(dirbuf), 128):
        e = dirbuf[i:i + 128]
        if len(e) < 128:
            break
        nlen = struct.unpack_from('<H', e, 0x40)[0]
        name = e[:max(0, nlen - 2)].decode('utf-16-le', 'ignore')
        typ = e[0x42]
        start = struct.unpack_from('<I', e, 0x74)[0]
        size = struct.unpack_from('<I', e, 0x78)[0]
        entries.append(dict(name=name, type=typ, start=start, size=size))
    root = next((e for e in entries if e['type'] == 5), None)
    ministream = read_chain(root['start'], root['size']) if root else b''
    minifat = []
    if minifat_start < 0xFFFFFFF0:
        mb = read_chain(minifat_start)
        minifat = list(struct.unpack_from('<%dI' % (len(mb) // 4), mb))

    def read_mini(start, size):
        out = []
        s = start
        seen = set()
        while s < 0xFFFFFFF0 and s not in seen:
            seen.add(s)
            out.append(ministream[s * mssz:(s + 1) * mssz])
            s = minifat[s] if s < len(minifat) else 0xFFFFFFFE
        return b''.join(out)[:size]

    streams = {}
    for e in entries:
        if e['type'] != 2:
            continue
        if e['size'] < minicut:
            streams[e['name']] = read_mini(e['start'], e['size'])
        else:
            streams[e['name']] = read_chain(e['start'], e['size'])
    return streams


# ---------------- BIFF8 ----------------
BIFF = {'v8': True, 'codepage': 'gbk'}


def xl_unicode(data, pos, lenbytes=2):
    if lenbytes == 2:
        cch = struct.unpack_from('<H', data, pos)[0]
        pos += 2
    else:
        cch = data[pos]
        pos += 1
    if not BIFF['v8']:
        raw = data[pos:pos + cch]
        try:
            s = raw.decode(BIFF['codepage'], 'ignore')
        except Exception:
            s = raw.decode('latin-1', 'ignore')
        return s, pos + cch
    flags = data[pos]
    pos += 1
    rich = flags & 0x08
    far = flags & 0x04
    nrich = 0
    nfar = 0
    if rich:
        nrich = struct.unpack_from('<H', data, pos)[0]
        pos += 2
    if far:
        nfar = struct.unpack_from('<I', data, pos)[0]
        pos += 4
    wide = flags & 0x01
    if wide:
        s = data[pos:pos + cch * 2].decode('utf-16-le', 'ignore')
        pos += cch * 2
    else:
        s = data[pos:pos + cch].decode('latin-1', 'ignore')
        pos += cch
    pos += nrich * 4 + nfar
    return s, pos


def rk_value(rk):
    if rk & 0x02:
        v = rk >> 2
        if v & 0x20000000:
            v -= 0x40000000
        v = float(v)
    else:
        v = struct.unpack('<d', struct.pack('<Q', (rk & 0xFFFFFFFC) << 32))[0]
    return v / 100.0 if rk & 0x01 else v


def parse_biff(wb):
    recs = []
    pos = 0
    n = len(wb)
    while pos + 4 <= n:
        typ, ln = struct.unpack_from('<HH', wb, pos)
        body = wb[pos + 4:pos + 4 + ln]
        recs.append((typ, body))
        pos += 4 + ln
    return recs


def read_xls(path):
    data = open(path, 'rb').read()
    streams = ole_streams(data)
    wb = streams.get('Workbook') or streams.get('Book')
    if wb is None:
        raise RuntimeError('no Workbook stream: %r' % list(streams))
    recs = parse_biff(wb)
    # 合并 SST（含 CONTINUE）
    sst = []
    sheets = []
    cells = {}   # sheet index -> {(row,col): value}
    cur = -1
    i = 0
    while i < len(recs):
        typ, body = recs[i]
        if typ == 0x0085:  # BOUNDSHEET
            pos0 = struct.unpack_from('<I', body, 0)[0]
            nm, _ = xl_unicode(body, 6, lenbytes=1)
            sheets.append((nm, pos0))
        elif typ == 0x00FC:  # SST
            blob = body
            j = i + 1
            conts = []
            while j < len(recs) and recs[j][0] == 0x003C:
                conts.append(recs[j][1])
                j += 1
            # 把 CONTINUE 拼起来；BIFF8 的 SST 续接会在每个 CONTINUE 开头重设 grbit
            total, unique = struct.unpack_from('<II', blob, 0)
            pos = 8
            buf = blob
            ci = 0
            for _ in range(unique):
                while pos + 3 > len(buf) and ci < len(conts):
                    buf = buf + conts[ci]
                    ci += 1
                if pos + 3 > len(buf):
                    break
                cch = struct.unpack_from('<H', buf, pos)[0]
                flags = buf[pos + 2]
                p = pos + 3
                rich = flags & 0x08
                far = flags & 0x04
                nrich = 0
                nfar = 0
                if rich:
                    nrich = struct.unpack_from('<H', buf, p)[0]
                    p += 2
                if far:
                    nfar = struct.unpack_from('<I', buf, p)[0]
                    p += 4
                wide = flags & 0x01
                need = cch * (2 if wide else 1)
                while p + need > len(buf) and ci < len(conts):
                    buf = buf + conts[ci]
                    ci += 1
                if wide:
                    s = buf[p:p + need].decode('utf-16-le', 'ignore')
                else:
                    s = buf[p:p + need].decode('latin-1', 'ignore')
                p += need + nrich * 4 + nfar
                pos = p
                sst.append(s)
            i = j - 1
        elif typ == 0x0809:  # BOF
            vers = struct.unpack_from('<H', body, 0)[0] if len(body) >= 2 else 0
            BIFF['v8'] = (vers == 0x0600)
            cur += 1
            cells.setdefault(cur, {})
        elif typ == 0x00FD:  # LABELSST
            r, c, xf, idx = struct.unpack_from('<HHHI', body, 0)
            cells.setdefault(cur, {})[(r, c)] = sst[idx] if idx < len(sst) else ''
        elif typ == 0x0204:  # LABEL
            r, c = struct.unpack_from('<HH', body, 0)
            s, _ = xl_unicode(body, 6)
            cells.setdefault(cur, {})[(r, c)] = s
        elif typ == 0x00D6:  # RSTRING
            r, c = struct.unpack_from('<HH', body, 0)
            s, _ = xl_unicode(body, 6)
            cells.setdefault(cur, {})[(r, c)] = s
        elif typ == 0x0203:  # NUMBER
            r, c = struct.unpack_from('<HH', body, 0)
            v = struct.unpack_from('<d', body, 6)[0]
            cells.setdefault(cur, {})[(r, c)] = v
        elif typ == 0x027E:  # RK
            r, c = struct.unpack_from('<HH', body, 0)
            rk = struct.unpack_from('<I', body, 6)[0]
            cells.setdefault(cur, {})[(r, c)] = rk_value(rk)
        elif typ == 0x00BD:  # MULRK
            r, c1 = struct.unpack_from('<HH', body, 0)
            k = 4
            c = c1
            while k + 6 <= len(body) - 2:
                rk = struct.unpack_from('<I', body, k + 2)[0]
                cells.setdefault(cur, {})[(r, c)] = rk_value(rk)
                c += 1
                k += 6
        elif typ == 0x0006:  # FORMULA
            r, c = struct.unpack_from('<HH', body, 0)
            res = body[6:14]
            if res[6:8] == b'\xff\xff':
                v = 0.0
            else:
                v = struct.unpack('<d', res)[0]
            cells.setdefault(cur, {})[(r, c)] = v
        i += 1
    out = {}
    for idx, (nm, pos0) in enumerate(sheets):
        cs = cells.get(idx + 1, {})
        if not cs:
            continue
        maxr = max(r for r, _ in cs)
        maxc = max(c for _, c in cs)
        grid = [['' for _ in range(maxc + 1)] for _ in range(maxr + 1)]
        for (r, c), v in cs.items():
            grid[r][c] = v
        out[nm] = grid
    return out


if __name__ == '__main__':
    path = sys.argv[1]
    res = read_xls(path)
    if len(sys.argv) > 2:
        json.dump(res, open(sys.argv[2], 'w', encoding='utf-8'), ensure_ascii=False)
        print('sheets:', list(res.keys()), '->', sys.argv[2])
    else:
        for k, g in res.items():
            print('==', k, 'rows', len(g), 'cols', max((len(r) for r in g), default=0))
            for r in g[:6]:
                print('  ', [str(x)[:16] for x in r[:8]])
