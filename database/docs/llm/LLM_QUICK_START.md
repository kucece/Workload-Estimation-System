# LLM智能填充 - 快速开始

## 3步快速配置

### 步骤1：安装依赖

```bash
cd database
pip install -r requirements.txt
```

### 步骤2：配置API密钥（推荐Web界面配置）

**方式A：Web界面配置（最简单）⭐**

1. 启动Flask应用：`python app.py`
2. 访问 http://localhost:5000
3. 点击导航栏"系统" → "LLM配置"
4. 填写API密钥并保存

**方式B：配置文件**

在 `database` 目录下创建 `llm_config.json`：

```json
{
  "api_key": "your-api-key-here",
  "api_base": "https://api.openai.com/v1",
  "model": "gpt-3.5-turbo"
}
```

**方式C：环境变量**

```bash
export OPENAI_API_KEY=your-api-key-here
```

### 步骤3：测试配置

```bash
python test_llm.py
```

或者在Web界面点击"测试配置"按钮。

## 使用方法

### 在Web界面中使用

1. **新建模块时**：
   - 输入模块名称
   - 点击"AI智能填充"按钮
   - 等待生成完成
   - 检查并调整内容
   - 保存

2. **添加子功能时**：
   - 输入功能名称
   - 点击"AI填充"按钮
   - 等待生成完成
   - 检查并调整内容
   - 保存

## 常见问题

**Q: 提示"未设置OPENAI_API_KEY"？**  
A: 确保已设置环境变量，并重启Flask应用。

**Q: API调用失败？**  
A: 检查API密钥是否正确，网络是否正常。

**Q: 生成的内容不满意？**  
A: 可以多次生成，或手动调整。提供更详细的描述有助于生成更好的内容。

## 更多信息

详细文档请参考：`LLM_USAGE_GUIDE.md`

