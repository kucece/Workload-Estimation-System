# 工作量估算数据库系统

## 概述

本系统将工作量估算数据存储在SQLite数据库中，通过Python脚本从数据库读取数据并自动生成Markdown文档。

## 文件说明

- `schema.sql` - 数据库表结构定义
- `init_db.py` - 数据库初始化脚本
- `generate_md.py` - 从数据库生成Markdown文件的脚本
- `workload_estimation.db` - SQLite数据库文件（运行init_db.py后生成）

## 快速开始

### 方式一：使用Web界面（推荐）

#### 1. 安装依赖

```bash
cd database
pip install -r requirements.txt
```

#### 2. 初始化数据库

```bash
python init_db.py
```

#### 3. 启动Web服务

```bash
python app.py
```

然后在浏览器中访问：http://localhost:5000

#### 4. 使用Web界面

- 查看所有模块列表
- 添加/编辑/删除模块
- 添加/编辑/删除子功能
- 一键生成Markdown文件

### 方式二：使用命令行

#### 1. 初始化数据库

```bash
cd database
python init_db.py
```

#### 2. 导入数据

目前需要手动将现有数据导入数据库，或者使用数据导入脚本。

#### 3. 生成Markdown文件

```bash
python generate_md.py
```

这将从数据库读取数据并生成所有Markdown文件到项目根目录。

## 数据库结构

### 主要表

1. **module_categories** - 模块分类（桌面端、移动端、公共模块）
2. **modules** - 模块主表
3. **sub_functions** - 子功能表（模块下的具体功能项）
4. **dependencies** - 依赖关系表
5. **technology_research** - 技术预研项表
6. **data_initialization** - 数据初始化项表

## 使用示例

### 添加新模块

```python
import sqlite3

conn = sqlite3.connect('workload_estimation.db')
cursor = conn.cursor()

# 插入模块
cursor.execute("""
    INSERT INTO modules (category_id, module_code, module_name, file_path, 
                        description, optimistic, most_likely, pessimistic, expected)
    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
""", (1, '19-new-module', '新模块', 'desktop/19-new-module.md', 
      '模块描述', 10, 15, 20, 15.0))

conn.commit()
conn.close()
```

### 更新模块数据

```python
import sqlite3

conn = sqlite3.connect('workload_estimation.db')
cursor = conn.cursor()

# 更新期望值
cursor.execute("""
    UPDATE modules 
    SET expected = ?, updated_at = CURRENT_TIMESTAMP
    WHERE module_code = ?
""", (16.5, '01-basic-module'))

conn.commit()
conn.close()
```

## 优势

1. **数据集中管理** - 所有工作量数据存储在数据库中，便于管理和查询
2. **自动生成文档** - 运行脚本即可生成最新的Markdown文档
3. **数据一致性** - 避免手动维护多个文件导致的数据不一致
4. **易于扩展** - 可以轻松添加新的字段和功能
5. **版本控制友好** - 数据库文件可以纳入版本控制

## Web界面功能

### 主要功能

1. **模块管理**
   - 查看所有模块列表（按分类分组）
   - 添加新模块
   - 编辑模块信息
   - 删除模块
   - 查看模块详情

2. **子功能管理**
   - 在模块详情页添加子功能
   - 编辑子功能信息
   - 删除子功能
   - 自动计算期望值

3. **统计信息**
   - 总模块数
   - 总工作量（人天）
   - 总子功能数
   - 按分类统计

4. **文档生成**
   - 一键生成所有Markdown文件
   - 自动覆盖现有文件

### 界面特点

- 响应式设计，支持移动端访问
- 实时计算期望值（E = (O + 4M + P) / 6）
- 友好的错误提示和成功提示
- 数据验证和确认对话框

## 后续计划

- [x] 开发Web界面，方便可视化编辑数据
- [ ] 开发数据导入脚本，将现有MD文件数据导入数据库
- [ ] 添加数据验证和约束
- [ ] 支持导出Excel报表
- [ ] 添加数据变更历史记录
- [ ] 添加依赖关系可视化
- [ ] 支持批量导入/导出

## 📚 文档索引

### 核心文档
- [README.md](README.md) - 本文件，系统概述和快速开始
- [QUICK_START.md](QUICK_START.md) - 快速开始指南

### LLM功能文档
- [LLM快速开始](docs/llm/LLM_QUICK_START.md) - LLM功能快速入门
- [LLM配置指南](docs/llm/LLM_CONFIG_GUIDE.md) - LLM配置详细说明
- [LLM使用指南](docs/llm/LLM_USAGE_GUIDE.md) - LLM功能使用说明
- [LLM调试指南](docs/llm/LLM_DEBUG_GUIDE.md) - LLM问题排查和调试
- [LLM模块结构](docs/llm/LLM_MODULE_STRUCTURE.md) - LLM模块架构说明

### 功能使用指南
- [Flask使用指南](docs/guides/FLASK_GUIDE.md) - Flask Web服务使用说明
- [数据导入指南](docs/guides/IMPORT_GUIDE.md) - 从Markdown文件导入数据
- [重复检查指南](docs/guides/DUPLICATE_CHECK_GUIDE.md) - 模块重复检查机制说明
- [多系统使用说明](docs/guides/多系统使用说明.md) - 多系统隔离功能说明

## 注意事项

- 数据库文件 `workload_estimation.db` 建议纳入版本控制
- 修改数据后需要运行 `generate_md.py` 重新生成文档
- 建议在生成文档前备份现有MD文件

