#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
从数据库生成Markdown文件
"""

import sqlite3
import os
from datetime import datetime

class MarkdownGenerator:
    def __init__(self, db_path='workload_estimation.db', output_dir='.'):
        self.db_path = db_path
        self.output_dir = output_dir
        self.conn = sqlite3.connect(db_path)
        self.conn.row_factory = sqlite3.Row
        
    def calculate_expected(self, optimistic, most_likely, pessimistic):
        """计算期望值: E = (O + 4M + P) / 6"""
        if optimistic is None or most_likely is None or pessimistic is None:
            return None
        return round((optimistic + 4 * most_likely + pessimistic) / 6, 1)
    
    def generate_main_report(self):
        """生成主报告文件"""
        cursor = self.conn.cursor()
        
        # 获取所有分类
        cursor.execute("SELECT * FROM module_categories ORDER BY sort_order")
        categories = cursor.fetchall()
        
        content = f"""# 公路养护运维平台工作量估算报告（主文件）

## 估算方法说明

采用**三点估计法（Three-Point Estimation）**进行工作量估算：

- **O (Optimistic)**: 乐观估计 - 最理想情况下的人天数
- **M (Most Likely)**: 最可能估计 - 最可能的人天数
- **P (Pessimistic)**: 悲观估计 - 最坏情况下的人天数
- **E (Expected)**: 期望值 = (O + 4M + P) / 6

**单位**: 人天（1人天 = 8小时）

---

## 📑 文件结构说明

本报告已按功能模块和公共模块进行拆分，具体文件如下：

"""
        
        total_expected = 0
        
        for category in categories:
            cat_id = category['id']
            cat_code = category['code']
            cat_name = category['name']
            
            # 获取该分类下的所有模块
            cursor.execute("""
                SELECT * FROM modules 
                WHERE category_id = ? 
                ORDER BY sort_order
            """, (cat_id,))
            modules = cursor.fetchall()
            
            if not modules:
                continue
            
            # 计算分类总计
            cat_total = sum(m['expected'] or 0 for m in modules)
            cat_total = round(cat_total, 2)  # 格式化为最多两位小数
            total_expected += cat_total
            
            # 根据分类代码选择图标
            icon = "🖥️" if cat_code == "desktop" else "📱" if cat_code == "mobile" else "🔧"
            folder = cat_code if cat_code != "common" else "common"
            
            content += f"### {icon} {cat_name}功能模块（{len(modules)}个）\n\n"
            content += "| 序号 | 模块名称 | 期望值(E) | 主要功能 |\n"
            content += "|------|---------|----------|------|\n"
            
            for idx, module in enumerate(modules, 1):
                module_name = module['module_name']
                file_path = module['file_path']
                expected = module['expected'] or 0
                description = module['description'] or ""
                
                # 确保使用相对路径（如果是绝对路径，转换为相对路径）
                if os.path.isabs(file_path):
                    # 如果是绝对路径，转换为相对于输出目录的相对路径
                    rel_path = os.path.relpath(file_path, self.output_dir)
                    # 统一使用正斜杠（Markdown标准）
                    rel_path = rel_path.replace('\\', '/')
                    file_path = rel_path
                else:
                    # 已经是相对路径，确保使用正斜杠
                    file_path = file_path.replace('\\', '/')
                
                # 格式化期望值为最多两位小数
                expected_formatted = round(expected, 2) if expected else 0
                content += f"| {idx} | [{module_name}]({file_path}) | {expected_formatted} | {description} |\n"
            
            content += f"\n**{cat_name}总计**: 期望值 **{cat_total}** 人天\n\n"
        
        # 格式化总期望值为最多两位小数
        total_expected_formatted = round(total_expected, 2)
        
        # 添加总工作量汇总
        content += f"""
---

## 三、项目总工作量汇总

### 3.1 分平台汇总

| 平台 | 乐观(O) | 最可能(M) | 悲观(P) | 期望值(E) |
|------|---------|----------|---------|----------|
| 桌面端 | - | - | - | {total_expected_formatted} |
| 移动端 | - | - | - | - |
| **总计** | **-** | **-** | **-** | **{total_expected_formatted}** |

---

**报告生成时间**: {datetime.now().strftime('%Y年%m月%d日')}  
**估算方法**: 三点估计法 (Three-Point Estimation)  
**单位**: 人天 (1人天 = 8工作小时)  
**版本**: v2.0（数据库驱动版）
"""
        
        # 写入文件
        output_path = os.path.join(self.output_dir, '00-main-report.md')
        os.makedirs(os.path.dirname(output_path) if os.path.dirname(output_path) else '.', exist_ok=True)
        with open(output_path, 'w', encoding='utf-8') as f:
            f.write(content)
        
        print(f"主报告生成完成: {output_path}")
    
    def generate_module_file(self, module_code):
        """生成单个模块的Markdown文件"""
        cursor = self.conn.cursor()
        
        # 获取模块信息
        cursor.execute("""
            SELECT m.*, c.code as category_code, c.name as category_name
            FROM modules m
            JOIN module_categories c ON m.category_id = c.id
            WHERE m.module_code = ?
        """, (module_code,))
        module = cursor.fetchone()
        
        if not module:
            print(f"模块不存在: {module_code}")
            return
        
        # 获取子功能
        cursor.execute("""
            SELECT * FROM sub_functions
            WHERE module_id = ?
            ORDER BY sort_order
        """, (module['id'],))
        sub_functions = cursor.fetchall()
        
        # 获取依赖关系
        cursor.execute("""
            SELECT * FROM dependencies
            WHERE module_id = ?
        """, (module['id'],))
        dependencies = cursor.fetchall()
        
        # 获取上一个和下一个模块
        prev_module = None
        next_module = None
        if module['prev_module_code']:
            cursor.execute("SELECT module_name, file_path FROM modules WHERE module_code = ?", 
                         (module['prev_module_code'],))
            prev_module = cursor.fetchone()
        if module['next_module_code']:
            cursor.execute("SELECT module_name, file_path FROM modules WHERE module_code = ?", 
                         (module['next_module_code'],))
            next_module = cursor.fetchone()
        
        # 生成内容
        category_name = module['category_name']
        folder = module['category_code'] if module['category_code'] != 'common' else 'common'
        
        content = f"# {category_name} - {module['module_name']}工作量估算\n\n"
        content += "## 📍 导航\n\n"
        
        # 辅助函数：将路径转换为相对路径
        def normalize_path(path):
            """将路径转换为相对于当前模块文件的相对路径"""
            if os.path.isabs(path):
                # 如果是绝对路径，计算相对于当前模块文件的相对路径
                current_dir = os.path.dirname(os.path.join(self.output_dir, module['file_path']))
                rel_path = os.path.relpath(path, current_dir)
                # 统一使用正斜杠
                return rel_path.replace('\\', '/')
            else:
                # 已经是相对路径，确保使用正斜杠
                return path.replace('\\', '/')
        
        if prev_module:
            prev_path = normalize_path(prev_module['file_path'])
            content += f"**← 上一个模块**: [{prev_module['module_name']}]({prev_path})  \n"
        else:
            content += "**← 上一个模块**: 无（首个模块）  \n"
        
        if next_module:
            next_path = normalize_path(next_module['file_path'])
            content += f"**→ 下一个模块**: [{next_module['module_name']}]({next_path})  \n"
        else:
            content += "**→ 下一个模块**: 无（最后一个模块）  \n"
        
        content += f"**🏠 返回主文件**: [工作量估算报告-主文件](../00-main-report.md)  \n"
        content += f"**📋 {category_name}模块列表**: [查看所有{category_name}模块](../00-main-report.md#-{category_name}功能模块)  \n"
        content += "\n---\n\n"
        
        if module['description']:
            content += f"## 模块概述\n\n{module['description']}\n\n---\n\n"
        
        content += "## 功能模块详细说明\n\n"
        
        # 生成子功能内容
        for idx, sub_func in enumerate(sub_functions, 1):
            expected = sub_func['expected'] or 0
            expected_formatted = round(expected, 2)  # 格式化为最多两位小数
            content += f"### {idx}. {sub_func['function_name']} (期望值: {expected_formatted}人天)\n\n"
            
            if sub_func['overview']:
                content += "**功能概述**：\n"
                for line in sub_func['overview'].split('\n'):
                    if line.strip():
                        content += f"- {line.strip()}\n"
                content += "\n"
            
            if sub_func['work_content']:
                content += "**具体工作内容**：\n"
                for line in sub_func['work_content'].split('\n'):
                    if line.strip():
                        content += f"- {line.strip()}\n"
                content += "\n"
            
            if sub_func['technical_points']:
                content += "**技术要点**：\n"
                for line in sub_func['technical_points'].split('\n'):
                    if line.strip():
                        content += f"- {line.strip()}\n"
                content += "\n"
            
            if sub_func['risk_points']:
                content += "**风险点**：\n"
                for line in sub_func['risk_points'].split('\n'):
                    if line.strip():
                        content += f"- {line.strip()}\n"
                content += "\n"
            
            # 估算表格
            o = round(sub_func['optimistic'] or 0, 2)
            m = round(sub_func['most_likely'] or 0, 2)
            p = round(sub_func['pessimistic'] or 0, 2)
            e = round(sub_func['expected'] or 0, 2)
            
            content += "| 估算 | 人天数 |\n"
            content += "|------|-------|\n"
            content += f"| 乐观(O) | {o} |\n"
            content += f"| 最可能(M) | {m} |\n"
            content += f"| 悲观(P) | {p} |\n"
            content += f"| 期望值(E) | {e} |\n\n"
        
        # 工作量汇总
        if sub_functions:
            total_o = round(sum(sf['optimistic'] or 0 for sf in sub_functions), 2)
            total_m = round(sum(sf['most_likely'] or 0 for sf in sub_functions), 2)
            total_p = round(sum(sf['pessimistic'] or 0 for sf in sub_functions), 2)
            total_e = round(sum(sf['expected'] or 0 for sf in sub_functions), 2)
            
            content += "## 工作量汇总\n\n"
            content += "| 功能模块 | 乐观(O) | 最可能(M) | 悲观(P) | 期望值(E) |\n"
            content += "|---------|---------|----------|---------|----------|\n"
            
            for sub_func in sub_functions:
                o = round(sub_func['optimistic'] or 0, 2)
                m = round(sub_func['most_likely'] or 0, 2)
                p = round(sub_func['pessimistic'] or 0, 2)
                e = round(sub_func['expected'] or 0, 2)
                content += f"| {sub_func['function_name']} | {o} | {m} | {p} | {e} |\n"
            
            content += f"| **小计** | **{total_o}** | **{total_m}** | **{total_p}** | **{total_e}** |\n\n"
        
        content += "---\n\n"
        content += "## 🔗 相关链接\n\n"
        content += f"- **返回导航**: [返回主文件](../00-main-report.md)\n"
        
        # 写入文件
        output_path = os.path.join(self.output_dir, module['file_path'])
        os.makedirs(os.path.dirname(output_path), exist_ok=True)
        with open(output_path, 'w', encoding='utf-8') as f:
            f.write(content)
        
        print(f"模块文件生成完成: {output_path}")
    
    def generate_all_modules(self):
        """生成所有模块文件"""
        cursor = self.conn.cursor()
        cursor.execute("SELECT module_code FROM modules ORDER BY category_id, sort_order")
        modules = cursor.fetchall()
        
        for module in modules:
            self.generate_module_file(module['module_code'])
        
        print(f"\n所有模块文件生成完成，共 {len(modules)} 个模块")
    
    def close(self):
        """关闭数据库连接"""
        self.conn.close()

def main():
    """主函数"""
    import sys
    
    # 获取数据库路径和输出目录
    script_dir = os.path.dirname(os.path.abspath(__file__))
    db_path = os.path.join(script_dir, 'workload_estimation.db')
    output_dir = os.path.dirname(script_dir)  # 项目根目录
    
    generator = MarkdownGenerator(db_path, output_dir)
    
    try:
        # 生成主报告
        generator.generate_main_report()
        
        # 生成所有模块文件
        generator.generate_all_modules()
        
        print("\n所有Markdown文件生成完成！")
    finally:
        generator.close()

if __name__ == '__main__':
    main()

