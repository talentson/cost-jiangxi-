# -*- coding: utf-8 -*-
"""回滚能力实测（不碰正式件）：在临时根上真跑守卫三种场景。
  场景1 沙箱模式 + 假生成器偷偷改 1 本 → 应 FORMAL_TOUCHED + ROLLBACK 与跑前一致 + exit 2
  场景2 批次模式 + 假生成器只改 1 本      → 应 outside=12 FAIL exit 2
  场景3 批次模式 + 假生成器改全部 13 本   → 应 PASS，标记由本次运行自产（写到临时标记）
"""
import os, sys, glob, json, shutil, subprocess, hashlib, time

B = r'D:\dsh\计价软件'
ROOT = os.path.join(B, r'out\_变体\_回滚验证')
FAKEDIR = os.path.join(B, r'out\_变体\_假生成器')
FORMAL = os.path.join(ROOT, 'formal')
MARKER = os.path.join(ROOT, '标记_测试.json')
GUARD = os.path.join(B, r'tools\real\run_t05_guarded.py')
PY = sys.executable

def sha(p):
    return hashlib.sha256(open(p, 'rb').read()).hexdigest()[:8].upper()

def build_root():
    if os.path.isdir(ROOT):
        shutil.rmtree(ROOT)
    src = glob.glob(os.path.join(B, r'out\projects\real\白改黑-*\out\表-05_*.json'))
    n = 0
    for f in src:
        book = os.path.basename(os.path.dirname(os.path.dirname(f)))
        dst = os.path.join(FORMAL, book, 'out', os.path.basename(f))
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        shutil.copy2(f, dst); n += 1
    print('临时根就绪：%d 本 → %s' % (n, FORMAL))
    return n

def fake_gen(touch_n, tag='偷写'):
    """假生成器：把功能等价于 --tag 泄漏——直接写正式根。"""
    os.makedirs(FAKEDIR, exist_ok=True)
    p = os.path.join(FAKEDIR, 'fake_gen_%d.py' % touch_n)
    open(p, 'w', encoding='utf-8').write(
        '# -*- coding: utf-8 -*-\n'
        'import glob, os, sys, time\n'
        'root = os.environ["JXJIA_T05_FORMAL"]\n'
        'fs = sorted(glob.glob(os.path.join(root, "**", "表-05_*.json"), recursive=True))\n'
        'for f in fs[:%d]:\n'
        '    open(f, "a", encoding="utf-8").write(" ")\n'
        '    os.utime(f, None)\n'
        'print("FAKE_GEN touched", %d)\n' % (touch_n, touch_n))
    return p

def run(mode, gen, extra_env=None):
    env = dict(os.environ)
    env['JXJIA_T05_FORMAL'] = FORMAL
    env['JXJIA_T05_MARKER'] = MARKER
    env['JXJIA_T05_GEN'] = gen
    env['PYTHONUTF8'] = '1'
    if extra_env: env.update(extra_env)
    cmd = [PY, GUARD] + mode + ['--', '--stub']
    r = subprocess.run(cmd, cwd=B, capture_output=True, text=True, encoding='utf-8', errors='ignore', env=env)
    return r.returncode, (r.stdout or '') + (r.stderr or '')

results = []
print('=== 场景 1：沙箱模式，假生成器偷改 1 本 ===')
build_root()
g1 = fake_gen(1)
before = {p: sha(p) for p in glob.glob(os.path.join(FORMAL, '**', '表-05_*.json'), recursive=True)}
rc, out = run(['--tag', '回滚验证'], g1)
after = {p: sha(p) for p in glob.glob(os.path.join(FORMAL, '**', '表-05_*.json'), recursive=True)}
same = before == after
for line in out.splitlines():
    if 'GUARD_' in line or 'FORMAL_' in line: print('  ' + line.strip())
print('  退出码=%d ｜ 13 本 sha 与跑前完全一致=%s' % (rc, same))
results.append(('场景1 沙箱回滚', rc == 2 and same and 'ROLLBACK' in out and '一致=True' in out))

print('\n=== 场景 2：批次模式，假生成器只改 1 本（应判混批） ===')
build_root()
g2 = fake_gen(1)
rc, out = run(['--batch'], g2)
for line in out.splitlines():
    if 'GUARD_' in line or 'OUT_OF_WINDOW' in line: print('  ' + line.strip())
print('  退出码=%d' % rc)
results.append(('场景2 混批判失败', rc == 2 and 'GUARD_VERDICT=FAIL' in out))

print('\n=== 场景 3：批次模式，假生成器改全部 13 本（应 PASS 并自产标记） ===')
build_root()
g3 = fake_gen(13)
if os.path.exists(MARKER): os.remove(MARKER)
rc, out = run(['--batch'], g3)
for line in out.splitlines():
    if 'GUARD_' in line: print('  ' + line.strip())
mk_ok = os.path.exists(MARKER)
print('  退出码=%d ｜ 标记文件已由本次运行写出=%s' % (rc, mk_ok))
if mk_ok:
    m = json.load(open(MARKER, encoding='utf-8'))
    st = m['批次状态']
    print('  标记 run_id=%s 本数=%s 判据键数=%s 十键断言=%s'
          % (m.get('run_id'), m.get('count'), len(st.get('判据') or {}), 'PASS' if all(k in st for k in
            ('判据','金额口径','解冻条件','expected_after_unfreeze','本批','双向对账','superseded')) else 'FAIL'))
results.append(('场景3 批次自产标记', rc == 0 and mk_ok and 'GUARD_VERDICT=PASS' in out))

print('\n=== 汇总 ===')
for name, ok in results:
    print('  %-16s %s' % (name, 'PASS' if ok else 'FAIL'))
allok = all(ok for _, ok in results)
print('回滚能力实测 =', 'PASS（真跑，非 smoke）' if allok else 'FAIL')
open(os.path.join(ROOT, '验证结论.txt'), 'w', encoding='utf-8').write(
    '\n'.join('%s %s' % (n, 'PASS' if o else 'FAIL') for n, o in results) + '\n回滚能力实测 = %s\n' % ('PASS' if allok else 'FAIL'))
sys.exit(0 if allok else 2)
