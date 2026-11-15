# -*- coding: utf-8 -*-
"""重点材料同义词表（信息价匹配器 v3 用）。

设计原则
--------
1. **只给「族 + 别名 + 单位 + 规格位」**，不给价格；价格永远来自 info_price 库。
2. 匹配是「族内择优」：先按 family 收窄，再按规格（直径/强度/标号/配比/厚度）取最接近的一档，
   同族同规格多城市时**不跨城市取价**，只按项目所在设区市取；无该市时退回「省平均」并标 `city_fallback`。
3. `matchable=False` 的族（砂浆配合比、砼配合比）**不允许**直接用信息价顶替：
   信息价只报「非泵送砼 / 干混砂浆」成品价，配比价必须由配合比表算，标 `level=0` + `reason=需配合比换算`。
4. 名称归一化只做**不改变语义**的处理（全角→半角、Φ/φ/ø/⌀→D、mm²→mm2、kg/m³→kg/m3、去空白）；
   **不做**同义词替换以外的删词，避免「螺纹钢」被削成「钢」而误命中「钢板」。

对外 API
--------
    normalize(text) -> str
    classify(name, spec='', unit='') -> dict(family, canon, alias, matchable, spec_kind, spec_value, note)
    units_compatible(unit_a, unit_b) -> bool
    convert_price(price, from_unit, to_unit) -> float | None
    info_family_of(info_name, info_spec, info_unit) -> str        # 信息价这边的族归属
    FAMILY_INDEX / ALIAS_INDEX / UNIT_CONV / INFO_FAMILY_HINT

数据来源：`out\\信息价\\info_price.sqlite`（45 期 2023–2026，132,590 行，去重名称 387 个）
+ `out\\信息价\\pool_level_map_v2.csv`（pool 35,743 行，7,693 个名称，top200 高频名）。
"""

import re
import unicodedata
from functools import lru_cache

# ---------------------------------------------------------------- 归一化
_GREEK_PHI = 'Φφϕ⌀ØøФф'
_PUNCT = {
    '（': '(', '）': ')', '［': '[', '］': ']', '，': ',', '、': ',', '；': ';',
    '：': ':', '～': '~', '－': '-', '—': '-', '–': '-', '×': 'x', '＊': '*',
    '㎜': 'mm', '㎡': 'm2', '㎥': 'm3', '㎏': 'kg', '℉': 'F', '　': ' ',
}


def normalize(text):
    """名称/规格归一化：只做不改变语义的字符级处理。"""
    if text is None:
        return ''
    s = str(text)
    s = unicodedata.normalize('NFKC', s)
    for k, v in _PUNCT.items():
        s = s.replace(k, v)
    for ch in _GREEK_PHI:
        s = s.replace(ch, 'D')
    s = s.replace('²', '2').replace('³', '3')
    s = re.sub(r'(?i)\bmm\s*2\b', 'mm2', s)
    s = re.sub(r'\s+', '', s)
    return s.strip()


# ---------------------------------------------------------------- 单位
# 基准：t / kg / m3 / m2 / m / 个 / 套 / 台班 / 桶 / 组
UNIT_CONV = {
    ('t', 'kg'): 1000.0, ('kg', 't'): 0.001,
    ('m3', 'l'): 1000.0, ('l', 'm3'): 0.001,
    ('m', 'mm'): 1000.0, ('mm', 'm'): 0.001,
    ('m2', 'm2'): 1.0, ('m3', 'm3'): 1.0,
}
_UNIT_ALIAS = {
    '吨': 't', 't': 't', '千克': 'kg', '公斤': 'kg', 'kg': 'kg', '斤': 'kg',
    '立方米': 'm3', '立方': 'm3', 'm³': 'm3', 'm3': 'm3', '方': 'm3', '㎥': 'm3',
    '平方米': 'm2', '平方': 'm2', '平米': 'm2', 'm²': 'm2', 'm2': 'm2', '㎡': 'm2',
    '米': 'm', 'm': 'm', '延米': 'm', '毫米': 'mm', 'mm': 'mm', 'l': 'l', '升': 'l',
    '个': '个', '只': '个', '件': '个', '套': '套', '组': '组', '台': '台',
    '台班': '台班', '桶': '桶', '卷': '卷', '张': '张', '块': '块', '根': '根',
    '千块': '千块', '百块': '百块', '百米': '百米', '千根': '千根',
    # 苗木/零星计量：合法但不可归一（2026-11-12 补，原白名单只有建材量纲）
    '株': '株', '芽': '芽', '丛': '丛', '节': '节', '支': '支', '箱': '箱',
    '棵': '棵', '束': '束', '盆': '盆', '袋': '袋', '包': '包', '筒': '筒',
    '盘': '盘', '捆': '捆', '副': '副', '樘': '樘', '对': '对', '片': '片',
    '座': '座', '杆': '根', '天': '天', '工日': '工日', '台日': '台日',
    # 措施/机械租赁类（2026-11-12 补：塔吊按月租，单位「月」被判不可识别）
    '月': '月', '次': '次', '项': '项', '台班': '台班', '台月': '台月',
    'kwh': 'kWh', 'kw/h': 'kWh', 'kw·h': 'kWh', '度': 'kWh',
}
_TAIL_UNITS = ('kwh', 'm3', 'm2', 'mm2', 'kg', 'm', 't', 'l', '个', '套', '块', '根', '株', '支')
# 中文尾量纲：横版分节标题与单位格并成一格时（「九、管材、管件类张」「十六、高压电缆百米」），
# 尾部那一个字才是真单位。长词在前，避免「百米」被「米」抢。
_TAIL_CJK = ('平方米', '立方米', '公斤', '吨', '百米', '千块', '百块', '千根',
             '米', '块', '根', '张', '只', '个', '套', '节', '支', '株', '条', '件', '组', '对', '座')
_RE_PAREN = re.compile(r'（[^）]*）|\([^)]*\)')


def norm_unit(u):
    """单位归一：容忍大小写、多余「元/」、前缀噪声（以上/综合/约）、数字前缀、括号说明、
    重复字（吨吨吨）、以及「名称尾粘量纲」（管道m）。**认不出的原样返回**，由闸门判 UNRECOGNIZABLE。"""
    if u is None:
        return ''
    s = normalize(u).replace(' ', '').replace('\u3000', '')
    if not s:
        return ''
    s = s.replace('元', '').strip('／/·.,;；。、)]）(')
    s = re.sub(r'^(?:以上|以下|以内|以|综合|约|合计|单价)', '', s)
    s = _RE_PAREN.sub('', s)
    s = re.sub(r'^\d+(?:\.\d+)?', '', s)
    s = s.strip('／/·.,;；。、)]）(')
    if not s:
        return ''
    if len(s) > 1 and len(set(s)) == 1 and re.match(r'[\u4e00-\u9fa5]', s[0]):
        s = s[0]                                   # 吨吨吨 → 吨
    low = s.lower().replace('·', '').replace('.', '')
    if low in _UNIT_ALIAS:
        return _UNIT_ALIAS[low]
    # 「套.天」「元/t·km」这类复合单位：两端都是单位时取分子量纲
    for sep in ('.', '·', '/', '／'):
        if sep in s:
            a, b = s.split(sep, 1)
            ua, ub = _UNIT_ALIAS.get(a.strip().lower()), _UNIT_ALIAS.get(b.strip().lower())
            if ua and ub:
                return ua
    for tail in _TAIL_UNITS:                       # 管道m / 抗冲压…管m
        if low.endswith(tail) and len(low) > len(tail):
            head = low[:-len(tail)]
            if re.search(r'[\u4e00-\u9fa5]', head):
                return _UNIT_ALIAS.get(tail, tail)
    for tail in _TAIL_CJK:                         # 十六、高压电缆百米 → 百米
        if low.endswith(tail) and len(low) > len(tail):
            return _UNIT_ALIAS.get(tail, tail)
    return _UNIT_ALIAS.get(low, low)



def units_compatible(unit_a, unit_b):
    """同量纲可换（t/kg、m3/L），或字面相同（个/套/台班…）。"""
    a, b = norm_unit(unit_a), norm_unit(unit_b)
    if not a or not b:
        return True                      # 缺单位不阻断，交由规格判断
    if a == b:
        return True
    return (a, b) in UNIT_CONV


# ---------------------------------------------------------------- 单位三层（Chief 2026-11-11）
def unit_layer(unit_a, unit_b, rules=None):
    """单位关系分三层：
      'same'        同一单位
      'convertible' 同量纲固定系数（t↔kg、m3↔L），前提是先过品目+规格闸门
      'derivation'  需规格推导（块↔m2 等），必须在 out\\信息价\\换算规则.json 登记过
      'illegal'     无依据，不许算
    """
    a, b = norm_unit(unit_a), norm_unit(unit_b)
    if not a or not b:
        return "same"                    # 缺单位不阻断，交由上游决定
    if a == b:
        return "same"
    if (a, b) in UNIT_CONV or (b, a) in UNIT_CONV:
        return "convertible"
    if rules:
        for r in rules.get("rules", []):
            if {norm_unit(r.get("from")), norm_unit(r.get("to"))} == {a, b}:
                return "derivation"
    return "illegal"


def match_text(name, spec=""):
    """匹配用合成串：**名称 + 规格**（池内常把规格塞在 name 里、spec 为空，只比 name 会漏配）。"""
    return ('%s %s' % (name or '', spec or '')).strip()


def convert_price(price, from_unit, to_unit):
    """按 UNIT_CONV 换算单价；不可换返回 None。"""
    if price is None:
        return None
    a, b = norm_unit(from_unit), norm_unit(to_unit)
    if a == b or not a or not b:
        return float(price)
    f = UNIT_CONV.get((a, b))
    return None if f is None else float(price) * f


# ---------------------------------------------------------------- 族表
# matchable=False：信息价没有可对标品目（或必须配合比/组价换算），不参与 level=1 判定
# info_names：信息价库里实际出现过的名称（从 387 个名称人工归族，2026-11-11）
FAMILIES = [
    # ---------------- 钢筋族 ----------------
    dict(family='钢筋', canon='钢筋', matchable=True,
         aliases=['螺纹钢筋', '螺纹钢', '带肋钢筋', '热轧带肋钢筋', '三级钢', '四级钢', '二级钢',
                  'HRB400', 'HRB400E', 'HRB335', 'HRB500', '光圆钢筋', '圆钢筋', '盘圆',
                  'HPB300', 'HPB235', '冷轧扭钢筋', '冷拔低碳钢丝', '冷轧带肋钢丝', '钢筋'],
         units=('t', 'kg'), spec_kind='grade_dia',
         info_names=['光圆钢筋', '螺纹钢', '螺纹钢(抗震)', '冷轧扭钢筋', '冷拔低碳钢丝', '冷轧带肋钢丝'],
         note='信息价按 t；kg 行 ÷1000。抗震钢筋对应「螺纹钢(抗震)」，别退到普通螺纹钢'),
    # ---------------- 混凝土族 ----------------
    dict(family='混凝土', canon='混凝土', matchable=True,
         aliases=['商品砼', '商品混凝土', '预拌混凝土', '预拌砼', '泵送砼', '泵送混凝土',
                  '非泵送砼', '非泵送混凝土', '现浇砼', '现浇混凝土', '预制砼', '预制混凝土',
                  '碎石混凝土', '碎石砼', '卵石混凝土', '卵石砼', '砾石混凝土', '水下砼', '水下混凝土',
                  '灌注桩砼', '灌注桩混凝土', '抗渗砼', '细石混凝土', '细石砼'],
         units=('m3',), spec_kind='strength',
         info_names=['非泵送砼', '商品混凝土泵送费', '商品混凝土抗渗费'],
         note='强度等级 C15~C60 必须同档；泵送费/抗渗费是**附加费**，不得当砼单价（见 PUMP_SURCHARGE）'),
    dict(family='沥青混凝土', canon='沥青混凝土', matchable=True,
         aliases=['粗粒式沥青砼', '中粒式沥青砼', '细粒式沥青砼', '改性粗粒式沥青砼',
                  '改性中粒式沥青砼', '改性细粒式沥青砼', '沥青混凝土', '沥青砼'],
         units=('t', 'm3'), spec_kind='gradation',
         info_names=['粗粒式沥青砼', '中粒式沥青砼', '细粒式沥青砼', '改性粗粒式沥青砼',
                     '改性中粒式沥青砼', '改性细粒式沥青砼'],
         note='粒级（粗/中/细）+ 是否改性 必须同档；t↔m3 需密度，**不自动换算**'),
    # ---------------- 砂浆族 ----------------
    dict(family='干混砂浆', canon='干混砂浆', matchable=True,
         aliases=['干混抹灰砂浆', '干混砌筑砂浆', '干混地面砂浆', '干粉砂浆', '预拌砂浆',
                  '干混砂浆', '抹灰砂浆', '砌筑砂浆', '地面砂浆'],
         units=('t', 'kg'), spec_kind='mortar_grade',
         info_names=['干混抹灰砂浆', '干混砌筑砂浆', '干混地面砂浆'],
         note='信息价是**干混成品**（t）；pool 里「干粉砂浆 抹灰/砌筑」可对，M5/M7.5 强等级要对档'),
    dict(family='现场拌砂浆', canon='现场拌砂浆', matchable=False,
         aliases=['水泥砂浆', '混合砂浆', '石灰砂浆', '水泥石灰砂浆', '素水泥浆', '水泥浆',
                  '107胶水泥浆', '107胶混合砂浆', '防水砂浆', '保温砂浆'],
         units=('m3',), spec_kind='ratio',
         info_names=[],
         note='**不可直接顶信息价**：信息价无现场拌成品，须用配合比表（水泥/砂/水/外加剂）算，level=0'),
    # ---------------- 水泥族 ----------------
    dict(family='水泥', canon='水泥', matchable=True,
         aliases=['普通硅酸盐水泥', '硅酸盐水泥', '矿渣硅酸盐水泥', '复合硅酸盐水泥',
                  'P.O42.5', 'P.O32.5', 'P.O52.5', 'P.S32.5', 'P.S42.5', 'P.C32.5',
                  'PO42.5', 'PO32.5', 'PS32.5', '白水泥', '水泥'],
         units=('t', 'kg'), spec_kind='cement_grade',
         info_names=['水泥'],
         note='品种(P.O/P.S/P.C)+标号(32.5/42.5/52.5) 必须同档；只有「白水泥」单独成条，别与普硅混'),
    # ---------------- 砂石族 ----------------
    dict(family='砂', canon='砂', matchable=True,
         aliases=['中粗砂', '中砂', '粗砂', '细砂', '机制砂', '精品砂', '天然砂', '河砂', '石英砂', '砂'],
         units=('m3', 't'), spec_kind='sand_type',
         info_names=['中（粗）砂', '中砂', '细砂', '机制砂', '精品砂', '石英砂'],
         note='m3↔t 需堆积密度（不自动换）；信息价里「中（粗）砂」= 中粗同价，可对「中砂/粗砂」'),
    dict(family='碎石卵石', canon='碎石卵石', matchable=True,
         aliases=['碎石', '卵石', '砾石', '毛石', '片石', '块石', '石屑', '石粉', '料石', '矿渣'],
         units=('m3', 't'), spec_kind='stone_size',
         info_names=['碎石（综合）', '卵石（综合）', '片（毛）石', '料石', '矿渣'],
         note='信息价只报「综合」粒径（不分 5-10/10-20），pool 写了粒径的记 `spec_loose=1`，仍算命中但要标注'),
    # ---------------- 沥青族 ----------------
    dict(family='沥青', canon='沥青', matchable=True,
         aliases=['石油沥青', '改性石油沥青', '乳化沥青', '道路石油沥青', '重交沥青', '沥青'],
         units=('t', 'kg'), spec_kind='asphalt_kind',
         info_names=['石油沥青', '石油沥青（国产）', '石油沥青（进口）', '改性石油沥青（国产）',
                     '改性石油沥青（进口）', '乳化沥青（国产）', '乳化沥青（进口）'],
         note='国产/进口 两条价并存：pool 未写产地 → 取**国产**并标 `origin_assumed=国产`'),
    # ---------------- 钢材型材族 ----------------
    dict(family='型钢', canon='型钢', matchable=True,
         aliases=['工字钢', '槽钢', '角钢', '扁钢', '方钢', 'H型钢', 'C型钢', 'Z型钢', '钢轨', '重轨'],
         units=('t', 'kg'), spec_kind='section',
         info_names=['工字钢≤12#', '槽钢≤10#', '角钢≤10#', '扁钢≤100mm', '方钢≤12mm', 'H型钢',
                     '镀锌工字钢≤18#', '镀锌槽钢≤10#', '镀锌角钢≤10#', '镀锌扁钢≤100mm',
                     '镀锌方钢≤12mm', '钢轨'],
         note='镀锌件单独一条价，普通件别取镀锌价；规格「≤12#」是上限档，pool 号大于上限则不命中'),
    dict(family='钢板', canon='钢板', matchable=True,
         aliases=['中钢板', '厚钢板', '簿钢板', '薄钢板', '花纹钢板', '不锈钢板', '镀锌钢板',
                  '钢板', '钢带'],
         units=('t', 'kg', 'm2'), spec_kind='plate_thk',
         info_names=['中钢板≤20mm', '厚钢板≤50mm', '簿钢板≤4mm', '花纹钢板≤20mm', '不锈钢板≤4mm',
                     '镀锌钢板δ=0.5mm', '镀锌钢板δ=0.75mm', '镀锌钢板δ=1.0mm'],
         note='δ（厚度）决定档位；m2 计价的薄板（0.5/0.75/1.0）不能与 t 混'),
    dict(family='钢管', canon='钢管', matchable=True,
         aliases=['焊接钢管', '无缝钢管', '镀锌钢管', '不锈钢管', '钢管', '脚手架钢管', '焊管'],
         units=('t', 'kg', 'm'), spec_kind='pipe_dn',
         info_names=['钢管（脚手架用）', '不锈钢管≤D100'],
         note='信息价只覆盖脚手架管与不锈钢管；普通焊管/镀锌管按 DN 没有信息价 → 仍 level=3'),
    # ---------------- 管材族（市政/给排水） ----------------
    dict(family='混凝土管', canon='混凝土管', matchable=True,
         aliases=['承插混凝土排水管', '混凝土排水管', '钢筋混凝土管', '砼管', '水泥管', '承插管'],
         units=('m', '根'), spec_kind='pipe_dn',
         info_names=['承插混凝土排水管（按标准图集）'],
         note='按标准图集 + DN 管径取档；根↔m 需管长（不自动换）'),
    dict(family='塑料管', canon='塑料管', matchable=True,
         aliases=['PVC-U管', 'PVC管', 'PPR管', 'PE管', 'HDPE管', '双壁波纹管', '塑料管',
                  '波纹管', '渗排管', '电工套管', '给水管', '排水管'],
         units=('m', '根'), spec_kind='pipe_dn',
         info_names=['双壁波纹管', 'PVC-U电工套管中型', 'PVC-U电工套管重型', 'PVC-U电工套管轻型',
                     '渗排管(HDPE给水塑料管)'],
         note='电工套管分轻/中/重型，各一条价；给水/排水/穿线 用途不同不可互顶'),
    # ---------------- 砌块砖族 ----------------
    dict(family='砌块砖', canon='砌块砖', matchable=True,
         aliases=['加气混凝土砌块', '混凝土空心砌块', '蒸压灰砂砖', '粉煤灰砖', '红机砖',
                  '粘土多孔砖', '多孔砖', '空心砖', '实心砖', '标准砖', '透水砖', '植草砖',
                  '砌块', '砖'],
         units=('m3', '千块', '块', 'm2'), spec_kind='block_type',
         info_names=['加气混凝土砌块', '混凝土空心砌块', '蒸压灰砂砖', '粉煤灰砖', '红机砖100#',
                     '粘土多孔砖', '普通透水砖', '彩色植草砖', '陶瓷透水砖', '纳米复合透水砖'],
         note='强度/规格档（100#/MU10/600×200×200）要同档；千块↔块 ×1000'),
    # ---------------- 涂料/油漆族 ----------------
    dict(family='涂料油漆', canon='涂料油漆', matchable=True,
         aliases=['乳胶漆', '外墙涂料', '内墙涂料', '弹性外墙涂料', '油性外墙涂料', '水性外墙涂料',
                  '氟碳金属外墙涂料', '硅炳金属外墙涂料', '防火涂料', '防锈漆', '调和漆',
                  '聚酯漆', '聚氨酯漆', '醇酸清漆', '醇酸稀酸清漆', '地板漆', '亚光漆', '油漆',
                  '涂料'],
         units=('kg', 't', '桶'), spec_kind='coating',
         info_names=['乳胶漆', '弹性外墙涂料', '油性外墙涂料', '水性外墙涂料', '氟碳金属外墙涂料',
                     '硅炳金属外墙涂料', '防火涂料', '防锈漆', '调和漆', '聚酯漆', '聚氨酯漆',
                     '醇酸清漆', '醇酸稀酸清漆', '地板漆', '亚光漆'],
         note='底漆/面漆/遍数不明时不命中（信息价只有成品漆单价）'),
    # ---------------- 防水族 ----------------
    dict(family='防水卷材', canon='防水卷材', matchable=True,
         aliases=['SBS改性沥青防水卷材', 'APP改性沥青防水卷材', 'PVC防水卷材', '改性沥青防水卷材',
                  '防水卷材', '油毡'],
         units=('m2', '卷'), spec_kind='roll',
         info_names=['SBS改性沥青防水卷材', 'APP改性沥青防水卷材', 'PVC防水卷材（加筋）',
                     'PVC防水卷材（单层）', 'PVC防水卷材（复合）', '改性沥青防水卷材', '油毡'],
         note='厚度(3/4mm)+胎基(聚酯胎/玻纤胎) 要同档；卷↔m2 需卷面积'),
    # ---------------- 门窗族 ----------------
    dict(family='门窗', canon='门窗', matchable=True,
         aliases=['铝合金推拉门', '铝合金推拉窗', '铝合金平开门', '铝合金平开窗', '铝合金窗',
                  '铝合金门', '塑钢推拉窗', '塑钢推拉门', '塑钢平开窗', '塑钢固定窗', '中空玻璃铝合金窗',
                  '彩钢板卷帘门', '铝合金卷帘门', '铝合金地弹门', '断桥隔热'],
         units=('m2', '樘'), spec_kind='window_series',
         info_names=['铝合金推拉门', '铝合金推拉窗', '铝合金平开门断桥隔热50系列δ=2.0mm',
                     '铝合金推拉窗断桥隔热80系列δ=1.4mm', '塑钢推拉窗', '塑钢平开窗',
                     '塑钢推拉门', '塑钢固定窗', '中空玻璃铝合金窗', '彩钢板卷帘门',
                     '铝合金卷帘门', '铝合金地弹门'],
         note='系列号(50/80)+玻璃配置(中空/钢化)+δ 必须同档；樘↔m2 需洞口面积'),
    # ---------------- 石材/陶瓷族 ----------------
    dict(family='石材', canon='石材', matchable=True,
         aliases=['花岗岩', '花岗石', '大理石', '花岗岩板', '花岗岩路沿石', '花岗岩人行道板',
                  '花岗岩盲道板', '普通大理石', '石材'],
         units=('m2', 'm3', 'm'), spec_kind='stone_finish',
         info_names=['花岗岩', '花岗石', '大理石', '花岗岩板', '花岗岩路沿石', '花岗岩人行道板',
                     '花岗岩盲道板', '普通大理石'],
         note='毛板/光面/火烧面 与厚度要同档；路沿石按 m 计价，板按 m2'),
    # ---------------- 电气族 ----------------
    dict(family='电线电缆', canon='电线电缆', matchable=True,
         aliases=['铜芯绝缘导线', '绝缘导线', '塑料绝缘线', '橡皮绝缘线', '电缆', '电线', 'BV', 'BVR',
                  'YJV', 'VV', 'KVV'],
         units=('m', 'km', '卷'), spec_kind='cable_core',
         info_names=[],   # 387 名里无电缆成品（只有电工套管/桥架类），见 note
         note='**信息价 45 期未收录电线电缆成品**（只有穿线管/接线盒）→ 电缆族当前不产生 level=1'),
    dict(family='开关插座', canon='开关插座', matchable=True,
         aliases=['一位开关', '二位开关', '三位开关', '四位开关', '单相插座', '二三孔插座',
                  '空调插座', '带荧光单开', '带荧光双开', '带荧光三开', '带安全门', '插座', '开关'],
         units=('个', '套'), spec_kind='elec_series',
         info_names=['一位开关', '二位开关', '三位开关', '四位开关', '单相插座', '二、三孔插座',
                     '空调插座', '带荧光单开大板开关', '带荧光双开大板开关', '带荧光三开双极大板开关',
                     '带安全门三极16A插座', '带安全门二极三极插座'],
         note='位数/极数/额定电流 要同档；「大板」系列与普通系列分开'),
    dict(family='井盖', canon='井盖', matchable=True,
         aliases=['铸铁井盖井座', '铸铁窨井盖井座', '铸铁雨水井盖井座', '井盖', '雨水箅', '井座'],
         units=('套', '个'), spec_kind='cover_size',
         info_names=['铸铁井盖井座（单盖）', '铸铁井盖井座（双盖）', '铸铁窨井盖井座',
                     '铸铁雨水井盖井座', '复合钢纤维井盖板'],
         note='单盖/双盖 + 尺寸(800×600/1200×800) + 轻/重 型要同档'),
    # ---------------- 能源（油/煤/气） ----------------
    # 2026-11-12 拆分：水、电 各自独立成族。原「能源」把 柴油/汽油/水/电/煤 放在一起，
    # 水（3.12 元/m3）与电（0.65 元/kWh）会被同族高价项拉高中位而死判离群（实测踩过）。
    dict(family='能源', canon='能源', matchable=True,
         aliases=['柴油', '汽油', '煤', '液化气', '天然气', '重油', '燃料油'],
         units=('kg', 't', 'L', 'm3'), spec_kind='energy',
         info_names=['柴油', '汽油', '煤'],
         note='0#/-10# 柴油、92#/95# 汽油要分档；水/电已拆独立族，不再并此处'),
    # ---------------- 水（独立族，只含「水」） ----------------
    dict(family='水', canon='水', matchable=True,
         aliases=['自来水', '施工用水', '水'],
         units=('m3', 't'), spec_kind='none',
         info_names=['水'],
         note='水族只含「水/自来水」，**不得**把防水卷材并入（单字别名一律整名相等匹配）；信息价 m3 约 3~4 元'),
    # ---------------- 电（独立族，只含「电/电费」） ----------------
    dict(family='电', canon='电', matchable=True,
         aliases=['电费', '施工用电', '电'],
         units=('kWh', '度'), spec_kind='none',
         info_names=['电'],
         note='电族只含「电/电费」，**不得**把静电喷涂铝型材、电焊条并入（单字别名整名相等）；信息价 kWh 约 0.6~0.8 元'),
    # ---------------- 型材（铝型材/喷塑型材，独立族） ----------------
    dict(family='型材', canon='型材', matchable=True,
         aliases=['静电喷涂铝型材', '喷塑铝型材', '断桥铝合金型材', '断桥铝型材', '铝合金型材',
                  '氟碳喷涂铝型材', '阳极氧化铝型材', '铝型材'],
         units=('kg', 't', 'm'), spec_kind='profile_series',
         info_names=['静电喷涂铝型材', '断桥铝合金型材'],
         note='按 表面处理（喷涂/氟碳/氧化）+ 系列 分档；元/kg 与元/t 差 1000 倍，须先归一'),
    # ---------------- 木材（原木/板材/枋料，独立族） ----------------
    dict(family='木材', canon='木材', matchable=True,
         aliases=['杉木板、枋料', '杉木板枋料', '杉木板', '枋料', '杉园木', '杉原木', '杉木',
                  '松木', '松原木', '硬木', '原木', '方木', '木板', '木方', '木材'],
         units=('m3', 'm2', 't'), spec_kind='wood_thk',
         info_names=['杉木板、枋料', '杉园木'],
         note='板材/枋料按 m3 计价；**m2 多为解析错**（2200 元/m2 明显异常，改 m3 后正常）'),
    # ---------------- 机械台班（不属于材料信息价） ----------------
    dict(family='机械台班', canon='机械台班', matchable=False,
         aliases=['汽车式起重机', '履带式起重机', '塔式起重机', '自升式塔式起重机', '龙门式起重机',
                  '轮胎式起重机', '载重汽车', '自卸汽车', '平板拖车组', '履带式推土机', '平地机',
                  '轮胎式装载机', '混凝土输送泵', '混凝土输送泵车', '交流电焊机', '直流电焊机',
                  '柴油发电机', '电动空气压缩机', '内燃空气压缩机', '试压泵', '剪板机', '卷板机',
                  '全站仪', '扫频信号发生器', '示波器', '逻辑分析仪', '挤压法顶管设备',
                  '轨道式柴油打桩机', '履带式柴油打桩机', '预应力钢筋拉伸机', '台班'],
         units=('台班',), spec_kind='machine_model',
         info_names=[],
         note='**台班价走「人工机械季价库」**（江西省各设区市建筑人工机械设备信息参考价），不进材料信息价'),
    # ---------------- 定额辅材（信息价不覆盖） ----------------
    dict(family='安装辅材', canon='安装辅材', matchable=False,
         aliases=['膨胀螺栓', '精制六角带帽螺栓', '螺栓', '螺母', '垫圈', '地脚螺栓', '木螺钉',
                  '自攻螺丝', '镀锌锁紧螺母', '平焊法兰', '法兰', '弯头', '三通', '接头',
                  '管卡子', '管码', '管箍', '活接头', '接线端子', '扎带', '电焊条', '焊条',
                  '石棉板', '橡胶板', '橡胶圈', '密封胶', '环氧树脂', '滑石粉', '草袋', '木柴',
                  '砂轮片', '冲击钻头', '合金钢钻头', '其他材料费'],
         units=None, spec_kind='none',
         info_names=[],
         note='定额辅材/零星件，信息价与季价均不覆盖 → 维持 level=3（用定额价）或 level=0'),
    # ---------------- 装饰板材（玻璃/龙骨/石膏板） ----------------
    dict(family='装饰板材', canon='装饰板材', matchable=True,
         aliases=['钢化玻璃', '中空玻璃', '镀膜玻璃', '磨砂玻璃', '白玻', '绿色玻璃', '中空钢化镀膜玻璃',
                  '单片钢化镀膜玻璃', '轻钢龙骨', '纸面石膏板', '耐火纸面石膏板', '吸音石膏板',
                  '石膏板', '胶合板', '细木工板', '有机玻璃', '铝塑板', '外墙铝塑板', '内墙铝塑板',
                  '铝合金扣板'],
         units=('m2', '张', 'm'), spec_kind='board_thk',
         info_names=['钢化玻璃', '中空玻璃', '镀膜玻璃', '磨砂玻璃', '白玻', '绿色玻璃',
                     '中空钢化镀膜玻璃', '单片钢化镀膜玻璃', '中空玻璃（双钢）', '中空玻璃（普白）',
                     '轻钢龙骨（50、60）主骨', '轻钢龙骨主h45、副h19（镀锌）', '纸面石膏板',
                     '耐火纸面石膏板', '吸音石膏板', '石膏板', '胶合板', '细木工板', '有机玻璃',
                     '外墙铝塑板', '内墙铝塑板', '铝合金扣板'],
         note='玻璃按厚度+是否钢化/中空；龙骨按 h 系列；板按厚度'),
    # ---------------- 装配式构件 ----------------
    dict(family='装配式构件', canon='装配式构件', matchable=True,
         aliases=['装配式预制钢筋混凝土', '预制钢筋混凝土内墙板', '预制钢筋混凝土外墙板',
                  '预制钢筋混凝土叠合楼板', '预制钢筋混凝土楼梯段', '预制钢筋混凝土主梁',
                  '预制钢筋混凝土次梁', '预制钢筋混凝土柱', 'ALC内墙板', 'ALC外墙板',
                  '发泡陶瓷隔墙板', '轻质隔墙板'],
         units=('m3', 'm2', '块'), spec_kind='pc_type',
         info_names=['装配式预制钢筋混凝土内墙板', '装配式预制钢筋混凝土外墙板',
                     '装配式预制钢筋混凝土叠合楼板', '装配式预制钢筋混凝土楼梯段',
                     '装配式预制钢筋混凝土主梁', '装配式预制钢筋混凝土次梁',
                     '装配式预制钢筋混凝土柱', '装配式预制钢筋混凝土阳台板',
                     '装配式预制钢筋混凝土空调板', '装配式预制钢筋混凝土女儿墙',
                     '蒸压轻质混凝土ALC内墙板', '蒸压轻质混凝土ALC外墙板',
                     '发泡陶瓷隔墙板', '蒸压砂加气混凝土高精砌块'],
         note='构件类型（墙板/楼板/楼梯/梁/柱）单列价；含钢量不同不可互顶'),
]

# 附加费/非材料单价：命中也不得当成材料 level=1
PUMP_SURCHARGE = {'商品混凝土泵送费', '商品混凝土泵送费（加高费自行定）', '商品混凝土抗渗费'}

FAMILY_INDEX = {f['family']: f for f in FAMILIES}

# 别名 → family（长别名优先，避免「钢管」抢「镀锌钢管」）
ALIAS_INDEX = {}
for _f in FAMILIES:
    for _a in _f['aliases']:
        _key = normalize(_a)
        _prev = ALIAS_INDEX.get(_key)
        if _prev is None or len(_key) > len(_prev):
            ALIAS_INDEX[_key] = _f['family']
# 按长度降序，供最长匹配
_ALIAS_ORDER = sorted(ALIAS_INDEX, key=len, reverse=True)


# ---------------------------------------------------------------- 规格解析
RE_DIA = re.compile(r'(?:D|DIA|DN)?(\d{1,4})(?:mm)?', re.I)
RE_RANGE = re.compile(r'(\d{1,3})\s*(?:-|~|至)\s*(\d{1,3})')
RE_STRENGTH = re.compile(r'C(\d{2,3})', re.I)
RE_CEMENT = re.compile(r'(P\.?[OSC])\s*[.\s]?(\d{2}\.\d)', re.I)
RE_MORTAR = re.compile(r'M(\d{1,2}(?:\.\d)?)', re.I)
RE_RATIO = re.compile(r'(\d+(?:\.\d+)?:\d+(?:\.\d+)?(?::\d+(?:\.\d+)?)?)')
RE_THK = re.compile(r'(?:δ|Δ|厚)\s*=?\s*(\d+(?:\.\d+)?)\s*mm?', re.I)
RE_GRADE = re.compile(r'(\d{2,3})\s*#\s*(?:[~\-～至]\s*(\d{2,3})\s*#?)?')   # 沥青/水泥标号 30#、60#~100#


def extract_spec(name='', spec=''):
    """从名称+规格里抽关键规格位：强度/水泥标号/砂浆标号/配比/直径/厚度。"""
    t = normalize('%s %s' % (name or '', spec or ''))
    out = {}
    m = RE_STRENGTH.search(t)
    if m:
        out['strength'] = 'C%s' % m.group(1)
    m = RE_CEMENT.search(t)
    if m:
        out['cement'] = '%s%s' % (m.group(1).upper().replace('.', '.'), m.group(2))
    m = RE_MORTAR.search(t)
    if m:
        out['mortar'] = 'M%s' % m.group(1)
    m = RE_RATIO.search(t)
    if m:
        out['ratio'] = m.group(1)
    m = RE_THK.search(t)
    if m:
        out['thk_mm'] = float(m.group(1))
    m = RE_GRADE.search(t)
    if m:
        a = int(m.group(1))
        b = int(m.group(2)) if m.group(2) else a
        out['grade'] = (min(a, b), max(a, b))
    m = RE_RANGE.search(t)
    if m:
        out['dia_range'] = (int(m.group(1)), int(m.group(2)))
    else:
        m = re.search(r'(?:D|Φ|φ)\s*(\d{1,4})', str(spec or name or ''))
        if m:
            out['dia'] = int(m.group(1))
    return out


# ---------------------------------------------------------------- 分类入口
def classify(name, spec='', unit=''):
    """pool 行 → 族归属。

    返回 dict：
      family     族名（未识别 = '未归类'）
      canon      规范名（=family，留字段位）
      alias      命中的别名（原样）
      matchable  该族能否用信息价直接顶（False → 不产生 level=1）
      spec_kind  规格维度
      spec       解析出的规格 dict
      note       口径说明
    """
    n = normalize(name)
    hit_family = None
    hit_alias = ''
    for a in _ALIAS_ORDER:
        if not a:
            continue
        # 单字别名（水/电/煤/砂/砖…）必须**整名相等**才算命中，
        # 否则「防水卷材」「静电喷涂」「水磨石」都会被错并进能源/砂/砖族（2026-11-11 实测踩过）
        if len(a) <= 1:
            if n == a:
                hit_family = ALIAS_INDEX[a]
                hit_alias = a
                break
            continue
        if a in n:
            hit_family = ALIAS_INDEX[a]
            hit_alias = a
            break
    if hit_family is None:
        # 退化：规格列里带强特征（C30/P.O42.5/M5）也能归族
        sp = normalize(spec)
        if RE_STRENGTH.search(sp) and ('砼' in n or '混凝土' in n):
            hit_family, hit_alias = '混凝土', 'spec:C'
        elif RE_CEMENT.search(sp):
            hit_family, hit_alias = '水泥', 'spec:P'
        elif RE_MORTAR.search(sp) and ('砂浆' in n):
            hit_family, hit_alias = '干混砂浆' if ('干混' in n or '干粉' in n) else '现场拌砂浆', 'spec:M'
    f = FAMILY_INDEX.get(hit_family or '')
    return dict(family=hit_family or '未归类', canon=hit_family or '未归类',
                alias=hit_alias, matchable=bool(f and f.get('matchable')),
                spec_kind=(f or {}).get('spec_kind', 'none'),
                spec=extract_spec(name, spec), unit=norm_unit(unit),
                note=(f or {}).get('note', ''), surcharge=normalize(name) in {normalize(x) for x in PUMP_SURCHARGE})


def info_family_of(info_name, info_spec='', info_unit=''):
    """信息价行 → 族归属（用于建「族→信息价候选」索引）。"""
    return classify(info_name, info_spec, info_unit)['family']


def info_index(rows):
    """rows: [(name, spec, unit, city, price, issue)] → {family: [row,...]}"""
    idx = {}
    for r in rows:
        fam = info_family_of(r[0], r[1], r[2])
        idx.setdefault(fam, []).append(r)
    return idx


# ---------------------------------------------------------------- 归一化到「族+规格」形态，供 LCS 打分
_RE_SPEC_NOISE = re.compile(
    r'(?:综合|国产|进口|以内|以上|以内综合|按标准图集|系列|加高费自行定|抗震|\d+(?:\.\d+)?(?:mm|m|mm2|#|t|kg|m3|m2)?)',
    re.I)


@lru_cache(maxsize=200000)
def canonicalize(name, spec=''):
    """把名称里的族别名替换成族规范名，去掉规格噪声，剩「族 + 少量限定词」用于 LCS。"""
    n = normalize(name)
    fam = None
    for a in _ALIAS_ORDER:
        if a and a in n:
            fam = ALIAS_INDEX[a]
            n = n.replace(a, '#')          # 占位，稍后统一替换
            break
    n = _RE_SPEC_NOISE.sub('', n)
    if fam:
        n = n.replace('#', FAMILY_INDEX[fam]['canon'])
    return n


def lcs_len(a, b):
    if not a or not b:
        return 0
    prev = [0] * (len(b) + 1)
    best = 0
    for ca in a:
        cur = [0]
        for j, cb in enumerate(b, 1):
            v = prev[j - 1] + 1 if ca == cb else 0
            cur.append(v)
            if v > best:
                best = v
        prev = cur
    return best


@lru_cache(maxsize=400000)
def lcs_ratio_raw(a, b):
    """**不归族**的 LCS：直接用归一化后的原始名称比较，避免同族名称恒等（沥青族血案）。
    匹配器一律用这个；canonicalize/lcs_ratio 只保留给「同族不同写法」的粗筛场景。"""
    a, b = normalize(a), normalize(b)
    if not a or not b:
        return 0.0
    return lcs_len(a, b) / float(min(len(a), len(b)))


@lru_cache(maxsize=400000)
def lcs_ratio(a, b):
    """归一化 LCS：命中的连续片段长 / 较短串长（0~1）。"""
    a, b = canonicalize(a), canonicalize(b)
    if not a or not b:
        return 0.0
    return lcs_len(a, b) / float(min(len(a), len(b)))


# ---------------------------------------------------------------- 品目限定词互斥
# 同一组内只允许一个取值：两边都写了且不同 → 不可互顶（例：泵送 vs 非泵送；国产 vs 进口）
EXCLUSIVE_GROUPS = [
    ('泵送', {'泵送', '非泵送'}),
    ('产地', {'国产', '进口'}),
    ('水泥品种', {'白水泥', '普硅', '矿渣', '复合'}),
    ('套管型', {'轻型', '中型', '重型'}),
    ('井盖盖数', {'单盖', '双盖'}),
    ('粒级', {'粗粒式', '中粒式', '细粒式'}),
    ('改性', {'改性'}),                 # 仅当一边写改性、另一边明确写普通时不冲突（未写=不限）
    ('抗震', {'抗震'}),
    ('镀锌', {'镀锌'}),
    ('不锈钢', {'不锈钢'}),
    ('脚手架', {'脚手架'}),
    ('加气块', {'加气', '砂加气', '泡沫混凝土', '陶粒'}),
    ('盖子材质', {'铸铁', '复合钢纤维'}),
]


def _hit_tokens(text, tokens):
    t = normalize(text)
    return {x for x in tokens if normalize(x) in t}


# 族内存在多个「不同品目」的族：必须品目同一（别名相同，或剩余限定词有明显重叠）才可互顶。
# 反例：能源族里「水」≠「柴油」；钢管族里「脚手架管」≠「镀锌钢管」；窗族里「推拉」≠「平开」。
SAME_ITEM_FAMILIES = {
    '能源', '钢管', '塑料管', '门窗', '石材', '开关插座', '井盖', '干混砂浆',
    '沥青', '沥青混凝土', '装饰板材', '防水卷材', '钢筋', '砌块砖', '装配式构件',
}


def item_key(name):
    """返回（族别名, 去掉别名后的限定词）。"""
    n = normalize(name)
    for a in _ALIAS_ORDER:
        if a and a in n:
            return a, n.replace(a, '')
    return '', n


def item_compatible(a_name, b_name, family=None):
    """品目同一性：族内多品目时，别名须相同或限定词有 ≥2 字重叠。返回 (bool, 说明)。"""
    fam = family or classify(a_name)['family']
    if fam not in SAME_ITEM_FAMILIES:
        return True, ''
    aa, ar = item_key(a_name)
    ba, br = item_key(b_name)
    if aa and aa == ba:
        return True, ''
    if not ar and not br:
        # 两边都只剩族名（如「水」vs「柴油」）：必须是同一别名才算同一品目
        return False, 'item:%s≠%s' % (aa or '-', ba or '-')
    if ar and br:
        if lcs_len(ar, br) >= 2:
            return True, 'residual_overlap'
        return False, 'item:%s≠%s' % (aa or ar, ba or br)
    # 只有一侧带限定词：视为信息价更细（如 pool「粗粒式沥青混凝土」↔ 信息价「粗粒式沥青砼」），放行
    return True, 'one_side_residual'


def exclusive_conflict(a, b):
    """返回冲突说明字符串；无冲突返回 ''。
    规则：某组两边都命中且**交集为空**才算冲突（未写该组 = 不限，不算冲突）；
    但 STRICT_GROUPS 里的组是**一票制**：只有一侧写了就冲突（信息价的「脚手架管/镀锌/改性/抗震/不锈钢」
    是特定品目，不能当通用件顶替）。"""
    for gname, tokens in EXCLUSIVE_GROUPS:
        ta, tb = _hit_tokens(a, tokens), _hit_tokens(b, tokens)
        if not ta and not tb:
            continue
        if ta and tb:
            if not (ta & tb):
                return '%s:%s≠%s' % (gname, '/'.join(sorted(ta)), '/'.join(sorted(tb)))
        elif gname in STRICT_GROUPS:
            side = '/'.join(sorted(ta or tb))
            return '%s:仅一侧有%s' % (gname, side)
    return ''


# 一票制限定组：只要一侧写了就必须两侧都写（例：信息价「脚手架用」钢管不能顶普通焊管）
STRICT_GROUPS = {'脚手架', '镀锌', '改性', '抗震', '不锈钢', '加气块', '盖子材质'}


def spec_compatible(pool_name, pool_spec, info_name, info_spec):
    """规格档相容：强度等级、水泥标号、砂浆标号、厚度、管径上限。
    任一侧缺失 → 不算冲突（记 spec_loose）。"""
    pa, ia = extract_spec(pool_name, pool_spec), extract_spec(info_name, info_spec)
    loose = False
    if 'strength' in pa and 'strength' in ia:
        if pa['strength'] != ia['strength']:
            return False, 'strength %s≠%s' % (pa['strength'], ia['strength'])
    elif 'strength' in pa:
        loose = True
    if 'cement' in pa and 'cement' in ia and pa['cement'] != ia['cement']:
        return False, 'cement %s≠%s' % (pa['cement'], ia['cement'])
    if 'mortar' in pa and 'mortar' in ia and pa['mortar'] != ia['mortar']:
        return False, 'mortar %s≠%s' % (pa['mortar'], ia['mortar'])
    if 'thk_mm' in pa and 'thk_mm' in ia and abs(pa['thk_mm'] - ia['thk_mm']) > 0.05:
        return False, 'thk %s≠%s' % (pa['thk_mm'], ia['thk_mm'])
    if 'grade' in pa and 'grade' in ia:
        # 标号区间须有交集：60#~100# 与 30# 不相交 → 不同档
        a0, a1 = pa['grade']
        b0, b1 = ia['grade']
        if a1 < b0 or b1 < a0:
            return False, 'grade %s-%s≠%s-%s' % (a0, a1, b0, b1)
    return True, ('spec_loose' if loose else '')


if __name__ == '__main__':
    demo = [
        ('螺纹钢 HRB400 Φ12', 't'), ('三级钢 12以内', 't'), ('商品砼 C30', 'm3'),
        ('泵送商品混凝土(卵石) C25', 'm3'), ('水泥砂浆1:2.5', 'm3'), ('干粉砂浆 抹灰 M10', 't'),
        ('P.O42.5 水泥', 't'), ('中砂', 'm3'), ('碎石 5-10mm', 'm3'),
        ('汽车式起重机 25t', '台班'), ('镀锌钢管 DN50', 'm'), ('铜芯电缆 YJV-4×25', 'm'),
    ]
    for nm, un in demo:
        c = classify(nm, '', un)
        print('%-34s → %-8s matchable=%-5s spec=%s' % (nm[:34], c['family'], c['matchable'], c['spec']))
