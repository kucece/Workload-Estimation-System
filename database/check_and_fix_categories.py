#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
检查并修复 module_categories 表的 system_id 字段和唯一约束
"""

import sqlite3
import os
import sys

def check_and_fix_categories(db_path='workload_estimation.db'):
    """检查并修复分类表的system_id字段"""
    if not os.path.exists(db_path):
        print(f"错误：数据库文件不存在: {db_path}")
        return False
    
    conn = sqlite3.connect(db_path)
    cursor = conn.cursor()
    
    try:
        # 1. 检查表是否存在
        cursor.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='module_categories'")
        if not cursor.fetchone():
            print("错误：module_categories 表不存在")
            conn.close()
            return False
        
        # 2. 检查是否有 system_id 字段
        cursor.execute("PRAGMA table_info(module_categories)")
        columns = [row[1] for row in cursor.fetchall()]
        
        has_system_id = 'system_id' in columns
        print(f"检查 system_id 字段: {'存在' if has_system_id else '不存在'}")
        
        # 3. 如果没有 system_id 字段，添加它
        if not has_system_id:
            print("添加 system_id 字段...")
            cursor.execute("ALTER TABLE module_categories ADD COLUMN system_id INTEGER")
            cursor.execute("CREATE INDEX IF NOT EXISTS idx_module_categories_system ON module_categories(system_id)")
            print("✓ system_id 字段已添加")
        else:
            print("✓ system_id 字段已存在")
        
        # 4. 检查唯一约束
        cursor.execute("SELECT sql FROM sqlite_master WHERE type='table' AND name='module_categories'")
        table_sql = cursor.fetchone()
        if table_sql:
            table_sql = table_sql[0]
            print(f"\n当前表结构（部分）:")
            print(table_sql[:200] + "..." if len(table_sql) > 200 else table_sql)
            
            # 检查是否有 (system_id, code) 的唯一约束
            has_unique_constraint = 'UNIQUE(system_id, code)' in table_sql or 'UNIQUE (system_id, code)' in table_sql
            
            if not has_unique_constraint:
                print("\n警告：未找到 (system_id, code) 的唯一约束")
                print("注意：SQLite 不支持直接修改唯一约束，需要重建表")
                print("建议：如果遇到唯一约束错误，请运行 migrate_add_systems.py 进行完整迁移")
            else:
                print("\n✓ 唯一约束 (system_id, code) 已存在")
        
        # 5. 检查是否有 system_id 为 NULL 的记录
        cursor.execute("SELECT COUNT(*) FROM module_categories WHERE system_id IS NULL")
        null_count = cursor.fetchone()[0]
        
        if null_count > 0:
            print(f"\n发现 {null_count} 条 system_id 为 NULL 的记录，正在修复...")
            
            # 获取或创建默认系统
            cursor.execute("SELECT id FROM systems WHERE is_default = 1 LIMIT 1")
            default_system = cursor.fetchone()
            
            if not default_system:
                # 创建默认系统
                print("创建默认系统...")
                cursor.execute("""
                    INSERT INTO systems (system_code, system_name, description, is_default)
                    VALUES ('default', '默认系统', '默认系统（从旧数据迁移）', 1)
                """)
                default_system_id = cursor.lastrowid
            else:
                default_system_id = default_system[0]
            
            # 更新 NULL 的 system_id
            cursor.execute("""
                UPDATE module_categories 
                SET system_id = ? 
                WHERE system_id IS NULL
            """, (default_system_id,))
            
            print(f"✓ 已将 {null_count} 条记录的 system_id 设置为 {default_system_id}")
        else:
            print("\n✓ 所有记录的 system_id 都已设置")
        
        conn.commit()
        print("\n检查完成！")
        return True
        
    except Exception as e:
        conn.rollback()
        print(f"错误: {str(e)}")
        import traceback
        traceback.print_exc()
        return False
    finally:
        conn.close()

if __name__ == '__main__':
    db_path = os.path.join(os.path.dirname(__file__), 'workload_estimation.db')
    if len(sys.argv) > 1:
        db_path = sys.argv[1]
    
    print(f"检查数据库: {db_path}")
    if check_and_fix_categories(db_path):
        print("修复成功！")
        sys.exit(0)
    else:
        print("修复失败！")
        sys.exit(1)

