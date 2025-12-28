#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Flask Web应用 - 工作量估算管理系统
"""

from flask import Flask, render_template, request, jsonify, redirect, url_for, flash, session, send_file
import sqlite3
import os
from datetime import datetime
from functools import wraps
from difflib import SequenceMatcher
from io import BytesIO
import zipfile
import glob
try:
    from openpyxl import Workbook
    from openpyxl.styles import Font, Alignment, PatternFill, Border, Side
    from openpyxl.utils import get_column_letter
    OPENPYXL_AVAILABLE = True
except ImportError:
    OPENPYXL_AVAILABLE = False

try:
    from docx import Document
    from docx.shared import Pt, Inches, RGBColor
    from docx.enum.text import WD_ALIGN_PARAGRAPH
    from docx.oxml.ns import qn
    DOCX_AVAILABLE = True
except ImportError:
    DOCX_AVAILABLE = False

app = Flask(__name__)
app.secret_key = 'workload-estimation-secret-key-2024'

# 数据库路径
DB_PATH = os.path.join(os.path.dirname(__file__), 'workload_estimation.db')

def get_db_connection():
    """获取数据库连接"""
    # 确保数据库文件存在
    if not os.path.exists(DB_PATH):
        raise FileNotFoundError(f"数据库文件不存在: {DB_PATH}。请先运行 init_db.py 初始化数据库。")
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn

def calculate_expected(optimistic, most_likely, pessimistic):
    """计算期望值"""
    if optimistic and most_likely and pessimistic:
        return round((optimistic + 4 * most_likely + pessimistic) / 6, 1)
    return None

def calculate_similarity(str1, str2):
    """计算两个字符串的相似度（0-1之间）"""
    if not str1 or not str2:
        return 0.0
    return SequenceMatcher(None, str1.lower(), str2.lower()).ratio()

def check_duplicate_modules(conn, system_id, module_name, module_code, description, similarity_threshold=0.8):
    """
    检查是否存在重复或相似的模块
    
    返回:
        {
            'has_duplicate': bool,
            'similar_modules': list,  # 相似模块列表
            'duplicate_code': bool,   # 代码是否重复
            'duplicate_name': bool,   # 名称是否重复
            'similar_name_modules': list,  # 名称相似的模块
            'similar_desc_modules': list   # 描述相似的模块
        }
    """
    result = {
        'has_duplicate': False,
        'similar_modules': [],
        'duplicate_code': False,
        'duplicate_name': False,
        'similar_name_modules': [],
        'similar_desc_modules': []
    }
    
    # 1. 检查模块代码是否完全重复
    existing_by_code = conn.execute(
        "SELECT id, module_code, module_name, description FROM modules WHERE module_code = ? AND system_id = ?",
        (module_code, system_id)
    ).fetchone()
    
    if existing_by_code:
        result['duplicate_code'] = True
        result['has_duplicate'] = True
        result['similar_modules'].append({
            'id': existing_by_code['id'],
            'module_code': existing_by_code['module_code'],
            'module_name': existing_by_code['module_name'],
            'description': existing_by_code['description'],
            'similarity': 1.0,
            'reason': '模块代码完全重复'
        })
    
    # 2. 检查模块名称是否完全重复
    existing_by_name = conn.execute(
        "SELECT id, module_code, module_name, description FROM modules WHERE module_name = ? AND system_id = ?",
        (module_name, system_id)
    ).fetchone()
    
    if existing_by_name:
        result['duplicate_name'] = True
        result['has_duplicate'] = True
        # 如果代码不同但名称相同，也添加到相似列表
        if not existing_by_code or existing_by_name['id'] != existing_by_code['id']:
            result['similar_modules'].append({
                'id': existing_by_name['id'],
                'module_code': existing_by_name['module_code'],
                'module_name': existing_by_name['module_name'],
                'description': existing_by_name['description'],
                'similarity': 1.0,
                'reason': '模块名称完全重复'
            })
    
    # 3. 检查名称相似度（相似度 >= threshold）
    all_modules = conn.execute(
        "SELECT id, module_code, module_name, description FROM modules WHERE system_id = ?",
        (system_id,)
    ).fetchall()
    
    for module in all_modules:
        # 跳过已经检查过的完全重复的模块
        if existing_by_code and module['id'] == existing_by_code['id']:
            continue
        if existing_by_name and module['id'] == existing_by_name['id']:
            continue
        
        # 检查名称相似度
        name_similarity = calculate_similarity(module_name, module['module_name'])
        if name_similarity >= similarity_threshold:
            result['similar_name_modules'].append({
                'id': module['id'],
                'module_code': module['module_code'],
                'module_name': module['module_name'],
                'description': module['description'],
                'similarity': name_similarity,
                'reason': f'模块名称相似度 {name_similarity:.1%}'
            })
            result['has_duplicate'] = True
        
        # 检查描述相似度（如果描述不为空）
        if description and module['description']:
            desc_similarity = calculate_similarity(description, module['description'])
            if desc_similarity >= similarity_threshold:
                # 检查是否已经在列表中
                existing = next((m for m in result['similar_desc_modules'] if m['id'] == module['id']), None)
                if not existing:
                    result['similar_desc_modules'].append({
                        'id': module['id'],
                        'module_code': module['module_code'],
                        'module_name': module['module_name'],
                        'description': module['description'],
                        'similarity': desc_similarity,
                        'reason': f'功能描述相似度 {desc_similarity:.1%}'
                    })
                    result['has_duplicate'] = True
    
    # 合并所有相似模块（去重）
    all_similar = result['similar_name_modules'] + result['similar_desc_modules']
    seen_ids = set()
    for module in all_similar:
        if module['id'] not in seen_ids:
            result['similar_modules'].append(module)
            seen_ids.add(module['id'])
    
    # 按相似度排序
    result['similar_modules'].sort(key=lambda x: x['similarity'], reverse=True)
    
    return result

def check_duplicate_subfunctions(conn, system_id, module_id, sub_functions, similarity_threshold=0.85):
    """
    检查子功能是否与已有模块的子功能重复
    
    返回:
        {
            'has_duplicate': bool,
            'duplicate_subfunctions': list  # 重复的子功能列表
        }
    """
    result = {
        'has_duplicate': False,
        'duplicate_subfunctions': []
    }
    
    # 获取当前系统下所有模块的所有子功能
    all_subfunctions = conn.execute("""
        SELECT sf.id, sf.function_name, sf.function_code, m.module_code, m.module_name
        FROM sub_functions sf
        JOIN modules m ON sf.module_id = m.id
        WHERE sf.system_id = ? AND sf.module_id != ?
    """, (system_id, module_id)).fetchall()
    
    # 检查每个新子功能是否重复
    for new_sf in sub_functions:
        new_name = new_sf.get('function_name', '').strip()
        new_code = new_sf.get('function_code', '').strip()
        
        for existing_sf in all_subfunctions:
            existing_name = existing_sf['function_name']
            existing_code = existing_sf['function_code'] or ''
            
            # 检查名称相似度
            name_similarity = calculate_similarity(new_name, existing_name)
            code_similarity = calculate_similarity(new_code, existing_code) if new_code and existing_code else 0
            
            if name_similarity >= similarity_threshold or (code_similarity >= 0.9 and new_code):
                result['has_duplicate'] = True
                result['duplicate_subfunctions'].append({
                    'new_function_name': new_name,
                    'new_function_code': new_code,
                    'existing_function_name': existing_name,
                    'existing_function_code': existing_code,
                    'existing_module_code': existing_sf['module_code'],
                    'existing_module_name': existing_sf['module_name'],
                    'name_similarity': name_similarity,
                    'code_similarity': code_similarity,
                    'reason': f'名称相似度 {name_similarity:.1%}' if name_similarity >= similarity_threshold else f'代码相似度 {code_similarity:.1%}'
                })
                break  # 每个新子功能只记录第一个匹配的
    
    return result

def format_number(value, default=0.0):
    """安全格式化数字，处理None值"""
    if value is None:
        return default
    try:
        return float(value)
    except (ValueError, TypeError):
        return default

def safe_get(row, key, default=None):
    """安全从sqlite3.Row对象获取值"""
    try:
        value = row[key]
        return value if value is not None else default
    except (KeyError, IndexError, TypeError):
        return default

def get_current_system_id():
    """获取当前选择的系统ID"""
    if 'current_system_id' in session:
        return session['current_system_id']
    
    # 如果没有选择系统，获取默认系统
    try:
        conn = get_db_connection()
        # 检查systems表是否存在
        cursor = conn.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='systems'")
        if not cursor.fetchone():
            conn.close()
            # 表不存在，尝试自动迁移
            try:
                from migrate_add_systems import migrate_database
                if migrate_database(DB_PATH):
                    # 迁移成功，重新获取
                    conn = get_db_connection()
                    default_system = conn.execute("SELECT id FROM systems WHERE is_default = 1 LIMIT 1").fetchone()
                    conn.close()
                    if default_system:
                        system_id = default_system['id']
                        session['current_system_id'] = system_id
                        return system_id
                else:
                    # 迁移失败，返回None
                    return None
            except Exception as e:
                print(f"自动迁移失败: {e}")
                return None
        
        default_system = conn.execute("SELECT id FROM systems WHERE is_default = 1 LIMIT 1").fetchone()
        conn.close()
        
        if default_system:
            system_id = default_system['id']
            session['current_system_id'] = system_id
            return system_id
        
        return None
    except Exception as e:
        print(f"获取系统ID失败: {e}")
        return None

def set_current_system_id(system_id):
    """设置当前选择的系统ID"""
    session['current_system_id'] = system_id

@app.before_request
def before_request():
    """在每个请求前确保有当前系统"""
    try:
        if 'current_system_id' not in session:
            get_current_system_id()
    except Exception as e:
        # 如果获取系统ID失败，不阻止请求继续
        print(f"before_request错误: {e}")
        pass

@app.route('/')
def index():
    """首页 - 显示模块列表"""
    try:
        conn = get_db_connection()
        current_system_id = get_current_system_id()
        
        # 获取所有系统
        systems = conn.execute("SELECT * FROM systems ORDER BY is_default DESC, created_at").fetchall()
        
        # 获取所有分类及其模块（按当前系统过滤）
        categories_raw = conn.execute("""
            SELECT c.*, 
                   COUNT(m.id) as module_count,
                   COALESCE(SUM(m.expected), 0) as total_expected
            FROM module_categories c
            LEFT JOIN modules m ON c.id = m.category_id AND m.system_id = ?
            WHERE c.system_id = ?
            GROUP BY c.id
            ORDER BY c.sort_order
        """, (current_system_id, current_system_id)).fetchall()
        
        # 格式化分类数据，确保 total_expected 格式化为两位小数
        categories = []
        for cat in categories_raw:
            cat_dict = dict(cat)
            cat_dict['total_expected'] = round(float(cat_dict['total_expected']), 2)
            categories.append(cat_dict)
        
        # 获取所有模块（使用LEFT JOIN避免没有模块时出错，按当前系统过滤）
        modules_raw = conn.execute("""
            SELECT m.*, c.name as category_name, c.code as category_code
            FROM modules m
            LEFT JOIN module_categories c ON m.category_id = c.id
            WHERE m.system_id = ?
            ORDER BY c.sort_order, m.sort_order
        """, (current_system_id,)).fetchall()
        
        # 格式化模块数据，确保 expected 格式化为两位小数
        modules = []
        for module in modules_raw:
            module_dict = dict(module)
            if module_dict.get('expected') is not None:
                module_dict['expected'] = round(float(module_dict['expected']), 2)
            modules.append(module_dict)
        
        conn.close()
        
        return render_template('index.html', categories=categories, modules=modules, systems=systems, current_system_id=current_system_id)
    except FileNotFoundError as e:
        flash(str(e), 'error')
        return render_template('index.html', categories=[], modules=[])
    except Exception as e:
        flash(f'加载数据时出错: {str(e)}', 'error')
        return render_template('index.html', categories=[], modules=[])

@app.route('/system/switch', methods=['POST'])
def system_switch():
    """切换系统"""
    data = request.get_json()
    system_id = data.get('system_id')
    
    if system_id:
        conn = get_db_connection()
        system = conn.execute("SELECT * FROM systems WHERE id = ?", (system_id,)).fetchone()
        conn.close()
        
        if system:
            set_current_system_id(system_id)
            return jsonify({'success': True, 'message': f'已切换到系统: {system["system_name"]}'})
    
    return jsonify({'success': False, 'message': '系统不存在'}), 400

@app.route('/system/list')
def system_list():
    """系统列表页面"""
    conn = get_db_connection()
    systems = conn.execute("SELECT * FROM systems ORDER BY is_default DESC, created_at").fetchall()
    current_system_id = get_current_system_id()
    conn.close()
    
    return render_template('system_list.html', systems=systems, current_system_id=current_system_id)

@app.route('/system/new', methods=['GET', 'POST'])
def system_new():
    """新建系统"""
    conn = get_db_connection()
    
    if request.method == 'POST':
        data = request.form
        system_code = data.get('system_code')
        system_name = data.get('system_name')
        description = data.get('description', '')
        is_default = 1 if data.get('is_default') == 'on' else 0
        
        # 如果设置为默认系统，先取消其他系统的默认状态
        if is_default:
            conn.execute("UPDATE systems SET is_default = 0")
        
        try:
            conn.execute("""
                INSERT INTO systems (system_code, system_name, description, is_default)
                VALUES (?, ?, ?, ?)
            """, (system_code, system_name, description, is_default))
            conn.commit()
            flash('系统创建成功', 'success')
            
            # 如果设置为默认系统，切换到新系统
            if is_default:
                new_system = conn.execute("SELECT id FROM systems WHERE system_code = ?", (system_code,)).fetchone()
                if new_system:
                    set_current_system_id(new_system['id'])
            
            conn.close()
            return redirect(url_for('system_list'))
        except sqlite3.IntegrityError:
            conn.close()
            flash('系统代码已存在', 'error')
            return render_template('system_form.html', system=None)
    
    conn.close()
    return render_template('system_form.html', system=None)

@app.route('/system/<int:system_id>/edit', methods=['GET', 'POST'])
def system_edit(system_id):
    """编辑系统"""
    conn = get_db_connection()
    system = conn.execute("SELECT * FROM systems WHERE id = ?", (system_id,)).fetchone()
    
    if not system:
        flash('系统不存在', 'error')
        conn.close()
        return redirect(url_for('system_list'))
    
    if request.method == 'POST':
        data = request.form
        system_name = data.get('system_name')
        description = data.get('description', '')
        is_default = 1 if data.get('is_default') == 'on' else 0
        
        # 如果设置为默认系统，先取消其他系统的默认状态
        if is_default:
            conn.execute("UPDATE systems SET is_default = 0")
        
        conn.execute("""
            UPDATE systems SET
                system_name = ?, description = ?, is_default = ?, updated_at = CURRENT_TIMESTAMP
            WHERE id = ?
        """, (system_name, description, is_default, system_id))
        conn.commit()
        conn.close()
        
        flash('系统更新成功', 'success')
        return redirect(url_for('system_list'))
    
    conn.close()
    return render_template('system_form.html', system=system)

@app.route('/system/<int:system_id>/delete', methods=['POST'])
def system_delete(system_id):
    """删除系统"""
    conn = get_db_connection()
    
    # 检查是否是默认系统
    system = conn.execute("SELECT * FROM systems WHERE id = ?", (system_id,)).fetchone()
    if not system:
        flash('系统不存在', 'error')
        conn.close()
        return redirect(url_for('system_list'))
    
    # 检查是否有数据
    module_count = conn.execute("SELECT COUNT(*) FROM modules WHERE system_id = ?", (system_id,)).fetchone()[0]
    if module_count > 0:
        flash('系统下存在模块，无法删除', 'error')
        conn.close()
        return redirect(url_for('system_list'))
    
    conn.execute("DELETE FROM systems WHERE id = ?", (system_id,))
    conn.commit()
    conn.close()
    
    # 如果删除的是当前系统，切换到默认系统
    if session.get('current_system_id') == system_id:
        session.pop('current_system_id', None)
        get_current_system_id()
    
    flash('系统删除成功', 'success')
    return redirect(url_for('system_list'))

@app.route('/module/<module_code>')
def module_detail(module_code):
    """模块详情页"""
    conn = get_db_connection()
    current_system_id = get_current_system_id()
    
    # 获取模块信息（按当前系统过滤）
    module = conn.execute("""
        SELECT m.*, c.name as category_name, c.code as category_code
        FROM modules m
        JOIN module_categories c ON m.category_id = c.id
        WHERE m.module_code = ? AND m.system_id = ?
    """, (module_code, current_system_id)).fetchone()
    
    if not module:
        flash('模块不存在', 'error')
        return redirect(url_for('index'))
    
    # 获取子功能（按当前系统过滤）
    sub_functions = conn.execute("""
        SELECT * FROM sub_functions
        WHERE module_id = ? AND system_id = ?
        ORDER BY sort_order
    """, (module['id'], current_system_id)).fetchall()
    
    # 获取依赖关系（包含依赖模块的代码，用于跳转，按当前系统过滤）
    # 先通过 depends_on_module_id 关联，如果没有则尝试通过名称匹配
    dependencies_raw = conn.execute("""
        SELECT d.*, m.module_code as depends_on_module_code
        FROM dependencies d
        LEFT JOIN modules m ON d.depends_on_module_id = m.id AND m.system_id = ?
        WHERE d.module_id = ? AND d.system_id = ?
    """, (current_system_id, module['id'], current_system_id)).fetchall()
    
    # 对于没有关联到模块的依赖，尝试通过名称匹配模块（在当前系统内）
    dependencies = []
    for dep in dependencies_raw:
        dep_dict = dict(dep)
        # 如果没有关联到模块，尝试通过名称查找（在当前系统内）
        if not dep_dict.get('depends_on_module_code') and dep_dict.get('depends_on_name'):
            dep_name = dep_dict['depends_on_name']
            # 清理名称（移除"公共模块-"、"桌面端-"、"移动端-"等前缀）
            clean_name = dep_name.replace('公共模块-', '').replace('桌面端-', '').replace('移动端-', '').strip()
            
            # 尝试多种匹配方式（在当前系统内）
            matched_module = None
            # 1. 精确匹配（原始名称和清理后的名称）
            matched_module = conn.execute("""
                SELECT module_code FROM modules
                WHERE (module_name = ? OR module_name = ?) AND system_id = ?
                LIMIT 1
            """, (dep_name, clean_name, current_system_id)).fetchone()
            
            # 2. 如果没找到，尝试部分匹配（清理后的名称）
            if not matched_module:
                matched_module = conn.execute("""
                    SELECT module_code FROM modules
                    WHERE (module_name LIKE ? OR module_name LIKE ?) AND system_id = ?
                    LIMIT 1
                """, (f"%{clean_name}%", f"%{dep_name}%", current_system_id)).fetchone()
            
            # 3. 如果还没找到，尝试反向匹配（模块名称包含依赖名称）
            if not matched_module:
                matched_module = conn.execute("""
                    SELECT module_code FROM modules
                    WHERE (? LIKE '%' || module_name || '%' OR ? LIKE '%' || module_name || '%') AND system_id = ?
                    LIMIT 1
                """, (dep_name, clean_name, current_system_id)).fetchone()
            
            # 4. 特殊处理：技术预研相关（在当前系统内）
            if not matched_module and ('技术预研' in dep_name or '技术预研' in clean_name):
                matched_module = conn.execute("""
                    SELECT module_code FROM modules
                    WHERE (module_name LIKE '%技术预研%' OR module_name LIKE '%技术%预研%') AND system_id = ?
                    LIMIT 1
                """, (current_system_id,)).fetchone()
            
            if matched_module:
                dep_dict['depends_on_module_code'] = matched_module['module_code']
        dependencies.append(dep_dict)
    
    # 获取导航信息（上一个模块、下一个模块，按当前系统过滤）
    prev_module = None
    next_module = None
    if safe_get(module, 'prev_module_code'):
        prev_module = conn.execute("""
            SELECT m.module_code, m.module_name, c.code as category_code
            FROM modules m
            LEFT JOIN module_categories c ON m.category_id = c.id
            WHERE m.module_code = ? AND m.system_id = ?
        """, (safe_get(module, 'prev_module_code'), current_system_id)).fetchone()
    
    if safe_get(module, 'next_module_code'):
        next_module = conn.execute("""
            SELECT m.module_code, m.module_name, c.code as category_code
            FROM modules m
            LEFT JOIN module_categories c ON m.category_id = c.id
            WHERE m.module_code = ? AND m.system_id = ?
        """, (safe_get(module, 'next_module_code'), current_system_id)).fetchone()
    
    # 获取所有分类（用于编辑，按当前系统过滤）
    categories = conn.execute("SELECT * FROM module_categories WHERE system_id = ? ORDER BY sort_order", (current_system_id,)).fetchall()
    
    # 获取拓扑排序信息
    # 计算当前模块在拓扑排序中的位置
    current_sort_order = safe_get(module, 'sort_order', 0)
    
    # 获取拓扑排序中的前一个和后一个模块（按当前系统过滤）
    topology_prev_module = None
    topology_next_module = None
    
    if current_sort_order > 0:
        # 获取前一个模块（sort_order < 当前，最大的那个，按当前系统过滤）
        topology_prev = conn.execute("""
            SELECT m.module_code, m.module_name, c.code as category_code
            FROM modules m
            LEFT JOIN module_categories c ON m.category_id = c.id
            WHERE m.sort_order > 0 AND m.sort_order < ? AND m.system_id = ?
            ORDER BY m.sort_order DESC
            LIMIT 1
        """, (current_sort_order, current_system_id)).fetchone()
        if topology_prev:
            topology_prev_module = topology_prev
        
        # 获取后一个模块（sort_order > 当前，最小的那个，按当前系统过滤）
        topology_next = conn.execute("""
            SELECT m.module_code, m.module_name, c.code as category_code
            FROM modules m
            LEFT JOIN module_categories c ON m.category_id = c.id
            WHERE m.sort_order > ? AND m.system_id = ?
            ORDER BY m.sort_order ASC
            LIMIT 1
        """, (current_sort_order, current_system_id)).fetchone()
        if topology_next:
            topology_next_module = topology_next
    
    # 获取总模块数（用于显示"第X个，共Y个"，按当前系统过滤）
    total_modules_result = conn.execute("SELECT COUNT(*) FROM modules WHERE sort_order > 0 AND system_id = ?", (current_system_id,)).fetchone()
    total_modules_count = total_modules_result[0] if total_modules_result else 0
    
    conn.close()
    
    return render_template('module_detail.html', 
                         module=module, 
                         sub_functions=sub_functions,
                         dependencies=dependencies,
                         categories=categories,
                         prev_module=prev_module,
                         next_module=next_module,
                         topology_prev_module=topology_prev_module,
                         topology_next_module=topology_next_module,
                         total_modules_count=total_modules_count)

@app.route('/category', methods=['GET'])
def category_list():
    """分类列表页面"""
    conn = get_db_connection()
    current_system_id = get_current_system_id()
    
    # 获取所有分类及其模块数量（按当前系统过滤）
    categories = conn.execute("""
        SELECT c.*, COUNT(m.id) as module_count
        FROM module_categories c
        LEFT JOIN modules m ON c.id = m.category_id AND m.system_id = ?
        WHERE c.system_id = ?
        GROUP BY c.id
        ORDER BY c.sort_order, c.id
    """, (current_system_id, current_system_id)).fetchall()
    
    conn.close()
    return render_template('category_list.html', categories=categories)

@app.route('/category/new', methods=['POST'])
def category_new():
    """新建分类"""
    conn = get_db_connection()
    current_system_id = get_current_system_id()
    
    try:
        data = request.form
        code = data.get('code', '').strip().lower()
        name = data.get('name', '').strip()
        
        if not code or not name:
            flash('分类代码和名称不能为空', 'error')
            conn.close()
            return redirect(url_for('category_list'))
        
        # 验证分类代码格式（只能包含小写字母、数字、下划线和连字符）
        import re
        if not re.match(r'^[a-z0-9_-]+$', code):
            flash('分类代码只能包含小写字母、数字、下划线和连字符', 'error')
            conn.close()
            return redirect(url_for('category_list'))
        
        # 检查当前系统ID是否有效
        if not current_system_id:
            flash('当前系统ID无效，请先选择系统', 'error')
            conn.close()
            return redirect(url_for('category_list'))
        
        # 检查分类代码是否已存在（同一系统内）
        # 唯一约束现在是 (system_id, code)，所以只需要检查当前系统
        existing = conn.execute(
            "SELECT id, name FROM module_categories WHERE code = ? AND system_id = ?",
            (code, current_system_id)
        ).fetchone()
        
        if existing:
            flash(f'分类代码 "{code}" 在当前系统中已存在（分类名称：{existing["name"]}）', 'error')
            conn.close()
            return redirect(url_for('category_list'))
        
        # 插入新分类（确保 system_id 不为 NULL）
        conn.execute("""
            INSERT INTO module_categories (system_id, code, name, description, sort_order)
            VALUES (?, ?, ?, ?, ?)
        """, (
            current_system_id,
            code,
            name,
            data.get('description', ''),
            int(data.get('sort_order', 0))
        ))
        
        conn.commit()
        conn.close()
        
        flash('分类创建成功', 'success')
        return redirect(url_for('category_list'))
        
    except sqlite3.IntegrityError as e:
        conn.rollback()
        conn.close()
        error_msg = str(e)
        # 检查是否是唯一约束错误
        if 'UNIQUE constraint' in error_msg:
            # 再次检查，可能是数据库约束问题
            conn2 = get_db_connection()
            existing_check = conn2.execute(
                "SELECT id, name FROM module_categories WHERE code = ? AND system_id = ?",
                (code, current_system_id)
            ).fetchone()
            conn2.close()
            
            if existing_check:
                flash(f'分类代码 "{code}" 在当前系统中已存在（分类名称：{existing_check["name"]}），请使用其他代码', 'error')
            else:
                # 可能是数据库约束定义问题，提示用户运行迁移脚本
                flash(f'分类代码 "{code}" 创建失败。可能是数据库结构问题，请运行迁移脚本: python migrate_add_systems.py', 'error')
        else:
            flash(f'创建分类失败: {error_msg}', 'error')
        return redirect(url_for('category_list'))
    except Exception as e:
        conn.rollback()
        conn.close()
        flash(f'创建分类失败: {str(e)}', 'error')
        return redirect(url_for('category_list'))

@app.route('/category/<int:category_id>/edit', methods=['POST'])
def category_edit(category_id):
    """编辑分类"""
    conn = get_db_connection()
    current_system_id = get_current_system_id()
    
    # 验证分类是否存在且属于当前系统
    category = conn.execute(
        "SELECT id FROM module_categories WHERE id = ? AND system_id = ?",
        (category_id, current_system_id)
    ).fetchone()
    
    if not category:
        flash('分类不存在或不属于当前系统', 'error')
        conn.close()
        return redirect(url_for('category_list'))
    
    data = request.form
    name = data.get('name', '').strip()
    
    if not name:
        flash('分类名称不能为空', 'error')
        conn.close()
        return redirect(url_for('category_list'))
    
    # 更新分类
    conn.execute("""
        UPDATE module_categories SET
            name = ?, description = ?, sort_order = ?
        WHERE id = ? AND system_id = ?
    """, (
        name,
        data.get('description', ''),
        int(data.get('sort_order', 0)),
        category_id,
        current_system_id
    ))
    
    conn.commit()
    conn.close()
    
    flash('分类更新成功', 'success')
    return redirect(url_for('category_list'))

@app.route('/category/<int:category_id>/delete', methods=['POST'])
def category_delete(category_id):
    """删除分类"""
    conn = get_db_connection()
    current_system_id = get_current_system_id()
    
    # 验证分类是否存在且属于当前系统
    category = conn.execute(
        "SELECT id, name FROM module_categories WHERE id = ? AND system_id = ?",
        (category_id, current_system_id)
    ).fetchone()
    
    if not category:
        flash('分类不存在或不属于当前系统', 'error')
        conn.close()
        return redirect(url_for('category_list'))
    
    # 检查是否有模块使用此分类
    modules_count = conn.execute(
        "SELECT COUNT(*) as count FROM modules WHERE category_id = ? AND system_id = ?",
        (category_id, current_system_id)
    ).fetchone()
    
    if modules_count['count'] > 0:
        flash(f'无法删除分类 "{category["name"]}"，因为还有 {modules_count["count"]} 个模块使用此分类', 'error')
        conn.close()
        return redirect(url_for('category_list'))
    
    # 删除分类
    conn.execute(
        "DELETE FROM module_categories WHERE id = ? AND system_id = ?",
        (category_id, current_system_id)
    )
    
    conn.commit()
    conn.close()
    
    flash('分类删除成功', 'success')
    return redirect(url_for('category_list'))

@app.route('/module/<module_code>/workload')
def module_workload_display(module_code):
    """模块级别工作量展示视图 - 支持Markdown预览"""
    try:
        conn = get_db_connection()
        current_system_id = get_current_system_id()
        
        # 获取模块信息（按当前系统过滤）
        module = conn.execute("""
            SELECT m.*, c.name as category_name, c.code as category_code
            FROM modules m
            LEFT JOIN module_categories c ON m.category_id = c.id
            WHERE m.module_code = ? AND m.system_id = ?
        """, (module_code, current_system_id)).fetchone()
        
        if not module:
            flash('模块不存在', 'error')
            return redirect(url_for('index'))
        
        # 获取子功能
        sub_functions = conn.execute("""
            SELECT * FROM sub_functions
            WHERE module_id = ?
            ORDER BY sort_order
        """, (module['id'],)).fetchall()
        
        # 获取依赖关系（包含依赖模块的代码，用于跳转，按当前系统过滤）
        # 先通过 depends_on_module_id 关联，如果没有则尝试通过名称匹配
        dependencies_raw = conn.execute("""
            SELECT d.*, m.module_code as depends_on_module_code
            FROM dependencies d
            LEFT JOIN modules m ON d.depends_on_module_id = m.id AND m.system_id = ?
            WHERE d.module_id = ? AND d.system_id = ?
        """, (current_system_id, module['id'], current_system_id)).fetchall()
        
        # 对于没有关联到模块的依赖，尝试通过名称匹配模块（在当前系统内）
        dependencies = []
        for dep in dependencies_raw:
            dep_dict = dict(dep)
            # 如果没有关联到模块，尝试通过名称查找（在当前系统内）
            if not dep_dict.get('depends_on_module_code') and dep_dict.get('depends_on_name'):
                dep_name = dep_dict['depends_on_name']
                # 清理名称（移除"公共模块-"、"桌面端-"、"移动端-"等前缀）
                clean_name = dep_name.replace('公共模块-', '').replace('桌面端-', '').replace('移动端-', '').strip()
                
                # 尝试多种匹配方式（在当前系统内）
                matched_module = None
                # 1. 精确匹配（原始名称和清理后的名称）
                matched_module = conn.execute("""
                    SELECT module_code FROM modules
                    WHERE (module_name = ? OR module_name = ?) AND system_id = ?
                    LIMIT 1
                """, (dep_name, clean_name, current_system_id)).fetchone()
                
                # 2. 如果没找到，尝试部分匹配（清理后的名称）
                if not matched_module:
                    matched_module = conn.execute("""
                        SELECT module_code FROM modules
                        WHERE (module_name LIKE ? OR module_name LIKE ?) AND system_id = ?
                        LIMIT 1
                    """, (f"%{clean_name}%", f"%{dep_name}%", current_system_id)).fetchone()
                
                # 3. 如果还没找到，尝试反向匹配（模块名称包含依赖名称）
                if not matched_module:
                    matched_module = conn.execute("""
                        SELECT module_code FROM modules
                        WHERE (? LIKE '%' || module_name || '%' OR ? LIKE '%' || module_name || '%') AND system_id = ?
                        LIMIT 1
                    """, (dep_name, clean_name, current_system_id)).fetchone()
                
                # 4. 特殊处理：技术预研相关（在当前系统内）
                if not matched_module and ('技术预研' in dep_name or '技术预研' in clean_name):
                    matched_module = conn.execute("""
                        SELECT module_code FROM modules
                        WHERE (module_name LIKE '%技术预研%' OR module_name LIKE '%技术%预研%') AND system_id = ?
                        LIMIT 1
                    """, (current_system_id,)).fetchone()
                
                if matched_module:
                    dep_dict['depends_on_module_code'] = matched_module['module_code']
            dependencies.append(dep_dict)
        
        # 获取导航信息（上一个模块、下一个模块，按当前系统过滤）
        prev_module = None
        next_module = None
        if safe_get(module, 'prev_module_code'):
            prev_module = conn.execute("""
                SELECT m.module_code, m.module_name, c.code as category_code
                FROM modules m
                LEFT JOIN module_categories c ON m.category_id = c.id
                WHERE m.module_code = ? AND m.system_id = ?
            """, (safe_get(module, 'prev_module_code'), current_system_id)).fetchone()
        
        if safe_get(module, 'next_module_code'):
            next_module = conn.execute("""
                SELECT m.module_code, m.module_name, c.code as category_code
                FROM modules m
                LEFT JOIN module_categories c ON m.category_id = c.id
                WHERE m.module_code = ? AND m.system_id = ?
            """, (safe_get(module, 'next_module_code'), current_system_id)).fetchone()
        
        # 生成Markdown内容
        markdown_content = generate_module_workload_markdown(module, sub_functions)
        
        # 计算统计数据
        total_subfunctions = len(sub_functions)
        total_expected = format_number(safe_get(module, 'expected'))
        subfunctions_total = sum(format_number(safe_get(sf, 'expected')) for sf in sub_functions)
        
        stats = {
            'module_name': safe_get(module, 'module_name', '未知模块'),
            'module_code': safe_get(module, 'module_code', ''),
            'category_name': safe_get(module, 'category_name', '未分类'),
            'total_subfunctions': total_subfunctions,
            'module_expected': total_expected,
            'subfunctions_total': subfunctions_total
        }
        
        conn.close()
        
        return render_template('module_workload_display.html', 
                             markdown_content=markdown_content,
                             stats=stats,
                             module=module,
                             sub_functions=sub_functions,
                             dependencies=dependencies,
                             prev_module=prev_module,
                             next_module=next_module)
    except FileNotFoundError as e:
        flash(str(e), 'error')
        return redirect(url_for('index'))
    except Exception as e:
        flash(f'加载数据时出错: {str(e)}', 'error')
        return redirect(url_for('module_detail', module_code=module_code))

@app.route('/module/new', methods=['GET', 'POST'])
def module_new():
    """新建模块"""
    conn = get_db_connection()
    current_system_id = get_current_system_id()
    
    if request.method == 'POST':
        data = request.form
        
        # 计算期望值
        expected = calculate_expected(
            float(data.get('optimistic') or 0),
            float(data.get('most_likely') or 0),
            float(data.get('pessimistic') or 0)
        )
        
        # 插入模块（包含system_id）
        conn.execute("""
            INSERT INTO modules (
                system_id, category_id, module_code, module_name, file_path, description,
                optimistic, most_likely, pessimistic, expected, priority, sort_order
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            current_system_id,
            data['category_id'],
            data['module_code'],
            data['module_name'],
            data['file_path'],
            data.get('description', ''),
            float(data.get('optimistic') or 0),
            float(data.get('most_likely') or 0),
            float(data.get('pessimistic') or 0),
            expected,
            data.get('priority', 'P1'),
            int(data.get('sort_order', 0))
        ))
        
        conn.commit()
        conn.close()
        
        flash('模块创建成功', 'success')
        return redirect(url_for('module_detail', module_code=data['module_code']))
    
    # GET请求 - 显示表单（按当前系统过滤分类）
    categories = conn.execute("SELECT * FROM module_categories WHERE system_id = ? ORDER BY sort_order", (current_system_id,)).fetchall()
    conn.close()
    
    return render_template('module_form.html', categories=categories, module=None)

@app.route('/module/<module_code>/edit', methods=['GET', 'POST'])
def module_edit(module_code):
    """编辑模块"""
    conn = get_db_connection()
    current_system_id = get_current_system_id()
    
    module = conn.execute("SELECT * FROM modules WHERE module_code = ? AND system_id = ?", (module_code, current_system_id)).fetchone()
    
    if not module:
        flash('模块不存在', 'error')
        conn.close()
        return redirect(url_for('index'))
    
    if request.method == 'POST':
        data = request.form
        
        # 计算期望值
        expected = calculate_expected(
            float(data.get('optimistic') or 0),
            float(data.get('most_likely') or 0),
            float(data.get('pessimistic') or 0)
        )
        
        # 更新模块
        conn.execute("""
            UPDATE modules SET
                category_id = ?, module_name = ?, file_path = ?, description = ?,
                optimistic = ?, most_likely = ?, pessimistic = ?, expected = ?,
                priority = ?, sort_order = ?, updated_at = CURRENT_TIMESTAMP
            WHERE module_code = ? AND system_id = ?
        """, (
            data['category_id'],
            data['module_name'],
            data['file_path'],
            data.get('description', ''),
            float(data.get('optimistic') or 0),
            float(data.get('most_likely') or 0),
            float(data.get('pessimistic') or 0),
            expected,
            data.get('priority', 'P1'),
            int(data.get('sort_order', 0)),
            module_code,
            current_system_id
        ))
        
        conn.commit()
        conn.close()
        
        flash('模块更新成功', 'success')
        return redirect(url_for('module_detail', module_code=module_code))
    
    # GET请求 - 显示表单（按当前系统过滤分类）
    categories = conn.execute("SELECT * FROM module_categories WHERE system_id = ? ORDER BY sort_order", (current_system_id,)).fetchall()
    conn.close()
    
    return render_template('module_form.html', categories=categories, module=module)

@app.route('/api/module/<module_code>/preview', methods=['GET'])
def api_module_preview(module_code):
    """获取模块预览信息（用于删除预览）"""
    conn = get_db_connection()
    current_system_id = get_current_system_id()
    
    # 获取模块信息
    module = conn.execute("""
        SELECT m.*, c.name as category_name
        FROM modules m
        LEFT JOIN module_categories c ON m.category_id = c.id
        WHERE m.module_code = ? AND m.system_id = ?
    """, (module_code, current_system_id)).fetchone()
    
    if not module:
        conn.close()
        return jsonify({
            'success': False,
            'message': '模块不存在或不属于当前系统'
        }), 404
    
    # 获取子功能列表
    sub_functions = conn.execute("""
        SELECT id, function_name, function_code, expected
        FROM sub_functions
        WHERE module_id = ? AND system_id = ?
        ORDER BY sort_order
    """, (module['id'], current_system_id)).fetchall()
    
    conn.close()
    
    return jsonify({
        'success': True,
        'module': dict(module),
        'sub_functions': [dict(sf) for sf in sub_functions]
    })

@app.route('/module/<module_code>/delete', methods=['POST'])
def module_delete(module_code):
    """删除模块"""
    conn = get_db_connection()
    current_system_id = get_current_system_id()
    
    # 验证模块是否存在且属于当前系统
    module = conn.execute(
        "SELECT id, module_name FROM modules WHERE module_code = ? AND system_id = ?",
        (module_code, current_system_id)
    ).fetchone()
    
    if not module:
        flash('模块不存在或不属于当前系统', 'error')
        conn.close()
        return redirect(url_for('index'))
    
    # 检查是否有子功能
    subfunctions_count = conn.execute(
        "SELECT COUNT(*) as count FROM sub_functions WHERE module_id = ? AND system_id = ?",
        (module['id'], current_system_id)
    ).fetchone()
    
    subfunctions_count = subfunctions_count['count'] if subfunctions_count else 0
    
    # 检查是否有依赖关系（作为被依赖的模块）
    dependencies_count = conn.execute(
        "SELECT COUNT(*) as count FROM dependencies WHERE depends_on_module_id = ? AND system_id = ?",
        (module['id'], current_system_id)
    ).fetchone()
    
    dependencies_count = dependencies_count['count'] if dependencies_count else 0
    
    # 删除模块（级联删除子功能，因为外键设置了 ON DELETE CASCADE）
    # 但需要先删除依赖关系
    if dependencies_count > 0:
        conn.execute(
            "DELETE FROM dependencies WHERE depends_on_module_id = ? AND system_id = ?",
            (module['id'], current_system_id)
        )
    
    # 删除模块（子功能会自动删除，因为外键设置了 ON DELETE CASCADE）
    conn.execute(
        "DELETE FROM modules WHERE module_code = ? AND system_id = ?",
        (module_code, current_system_id)
    )
    
    conn.commit()
    conn.close()
    
    if subfunctions_count > 0:
        flash(f'模块 "{module["module_name"]}" 删除成功，同时删除了 {subfunctions_count} 个子功能', 'success')
    else:
        flash(f'模块 "{module["module_name"]}" 删除成功', 'success')
    
    return redirect(url_for('index'))

@app.route('/subfunction/new/<int:module_id>', methods=['POST'])
def subfunction_new(module_id):
    """新建子功能"""
    conn = get_db_connection()
    current_system_id = get_current_system_id()
    
    # 验证模块属于当前系统
    module = conn.execute("SELECT module_code, system_id FROM modules WHERE id = ?", (module_id,)).fetchone()
    if not module or module['system_id'] != current_system_id:
        flash('模块不存在或不属于当前系统', 'error')
        conn.close()
        return redirect(url_for('index'))
    
    data = request.form
    
    # 计算期望值
    expected = calculate_expected(
        float(data.get('optimistic') or 0),
        float(data.get('most_likely') or 0),
        float(data.get('pessimistic') or 0)
    )
    
    conn.execute("""
        INSERT INTO sub_functions (
            system_id, module_id, function_name, function_code, overview, work_content,
            technical_points, risk_points, optimistic, most_likely, pessimistic,
            expected, sort_order
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    """, (
        current_system_id,
        module_id,
        data['function_name'],
        data.get('function_code', ''),
        data.get('overview', ''),
        data.get('work_content', ''),
        data.get('technical_points', ''),
        data.get('risk_points', ''),
        float(data.get('optimistic') or 0),
        float(data.get('most_likely') or 0),
        float(data.get('pessimistic') or 0),
        expected,
        int(data.get('sort_order', 0))
    ))
    
    conn.commit()
    conn.close()
    
    flash('子功能添加成功', 'success')
    return redirect(url_for('module_detail', module_code=module['module_code']))

@app.route('/api/subfunction/<int:subfunction_id>', methods=['GET'])
def api_subfunction_detail(subfunction_id):
    """获取子功能详情API（用于编辑）"""
    conn = get_db_connection()
    current_system_id = get_current_system_id()
    
    # 获取子功能信息
    sub_func = conn.execute(
        "SELECT * FROM sub_functions WHERE id = ? AND system_id = ?",
        (subfunction_id, current_system_id)
    ).fetchone()
    
    conn.close()
    
    if not sub_func:
        return jsonify({
            'success': False,
            'message': '子功能不存在或不属于当前系统'
        }), 404
    
    return jsonify({
        'success': True,
        'subfunction': dict(sub_func)
    })

@app.route('/subfunction/<int:subfunction_id>/edit', methods=['POST'])
def subfunction_edit(subfunction_id):
    """编辑子功能"""
    conn = get_db_connection()
    current_system_id = get_current_system_id()
    
    # 验证子功能属于当前系统
    sub_func = conn.execute("SELECT module_id, system_id FROM sub_functions WHERE id = ?", (subfunction_id,)).fetchone()
    if not sub_func or sub_func['system_id'] != current_system_id:
        flash('子功能不存在或不属于当前系统', 'error')
        conn.close()
        return redirect(url_for('index'))
    
    data = request.form
    
    # 计算期望值
    expected = calculate_expected(
        float(data.get('optimistic') or 0),
        float(data.get('most_likely') or 0),
        float(data.get('pessimistic') or 0)
    )
    
    conn.execute("""
        UPDATE sub_functions SET
            function_name = ?, function_code = ?, overview = ?, work_content = ?,
            technical_points = ?, risk_points = ?, optimistic = ?, most_likely = ?,
            pessimistic = ?, expected = ?, sort_order = ?, updated_at = CURRENT_TIMESTAMP
        WHERE id = ? AND system_id = ?
    """, (
        data['function_name'],
        data.get('function_code', ''),
        data.get('overview', ''),
        data.get('work_content', ''),
        data.get('technical_points', ''),
        data.get('risk_points', ''),
        float(data.get('optimistic') or 0),
        float(data.get('most_likely') or 0),
        float(data.get('pessimistic') or 0),
        expected,
        int(data.get('sort_order', 0)),
        subfunction_id,
        current_system_id
    ))
    
    conn.commit()
    
    # 获取模块代码用于重定向
    module = conn.execute("SELECT module_code FROM modules WHERE id = ?", (sub_func['module_id'],)).fetchone()
    conn.close()
    
    flash('子功能更新成功', 'success')
    return redirect(url_for('module_detail', module_code=module['module_code']))

@app.route('/subfunction/<int:subfunction_id>/delete', methods=['POST'])
def subfunction_delete(subfunction_id):
    """删除子功能"""
    conn = get_db_connection()
    current_system_id = get_current_system_id()
    
    # 获取模块代码用于重定向（验证子功能属于当前系统）
    sub_func = conn.execute("SELECT module_id, system_id FROM sub_functions WHERE id = ?", (subfunction_id,)).fetchone()
    if not sub_func or sub_func['system_id'] != current_system_id:
        flash('子功能不存在或不属于当前系统', 'error')
        conn.close()
        return redirect(url_for('index'))
    
    module = conn.execute("SELECT module_code FROM modules WHERE id = ?", (sub_func['module_id'],)).fetchone()
    
    conn.execute("DELETE FROM sub_functions WHERE id = ? AND system_id = ?", (subfunction_id, current_system_id))
    conn.commit()
    conn.close()
    
    flash('子功能删除成功', 'success')
    return redirect(url_for('module_detail', module_code=module['module_code']))

@app.route('/generate', methods=['POST'])
def generate_markdown():
    """生成Markdown文件并返回下载（单个文件或压缩包）"""
    import subprocess
    import sys
    
    script_path = os.path.join(os.path.dirname(__file__), 'generate_md.py')
    script_dir = os.path.dirname(__file__)
    output_dir = os.path.dirname(script_dir)  # 项目根目录
    
    try:
        # 生成markdown文件
        print(f"\n开始生成markdown文件...")
        print(f"脚本路径: {script_path}")
        print(f"工作目录: {script_dir}")
        print(f"输出目录: {output_dir}")
        
        # 设置环境变量，强制使用UTF-8编码（Windows上避免GBK编码问题）
        env = os.environ.copy()
        env['PYTHONIOENCODING'] = 'utf-8'
        
        result = subprocess.run(
            [sys.executable, script_path],
            capture_output=True,
            text=True,
            encoding='utf-8',
            errors='replace',  # 遇到编码错误时替换而不是抛出异常
            cwd=script_dir,
            env=env
        )
        
        print(f"生成脚本返回码: {result.returncode}")
        if result.stdout:
            print(f"生成脚本输出:\n{result.stdout}")
        if result.stderr:
            print(f"生成脚本错误:\n{result.stderr}")
        
        # 检查是否是编码错误（Windows上常见问题）
        # 如果stderr中包含编码相关错误，说明只是打印问题，文件可能已经生成
        is_encoding_error = False
        if result.stderr:
            stderr_lower = result.stderr.lower()
            stderr_text = result.stderr
            # 检查各种编码错误的特征
            encoding_error_keywords = [
                'unicodeencodeerror',
                'codec can\'t encode',
                'gbk',
                'illegal multibyte sequence',
                '\\u2713',  # ✓ 字符（转义形式）
                '\\u2705',  # ✅ 字符（转义形式）
                '\u2713',   # ✓ 字符（已解码）
                '\u2705'    # ✅ 字符（已解码）
            ]
            is_encoding_error = any(keyword in stderr_lower or keyword in stderr_text 
                                   for keyword in encoding_error_keywords)
            
            # 调试输出
            if is_encoding_error:
                print(f"检测到编码错误，stderr包含: {stderr_text[:100]}")
        
        # 如果返回码非0，检查是否是编码错误
        if result.returncode != 0:
            if is_encoding_error:
                # 编码错误不影响文件生成，继续执行
                print("=" * 60)
                print("警告: 生成脚本遇到编码错误（Windows控制台编码问题）")
                print("这是正常的，文件应该已经成功生成，继续查找文件...")
                print(f"错误信息: {result.stderr[:200]}...")  # 只打印前200字符
                print("=" * 60)
            else:
                # 非编码错误，返回错误
                error_msg = f'生成markdown文件失败:\n{result.stderr}\n\n输出:\n{result.stdout}'
                return jsonify({'success': False, 'message': error_msg})
        elif is_encoding_error:
            # 即使返回码是0，如果有编码错误提示，也记录一下
            print("提示: 生成过程中遇到编码警告，但文件已成功生成")
        
        # 查找所有生成的markdown文件
        md_files = []
        # 查找主报告文件
        main_report = os.path.join(output_dir, '00-main-report.md')
        if os.path.exists(main_report):
            md_files.append(os.path.abspath(main_report))
        
        # 从数据库读取所有模块的file_path，然后查找对应的文件
        # 这样更可靠，不依赖glob模式匹配
        conn = get_db_connection()
        try:
            modules = conn.execute("SELECT file_path FROM modules").fetchall()
            print(f"数据库中有 {len(modules)} 个模块")
            for module in modules:
                file_path = module['file_path']
                # file_path 可能是相对路径（如 desktop/01-module.md），使用正斜杠
                # 需要转换为系统路径
                if os.path.isabs(file_path):
                    full_path = file_path
                else:
                    # 将正斜杠路径转换为系统路径
                    normalized_path = file_path.replace('/', os.sep)
                    full_path = os.path.join(output_dir, normalized_path)
                
                # 标准化路径（处理Windows路径分隔符问题）
                full_path = os.path.normpath(os.path.abspath(full_path))
                
                if os.path.exists(full_path) and os.path.isfile(full_path):
                    md_files.append(full_path)
                    print(f"  [OK] 找到: {file_path} -> {full_path}")
                else:
                    print(f"  [X] 未找到: {file_path} -> {full_path}")
        finally:
            conn.close()
        
        # 也尝试用glob查找，作为备用方案（防止数据库中的路径不准确）
        print(f"\n使用glob查找备用方案:")
        for folder in ['desktop', 'mobile', 'common']:
            folder_path = os.path.join(output_dir, folder)
            print(f"  检查目录: {folder_path} (存在: {os.path.exists(folder_path)})")
            if os.path.exists(folder_path) and os.path.isdir(folder_path):
                # 使用递归glob模式查找所有md文件
                pattern = os.path.join(folder_path, '**', '*.md')
                found_files = glob.glob(pattern, recursive=True)
                print(f"    递归模式找到 {len(found_files)} 个文件")
                for f in found_files:
                    abs_path = os.path.abspath(f)
                    if abs_path not in md_files:
                        md_files.append(abs_path)
                        print(f"      + 添加: {abs_path}")
                # 也查找直接在该目录下的文件
                pattern_direct = os.path.join(folder_path, '*.md')
                found_files_direct = glob.glob(pattern_direct)
                print(f"    直接模式找到 {len(found_files_direct)} 个文件")
                for f in found_files_direct:
                    abs_path = os.path.abspath(f)
                    if abs_path not in md_files:
                        md_files.append(abs_path)
                        print(f"      + 添加: {abs_path}")
            else:
                print(f"    目录不存在或不是目录")
        
        # 移除重复并排序
        md_files = sorted(list(set(md_files)))
        
        # 调试信息：打印到控制台和返回给前端
        debug_info = []
        debug_info.append(f"输出目录: {output_dir}")
        debug_info.append(f"找到 {len(md_files)} 个markdown文件:")
        for f in md_files:
            debug_info.append(f"  - {f}")
        
        # 打印调试信息到控制台
        print("\n".join(debug_info))
        
        if not md_files:
            error_msg = '未找到生成的markdown文件\n' + '\n'.join(debug_info)
            return jsonify({'success': False, 'message': error_msg})
        
        # 如果只有一个文件，直接返回该文件
        if len(md_files) == 1:
            print(f"只找到1个文件，直接返回: {md_files[0]}")
            return send_file(
                md_files[0],
                as_attachment=True,
                download_name='工作量估算报告.md',
                mimetype='text/markdown'
            )
        
        # 如果有多个文件，打包成zip
        print(f"\n准备打包 {len(md_files)} 个文件到zip")
        zip_buffer = BytesIO()
        with zipfile.ZipFile(zip_buffer, 'w', zipfile.ZIP_DEFLATED) as zip_file:
            for md_file in md_files:
                # 计算相对路径，保持目录结构
                rel_path = os.path.relpath(md_file, output_dir)
                # 确保使用正斜杠作为zip内的路径分隔符（跨平台兼容）
                rel_path = rel_path.replace('\\', '/')
                zip_file.write(md_file, rel_path)
                print(f"  添加到zip: {rel_path}")
        
        zip_buffer.seek(0)
        print(f"zip文件大小: {len(zip_buffer.getvalue())} 字节")
        
        return send_file(
            zip_buffer,
            as_attachment=True,
            download_name='工作量估算报告.zip',
            mimetype='application/zip'
        )
        
    except Exception as e:
        return jsonify({'success': False, 'message': str(e)})

@app.route('/workload')
def workload_display():
    """工作量展示视图 - 支持Markdown预览"""
    try:
        conn = get_db_connection()
        current_system_id = get_current_system_id()
        
        # 获取当前系统信息
        current_system = conn.execute("SELECT * FROM systems WHERE id = ?", (current_system_id,)).fetchone()
        
        # 获取所有分类及其模块（按当前系统过滤）
        categories = conn.execute("""
            SELECT c.*, 
                   COUNT(m.id) as module_count,
                   COALESCE(SUM(m.expected), 0) as total_expected
            FROM module_categories c
            LEFT JOIN modules m ON c.id = m.category_id AND m.system_id = ?
            WHERE c.system_id = ?
            GROUP BY c.id
            ORDER BY c.sort_order
        """, (current_system_id, current_system_id)).fetchall()
        
        # 获取所有模块及其子功能（按当前系统过滤）
        all_modules = conn.execute("""
            SELECT m.*, c.name as category_name, c.code as category_code
            FROM modules m
            LEFT JOIN module_categories c ON m.category_id = c.id
            WHERE m.system_id = ?
            ORDER BY c.sort_order, m.sort_order
        """, (current_system_id,)).fetchall()
        
        modules_data = []
        for module in all_modules:
            # 获取子功能
            sub_functions = conn.execute("""
                SELECT * FROM sub_functions
                WHERE module_id = ? AND system_id = ?
                ORDER BY sort_order
            """, (module['id'], current_system_id)).fetchall()
            
            modules_data.append({
                'module': module,
                'sub_functions': sub_functions
            })
        
        # 生成Markdown内容
        markdown_content = generate_workload_markdown(categories, modules_data, current_system)
        
        # 获取统计数据（按当前系统过滤）
        total_modules_result = conn.execute("SELECT COUNT(*) FROM modules WHERE system_id = ?", (current_system_id,)).fetchone()
        total_subfunctions_result = conn.execute("SELECT COUNT(*) FROM sub_functions WHERE system_id = ?", (current_system_id,)).fetchone()
        total_expected_result = conn.execute("SELECT COALESCE(SUM(expected), 0) FROM modules WHERE system_id = ?", (current_system_id,)).fetchone()
        
        stats = {
            'total_modules': total_modules_result[0] if total_modules_result else 0,
            'total_subfunctions': total_subfunctions_result[0] if total_subfunctions_result else 0,
            'total_expected': round(format_number(total_expected_result[0] if total_expected_result else 0), 2),
            'by_category': []
        }
        
        for cat in categories:
            stats['by_category'].append({
                'name': safe_get(cat, 'name', '未分类'),
                'count': safe_get(cat, 'module_count', 0) or 0,
                'total': round(format_number(safe_get(cat, 'total_expected')), 2)
            })
        
        conn.close()
        
        return render_template('workload_display.html', 
                             markdown_content=markdown_content,
                             stats=stats,
                             categories=categories,
                             modules_data=modules_data,
                             current_system=current_system)
    except FileNotFoundError as e:
        flash(str(e), 'error')
        return render_template('workload_display.html', 
                             markdown_content='',
                             stats={'total_modules': 0, 'total_subfunctions': 0, 'total_expected': 0, 'by_category': []},
                             categories=[],
                             modules_data=[])
    except Exception as e:
        flash(f'加载数据时出错: {str(e)}', 'error')
        return render_template('workload_display.html', 
                             markdown_content='',
                             stats={'total_modules': 0, 'total_subfunctions': 0, 'total_expected': 0, 'by_category': []},
                             categories=[],
                             modules_data=[])

@app.route('/workload/export/word')
def workload_export_word():
    """导出工作量Word文档"""
    try:
        if not DOCX_AVAILABLE:
            flash('python-docx库未安装，无法生成Word文档。请运行: pip install python-docx', 'error')
            return redirect(url_for('workload_display'))
        
        conn = get_db_connection()
        current_system_id = get_current_system_id()
        
        # 获取当前系统信息
        current_system = conn.execute("SELECT * FROM systems WHERE id = ?", (current_system_id,)).fetchone()
        
        # 获取所有分类及其模块（按当前系统过滤）
        categories = conn.execute("""
            SELECT c.*, 
                   COUNT(m.id) as module_count,
                   COALESCE(SUM(m.expected), 0) as total_expected
            FROM module_categories c
            LEFT JOIN modules m ON c.id = m.category_id AND m.system_id = ?
            WHERE c.system_id = ?
            GROUP BY c.id
            ORDER BY c.sort_order
        """, (current_system_id, current_system_id)).fetchall()
        
        # 获取所有模块及其子功能（按当前系统过滤）
        all_modules = conn.execute("""
            SELECT m.*, c.name as category_name, c.code as category_code
            FROM modules m
            LEFT JOIN module_categories c ON m.category_id = c.id
            WHERE m.system_id = ?
            ORDER BY c.sort_order, m.sort_order
        """, (current_system_id,)).fetchall()
        
        modules_data = []
        for module in all_modules:
            # 获取子功能
            sub_functions = conn.execute("""
                SELECT * FROM sub_functions
                WHERE module_id = ? AND system_id = ?
                ORDER BY sort_order
            """, (module['id'], current_system_id)).fetchall()
            
            modules_data.append({
                'module': module,
                'sub_functions': sub_functions
            })
        
        # 生成Word文档
        doc = generate_workload_word(categories, modules_data, current_system)
        
        # 保存到内存
        from io import BytesIO
        buffer = BytesIO()
        doc.save(buffer)
        buffer.seek(0)
        
        # 生成文件名
        system_name = safe_get(current_system, 'system_name', '默认系统') if current_system else '默认系统'
        filename = f'{system_name}_工作量估算报告_{datetime.now().strftime("%Y%m%d_%H%M%S")}.docx'
        
        conn.close()
        
        return send_file(
            buffer,
            mimetype='application/vnd.openxmlformats-officedocument.wordprocessingml.document',
            as_attachment=True,
            download_name=filename
        )
    except ImportError as e:
        flash(str(e), 'error')
        return redirect(url_for('workload_display'))
    except Exception as e:
        flash(f'导出Word文档时出错: {str(e)}', 'error')
        return redirect(url_for('workload_display'))

@app.route('/workload/summary')
def workload_summary():
    """系统级模块工作量评估表格一览"""
    try:
        conn = get_db_connection()
        current_system_id = get_current_system_id()
        
        # 获取当前系统信息
        current_system = conn.execute("SELECT * FROM systems WHERE id = ?", (current_system_id,)).fetchone()
        
        # 获取所有模块及其详细信息（按当前系统过滤）
        modules = conn.execute("""
            SELECT 
                m.id,
                m.module_code,
                m.module_name,
                m.description,
                m.optimistic,
                m.most_likely,
                m.pessimistic,
                m.expected,
                m.priority,
                m.sort_order,
                c.name as category_name,
                c.code as category_code,
                (SELECT COUNT(*) FROM sub_functions sf WHERE sf.module_id = m.id AND sf.system_id = ?) as subfunction_count,
                (SELECT COALESCE(SUM(expected), 0) FROM sub_functions sf WHERE sf.module_id = m.id AND sf.system_id = ?) as subfunction_total
            FROM modules m
            LEFT JOIN module_categories c ON m.category_id = c.id
            WHERE m.system_id = ?
            ORDER BY c.sort_order, m.sort_order, m.id
        """, (current_system_id, current_system_id, current_system_id)).fetchall()
        
        # 获取每个模块的子功能数据
        modules_with_subfunctions = []
        for module in modules:
            sub_functions = conn.execute("""
                SELECT 
                    id,
                    function_name,
                    function_code,
                    optimistic,
                    most_likely,
                    pessimistic,
                    expected,
                    sort_order
                FROM sub_functions
                WHERE module_id = ? AND system_id = ?
                ORDER BY sort_order
            """, (module['id'], current_system_id)).fetchall()
            
            modules_with_subfunctions.append({
                'module': module,
                'sub_functions': sub_functions
            })
        
        # 计算汇总统计
        total_modules = len(modules)
        total_expected = sum(format_number(m['expected']) for m in modules)
        total_subfunctions = sum(m['subfunction_count'] or 0 for m in modules)
        total_subfunction_expected = sum(format_number(m['subfunction_total']) for m in modules)
        
        # 按分类统计
        category_stats = {}
        for module in modules:
            cat_name = module['category_name'] or '未分类'
            if cat_name not in category_stats:
                category_stats[cat_name] = {
                    'count': 0,
                    'expected': 0,
                    'subfunction_count': 0,
                    'subfunction_expected': 0
                }
            category_stats[cat_name]['count'] += 1
            category_stats[cat_name]['expected'] += format_number(module['expected'])
            category_stats[cat_name]['subfunction_count'] += module['subfunction_count'] or 0
            category_stats[cat_name]['subfunction_expected'] += format_number(module['subfunction_total'])
        
        conn.close()
        
        return render_template('workload_summary.html',
                             modules_with_subfunctions=modules_with_subfunctions,
                             current_system=current_system,
                             total_modules=total_modules,
                             total_expected=total_expected,
                             total_subfunctions=total_subfunctions,
                             total_subfunction_expected=total_subfunction_expected,
                             category_stats=category_stats,
                             openpyxl_available=OPENPYXL_AVAILABLE)
    except Exception as e:
        flash(f'加载数据失败: {str(e)}', 'error')
        return render_template('workload_summary.html',
                             modules=[],
                             current_system=None,
                             total_modules=0,
                             total_expected=0,
                             total_subfunctions=0,
                             total_subfunction_expected=0,
                             category_stats={},
                             openpyxl_available=OPENPYXL_AVAILABLE)

@app.route('/workload/summary/export')
def workload_summary_export():
    """导出系统级模块工作量评估表格为Excel"""
    if not OPENPYXL_AVAILABLE:
        flash('Excel导出功能需要安装openpyxl库，请运行: pip install openpyxl', 'error')
        return redirect(url_for('workload_summary'))
    
    try:
        conn = get_db_connection()
        current_system_id = get_current_system_id()
        
        # 获取当前系统信息
        current_system = conn.execute("SELECT * FROM systems WHERE id = ?", (current_system_id,)).fetchone()
        system_name = current_system['system_name'] if current_system else '未命名系统'
        
        # 获取所有模块及其详细信息
        modules = conn.execute("""
            SELECT 
                m.id,
                m.module_code,
                m.module_name,
                m.description,
                m.optimistic,
                m.most_likely,
                m.pessimistic,
                m.expected,
                m.priority,
                m.sort_order,
                c.name as category_name,
                c.code as category_code,
                (SELECT COUNT(*) FROM sub_functions sf WHERE sf.module_id = m.id AND sf.system_id = ?) as subfunction_count,
                (SELECT COALESCE(SUM(expected), 0) FROM sub_functions sf WHERE sf.module_id = m.id AND sf.system_id = ?) as subfunction_total
            FROM modules m
            LEFT JOIN module_categories c ON m.category_id = c.id
            WHERE m.system_id = ?
            ORDER BY c.sort_order, m.sort_order, m.id
        """, (current_system_id, current_system_id, current_system_id)).fetchall()
        
        # 获取每个模块的子功能数据（用于增强版sheet）
        modules_with_subfunctions = []
        for module in modules:
            sub_functions = conn.execute("""
                SELECT 
                    id,
                    function_name,
                    function_code,
                    optimistic,
                    most_likely,
                    pessimistic,
                    expected,
                    sort_order
                FROM sub_functions
                WHERE module_id = ? AND system_id = ?
                ORDER BY sort_order
            """, (module['id'], current_system_id)).fetchall()
            
            modules_with_subfunctions.append({
                'module': module,
                'sub_functions': sub_functions
            })
        
        conn.close()
        
        # 创建Excel工作簿
        wb = Workbook()
        ws = wb.active
        ws.title = "模块工作量评估"
        
        # 定义样式
        header_fill = PatternFill(start_color="366092", end_color="366092", fill_type="solid")
        header_font = Font(bold=True, color="FFFFFF", size=11)
        title_font = Font(bold=True, size=14)
        border = Border(
            left=Side(style='thin'),
            right=Side(style='thin'),
            top=Side(style='thin'),
            bottom=Side(style='thin')
        )
        center_alignment = Alignment(horizontal='center', vertical='center')
        left_alignment = Alignment(horizontal='left', vertical='center', wrap_text=True)
        
        # 标题行
        row = 1
        ws.merge_cells(f'A{row}:L{row}')
        title_cell = ws[f'A{row}']
        title_cell.value = f'{system_name} - 模块工作量评估表'
        title_cell.font = title_font
        title_cell.alignment = center_alignment
        
        # 生成日期
        row += 1
        ws.merge_cells(f'A{row}:L{row}')
        date_cell = ws[f'A{row}']
        date_cell.value = f'生成日期: {datetime.now().strftime("%Y年%m月%d日 %H:%M:%S")}'
        date_cell.alignment = center_alignment
        
        # 表头
        row += 2
        headers = ['序号', '模块代码', '模块名称', '分类', '优先级', '乐观值(O)', '最可能值(M)', '悲观值(P)', '期望值(E)', '子功能数', '子功能工作量', '模块描述']
        for col_idx, header in enumerate(headers, start=1):
            cell = ws.cell(row=row, column=col_idx)
            cell.value = header
            cell.fill = header_fill
            cell.font = header_font
            cell.alignment = center_alignment
            cell.border = border
        
        # 数据行
        for idx, module in enumerate(modules, start=1):
            row += 1
            ws.cell(row=row, column=1, value=idx).alignment = center_alignment
            ws.cell(row=row, column=2, value=module['module_code'] or '').alignment = left_alignment
            ws.cell(row=row, column=3, value=module['module_name'] or '').alignment = left_alignment
            ws.cell(row=row, column=4, value=module['category_name'] or '未分类').alignment = center_alignment
            ws.cell(row=row, column=5, value=module['priority'] or 'P1').alignment = center_alignment
            ws.cell(row=row, column=6, value=format_number(module['optimistic'])).alignment = center_alignment
            ws.cell(row=row, column=7, value=format_number(module['most_likely'])).alignment = center_alignment
            ws.cell(row=row, column=8, value=format_number(module['pessimistic'])).alignment = center_alignment
            ws.cell(row=row, column=9, value=format_number(module['expected'])).alignment = center_alignment
            ws.cell(row=row, column=10, value=module['subfunction_count'] or 0).alignment = center_alignment
            ws.cell(row=row, column=11, value=format_number(module['subfunction_total'])).alignment = center_alignment
            ws.cell(row=row, column=12, value=module['description'] or '').alignment = left_alignment
            
            # 添加边框
            for col in range(1, 13):
                ws.cell(row=row, column=col).border = border
        
        # 汇总行
        row += 1
        ws.merge_cells(f'A{row}:E{row}')
        summary_cell = ws[f'A{row}']
        summary_cell.value = '合计'
        summary_cell.font = Font(bold=True)
        summary_cell.alignment = center_alignment
        summary_cell.fill = PatternFill(start_color="D9E1F2", end_color="D9E1F2", fill_type="solid")
        
        total_expected = sum(format_number(m['expected']) for m in modules)
        total_subfunctions = sum(m['subfunction_count'] or 0 for m in modules)
        total_subfunction_expected = sum(format_number(m['subfunction_total']) for m in modules)
        
        ws.cell(row=row, column=6, value='').fill = PatternFill(start_color="D9E1F2", end_color="D9E1F2", fill_type="solid")
        ws.cell(row=row, column=7, value='').fill = PatternFill(start_color="D9E1F2", end_color="D9E1F2", fill_type="solid")
        ws.cell(row=row, column=8, value='').fill = PatternFill(start_color="D9E1F2", end_color="D9E1F2", fill_type="solid")
        ws.cell(row=row, column=9, value=total_expected).font = Font(bold=True)
        ws.cell(row=row, column=9).alignment = center_alignment
        ws.cell(row=row, column=9).fill = PatternFill(start_color="D9E1F2", end_color="D9E1F2", fill_type="solid")
        ws.cell(row=row, column=10, value=total_subfunctions).font = Font(bold=True)
        ws.cell(row=row, column=10).alignment = center_alignment
        ws.cell(row=row, column=10).fill = PatternFill(start_color="D9E1F2", end_color="D9E1F2", fill_type="solid")
        ws.cell(row=row, column=11, value=total_subfunction_expected).font = Font(bold=True)
        ws.cell(row=row, column=11).alignment = center_alignment
        ws.cell(row=row, column=11).fill = PatternFill(start_color="D9E1F2", end_color="D9E1F2", fill_type="solid")
        ws.cell(row=row, column=12, value='').fill = PatternFill(start_color="D9E1F2", end_color="D9E1F2", fill_type="solid")
        
        for col in range(1, 13):
            ws.cell(row=row, column=col).border = border
        
        # 设置列宽
        column_widths = [8, 20, 30, 15, 10, 12, 12, 12, 12, 12, 15, 50]
        for col_idx, width in enumerate(column_widths, start=1):
            ws.column_dimensions[get_column_letter(col_idx)].width = width
        
        # 设置行高
        ws.row_dimensions[1].height = 25
        ws.row_dimensions[3].height = 20
        for r in range(4, row + 1):
            ws.row_dimensions[r].height = 18
        
        # ========== 创建增强版Sheet（带子功能详情） ==========
        ws2 = wb.create_sheet("模块与子功能详情")
        
        # 定义子功能行的样式
        subfunction_fill = PatternFill(start_color="F2F2F2", end_color="F2F2F2", fill_type="solid")
        subfunction_font = Font(size=10, color="666666")
        module_fill = PatternFill(start_color="E7F3FF", end_color="E7F3FF", fill_type="solid")
        
        # 标题行
        row2 = 1
        ws2.merge_cells(f'A{row2}:M{row2}')
        title_cell2 = ws2[f'A{row2}']
        title_cell2.value = f'{system_name} - 模块与子功能工作量评估表（增强版）'
        title_cell2.font = title_font
        title_cell2.alignment = center_alignment
        
        # 生成日期
        row2 += 1
        ws2.merge_cells(f'A{row2}:M{row2}')
        date_cell2 = ws2[f'A{row2}']
        date_cell2.value = f'生成日期: {datetime.now().strftime("%Y年%m月%d日 %H:%M:%S")}'
        date_cell2.alignment = center_alignment
        
        # 表头
        row2 += 2
        headers2 = ['序号', '模块代码', '模块名称', '分类', '优先级', '乐观值(O)', '最可能值(M)', '悲观值(P)', '期望值(E)', '子功能代码', '子功能名称', '子功能期望值', '模块描述']
        for col_idx, header in enumerate(headers2, start=1):
            cell = ws2.cell(row=row2, column=col_idx)
            cell.value = header
            cell.fill = header_fill
            cell.font = header_font
            cell.alignment = center_alignment
            cell.border = border
        
        # 数据行（带子功能）
        module_index = 0
        for item in modules_with_subfunctions:
            module = item['module']
            sub_functions = item['sub_functions']
            module_index += 1
            
            # 计算模块需要占用的行数
            subfunction_count = len(sub_functions) if sub_functions else 0
            module_rows = max(1, subfunction_count)  # 至少1行
            
            # 模块行（第一行）
            row2 += 1
            start_row = row2
            
            # 填充模块信息
            ws2.cell(row=row2, column=1, value=module_index).alignment = center_alignment
            ws2.cell(row=row2, column=2, value=module['module_code'] or '').alignment = left_alignment
            ws2.cell(row=row2, column=3, value=module['module_name'] or '').alignment = left_alignment
            ws2.cell(row=row2, column=4, value=module['category_name'] or '未分类').alignment = center_alignment
            ws2.cell(row=row2, column=5, value=module['priority'] or 'P1').alignment = center_alignment
            ws2.cell(row=row2, column=6, value=format_number(module['optimistic'])).alignment = center_alignment
            ws2.cell(row=row2, column=7, value=format_number(module['most_likely'])).alignment = center_alignment
            ws2.cell(row=row2, column=8, value=format_number(module['pessimistic'])).alignment = center_alignment
            ws2.cell(row=row2, column=9, value=format_number(module['expected'])).alignment = center_alignment
            ws2.cell(row=row2, column=10, value='').alignment = left_alignment  # 子功能代码列
            ws2.cell(row=row2, column=11, value='').alignment = left_alignment  # 子功能名称列
            ws2.cell(row=row2, column=12, value='').alignment = center_alignment  # 子功能期望值列
            ws2.cell(row=row2, column=13, value=module['description'] or '').alignment = left_alignment
            
            # 模块行背景色
            for col in range(1, 14):
                cell = ws2.cell(row=row2, column=col)
                cell.fill = module_fill
                cell.border = border
                if col in [1, 4, 5, 6, 7, 8, 9]:
                    cell.alignment = center_alignment
                else:
                    cell.alignment = left_alignment
            
            # 如果有子功能，添加子功能行并合并模块信息单元格
            if sub_functions:
                for sf_idx, sub_func in enumerate(sub_functions):
                    if sf_idx > 0:  # 第一个子功能已经在模块行，从第二个开始新行
                        row2 += 1
                    
                    # 子功能信息（覆盖模块行的子功能列）
                    ws2.cell(row=row2, column=10, value=sub_func['function_code'] or '').alignment = left_alignment
                    ws2.cell(row=row2, column=11, value=sub_func['function_name'] or '').alignment = left_alignment
                    ws2.cell(row=row2, column=12, value=format_number(sub_func['expected'])).alignment = center_alignment
                    
                    # 子功能行样式
                    for col in range(1, 14):
                        cell = ws2.cell(row=row2, column=col)
                        if col not in [10, 11, 12]:  # 子功能列保持模块信息
                            cell.fill = module_fill
                        else:
                            cell.fill = subfunction_fill
                        cell.font = subfunction_font if col in [10, 11, 12] else Font()
                        cell.border = border
                        if col in [1, 4, 5, 6, 7, 8, 9, 12]:
                            cell.alignment = center_alignment
                        else:
                            cell.alignment = left_alignment
                
                # 合并模块信息的单元格（如果有多个子功能）
                if len(sub_functions) > 1:
                    end_row = row2
                    # 合并序号列
                    ws2.merge_cells(f'A{start_row}:A{end_row}')
                    ws2.cell(row=start_row, column=1).alignment = center_alignment
                    # 合并模块代码列
                    ws2.merge_cells(f'B{start_row}:B{end_row}')
                    # 合并模块名称列
                    ws2.merge_cells(f'C{start_row}:C{end_row}')
                    # 合并分类列
                    ws2.merge_cells(f'D{start_row}:D{end_row}')
                    ws2.cell(row=start_row, column=4).alignment = center_alignment
                    # 合并优先级列
                    ws2.merge_cells(f'E{start_row}:E{end_row}')
                    ws2.cell(row=start_row, column=5).alignment = center_alignment
                    # 合并乐观值列
                    ws2.merge_cells(f'F{start_row}:F{end_row}')
                    ws2.cell(row=start_row, column=6).alignment = center_alignment
                    # 合并最可能值列
                    ws2.merge_cells(f'G{start_row}:G{end_row}')
                    ws2.cell(row=start_row, column=7).alignment = center_alignment
                    # 合并悲观值列
                    ws2.merge_cells(f'H{start_row}:H{end_row}')
                    ws2.cell(row=start_row, column=8).alignment = center_alignment
                    # 合并期望值列
                    ws2.merge_cells(f'I{start_row}:I{end_row}')
                    ws2.cell(row=start_row, column=9).alignment = center_alignment
                    # 合并模块描述列
                    ws2.merge_cells(f'M{start_row}:M{end_row}')
            else:
                # 没有子功能，子功能列留空
                pass
        
        # 汇总行
        row2 += 1
        ws2.merge_cells(f'A{row2}:E{row2}')
        summary_cell2 = ws2[f'A{row2}']
        summary_cell2.value = '合计'
        summary_cell2.font = Font(bold=True)
        summary_cell2.alignment = center_alignment
        summary_cell2.fill = PatternFill(start_color="D9E1F2", end_color="D9E1F2", fill_type="solid")
        
        total_expected2 = sum(format_number(m['expected']) for m in modules)
        total_subfunctions2 = sum(len(item['sub_functions']) for item in modules_with_subfunctions)
        total_subfunction_expected2 = sum(format_number(m['subfunction_total']) for m in modules)
        
        ws2.cell(row=row2, column=6, value='').fill = PatternFill(start_color="D9E1F2", end_color="D9E1F2", fill_type="solid")
        ws2.cell(row=row2, column=7, value='').fill = PatternFill(start_color="D9E1F2", end_color="D9E1F2", fill_type="solid")
        ws2.cell(row=row2, column=8, value='').fill = PatternFill(start_color="D9E1F2", end_color="D9E1F2", fill_type="solid")
        ws2.cell(row=row2, column=9, value=total_expected2).font = Font(bold=True)
        ws2.cell(row=row2, column=9).alignment = center_alignment
        ws2.cell(row=row2, column=9).fill = PatternFill(start_color="D9E1F2", end_color="D9E1F2", fill_type="solid")
        ws2.cell(row=row2, column=10, value='').fill = PatternFill(start_color="D9E1F2", end_color="D9E1F2", fill_type="solid")
        ws2.cell(row=row2, column=11, value='').fill = PatternFill(start_color="D9E1F2", end_color="D9E1F2", fill_type="solid")
        ws2.cell(row=row2, column=12, value=total_subfunction_expected2).font = Font(bold=True)
        ws2.cell(row=row2, column=12).alignment = center_alignment
        ws2.cell(row=row2, column=12).fill = PatternFill(start_color="D9E1F2", end_color="D9E1F2", fill_type="solid")
        ws2.cell(row=row2, column=13, value='').fill = PatternFill(start_color="D9E1F2", end_color="D9E1F2", fill_type="solid")
        
        for col in range(1, 14):
            ws2.cell(row=row2, column=col).border = border
        
        # 设置列宽
        column_widths2 = [8, 20, 30, 15, 10, 12, 12, 12, 12, 20, 30, 12, 50]
        for col_idx, width in enumerate(column_widths2, start=1):
            ws2.column_dimensions[get_column_letter(col_idx)].width = width
        
        # 设置行高
        ws2.row_dimensions[1].height = 25
        ws2.row_dimensions[3].height = 20
        for r in range(4, row2 + 1):
            ws2.row_dimensions[r].height = 18
        
        # 保存到内存
        output = BytesIO()
        wb.save(output)
        output.seek(0)
        
        # 生成文件名
        filename = f'{system_name}_模块工作量评估_{datetime.now().strftime("%Y%m%d_%H%M%S")}.xlsx'
        
        return send_file(
            output,
            mimetype='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
            as_attachment=True,
            download_name=filename
        )
        
    except Exception as e:
        flash(f'导出Excel失败: {str(e)}', 'error')
        return redirect(url_for('workload_summary'))

def generate_workload_markdown(categories, modules_data, system=None):
    """生成工作量Markdown内容"""
    from datetime import datetime
    
    md_lines = []
    system_name = safe_get(system, 'system_name', '默认系统') if system else '默认系统'
    md_lines.append(f"# {system_name} - 工作量估算报告\n")
    md_lines.append(f"**生成时间**: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n")
    md_lines.append("\n---\n")
    
    # 估算方法说明
    md_lines.append("## 估算方法说明\n")
    md_lines.append("采用**三点估计法（Three-Point Estimation）**进行工作量估算：\n")
    md_lines.append("- **O (Optimistic)**: 乐观估计 - 最理想情况下的人天数\n")
    md_lines.append("- **M (Most Likely)**: 最可能估计 - 最可能的人天数\n")
    md_lines.append("- **P (Pessimistic)**: 悲观估计 - 最坏情况下的人天数\n")
    md_lines.append("- **E (Expected)**: 期望值 = (O + 4M + P) / 6\n")
    md_lines.append("\n**单位**: 人天（1人天 = 8小时）\n")
    md_lines.append("\n---\n")
    
    # 统计汇总 - 使用表格（参考00-main-report.md样式）
    total_modules = sum(safe_get(cat, 'module_count', 0) or 0 for cat in categories)
    total_expected = sum(format_number(safe_get(cat, 'total_expected')) for cat in categories)
    total_subfunctions = sum(len(md['sub_functions']) for md in modules_data)
    
    md_lines.append("## 📊 统计汇总\n")
    md_lines.append("\n")
    md_lines.append("| 指标 | 数值 |\n")
    md_lines.append("|:---|:---:|\n")
    md_lines.append(f"| 总模块数 | {total_modules} |\n")
    md_lines.append(f"| 总子功能数 | {total_subfunctions} |\n")
    md_lines.append(f"| 总工作量 | {total_expected:.1f} 人天 |\n")
    md_lines.append("\n---\n")
    
    # 按分类展示
    for cat in categories:
        module_count = safe_get(cat, 'module_count', 0) or 0
        if module_count == 0:
            continue
            
        cat_total = format_number(safe_get(cat, 'total_expected'))
        cat_name = safe_get(cat, 'name', '未分类')
        md_lines.append(f"## {cat_name}\n")
        md_lines.append(f"**模块数量**: {module_count} | **总工作量**: {cat_total:.1f} 人天\n")
        md_lines.append("\n")
        
        # 该分类下的模块 - 使用表格汇总
        cat_modules = []
        for md in modules_data:
            module = md['module']
            cat_id = safe_get(cat, 'id')
            module_category_id = safe_get(module, 'category_id')
            if module_category_id == cat_id:
                cat_modules.append(md)
        
        if cat_modules:
            # 模块汇总表格（参考00-main-report.md样式）
            md_lines.append("### 模块汇总\n")
            md_lines.append("\n")
            md_lines.append("| 序号 | 模块名称 | 模块代码 | O | M | P | E(期望值) | 优先级 | 子功能数 |\n")
            md_lines.append("|:---:|:---|:---|:---:|:---:|:---:|:---:|:---:|:---:|\n")
            
            for idx, md in enumerate(cat_modules, 1):
                module = md['module']
                module_name = safe_get(module, 'module_name', '未知模块')
                module_code = safe_get(module, 'module_code', '')
                optimistic = format_number(safe_get(module, 'optimistic'))
                most_likely = format_number(safe_get(module, 'most_likely'))
                pessimistic = format_number(safe_get(module, 'pessimistic'))
                expected = format_number(safe_get(module, 'expected'))
                priority = safe_get(module, 'priority', '-')
                sub_count = len(md['sub_functions'])
                
                md_lines.append(f"| {idx} | {module_name} | `{module_code}` | {optimistic:.1f} | {most_likely:.1f} | {pessimistic:.1f} | **{expected:.1f}** | {priority} | {sub_count} |\n")
            
            md_lines.append("\n")
            
            # 详细模块信息（带子功能表格）
            for md in cat_modules:
                module = md['module']
                module_name = safe_get(module, 'module_name', '未知模块')
                module_code = safe_get(module, 'module_code', '')
                file_path = safe_get(module, 'file_path', '')
                description = safe_get(module, 'description')
                priority = safe_get(module, 'priority')
                
                md_lines.append(f"### {module_name} ({module_code})\n")
                md_lines.append("\n")
                
                # 模块基本信息表格
                if file_path or description or priority:
                    md_lines.append("| 属性 | 值 |\n")
                    md_lines.append("|:---|:---|\n")
                    if file_path:
                        md_lines.append(f"| 文件路径 | `{file_path}` |\n")
                    if description:
                        md_lines.append(f"| 描述 | {description} |\n")
                    if priority:
                        md_lines.append(f"| 优先级 | {priority} |\n")
                    md_lines.append("\n")
                
                # 工作量估算表格
                optimistic = format_number(safe_get(module, 'optimistic'))
                most_likely = format_number(safe_get(module, 'most_likely'))
                pessimistic = format_number(safe_get(module, 'pessimistic'))
                expected = format_number(safe_get(module, 'expected'))
                
                md_lines.append("**工作量估算**\n")
                md_lines.append("\n")
                md_lines.append("| O(乐观) | M(最可能) | P(悲观) | E(期望值) |\n")
                md_lines.append("|:---:|:---:|:---:|:---:|\n")
                md_lines.append(f"| {optimistic:.1f} | {most_likely:.1f} | {pessimistic:.1f} | **{expected:.1f}** |\n")
                md_lines.append("\n")
                
                # 子功能列表表格
                sub_functions = md['sub_functions']
                if sub_functions:
                    md_lines.append("**子功能列表**\n")
                    md_lines.append("\n")
                    md_lines.append("| 序号 | 功能名称 | 功能代码 | O | M | P | E(期望值) |\n")
                    md_lines.append("|:---:|:---|:---|:---:|:---:|:---:|:---:|\n")
                    
                    for idx, sf in enumerate(sub_functions, 1):
                        function_name = safe_get(sf, 'function_name', '未知功能')
                        function_code = safe_get(sf, 'function_code', '')
                        sf_expected = format_number(safe_get(sf, 'expected'))
                        sf_optimistic = format_number(safe_get(sf, 'optimistic'))
                        sf_most_likely = format_number(safe_get(sf, 'most_likely'))
                        sf_pessimistic = format_number(safe_get(sf, 'pessimistic'))
                        
                        md_lines.append(f"| {idx} | {function_name} | `{function_code}` | {sf_optimistic:.1f} | {sf_most_likely:.1f} | {sf_pessimistic:.1f} | {sf_expected:.1f} |\n")
                    
                    md_lines.append("\n")
            
            md_lines.append("---\n")
    
    # 直接连接，因为每行已经包含了 \n
    return ''.join(md_lines)

def generate_workload_word(categories, modules_data, system=None):
    """生成工作量Word文档"""
    if not DOCX_AVAILABLE:
        raise ImportError("python-docx库未安装，无法生成Word文档。请运行: pip install python-docx")
    
    from datetime import datetime
    
    # 创建文档
    doc = Document()
    
    # 设置中文字体
    def set_chinese_font(run, font_name='微软雅黑'):
        run.font.name = font_name
        run._element.rPr.rFonts.set(qn('w:eastAsia'), font_name)
    
    # 设置标题样式
    def add_heading_with_style(text, level=1):
        heading = doc.add_heading(text, level)
        for run in heading.runs:
            set_chinese_font(run)
            if level == 1:
                run.font.size = Pt(22)
                run.font.bold = True
            elif level == 2:
                run.font.size = Pt(18)
                run.font.bold = True
            elif level == 3:
                run.font.size = Pt(16)
                run.font.bold = True
        return heading
    
    system_name = safe_get(system, 'system_name', '默认系统') if system else '默认系统'
    
    # 标题
    title = doc.add_heading(f'{system_name} - 工作量估算报告', 0)
    for run in title.runs:
        set_chinese_font(run)
        run.font.size = Pt(24)
        run.font.bold = True
    
    # 生成时间
    time_para = doc.add_paragraph()
    time_run = time_para.add_run(f'生成时间: {datetime.now().strftime("%Y-%m-%d %H:%M:%S")}')
    set_chinese_font(time_run)
    time_run.font.size = Pt(12)
    time_para.alignment = WD_ALIGN_PARAGRAPH.LEFT
    
    doc.add_paragraph()  # 空行
    
    # 估算方法说明
    add_heading_with_style('估算方法说明', 2)
    method_para = doc.add_paragraph()
    method_run = method_para.add_run('采用三点估计法（Three-Point Estimation）进行工作量估算：')
    set_chinese_font(method_run)
    method_run.font.size = Pt(12)
    
    method_items = [
        'O (Optimistic): 乐观估计 - 最理想情况下的人天数',
        'M (Most Likely): 最可能估计 - 最可能的人天数',
        'P (Pessimistic): 悲观估计 - 最坏情况下的人天数',
        'E (Expected): 期望值 = (O + 4M + P) / 6'
    ]
    for item in method_items:
        para = doc.add_paragraph(item, style='List Bullet')
        for run in para.runs:
            set_chinese_font(run)
            run.font.size = Pt(12)
    
    unit_para = doc.add_paragraph()
    unit_run = unit_para.add_run('单位: 人天（1人天 = 8小时）')
    set_chinese_font(unit_run)
    unit_run.font.size = Pt(12)
    unit_run.bold = True
    
    doc.add_paragraph()  # 空行
    
    # 统计汇总
    add_heading_with_style('统计汇总', 2)
    total_modules = sum(safe_get(cat, 'module_count', 0) or 0 for cat in categories)
    total_expected = sum(format_number(safe_get(cat, 'total_expected')) for cat in categories)
    total_subfunctions = sum(len(md['sub_functions']) for md in modules_data)
    
    stats_table = doc.add_table(rows=4, cols=2)
    stats_table.style = 'Light Grid Accent 1'
    
    stats_data = [
        ('指标', '数值'),
        ('总模块数', str(total_modules)),
        ('总子功能数', str(total_subfunctions)),
        ('总工作量', f'{total_expected:.1f} 人天')
    ]
    
    for i, (label, value) in enumerate(stats_data):
        row = stats_table.rows[i]
        row.cells[0].text = label
        row.cells[1].text = value
        for cell in row.cells:
            for paragraph in cell.paragraphs:
                for run in paragraph.runs:
                    set_chinese_font(run)
                    run.font.size = Pt(11)
            if i == 0:  # 表头
                for paragraph in cell.paragraphs:
                    for run in paragraph.runs:
                        run.font.bold = True
    
    doc.add_paragraph()  # 空行
    
    # 按分类展示
    for cat in categories:
        module_count = safe_get(cat, 'module_count', 0) or 0
        if module_count == 0:
            continue
        
        cat_total = format_number(safe_get(cat, 'total_expected'))
        cat_name = safe_get(cat, 'name', '未分类')
        
        add_heading_with_style(cat_name, 2)
        
        info_para = doc.add_paragraph()
        info_run = info_para.add_run(f'模块数量: {module_count} | 总工作量: {cat_total:.1f} 人天')
        set_chinese_font(info_run)
        info_run.font.size = Pt(12)
        info_run.bold = True
        
        doc.add_paragraph()  # 空行
        
        # 该分类下的模块
        cat_modules = []
        for md in modules_data:
            module = md['module']
            cat_id = safe_get(cat, 'id')
            module_category_id = safe_get(module, 'category_id')
            if module_category_id == cat_id:
                cat_modules.append(md)
        
        if cat_modules:
            # 模块汇总表格
            add_heading_with_style('模块汇总', 3)
            
            summary_table = doc.add_table(rows=len(cat_modules) + 1, cols=9)
            summary_table.style = 'Light Grid Accent 1'
            
            # 表头
            headers = ['序号', '模块名称', '模块代码', 'O', 'M', 'P', 'E(期望值)', '优先级', '子功能数']
            header_row = summary_table.rows[0]
            for i, header in enumerate(headers):
                cell = header_row.cells[i]
                cell.text = header
                for paragraph in cell.paragraphs:
                    paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
                    for run in paragraph.runs:
                        set_chinese_font(run)
                        run.font.size = Pt(11)
                        run.font.bold = True
            
            # 数据行
            for idx, md in enumerate(cat_modules, 1):
                module = md['module']
                module_name = safe_get(module, 'module_name', '未知模块')
                module_code = safe_get(module, 'module_code', '')
                optimistic = format_number(safe_get(module, 'optimistic'))
                most_likely = format_number(safe_get(module, 'most_likely'))
                pessimistic = format_number(safe_get(module, 'pessimistic'))
                expected = format_number(safe_get(module, 'expected'))
                priority = safe_get(module, 'priority', '-')
                sub_count = len(md['sub_functions'])
                
                row = summary_table.rows[idx]
                row_data = [
                    str(idx), module_name, module_code,
                    f'{optimistic:.1f}', f'{most_likely:.1f}', f'{pessimistic:.1f}',
                    f'{expected:.1f}', priority, str(sub_count)
                ]
                
                for i, data in enumerate(row_data):
                    cell = row.cells[i]
                    cell.text = data
                    for paragraph in cell.paragraphs:
                        if i in [0, 3, 4, 5, 6, 8]:  # 数字列居中
                            paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
                        for run in paragraph.runs:
                            set_chinese_font(run)
                            run.font.size = Pt(10)
                            if i == 6:  # 期望值列加粗
                                run.font.bold = True
            
            doc.add_paragraph()  # 空行
            
            # 详细模块信息
            for md in cat_modules:
                module = md['module']
                module_name = safe_get(module, 'module_name', '未知模块')
                module_code = safe_get(module, 'module_code', '')
                file_path = safe_get(module, 'file_path', '')
                description = safe_get(module, 'description')
                priority = safe_get(module, 'priority')
                
                add_heading_with_style(f'{module_name} ({module_code})', 3)
                
                # 模块基本信息
                if file_path or description or priority:
                    # 计算需要多少行
                    row_count = sum([1 for x in [file_path, description, priority] if x])
                    info_table = doc.add_table(rows=row_count, cols=2)
                    info_table.style = 'Light Grid Accent 1'
                    
                    row_idx = 0
                    if file_path:
                        row = info_table.rows[row_idx]
                        row.cells[0].text = '文件路径'
                        row.cells[1].text = file_path
                        row_idx += 1
                    if description:
                        row = info_table.rows[row_idx]
                        row.cells[0].text = '描述'
                        row.cells[1].text = description
                        row_idx += 1
                    if priority:
                        row = info_table.rows[row_idx]
                        row.cells[0].text = '优先级'
                        row.cells[1].text = priority
                    
                    for row in info_table.rows:
                        for cell in row.cells:
                            for paragraph in cell.paragraphs:
                                for run in paragraph.runs:
                                    set_chinese_font(run)
                                    run.font.size = Pt(10)
                        # 第一列加粗
                        if row.cells[0].paragraphs[0].runs:
                            row.cells[0].paragraphs[0].runs[0].font.bold = True
                    
                    doc.add_paragraph()  # 空行
                
                # 工作量估算表格
                workload_para = doc.add_paragraph()
                workload_run = workload_para.add_run('工作量估算')
                set_chinese_font(workload_run)
                workload_run.font.size = Pt(12)
                workload_run.bold = True
                
                optimistic = format_number(safe_get(module, 'optimistic'))
                most_likely = format_number(safe_get(module, 'most_likely'))
                pessimistic = format_number(safe_get(module, 'pessimistic'))
                expected = format_number(safe_get(module, 'expected'))
                
                workload_table = doc.add_table(rows=2, cols=4)
                workload_table.style = 'Light Grid Accent 1'
                
                workload_headers = ['O(乐观)', 'M(最可能)', 'P(悲观)', 'E(期望值)']
                header_row = workload_table.rows[0]
                for i, header in enumerate(workload_headers):
                    cell = header_row.cells[i]
                    cell.text = header
                    for paragraph in cell.paragraphs:
                        paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
                        for run in paragraph.runs:
                            set_chinese_font(run)
                            run.font.size = Pt(11)
                            run.font.bold = True
                
                data_row = workload_table.rows[1]
                data_values = [f'{optimistic:.1f}', f'{most_likely:.1f}', f'{pessimistic:.1f}', f'{expected:.1f}']
                for i, value in enumerate(data_values):
                    cell = data_row.cells[i]
                    cell.text = value
                    for paragraph in cell.paragraphs:
                        paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
                        for run in paragraph.runs:
                            set_chinese_font(run)
                            run.font.size = Pt(11)
                            if i == 3:  # 期望值加粗
                                run.font.bold = True
                
                doc.add_paragraph()  # 空行
                
                # 子功能列表表格
                sub_functions = md['sub_functions']
                if sub_functions:
                    subfunc_para = doc.add_paragraph()
                    subfunc_run = subfunc_para.add_run('子功能列表')
                    set_chinese_font(subfunc_run)
                    subfunc_run.font.size = Pt(12)
                    subfunc_run.bold = True
                    
                    subfunc_table = doc.add_table(rows=len(sub_functions) + 1, cols=7)
                    subfunc_table.style = 'Light Grid Accent 1'
                    
                    subfunc_headers = ['序号', '功能名称', '功能代码', 'O', 'M', 'P', 'E(期望值)']
                    header_row = subfunc_table.rows[0]
                    for i, header in enumerate(subfunc_headers):
                        cell = header_row.cells[i]
                        cell.text = header
                        for paragraph in cell.paragraphs:
                            paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
                            for run in paragraph.runs:
                                set_chinese_font(run)
                                run.font.size = Pt(11)
                                run.font.bold = True
                    
                    for idx, sf in enumerate(sub_functions, 1):
                        function_name = safe_get(sf, 'function_name', '未知功能')
                        function_code = safe_get(sf, 'function_code', '')
                        sf_expected = format_number(safe_get(sf, 'expected'))
                        sf_optimistic = format_number(safe_get(sf, 'optimistic'))
                        sf_most_likely = format_number(safe_get(sf, 'most_likely'))
                        sf_pessimistic = format_number(safe_get(sf, 'pessimistic'))
                        
                        row = subfunc_table.rows[idx]
                        row_data = [
                            str(idx), function_name, function_code,
                            f'{sf_optimistic:.1f}', f'{sf_most_likely:.1f}', f'{sf_pessimistic:.1f}',
                            f'{sf_expected:.1f}'
                        ]
                        
                        for i, data in enumerate(row_data):
                            cell = row.cells[i]
                            cell.text = data
                            for paragraph in cell.paragraphs:
                                if i in [0, 3, 4, 5, 6]:  # 数字列居中
                                    paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
                                for run in paragraph.runs:
                                    set_chinese_font(run)
                                    run.font.size = Pt(10)
                    
                    doc.add_paragraph()  # 空行
        
        doc.add_paragraph()  # 空行
    
    return doc

def generate_module_workload_markdown(module, sub_functions):
    """生成单个模块的工作量Markdown内容"""
    from datetime import datetime
    
    md_lines = []
    module_name = safe_get(module, 'module_name', '未知模块')
    module_code = safe_get(module, 'module_code', '')
    category_name = safe_get(module, 'category_name', '未分类')
    
    # 参考 desktop/02-asset-management.md 的格式
    md_lines.append(f"# {category_name} - {module_name}工作量估算\n")
    md_lines.append("\n")
    
    # 模块基本信息（可选，如果有描述则显示）
    description = safe_get(module, 'description')
    if description:
        md_lines.append(f"{description}\n")
        md_lines.append("\n")
    
    # 功能模块详细说明（参考 desktop/02-asset-management.md 格式）
    md_lines.append("## 功能模块详细说明\n")
    md_lines.append("\n")
    
    subfunctions_total = 0
    if sub_functions:
        for idx, sf in enumerate(sub_functions, 1):
            function_name = safe_get(sf, 'function_name', '未知功能')
            sf_expected = format_number(safe_get(sf, 'expected'))
            sf_optimistic = format_number(safe_get(sf, 'optimistic'))
            sf_most_likely = format_number(safe_get(sf, 'most_likely'))
            sf_pessimistic = format_number(safe_get(sf, 'pessimistic'))
            
            # 标题格式：### {序号}. {功能名称} (期望值: {期望值}人天)
            md_lines.append(f"### {idx}. {function_name} (期望值: {sf_expected:.1f}人天)\n")
            md_lines.append("\n")
            
            # 功能概述
            overview = safe_get(sf, 'overview')
            if overview:
                md_lines.append("**功能概述**：\n")
                # 将概述按行分割，每行作为列表项
                overview_lines = overview.split('\n')
                for line in overview_lines:
                    line = line.strip()
                    if line:
                        # 如果行以 - 开头，直接使用；否则添加 - 前缀
                        if line.startswith('-'):
                            md_lines.append(f"{line}\n")
                        else:
                            md_lines.append(f"- {line}\n")
                md_lines.append("\n")
            
            # 具体工作内容
            work_content = safe_get(sf, 'work_content')
            if work_content:
                md_lines.append("**具体工作内容**：\n")
                # 将工作内容按行分割，每行作为列表项
                work_lines = work_content.split('\n')
                for line in work_lines:
                    line = line.strip()
                    if line:
                        if line.startswith('-'):
                            md_lines.append(f"{line}\n")
                        else:
                            md_lines.append(f"- {line}\n")
                md_lines.append("\n")
            
            # 技术要点
            technical_points = safe_get(sf, 'technical_points')
            if technical_points:
                md_lines.append("**技术要点**：\n")
                # 将技术要点按行分割，每行作为列表项
                tech_lines = technical_points.split('\n')
                for line in tech_lines:
                    line = line.strip()
                    if line:
                        if line.startswith('-'):
                            md_lines.append(f"{line}\n")
                        else:
                            md_lines.append(f"- {line}\n")
                md_lines.append("\n")
            
            # 风险点
            risk_points = safe_get(sf, 'risk_points')
            if risk_points:
                md_lines.append("**风险点**：\n")
                # 将风险点按行分割，每行作为列表项
                risk_lines = risk_points.split('\n')
                for line in risk_lines:
                    line = line.strip()
                    if line:
                        if line.startswith('-'):
                            md_lines.append(f"{line}\n")
                        else:
                            md_lines.append(f"- {line}\n")
                md_lines.append("\n")
            
            # 工作量估算表格（参考 desktop/02-asset-management.md 格式）
            # 注意：表格行之间不能有空行，表格前后需要空行
            md_lines.append("| 估算 | 人天数 |\n")
            md_lines.append("|------|-------|\n")
            md_lines.append(f"| 乐观(O) | {sf_optimistic:.1f} |\n")
            md_lines.append(f"| 最可能(M) | {sf_most_likely:.1f} |\n")
            md_lines.append(f"| 悲观(P) | {sf_pessimistic:.1f} |\n")
            md_lines.append(f"| 期望值(E) | {sf_expected:.1f} |\n")
            md_lines.append("\n")
            
            subfunctions_total += sf_expected
    else:
        md_lines.append("暂无子功能。\n\n")
    
    # 工作量汇总表格（参考 desktop/02-asset-management.md 格式）
    optimistic = format_number(safe_get(module, 'optimistic'))
    most_likely = format_number(safe_get(module, 'most_likely'))
    pessimistic = format_number(safe_get(module, 'pessimistic'))
    expected = format_number(safe_get(module, 'expected'))
    
    md_lines.append("## 工作量汇总\n")
    md_lines.append("\n")
    md_lines.append("| 功能模块 | 乐观(O) | 最可能(M) | 悲观(P) | 期望值(E) |\n")
    md_lines.append("|---------|---------|----------|---------|----------|\n")
    
    # 添加每个子功能的汇总行（确保表格行之间没有空行）
    if sub_functions:
        for idx, sf in enumerate(sub_functions, 1):
            function_name = safe_get(sf, 'function_name', '未知功能')
            sf_optimistic = format_number(safe_get(sf, 'optimistic'))
            sf_most_likely = format_number(safe_get(sf, 'most_likely'))
            sf_pessimistic = format_number(safe_get(sf, 'pessimistic'))
            sf_expected = format_number(safe_get(sf, 'expected'))
            
            md_lines.append(f"| {function_name} | {sf_optimistic:.1f} | {sf_most_likely:.1f} | {sf_pessimistic:.1f} | {sf_expected:.1f} |\n")
    
    # 添加小计行（确保表格行之间没有空行）
    md_lines.append(f"| **小计** | **{optimistic:.1f}** | **{most_likely:.1f}** | **{pessimistic:.1f}** | **{expected:.1f}** |\n")
    md_lines.append("\n")
    
    # 直接连接，因为每行已经包含了 \n
    return ''.join(md_lines)

@app.route('/topology')
def topology_list():
    """拓扑排序列表页面 - 显示所有模块按拓扑顺序排列"""
    try:
        conn = get_db_connection()
        current_system_id = get_current_system_id()
        
        # 获取所有模块，按拓扑排序（sort_order > 0的模块），如果没有sort_order则按分类和名称排序（按当前系统过滤）
        modules = conn.execute("""
            SELECT m.*, c.name as category_name, c.code as category_code
            FROM modules m
            LEFT JOIN module_categories c ON m.category_id = c.id
            WHERE m.sort_order > 0 AND m.system_id = ?
            ORDER BY m.sort_order ASC, c.sort_order, m.module_name
        """, (current_system_id,)).fetchall()
        
        # 获取所有未排序的模块（sort_order = 0或NULL，按当前系统过滤）
        unsorted_modules = conn.execute("""
            SELECT m.*, c.name as category_name, c.code as category_code
            FROM modules m
            LEFT JOIN module_categories c ON m.category_id = c.id
            WHERE (m.sort_order = 0 OR m.sort_order IS NULL) AND m.system_id = ?
            ORDER BY c.sort_order, m.module_name
        """, (current_system_id,)).fetchall()
        
        # 统计信息
        stats = {
            'total_sorted': len(modules),
            'total_unsorted': len(unsorted_modules),
            'total_modules': len(modules) + len(unsorted_modules)
        }
        
        conn.close()
        
        return render_template('topology_list.html', 
                             modules=modules,
                             unsorted_modules=unsorted_modules,
                             stats=stats)
    except FileNotFoundError as e:
        flash(str(e), 'error')
        return render_template('topology_list.html', 
                             modules=[], 
                             unsorted_modules=[],
                             stats={'total_sorted': 0, 'total_unsorted': 0, 'total_modules': 0})
    except Exception as e:
        flash(f'加载数据时出错: {str(e)}', 'error')
        return render_template('topology_list.html', 
                             modules=[], 
                             unsorted_modules=[],
                             stats={'total_sorted': 0, 'total_unsorted': 0, 'total_modules': 0})

@app.route('/api/topology/ai-resort', methods=['POST'])
def api_topology_ai_resort():
    """AI智能重排拓扑顺序"""
    try:
        conn = get_db_connection()
        current_system_id = get_current_system_id()
        
        # 获取所有模块及其详细信息
        all_modules = conn.execute("""
            SELECT 
                m.id,
                m.module_code,
                m.module_name,
                m.description,
                m.priority,
                m.expected,
                m.sort_order,
                c.name as category_name
            FROM modules m
            LEFT JOIN module_categories c ON m.category_id = c.id
            WHERE m.system_id = ?
            ORDER BY m.sort_order ASC, c.sort_order, m.module_name
        """, (current_system_id,)).fetchall()
        
        # 获取所有依赖关系
        dependencies = conn.execute("""
            SELECT 
                d.module_id,
                d.depends_on_module_id,
                d.depends_on_type,
                d.depends_on_name,
                d.dependency_type,
                m.module_code as module_code,
                m2.module_code as depends_on_module_code
            FROM dependencies d
            JOIN modules m ON d.module_id = m.id
            LEFT JOIN modules m2 ON d.depends_on_module_id = m2.id
            WHERE d.system_id = ? AND m.system_id = ?
        """, (current_system_id, current_system_id)).fetchall()
        
        # 构建模块依赖关系图
        dependency_map = {}
        for dep in dependencies:
            module_id = dep['module_id']
            depends_on_id = dep['depends_on_module_id']
            if module_id not in dependency_map:
                dependency_map[module_id] = []
            if depends_on_id:
                dependency_map[module_id].append(depends_on_id)
        
        # 准备模块信息用于LLM分析
        modules_info = []
        for module in all_modules:
            module_id = module['id']
            depends_on = dependency_map.get(module_id, [])
            depends_on_modules = []
            for dep_id in depends_on:
                dep_module = next((m for m in all_modules if m['id'] == dep_id), None)
                if dep_module:
                    depends_on_modules.append(dep_module['module_name'])
            
            modules_info.append({
                'module_code': module['module_code'],
                'module_name': module['module_name'],
                'description': module['description'] or '',
                'category': module['category_name'] or '未分类',
                'priority': module['priority'] or 'P1',
                'expected': format_number(module['expected']),
                'current_sort_order': module['sort_order'] or 0,
                'depends_on': depends_on_modules
            })
        
        conn.close()
        
        # 调用LLM生成排序建议
        try:
            import logging
            logger = logging.getLogger(__name__)
            logger.info(f"开始AI智能重排，模块数量: {len(modules_info)}")
            logger.debug(f"模块信息: {modules_info}")
            
            from llm_service import generate_topology_sort
            result = generate_topology_sort(modules_info, system_id=current_system_id)
            
            logger.info("AI智能重排成功完成")
            return jsonify({
                'success': True,
                'data': result
            })
        except Exception as e:
            import logging
            import traceback
            logger = logging.getLogger(__name__)
            logger.error(f"AI智能重排失败: {str(e)}")
            logger.error(f"错误堆栈:\n{traceback.format_exc()}")
            return jsonify({
                'success': False,
                'message': f'LLM生成失败: {str(e)}'
            }), 500
            
    except Exception as e:
        return jsonify({
            'success': False,
            'message': f'请求处理失败: {str(e)}'
        }), 500

@app.route('/api/topology/apply-resort', methods=['POST'])
def api_topology_apply_resort():
    """应用AI重排的排序结果"""
    try:
        data = request.get_json()
        sorted_modules = data.get('sorted_modules', [])
        
        if not sorted_modules:
            return jsonify({
                'success': False,
                'message': '排序数据为空'
            }), 400
        
        conn = get_db_connection()
        current_system_id = get_current_system_id()
        
        try:
            conn.execute('BEGIN TRANSACTION')
            
            # 更新每个模块的sort_order
            for module in sorted_modules:
                module_code = module.get('module_code')
                new_sort_order = module.get('new_sort_order')
                
                if not module_code or new_sort_order is None:
                    continue
                
                conn.execute("""
                    UPDATE modules 
                    SET sort_order = ? 
                    WHERE module_code = ? AND system_id = ?
                """, (new_sort_order, module_code, current_system_id))
            
            conn.commit()
            conn.close()
            
            return jsonify({
                'success': True,
                'message': f'成功更新 {len(sorted_modules)} 个模块的排序'
            })
            
        except Exception as e:
            conn.rollback()
            conn.close()
            return jsonify({
                'success': False,
                'message': f'更新排序失败: {str(e)}'
            }), 500
            
    except Exception as e:
        return jsonify({
            'success': False,
            'message': f'请求处理失败: {str(e)}'
        }), 500

@app.route('/api/topology/visualization-data')
def api_topology_visualization_data():
    """获取拓扑排序可视化数据"""
    try:
        conn = get_db_connection()
        current_system_id = get_current_system_id()
        
        # 获取所有模块（包括已排序和未排序的）
        modules = conn.execute("""
            SELECT m.id, m.module_code, m.module_name, m.sort_order, 
                   m.priority, m.expected, c.name as category_name, c.code as category_code
            FROM modules m
            LEFT JOIN module_categories c ON m.category_id = c.id
            WHERE m.system_id = ?
            ORDER BY COALESCE(m.sort_order, 999999), c.sort_order, m.module_name
        """, (current_system_id,)).fetchall()
        
        # 获取所有依赖关系
        dependencies = conn.execute("""
            SELECT d.module_id, d.depends_on_module_id, d.depends_on_type, 
                   d.depends_on_name, d.dependency_type, d.description,
                   m1.module_code as module_code,
                   m2.module_code as depends_on_module_code
            FROM dependencies d
            LEFT JOIN modules m1 ON d.module_id = m1.id
            LEFT JOIN modules m2 ON d.depends_on_module_id = m2.id
            WHERE d.system_id = ?
        """, (current_system_id,)).fetchall()
        
        conn.close()
        
        # 构建节点数据
        nodes = []
        module_id_to_code = {}
        for module in modules:
            module_id_to_code[module['id']] = module['module_code']
            nodes.append({
                'id': module['module_code'],
                'label': module['module_name'],
                'code': module['module_code'],
                'sort_order': module['sort_order'] or 0,
                'priority': module['priority'] or 'P1',
                'expected': module['expected'] or 0,
                'category': module['category_name'] or '未分类',
                'category_code': module['category_code'] or '',
                'group': 'sorted' if module['sort_order'] and module['sort_order'] > 0 else 'unsorted'
            })
        
        # 构建边数据（依赖关系）
        edges = []
        for dep in dependencies:
            module_code = dep['module_code']
            depends_on_code = dep['depends_on_module_code']
            
            # 如果depends_on_module_id存在，说明是模块依赖
            if depends_on_code:
                edges.append({
                    'from': depends_on_code,
                    'to': module_code,
                    'arrows': 'to',
                    'color': {'color': '#848484'},
                    'width': 2,
                    'title': dep['description'] or f"{depends_on_code} → {module_code}"
                })
            # 如果是技术依赖，也显示但用不同样式
            elif dep['depends_on_type'] == 'technology' and dep['depends_on_name']:
                # 为技术依赖创建虚拟节点
                tech_id = f"tech_{dep['depends_on_name']}"
                if not any(n['id'] == tech_id for n in nodes):
                    nodes.append({
                        'id': tech_id,
                        'label': dep['depends_on_name'],
                        'code': '',
                        'sort_order': 0,
                        'priority': '',
                        'expected': 0,
                        'category': '技术预研',
                        'category_code': '',
                        'group': 'technology'
                    })
                edges.append({
                    'from': tech_id,
                    'to': module_code,
                    'arrows': 'to',
                    'color': {'color': '#faad14'},
                    'width': 2,
                    'dashes': True,
                    'title': dep['description'] or f"技术依赖: {dep['depends_on_name']}"
                })
        
        return jsonify({
            'success': True,
            'data': {
                'nodes': nodes,
                'edges': edges
            }
        })
        
    except Exception as e:
        return jsonify({
            'success': False,
            'message': f'获取可视化数据失败: {str(e)}'
        }), 500

@app.route('/api/topology/gantt-data')
def api_topology_gantt_data():
    """获取拓扑排序甘特图数据"""
    try:
        from datetime import datetime, timedelta
        
        conn = get_db_connection()
        current_system_id = get_current_system_id()
        
        # 获取项目开始时间（从请求参数或使用当前时间）
        start_date_str = request.args.get('start_date')
        if start_date_str:
            try:
                project_start_date = datetime.strptime(start_date_str, '%Y-%m-%d')
            except ValueError:
                project_start_date = datetime.now().replace(hour=0, minute=0, second=0, microsecond=0)
        else:
            project_start_date = datetime.now().replace(hour=0, minute=0, second=0, microsecond=0)
        
        # 获取所有已排序的模块（按拓扑排序）
        modules = conn.execute("""
            SELECT m.id, m.module_code, m.module_name, m.sort_order, 
                   m.priority, m.expected, c.name as category_name, c.code as category_code
            FROM modules m
            LEFT JOIN module_categories c ON m.category_id = c.id
            WHERE m.sort_order > 0 AND m.system_id = ?
            ORDER BY m.sort_order ASC
        """, (current_system_id,)).fetchall()
        
        # 获取所有依赖关系
        dependencies = conn.execute("""
            SELECT d.module_id, d.depends_on_module_id,
                   m1.module_code as module_code,
                   m2.module_code as depends_on_module_code
            FROM dependencies d
            LEFT JOIN modules m1 ON d.module_id = m1.id
            LEFT JOIN modules m2 ON d.depends_on_module_id = m2.id
            WHERE d.system_id = ? AND m2.id IS NOT NULL
        """, (current_system_id,)).fetchall()
        
        conn.close()
        
        # 构建依赖映射：module_id -> [depends_on_module_ids]
        dependency_map = {}
        module_id_to_code = {}
        module_code_to_info = {}
        
        for module in modules:
            module_id_to_code[module['id']] = module['module_code']
            module_code_to_info[module['module_code']] = {
                'id': module['id'],
                'module_code': module['module_code'],
                'module_name': module['module_name'],
                'sort_order': module['sort_order'],
                'priority': module['priority'] or 'P1',
                'expected': module['expected'] or 0,
                'category_name': module['category_name'] or '未分类',
                'category_code': module['category_code'] or ''
            }
        
        for dep in dependencies:
            module_id = dep['module_id']
            depends_on_id = dep['depends_on_module_id']
            depends_on_code = dep['depends_on_module_code'] if dep['depends_on_module_code'] else None
            if module_id not in dependency_map:
                dependency_map[module_id] = []
            if depends_on_id and depends_on_code:
                dependency_map[module_id].append(depends_on_code)
        
        # 计算每个模块的开始时间和结束时间
        # 考虑依赖关系：模块的开始时间 = max(所有依赖模块的结束时间)
        module_schedule = {}  # module_code -> {start_date, end_date, t_plus_n}
        current_date = project_start_date
        
        # 按排序顺序处理模块
        for module in modules:
            module_code = module['module_code']
            expected_days = module['expected'] or 0
            
            # 查找所有依赖的模块
            module_id = module['id']
            depends_on_codes = dependency_map.get(module_id, [])
            
            # 计算开始时间：如果有依赖，则开始时间 = max(所有依赖模块的结束时间)
            if depends_on_codes:
                max_end_date = current_date
                for dep_code in depends_on_codes:
                    if dep_code in module_schedule:
                        dep_end = module_schedule[dep_code]['end_date']
                        if dep_end > max_end_date:
                            max_end_date = dep_end
                start_date = max_end_date
            else:
                # 无依赖的模块，从当前最早可用时间开始
                start_date = current_date
            
            # 计算结束时间（工作日，假设每天8小时，1人天=1工作日）
            end_date = start_date + timedelta(days=int(expected_days))
            
            # 计算T+N（从项目开始到模块开始的天数）
            t_plus_n = (start_date - project_start_date).days
            
            module_schedule[module_code] = {
                'start_date': start_date,
                'end_date': end_date,
                't_plus_n': t_plus_n,
                'duration': int(expected_days)
            }
            
            # 更新当前最早可用时间（用于无依赖模块的并行处理）
            if end_date > current_date:
                current_date = end_date
        
        # 构建甘特图数据
        tasks = []
        for module in modules:
            module_code = module['module_code']
            schedule = module_schedule.get(module_code, {})
            module_info = module_code_to_info.get(module_code, {})
            
            if schedule:
                tasks.append({
                    'id': module['id'],
                    'text': f"{module['module_name']} ({module_code})",
                    'start_date': schedule['start_date'].strftime('%Y-%m-%d'),
                    'duration': schedule['duration'],
                    'progress': 0,  # 默认进度为0
                    'priority': module['priority'],
                    'expected': module['expected'] or 0,
                    'category': module['category_name'] or '未分类',
                    'sort_order': module['sort_order'],
                    't_plus_n': schedule['t_plus_n'],
                    'module_code': module_code
                })
        
        # 按开始时间排序
        tasks.sort(key=lambda x: (x['start_date'], x['sort_order']))
        
        return jsonify({
            'success': True,
            'data': {
                'tasks': tasks,
                'project_start_date': project_start_date.strftime('%Y-%m-%d'),
                'total_modules': len(tasks),
                'total_duration': sum(t['duration'] for t in tasks)
            }
        })
        
    except Exception as e:
        import traceback
        traceback.print_exc()
        return jsonify({
            'success': False,
            'message': f'获取甘特图数据失败: {str(e)}'
        }), 500

@app.route('/api/llm/logs')
def api_llm_logs():
    """获取LLM日志列表"""
    try:
        from llm_logger import get_llm_logs, get_llm_logs_stats
        
        request_type = request.args.get('request_type')
        system_id = request.args.get('system_id', type=int)
        module_code = request.args.get('module_code')
        status = request.args.get('status')
        limit = request.args.get('limit', 50, type=int)
        offset = request.args.get('offset', 0, type=int)
        
        logs = get_llm_logs(
            request_type=request_type,
            system_id=system_id,
            module_code=module_code,
            status=status,
            limit=limit,
            offset=offset
        )
        
        stats = get_llm_logs_stats()
        
        return jsonify({
            'success': True,
            'data': {
                'logs': logs,
                'stats': stats,
                'pagination': {
                    'limit': limit,
                    'offset': offset,
                    'total': stats.get('total', 0)
                }
            }
        })
    except Exception as e:
        return jsonify({
            'success': False,
            'message': f'获取日志失败: {str(e)}'
        }), 500

@app.route('/api/llm/logs/<int:log_id>')
def api_llm_log_detail(log_id):
    """获取单条LLM日志详情"""
    try:
        from llm_logger import get_llm_log_by_id
        
        log = get_llm_log_by_id(log_id)
        if not log:
            return jsonify({
                'success': False,
                'message': '日志不存在'
            }), 404
        
        return jsonify({
            'success': True,
            'data': log
        })
    except Exception as e:
        return jsonify({
            'success': False,
            'message': f'获取日志详情失败: {str(e)}'
        }), 500

@app.route('/llm/logs')
def llm_logs_page():
    """LLM日志查看页面"""
    return render_template('llm_logs.html')

@app.route('/api/current-system')
def api_current_system():
    """获取当前系统信息API"""
    conn = get_db_connection()
    current_system_id = get_current_system_id()
    
    if current_system_id:
        system = conn.execute("SELECT * FROM systems WHERE id = ?", (current_system_id,)).fetchone()
        conn.close()
        if system:
            return jsonify({
                'system_id': system['id'],
                'system_code': system['system_code'],
                'system_name': system['system_name']
            })
    
    conn.close()
    return jsonify({'system_id': None, 'system_code': None, 'system_name': '未选择系统'})

@app.route('/api/stats')
def api_stats():
    """统计数据API"""
    conn = get_db_connection()
    current_system_id = get_current_system_id()
    
    stats = {
        'total_modules': conn.execute("SELECT COUNT(*) FROM modules WHERE system_id = ?", (current_system_id,)).fetchone()[0],
        'total_subfunctions': conn.execute("SELECT COUNT(*) FROM sub_functions WHERE system_id = ?", (current_system_id,)).fetchone()[0],
        'total_expected': conn.execute("SELECT COALESCE(SUM(expected), 0) FROM modules WHERE system_id = ?", (current_system_id,)).fetchone()[0],
        'by_category': []
    }
    
    categories = conn.execute("""
        SELECT c.name, COUNT(m.id) as count, COALESCE(SUM(m.expected), 0) as total
        FROM module_categories c
        LEFT JOIN modules m ON c.id = m.category_id AND m.system_id = ?
        WHERE c.system_id = ?
        GROUP BY c.id, c.name
        ORDER BY c.sort_order
    """, (current_system_id, current_system_id)).fetchall()
    
    for cat in categories:
        stats['by_category'].append({
            'name': cat['name'],
            'count': cat['count'],
            'total': cat['total']
        })
    
    conn.close()
    
    return jsonify(stats)

@app.route('/api/import/markdown', methods=['POST'])
def api_import_markdown():
    """从Markdown文件导入工作量估算数据API"""
    import subprocess
    import sys
    
    script_path = os.path.join(os.path.dirname(__file__), 'import_from_markdown.py')
    
    try:
        result = subprocess.run(
            [sys.executable, script_path],
            capture_output=True,
            text=True,
            cwd=os.path.dirname(__file__)
        )
        
        if result.returncode == 0:
            return jsonify({
                'success': True,
                'message': 'Markdown文件导入成功！',
                'output': result.stdout
            })
        else:
            return jsonify({
                'success': False,
                'message': '导入失败',
                'error': result.stderr
            }), 500
    except Exception as e:
        return jsonify({
            'success': False,
            'message': f'导入失败: {str(e)}'
        }), 500

@app.route('/api/import/module', methods=['POST'])
def api_import_module():
    """导入单个模块数据API"""
    from import_from_markdown import parse_markdown_file, import_to_database
    from pathlib import Path
    
    data = request.get_json()
    
    if not data or 'file_path' not in data:
        return jsonify({
            'success': False,
            'message': '缺少file_path参数'
        }), 400
    
    file_path = data['file_path']
    
    # 如果是相对路径，转换为绝对路径
    if not os.path.isabs(file_path):
        base_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        file_path = os.path.join(base_dir, file_path)
    
    if not os.path.exists(file_path):
        return jsonify({
            'success': False,
            'message': f'文件不存在: {file_path}'
        }), 404
    
    try:
        module_info = parse_markdown_file(file_path)
        if import_to_database(DB_PATH, module_info):
            return jsonify({
                'success': True,
                'message': f'模块 {module_info["module_name"]} 导入成功',
                'module': {
                    'code': module_info['module_code'],
                    'name': module_info['module_name'],
                    'expected': module_info.get('expected', 0),
                    'sub_functions_count': len(module_info.get('sub_functions', []))
                }
            })
        else:
            return jsonify({
                'success': False,
                'message': '导入失败'
            }), 500
    except Exception as e:
        return jsonify({
            'success': False,
            'message': f'导入失败: {str(e)}'
        }), 500

@app.route('/api/llm/generate-module', methods=['POST'])
def api_llm_generate_module():
    """使用LLM生成模块信息API"""
    import logging
    logger = logging.getLogger(__name__)
    
    try:
        logger.info("收到LLM生成模块请求")
        data = request.get_json()
        
        if not data:
            logger.warning("请求数据为空")
            return jsonify({
                'success': False,
                'message': '缺少请求数据'
            }), 400
        
        # 优先使用开放性文本输入（requirement_text），如果没有则使用module_name
        requirement_text = (data.get('requirement_text') or '').strip()
        module_name = (data.get('module_name') or '').strip()
        
        logger.info(f"请求参数 - requirement_text: {requirement_text[:50] if requirement_text else '(空)'}, module_name: {module_name}")
        
        # 如果两者都为空，返回错误
        if not requirement_text and not module_name:
            logger.warning("需求描述和模块名称都为空")
            return jsonify({
                'success': False,
                'message': '需求描述或模块名称不能为空'
            }), 400
        
        # 如果只有module_name，使用它作为requirement_text（向后兼容）
        if not requirement_text:
            requirement_text = module_name
        
        module_description = (data.get('module_description') or '').strip()
        category_name = (data.get('category_name') or '').strip()
        
        logger.info(f"准备调用LLM生成模块信息 - requirement_text: {requirement_text[:100]}, category: {category_name}")
        
        # 导入LLM服务
        try:
            from llm_service import generate_module_info
            logger.debug("LLM服务模块导入成功")
        except ImportError as e:
            logger.error(f"LLM服务模块导入失败: {str(e)}")
            return jsonify({
                'success': False,
                'message': f'LLM服务模块未找到: {str(e)}'
            }), 500
        
        # 调用LLM生成模块信息
        try:
            current_system_id = get_current_system_id()
            logger.info(f"开始调用generate_module_info，系统ID: {current_system_id}")
            result = generate_module_info(requirement_text, module_description, category_name, system_id=current_system_id)
            logger.info("LLM生成模块信息成功")
            
            # 计算模块的期望值
            module = result.get('module', {})
            optimistic = float(module.get('optimistic', 0))
            most_likely = float(module.get('most_likely', 0))
            pessimistic = float(module.get('pessimistic', 0))
            expected = calculate_expected(optimistic, most_likely, pessimistic)
            module['expected'] = expected
            
            # 计算每个子功能的期望值
            for sf in result.get('sub_functions', []):
                sf_optimistic = float(sf.get('optimistic', 0))
                sf_most_likely = float(sf.get('most_likely', 0))
                sf_pessimistic = float(sf.get('pessimistic', 0))
                sf['expected'] = calculate_expected(sf_optimistic, sf_most_likely, sf_pessimistic)
            
            # 检查是否存在相似或重复的模块（在生成阶段就提示用户）
            conn = get_db_connection()
            current_system_id = get_current_system_id()
            if current_system_id:
                module_name = module.get('module_name', '').strip()
                module_code = module.get('module_code', '').strip()
                description = module.get('description', '').strip()
                
                duplicate_check = check_duplicate_modules(
                    conn, current_system_id, module_name, module_code, description, similarity_threshold=0.75
                )
                
                # 将相似模块信息添加到返回结果中
                result['duplicate_check'] = {
                    'has_duplicate': duplicate_check['has_duplicate'],
                    'similar_modules': duplicate_check['similar_modules'],
                    'duplicate_code': duplicate_check['duplicate_code'],
                    'duplicate_name': duplicate_check['duplicate_name'],
                    'warnings': []
                }
                
                # 生成警告信息
                if duplicate_check['duplicate_code']:
                    result['duplicate_check']['warnings'].append(
                        f'⚠️ 模块代码 "{module_code}" 已存在，无法创建'
                    )
                if duplicate_check['duplicate_name']:
                    result['duplicate_check']['warnings'].append(
                        f'⚠️ 模块名称 "{module_name}" 已存在，可能重复'
                    )
                if duplicate_check['similar_name_modules']:
                    similar_count = len(duplicate_check['similar_name_modules'])
                    result['duplicate_check']['warnings'].append(
                        f'⚠️ 发现 {similar_count} 个名称相似的模块，请确认是否重复'
                    )
                if duplicate_check['similar_desc_modules']:
                    similar_count = len(duplicate_check['similar_desc_modules'])
                    result['duplicate_check']['warnings'].append(
                        f'⚠️ 发现 {similar_count} 个功能描述相似的模块，请确认是否重复'
                    )
            conn.close()
            
            return jsonify({
                'success': True,
                'data': result
            })
        except Exception as e:
            return jsonify({
                'success': False,
                'message': f'LLM生成失败: {str(e)}'
            }), 500
            
    except Exception as e:
        return jsonify({
            'success': False,
            'message': f'请求处理失败: {str(e)}'
        }), 500

@app.route('/api/llm/create-module', methods=['POST'])
def api_llm_create_module():
    """使用LLM生成的内容直接创建模块和子功能"""
    try:
        data = request.get_json()
        
        if not data:
            return jsonify({
                'success': False,
                'message': '缺少请求数据'
            }), 400
        
        category_id = data.get('category_id')
        if not category_id:
            return jsonify({
                'success': False,
                'message': '分类ID不能为空'
            }), 400
        
        module_data = data.get('module', {})
        if not module_data:
            return jsonify({
                'success': False,
                'message': '模块数据不能为空'
            }), 400
        
        sub_functions = data.get('sub_functions', [])
        
        conn = get_db_connection()
        current_system_id = get_current_system_id()
        
        try:
            # 开始事务
            conn.execute('BEGIN TRANSACTION')
            
            # 验证分类是否存在且属于当前系统
            category = conn.execute(
                "SELECT id FROM module_categories WHERE id = ? AND system_id = ?",
                (category_id, current_system_id)
            ).fetchone()
            
            if not category:
                conn.rollback()
                conn.close()
                return jsonify({
                    'success': False,
                    'message': '分类不存在或不属于当前系统'
                }), 400
            
            # 检查模块代码是否已存在（同一系统内）
            module_code = module_data.get('module_code', '').strip()
            module_name = module_data.get('module_name', '').strip()
            description = module_data.get('description', '').strip()
            
            if not module_code:
                conn.rollback()
                conn.close()
                return jsonify({
                    'success': False,
                    'message': '模块代码不能为空'
                }), 400
            
            if not module_name:
                conn.rollback()
                conn.close()
                return jsonify({
                    'success': False,
                    'message': '模块名称不能为空'
                }), 400
            
            # 进行全面的重复检查
            duplicate_check = check_duplicate_modules(
                conn, current_system_id, module_name, module_code, description, similarity_threshold=0.8
            )
            
            # 如果代码完全重复，直接拒绝
            if duplicate_check['duplicate_code']:
                similar_module = duplicate_check['similar_modules'][0]
                conn.rollback()
                conn.close()
                return jsonify({
                    'success': False,
                    'message': f'模块代码 "{module_code}" 在当前系统中已存在',
                    'duplicate_info': {
                        'existing_module_code': similar_module['module_code'],
                        'existing_module_name': similar_module['module_name'],
                        'reason': '模块代码完全重复'
                    }
                }), 400
            
            # 如果名称完全重复，也拒绝（除非用户明确确认）
            if duplicate_check['duplicate_name']:
                similar_module = next((m for m in duplicate_check['similar_modules'] if '模块名称完全重复' in m.get('reason', '')), None)
                if similar_module:
                    conn.rollback()
                    conn.close()
                    return jsonify({
                        'success': False,
                        'message': f'模块名称 "{module_name}" 在当前系统中已存在',
                        'duplicate_info': {
                            'existing_module_code': similar_module['module_code'],
                            'existing_module_name': similar_module['module_name'],
                            'reason': '模块名称完全重复'
                        }
                    }), 400
            
            # 如果有高度相似的模块（相似度 >= 0.9），给出警告但允许创建（需要用户确认）
            high_similarity_modules = [m for m in duplicate_check['similar_modules'] if m['similarity'] >= 0.9]
            if high_similarity_modules:
                conn.rollback()
                conn.close()
                return jsonify({
                    'success': False,
                    'message': '检测到高度相似的模块，请确认是否重复',
                    'duplicate_info': {
                        'similar_modules': high_similarity_modules,
                        'reason': '存在高度相似的模块（相似度 >= 90%）'
                    }
                }), 400
            
            # 计算期望值
            optimistic = float(module_data.get('optimistic', 0) or 0)
            most_likely = float(module_data.get('most_likely', 0) or 0)
            pessimistic = float(module_data.get('pessimistic', 0) or 0)
            expected = calculate_expected(optimistic, most_likely, pessimistic)
            
            # 插入模块
            conn.execute("""
                INSERT INTO modules (
                    system_id, category_id, module_code, module_name, file_path, description,
                    optimistic, most_likely, pessimistic, expected, priority, sort_order
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                current_system_id,
                category_id,
                module_code,
                module_data.get('module_name', '').strip(),
                module_data.get('file_path', '').strip(),
                module_data.get('description', ''),
                optimistic,
                most_likely,
                pessimistic,
                expected,
                module_data.get('priority', 'P1'),
                int(module_data.get('sort_order', 0))
            ))
            
            # 检查子功能是否重复（在插入模块前检查，使用-1作为占位符，因为模块还未创建）
            if sub_functions:
                # 获取当前系统下所有模块的所有子功能（不包括即将创建的模块）
                all_subfunctions = conn.execute("""
                    SELECT sf.id, sf.function_name, sf.function_code, m.module_code, m.module_name
                    FROM sub_functions sf
                    JOIN modules m ON sf.module_id = m.id
                    WHERE sf.system_id = ?
                """, (current_system_id,)).fetchall()
                
                # 检查每个新子功能是否重复
                duplicate_subfunctions = []
                for new_sf in sub_functions:
                    new_name = new_sf.get('function_name', '').strip()
                    new_code = new_sf.get('function_code', '').strip()
                    
                    for existing_sf in all_subfunctions:
                        existing_name = existing_sf['function_name']
                        existing_code = existing_sf['function_code'] or ''
                        
                        # 检查名称相似度
                        name_similarity = calculate_similarity(new_name, existing_name)
                        code_similarity = calculate_similarity(new_code, existing_code) if new_code and existing_code else 0
                        
                        if name_similarity >= 0.85 or (code_similarity >= 0.9 and new_code):
                            duplicate_subfunctions.append({
                                'new_function_name': new_name,
                                'new_function_code': new_code,
                                'existing_function_name': existing_name,
                                'existing_function_code': existing_code,
                                'existing_module_code': existing_sf['module_code'],
                                'existing_module_name': existing_sf['module_name'],
                                'name_similarity': name_similarity,
                                'code_similarity': code_similarity,
                                'reason': f'名称相似度 {name_similarity:.1%}' if name_similarity >= 0.85 else f'代码相似度 {code_similarity:.1%}'
                            })
                            break  # 每个新子功能只记录第一个匹配的
                
                if duplicate_subfunctions:
                    conn.rollback()
                    conn.close()
                    return jsonify({
                        'success': False,
                        'message': '检测到重复的子功能，请确认是否重复',
                        'duplicate_info': {
                            'duplicate_subfunctions': duplicate_subfunctions,
                            'reason': '存在重复或高度相似的子功能'
                        }
                    }), 400
            
            # 获取刚插入的模块ID
            module = conn.execute(
                "SELECT id FROM modules WHERE module_code = ? AND system_id = ?",
                (module_code, current_system_id)
            ).fetchone()
            module_id = module['id']
            
            # 插入子功能
            created_subfunctions = 0
            for index, sf in enumerate(sub_functions):
                sf_optimistic = float(sf.get('optimistic', 0) or 0)
                sf_most_likely = float(sf.get('most_likely', 0) or 0)
                sf_pessimistic = float(sf.get('pessimistic', 0) or 0)
                sf_expected = calculate_expected(sf_optimistic, sf_most_likely, sf_pessimistic)
                
                conn.execute("""
                    INSERT INTO sub_functions (
                        system_id, module_id, function_name, function_code, overview, work_content,
                        technical_points, risk_points, optimistic, most_likely, pessimistic,
                        expected, sort_order
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """, (
                    current_system_id,
                    module_id,
                    sf.get('function_name', '').strip(),
                    sf.get('function_code', '').strip(),
                    sf.get('overview', ''),
                    sf.get('work_content', ''),
                    sf.get('technical_points', ''),
                    sf.get('risk_points', ''),
                    sf_optimistic,
                    sf_most_likely,
                    sf_pessimistic,
                    sf_expected,
                    int(sf.get('sort_order', index))
                ))
                created_subfunctions += 1
            
            # 提交事务
            conn.commit()
            conn.close()
            
            return jsonify({
                'success': True,
                'message': f'模块创建成功，共创建 {created_subfunctions} 个子功能',
                'data': {
                    'module_code': module_code,
                    'subfunctions_count': created_subfunctions
                }
            })
            
        except sqlite3.IntegrityError as e:
            # 回滚事务
            conn.rollback()
            error_msg = str(e)
            
            # 检查是否是模块代码唯一约束错误
            if 'UNIQUE constraint' in error_msg and 'module_code' in error_msg:
                # 再次检查，确认是否真的存在
                conn2 = get_db_connection()
                existing_check = conn2.execute(
                    "SELECT id, module_name FROM modules WHERE module_code = ? AND system_id = ?",
                    (module_code, current_system_id)
                ).fetchone()
                conn2.close()
                
                if existing_check:
                    conn.close()
                    return jsonify({
                        'success': False,
                        'message': f'模块代码 "{module_code}" 在当前系统中已存在（模块名称：{existing_check["module_name"]}），请修改模块代码后重试'
                    }), 400
                else:
                    # 可能是数据库约束定义问题
                    conn.close()
                    return jsonify({
                        'success': False,
                        'message': f'模块代码 "{module_code}" 创建失败。可能是数据库结构问题，请检查 modules 表的唯一约束是否为 (system_id, module_code)'
                    }), 500
            else:
                conn.close()
                return jsonify({
                    'success': False,
                    'message': f'创建失败: {error_msg}'
                }), 500
        except Exception as e:
            # 回滚事务
            conn.rollback()
            conn.close()
            return jsonify({
                'success': False,
                'message': f'创建失败: {str(e)}'
            }), 500
            
    except Exception as e:
        return jsonify({
            'success': False,
            'message': f'请求处理失败: {str(e)}'
        }), 500

@app.route('/api/llm/reestimate-module-workload', methods=['POST'])
def api_llm_reestimate_module_workload():
    """使用LLM重新评估模块工作量API"""
    import logging
    logger = logging.getLogger(__name__)
    
    try:
        data = request.get_json()
        
        if not data:
            return jsonify({
                'success': False,
                'message': '缺少请求数据'
            }), 400
        
        module_code = data.get('module_code')
        if not module_code:
            return jsonify({
                'success': False,
                'message': '缺少模块代码'
            }), 400
        
        conn = get_db_connection()
        current_system_id = get_current_system_id()
        
        # 获取模块信息
        module = conn.execute("""
            SELECT * FROM modules
            WHERE module_code = ? AND system_id = ?
        """, (module_code, current_system_id)).fetchone()
        
        if not module:
            conn.close()
            return jsonify({
                'success': False,
                'message': '模块不存在'
            }), 404
        
        additional_info = data.get('additional_info', '').strip()
        background_info = data.get('background_info', '').strip()
        
        # 调用LLM重估工作量
        from llm_workload_reestimate import reestimate_module_workload
        
        # 将Row对象转换为字典以便使用.get()方法
        module_dict = dict(module)
        
        # 获取子功能工作量总和（用于勾稽关系检查）
        subfunctions_result = conn.execute("""
            SELECT 
                COUNT(*) as count,
                COALESCE(SUM(optimistic), 0) as total_optimistic,
                COALESCE(SUM(most_likely), 0) as total_most_likely,
                COALESCE(SUM(pessimistic), 0) as total_pessimistic,
                COALESCE(SUM(expected), 0) as total_expected
            FROM sub_functions
            WHERE module_id = ? AND system_id = ?
        """, (module_dict['id'], current_system_id)).fetchone()
        
        subfunctions_dict = dict(subfunctions_result) if subfunctions_result else {
            'count': 0,
            'total_optimistic': 0,
            'total_most_likely': 0,
            'total_pessimistic': 0,
            'total_expected': 0
        }
        
        result = reestimate_module_workload(
            module_name=module_dict['module_name'],
            module_description=module_dict.get('description', ''),
            current_optimistic=float(module_dict.get('optimistic', 0) or 0),
            current_most_likely=float(module_dict.get('most_likely', 0) or 0),
            current_pessimistic=float(module_dict.get('pessimistic', 0) or 0),
            current_expected=float(module_dict.get('expected', 0) or 0),
            additional_info=additional_info,
            background_info=background_info,
            system_id=current_system_id,
            module_code=module_code
        )
        
        # 计算新的期望值
        new_expected = calculate_expected(
            result['optimistic'],
            result['most_likely'],
            result['pessimistic']
        )
        result['expected'] = new_expected
        
        # 获取所有子功能的详细信息（用于按比例调整）
        subfunctions_list = conn.execute("""
            SELECT id, function_name, optimistic, most_likely, pessimistic, expected
            FROM sub_functions
            WHERE module_id = ? AND system_id = ?
            ORDER BY sort_order
        """, (module_dict['id'], current_system_id)).fetchall()
        
        # 添加子功能工作量信息（用于勾稽关系检查）
        result['subfunctions_info'] = {
            'count': subfunctions_dict['count'],
            'total_optimistic': float(subfunctions_dict['total_optimistic'] or 0),
            'total_most_likely': float(subfunctions_dict['total_most_likely'] or 0),
            'total_pessimistic': float(subfunctions_dict['total_pessimistic'] or 0),
            'total_expected': float(subfunctions_dict['total_expected'] or 0)
        }
        
        # 计算差异
        result['difference'] = {
            'optimistic': result['optimistic'] - result['subfunctions_info']['total_optimistic'],
            'most_likely': result['most_likely'] - result['subfunctions_info']['total_most_likely'],
            'pessimistic': result['pessimistic'] - result['subfunctions_info']['total_pessimistic'],
            'expected': result['expected'] - result['subfunctions_info']['total_expected']
        }
        
        # 计算按比例调整后的子功能工作量（用于预览）
        adjusted_subfunctions = []
        if subfunctions_list and result['subfunctions_info']['total_expected'] > 0:
            # 计算比例系数（基于期望值）
            ratio_expected = result['expected'] / result['subfunctions_info']['total_expected']
            ratio_optimistic = result['optimistic'] / result['subfunctions_info']['total_optimistic'] if result['subfunctions_info']['total_optimistic'] > 0 else ratio_expected
            ratio_most_likely = result['most_likely'] / result['subfunctions_info']['total_most_likely'] if result['subfunctions_info']['total_most_likely'] > 0 else ratio_expected
            ratio_pessimistic = result['pessimistic'] / result['subfunctions_info']['total_pessimistic'] if result['subfunctions_info']['total_pessimistic'] > 0 else ratio_expected
            
            for sf in subfunctions_list:
                sf_dict = dict(sf)
                adjusted_subfunctions.append({
                    'id': sf_dict['id'],
                    'function_name': sf_dict['function_name'],
                    'original': {
                        'optimistic': float(sf_dict.get('optimistic', 0) or 0),
                        'most_likely': float(sf_dict.get('most_likely', 0) or 0),
                        'pessimistic': float(sf_dict.get('pessimistic', 0) or 0),
                        'expected': float(sf_dict.get('expected', 0) or 0)
                    },
                    'adjusted': {
                        'optimistic': round(float(sf_dict.get('optimistic', 0) or 0) * ratio_optimistic, 1),
                        'most_likely': round(float(sf_dict.get('most_likely', 0) or 0) * ratio_most_likely, 1),
                        'pessimistic': round(float(sf_dict.get('pessimistic', 0) or 0) * ratio_pessimistic, 1),
                        'expected': round(float(sf_dict.get('expected', 0) or 0) * ratio_expected, 1)
                    }
                })
        
        result['adjusted_subfunctions'] = adjusted_subfunctions
        
        conn.close()
        
        return jsonify({
            'success': True,
            'data': result
        })
        
    except Exception as e:
        import traceback
        logger.error(f"LLM重估模块工作量失败: {str(e)}")
        logger.error(f"错误堆栈:\n{traceback.format_exc()}")
        return jsonify({
            'success': False,
            'message': f'LLM重估失败: {str(e)}'
        }), 500

@app.route('/api/llm/reestimate-subfunction-workload', methods=['POST'])
def api_llm_reestimate_subfunction_workload():
    """使用LLM重新评估子功能工作量API"""
    import logging
    logger = logging.getLogger(__name__)
    
    try:
        data = request.get_json()
        
        if not data:
            return jsonify({
                'success': False,
                'message': '缺少请求数据'
            }), 400
        
        subfunction_id = data.get('subfunction_id')
        if not subfunction_id:
            return jsonify({
                'success': False,
                'message': '缺少子功能ID'
            }), 400
        
        conn = get_db_connection()
        current_system_id = get_current_system_id()
        
        # 获取子功能信息
        subfunction = conn.execute("""
            SELECT sf.*, m.module_code, m.module_name
            FROM sub_functions sf
            JOIN modules m ON sf.module_id = m.id
            WHERE sf.id = ? AND sf.system_id = ?
        """, (subfunction_id, current_system_id)).fetchone()
        
        if not subfunction:
            conn.close()
            return jsonify({
                'success': False,
                'message': '子功能不存在'
            }), 404
        
        additional_info = data.get('additional_info', '').strip()
        background_info = data.get('background_info', '').strip()
        
        # 调用LLM重估工作量
        from llm_workload_reestimate import reestimate_subfunction_workload
        
        # 将Row对象转换为字典以便使用.get()方法
        subfunction_dict = dict(subfunction)
        
        result = reestimate_subfunction_workload(
            function_name=subfunction_dict['function_name'],
            function_overview=subfunction_dict.get('overview', ''),
            work_content=subfunction_dict.get('work_content', ''),
            technical_points=subfunction_dict.get('technical_points', ''),
            risk_points=subfunction_dict.get('risk_points', ''),
            current_optimistic=float(subfunction_dict.get('optimistic', 0) or 0),
            current_most_likely=float(subfunction_dict.get('most_likely', 0) or 0),
            current_pessimistic=float(subfunction_dict.get('pessimistic', 0) or 0),
            current_expected=float(subfunction_dict.get('expected', 0) or 0),
            module_context=f"模块: {subfunction_dict['module_name']}",
            additional_info=additional_info,
            background_info=background_info,
            system_id=current_system_id,
            module_code=subfunction_dict['module_code']
        )
        
        # 计算新的期望值
        new_expected = calculate_expected(
            result['optimistic'],
            result['most_likely'],
            result['pessimistic']
        )
        result['expected'] = new_expected
        
        conn.close()
        
        return jsonify({
            'success': True,
            'data': result
        })
        
    except Exception as e:
        import traceback
        logger.error(f"LLM重估子功能工作量失败: {str(e)}")
        logger.error(f"错误堆栈:\n{traceback.format_exc()}")
        return jsonify({
            'success': False,
            'message': f'LLM重估失败: {str(e)}'
        }), 500

@app.route('/api/module/<module_code>/update-workload', methods=['POST'])
def api_module_update_workload(module_code):
    """更新模块工作量API"""
    try:
        data = request.get_json()
        
        if not data:
            return jsonify({
                'success': False,
                'message': '缺少请求数据'
            }), 400
        
        conn = get_db_connection()
        current_system_id = get_current_system_id()
        
        # 验证模块存在
        module = conn.execute("""
            SELECT id FROM modules
            WHERE module_code = ? AND system_id = ?
        """, (module_code, current_system_id)).fetchone()
        
        if not module:
            conn.close()
            return jsonify({
                'success': False,
                'message': '模块不存在'
            }), 404
        
        optimistic = float(data.get('optimistic', 0))
        most_likely = float(data.get('most_likely', 0))
        pessimistic = float(data.get('pessimistic', 0))
        expected = calculate_expected(optimistic, most_likely, pessimistic)
        
        # 更新工作量
        conn.execute("""
            UPDATE modules SET
                optimistic = ?,
                most_likely = ?,
                pessimistic = ?,
                expected = ?,
                updated_at = CURRENT_TIMESTAMP
            WHERE id = ?
        """, (optimistic, most_likely, pessimistic, expected, module['id']))
        
        conn.commit()
        conn.close()
        
        return jsonify({
            'success': True,
            'message': '工作量更新成功',
            'data': {
                'optimistic': optimistic,
                'most_likely': most_likely,
                'pessimistic': pessimistic,
                'expected': expected
            }
        })
        
    except Exception as e:
        return jsonify({
            'success': False,
            'message': f'更新失败: {str(e)}'
        }), 500

@app.route('/api/subfunction/<int:subfunction_id>/update-workload', methods=['POST'])
def api_subfunction_update_workload(subfunction_id):
    """更新子功能工作量API"""
    try:
        data = request.get_json()
        
        if not data:
            return jsonify({
                'success': False,
                'message': '缺少请求数据'
            }), 400
        
        conn = get_db_connection()
        current_system_id = get_current_system_id()
        
        # 验证子功能存在
        subfunction = conn.execute("""
            SELECT id FROM sub_functions
            WHERE id = ? AND system_id = ?
        """, (subfunction_id, current_system_id)).fetchone()
        
        if not subfunction:
            conn.close()
            return jsonify({
                'success': False,
                'message': '子功能不存在'
            }), 404
        
        optimistic = float(data.get('optimistic', 0))
        most_likely = float(data.get('most_likely', 0))
        pessimistic = float(data.get('pessimistic', 0))
        expected = calculate_expected(optimistic, most_likely, pessimistic)
        
        # 更新工作量
        conn.execute("""
            UPDATE sub_functions SET
                optimistic = ?,
                most_likely = ?,
                pessimistic = ?,
                expected = ?,
                updated_at = CURRENT_TIMESTAMP
            WHERE id = ?
        """, (optimistic, most_likely, pessimistic, expected, subfunction_id))
        
        conn.commit()
        conn.close()
        
        return jsonify({
            'success': True,
            'message': '工作量更新成功',
            'data': {
                'optimistic': optimistic,
                'most_likely': most_likely,
                'pessimistic': pessimistic,
                'expected': expected
            }
        })
        
    except Exception as e:
        return jsonify({
            'success': False,
            'message': f'更新失败: {str(e)}'
        }), 500

@app.route('/api/module/<module_code>/recalculate-workload', methods=['POST'])
def api_module_recalculate_workload(module_code):
    """汇算模块工作量：计算所有子功能工作量总和，更新模块工作量"""
    try:
        conn = get_db_connection()
        current_system_id = get_current_system_id()
        
        # 验证模块存在
        module = conn.execute("""
            SELECT id FROM modules
            WHERE module_code = ? AND system_id = ?
        """, (module_code, current_system_id)).fetchone()
        
        if not module:
            conn.close()
            return jsonify({
                'success': False,
                'message': '模块不存在'
            }), 404
        
        module_dict = dict(module)
        
        # 获取所有子功能的工作量
        subfunctions = conn.execute("""
            SELECT optimistic, most_likely, pessimistic, expected
            FROM sub_functions
            WHERE module_id = ? AND system_id = ?
            ORDER BY sort_order
        """, (module_dict['id'], current_system_id)).fetchall()
        
        if not subfunctions:
            conn.close()
            return jsonify({
                'success': False,
                'message': '该模块没有子功能，无法汇算'
            }), 400
        
        # 计算子功能工作量总和
        total_optimistic = sum(float(dict(sf).get('optimistic', 0) or 0) for sf in subfunctions)
        total_most_likely = sum(float(dict(sf).get('most_likely', 0) or 0) for sf in subfunctions)
        total_pessimistic = sum(float(dict(sf).get('pessimistic', 0) or 0) for sf in subfunctions)
        total_expected = sum(float(dict(sf).get('expected', 0) or 0) for sf in subfunctions)
        
        # 更新模块工作量
        conn.execute("""
            UPDATE modules SET
                optimistic = ?,
                most_likely = ?,
                pessimistic = ?,
                expected = ?,
                updated_at = CURRENT_TIMESTAMP
            WHERE id = ?
        """, (total_optimistic, total_most_likely, total_pessimistic, total_expected, module_dict['id']))
        
        conn.commit()
        conn.close()
        
        return jsonify({
            'success': True,
            'message': f'汇算成功，已更新模块工作量为 {len(subfunctions)} 个子功能的总和',
            'data': {
                'subfunctions_count': len(subfunctions),
                'workload': {
                    'optimistic': round(total_optimistic, 1),
                    'most_likely': round(total_most_likely, 1),
                    'pessimistic': round(total_pessimistic, 1),
                    'expected': round(total_expected, 1)
                }
            }
        })
        
    except Exception as e:
        import traceback
        import logging
        logger = logging.getLogger(__name__)
        logger.error(f"汇算模块工作量失败: {str(e)}")
        logger.error(f"错误堆栈:\n{traceback.format_exc()}")
        return jsonify({
            'success': False,
            'message': f'汇算失败: {str(e)}'
        }), 500

@app.route('/api/module/<module_code>/adjust-subfunctions-workload', methods=['POST'])
def api_module_adjust_subfunctions_workload(module_code):
    """按比例调整模块下所有子功能工作量，使总和等于模块工作量"""
    try:
        data = request.get_json()
        
        if not data:
            return jsonify({
                'success': False,
                'message': '缺少请求数据'
            }), 400
        
        conn = get_db_connection()
        current_system_id = get_current_system_id()
        
        # 验证模块存在
        module = conn.execute("""
            SELECT id, optimistic, most_likely, pessimistic, expected
            FROM modules
            WHERE module_code = ? AND system_id = ?
        """, (module_code, current_system_id)).fetchone()
        
        if not module:
            conn.close()
            return jsonify({
                'success': False,
                'message': '模块不存在'
            }), 404
        
        module_dict = dict(module)
        target_optimistic = float(data.get('optimistic', module_dict.get('optimistic', 0)))
        target_most_likely = float(data.get('most_likely', module_dict.get('most_likely', 0)))
        target_pessimistic = float(data.get('pessimistic', module_dict.get('pessimistic', 0)))
        target_expected = float(data.get('expected', module_dict.get('expected', 0)))
        
        # 获取所有子功能
        subfunctions = conn.execute("""
            SELECT id, optimistic, most_likely, pessimistic, expected
            FROM sub_functions
            WHERE module_id = ? AND system_id = ?
            ORDER BY sort_order
        """, (module_dict['id'], current_system_id)).fetchall()
        
        if not subfunctions:
            conn.close()
            return jsonify({
                'success': False,
                'message': '该模块没有子功能'
            }), 400
        
        # 计算当前子功能总和
        total_optimistic = sum(float(dict(sf).get('optimistic', 0) or 0) for sf in subfunctions)
        total_most_likely = sum(float(dict(sf).get('most_likely', 0) or 0) for sf in subfunctions)
        total_pessimistic = sum(float(dict(sf).get('pessimistic', 0) or 0) for sf in subfunctions)
        total_expected = sum(float(dict(sf).get('expected', 0) or 0) for sf in subfunctions)
        
        # 计算比例系数
        ratio_optimistic = target_optimistic / total_optimistic if total_optimistic > 0 else 1.0
        ratio_most_likely = target_most_likely / total_most_likely if total_most_likely > 0 else 1.0
        ratio_pessimistic = target_pessimistic / total_pessimistic if total_pessimistic > 0 else 1.0
        ratio_expected = target_expected / total_expected if total_expected > 0 else 1.0
        
        # 批量更新子功能工作量
        updated_count = 0
        for sf in subfunctions:
            sf_dict = dict(sf)
            new_optimistic = round(float(sf_dict.get('optimistic', 0) or 0) * ratio_optimistic, 1)
            new_most_likely = round(float(sf_dict.get('most_likely', 0) or 0) * ratio_most_likely, 1)
            new_pessimistic = round(float(sf_dict.get('pessimistic', 0) or 0) * ratio_pessimistic, 1)
            new_expected = calculate_expected(new_optimistic, new_most_likely, new_pessimistic)
            
            conn.execute("""
                UPDATE sub_functions SET
                    optimistic = ?,
                    most_likely = ?,
                    pessimistic = ?,
                    expected = ?,
                    updated_at = CURRENT_TIMESTAMP
                WHERE id = ?
            """, (new_optimistic, new_most_likely, new_pessimistic, new_expected, sf_dict['id']))
            updated_count += 1
        
        # 更新模块工作量（确保与子功能总和一致）
        conn.execute("""
            UPDATE modules SET
                optimistic = ?,
                most_likely = ?,
                pessimistic = ?,
                expected = ?,
                updated_at = CURRENT_TIMESTAMP
            WHERE id = ?
        """, (target_optimistic, target_most_likely, target_pessimistic, target_expected, module_dict['id']))
        
        conn.commit()
        conn.close()
        
        return jsonify({
            'success': True,
            'message': f'已按比例调整 {updated_count} 个子功能的工作量，模块工作量已同步更新',
            'data': {
                'updated_count': updated_count,
                'module_workload': {
                    'optimistic': target_optimistic,
                    'most_likely': target_most_likely,
                    'pessimistic': target_pessimistic,
                    'expected': target_expected
                }
            }
        })
        
    except Exception as e:
        import traceback
        import logging
        logger = logging.getLogger(__name__)
        logger.error(f"按比例调整子功能工作量失败: {str(e)}")
        logger.error(f"错误堆栈:\n{traceback.format_exc()}")
        return jsonify({
            'success': False,
            'message': f'调整失败: {str(e)}'
        }), 500

@app.route('/api/llm/generate-subfunction', methods=['POST'])
def api_llm_generate_subfunction():
    """使用LLM生成子功能信息API"""
    try:
        data = request.get_json()
        
        if not data:
            return jsonify({
                'success': False,
                'message': '缺少请求数据'
            }), 400
        
        function_name = (data.get('function_name') or '').strip()
        if not function_name:
            return jsonify({
                'success': False,
                'message': '功能名称不能为空'
            }), 400
        
        module_context = (data.get('module_context') or '').strip()
        
        # 导入LLM服务
        try:
            from llm_service import generate_sub_function_info
        except ImportError:
            return jsonify({
                'success': False,
                'message': 'LLM服务模块未找到，请确保llm_service.py存在'
            }), 500
        
        # 调用LLM生成子功能信息
        try:
            result = generate_sub_function_info(function_name, module_context)
            
            # 计算期望值
            optimistic = float(result.get('optimistic', 0))
            most_likely = float(result.get('most_likely', 0))
            pessimistic = float(result.get('pessimistic', 0))
            result['expected'] = calculate_expected(optimistic, most_likely, pessimistic)
            
            return jsonify({
                'success': True,
                'data': result
            })
        except Exception as e:
            return jsonify({
                'success': False,
                'message': f'LLM生成失败: {str(e)}'
            }), 500
            
    except Exception as e:
        return jsonify({
            'success': False,
            'message': f'请求处理失败: {str(e)}'
        }), 500

@app.route('/llm/config', methods=['GET'])
def llm_config():
    """LLM配置页面"""
    # 新版本使用API进行配置管理，页面只负责渲染
    return render_template('llm_config.html')

@app.route('/api/llm/config', methods=['GET', 'POST'])
def api_llm_config():
    """LLM配置API"""
    try:
        from llm_service import get_llm_config, save_llm_config
        
        if request.method == 'GET':
            # 获取配置
            config = get_llm_config()
            # 隐藏API密钥
            api_key = config.get('api_key', '')
            if api_key and len(api_key) > 8:
                api_key_display = api_key[:4] + '****' + api_key[-4:]
            else:
                api_key_display = api_key
            
            return jsonify({
                'success': True,
                'config': {
                    'api_key': api_key_display,
                    'api_base': config.get('api_base', 'https://api.openai.com/v1'),
                    'model': config.get('model', 'gpt-3.5-turbo'),
                    'is_configured': bool(config.get('api_key'))
                }
            })
        else:
            # 保存配置
            data = request.get_json()
            if not data:
                return jsonify({
                    'success': False,
                    'message': '缺少请求数据'
                }), 400
            
            api_key = data.get('api_key', '').strip()
            api_base = data.get('api_base', 'https://api.openai.com/v1').strip()
            model = data.get('model', 'gpt-3.5-turbo').strip()
            
            if not api_key:
                return jsonify({
                    'success': False,
                    'message': 'API密钥不能为空'
                }), 400
            
            if save_llm_config(api_key, api_base, model):
                return jsonify({
                    'success': True,
                    'message': '配置保存成功'
                })
            else:
                return jsonify({
                    'success': False,
                    'message': '配置保存失败'
                }), 500
                
    except Exception as e:
        return jsonify({
            'success': False,
            'message': f'操作失败: {str(e)}'
        }), 500

@app.route('/api/llm/configs', methods=['GET'])
def api_llm_configs_list():
    """获取所有LLM配置列表"""
    try:
        from llm_config import get_all_configs, get_active_config
        
        configs = get_all_configs()
        active_config = get_active_config()
        active_config_id = active_config.get('id') if active_config else None
        
        # 隐藏API密钥
        configs_display = []
        for config in configs:
            api_key = config.get('api_key', '')
            api_key_display = ''
            if api_key and len(api_key) > 8:
                api_key_display = api_key[:4] + '****' + api_key[-4:]
            elif api_key:
                api_key_display = api_key
            
            configs_display.append({
                'id': config.get('id'),
                'name': config.get('name', '未命名配置'),
                'api_key': api_key_display,
                'api_base': config.get('api_base', 'https://api.openai.com/v1'),
                'model': config.get('model', 'gpt-3.5-turbo'),
                'is_active': config.get('id') == active_config_id
            })
        
        return jsonify({
            'success': True,
            'configs': configs_display,
            'active_config_id': active_config_id
        })
    except Exception as e:
        return jsonify({
            'success': False,
            'message': f'获取配置列表失败: {str(e)}'
        }), 500

@app.route('/api/llm/configs', methods=['POST'])
def api_llm_configs_add():
    """添加新的LLM配置"""
    try:
        from llm_config import add_config
        
        data = request.get_json()
        if not data:
            return jsonify({
                'success': False,
                'message': '缺少请求数据'
            }), 400
        
        name = data.get('name', '').strip()
        api_key = data.get('api_key', '').strip()
        api_base = data.get('api_base', 'https://api.openai.com/v1').strip()
        model = data.get('model', 'gpt-3.5-turbo').strip()
        set_as_active = data.get('set_as_active', False)
        
        if not name:
            return jsonify({
                'success': False,
                'message': '配置名称不能为空'
            }), 400
        
        if not api_key:
            return jsonify({
                'success': False,
                'message': 'API密钥不能为空'
            }), 400
        
        config_id = add_config(name, api_key, api_base, model, set_as_active)
        if config_id:
            return jsonify({
                'success': True,
                'message': '配置添加成功',
                'config_id': config_id
            })
        else:
            return jsonify({
                'success': False,
                'message': '配置添加失败，可能是配置名称重复'
            }), 400
    except Exception as e:
        return jsonify({
            'success': False,
            'message': f'添加配置失败: {str(e)}'
        }), 500

@app.route('/api/llm/configs/<config_id>', methods=['PUT'])
def api_llm_configs_update(config_id):
    """更新LLM配置"""
    try:
        from llm_config import update_config
        
        data = request.get_json()
        if not data:
            return jsonify({
                'success': False,
                'message': '缺少请求数据'
            }), 400
        
        name = data.get('name')
        api_key = data.get('api_key')
        api_base = data.get('api_base')
        model = data.get('model')
        
        # 如果API密钥是隐藏格式（包含****），说明用户没有重新输入，不更新
        if api_key and '****' in api_key:
            api_key = None
        
        if update_config(config_id, name=name, api_key=api_key, api_base=api_base, model=model):
            return jsonify({
                'success': True,
                'message': '配置更新成功'
            })
        else:
            return jsonify({
                'success': False,
                'message': '配置更新失败，可能是配置不存在或名称重复'
            }), 400
    except Exception as e:
        return jsonify({
            'success': False,
            'message': f'更新配置失败: {str(e)}'
        }), 500

@app.route('/api/llm/configs/<config_id>', methods=['DELETE'])
def api_llm_configs_delete(config_id):
    """删除LLM配置"""
    try:
        from llm_config import delete_config
        
        if delete_config(config_id):
            return jsonify({
                'success': True,
                'message': '配置删除成功'
            })
        else:
            return jsonify({
                'success': False,
                'message': '配置删除失败，可能是配置不存在'
            }), 400
    except Exception as e:
        return jsonify({
            'success': False,
            'message': f'删除配置失败: {str(e)}'
        }), 500

@app.route('/api/llm/configs/<config_id>/activate', methods=['POST'])
def api_llm_configs_activate(config_id):
    """激活指定的LLM配置"""
    try:
        from llm_config import set_active_config
        
        if set_active_config(config_id):
            return jsonify({
                'success': True,
                'message': '配置切换成功'
            })
        else:
            return jsonify({
                'success': False,
                'message': '配置切换失败，可能是配置不存在'
            }), 400
    except Exception as e:
        return jsonify({
            'success': False,
            'message': f'切换配置失败: {str(e)}'
        }), 500

@app.route('/module/<module_code>/workload-chat')
def module_workload_chat(module_code):
    """模块工作量评估聊天页面"""
    conn = get_db_connection()
    current_system_id = get_current_system_id()
    
    # 获取模块信息
    module = conn.execute("""
        SELECT m.*, c.name as category_name, c.code as category_code
        FROM modules m
        JOIN module_categories c ON m.category_id = c.id
        WHERE m.module_code = ? AND m.system_id = ?
    """, (module_code, current_system_id)).fetchone()
    
    if not module:
        flash('模块不存在', 'error')
        conn.close()
        return redirect(url_for('index'))
    
    # 将Row对象转换为字典
    module_dict = dict(module)
    
    # 获取子功能（用于上下文）
    sub_functions = conn.execute("""
        SELECT * FROM sub_functions
        WHERE module_id = ? AND system_id = ?
        ORDER BY sort_order
    """, (module_dict['id'], current_system_id)).fetchall()
    
    conn.close()
    
    return render_template('workload_chat.html',
                         target_type='module',
                         target_code=module_code,
                         target_name=module_dict['module_name'],
                         current_workload={
                             'optimistic': float(module_dict.get('optimistic', 0) or 0),
                             'most_likely': float(module_dict.get('most_likely', 0) or 0),
                             'pessimistic': float(module_dict.get('pessimistic', 0) or 0),
                             'expected': float(module_dict.get('expected', 0) or 0)
                         },
                         context_info={
                             'description': module_dict.get('description', ''),
                             'category': module_dict.get('category_name', ''),
                             'subfunctions_count': len(sub_functions)
                         })

@app.route('/subfunction/<int:subfunction_id>/workload-chat')
def subfunction_workload_chat(subfunction_id):
    """子功能工作量评估聊天页面"""
    conn = get_db_connection()
    current_system_id = get_current_system_id()
    
    # 获取子功能信息
    subfunction = conn.execute("""
        SELECT sf.*, m.module_code, m.module_name, m.description as module_description
        FROM sub_functions sf
        JOIN modules m ON sf.module_id = m.id
        WHERE sf.id = ? AND sf.system_id = ?
    """, (subfunction_id, current_system_id)).fetchone()
    
    if not subfunction:
        flash('子功能不存在', 'error')
        conn.close()
        return redirect(url_for('index'))
    
    subfunction_dict = dict(subfunction)
    module_code = subfunction_dict.get('module_code', '')
    conn.close()
    
    return render_template('workload_chat.html',
                         target_type='subfunction',
                         target_code=str(subfunction_id),
                         target_name=subfunction_dict['function_name'],
                         current_workload={
                             'optimistic': subfunction_dict.get('optimistic', 0),
                             'most_likely': subfunction_dict.get('most_likely', 0),
                             'pessimistic': subfunction_dict.get('pessimistic', 0),
                             'expected': subfunction_dict.get('expected', 0)
                         },
                         context_info={
                             'overview': subfunction_dict.get('overview', ''),
                             'work_content': subfunction_dict.get('work_content', ''),
                             'technical_points': subfunction_dict.get('technical_points', ''),
                             'risk_points': subfunction_dict.get('risk_points', ''),
                             'module_name': subfunction_dict.get('module_name', ''),
                             'module_description': subfunction_dict.get('module_description', ''),
                             'module_code': module_code
                         })

@app.route('/api/workload-chat', methods=['POST'])
def api_workload_chat():
    """工作量评估聊天API"""
    import logging
    logger = logging.getLogger(__name__)
    
    try:
        data = request.get_json()
        
        if not data:
            return jsonify({
                'success': False,
                'message': '缺少请求数据'
            }), 400
        
        target_type = data.get('target_type')  # 'module' or 'subfunction'
        target_code = data.get('target_code')
        user_message = data.get('message', '').strip()
        chat_history = data.get('chat_history', [])
        
        if not target_type or not target_code or not user_message:
            return jsonify({
                'success': False,
                'message': '缺少必要参数'
            }), 400
        
        conn = get_db_connection()
        current_system_id = get_current_system_id()
        
        # 获取目标信息和当前工作量
        if target_type == 'module':
            target = conn.execute("""
                SELECT m.*, c.name as category_name
                FROM modules m
                JOIN module_categories c ON m.category_id = c.id
                WHERE m.module_code = ? AND m.system_id = ?
            """, (target_code, current_system_id)).fetchone()
            
            if not target:
                conn.close()
                return jsonify({
                    'success': False,
                    'message': '模块不存在'
                }), 404
            
            target_dict = dict(target)
            context_info = {
                'description': target_dict.get('description', ''),
                'category': target_dict.get('category_name', '')
            }
            module_code = target_code
        else:  # subfunction
            target = conn.execute("""
                SELECT sf.*, m.module_code, m.module_name, m.description as module_description
                FROM sub_functions sf
                JOIN modules m ON sf.module_id = m.id
                WHERE sf.id = ? AND sf.system_id = ?
            """, (int(target_code), current_system_id)).fetchone()
            
            if not target:
                conn.close()
                return jsonify({
                    'success': False,
                    'message': '子功能不存在'
                }), 404
            
            target_dict = dict(target)
            context_info = {
                'overview': target_dict.get('overview', ''),
                'work_content': target_dict.get('work_content', ''),
                'technical_points': target_dict.get('technical_points', ''),
                'risk_points': target_dict.get('risk_points', ''),
                'module_name': target_dict.get('module_name', ''),
                'module_description': target_dict.get('module_description', '')
            }
            module_code = target_dict.get('module_code')
        
        current_workload = {
            'optimistic': float(target_dict.get('optimistic', 0) or 0),
            'most_likely': float(target_dict.get('most_likely', 0) or 0),
            'pessimistic': float(target_dict.get('pessimistic', 0) or 0),
            'expected': float(target_dict.get('expected', 0) or 0)
        }
        
        # 调用聊天API
        from llm_workload_chat import chat_about_workload
        
        result = chat_about_workload(
            target_type=target_type,
            target_name=target_dict.get('module_name' if target_type == 'module' else 'function_name', ''),
            current_workload=current_workload,
            context_info=context_info,
            chat_history=chat_history,
            user_message=user_message,
            system_id=current_system_id,
            module_code=module_code
        )
        
        conn.close()
        
        return jsonify({
            'success': True,
            'data': result
        })
        
    except Exception as e:
        import traceback
        logger.error(f"工作量评估聊天失败: {str(e)}")
        logger.error(f"错误堆栈:\n{traceback.format_exc()}")
        return jsonify({
            'success': False,
            'message': f'聊天失败: {str(e)}'
        }), 500

@app.route('/api/workload-justification', methods=['POST'])
def api_workload_justification():
    """生成工作量必要性说明API"""
    import logging
    logger = logging.getLogger(__name__)
    
    try:
        data = request.get_json()
        
        if not data:
            return jsonify({
                'success': False,
                'message': '缺少请求数据'
            }), 400
        
        target_type = data.get('target_type')
        target_code = data.get('target_code')
        
        if not target_type or not target_code:
            return jsonify({
                'success': False,
                'message': '缺少必要参数'
            }), 400
        
        conn = get_db_connection()
        current_system_id = get_current_system_id()
        
        # 获取目标信息和工作量
        if target_type == 'module':
            target = conn.execute("""
                SELECT m.*, c.name as category_name
                FROM modules m
                JOIN module_categories c ON m.category_id = c.id
                WHERE m.module_code = ? AND m.system_id = ?
            """, (target_code, current_system_id)).fetchone()
            
            if not target:
                conn.close()
                return jsonify({
                    'success': False,
                    'message': '模块不存在'
                }), 404
            
            target_dict = dict(target)
            context_info = {
                'description': target_dict.get('description', ''),
                'category': target_dict.get('category_name', '')
            }
            module_code = target_code
        else:  # subfunction
            target = conn.execute("""
                SELECT sf.*, m.module_code, m.module_name, m.description as module_description
                FROM sub_functions sf
                JOIN modules m ON sf.module_id = m.id
                WHERE sf.id = ? AND sf.system_id = ?
            """, (int(target_code), current_system_id)).fetchone()
            
            if not target:
                conn.close()
                return jsonify({
                    'success': False,
                    'message': '子功能不存在'
                }), 404
            
            target_dict = dict(target)
            context_info = {
                'overview': target_dict.get('overview', ''),
                'work_content': target_dict.get('work_content', ''),
                'technical_points': target_dict.get('technical_points', ''),
                'risk_points': target_dict.get('risk_points', ''),
                'module_name': target_dict.get('module_name', ''),
                'module_description': target_dict.get('module_description', '')
            }
            module_code = target_dict.get('module_code')
        
        workload = {
            'optimistic': float(target_dict.get('optimistic', 0) or 0),
            'most_likely': float(target_dict.get('most_likely', 0) or 0),
            'pessimistic': float(target_dict.get('pessimistic', 0) or 0),
            'expected': float(target_dict.get('expected', 0) or 0)
        }
        
        # 生成必要性说明
        from llm_workload_chat import generate_workload_justification
        
        justification = generate_workload_justification(
            target_type=target_type,
            target_name=target_dict.get('module_name' if target_type == 'module' else 'function_name', ''),
            workload=workload,
            context_info=context_info,
            system_id=current_system_id,
            module_code=module_code
        )
        
        conn.close()
        
        return jsonify({
            'success': True,
            'data': {
                'justification': justification
            }
        })
        
    except Exception as e:
        import traceback
        logger.error(f"生成工作量必要性说明失败: {str(e)}")
        logger.error(f"错误堆栈:\n{traceback.format_exc()}")
        return jsonify({
            'success': False,
            'message': f'生成失败: {str(e)}'
        }), 500

if __name__ == '__main__':
    # 确保数据库存在
    if not os.path.exists(DB_PATH):
        print("警告：数据库文件不存在，正在自动初始化...")
        try:
            from init_db import init_database
            init_database(DB_PATH)
            print("数据库初始化完成！")
        except Exception as e:
            print(f"数据库初始化失败: {e}")
            print("请手动运行: python init_db.py")
    else:
        # 检查是否需要迁移（检查systems表是否存在）
        try:
            conn = get_db_connection()
            cursor = conn.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='systems'")
            if not cursor.fetchone():
                conn.close()
                print("检测到数据库需要迁移，正在自动迁移...")
                try:
                    from migrate_add_systems import migrate_database
                    if migrate_database(DB_PATH):
                        print("数据库迁移完成！")
                    else:
                        print("数据库迁移失败，请手动运行: python migrate_add_systems.py")
                except Exception as e:
                    print(f"自动迁移失败: {e}")
                    print("请手动运行: python migrate_add_systems.py")
            else:
                # 检查 module_categories 表是否有 system_id 字段
                cursor = conn.execute("PRAGMA table_info(module_categories)")
                columns = [row[1] for row in cursor.fetchall()]
                if 'system_id' not in columns:
                    conn.close()
                    print("检测到 module_categories 表缺少 system_id 字段，正在修复...")
                    try:
                        from migrate_add_systems import migrate_database
                        if migrate_database(DB_PATH):
                            print("数据库修复完成！")
                        else:
                            print("数据库修复失败，请手动运行: python migrate_add_systems.py")
                    except Exception as e:
                        print(f"自动修复失败: {e}")
                        print("请手动运行: python migrate_add_systems.py")
                else:
                    conn.close()
        except Exception as e:
            print(f"检查数据库结构失败: {e}")
    
@app.route('/help')
def help_page():
    """系统帮助说明页面"""
    return render_template('help.html')

if __name__ == '__main__':
    app.run(debug=True, host='0.0.0.0', port=5000)

