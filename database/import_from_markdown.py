#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
从Markdown文件导入工作量估算数据到数据库
"""

import sqlite3
import os
import re
from pathlib import Path

def calculate_expected(optimistic, most_likely, pessimistic):
    """计算期望值: E = (O + 4M + P) / 6"""
    if optimistic is None or most_likely is None or pessimistic is None:
        return None
    return round((optimistic + 4 * most_likely + pessimistic) / 6, 1)

def parse_markdown_file(file_path):
    """解析Markdown文件，提取模块和子功能信息"""
    with open(file_path, 'r', encoding='utf-8') as f:
        content = f.read()
    
    # 提取模块基本信息
    module_info = {}
    
    # 从文件路径推断模块代码和分类
    file_path_str = str(file_path)
    if 'desktop' in file_path_str:
        category_code = 'desktop'
    elif 'mobile' in file_path_str:
        category_code = 'mobile'
    elif 'common' in file_path_str:
        category_code = 'common'
    else:
        category_code = 'desktop'  # 默认
    
    # 提取文件名作为模块代码（去掉.md后缀）
    module_code = Path(file_path).stem
    module_info['module_code'] = module_code
    module_info['category_code'] = category_code
    module_info['file_path'] = str(file_path).replace('\\', '/')
    
    # 提取标题（第一行# 标题）
    title_match = re.search(r'^#\s+(.+?)(?:\s*$|\n)', content, re.MULTILINE)
    if title_match:
        title = title_match.group(1)
        # 移除"桌面端 - "或"移动端 - "前缀
        title = re.sub(r'^(桌面端|移动端|公共模块)\s*-\s*', '', title)
        module_info['module_name'] = title.replace('工作量估算', '').strip()
    else:
        module_info['module_name'] = module_code
    
    # 提取子功能
    sub_functions = []
    
    # 匹配子功能块：### 序号. 功能名称 (期望值: X人天)
    pattern = r'###\s+\d+\.\s+(.+?)\s+\(期望值:\s*([\d.]+)人天\)'
    sub_func_blocks = re.finditer(pattern, content)
    
    for match in sub_func_blocks:
        func_name = match.group(1).strip()
        expected = float(match.group(2))
        
        # 找到这个子功能块的结束位置（下一个###或##）
        start_pos = match.end()
        next_match = re.search(r'^##+', content[start_pos:], re.MULTILINE)
        if next_match:
            end_pos = start_pos + next_match.start()
        else:
            end_pos = len(content)
        
        func_content = content[start_pos:end_pos]
        
        # 提取功能概述
        overview_match = re.search(r'\*\*功能概述\*\*：\s*\n((?:- .+?\n)+)', func_content)
        overview = ''
        if overview_match:
            overview = '\n'.join([line.strip('- ').strip() for line in overview_match.group(1).split('\n') if line.strip()])
        
        # 提取具体工作内容
        work_content_match = re.search(r'\*\*具体工作内容\*\*：\s*\n((?:- .+?\n)+)', func_content)
        work_content = ''
        if work_content_match:
            work_content = '\n'.join([line.strip('- ').strip() for line in work_content_match.group(1).split('\n') if line.strip()])
        
        # 提取技术要点
        technical_points_match = re.search(r'\*\*技术要点\*\*：\s*\n((?:- .+?\n)+)', func_content)
        technical_points = ''
        if technical_points_match:
            technical_points = '\n'.join([line.strip('- ').strip() for line in technical_points_match.group(1).split('\n') if line.strip()])
        
        # 提取风险点
        risk_points_match = re.search(r'\*\*风险点\*\*：\s*\n((?:- .+?\n)+)', func_content)
        risk_points = ''
        if risk_points_match:
            risk_points = '\n'.join([line.strip('- ').strip() for line in risk_points_match.group(1).split('\n') if line.strip()])
        
        # 提取估算表格
        table_match = re.search(
            r'\|\s*估算\s*\|\s*人天数\s*\|\s*\n'
            r'\|\s*------\s*\|\s*-------\s*\|\s*\n'
            r'\|\s*乐观\(O\)\s*\|\s*(\d+(?:\.\d+)?)\s*\|\s*\n'
            r'\|\s*最可能\(M\)\s*\|\s*(\d+(?:\.\d+)?)\s*\|\s*\n'
            r'\|\s*悲观\(P\)\s*\|\s*(\d+(?:\.\d+)?)\s*\|\s*\n'
            r'\|\s*期望值\(E\)\s*\|\s*([\d.]+)\s*\|\s*\n',
            func_content
        )
        
        optimistic = None
        most_likely = None
        pessimistic = None
        if table_match:
            optimistic = float(table_match.group(1))
            most_likely = float(table_match.group(2))
            pessimistic = float(table_match.group(3))
            # expected = float(table_match.group(4))  # 使用计算值
        
        sub_functions.append({
            'function_name': func_name,
            'function_code': f"{len(sub_functions) + 1}-{func_name}",
            'overview': overview,
            'work_content': work_content,
            'technical_points': technical_points,
            'risk_points': risk_points,
            'optimistic': optimistic,
            'most_likely': most_likely,
            'pessimistic': pessimistic,
            'expected': calculate_expected(optimistic, most_likely, pessimistic) or expected,
            'sort_order': len(sub_functions) + 1
        })
    
    # 提取模块级别的工作量汇总（如果有）
    summary_match = re.search(
        r'##\s+工作量汇总\s*\n\s*\n'
        r'\|.*?\|\s*\n'
        r'\|.*?\|\s*\n'
        r'((?:\|.*?\|\s*\n)+)',
        content,
        re.MULTILINE
    )
    
    if summary_match:
        summary_table = summary_match.group(1)
        # 尝试提取总计行
        total_match = re.search(r'\|\s*小计\s*\|\s*(\d+(?:\.\d+)?)\s*\|\s*(\d+(?:\.\d+)?)\s*\|\s*(\d+(?:\.\d+)?)\s*\|\s*([\d.]+)\s*\|', summary_table)
        if total_match:
            module_info['optimistic'] = float(total_match.group(1))
            module_info['most_likely'] = float(total_match.group(2))
            module_info['pessimistic'] = float(total_match.group(3))
            module_info['expected'] = float(total_match.group(4))
        else:
            # 如果没有小计，计算子功能的总和
            total_o = sum(sf.get('optimistic', 0) or 0 for sf in sub_functions)
            total_m = sum(sf.get('most_likely', 0) or 0 for sf in sub_functions)
            total_p = sum(sf.get('pessimistic', 0) or 0 for sf in sub_functions)
            module_info['optimistic'] = total_o if total_o > 0 else None
            module_info['most_likely'] = total_m if total_m > 0 else None
            module_info['pessimistic'] = total_p if total_p > 0 else None
            module_info['expected'] = calculate_expected(
                module_info.get('optimistic'),
                module_info.get('most_likely'),
                module_info.get('pessimistic')
            )
    else:
        # 如果没有汇总表，计算子功能的总和
        total_o = sum(sf.get('optimistic', 0) or 0 for sf in sub_functions)
        total_m = sum(sf.get('most_likely', 0) or 0 for sf in sub_functions)
        total_p = sum(sf.get('pessimistic', 0) or 0 for sf in sub_functions)
        module_info['optimistic'] = total_o if total_o > 0 else None
        module_info['most_likely'] = total_m if total_m > 0 else None
        module_info['pessimistic'] = total_p if total_p > 0 else None
        module_info['expected'] = calculate_expected(
            module_info.get('optimistic'),
            module_info.get('most_likely'),
            module_info.get('pessimistic')
        )
    
    # 提取描述（从主文件中的表格）
    # 这里可以后续从00-main-report.md中提取
    
    module_info['sub_functions'] = sub_functions
    
    return module_info

def import_to_database(db_path, module_info):
    """将模块信息导入数据库"""
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    cursor = conn.cursor()
    
    try:
        # 1. 获取或创建分类
        cursor.execute("SELECT id FROM module_categories WHERE code = ?", (module_info['category_code'],))
        category = cursor.fetchone()
        
        if not category:
            # 创建分类
            category_names = {
                'desktop': '桌面端',
                'mobile': '移动端',
                'common': '公共模块'
            }
            cursor.execute("""
                INSERT INTO module_categories (code, name, sort_order)
                VALUES (?, ?, ?)
            """, (
                module_info['category_code'],
                category_names.get(module_info['category_code'], module_info['category_code']),
                1 if module_info['category_code'] == 'desktop' else 2 if module_info['category_code'] == 'mobile' else 3
            ))
            category_id = cursor.lastrowid
        else:
            category_id = category['id']
        
        # 2. 插入或更新模块
        cursor.execute("""
            INSERT OR REPLACE INTO modules (
                category_id, module_code, module_name, file_path, description,
                optimistic, most_likely, pessimistic, expected, priority, sort_order,
                updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, CURRENT_TIMESTAMP)
        """, (
            category_id,
            module_info['module_code'],
            module_info['module_name'],
            module_info['file_path'],
            module_info.get('description', ''),
            module_info.get('optimistic'),
            module_info.get('most_likely'),
            module_info.get('pessimistic'),
            module_info.get('expected'),
            module_info.get('priority', 'P1'),
            module_info.get('sort_order', 0)
        ))
        
        # 获取模块ID
        cursor.execute("SELECT id FROM modules WHERE module_code = ?", (module_info['module_code'],))
        module = cursor.fetchone()
        module_id = module['id']
        
        # 3. 删除旧的子功能（如果存在）
        cursor.execute("DELETE FROM sub_functions WHERE module_id = ?", (module_id,))
        
        # 4. 插入子功能
        for sf in module_info['sub_functions']:
            cursor.execute("""
                INSERT INTO sub_functions (
                    module_id, function_name, function_code, overview, work_content,
                    technical_points, risk_points, optimistic, most_likely, pessimistic,
                    expected, sort_order
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                module_id,
                sf['function_name'],
                sf['function_code'],
                sf.get('overview', ''),
                sf.get('work_content', ''),
                sf.get('technical_points', ''),
                sf.get('risk_points', ''),
                sf.get('optimistic'),
                sf.get('most_likely'),
                sf.get('pessimistic'),
                sf.get('expected'),
                sf.get('sort_order', 0)
            ))
        
        conn.commit()
        print(f"[成功] 导入模块: {module_info['module_name']} ({module_info['module_code']})")
        print(f"  - 子功能数量: {len(module_info['sub_functions'])}")
        print(f"  - 期望工作量: {module_info.get('expected', 0)} 人天")
        return True
        
    except Exception as e:
        conn.rollback()
        print(f"[失败] 导入失败: {module_info['module_name']} - {str(e)}")
        return False
    finally:
        conn.close()

def import_all_markdown_files(base_dir='..', db_path='workload_estimation.db'):
    """导入所有Markdown文件"""
    base_path = Path(base_dir)
    db_full_path = os.path.join(os.path.dirname(__file__), db_path)
    
    # 查找所有Markdown文件
    markdown_files = []
    for pattern in ['desktop/*.md', 'mobile/*.md', 'common/*.md']:
        markdown_files.extend(base_path.glob(pattern))
    
    # 排除主文件
    markdown_files = [f for f in markdown_files if f.name != '00-main-report.md']
    
    print(f"找到 {len(markdown_files)} 个Markdown文件\n")
    
    success_count = 0
    fail_count = 0
    
    for md_file in sorted(markdown_files):
        try:
            module_info = parse_markdown_file(md_file)
            if import_to_database(db_full_path, module_info):
                success_count += 1
            else:
                fail_count += 1
        except Exception as e:
            print(f"[失败] 处理文件失败: {md_file} - {str(e)}")
            fail_count += 1
    
    print(f"\n导入完成: 成功 {success_count} 个, 失败 {fail_count} 个")

if __name__ == '__main__':
    import sys
    
    # 确定数据库路径
    script_dir = os.path.dirname(os.path.abspath(__file__))
    db_path = os.path.join(script_dir, 'workload_estimation.db')
    
    if not os.path.exists(db_path):
        print("错误：数据库文件不存在，请先运行 init_db.py 初始化数据库")
        sys.exit(1)
    
    # 确定Markdown文件目录
    base_dir = os.path.join(script_dir, '..')
    
    print("开始从Markdown文件导入工作量估算数据...\n")
    import_all_markdown_files(base_dir, 'workload_estimation.db')

