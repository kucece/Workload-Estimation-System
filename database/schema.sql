-- 工作量估算数据库结构设计
-- 使用SQLite数据库

-- 系统表（支持多系统隔离）
CREATE TABLE IF NOT EXISTS systems (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    system_code TEXT UNIQUE NOT NULL,
    system_name TEXT NOT NULL,
    description TEXT,
    is_default INTEGER DEFAULT 0,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- 模块分类表
CREATE TABLE IF NOT EXISTS module_categories (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    system_id INTEGER,            -- 所属系统
    code TEXT NOT NULL,          -- 分类代码: desktop, mobile, common
    name TEXT NOT NULL,          -- 分类名称: 桌面端, 移动端, 公共模块
    description TEXT,            -- 分类描述
    sort_order INTEGER DEFAULT 0, -- 排序
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (system_id) REFERENCES systems(id),
    UNIQUE(system_id, code)      -- 同一系统内分类代码唯一
);

-- 模块主表
CREATE TABLE IF NOT EXISTS modules (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    system_id INTEGER,                      -- 所属系统
    category_id INTEGER NOT NULL,           -- 所属分类
    module_code TEXT NOT NULL,              -- 模块代码: 01-basic-module
    module_name TEXT NOT NULL,              -- 模块名称: 基础模块
    file_path TEXT NOT NULL,                -- 文件路径: desktop/01-basic-module.md
    description TEXT,                        -- 模块描述
    optimistic REAL,                         -- 乐观估计(O)
    most_likely REAL,                       -- 最可能估计(M)
    pessimistic REAL,                       -- 悲观估计(P)
    expected REAL,                          -- 期望值(E) = (O + 4M + P) / 6
    priority TEXT DEFAULT 'P1',             -- 优先级: P0, P1, P2
    sort_order INTEGER DEFAULT 0,          -- 排序
    prev_module_code TEXT,                  -- 上一个模块代码
    next_module_code TEXT,                  -- 下一个模块代码
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (system_id) REFERENCES systems(id),
    FOREIGN KEY (category_id) REFERENCES module_categories(id),
    UNIQUE(system_id, module_code)          -- 同一系统内模块代码唯一
);

-- 子功能表（模块下的具体功能项）
CREATE TABLE IF NOT EXISTS sub_functions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    system_id INTEGER,                      -- 所属系统（冗余字段，用于查询性能）
    module_id INTEGER NOT NULL,            -- 所属模块
    function_name TEXT NOT NULL,            -- 功能名称
    function_code TEXT,                     -- 功能代码（用于锚点）
    description TEXT,                       -- 功能描述
    overview TEXT,                          -- 功能概述（多行文本）
    work_content TEXT,                      -- 具体工作内容（多行文本）
    technical_points TEXT,                  -- 技术要点（多行文本）
    risk_points TEXT,                       -- 风险点（多行文本）
    optimistic REAL,                        -- 乐观估计(O)
    most_likely REAL,                       -- 最可能估计(M)
    pessimistic REAL,                       -- 悲观估计(P)
    expected REAL,                          -- 期望值(E)
    sort_order INTEGER DEFAULT 0,          -- 排序
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (system_id) REFERENCES systems(id),
    FOREIGN KEY (module_id) REFERENCES modules(id) ON DELETE CASCADE
);

-- 依赖关系表
CREATE TABLE IF NOT EXISTS dependencies (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    system_id INTEGER,                      -- 所属系统（冗余字段，用于查询性能）
    module_id INTEGER NOT NULL,            -- 依赖的模块
    depends_on_module_id INTEGER,           -- 被依赖的模块（可为空，表示依赖技术预研等）
    depends_on_type TEXT,                   -- 依赖类型: module, technology
    depends_on_name TEXT,                   -- 依赖名称
    dependency_type TEXT DEFAULT 'required', -- 依赖类型: required, optional
    description TEXT,                       -- 依赖说明
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (system_id) REFERENCES systems(id),
    FOREIGN KEY (module_id) REFERENCES modules(id) ON DELETE CASCADE
);

-- 技术预研项表
CREATE TABLE IF NOT EXISTS technology_research (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    system_id INTEGER,                      -- 所属系统
    tech_code TEXT NOT NULL,                -- 技术代码
    tech_name TEXT NOT NULL,                -- 技术名称
    description TEXT,                        -- 技术描述
    technical_overview TEXT,                -- 技术概述
    work_content TEXT,                      -- 具体工作内容
    technical_points TEXT,                  -- 技术要点
    risk_points TEXT,                       -- 风险点
    optimistic REAL,                        -- 乐观估计(O)
    most_likely REAL,                       -- 最可能估计(M)
    pessimistic REAL,                       -- 悲观估计(P)
    expected REAL,                          -- 期望值(E)
    category TEXT,                          -- 分类: core, business, general
    sort_order INTEGER DEFAULT 0,          -- 排序
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (system_id) REFERENCES systems(id),
    UNIQUE(system_id, tech_code)            -- 同一系统内技术代码唯一
);

-- 数据初始化项表
CREATE TABLE IF NOT EXISTS data_initialization (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    system_id INTEGER,                      -- 所属系统
    init_code TEXT NOT NULL,                -- 初始化项代码
    init_name TEXT NOT NULL,                -- 初始化项名称
    description TEXT,                        -- 描述
    function_overview TEXT,                 -- 功能概述
    work_content TEXT,                      -- 具体工作内容
    technical_points TEXT,                  -- 技术要点
    risk_points TEXT,                       -- 风险点
    optimistic REAL,                        -- 乐观估计(O)
    most_likely REAL,                       -- 最可能估计(M)
    pessimistic REAL,                       -- 悲观估计(P)
    expected REAL,                          -- 期望值(E)
    sort_order INTEGER DEFAULT 0,          -- 排序
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (system_id) REFERENCES systems(id),
    UNIQUE(system_id, init_code)            -- 同一系统内初始化项代码唯一
);

-- 创建索引
CREATE INDEX IF NOT EXISTS idx_systems_code ON systems(system_code);
CREATE INDEX IF NOT EXISTS idx_module_categories_system ON module_categories(system_id);
CREATE INDEX IF NOT EXISTS idx_modules_system ON modules(system_id);
CREATE INDEX IF NOT EXISTS idx_modules_category ON modules(category_id);
CREATE INDEX IF NOT EXISTS idx_modules_code ON modules(module_code);
CREATE INDEX IF NOT EXISTS idx_sub_functions_system ON sub_functions(system_id);
CREATE INDEX IF NOT EXISTS idx_sub_functions_module ON sub_functions(module_id);
CREATE INDEX IF NOT EXISTS idx_dependencies_system ON dependencies(system_id);
CREATE INDEX IF NOT EXISTS idx_dependencies_module ON dependencies(module_id);
CREATE INDEX IF NOT EXISTS idx_technology_research_system ON technology_research(system_id);
CREATE INDEX IF NOT EXISTS idx_data_initialization_system ON data_initialization(system_id);

-- LLM请求日志表（用于追溯和调试）
CREATE TABLE IF NOT EXISTS llm_logs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    request_type TEXT NOT NULL,           -- 请求类型: module_info, sub_function, topology_sort
    request_id TEXT,                      -- 请求唯一标识（可选）
    model TEXT,                           -- 使用的模型
    api_base TEXT,                        -- API地址
    request_prompt TEXT,                  -- 请求的prompt（完整内容）
    request_messages TEXT,                -- 请求的messages（JSON格式）
    request_temperature REAL,             -- 请求的temperature
    request_max_tokens INTEGER,           -- 请求的max_tokens
    response_content TEXT,                -- 响应的原始内容
    response_parsed TEXT,                 -- 解析后的JSON（JSON格式）
    response_id TEXT,                     -- 响应的ID
    response_model TEXT,                  -- 响应的模型
    response_usage TEXT,                  -- 使用情况（JSON格式）
    status TEXT DEFAULT 'success',        -- 状态: success, error, pending
    error_message TEXT,                   -- 错误信息（如果有）
    duration_ms INTEGER,                  -- 请求耗时（毫秒）
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    system_id INTEGER,                    -- 关联的系统ID（可选）
    module_code TEXT,                     -- 关联的模块代码（可选）
    FOREIGN KEY (system_id) REFERENCES systems(id)
);

-- 创建索引以提高查询性能
CREATE INDEX IF NOT EXISTS idx_llm_logs_request_type ON llm_logs(request_type);
CREATE INDEX IF NOT EXISTS idx_llm_logs_created_at ON llm_logs(created_at);
CREATE INDEX IF NOT EXISTS idx_llm_logs_system_id ON llm_logs(system_id);
CREATE INDEX IF NOT EXISTS idx_llm_logs_status ON llm_logs(status);

