# -*- coding: utf-8 -*-
"""清理表-12 表尾说明伪行：other_item 里 seq 以「注」开头或含「此处不汇总」的行。
用法：
  python 170_clean_t12_note.py            # 只报告（dry-run）
  python 170_clean_t12_note.py --apply    # 实删并打印前后条数
说明：伪行由 tools\\real\\build_real_dataset.py 的 parse_t12 误收（已在源码加过滤），
     历史库需单独清，否则重导前的旧库仍带伪行、导出会拼出「QT-注：…」。"""
import sqlite3, os, sys, json

ROOT = r'D:\dsh\计价软件\out\projects\real'
APPLY = '--apply' in sys.argv
BAD_SQL = ("select id, seq, ifnull(name,''), ifnull(amount,'') from other_item "
           "where seq like '%注%' or seq like '%不汇总%' or ifnull(name,'')='' and ifnull(amount,'') is null")
report = []
for dn in sorted(os.listdir(ROOT)):
    db = os.path.join(ROOT, dn, 'project.db')
    if not os.path.exists(db):
        continue
    con = sqlite3.connect(db)
    try:
        tabs = [r[0] for r in con.execute("select name from sqlite_master where type='table'")]
        if 'other_item' not in tabs:
            print('%-14s 无 other_item 表（跳过）  表数 %d' % (dn, len(tabs)))
            report.append(dict(project=dn, skipped='no other_item'))
            continue
        n0 = con.execute('select count(*) from other_item').fetchone()[0]
        bad = con.execute(BAD_SQL).fetchall()
        if APPLY and bad:
            con.execute("delete from other_item where seq like '%注%' or seq like '%不汇总%'")
            con.commit()
            n1 = con.execute('select count(*) from other_item').fetchone()[0]
        else:
            n1 = n0
        # 剩余行是否还有超过 20 字符的 seq（schema maxLength=20 的隐性风险）
        longseq = con.execute('select id, seq, length(seq) from other_item where length(seq)>20').fetchall()
        report.append(dict(project=dn, before=n0, after=n1, removed=n0 - n1,
                           bad=[list(x) for x in bad], longseq=[list(x) for x in longseq]))
        print('%-14s 行 %d → %d（删 %d）  伪行 %d  超20字符seq %d' %
              (dn, n0, n1, n0 - n1, len(bad), len(longseq)))
        for b in bad[:3]:
            print('    bad id=%s seq=%r' % (b[0], b[1][:50]))
        for l in longseq[:3]:
            print('    long id=%s len=%s seq=%r' % (l[0], l[2], l[1][:50]))
    finally:
        con.close()

out = r'D:\dsh\计价软件\out\qa\清理_t12伪行_结果.json'
os.makedirs(os.path.dirname(out), exist_ok=True)
json.dump(report, open(out, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
print('\n%s -> %s' % ('已实删' if APPLY else 'dry-run（加 --apply 实删）', out))
