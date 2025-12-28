# LLM模块结构说明

## 文件拆分说明

原来的 `llm_service.py` 文件（1496行）已按照职责拆分为以下模块：

### 1. `llm_config.py` - 配置管理模块
- **职责**: 管理LLM API配置（读取、保存）
- **函数**:
  - `get_llm_config()` - 获取LLM配置
  - `save_llm_config()` - 保存LLM配置

### 2. `llm_utils.py` - 工具函数模块
- **职责**: 提供通用的工具函数
- **函数**:
  - `try_fix_json()` - 尝试修复JSON格式错误
  - `fix_json_chars()` - 修复JSON中的全角字符

### 3. `llm_base.py` - 基础模块
- **职责**: 提供通用的LLM客户端初始化和JSON解析功能
- **函数**:
  - `create_openai_client()` - 创建OpenAI客户端
  - `parse_llm_json_response()` - 解析LLM返回的JSON响应

### 4. `llm_module_generator.py` - 模块信息生成器
- **职责**: 生成模块和子功能信息
- **函数**:
  - `generate_module_info()` - 使用LLM生成模块信息

### 5. `llm_subfunction_generator.py` - 子功能信息生成器
- **职责**: 生成单个子功能的详细信息
- **函数**:
  - `generate_sub_function_info()` - 使用LLM生成单个子功能信息

### 6. `llm_topology_generator.py` - 拓扑排序生成器
- **职责**: 生成模块拓扑排序建议
- **函数**:
  - `generate_topology_sort()` - 使用LLM生成拓扑排序建议

### 7. `llm_service.py` - 统一入口（向后兼容）
- **职责**: 提供统一的导入接口，保持向后兼容
- **导出**: 所有公开函数，确保现有代码无需修改

## 模块依赖关系

```
llm_service.py (统一入口)
    ├── llm_config.py (配置管理)
    ├── llm_module_generator.py
    │   ├── llm_base.py
    │   │   ├── llm_config.py
    │   │   └── llm_utils.py
    ├── llm_subfunction_generator.py
    │   ├── llm_base.py
    │   │   ├── llm_config.py
    │   │   └── llm_utils.py
    └── llm_topology_generator.py
        └── llm_base.py
            ├── llm_config.py
            └── llm_utils.py
```

## 使用方式

### 向后兼容（推荐）
```python
from llm_service import (
    generate_module_info,
    generate_sub_function_info,
    generate_topology_sort,
    get_llm_config,
    save_llm_config
)
```

### 直接导入（可选）
```python
from llm_module_generator import generate_module_info
from llm_subfunction_generator import generate_sub_function_info
from llm_topology_generator import generate_topology_sort
from llm_config import get_llm_config, save_llm_config
```

## 优势

1. **职责单一**: 每个模块只负责一个特定功能
2. **易于维护**: 文件更小，更容易理解和修改
3. **易于测试**: 可以单独测试每个模块
4. **易于扩展**: 添加新功能时只需创建新的生成器模块
5. **向后兼容**: 现有代码无需修改，继续使用 `llm_service` 导入

## 文件大小对比

- **原文件**: `llm_service.py` - 1496行
- **拆分后**:
  - `llm_config.py` - ~80行
  - `llm_utils.py` - ~50行
  - `llm_base.py` - ~120行
  - `llm_module_generator.py` - ~180行
  - `llm_subfunction_generator.py` - ~200行
  - `llm_topology_generator.py` - ~130行
  - `llm_service.py` - ~20行（统一入口）

每个文件都更加专注和易于管理。

