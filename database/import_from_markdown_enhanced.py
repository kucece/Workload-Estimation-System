#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
增强版：从Markdown文件导入工作量估算数据到数据库
支持技术预研项、数据初始化项、导航信息、依赖关系等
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

def extract_navigation_info(content):
    """提取导航信息（上一个模块、下一个模块）"""
    nav_info = {'prev_module_code': None, 'next_module_code': None}
    
    # 提取上一个模块
    prev_match = re.search(r'\*\*← 上一个模块\*\*:\s*(.+?)(?:\s*\n|$)', content)
    if prev_match:
        prev_text = prev_match.group(1).strip()
        if prev_text != '无（首个模块）' and '[' in prev_text:
            # 提取链接中的文件名
            link_match = re.search(r'\[.*?\]\(([^)]+)\)', prev_text)
            if link_match:
                file_path = link_match.group(1)
                nav_info['prev_module_code'] = Path(file_path).stem
    
    # 提取下一个模块
    next_match = re.search(r'\*\*→ 下一个模块\*\*:\s*(.+?)(?:\s*\n|$)', content)
    if next_match:
        next_text = next_match.group(1).strip()
        if '[' in next_text:
            link_match = re.search(r'\[.*?\]\(([^)]+)\)', next_text)
            if link_match:
                file_path = link_match.group(1)
                nav_info['next_module_code'] = Path(file_path).stem
    
    return nav_info

def extract_related_links(content):
    """提取相关链接（用于依赖关系）"""
    dependencies = []
    
    # 查找"相关链接"部分
    links_section = re.search(r'##\s*🔗\s*相关链接\s*\n(.*?)(?=\n##|\Z)', content, re.DOTALL)
    if links_section:
        links_content = links_section.group(1)
        
        # 提取所有链接
        link_pattern = r'\[([^\]]+)\]\(([^)]+)\)'
        links = re.finditer(link_pattern, links_content)
        
        for link in links:
            link_text = link.group(1)
            link_path = link.group(2)
            
            # 判断链接类型
            if '技术预研' in link_text or 'technology-research' in link_path:
                dep_type = 'technology'
            elif '数据初始化' in link_text or 'data-initialization' in link_path:
                dep_type = 'technology'
            else:
                dep_type = 'module'
            
            # 提取模块代码
            module_code = Path(link_path).stem if link_path.endswith('.md') else None
            
            if module_code:
                dependencies.append({
                    'depends_on_type': dep_type,
                    'depends_on_name': link_text,
                    'depends_on_module_code': module_code if dep_type == 'module' else None,
                    'description': link_text
                })
    
    return dependencies

def parse_technology_research_file(file_path):
    """解析技术预研文件"""
    with open(file_path, 'r', encoding='utf-8') as f:
        content = f.read()
    
    tech_items = []
    
    # 匹配技术预研项：### 序号. 技术名称 (期望值: X人天)
    pattern = r'###\s+\d+\.\s+(.+?)\s+\(期望值:\s*([\d.]+)人天\)'
    tech_blocks = re.finditer(pattern, content)
    
    for match in tech_blocks:
        tech_name = match.group(1).strip()
        expected = float(match.group(2))
        
        # 找到这个技术项的结束位置
        start_pos = match.end()
        next_match = re.search(r'^###\s+\d+\.', content[start_pos:], re.MULTILINE)
        if next_match:
            end_pos = start_pos + next_match.start()
        else:
            end_pos = len(content)
        
        tech_content = content[start_pos:end_pos]
        
        # 提取技术概述
        overview_match = re.search(r'\*\*技术概述\*\*：\s*\n((?:- .+?\n)+)', tech_content)
        technical_overview = ''
        if overview_match:
            technical_overview = '\n'.join([line.strip('- ').strip() for line in overview_match.group(1).split('\n') if line.strip()])
        
        # 提取具体工作内容
        work_content_match = re.search(r'\*\*具体工作内容\*\*：\s*\n((?:- .+?\n)+)', tech_content)
        work_content = ''
        if work_content_match:
            work_content = '\n'.join([line.strip('- ').strip() for line in work_content_match.group(1).split('\n') if line.strip()])
        
        # 提取技术要点
        technical_points_match = re.search(r'\*\*技术要点\*\*：\s*\n((?:- .+?\n)+)', tech_content)
        technical_points = ''
        if technical_points_match:
            technical_points = '\n'.join([line.strip('- ').strip() for line in technical_points_match.group(1).split('\n') if line.strip()])
        
        # 提取风险点
        risk_points_match = re.search(r'\*\*风险点\*\*：\s*\n((?:- .+?\n)+)', tech_content)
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
            tech_content
        )
        
        optimistic = None
        most_likely = None
        pessimistic = None
        if table_match:
            optimistic = float(table_match.group(1))
            most_likely = float(table_match.group(2))
            pessimistic = float(table_match.group(3))
        
        # 生成技术代码
        tech_code = re.sub(r'[^\w-]', '-', tech_name.lower()).strip('-')
        
        tech_items.append({
            'tech_code': tech_code,
            'tech_name': tech_name,
            'technical_overview': technical_overview,
            'work_content': work_content,
            'technical_points': technical_points,
            'risk_points': risk_points,
            'optimistic': optimistic,
            'most_likely': most_likely,
            'pessimistic': pessimistic,
            'expected': calculate_expected(optimistic, most_likely, pessimistic) or expected,
            'sort_order': len(tech_items) + 1
        })
    
    return tech_items

def parse_data_initialization_file(file_path):
    """解析数据初始化文件"""
    with open(file_path, 'r', encoding='utf-8') as f:
        content = f.read()
    
    init_items = []
    
    # 匹配数据初始化项：### 序号. 初始化项名称 (期望值: X人天)
    pattern = r'###\s+\d+\.\s+(.+?)\s+\(期望值:\s*([\d.]+)人天\)'
    init_blocks = re.finditer(pattern, content)
    
    for match in init_blocks:
        init_name = match.group(1).strip()
        expected = float(match.group(2))
        
        # 找到这个初始化项的结束位置
        start_pos = match.end()
        next_match = re.search(r'^###\s+\d+\.', content[start_pos:], re.MULTILINE)
        if next_match:
            end_pos = start_pos + next_match.start()
        else:
            end_pos = len(content)
        
        init_content = content[start_pos:end_pos]
        
        # 提取功能概述
        overview_match = re.search(r'\*\*功能概述\*\*：\s*\n((?:- .+?\n)+)', init_content)
        function_overview = ''
        if overview_match:
            function_overview = '\n'.join([line.strip('- ').strip() for line in overview_match.group(1).split('\n') if line.strip()])
        
        # 提取具体工作内容
        work_content_match = re.search(r'\*\*具体工作内容\*\*：\s*\n((?:- .+?\n)+)', init_content)
        work_content = ''
        if work_content_match:
            work_content = '\n'.join([line.strip('- ').strip() for line in work_content_match.group(1).split('\n') if line.strip()])
        
        # 提取技术要点
        technical_points_match = re.search(r'\*\*技术要点\*\*：\s*\n((?:- .+?\n)+)', init_content)
        technical_points = ''
        if technical_points_match:
            technical_points = '\n'.join([line.strip('- ').strip() for line in technical_points_match.group(1).split('\n') if line.strip()])
        
        # 提取风险点
        risk_points_match = re.search(r'\*\*风险点\*\*：\s*\n((?:- .+?\n)+)', init_content)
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
            init_content
        )
        
        optimistic = None
        most_likely = None
        pessimistic = None
        if table_match:
            optimistic = float(table_match.group(1))
            most_likely = float(table_match.group(2))
            pessimistic = float(table_match.group(3))
        
        # 生成初始化项代码
        init_code = re.sub(r'[^\w-]', '-', init_name.lower()).strip('-')
        
        init_items.append({
            'init_code': init_code,
            'init_name': init_name,
            'function_overview': function_overview,
            'work_content': work_content,
            'technical_points': technical_points,
            'risk_points': risk_points,
            'optimistic': optimistic,
            'most_likely': most_likely,
            'pessimistic': pessimistic,
            'expected': calculate_expected(optimistic, most_likely, pessimistic) or expected,
            'sort_order': len(init_items) + 1
        })
    
    return init_items

def parse_main_report(base_dir):
    """解析主报告文件，提取模块描述"""
    main_report_path = Path(base_dir) / '00-main-report.md'
    if not main_report_path.exists():
        return {}
    
    with open(main_report_path, 'r', encoding='utf-8') as f:
        content = f.read()
    
    module_descriptions = {}
    
    # 提取桌面端模块描述
    desktop_section = re.search(r'###\s*🖥️\s*桌面端功能模块.*?\n\n((?:\|.*?\|\n)+)', content, re.DOTALL)
    if desktop_section:
        table = desktop_section.group(1)
        rows = re.finditer(r'\|.*?\|.*?\|.*?\|.*?\|', table)
        for row in rows:
            row_text = row.group(0)
            # 提取模块链接和描述
            link_match = re.search(r'\[([^\]]+)\]\(([^)]+)\)', row_text)
            if link_match:
                module_name = link_match.group(1)
                file_path = link_match.group(2)
                module_code = Path(file_path).stem
                # 提取描述（最后一列）
                desc_match = re.search(r'\|.*?\|.*?\|.*?\|(.+?)\|', row_text)
                if desc_match:
                    description = desc_match.group(1).strip()
                    module_descriptions[module_code] = description
    
    # 提取移动端模块描述
    mobile_section = re.search(r'###\s*📱\s*移动端功能模块.*?\n\n((?:\|.*?\|\n)+)', content, re.DOTALL)
    if mobile_section:
        table = mobile_section.group(1)
        rows = re.finditer(r'\|.*?\|.*?\|.*?\|.*?\|', table)
        for row in rows:
            row_text = row.group(0)
            link_match = re.search(r'\[([^\]]+)\]\(([^)]+)\)', row_text)
            if link_match:
                module_name = link_match.group(1)
                file_path = link_match.group(2)
                module_code = Path(file_path).stem
                desc_match = re.search(r'\|.*?\|.*?\|.*?\|(.+?)\|', row_text)
                if desc_match:
                    description = desc_match.group(1).strip()
                    module_descriptions[module_code] = description
    
    # 提取公共模块描述
    common_section = re.search(r'###\s*🔧\s*公共模块.*?\n\n((?:\|.*?\|\n)+)', content, re.DOTALL)
    if common_section:
        table = common_section.group(1)
        rows = re.finditer(r'\|.*?\|.*?\|.*?\|.*?\|', table)
        for row in rows:
            row_text = row.group(0)
            link_match = re.search(r'\[([^\]]+)\]\(([^)]+)\)', row_text)
            if link_match:
                module_name = link_match.group(1)
                file_path = link_match.group(2)
                module_code = Path(file_path).stem
                desc_match = re.search(r'\|.*?\|.*?\|.*?\|(.+?)\|', row_text)
                if desc_match:
                    description = desc_match.group(1).strip()
                    module_descriptions[module_code] = description
    
    return module_descriptions

def parse_topology_file(base_dir):
    """解析功能开发拓扑顺序文件，提取优先级和排序"""
    topology_path = Path(base_dir) / '功能开发拓扑顺序.md'
    if not topology_path.exists():
        return {}
    
    with open(topology_path, 'r', encoding='utf-8') as f:
        content = f.read()
    
    module_info = {}
    
    # 提取优先级和排序信息
    # 匹配表格行：| 序号 | 模块名称 | 链接 | 工作量(人天) | ...
    table_pattern = r'\|.*?\|.*?\|.*?\|.*?\|'
    tables = re.finditer(r'\|.*?\|.*?\|.*?\|.*?\|.*?\|', content)
    
    sort_order = 0
    for table_row in tables:
        row_text = table_row.group(0)
        # 提取链接
        link_match = re.search(r'\[([^\]]+)\]\(([^)]+)\)', row_text)
        if link_match:
            file_path = link_match.group(2)
            if file_path.endswith('.md'):
                module_code = Path(file_path).stem
                sort_order += 1
                
                # 提取优先级（从章节标题中）
                # 查找这个模块所在的章节
                section_match = re.search(r'##+.*?P(\d+).*?\n.*?' + re.escape(row_text), content, re.DOTALL)
                if section_match:
                    priority = f"P{section_match.group(1)}"
                else:
                    priority = 'P1'  # 默认
                
                module_info[module_code] = {
                    'priority': priority,
                    'sort_order': sort_order
                }
    
    return module_info

def import_technology_research(db_path, tech_items):
    """导入技术预研项到数据库"""
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    cursor = conn.cursor()
    
    try:
        for tech in tech_items:
            cursor.execute("""
                INSERT OR REPLACE INTO technology_research (
                    tech_code, tech_name, description, technical_overview, work_content,
                    technical_points, risk_points, optimistic, most_likely, pessimistic,
                    expected, category, sort_order, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, CURRENT_TIMESTAMP)
            """, (
                tech['tech_code'],
                tech['tech_name'],
                tech.get('description', ''),
                tech.get('technical_overview', ''),
                tech.get('work_content', ''),
                tech.get('technical_points', ''),
                tech.get('risk_points', ''),
                tech.get('optimistic'),
                tech.get('most_likely'),
                tech.get('pessimistic'),
                tech.get('expected'),
                tech.get('category', 'general'),  # 默认分类
                tech.get('sort_order', 0)
            ))
        
        conn.commit()
        print(f"[成功] 导入技术预研项: {len(tech_items)} 个")
        return True
    except Exception as e:
        conn.rollback()
        print(f"[失败] 导入技术预研项失败: {str(e)}")
        return False
    finally:
        conn.close()

def import_data_initialization(db_path, init_items):
    """导入数据初始化项到数据库"""
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    cursor = conn.cursor()
    
    try:
        for init in init_items:
            cursor.execute("""
                INSERT OR REPLACE INTO data_initialization (
                    init_code, init_name, description, function_overview, work_content,
                    technical_points, risk_points, optimistic, most_likely, pessimistic,
                    expected, sort_order, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, CURRENT_TIMESTAMP)
            """, (
                init['init_code'],
                init['init_name'],
                init.get('description', ''),
                init.get('function_overview', ''),
                init.get('work_content', ''),
                init.get('technical_points', ''),
                init.get('risk_points', ''),
                init.get('optimistic'),
                init.get('most_likely'),
                init.get('pessimistic'),
                init.get('expected'),
                init.get('sort_order', 0)
            ))
        
        conn.commit()
        print(f"[成功] 导入数据初始化项: {len(init_items)} 个")
        return True
    except Exception as e:
        conn.rollback()
        print(f"[失败] 导入数据初始化项失败: {str(e)}")
        return False
    finally:
        conn.close()

def import_dependencies(cursor, module_id, dependencies):
    """导入依赖关系到数据库（使用已存在的连接）"""
    try:
        # 删除旧的依赖关系
        cursor.execute("DELETE FROM dependencies WHERE module_id = ?", (module_id,))
        
        for dep in dependencies:
            depends_on_module_id = None
            if dep.get('depends_on_module_code'):
                # 查找被依赖的模块ID
                cursor.execute("SELECT id FROM modules WHERE module_code = ?", (dep['depends_on_module_code'],))
                module = cursor.fetchone()
                if module:
                    depends_on_module_id = module['id']
            
            cursor.execute("""
                INSERT INTO dependencies (
                    module_id, depends_on_module_id, depends_on_type, depends_on_name,
                    dependency_type, description
                ) VALUES (?, ?, ?, ?, ?, ?)
            """, (
                module_id,
                depends_on_module_id,
                dep.get('depends_on_type', 'module'),
                dep.get('depends_on_name', ''),
                dep.get('dependency_type', 'required'),
                dep.get('description', '')
            ))
        
        if dependencies:
            print(f"  - 导入依赖关系: {len(dependencies)} 个")
        return True
    except Exception as e:
        print(f"  - 导入依赖关系失败: {str(e)}")
        return False

# 导入原有函数并增强
from import_from_markdown import parse_markdown_file, import_to_database as base_import_to_database

def enhanced_import_to_database(db_path, module_info, module_descriptions=None, topology_info=None):
    """增强版：导入模块信息到数据库（包含导航、描述、优先级等）"""
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    cursor = conn.cursor()
    
    try:
        # 获取或创建分类
        cursor.execute("SELECT id FROM module_categories WHERE code = ?", (module_info['category_code'],))
        category = cursor.fetchone()
        
        if not category:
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
        
        # 获取模块描述
        description = module_info.get('description', '')
        if not description and module_descriptions:
            description = module_descriptions.get(module_info['module_code'], '')
        
        # 获取优先级和排序
        priority = module_info.get('priority', 'P1')
        sort_order = module_info.get('sort_order', 0)
        if topology_info and module_info['module_code'] in topology_info:
            priority = topology_info[module_info['module_code']].get('priority', priority)
            sort_order = topology_info[module_info['module_code']].get('sort_order', sort_order)
        
        # 插入或更新模块（包含导航信息）
        cursor.execute("""
            INSERT OR REPLACE INTO modules (
                category_id, module_code, module_name, file_path, description,
                optimistic, most_likely, pessimistic, expected, priority, sort_order,
                prev_module_code, next_module_code, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, CURRENT_TIMESTAMP)
        """, (
            category_id,
            module_info['module_code'],
            module_info['module_name'],
            module_info['file_path'],
            description,
            module_info.get('optimistic'),
            module_info.get('most_likely'),
            module_info.get('pessimistic'),
            module_info.get('expected'),
            priority,
            sort_order,
            module_info.get('prev_module_code'),
            module_info.get('next_module_code')
        ))
        
        # 获取模块ID
        cursor.execute("SELECT id FROM modules WHERE module_code = ?", (module_info['module_code'],))
        module = cursor.fetchone()
        module_id = module['id']
        
        # 删除旧的子功能
        cursor.execute("DELETE FROM sub_functions WHERE module_id = ?", (module_id,))
        
        # 插入子功能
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
        
        # 导入依赖关系
        if module_info.get('dependencies'):
            import_dependencies(cursor, module_id, module_info['dependencies'])
        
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

def import_all_enhanced(base_dir='..', db_path='workload_estimation.db'):
    """增强版：导入所有数据"""
    base_path = Path(base_dir)
    db_full_path = os.path.join(os.path.dirname(__file__), db_path)
    
    print("=" * 60)
    print("增强版工作量估算数据导入")
    print("=" * 60)
    print()
    
    # 1. 解析主报告，获取模块描述
    print("步骤1: 解析主报告文件，提取模块描述...")
    module_descriptions = parse_main_report(base_path)
    print(f"  提取到 {len(module_descriptions)} 个模块描述")
    print()
    
    # 2. 解析拓扑文件，获取优先级和排序
    print("步骤2: 解析功能开发拓扑顺序文件，提取优先级和排序...")
    topology_info = parse_topology_file(base_path)
    print(f"  提取到 {len(topology_info)} 个模块的优先级和排序信息")
    print()
    
    # 3. 导入技术预研项
    print("步骤3: 导入技术预研项...")
    tech_file = base_path / 'common' / '01-technology-research.md'
    if tech_file.exists():
        tech_items = parse_technology_research_file(tech_file)
        import_technology_research(db_full_path, tech_items)
    else:
        print("  未找到技术预研文件")
    print()
    
    # 4. 导入数据初始化项
    print("步骤4: 导入数据初始化项...")
    init_file = base_path / 'common' / '02-data-initialization.md'
    if init_file.exists():
        init_items = parse_data_initialization_file(init_file)
        import_data_initialization(db_full_path, init_items)
    else:
        print("  未找到数据初始化文件")
    print()
    
    # 5. 导入所有模块
    print("步骤5: 导入所有模块...")
    markdown_files = []
    for pattern in ['desktop/*.md', 'mobile/*.md', 'common/*.md']:
        markdown_files.extend(base_path.glob(pattern))
    
    # 排除主文件和技术预研、数据初始化文件（已单独处理）
    markdown_files = [f for f in markdown_files if f.name not in ['00-main-report.md', '01-technology-research.md', '02-data-initialization.md']]
    
    print(f"  找到 {len(markdown_files)} 个模块文件\n")
    
    success_count = 0
    fail_count = 0
    
    for md_file in sorted(markdown_files):
        try:
            # 解析文件
            module_info = parse_markdown_file(md_file)
            
            # 提取导航信息
            with open(md_file, 'r', encoding='utf-8') as f:
                content = f.read()
            nav_info = extract_navigation_info(content)
            module_info.update(nav_info)
            
            # 提取依赖关系
            dependencies = extract_related_links(content)
            module_info['dependencies'] = dependencies
            
            # 导入到数据库
            if enhanced_import_to_database(db_full_path, module_info, module_descriptions, topology_info):
                success_count += 1
            else:
                fail_count += 1
        except Exception as e:
            print(f"[失败] 处理文件失败: {md_file} - {str(e)}")
            fail_count += 1
    
    print()
    print("=" * 60)
    print(f"导入完成: 成功 {success_count} 个模块, 失败 {fail_count} 个")
    print("=" * 60)

if __name__ == '__main__':
    import sys
    
    script_dir = os.path.dirname(os.path.abspath(__file__))
    db_path = os.path.join(script_dir, 'workload_estimation.db')
    
    if not os.path.exists(db_path):
        print("错误：数据库文件不存在，请先运行 init_db.py 初始化数据库")
        sys.exit(1)
    
    base_dir = os.path.join(script_dir, '..')
    
    import_all_enhanced(base_dir, 'workload_estimation.db')

