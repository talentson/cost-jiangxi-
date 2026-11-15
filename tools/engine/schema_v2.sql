-- schema_v2.sql —— 多套清单/定额/计算规则 + 口径包（按 Chief 2026-11-07 架构条款与裁定）
-- 原则：
--  1) 四条版本轴（清单标准 / 定额库序列+分册 / 计算规则 / 费用程序与费率+人工单价+计税）全部存表，引擎不写死；
--  2) caliber_profile 把四轴绑成口径包，单位工程只引 id；送审/审定必须同包才允许算审减；
--  3) 第 7 条不变量：口径包禁止跨 vendor 混装（source_vendor = '广联达' | 'sjms'）；
--  4) 借价全停：borrow_caliber 默认「未注册·不借」；14,114/4,128、14,132/4,129、10,081/4,214
--     仅为「跨套对照资料」，不得用于出价（基价 = 定额 × 那一版人工单价 × 取费规则的产物，跨套不可交换）。
-- 用法：由 tools\engine\51_migrate_schema_v2.py 执行，建全新库 out\engine\jx_v2.sqlite，不碰 gld.sqlite/jiangxi.sqlite。

PRAGMA foreign_keys = ON;

-- ── 轴1 清单标准 ─────────────────────────────────────────────
CREATE TABLE boq_standard (
  id INTEGER PRIMARY KEY,
  code TEXT NOT NULL UNIQUE,          -- 'GB50500-2013' / 'GB/T50500-2024' / 'SJMS-08(待核实)'
  name TEXT NOT NULL,
  source_vendor TEXT NOT NULL CHECK(source_vendor IN ('Glodon','sjms')),  -- 枚举：Glodon / sjms
  BQDBSerialID TEXT,                  -- 广联达清单库数字 ID（如 3693）
  effective_from TEXT, local_notice TEXT, local_effective_from TEXT,
  superseeded_by TEXT,
  metering_standards TEXT,            -- JSON：配套计量标准
  status TEXT DEFAULT '现行',          -- 现行/历史/待核实
  note TEXT
);

-- ── 轴2 定额库（序列+分册） ────────────────────────────────────
CREATE TABLE quota_book (
  id INTEGER PRIMARY KEY,
  series TEXT NOT NULL,               -- 江西2017序列定额 / 江西2004序列定额 / sjms-04/06定额(待核实)
  book TEXT NOT NULL,                 -- 分册名
  source_vendor TEXT NOT NULL CHECK(source_vendor IN ('Glodon','sjms')),  -- 枚举：Glodon / sjms
  NormDBSerialID TEXT,                -- 广联达定额库数字 ID（如 2595）
  LibraryID TEXT,
  publish_no TEXT, effective_from TEXT, superseded_at TEXT,
  record_count INTEGER,               -- 子目条数（实测）
  src_file TEXT,
  status TEXT DEFAULT '现行',
  note TEXT,
  UNIQUE(source_vendor, series, book)
);

-- ── 轴3 计算规则 ─────────────────────────────────────────────
CREATE TABLE boq_rule (                -- 清单计量规则（标准+专业+编码）
  id INTEGER PRIMARY KEY,
  boq_standard_id INTEGER NOT NULL REFERENCES boq_standard(id),
  specialty TEXT,
  code TEXT NOT NULL,                 -- 清单编码
  name TEXT, unit TEXT,
  trade TEXT,                         -- 章节/专业（bq_rule.trade）
  features TEXT, work_content TEXT,
  qty_rule TEXT,                      -- 工程量计算规则原文（若有）
  qty_name TEXT, qty_expr TEXT,       -- 广联达 qty_name/qty_expr（工程量表达式）
  src TEXT,
  UNIQUE(boq_standard_id, code, specialty)
);
CREATE TABLE quota_rule (              -- 定额子目级计算规则/章节说明（按册）
  id INTEGER PRIMARY KEY,
  quota_book_id INTEGER NOT NULL REFERENCES quota_book(id),
  norm_code TEXT,                     -- 定额编号（如 1-1）；空=章节级
  name TEXT, unit TEXT,               -- 子目名称/单位（10m3 这类）
  trade TEXT,                         -- 章节/专业（Trade 原文）
  element_type TEXT, element_property TEXT,   -- 要素类型/要素属性
  qty_name TEXT, qty_expr TEXT,       -- 工程量名称/表达式（TFTJ 这类）
  chapter TEXT, note_type TEXT,       -- 说明/附注/工程量计算规则
  rule_text TEXT, dbid TEXT,          -- 来源库 ID（2595=房建装饰2017）
  src TEXT,
  UNIQUE(quota_book_id, norm_code, element_type, element_property)
);

-- ── 轴4 费用程序与费率（含人工单价/计税/纳税人所在地） ──────────────
CREATE TABLE fee_program (
  id INTEGER PRIMARY KEY,
  name TEXT NOT NULL,
  source_vendor TEXT NOT NULL,
  pricing_method TEXT NOT NULL,       -- 定额计价(工料法)/清单计价/2024工程费用
  regime TEXT, specialty TEXT, tax_method TEXT,
  norm_db_serial TEXT,                -- 绑定：JiangXi2017:2595:3693
  src_file TEXT, src_table TEXT,
  UNIQUE(source_vendor, name)
);
CREATE TABLE fee_rate (
  id INTEGER PRIMARY KEY,
  fee_program_id INTEGER NOT NULL REFERENCES fee_program(id),
  specialty TEXT, fee_code TEXT, name TEXT,
  base_kind TEXT, rate NUMERIC NOT NULL,
  variant TEXT, tax_method TEXT, src TEXT
);
CREATE TABLE labor_price_rule (
  id INTEGER PRIMARY KEY,
  regime TEXT NOT NULL, specialty TEXT NOT NULL,
  doc_no TEXT, effective_from TEXT, effective_to TEXT,
  labor_unit_price NUMERIC NOT NULL,
  labor_price_index NUMERIC,
  UNIQUE(regime, specialty, effective_from)
);

-- ── 口径包（四轴绑定；第 7 条不变量：禁止跨 vendor 混装） ────────────
CREATE TABLE caliber_profile (
  id INTEGER PRIMARY KEY,
  code TEXT NOT NULL UNIQUE,
  name TEXT NOT NULL,
  source_vendor TEXT NOT NULL CHECK(source_vendor IN ('Glodon','sjms')),  -- ★ 一包一 vendor（枚举）
  boq_standard_id INTEGER REFERENCES boq_standard(id),
  quota_scope TEXT,                   -- JSON 数组：quota_book ids 或 序列/分册名
  fee_program_id INTEGER REFERENCES fee_program(id),
  labor_price_rule_id INTEGER REFERENCES labor_price_rule(id),
  tax_method TEXT NOT NULL,
  tax_payer_location TEXT,
  effective_from TEXT,
  status TEXT DEFAULT '现行',
  decided_by TEXT,
  note TEXT
);

-- ── 单位工程 / 计算留痕 ─────────────────────────────────────
CREATE TABLE unit_project (
  id INTEGER PRIMARY KEY,
  project_id INTEGER,
  name TEXT NOT NULL,
  specialty TEXT,
  caliber_profile_id INTEGER NOT NULL REFERENCES caliber_profile(id),  -- ★ 只引口径包
  tax_method TEXT, tax_payer_location TEXT,
  area NUMERIC, version_label TEXT
);
CREATE TABLE unit_project_quota_book (
  unit_project_id INTEGER NOT NULL REFERENCES unit_project(id),
  quota_book_id INTEGER NOT NULL REFERENCES quota_book(id),
  role TEXT NOT NULL DEFAULT '主',    -- 主/辅（借用册）
  PRIMARY KEY (unit_project_id, quota_book_id)
);
CREATE TABLE calc_run (
  id INTEGER PRIMARY KEY,
  unit_project_id INTEGER,
  mode TEXT, engine_version TEXT,
  caliber_profile_id INTEGER NOT NULL REFERENCES caliber_profile(id),  -- 冻结口径包
  binding_json TEXT NOT NULL,         -- 冻结四轴 id + 判定依据 + 生效日
  inputs_hash TEXT, total REAL, created_at TEXT
);
CREATE TABLE calc_trace (
  id INTEGER PRIMARY KEY,
  calc_run_id INTEGER NOT NULL REFERENCES calc_run(id),
  stage TEXT, seq_no TEXT, fee_code TEXT, name TEXT,
  base_expr TEXT, base_amount NUMERIC, rate NUMERIC, amount NUMERIC,
  formula_text TEXT, input_ref TEXT, rule_ref TEXT
);

-- ── 借价策略域（独立表；不得混进 standard_registry 的标准域） ─────────
-- Chief 2026-11-07 决定一：借价全停；本表只登记「策略与处置」，带 vendor 约束。
-- 将来真要借，只能同 vendor 内部借，且必须有 A 轨真实导出件做验证。
CREATE TABLE borrow_registry (
  id INTEGER PRIMARY KEY,
  source_vendor TEXT NOT NULL CHECK(source_vendor IN ('Glodon','sjms')),  -- 枚举：Glodon / sjms（★ 不许跨 vendor 借）
  series TEXT, book TEXT,
  rule TEXT,                          -- 口径规则：'01 §20.5.1 v2' / '未注册'
  hit_count INTEGER,                  -- 命中数（可对照条数；不是可借数）
  disposal TEXT NOT NULL,             -- 不可借 / 可对照·不可取价 / （将来）同vendor可借
  basis TEXT,                         -- 依据：01 章节 + 复现值 + 否决清单
  reproduce_cmd TEXT,                 -- 复现命令
  status TEXT NOT NULL DEFAULT '停用',
  note TEXT,
  UNIQUE(source_vendor, series, book)
);
CREATE INDEX ix_borrow_registry_status ON borrow_registry(status);
CREATE INDEX ix_borrow_registry_vendor ON borrow_registry(source_vendor);

CREATE INDEX ix_boq_rule_code ON boq_rule(code);
CREATE INDEX ix_boq_rule_std ON boq_rule(boq_standard_id, code);
CREATE INDEX ix_quota_book_series ON quota_book(source_vendor, series, book);
CREATE INDEX ix_caliber_vendor ON caliber_profile(source_vendor, status);


-- ── 换算与组价（2026-11-07 数据侧交付；旧 std_conv 12,957 行已作废） ─────────
CREATE TABLE quota_conversion (          -- 换算规则：7,366 条（明文索引表重解）
  id INTEGER PRIMARY KEY,
  series TEXT, book TEXT, file TEXT,
  quota_book_id INTEGER,                 -- ★ 按册挂接（配比/换算编码按册不同）
  sid INTEGER,                           -- ⚠️ 换算记录自增序，不是定额子目 ID（禁止 join norm_item）
  sid_semantics TEXT NOT NULL DEFAULT '换算记录自增序·非子目ID',
  norm_code TEXT,                        -- 若能关联到定额编号则填；现在为空
  link_status TEXT NOT NULL DEFAULT '待核实（换算→定额关联键明文层未通）',
  rec_id INTEGER, byte_off INTEGER, ver TEXT,
  base_name TEXT,                        -- 作用对象（人工/含量/材料含量）
  conv_name TEXT,                        -- 换算名称/条件
  target TEXT, coef NUMERIC,             -- 系数
  src TEXT,
  UNIQUE(series, book, sid, base_name, conv_name, coef)
);
CREATE TABLE conversion_coverage (       -- ⚠️ 整表无效（2026-11-07 证伪）：sid 不是子目 ID，覆盖率是数值巧合
  id INTEGER PRIMARY KEY,
  series TEXT, book TEXT,
  norm_unique INTEGER, with_conv INTEGER,
  conv_rate_pct REAL, sid_count INTEGER, src TEXT,
  valid INTEGER NOT NULL DEFAULT 0,
  invalid_reason TEXT
);
CREATE TABLE boq_rule_candidate (        -- 2024 清单计量规则 OCR 候选（独立表，未晋级不得入 boq_rule）
  id INTEGER PRIMARY KEY,
  source TEXT NOT NULL DEFAULT 'OCR-国标GB/T50854',
  standard TEXT, code TEXT,
  name_authoritative TEXT, name_ocr TEXT, name_verdict TEXT,
  unit_2013_base TEXT, unit_ocr TEXT, unit_status TEXT,
  rule_text TEXT, feature_text TEXT, work_text TEXT, appendix TEXT,
  ocr_confidence REAL, page TEXT,
  promote_status TEXT NOT NULL DEFAULT '候选·未晋级',
  note TEXT,
  UNIQUE(source, code)
);
CREATE INDEX ix_conv_sid ON quota_conversion(series, book, sid);CREATE INDEX ix_cand_status ON boq_rule_candidate(promote_status);

-- ── 配比式材料（只有名称/编码；组成与单价在加密 GSP，待 A 轨导出件） ─────────
CREATE TABLE mix_material_name (
  id INTEGER PRIMARY KEY,
  quota_book_id INTEGER REFERENCES quota_book(id),   -- ★ 配比编码按册不同（SSPBxx / PBxxx）
  book TEXT, code TEXT, name TEXT,
  kind TEXT, unit TEXT,
  composition TEXT DEFAULT '待核实（加密层）',
  unit_price TEXT DEFAULT '待核实（加密层）',
  status TEXT NOT NULL DEFAULT '仅名称·缺组成与单价',
  src TEXT,
  UNIQUE(book, code)
);

-- ── 跨套对照视图（审计用：只回答「是否同一物 + sjms 侧量级」，不含价差） ──────
CREATE TABLE cross_vendor_match (
  id INTEGER PRIMARY KEY,
  sjms_lib TEXT, gld_book TEXT, code TEXT,
  gld_name TEXT, sjms_name TEXT,
  name_norm_equal TEXT,                  -- 是/否（归一化后名称一致）
  sjms_unit TEXT, sjms_base_price NUMERIC,
  sjms_labor NUMERIC, sjms_material NUMERIC, sjms_machine NUMERIC,
  disclaimer TEXT                        -- 口径声明：价差不可算、不作取价（允许同号多行，保留源明细全部记录）
);
CREATE TABLE cross_vendor_book_stat (
  id INTEGER PRIMARY KEY,
  sjms_lib TEXT, gld_book TEXT,
  gld_count INTEGER, same_code INTEGER, same_code_rate TEXT,
  name_equal INTEGER, name_equal_rate TEXT,
  sjms_has_price INTEGER,
  base_min NUMERIC, base_median NUMERIC, base_max NUMERIC,
  disclaimer TEXT
);
CREATE INDEX ix_cross_code ON cross_vendor_match(code);
CREATE INDEX ix_cross_lib ON cross_vendor_match(sjms_lib);