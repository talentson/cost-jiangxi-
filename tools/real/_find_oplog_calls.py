# -*- coding: utf-8 -*-
for i, l in enumerate(open(r'tools\cli.py', encoding='utf-8').read().splitlines(), 1):
    if '_oplog(' in l or '_op_json(' in l or 'def revoke_edit' in l or 'def replay_edit' in l:
        print('%4d %s' % (i, l.rstrip()[:140]))
