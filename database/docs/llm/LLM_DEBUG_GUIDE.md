# LLM调试指南

## 日志系统

系统已集成详细的日志记录功能，可以帮助您快速定位LLM API调用问题。

## 日志级别

- **INFO**: 关键操作信息（如开始生成、成功完成）
- **DEBUG**: 详细的调试信息（如配置信息、响应详情）
- **WARNING**: 警告信息（如缺少某些字段）
- **ERROR**: 错误信息（如API调用失败、JSON解析失败）

## 查看日志

### 方式1：控制台输出（开发环境）

当Flask应用以调试模式运行时，日志会直接输出到控制台：

```bash
python app.py
```

您会看到类似以下的日志：

```
2024-01-01 10:00:00 - llm_service - INFO - 开始生成模块信息 - 模块名称: 用户管理, 分类: 基础模块
2024-01-01 10:00:01 - llm_service - DEBUG - 配置信息 - API地址: https://api.openai.com/v1, 模型: gpt-3.5-turbo, API密钥: 已设置
2024-01-01 10:00:02 - llm_service - INFO - 正在调用LLM API - 模型: gpt-3.5-turbo, prompt长度: 1234
2024-01-01 10:00:05 - llm_service - ERROR - LLM返回的内容为空。响应详情: id=chatcmpl-xxx, model=gpt-3.5-turbo, choices数量=1
```

### 方式2：日志文件（生产环境）

如果需要将日志保存到文件，可以修改 `llm_service.py` 中的日志配置：

```python
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler('llm_service.log', encoding='utf-8'),
        logging.StreamHandler()
    ]
)
```

## 常见错误及解决方案

### 错误1: "LLM返回的内容为空"

**日志示例：**
```
ERROR - LLM返回的内容为空。响应详情: id=chatcmpl-xxx, model=gpt-3.5-turbo, choices数量=1
DEBUG - 完整响应对象: <ChatCompletion object>
DEBUG - Message对象: <ChatCompletionMessage object>
```

**可能原因：**
1. API密钥无效或过期
2. API地址配置错误
3. 模型名称不正确（特别是自定义模型）
4. 网络连接问题
5. API服务暂时不可用

**解决方案：**
1. 检查API密钥是否正确
2. 检查API地址是否正确（特别是使用本地模型时）
3. 检查模型名称是否正确
4. 检查网络连接
5. 查看完整的错误日志获取更多信息

### 错误2: "API响应格式异常"

**日志示例：**
```
ERROR - API响应格式异常: 缺少choices字段。响应对象: <Response object>
```

**可能原因：**
1. API服务返回了非标准格式
2. 使用了不兼容的API服务

**解决方案：**
1. 检查API服务是否兼容OpenAI API格式
2. 查看日志中的完整响应对象

### 错误3: "无法连接到OpenAI API"

**日志示例：**
```
ERROR - 无法连接到OpenAI API: Connection refused，请检查网络连接和API地址配置
```

**可能原因：**
1. 网络连接问题
2. API地址配置错误
3. 防火墙阻止连接

**解决方案：**
1. 检查网络连接
2. 验证API地址是否正确
3. 检查防火墙设置

### 错误4: "LLM返回的内容不是有效的JSON"

**日志示例：**
```
ERROR - JSON解析失败: Expecting value: line 1 column 1 (char 0)
ERROR - JSON内容: {前500字符的内容}
```

**可能原因：**
1. LLM返回的内容格式不正确
2. 返回的内容包含非JSON文本

**解决方案：**
1. 查看日志中的"JSON内容"部分
2. 检查prompt是否要求返回纯JSON
3. 可能需要调整prompt

## 调试步骤

### 步骤1：检查配置

查看日志中的配置信息：
```
DEBUG - 配置信息 - API地址: https://api.openai.com/v1, 模型: gpt-3.5-turbo, API密钥: 已设置
```

确保：
- API地址正确
- 模型名称正确
- API密钥已设置

### 步骤2：检查API调用

查看日志中的API调用信息：
```
INFO - 正在调用LLM API - 模型: gpt-3.5-turbo, prompt长度: 1234
DEBUG - API调用成功 - 响应ID: chatcmpl-xxx
```

如果这里失败，检查：
- 网络连接
- API密钥有效性
- API服务状态

### 步骤3：检查响应内容

查看日志中的响应详情：
```
DEBUG - 响应内容类型: <class 'str'>, 长度: 1234
INFO - 成功获取LLM响应，内容长度: 1234
```

如果内容为空，查看：
- 完整的响应对象（DEBUG级别）
- Message对象的属性

### 步骤4：检查JSON解析

查看日志中的JSON解析信息：
```
DEBUG - 开始解析JSON，内容前100字符: {...}
DEBUG - 从响应中提取到JSON，长度: 1234
```

如果解析失败，查看：
- JSON内容（前500字符）
- 原始内容（前500字符）

## 启用详细日志

如果需要更详细的日志信息，可以修改日志级别：

```python
logging.basicConfig(
    level=logging.DEBUG,  # 改为DEBUG级别
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
```

## 日志示例

### 成功调用示例

```
2024-01-01 10:00:00 - llm_service - INFO - 开始生成模块信息 - 模块名称: 用户管理, 分类: 基础模块
2024-01-01 10:00:00 - llm_service - DEBUG - 配置信息 - API地址: https://api.openai.com/v1, 模型: gpt-3.5-turbo, API密钥: 已设置
2024-01-01 10:00:00 - llm_service - DEBUG - OpenAI客户端初始化成功 - base_url: https://api.openai.com/v1
2024-01-01 10:00:00 - llm_service - INFO - 正在调用LLM API - 模型: gpt-3.5-turbo, prompt长度: 1234
2024-01-01 10:00:05 - llm_service - DEBUG - API调用成功 - 响应ID: chatcmpl-xxx
2024-01-01 10:00:05 - llm_service - DEBUG - 响应内容类型: <class 'str'>, 长度: 1234
2024-01-01 10:00:05 - llm_service - INFO - 成功获取LLM响应，内容长度: 1234
2024-01-01 10:00:05 - llm_service - DEBUG - 开始解析JSON，内容前100字符: {"module": {"description": "...", "optimistic": 10, ...
2024-01-01 10:00:05 - llm_service - DEBUG - 从响应中提取到JSON，长度: 1200
2024-01-01 10:00:05 - llm_service - DEBUG - JSON解析成功，结果类型: <class 'dict'>
2024-01-01 10:00:05 - llm_service - INFO - 模块信息生成成功 - 子功能数量: 4
```

### 失败调用示例

```
2024-01-01 10:00:00 - llm_service - INFO - 开始生成模块信息 - 模块名称: 测试模块, 分类: 
2024-01-01 10:00:00 - llm_service - DEBUG - 配置信息 - API地址: https://api.openai.com/v1, 模型: gpt-3.5-turbo, API密钥: 已设置
2024-01-01 10:00:00 - llm_service - INFO - 正在调用LLM API - 模型: gpt-3.5-turbo, prompt长度: 1234
2024-01-01 10:00:05 - llm_service - DEBUG - API调用成功 - 响应ID: chatcmpl-xxx
2024-01-01 10:00:05 - llm_service - DEBUG - 响应内容类型: <class 'NoneType'>, 长度: 0
2024-01-01 10:00:05 - llm_service - ERROR - LLM返回的内容为空。响应详情: id=chatcmpl-xxx, model=gpt-3.5-turbo, choices数量=1
2024-01-01 10:00:05 - llm_service - DEBUG - 完整响应对象: <ChatCompletion object at 0x...>
2024-01-01 10:00:05 - llm_service - DEBUG - Message对象: <ChatCompletionMessage object at 0x...>
2024-01-01 10:00:05 - llm_service - DEBUG - Message对象属性: ['content', 'role', 'function_call', ...]
```

## 获取帮助

如果问题仍然无法解决，请提供：
1. 完整的错误日志
2. 配置信息（隐藏API密钥）
3. 使用的模型和API地址
4. 网络环境信息

