# -*- coding: utf-8 -*-
"""表05 批次标记的唯一读写入口 + 必备键断言。
任何脚本改标记都必须经 save()，save() 先断言、后落盘；缺键直接 exit 2，不带病写盘。
"""
import json, os, shutil, time

B = r'D:\dsh\计价软件'
MARKER = os.environ.get('JXJIA_T05_MARKER') or os.path.join(B, r'out\reports\表05_批次标记.json')

# 重写标记时必须保留的键（字段清单由断言守，不靠记性）
REQUIRED_BATCH_STATUS = [
    '状态', '可引用', '可定稿',
    '判据', '金额口径', '解冻条件', 'expected_after_unfreeze',
    '本批', '双向对账', 'superseded',
]


def load():
    return json.load(open(MARKER, encoding='utf-8'))


def missing_keys(m):
    st = m.get('批次状态') or {}
    return [k for k in REQUIRED_BATCH_STATUS if k not in st or st[k] in (None, '', {})]


def save(m, tag=''):
    miss = missing_keys(m)
    if miss:
        raise SystemExit('MARKER_ASSERT=FAIL 缺键 %s ；拒绝写盘' % miss)
    bak = os.path.join(B, r'out\reports\_bak', '表05_批次标记_%s%s.json'
                       % (time.strftime('%Y%m%d%H%M%S'), ('_' + tag) if tag else ''))
    os.makedirs(os.path.dirname(bak), exist_ok=True)
    if os.path.exists(MARKER):
        shutil.copy2(MARKER, bak)
    json.dump(m, open(MARKER, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    print('MARKER_SAVED bak=%s' % os.path.basename(bak))
    return bak


def assert_complete():
    m = load()
    miss = missing_keys(m)
    print('MARKER_ASSERT=%s 缺键=%s' % ('PASS' if not miss else 'FAIL', miss or '无'))
    return 0 if not miss else 2


def mirror_values(m):
    st = m.get('批次状态') or {}
    ben = st.get('本批') or {}
    return {
        '顶层.run_id': m.get('run_id'),
        '批次状态.run_id': st.get('run_id'),
        '批次状态.本批.run_id': ben.get('run_id'),
        '顶层.books数': len(m.get('books') or []) if isinstance(m.get('books'), list) else m.get('count'),
        '批次状态.本数': st.get('本数'),
        '批次状态.本批.本数': ben.get('本数'),
    }


def assert_mirror():
    """run_id 与 本数 各三处必须同值；不等即红并打印三处值。唯一事实源=顶层。"""
    m = load()
    v = mirror_values(m)
    rid = (v['顶层.run_id'], v['批次状态.run_id'], v['批次状态.本批.run_id'])
    cnt = (v['顶层.books数'], v['批次状态.本数'], v['批次状态.本批.本数'])
    ok = len(set(rid)) == 1 and len(set(cnt)) == 1 and rid[0] not in (None, '') and cnt[0] not in (None, '')
    print('MARKER_MIRROR_CONSISTENT=%s' % ('PASS' if ok else 'FAIL'))
    print('  run_id 三处 = %s' % (rid,))
    print('  本数   三处 = %s' % (cnt,))
    if not ok:
        print('  不等 → 红；唯一事实源为顶层 run_id/books，另两处是派生')
    return 0 if ok else 2
