#!/bin/bash

echo "===================================="
echo "工作量估算管理系统 - Web服务启动"
echo "===================================="
echo ""

# 检查数据库是否存在
if [ ! -f "workload_estimation.db" ]; then
    echo "[提示] 数据库文件不存在，正在初始化..."
    python3 init_db.py
    echo ""
fi

# 启动Flask应用
echo "[启动] 正在启动Web服务..."
echo "[访问] 浏览器打开: http://localhost:5000"
echo "[停止] 按 Ctrl+C 停止服务"
echo ""

python3 app.py

