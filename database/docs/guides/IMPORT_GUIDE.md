# 工作量估算数据导入指南

本指南说明如何将Markdown文件中的工作量估算信息导入到数据库中。

## 方法一：使用Python脚本直接导入

### 1. 导入所有Markdown文件

运行以下命令，会自动扫描并导入所有 `desktop/`、`mobile/` 和 `common/` 目录下的Markdown文件：

```bash
cd database
python import_from_markdown.py
```

### 2. 导入单个文件（编程方式）

```python
from import_from_markdown import parse_markdown_file, import_to_database

# 解析Markdown文件
module_info = parse_markdown_file('desktop/01-basic-module.md')

# 导入到数据库
import_to_database('workload_estimation.db', module_info)
```

## 方法二：通过Flask API接口导入

### 1. 启动Flask应用

```bash
cd database
python app.py
```

应用将在 `http://localhost:5000` 启动。

### 2. 导入所有Markdown文件

使用POST请求调用API：

```bash
curl -X POST http://localhost:5000/api/import/markdown
```

或使用Python requests：

```python
import requests

response = requests.post('http://localhost:5000/api/import/markdown')
result = response.json()
print(result)
```

### 3. 导入单个模块

```python
import requests

# 导入单个模块
data = {
    'file_path': 'desktop/01-basic-module.md'  # 相对路径或绝对路径
}

response = requests.post(
    'http://localhost:5000/api/import/module',
    json=data
)

result = response.json()
print(result)
```

## API接口说明

### POST /api/import/markdown

导入所有Markdown文件到数据库。

**请求方式**: POST  
**请求体**: 无

**响应示例**:
```json
{
    "success": true,
    "message": "Markdown文件导入成功！",
    "output": "找到 35 个Markdown文件\n\n✓ 成功导入模块: 基础模块 (01-basic-module)\n..."
}
```

### POST /api/import/module

导入单个模块的Markdown文件。

**请求方式**: POST  
**Content-Type**: application/json

**请求体**:
```json
{
    "file_path": "desktop/01-basic-module.md"
}
```

**响应示例**:
```json
{
    "success": true,
    "message": "模块 基础模块 导入成功",
    "module": {
        "code": "01-basic-module",
        "name": "基础模块",
        "expected": 26.6,
        "sub_functions_count": 5
    }
}
```

## 数据解析规则

脚本会自动从Markdown文件中提取以下信息：

### 模块信息
- **模块代码**: 从文件名提取（如 `01-basic-module.md` → `01-basic-module`）
- **模块名称**: 从文件标题提取（如 `# 桌面端 - 基础模块工作量估算` → `基础模块`）
- **分类**: 根据文件路径自动判断（`desktop/` → 桌面端，`mobile/` → 移动端，`common/` → 公共模块）
- **工作量估算**: 从"工作量汇总"表格中提取，或计算所有子功能的总和

### 子功能信息
每个子功能块（`### 序号. 功能名称 (期望值: X人天)`）会提取：
- **功能名称**: 从标题提取
- **功能概述**: 从"功能概述"部分提取
- **具体工作内容**: 从"具体工作内容"部分提取
- **技术要点**: 从"技术要点"部分提取
- **风险点**: 从"风险点"部分提取
- **工作量估算**: 从估算表格中提取（乐观、最可能、悲观、期望值）

## 注意事项

1. **数据库初始化**: 导入前请确保数据库已初始化（运行 `python init_db.py`）
2. **文件路径**: 使用相对路径时，相对于项目根目录
3. **数据覆盖**: 如果模块已存在，会更新现有数据；子功能会先删除再重新插入
4. **期望值计算**: 如果Markdown中没有期望值，会自动计算：`E = (O + 4M + P) / 6`

## 示例：完整导入流程

```bash
# 1. 初始化数据库（如果还没有）
cd database
python init_db.py

# 2. 导入所有Markdown文件
python import_from_markdown.py

# 3. 启动Web应用查看结果
python app.py
```

然后在浏览器中访问 `http://localhost:5000` 查看导入的数据。

## 故障排查

### 问题：找不到数据库文件
**解决**: 先运行 `python init_db.py` 初始化数据库

### 问题：导入失败，提示文件不存在
**解决**: 检查文件路径是否正确，确保Markdown文件在 `desktop/`、`mobile/` 或 `common/` 目录下

### 问题：数据解析不完整
**解决**: 检查Markdown文件格式是否符合规范，确保包含必要的章节和表格

