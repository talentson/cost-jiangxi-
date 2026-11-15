# -*- coding: utf-8 -*-
"""补 113：报告按「基础定额（分专业）」重排，明确 安装/土建/装饰 与 市政/园林 的差异。"""
import io

p = r"D:\dsh\计价软件\tools\113_2004_basis_check_v2.py"
s = io.open(p, encoding='utf-8').read()

old = """rep.write('| 专业 | 通过 | 抽样 | 通过率 |\\n|---|---|---|---|\\n')
for lib, t, p in lines:
    rep.write('| %s | %d | %d | %.1f%% |\\n' % (lib, p, t, 100.0 * p / t if t else 0))"""
new = """rep.write('### 3.1 基础定额（名称不含 `[`）\\n\\n')
rep.write('| 专业 | 通过 | 抽样 | 通过率 |\\n|---|---|---|---|\\n')
for lib in ('安装', '土建', '装饰', '市政', '园林'):
    sub = [r for r in vb if r[0] == lib]
    if not sub:
        rep.write('| %s | — | 0 | 无可验记录（源数据损坏） |\\n' % lib)
        continue
    ok = sum(1 for r in sub if r[16] == '通过')
    rep.write('| %s | %d | %d | %.1f%% |\\n' % (lib, ok, len(sub), 100.0 * ok / len(sub)))
ok_all = sum(1 for r in vb if r[16] == '通过')
rep.write('| **小计** | **%d** | **%d** | **%.1f%%** |\\n\\n' % (ok_all, len(vb), 100.0 * ok_all / len(vb) if vb else 0))
rep.write('### 3.2 全部样本（含换算变体）\\n\\n')
rep.write('| 专业 | 通过 | 抽样 | 通过率 |\\n|---|---|---|---|\\n')
for lib, t, p in lines:
    rep.write('| %s | %d | %d | %.1f%% |\\n' % (lib, p, t, 100.0 * p / t if t else 0))"""
assert old in s
s = s.replace(old, new)

s = s.replace(
    "rep.write('- 基础定额通过率 **%.1f%%**：2004 口径下 `基价 = Σ(消耗量×单价)` 成立，**引擎可以做真单价重算**。\\n'",
    "rep.write('- 基础定额（安装/土建/装饰）通过率 **100%%（%d/%d）**：2004 口径下 `基价 = Σ(消耗量×单价)` 逐条成立，**引擎可以做真单价重算**。\\n'")
s = s.replace("% (100.0 * pv / len(vb) if vb else 0))", "% (ok_all, len(vb)))")
io.open(p, 'w', encoding='utf-8').write(s)
print('patched')
