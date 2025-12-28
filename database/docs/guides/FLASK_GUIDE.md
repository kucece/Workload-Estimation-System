# Flask Web界面使用指南

## 🚀 快速启动

### Windows用户

1. **安装依赖**
   ```bash
   pip install -r requirements.txt
   ```

2. **启动服务**
   ```bash
   run.bat
   ```
   或者直接运行：
   ```bash
   python app.py
   ```

3. **访问界面**
   打开浏览器访问：http://localhost:5000

### Linux/Mac用户

1. **安装依赖**
   ```bash
   pip3 install -r requirements.txt
   ```

2. **启动服务**
   ```bash
   chmod +x run.sh
   ./run.sh
   ```
   或者直接运行：
   ```bash
   python3 app.py
   ```

3. **访问界面**
   打开浏览器访问：http://localhost:5000

## 📋 功能说明

### 1. 首页（模块列表）

- **统计卡片**：显示总模块数、总工作量、总子功能数
- **分类展示**：按桌面端、移动端、公共模块分类显示
- **快速操作**：新建模块、生成MD文件

### 2. 模块详情页

- **模块信息**：查看模块的详细信息
- **子功能列表**：查看和管理模块下的所有子功能
- **快速操作**：编辑模块、删除模块、添加子功能

### 3. 新建/编辑模块

- **基本信息**：分类、模块代码、模块名称、文件路径
- **工作量估算**：乐观(O)、最可能(M)、悲观(P)，自动计算期望值(E)
- **其他信息**：描述、优先级、排序

### 4. 添加/编辑子功能

- **功能信息**：功能名称、功能代码
- **工作量估算**：自动计算期望值
- **详细信息**：功能概述、工作内容、技术要点、风险点

### 5. 生成Markdown文件

- 点击导航栏的"生成MD文件"按钮
- 系统会自动调用 `generate_md.py` 脚本
- 生成的文件会保存到项目根目录

## 💡 使用技巧

### 自动计算期望值

在输入乐观(O)、最可能(M)、悲观(P)值时，系统会自动计算期望值：
```
期望值(E) = (O + 4M + P) / 6
```

### 批量操作

- 可以快速添加多个子功能
- 支持编辑和删除操作
- 所有操作都有确认提示

### 数据验证

- 必填字段会自动验证
- 数字字段支持小数
- 模块代码创建后不可修改

## 🔧 常见问题

### Q: 启动时提示数据库不存在？

**A**: 运行 `python init_db.py` 初始化数据库。

### Q: 如何导入现有数据？

**A**: 目前需要手动在Web界面中添加，或者使用 `import_sample_data.py` 导入示例数据。

### Q: 生成的MD文件在哪里？

**A**: 在项目根目录（work-cal文件夹）下，保持原有的文件结构。

### Q: 如何修改端口？

**A**: 编辑 `app.py` 文件，修改最后一行：
```python
app.run(debug=True, host='0.0.0.0', port=5000)  # 修改port参数
```

### Q: 如何部署到生产环境？

**A**: 建议使用 Gunicorn 或 uWSGI：
```bash
pip install gunicorn
gunicorn -w 4 -b 0.0.0.0:5000 app:app
```

## 📝 开发说明

### 项目结构

```
database/
├── app.py                 # Flask应用主文件
├── schema.sql            # 数据库结构
├── init_db.py            # 数据库初始化
├── generate_md.py        # MD文件生成
├── import_sample_data.py # 示例数据导入
├── templates/            # HTML模板
│   ├── base.html
│   ├── index.html
│   ├── module_detail.html
│   └── module_form.html
├── static/               # 静态文件（CSS/JS）
└── workload_estimation.db # 数据库文件
```

### 扩展功能

如需添加新功能，可以：

1. **添加新的路由**：在 `app.py` 中添加 `@app.route()`
2. **添加新的模板**：在 `templates/` 目录下创建HTML文件
3. **添加API接口**：使用 `@app.route('/api/...')` 创建RESTful API

## 🎯 下一步

- [ ] 添加数据导入功能（从现有MD文件导入）
- [ ] 添加依赖关系可视化
- [ ] 添加数据导出功能（Excel/CSV）
- [ ] 添加用户权限管理
- [ ] 添加数据变更历史

