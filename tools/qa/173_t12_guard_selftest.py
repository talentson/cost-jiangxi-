# -*- coding: utf-8 -*-
"""parse_t12 过滤规则自测（构造表，不碰真实文件）：
  1) 「注：…此处不汇总」无金额     -> 跳过（真伪行）
  2) 「注1-1」但金额=1000          -> 保留（防误伤：序号像注释但确有钱）
  3) 名称含「此处不汇总」即使有钱   -> 跳过（显式说明行）
  4) 普通项                        -> 保留
退出码 0=PASS / 1=FAIL。"""
import sys, importlib.util, os

WS = r'D:\dsh\计价软件'
p = os.path.join(WS, 'tools', 'real', 'build_real_dataset.py')
spec = importlib.util.spec_from_file_location('brd', p)
brd = importlib.util.module_from_spec(spec)
spec.loader.exec_module(brd)


class FakeWS:
    def __init__(self, rows):
        self._rows = rows

    def iter_rows(self, values_only=True):
        for r in self._rows:
            yield r


rows = [
    ('序号', '项目名称', '单位', '金额（元）', '', '结算金额（元）', '', '备注'),
    ('注：材料（工程设备）暂估单价进入清单项目综合单价，此处不汇总。', '', '', None, '', None, '', ''),
    ('注1-1', '暂列金额', '项', 1000, '', 900, '', '正常项但序号像注释'),
    ('1', '专业工程暂估价', '项', 0, '', 0, '', ''),
    ('2', '说明行：材料单价此处不汇总', '项', 500, '', None, '', ''),
    ('3', '计日工', '项', 200, '', 200, '', ''),
]
got = brd.parse_t12(FakeWS(rows))
seqs = [str(r['seq']) for r in got]
print('解析结果：', seqs)
ok = True
exp = ['注1-1', '1', '3']
if seqs != exp:
    ok = False
    print('✗ 期望 %s，实际 %s' % (exp, seqs))
# 金额也要正确带入
m = {str(r['seq']): r for r in got}
if '注1-1' in m and (m['注1-1']['amount'] != 1000 or m['注1-1']['settle_amount'] != 900):
    ok = False
    print('✗ 注1-1 金额带入错误：', m['注1-1'])
print('T12_GUARD_SELFTEST=%s' % ('PASS' if ok else 'FAIL'))
sys.exit(0 if ok else 1)
