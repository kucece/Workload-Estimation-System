#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
数据库初始化脚本
创建数据库表结构
"""

import sqlite3
import os

def init_database(db_path='workload_estimation.db'):
    """初始化数据库"""
    # 确保目录存在
    os.makedirs(os.path.dirname(db_path) if os.path.dirname(db_path) else '.', exist_ok=True)
    
    # 读取SQL文件
    sql_file = os.path.join(os.path.dirname(__file__), 'schema.sql')
    with open(sql_file, 'r', encoding='utf-8') as f:
        schema_sql = f.read()
    
    # 连接数据库
    conn = sqlite3.connect(db_path)
    cursor = conn.cursor()
    
    # 执行SQL语句
    cursor.executescript(schema_sql)
    
    # 初始化系统数据
    init_systems(cursor)
    
    # 初始化分类数据
    init_categories(cursor)
    
    conn.commit()
    conn.close()
    print(f"数据库初始化完成: {db_path}")

def init_systems(cursor):
    """初始化系统"""
    # 获取默认系统ID（如果不存在则创建）
    default_system = cursor.execute("SELECT id FROM systems WHERE system_code = 'default'").fetchone()
    if not default_system:
        cursor.execute("""
            INSERT INTO systems (system_code, system_name, description, is_default)
            VALUES ('default', '默认系统', '默认系统', 1)
        """)
        default_system_id = cursor.lastrowid
    else:
        default_system_id = default_system[0]
    
    print(f"系统初始化完成，默认系统ID: {default_system_id}")
    return default_system_id

def init_categories(cursor):
    """初始化模块分类"""
    # 获取默认系统ID
    default_system = cursor.execute("SELECT id FROM systems WHERE system_code = 'default'").fetchone()
    if not default_system:
        default_system_id = init_systems(cursor)
    else:
        default_system_id = default_system[0]
    
    categories = [
        ('desktop', '桌面端', '桌面端功能模块', 1),
        ('mobile', '移动端', '移动端功能模块', 2),
        ('common', '公共模块', '公共模块（技术预研、数据初始化等）', 3),
    ]
    
    for code, name, desc, sort_order in categories:
        cursor.execute("""
            INSERT OR IGNORE INTO module_categories (system_id, code, name, description, sort_order)
            VALUES (?, ?, ?, ?, ?)
        """, (default_system_id, code, name, desc, sort_order))
    
    print("模块分类初始化完成")

if __name__ == '__main__':
    db_path = os.path.join(os.path.dirname(__file__), 'workload_estimation.db')
    init_database(db_path)

