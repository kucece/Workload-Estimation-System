# LLM配置指南

## 配置位置说明

LLM配置支持三种方式，按优先级从高到低：

### 1. 配置文件 `llm_config.json`（推荐）⭐

**位置：** `database/llm_config.json`

**配置方式：**
- **Web界面配置**（最简单）：
  1. 启动Flask应用
  2. 访问 http://localhost:5000
  3. 点击导航栏"系统" → "LLM配置"
  4. 填写配置信息并保存

- **手动创建配置文件**：
  ```json
  {
    "api_key": "your-api-key-here",
    "api_base": "https://api.openai.com/v1",
    "model": "gpt-3.5-turbo"
  }
  ```

**优点：**
- 配置持久化，重启后仍然有效
- 可以通过Web界面方便地修改
- 不需要每次启动都设置环境变量

### 2. 环境变量

**Windows:**
```cmd
set OPENAI_API_KEY=your-api-key-here
set OPENAI_API_BASE=https://api.openai.com/v1
set OPENAI_MODEL=gpt-3.5-turbo
```

**Linux/Mac:**
```bash
export OPENAI_API_KEY=your-api-key-here
export OPENAI_API_BASE=https://api.openai.com/v1
export OPENAI_MODEL=gpt-3.5-turbo
```

**优点：**
- 适合临时测试
- 不会在代码仓库中暴露密钥

**缺点：**
- 每次重启终端需要重新设置
- 不适合生产环境

### 3. 默认值

如果以上两种方式都未配置，将使用默认值：
- `api_base`: `https://api.openai.com/v1`
- `model`: `gpt-3.5-turbo`
- `api_key`: `None`（会导致功能不可用）

## 配置参数说明

### api_key（必需）

OpenAI API密钥，格式通常为 `sk-...`

**获取方式：**
1. 访问 https://platform.openai.com/api-keys
2. 登录OpenAI账号
3. 创建新的API密钥

### api_base（可选）

API服务的基础地址。

**常用值：**
- OpenAI官方：`https://api.openai.com/v1`
- Azure OpenAI：`https://your-resource.openai.azure.com/`
- 本地Ollama：`http://localhost:11434/v1`
- 其他兼容服务：根据服务提供商文档

### model（可选）

要使用的模型名称。

**OpenAI官方模型：**
- `gpt-3.5-turbo`（推荐，成本低）
- `gpt-4`（质量高，成本高）
- `gpt-4-turbo`
- `gpt-4o`

**本地模型（如Ollama）：**
- `llama2`
- `mistral`
- `codellama`
- 其他已安装的模型名称

## 使用本地模型（Ollama示例）

1. **安装Ollama：**
   ```bash
   # 访问 https://ollama.ai 下载安装
   ```

2. **启动模型：**
   ```bash
   ollama serve
   ollama pull llama2
   ```

3. **配置：**
   在Web界面或配置文件中设置：
   ```json
   {
     "api_key": "not-needed",
     "api_base": "http://localhost:11434/v1",
     "model": "llama2"
   }
   ```

## 配置验证

### Web界面测试

1. 进入"LLM配置"页面
2. 填写配置信息
3. 点击"测试配置"按钮
4. 如果显示"配置测试成功"，说明配置正确

### 命令行测试

```bash
python test_llm.py
```

## 常见问题

### Q: 配置文件在哪里？

A: `database/llm_config.json`。如果不存在，可以通过Web界面创建。

### Q: 配置后仍然提示"未配置API密钥"？

A: 
1. 检查配置文件格式是否正确（JSON格式）
2. 确认API密钥字段不为空
3. 重启Flask应用使配置生效

### Q: 如何切换不同的API服务？

A: 修改 `api_base` 和 `model` 参数即可。例如切换到Azure OpenAI或本地模型。

### Q: 配置文件安全吗？

A: 
- 配置文件包含敏感信息（API密钥）
- 建议将 `llm_config.json` 添加到 `.gitignore` 中
- 不要将配置文件提交到代码仓库

### Q: 可以同时使用多个配置吗？

A: 当前版本只支持一个配置。如果需要切换，可以：
1. 修改配置文件
2. 或使用环境变量临时覆盖

## 配置示例

### 示例1：OpenAI官方API

```json
{
  "api_key": "sk-xxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx",
  "api_base": "https://api.openai.com/v1",
  "model": "gpt-3.5-turbo"
}
```

### 示例2：Azure OpenAI

```json
{
  "api_key": "your-azure-key",
  "api_base": "https://your-resource.openai.azure.com/",
  "model": "gpt-35-turbo"
}
```

### 示例3：本地Ollama

```json
{
  "api_key": "not-needed",
  "api_base": "http://localhost:11434/v1",
  "model": "llama2"
}
```

## 安全建议

1. **不要提交配置文件到Git：**
   ```bash
   echo "llm_config.json" >> .gitignore
   ```

2. **使用环境变量（生产环境）：**
   在生产环境中，建议使用环境变量或密钥管理服务，而不是配置文件。

3. **定期轮换API密钥：**
   定期更换API密钥以提高安全性。

