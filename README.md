# 工作量估算系统

## 📖 项目简介

本项目是一个通用的工作量估算系统，采用**三点估计法（Three-Point Estimation）**进行工作量估算，帮助项目团队科学、准确地评估开发工作量。系统适用于任何软件项目的开发工作量估算和管理。

### 核心特性

- 📊 **科学估算方法**：采用三点估计法（乐观值、最可能值、悲观值）计算期望工作量
- 🗂️ **模块化组织**：支持按分类（如桌面端、移动端、公共模块等）组织管理模块
- 💾 **数据库管理**：使用SQLite数据库集中管理工作量数据
- 🌐 **Web界面**：提供友好的Web界面进行数据管理和文档生成
- 📝 **自动生成文档**：从数据库自动生成Markdown格式的工作量估算文档
- 🤖 **AI辅助功能**（可选）：支持使用LLM进行工作量估算和模块生成

## 📁 项目结构

```
ver1-work-cal/
├── database/              # ⭐ 核心代码目录（主要代码）
│   ├── app.py            # Flask Web应用主程序
│   ├── schema.sql        # 数据库表结构定义
│   ├── init_db.py        # 数据库初始化脚本
│   ├── generate_md.py    # Markdown文档生成脚本
│   ├── requirements.txt  # Python依赖包列表
│   ├── templates/        # Web界面模板
│   ├── static/           # 静态资源文件
│   └── ...               # 其他工具脚本和文档
│
├── desktop/              # 示例数据：桌面端功能模块文档（可删除或替换）
├── mobile/               # 示例数据：移动端功能模块文档（可删除或替换）
├── common/               # 示例数据：公共模块文档（可删除或替换）
├── 00-main-report.md     # 示例数据：主报告文件（可删除或替换）
├── 功能开发拓扑顺序.md    # 示例数据：功能开发顺序指南（可删除或替换）
└── README.md             # 本文件
```

> **注意**：`desktop/`、`mobile/`、`common/` 等目录包含的是示例数据，你可以删除它们或替换为你自己的项目数据。**`database/` 目录才是系统的核心代码。**

## 🚀 快速开始

### 环境要求

- Python 3.7+
- pip

### 安装步骤

1. **克隆项目**

```bash
git clone <repository-url>
cd ver1-work-cal
```

2. **进入核心代码目录并安装依赖**

```bash
cd database
pip install -r requirements.txt
```

3. **初始化数据库**

```bash
python init_db.py
```

4. **配置LLM（可选）**

如果需要使用AI辅助功能，复制配置文件模板：

```bash
cp llm_config.json.example llm_config.json
```

然后编辑 `llm_config.json` 填入你的配置信息。

5. **启动Web服务**

```bash
python app.py
```

访问 http://localhost:5000 使用Web界面管理数据。

## 📊 使用方法

### 方式一：使用Web界面（推荐）

1. 启动Web服务后，在浏览器中访问 http://localhost:5000
2. 通过Web界面添加、编辑、删除模块和子功能
3. 点击"生成Markdown文档"按钮，自动生成所有文档

### 方式二：使用命令行

1. 直接编辑数据库或使用导入脚本导入数据
2. 运行生成脚本：

```bash
python generate_md.py
```

## 📈 估算方法

采用**三点估计法（Three-Point Estimation）**：

- **O (Optimistic)**: 乐观估计 - 最理想情况下的人天数
- **M (Most Likely)**: 最可能估计 - 最可能的人天数
- **P (Pessimistic)**: 悲观估计 - 最坏情况下的人天数
- **E (Expected)**: 期望值 = (O + 4M + P) / 6

**单位**: 人天（1人天 = 8小时）

## 📚 文档说明

### 核心文档
- **[数据库系统README](database/README.md)**: 核心系统的详细使用说明（**必读**）
- **[快速开始指南](database/QUICK_START.md)**: 快速上手指南

### LLM功能文档
- **[LLM快速开始](database/docs/llm/LLM_QUICK_START.md)**: LLM功能快速入门
- **[LLM配置指南](database/docs/llm/LLM_CONFIG_GUIDE.md)**: AI辅助功能的配置说明
- **[LLM使用指南](database/docs/llm/LLM_USAGE_GUIDE.md)**: AI功能使用说明
- **[LLM调试指南](database/docs/llm/LLM_DEBUG_GUIDE.md)**: LLM问题排查和调试

### 功能使用指南
- **[数据导入指南](database/docs/guides/IMPORT_GUIDE.md)**: 如何从Markdown文件导入数据
- **[Flask使用指南](database/docs/guides/FLASK_GUIDE.md)**: Flask Web服务使用说明
- **[重复检查指南](database/docs/guides/DUPLICATE_CHECK_GUIDE.md)**: 模块重复检查机制说明
- **[多系统使用说明](database/docs/guides/多系统使用说明.md)**: 多系统隔离功能说明

> **注意**：根目录下的 `00-main-report.md` 和 `功能开发拓扑顺序.md` 是示例数据，你可以删除或替换。

## 🛠️ 技术栈

- **后端**: Python 3.7+, Flask
- **数据库**: SQLite
- **前端**: HTML, CSS, JavaScript (原生)
- **文档**: Markdown

## 📝 使用指南

### 开始使用

1. **初始化数据库**：运行 `python init_db.py` 创建数据库
2. **启动Web服务**：运行 `python app.py` 启动Web界面
3. **添加你的项目数据**：通过Web界面或导入脚本添加你的项目模块

### 添加新模块

1. 通过Web界面添加，或直接操作数据库
2. 运行 `generate_md.py` 生成文档
3. 文档会自动生成到对应的目录（根据你配置的分类）

### 数据导入

支持从Markdown文件导入数据，详见 [database/IMPORT_GUIDE.md](database/IMPORT_GUIDE.md)

### 自定义分类

系统默认支持"桌面端"、"移动端"、"公共模块"等分类，你可以在数据库中修改 `module_categories` 表来自定义分类。

## 🤝 贡献指南

欢迎提交Issue和Pull Request！

## 📄 许可证

[请在此添加许可证信息]

## 👥 作者

[请在此添加作者信息]

## 🔗 相关链接

### 核心文档
- [数据库系统文档](database/README.md) - **核心系统说明**
- [快速开始指南](database/QUICK_START.md) - 快速上手

### LLM功能
- [LLM快速开始](database/docs/llm/LLM_QUICK_START.md) - LLM功能快速入门
- [LLM配置指南](database/docs/llm/LLM_CONFIG_GUIDE.md) - AI功能配置（可选）
- [LLM使用指南](database/docs/llm/LLM_USAGE_GUIDE.md) - AI功能使用说明（可选）

### 功能指南
- [数据导入指南](database/docs/guides/IMPORT_GUIDE.md) - 数据导入方法
- [Flask使用指南](database/docs/guides/FLASK_GUIDE.md) - Flask服务说明
- [重复检查指南](database/docs/guides/DUPLICATE_CHECK_GUIDE.md) - 重复检查功能
- [多系统使用说明](database/docs/guides/多系统使用说明.md) - 多系统功能说明

## 💡 使用场景

本系统适用于：
- 软件项目开发工作量估算
- 项目计划和资源分配
- 开发进度跟踪和管理
- 工作量数据分析和报告生成

你可以根据实际项目需求，自定义模块分类、字段和文档模板。

