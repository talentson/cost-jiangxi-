# -*- coding: utf-8 -*-
import json, os, sys, time
sys.path.insert(0, r'tools\real')
import t05_marker as MK
m = MK.load(); st = m['批次状态']
print('正式标记 run_id=%s 本数=%s 键=%d 有判据=%s 有expected=%s'
      % (m.get('run_id'), m.get('count'), len(st), '判据' in st, 'expected_after_unfreeze' in st))
print('本轮测试是否污染正式件：标记 run_id 仍为', m.get('run_id'), '（测试写在临时标记）')
st['回滚能力实测'] = {
    '结论': 'PASS（三场景真跑，非 smoke）',
    '脚本': 'tools\\real\\test_guard_rollback.py',
    '方法': 'JXJIA_T05_FORMAL 指向临时根（13 本副本），JXJIA_T05_GEN 指向假生成器模拟 --tag 泄漏写正式路径',
    '场景1': '沙箱模式 + 偷写 1 本 → FORMAL_TOUCHED 报出、restored=13、与跑前一致=True、exit 2',
    '场景2': '批次模式 + 只写 1 本 → outside=12、GUARD_VERDICT=FAIL、exit 2',
    '场景3': '批次模式 + 写满 13 本 → outside=0、GUARD_VERDICT=PASS、标记由本次运行自产、exit 0',
    '测试中暴露并修掉的三处': [
        'snap() 用 "_变体" in 全路径过滤，把临时根（位于 _变体 下）整个滤掉 → books=0',
        '守卫 GEN 写死，测试时假生成器被当成参数传给真生成器 → rc=2 而“正式件未被触碰”是假绿',
        't05_marker.MARKER 不认 env，测试第一次写到了正式标记 → 已从 _bak\\...141637 恢复 16 键正本，并给标记路径加 env 覆盖',
    ],
}
st['_变更'] = (st.get('_变更') or []) + [
    '%s 标记改由守卫同一次运行末尾产出（run_id/窗口/13本sha/六条判据/双向对账实算），并加十键断言' % time.strftime('%H:%M:%S'),
    '%s 回滚能力三场景真跑通过（此前只有无参 smoke）；同时修掉 snap 过滤、GEN 覆盖、标记路径三处' % time.strftime('%H:%M:%S'),
]
MK.save(m, tag='回滚实测与自产标记')
print('MARKER_ASSERT →', end=' '); MK.assert_complete()
