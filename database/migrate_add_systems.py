#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
数据库迁移脚本 - 添加多系统支持
为现有数据库添加系统表和system_id字段
"""

import sqlite3
import os
import sys

def migrate_database(db_path='workload_estimation.db'):
    """迁移数据库以支持多系统"""
    if not os.path.exists(db_path):
        print(f"错误：数据库文件不存在: {db_path}")
        return False
    
    conn = sqlite3.connect(db_path)
    cursor = conn.cursor()
    
    try:
        # 1. 创建系统表
        print("创建系统表...")
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS systems (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                system_code TEXT UNIQUE NOT NULL,
                system_name TEXT NOT NULL,
                description TEXT,
                is_default INTEGER DEFAULT 0,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)
        
        # 2. 为module_categories表添加system_id字段
        print("为module_categories表添加system_id字段...")
        try:
            cursor.execute("ALTER TABLE module_categories ADD COLUMN system_id INTEGER")
            cursor.execute("CREATE INDEX IF NOT EXISTS idx_module_categories_system ON module_categories(system_id)")
        except sqlite3.OperationalError as e:
            if "duplicate column name" not in str(e).lower():
                raise
        
        # 3. 为modules表添加system_id字段
        print("为modules表添加system_id字段...")
        try:
            cursor.execute("ALTER TABLE modules ADD COLUMN system_id INTEGER")
            cursor.execute("CREATE INDEX IF NOT EXISTS idx_modules_system ON modules(system_id)")
        except sqlite3.OperationalError as e:
            if "duplicate column name" not in str(e).lower():
                raise
        
        # 4. 为sub_functions表添加system_id字段（通过module_id关联）
        # 注意：sub_functions通过module_id关联到modules，所以不需要直接添加system_id
        # 但为了查询性能，我们可以添加一个冗余字段
        print("为sub_functions表添加system_id字段...")
        try:
            cursor.execute("ALTER TABLE sub_functions ADD COLUMN system_id INTEGER")
            cursor.execute("CREATE INDEX IF NOT EXISTS idx_sub_functions_system ON sub_functions(system_id)")
        except sqlite3.OperationalError as e:
            if "duplicate column name" not in str(e).lower():
                raise
        
        # 5. 为dependencies表添加system_id字段
        print("为dependencies表添加system_id字段...")
        try:
            cursor.execute("ALTER TABLE dependencies ADD COLUMN system_id INTEGER")
            cursor.execute("CREATE INDEX IF NOT EXISTS idx_dependencies_system ON dependencies(system_id)")
        except sqlite3.OperationalError as e:
            if "duplicate column name" not in str(e).lower():
                raise
        
        # 6. 为technology_research表添加system_id字段
        print("为technology_research表添加system_id字段...")
        try:
            cursor.execute("ALTER TABLE technology_research ADD COLUMN system_id INTEGER")
            cursor.execute("CREATE INDEX IF NOT EXISTS idx_technology_research_system ON technology_research(system_id)")
        except sqlite3.OperationalError as e:
            if "duplicate column name" not in str(e).lower():
                raise
        
        # 7. 为data_initialization表添加system_id字段
        print("为data_initialization表添加system_id字段...")
        try:
            cursor.execute("ALTER TABLE data_initialization ADD COLUMN system_id INTEGER")
            cursor.execute("CREATE INDEX IF NOT EXISTS idx_data_initialization_system ON data_initialization(system_id)")
        except sqlite3.OperationalError as e:
            if "duplicate column name" not in str(e).lower():
                raise
        
        # 8. 创建默认系统（如果不存在）
        print("创建默认系统...")
        cursor.execute("""
            INSERT OR IGNORE INTO systems (system_code, system_name, description, is_default)
            VALUES ('default', '默认系统', '默认系统（从旧数据迁移）', 1)
        """)
        
        # 获取默认系统ID
        default_system = cursor.execute("SELECT id FROM systems WHERE system_code = 'default'").fetchone()
        if default_system:
            default_system_id = default_system[0]
            
            # 9. 将现有数据迁移到默认系统
            print("迁移现有数据到默认系统...")
            cursor.execute("UPDATE module_categories SET system_id = ? WHERE system_id IS NULL", (default_system_id,))
            cursor.execute("UPDATE modules SET system_id = ? WHERE system_id IS NULL", (default_system_id,))
            cursor.execute("UPDATE sub_functions SET system_id = ? WHERE system_id IS NULL", (default_system_id,))
            cursor.execute("UPDATE dependencies SET system_id = ? WHERE system_id IS NULL", (default_system_id,))
            cursor.execute("UPDATE technology_research SET system_id = ? WHERE system_id IS NULL", (default_system_id,))
            cursor.execute("UPDATE data_initialization SET system_id = ? WHERE system_id IS NULL", (default_system_id,))
            
            # 10. 更新sub_functions的system_id（从关联的module获取）
            print("同步sub_functions的system_id...")
            cursor.execute("""
                UPDATE sub_functions
                SET system_id = (
                    SELECT system_id FROM modules WHERE modules.id = sub_functions.module_id
                )
                WHERE system_id IS NULL
            """)
            
            # 11. 更新dependencies的system_id（从关联的module获取）
            print("同步dependencies的system_id...")
            cursor.execute("""
                UPDATE dependencies
                SET system_id = (
                    SELECT system_id FROM modules WHERE modules.id = dependencies.module_id
                )
                WHERE system_id IS NULL
            """)
        
        conn.commit()
        print("数据库迁移完成！")
        return True
        
    except Exception as e:
        conn.rollback()
        print(f"迁移失败: {str(e)}")
        import traceback
        traceback.print_exc()
        return False
    finally:
        conn.close()

if __name__ == '__main__':
    db_path = os.path.join(os.path.dirname(__file__), 'workload_estimation.db')
    if len(sys.argv) > 1:
        db_path = sys.argv[1]
    
    print(f"开始迁移数据库: {db_path}")
    if migrate_database(db_path):
        print("迁移成功！")
        sys.exit(0)
    else:
        print("迁移失败！")
        sys.exit(1)

