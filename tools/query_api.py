# -*- coding: utf-8 -*-
"""只读查询接口（界面用，函数库版）。

库分工（只读，绝不写）：
  gld.sqlite      : 定额索引层（norm_item / material / std_conv_struct 规则内容 / mix_material /
                    material_alias / material_swap_pool / conv_* / table_registry）
  jiangxi_bq.db   : 清单层（bq_index / bq_item / bq_feature / bq_work / std2024_item / rpt_template / bq_rule）
  jiangxi.sqlite  : sjms 明文数值（price_sjms / consumption_sjms / rule_* / doc_chm*）

接口清单
  q_boq(code)                       按清单编码查（2013/2024/人防；含单位/规则/特征/工作内容/国标判定）
  q_norm(code=None, name=None, series=None, book=None, limit=20)
                                    按定额编号/名称查子目；附「可用换算候选」（无官方关联，只给候选+需人工确认）
  q_conversions(book, name_kw=None) 某册换算规则（按名称关键词过滤）
  q_material_family(name, limit=50) 按材料名查同族可替换成员 + 价格 + 族内序（含缺价标记）
  q_material_search(kw, limit=50)   材料名模糊查（含编码、书册）
  q_std2024(code)                   2024 国标抽取/判定（名称、单位判定、规则判定、页号）
  q_search(kw, limit=20)            跨库关键词检索（清单/定额/材料）
所有函数返回 dict/list[dict]，纯只读（sqlite3 以 mode=ro 打开）。
"""
import os
import sqlite3
from difflib import SequenceMatcher

GLD = r"D:\dsh\计价软件\out\gld.sqlite"
BQ = r"D:\dsh\计价软件\out\jiangxi_bq.db"
SJMS = r"D:\dsh\计价软件\out\jiangxi.sqlite"


def _conn(path):
    return sqlite3.connect('file:%s?mode=ro' % path.replace('\\', '/'), uri=True)


def _rows(cur):
    cols = [c[0] for c in cur.description]
    return [dict(zip(cols, r)) for r in cur.fetchall()]


def _norm(s):
    import re
    s = re.sub(r'\s+', '', s or '')
    return re.sub(r'[，。；：、（）()\[\]【】,.;:!?—“”"\'’]', '', s)


def q_boq(code, standard='2024'):
    """按清单编码查：清单名/单位/特征/工作内容/计算规则 + 2024 国标判定。
    返回 {code, libs: {...}, std2024: {...}}；找不到返回 None。"""
    out = {'code': code, 'libs': {}, 'std2024': None}
    con = _conn(BQ)
    try:
        for lib in ('2013', '2024', '人防2015'):
            r = con.execute('SELECT code,name,unit,rule,fee_trade FROM bq_item WHERE lib=? AND code=?',
                            (lib, code)).fetchone()
            if r:
                out['libs'][lib] = dict(code=r[0], name=r[1], unit=r[2], rule=r[3], fee_trade=r[4])
                feats = _rows(con.execute(
                    'SELECT feat_id,feat_name FROM bq_feature WHERE lib=? AND seq=(SELECT seq FROM bq_item WHERE lib=? AND code=?)',
                    (lib, lib, code)))
                works = _rows(con.execute(
                    'SELECT work_text FROM bq_work WHERE lib=? AND seq=(SELECT seq FROM bq_item WHERE lib=? AND code=?)',
                    (lib, lib, code)))
                out['libs'][lib]['features'] = [f['feat_name'] for f in feats]
                out['libs'][lib]['works'] = [w['work_text'] for w in works]
            else:
                ir = con.execute('SELECT name FROM bq_index WHERE lib=? AND code=?', (lib, code)).fetchone()
                if ir:
                    out['libs'][lib] = dict(code=code, name=ir[0], unit=None, rule=None, note='仅索引层')
        s = con.execute('SELECT * FROM std2024_item WHERE code=?', (code,)).fetchone()
        if s:
            out['std2024'] = dict(zip([c[0] for c in con.execute('SELECT * FROM std2024_item LIMIT 1').description], s))
    finally:
        con.close()
    return out if out['libs'] or out['std2024'] else None


def q_conversions(book_kw, name_kw=None, limit=50):
    """按书册名关键词取换算规则（std_conv_struct）。无子目关联，仅规则内容。"""
    con = _conn(GLD)
    try:
        sql = 'SELECT series,book,file,byte_off,base_name,conv_name,target,coef FROM std_conv_struct WHERE book LIKE ?'
        args = ['%' + book_kw + '%']
        if name_kw:
            sql += ' AND (conv_name LIKE ? OR base_name LIKE ?)'
            args += ['%' + name_kw + '%', '%' + name_kw + '%']
        sql += ' ORDER BY book,byte_off LIMIT ?'
        args.append(limit)
        return _rows(con.execute(sql, args))
    finally:
        con.close()


def q_norm(code=None, name=None, series=None, book=None, limit=20, with_conv_candidates=True):
    """按定额编号/名称查子目。返回 dict：items + conv_linked（精确关联，2026-11-09 起可用）+ conv_candidates。

    换算关联口径（01 文档 §26）：`标准换算数据.dat` 的 `索引ID`(sid) == 同册 `子目索引.Index` 的 `内部ID`，
    关联率 7,349/7,366 = 99.8%。`conv_linked` 即按 (series, book, rec_id) 精确取到的换算规则；
    `conv_candidates` 仅作兜底（名称相似，需人工确认）。"""
    con = _conn(GLD)
    try:
        base = 'SELECT series,book,rec_id,code,name,chapter_hex,guid,byte_off FROM norm_item WHERE 1=1'
        sql, args = base, []
        if code:
            sql += ' AND code = ?'; args.append(code)      # 精确优先（避免 1-21 命中 1-210/1-211）
        if name:
            sql += ' AND name LIKE ?'; args.append('%' + name + '%')
        if series:
            sql += ' AND series LIKE ?'; args.append('%' + series + '%')
        if book:
            sql += ' AND book LIKE ?'; args.append('%' + book + '%')
        sql += ' LIMIT ?'; args.append(limit)
        items = _rows(con.execute(sql, args))
        if code and not items:
            sql2, a2 = base + ' AND code LIKE ?', ['%' + code + '%']
            if series:
                sql2 += ' AND series LIKE ?'; a2.append('%' + series + '%')
            if book:
                sql2 += ' AND book LIKE ?'; a2.append('%' + book + '%')
            sql2 += ' LIMIT ?'; a2.append(limit)
            items = _rows(con.execute(sql2, a2))
        out = {'items': items, 'conv_linked': [], 'conv_candidates': []}
        if items:
            for it in items:
                it['conv_linked'] = _rows(con.execute(
                    'SELECT conv_base,conv_desc,target,coef,sub_id FROM conv_norm_link_v2 '
                    'WHERE series=? AND book=? AND sub_id=? AND linked=\'Y\'',
                    (it['series'], it['book'], it['rec_id'])))
            out['conv_linked'] = [dict(c, code=item['code'], norm_name=item['name'])
                                  for item in items for c in item['conv_linked']]
            out['conv_note'] = '换算↔子目按 sid(=子目内部ID) 精确关联，99.8%；空表示该子目无标准换算'
        if with_conv_candidates and items and not out['conv_linked']:
            it = items[0]
            cv = _rows(con.execute(
                'SELECT byte_off,conv_name,target,coef FROM std_conv_struct WHERE book=? '
                'ORDER BY byte_off LIMIT 400', (it['book'],)))
            scored = []
            for c in cv:
                s = SequenceMatcher(None, _norm(it['name']), _norm(c['conv_name'])).ratio()
                if s >= 0.18:
                    c['score'] = round(s, 3)
                    c['need_manual'] = True
                    scored.append(c)
            scored.sort(key=lambda x: -x['score'])
            out['conv_candidates'] = scored[:10]
        return out
    finally:
        con.close()


def q_material_family(name, limit=50):
    """按材料名查同族可替换成员（material_swap_pool 优先，退回 material_alias）。
    返回 {family, members:[{code,name,grade,spec,book,price,price_unit,price_source,price_status,rank}], no_price}."""
    con = _conn(GLD)
    try:
        members = _rows(con.execute(
            'SELECT family,member_code,member_name,grade,spec,series,book,price,price_unit,'
            'price_source,price_status,rank_in_family FROM material_swap_pool '
            'WHERE family=? ORDER BY rank_in_family LIMIT ?', (name, limit)))
        if members:
            return {'family': name, 'members': members,
                    'no_price': sum(1 for m in members if m['price'] is None)}
        alias = _rows(con.execute('SELECT name,n_codes,codes,rule FROM material_alias WHERE name=?', (name,)))
        if alias:
            return {'family': name, 'alias': alias[0], 'members': [], 'no_price': None}
        return None
    finally:
        con.close()


def q_material_search(kw, limit=50):
    """材料名模糊查（material 表）。"""
    con = _conn(GLD)
    try:
        return _rows(con.execute(
            'SELECT series,book,code,name,tail4,byte_off FROM material WHERE name LIKE ? LIMIT ?',
            ('%' + kw + '%', limit)))
    finally:
        con.close()


def q_std2024(code=None, page=None, limit=20):
    """2024 国标抽取与判定（std2024_item）。code 精确或 page 过滤。"""
    con = _conn(BQ)
    try:
        if code:
            return _rows(con.execute('SELECT * FROM std2024_item WHERE code=?', (code,)))
        if page:
            return _rows(con.execute('SELECT * FROM std2024_item WHERE page=? LIMIT ?', (page, limit)))
        return _rows(con.execute('SELECT * FROM std2024_item LIMIT ?', (limit,)))
    finally:
        con.close()


def q_search(kw, limit=20):
    """跨库关键词检索：清单（编码/名称）、定额（名称）、材料（名称）。"""
    out = {'boq': [], 'norm': [], 'material': []}
    con = _conn(BQ)
    try:
        out['boq'] = _rows(con.execute(
            "SELECT lib,code,name FROM bq_index WHERE name LIKE ? OR code LIKE ? LIMIT ?",
            ('%' + kw + '%', '%' + kw + '%', limit)))
    finally:
        con.close()
    con = _conn(GLD)
    try:
        out['norm'] = _rows(con.execute(
            'SELECT series,book,code,name FROM norm_item WHERE name LIKE ? OR code LIKE ? LIMIT ?',
            ('%' + kw + '%', '%' + kw + '%', limit)))
        out['material'] = _rows(con.execute(
            'SELECT book,code,name FROM material WHERE name LIKE ? LIMIT ?', ('%' + kw + '%', limit)))
    finally:
        con.close()
    return out


if __name__ == '__main__':
    import json
    demo = {
        'q_boq(010101001)': q_boq('010101001'),
        'q_std2024(010101003)': q_std2024('010101003'),
        'q_norm(1-1, 2017房建)': q_norm(code='1-1', book='房屋建筑与装饰', limit=3),
        'q_material_family(商品砼)': q_material_family('商品砼', limit=3),
        'q_material_search(砂浆)': q_material_search('砂浆', limit=3),
        'q_conversions(房屋建筑与装饰, 土方)': q_conversions('房屋建筑与装饰', '挖', limit=3),
        'q_search(平整场地)': q_search('平整场地', limit=3),
    }
    for k, v in demo.items():
        print('==', k)
        print(json.dumps(v, ensure_ascii=False, default=str)[:700])
