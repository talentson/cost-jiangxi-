# -*- coding: utf-8 -*-
"""给 136_xls_read.py 加 BIFF5 支持（神机妙算导出的 .xls 是 Excel 95 格式、字符串 GBK）。"""
import io

p = r"D:\dsh\计价软件\tools\136_xls_read.py"
s = io.open(p, encoding='utf-8').read()

# 1) 版本判定 + 字符串解码
s = s.replace(
    "def xl_unicode(data, pos, lenbytes=2):",
    "BIFF = {'v8': True, 'codepage': 'gbk'}\n\n\ndef xl_unicode(data, pos, lenbytes=2):")
s = s.replace(
    "    flags = data[pos]\n    pos += 1\n    rich = flags & 0x08\n    far = flags & 0x04",
    "    if not BIFF['v8']:\n        raw = data[pos:pos + cch]\n        try:\n            s = raw.decode(BIFF['codepage'], 'ignore')\n        except Exception:\n            s = raw.decode('latin-1', 'ignore')\n        return s, pos + cch\n"
    "    flags = data[pos]\n    pos += 1\n    rich = flags & 0x08\n    far = flags & 0x04")

# 2) BOF 处记录 BIFF 版本
s = s.replace(
    "        elif typ == 0x0809:  # BOF\n            cur += 1\n            cells.setdefault(cur, {})",
    "        elif typ == 0x0809:  # BOF\n            vers = struct.unpack_from('<H', body, 0)[0] if len(body) >= 2 else 0\n"
    "            BIFF['v8'] = (vers == 0x0600)\n            cur += 1\n            cells.setdefault(cur, {})")

# 3) BOUNDSHEET 名称：BIFF5 用 lenbytes=1（已是），但 xl_unicode 会走 BIFF 分支，OK
# 4) LABEL 在 BIFF5 下也走 xl_unicode（无 flags）
io.open(p, 'w', encoding='utf-8').write(s)
print('patched', "BIFF['v8']" in s)
