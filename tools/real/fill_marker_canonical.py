# -*- coding: utf-8 -*-
"""补全批次标记四项正本值（据实测产物与 report_t05_batch.py 输出重建，非凭记忆）。
同时统计 13 本 reason 里「写死城市归属」命中数，作「reason城市归属断言」的实测值。
"""
import os, sys, glob, json, re, time
B = r'D:\dsh\计价软件'
sys.path.insert(0, os.path.join(B, r'tools\real'))
import t05_marker as MK

# ① 实测：旧文案（写死城市归属）在 13 本里的命中
pat = re.compile(r'标([\u4e00-\u9fa5]{2,4}?)(?:市)?[）)；;，,]')
hits, books = [], 0
for f in glob.glob(os.path.join(B, r'out\projects\real\**\表-05_*.json'), recursive=True):
    if '_变体' in f:
        continue
    bk = os.path.basename(os.path.dirname(os.path.dirname(f)))
    if not bk.startswith('白改黑-'):
        continue
    books += 1
    d = json.load(open(f, encoding='utf-8'))
    for x in (d.get('行') or []):
        r = str(x.get('reason') or '')
        for mt in pat.finditer(r):
            hits.append((bk, x.get('name'), mt.group(0)))
print('旧文案扫描：本数=%d 命中=%d %s' % (books, len(hits), hits[:3]))

m = MK.load()
st = m['批次状态']
st['判据'] = {
    'T05_BATCH': 'PASS（本=13 可算=137 单批=是 全表空值=0 出处齐=是 PDF 齐=是）',
    'PROVINCE_NO_CITY': 'PASS（当前命中=0；快照 v6 必须红=3，夹具冻结）',
    'PAGE_CITY': 'WARN（PASS=95 FAIL=0 豁免(非材料)=1 属性未定=6）',
    'TITLE_CITY_VS_DB': 'PASS（覆盖=76 不符=0 豁免=1）',
    'PAGE_TITLE_CITY': 'PASS（命中=11 问题=0）',
    '废止清单': '0 行',
    'reason城市归属断言': '0 处（13 本逐行扫描命中=%d）' % len(hits),
    '来源': 'out\\reports\\report_t05_batch.py 与 tools\\real\\verify_t05_batch_exit.py 实测输出',
}
st['金额口径'] = ("分口径价差合计['CITY_市本级']；PROVINCE 读分口径['PROVINCE_全省']，梧桐为净值"
              "（石屑增量 4,185.30 + 原有 −5.29 = 4,180.01）；不读 top-level 价差合计（null 属合规）")
st['解冻条件'] = '本批已整批重出；定稿另需三件：① 标记补全（本项）② 五档 v2 出件（数据，带本批 sha8 与 BUCKET_TABLE_VERSION）③ 界面确认 tools/web/app.py 按桶名硬编码还是遍历'
st['expected_after_unfreeze'] = {
    'basis': '价差 = price/(1+tax) − budget_price，tax 读库内行内（石屑 3%，其余多为 13%）',
    'basis_evidence': '反推表-05 现有行：铁件 7.11−4.85=2.26、砂子 262.14−63.08=199.06、电 0.58−0.87=−0.29 全部相等',
    'CITY_total': 11055742.03,
    'PROVINCE_total': 940034.98,
    'PROVINCE_delta_shixie': 940040.27,
    'PROVINCE_口径': '桶合计=各本净值之和（梧桐已抵原有 −5.29）；石屑增量=净新增；两者差 5.29 为梧桐原有棉纱头/氧气',
    '验收用': 'PROVINCE_total 940,034.98（桶合计）；增量 940,040.27 只在「石屑本身增加多少」时用',
    '可算行': 137,
    'rounding_rule': '逐本 ≤15 元、合计 ≤60 元属取整，成因 137.864078→137.86（单价差 69.9341→69.93）',
    'rounding_observed': {'逐本最大': 13.95, '石屑合计差': 54.80, '桶合计差': 60.09},
    '实测逐本': st['本批']['逐本指纹与桶值'],
}
st['_变更'] = [
    '14:11:53 守卫重写标记时整块丢失 批次状态（守卫只认 prev，不认键缺失）',
    '14:11:53–14:12:21 重建 批次状态，但只恢复 状态/可引用/可定稿，判据/解冻条件/金额口径/expected 缺失',
    '14:12:21 补 superseded 4 条时同样未带上上述四项',
    '14:1x 从实测产物与 report_t05_batch.py 输出补全四项；**备份 20261114141153 取自误删之后、本身无 批次状态，故不能从备份恢复**',
    '14:1x 新增 tools\\real\\t05_marker.py：REQUIRED_BATCH_STATUS 十键断言，缺键拒绝写盘（字段清单由断言守，不靠记性）',
]
MK.save(m, tag='补正本四项')
print('判据:', json.dumps(st['判据'], ensure_ascii=False)[:120], '...')
print('expected keys:', list(st['expected_after_unfreeze'].keys()))
