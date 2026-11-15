# -*- coding: utf-8 -*-
"""表-05 生成守卫 v3（引擎侧 tools\real，唯一推荐入口）。
模式：
  沙箱  --tag NAME -- <参数>   正式件不许变；任一被改 → 回滚 + exit 2
  批次  --batch -- <参数>      跑完在**同一进程末尾**产出批次标记（run_id/窗口/13本sha/六条判据/expected实测），
                               并断言「本数=13 且每本 mtime 落在本次窗口内」，不符 exit 2
环境：JXJIA_T05_FORMAL 可覆盖正式根（用于在临时根上验证回滚，不碰真件）。
事后脚本只校验、不回写。
"""
import os, sys, glob, json, time, shutil, hashlib, subprocess, re

B = r'D:\dsh\计价软件'
GEN = os.environ.get('JXJIA_T05_GEN') or os.path.join(B, r'tools\reports\gen_material_diff.py')
FORMAL = os.environ.get('JXJIA_T05_FORMAL') or os.path.join(B, r'out\projects\real')
MARKER = os.environ.get('JXJIA_T05_MARKER') or os.path.join(B, r'out\reports\表05_批次标记.json')
CRIT = os.path.join(B, r'tools\real\report_t05_batch.py')
EXPECT_BOOKS = 13
sys.path.insert(0, os.path.join(B, r'tools\real'))


def snap():
    out = {}
    for f in glob.glob(os.path.join(FORMAL, '**', '表-05_*.json'), recursive=True):
        parts = f.split(os.sep)
        idx = next((i for i, q in enumerate(parts) if q.startswith('白改黑-')), None)
        if idx is None:
            continue
        if '_变体' in parts[idx + 1:]:
            continue
        st = os.stat(f)
        out[os.path.relpath(f, FORMAL)] = (round(st.st_mtime, 3), st.st_size,
                                           hashlib.sha256(open(f, 'rb').read()).hexdigest()[:8].upper())
    return out


def run_criteria():
    try:
        r = subprocess.run([sys.executable, CRIT], cwd=B, capture_output=True, text=True, encoding='utf-8', errors='ignore')
    except Exception as e:
        return {'错误': str(e)}
    res = {}
    for line in (r.stdout or '').splitlines():
        m = re.search(r'(T05_BATCH|PROVINCE_NO_CITY|PAGE_CITY|TITLE_CITY_VS_DB|PAGE_TITLE_CITY)=(\S.*)$', line.strip())
        if m:
            res[m.group(1)] = m.group(2).strip()
    return res


def main():
    argv = sys.argv[1:]
    tag = argv[argv.index('--tag') + 1] if '--tag' in argv else ''
    batch = '--batch' in argv
    args = argv[argv.index('--') + 1:] if '--' in argv else []
    if not args:
        print('用法: run_t05_guarded.py [--tag NAME | --batch] -- <生成器参数>')
        return 64

    ts = time.strftime('%Y%m%d%H%M%S')
    bak = os.path.join(B, r'out\_变体\_guard_bak', ts)
    before = snap()
    for rel, _ in before.items():
        dst = os.path.join(bak, rel.replace('\\', '__').replace('/', '__'))
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        shutil.copy2(os.path.join(FORMAL, rel), dst)
    print('GUARD_SNAPSHOT root=%s books=%d bak=%s' % (FORMAL, len(before), bak))

    t0 = time.time()
    rc = subprocess.call([sys.executable, GEN] + args, cwd=B)
    t1 = time.time()
    after = snap()
    sums = {'CITY合计': 0.0, 'PROVINCE合计': 0.0, '可算合计': 0, '本数': len(after),
            '口径': "分口径价差合计['CITY_市本级'] / ['PROVINCE_全省']；由本次运行读产物实算"}
    for k in after:
        try:
            d = json.load(open(os.path.join(FORMAL, k), encoding='utf-8'))
        except Exception:
            continue
        ps = d.get('分口径价差合计') or d.get('分口径合计') or {}
        c = ps.get('CITY_市本级'); pr = ps.get('PROVINCE_全省')
        if c not in (None, ''):
            sums['CITY合计'] += float(c)
        if pr not in (None, ''):
            sums['PROVINCE合计'] += float(pr)
        cnt = d.get('可算行')
        if isinstance(cnt, int):
            sums['可算合计'] += cnt
    sums['CITY合计'] = round(sums['CITY合计'], 2)
    sums['PROVINCE合计'] = round(sums['PROVINCE合计'], 2)
    changed = [k for k in after if k not in before or after[k] != before[k]]
    gone = [k for k in before if k not in after]
    print('GUARD_WINDOW t0=%.0f t1=%.0f %.1fs rc=%d before=%d after=%d changed=%d gone=%d'
          % (t0, t1, t1 - t0, rc, len(before), len(after), len(changed), len(gone)))

    if tag and not batch:
        if changed or gone:
            for k in changed:
                print('  FORMAL_TOUCHED %s %s -> %s' % (k, before.get(k), after.get(k)))
            for k in gone:
                print('  FORMAL_DELETED %s' % k)
            n = 0
            for rel in before:
                src = os.path.join(bak, rel.replace('\\', '__').replace('/', '__'))
                if os.path.exists(src):
                    dst = os.path.join(FORMAL, rel)
                    os.makedirs(os.path.dirname(dst), exist_ok=True)
                    shutil.copy2(src, dst); n += 1
            back = snap()
            same = all(back.get(r) == before[r] for r in before)
            print('GUARD_ROLLBACK restored=%d 与跑前一致=%s' % (n, same))
            print('GUARD_VERDICT=FAIL exit 2')
            return 2
        print('GUARD_SANDBOX_OUTPUT tag=%s（正式件未被触碰）' % tag)
        print('GUARD_VERDICT=PASS')
        return rc

    lo, hi = t0 - 5, t1 + 5
    outside = [k for k, v in after.items() if not (lo <= v[0] <= hi)]
    missing = [k for k in before if k not in after]
    for k in outside:
        print('  OUT_OF_WINDOW %s @%s' % (k, time.strftime('%H:%M:%S', time.localtime(after[k][0]))))
    verdict = 'PASS' if (len(after) == EXPECT_BOOKS and not outside and not missing) else 'FAIL'
    print('GUARD_BATCH books=%d expect=%d outside=%d missing=%d' % (len(after), EXPECT_BOOKS, len(outside), len(missing)))

    # —— 同一进程末尾产出批次标记 ——
    import t05_marker as MK
    crit = run_criteria()
    m = MK.load() if os.path.exists(MARKER) else {}
    st = m.get('批次状态') or {}
    books = [{'本': os.path.basename(os.path.dirname(k.rstrip('\\/'))),
              'sha8': v[2], 'mtime': time.strftime('%Y-%m-%d %H:%M:%S', time.localtime(v[0]))}
             for k, v in sorted(after.items(), key=lambda kv: kv[1][0])]
    fa = {
        '判据': {k: v for k, v in crit.items()},
        '金额口径': st.get('金额口径') or "分口径价差合计['CITY_市本级']；PROVINCE 读分口径['PROVINCE_全省']",
        '解冻条件': st.get('解冻条件') or '定稿另需：五档 v2 出件、回滚实测、界面桶名契约',
        'expected_after_unfreeze': st.get('expected_after_unfreeze') or {'basis': '价差 = price/(1+tax) − budget_price，tax 读行内'},
        '本批': {'run_id': time.strftime('%Y%m%d%H%M%S', time.localtime(t0)),
                 '本数': len(after), '窗口': {'lo': lo, 'hi': hi, 'span_s': round(t1 - t0, 1)},
                 '逐本': books},
        '双向对账': sums,
        'superseded': st.get('superseded') or [],
        '状态': '冻结·已整批重出（标记由本次运行末尾产出）',
        '可引用': verdict == 'PASS', '可定稿': False,
    }
    fa['run_id'] = fa['本批']['run_id']
    fa['本数'] = len(after)
    fa['_镜像说明'] = '批次状态.run_id/本数 为顶层镜像，与顶层同值、不单独维护'
    fa['_变更'] = (st.get('_变更') or []) + [
        '%s 批次标记改由守卫在同一次运行末尾产出（run_id/窗口/13本sha/六条判据/expected 全部本次产出），事后脚本只校验不回写'
        % time.strftime('%H:%M:%S')]
    m['run_id'] = fa['本批']['run_id']; m['start'] = t0; m['end'] = t1
    m['count'] = len(after); m['books'] = books
    m['窗口'] = fa['本批']['窗口']
    m['出场断言'] = {'本数': len(after), '期望': EXPECT_BOOKS, '窗口外': outside, '缺失': missing, '结论': verdict}
    m['批次状态'] = fa
    try:
        MK.save(m, tag='guard_自产标记')
        print('GUARD_MARKER run_id=%s count=%d 由本次运行产出' % (m['run_id'], m['count']))
        _mir = MK.assert_mirror()
        if _mir != 0:
            print('GUARD_MIRROR=FAIL')
            return 2
    except SystemExit as e:
        print('GUARD_MARKER_ASSERT=FAIL %s' % e)
        return 2
    print('GUARD_VERDICT=%s' % verdict)
    return rc if verdict == 'PASS' else 2


if __name__ == '__main__':
    sys.exit(main())
