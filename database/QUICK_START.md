# 快速开始指南

## 三步快速上手

### 步骤1：初始化数据库

```bash
cd database
python init_db.py
```

这将创建 `workload_estimation.db` 数据库文件。

### 步骤2：导入示例数据（可选）

```bash
python import_sample_data.py
```

这将导入基础模块的示例数据，用于测试。

### 步骤3：生成Markdown文件

```bash
python generate_md.py
```

这将从数据库读取数据并生成所有Markdown文件到项目根目录。

## 完整工作流程

### 1. 添加新模块

```python
import sqlite3

conn = sqlite3.connect('database/workload_estimation.db')
cursor = conn.cursor()

# 获取分类ID
cursor.execute("SELECT id FROM module_categories WHERE code = 'desktop'")
category_id = cursor.fetchone()[0]

# 插入模块
cursor.execute("""
    INSERT INTO modules (
        category_id, module_code, module_name, file_path, description,
        optimistic, most_likely, pessimistic, expected, priority, sort_order
    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
""", (
    category_id, '19-new-module', '新模块', 'desktop/19-new-module.md',
    '模块描述', 10, 15, 20, 15.0, 'P1', 19
))

# 插入子功能
module_id = cursor.lastrowid
cursor.execute("""
    INSERT INTO sub_functions (
        module_id, function_name, function_code, overview, work_content,
        technical_points, risk_points, optimistic, most_likely, pessimistic, expected
    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
""", (
    module_id, '功能1', 'func1', '功能概述', '工作内容',
    '技术要点', '风险点', 3, 5, 8, 5.2
))

conn.commit()
conn.close()
```

### 2. 更新模块数据

```python
import sqlite3

conn = sqlite3.connect('database/workload_estimation.db')
cursor = conn.cursor()

# 更新期望值（会自动计算）
cursor.execute("""
    UPDATE modules 
    SET optimistic = ?, most_likely = ?, pessimistic = ?,
        expected = (optimistic + 4 * most_likely + pessimistic) / 6,
        updated_at = CURRENT_TIMESTAMP
    WHERE module_code = ?
""", (12, 15, 20, '01-basic-module'))

conn.commit()
conn.close()
```

### 3. 重新生成文档

```bash
python generate_md.py
```

## 常用SQL查询

### 查看所有模块

```sql
SELECT m.module_name, m.expected, c.name as category
FROM modules m
JOIN module_categories c ON m.category_id = c.id
ORDER BY c.sort_order, m.sort_order;
```

### 查看模块及其子功能

```sql
SELECT m.module_name, sf.function_name, sf.expected
FROM modules m
LEFT JOIN sub_functions sf ON m.id = sf.module_id
WHERE m.module_code = '01-basic-module'
ORDER BY sf.sort_order;
```

### 统计各分类工作量

```sql
SELECT c.name, SUM(m.expected) as total
FROM modules m
JOIN module_categories c ON m.category_id = c.id
GROUP BY c.id, c.name;
```

## 注意事项

1. **数据修改后必须重新生成文档** - 修改数据库后运行 `generate_md.py`
2. **备份现有文件** - 首次使用前建议备份现有MD文件
3. **版本控制** - 数据库文件可以纳入Git，但建议定期备份

## 故障排查

### 问题：找不到数据库文件

**解决**：先运行 `python init_db.py` 初始化数据库

### 问题：生成的文件格式不对

**解决**：检查数据库中的数据是否完整，特别是文本字段

### 问题：期望值计算错误

**解决**：期望值公式为 `(O + 4M + P) / 6`，确保O、M、P字段都有值

## 下一步

- 查看 [README.md](README.md) 了解详细文档
- 查看 [schema.sql](schema.sql) 了解数据库结构
- 根据需要修改 `generate_md.py` 自定义输出格式

