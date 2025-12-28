#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
LLM日志记录模块
负责记录所有LLM API请求和响应，用于追溯和调试
"""

import json
import os
import sqlite3
from datetime import datetime
from typing import Dict, Optional, List
import logging

logger = logging.getLogger(__name__)

# 数据库路径
DB_PATH = os.path.join(os.path.dirname(__file__), 'workload_estimation.db')


def get_db_connection():
    """获取数据库连接"""
    if not os.path.exists(DB_PATH):
        logger.warning(f"数据库文件不存在: {DB_PATH}")
        return None
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_llm_logs_table():
    """初始化LLM日志表"""
    conn = get_db_connection()
    if not conn:
        return False
    
    try:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS llm_logs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                request_type TEXT NOT NULL,
                request_id TEXT,
                model TEXT,
                api_base TEXT,
                request_prompt TEXT,
                request_messages TEXT,
                request_temperature REAL,
                request_max_tokens INTEGER,
                response_content TEXT,
                response_parsed TEXT,
                response_id TEXT,
                response_model TEXT,
                response_usage TEXT,
                status TEXT DEFAULT 'success',
                error_message TEXT,
                duration_ms INTEGER,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                system_id INTEGER,
                module_code TEXT,
                FOREIGN KEY (system_id) REFERENCES systems(id)
            )
        """)
        
        # 创建索引
        conn.execute("CREATE INDEX IF NOT EXISTS idx_llm_logs_request_type ON llm_logs(request_type)")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_llm_logs_created_at ON llm_logs(created_at)")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_llm_logs_system_id ON llm_logs(system_id)")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_llm_logs_status ON llm_logs(status)")
        conn.commit()
        logger.info("LLM日志表初始化成功")
        return True
    except Exception as e:
        logger.error(f"初始化LLM日志表失败: {str(e)}")
        conn.rollback()
        return False
    finally:
        conn.close()


def log_llm_request(
    request_type: str,
    model: str,
    api_base: str,
    prompt: str,
    messages: List[Dict],
    temperature: float = None,
    max_tokens: int = None,
    request_id: str = None,
    system_id: int = None,
    module_code: str = None
) -> Optional[int]:
    """记录LLM请求
    
    Returns:
        日志ID，如果记录失败返回None
    """
    conn = get_db_connection()
    if not conn:
        return None
    
    try:
        messages_json = json.dumps(messages, ensure_ascii=False, indent=2)
        
        cursor = conn.execute("""
            INSERT INTO llm_logs (
                request_type, request_id, model, api_base,
                request_prompt, request_messages,
                request_temperature, request_max_tokens,
                system_id, module_code, status
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'pending')
        """, (
            request_type, request_id, model, api_base,
            prompt, messages_json,
            temperature, max_tokens,
            system_id, module_code
        ))
        
        log_id = cursor.lastrowid
        conn.commit()
        logger.debug(f"LLM请求已记录，日志ID: {log_id}")
        return log_id
    except Exception as e:
        logger.error(f"记录LLM请求失败: {str(e)}")
        conn.rollback()
        return None
    finally:
        conn.close()


def log_llm_response(
    log_id: int,
    response_content: str = None,
    response_parsed: Dict = None,
    response_id: str = None,
    response_model: str = None,
    response_usage: Dict = None,
    status: str = 'success',
    error_message: str = None,
    duration_ms: int = None
):
    """更新LLM响应信息"""
    conn = get_db_connection()
    if not conn:
        return
    
    try:
        response_parsed_json = json.dumps(response_parsed, ensure_ascii=False, indent=2) if response_parsed else None
        response_usage_json = json.dumps(response_usage, ensure_ascii=False) if response_usage else None
        
        conn.execute("""
            UPDATE llm_logs SET
                response_content = ?,
                response_parsed = ?,
                response_id = ?,
                response_model = ?,
                response_usage = ?,
                status = ?,
                error_message = ?,
                duration_ms = ?
            WHERE id = ?
        """, (
            response_content, response_parsed_json,
            response_id, response_model, response_usage_json,
            status, error_message, duration_ms,
            log_id
        ))
        
        conn.commit()
        logger.debug(f"LLM响应已更新，日志ID: {log_id}")
    except Exception as e:
        logger.error(f"更新LLM响应失败: {str(e)}")
        conn.rollback()
    finally:
        conn.close()


def get_llm_logs(
    request_type: str = None,
    system_id: int = None,
    module_code: str = None,
    status: str = None,
    limit: int = 100,
    offset: int = 0
) -> List[Dict]:
    """获取LLM日志列表"""
    conn = get_db_connection()
    if not conn:
        return []
    
    try:
        conditions = []
        params = []
        
        if request_type:
            conditions.append("request_type = ?")
            params.append(request_type)
        if system_id:
            conditions.append("system_id = ?")
            params.append(system_id)
        if module_code:
            conditions.append("module_code = ?")
            params.append(module_code)
        if status:
            conditions.append("status = ?")
            params.append(status)
        
        where_clause = "WHERE " + " AND ".join(conditions) if conditions else ""
        
        params.extend([limit, offset])
        
        rows = conn.execute(f"""
            SELECT 
                id, request_type, request_id, model, api_base,
                request_prompt, request_messages,
                request_temperature, request_max_tokens,
                response_content, response_parsed,
                response_id, response_model, response_usage,
                status, error_message, duration_ms,
                created_at, system_id, module_code
            FROM llm_logs
            {where_clause}
            ORDER BY created_at DESC
            LIMIT ? OFFSET ?
        """, params).fetchall()
        
        logs = []
        for row in rows:
            log = dict(row)
            # 解析JSON字段
            if log['request_messages']:
                try:
                    log['request_messages'] = json.loads(log['request_messages'])
                except:
                    pass
            if log['response_parsed']:
                try:
                    log['response_parsed'] = json.loads(log['response_parsed'])
                except:
                    pass
            if log['response_usage']:
                try:
                    log['response_usage'] = json.loads(log['response_usage'])
                except:
                    pass
            logs.append(log)
        
        return logs
    except Exception as e:
        logger.error(f"获取LLM日志失败: {str(e)}")
        return []
    finally:
        conn.close()


def get_llm_log_by_id(log_id: int) -> Optional[Dict]:
    """根据ID获取单条日志"""
    conn = get_db_connection()
    if not conn:
        return None
    
    try:
        row = conn.execute("""
            SELECT 
                id, request_type, request_id, model, api_base,
                request_prompt, request_messages,
                request_temperature, request_max_tokens,
                response_content, response_parsed,
                response_id, response_model, response_usage,
                status, error_message, duration_ms,
                created_at, system_id, module_code
            FROM llm_logs
            WHERE id = ?
        """, (log_id,)).fetchone()
        
        if not row:
            return None
        
        log = dict(row)
        # 解析JSON字段
        if log['request_messages']:
            try:
                log['request_messages'] = json.loads(log['request_messages'])
            except:
                pass
        if log['response_parsed']:
            try:
                log['response_parsed'] = json.loads(log['response_parsed'])
            except:
                pass
        if log['response_usage']:
            try:
                log['response_usage'] = json.loads(log['response_usage'])
            except:
                pass
        
        return log
    except Exception as e:
        logger.error(f"获取LLM日志失败: {str(e)}")
        return None
    finally:
        conn.close()


def get_llm_logs_stats() -> Dict:
    """获取LLM日志统计信息"""
    conn = get_db_connection()
    if not conn:
        return {}
    
    try:
        stats = {}
        
        # 总请求数
        total = conn.execute("SELECT COUNT(*) as count FROM llm_logs").fetchone()
        stats['total'] = total['count'] if total else 0
        
        # 按类型统计
        by_type = conn.execute("""
            SELECT request_type, COUNT(*) as count, 
                   SUM(CASE WHEN status = 'success' THEN 1 ELSE 0 END) as success_count,
                   SUM(CASE WHEN status = 'error' THEN 1 ELSE 0 END) as error_count
            FROM llm_logs
            GROUP BY request_type
        """).fetchall()
        stats['by_type'] = {row['request_type']: dict(row) for row in by_type}
        
        # 按状态统计
        by_status = conn.execute("""
            SELECT status, COUNT(*) as count
            FROM llm_logs
            GROUP BY status
        """).fetchall()
        stats['by_status'] = {row['status']: row['count'] for row in by_status}
        
        # 最近24小时请求数
        recent_24h = conn.execute("""
            SELECT COUNT(*) as count
            FROM llm_logs
            WHERE created_at >= datetime('now', '-24 hours')
        """).fetchone()
        stats['recent_24h'] = recent_24h['count'] if recent_24h else 0
        
        # 平均响应时间
        avg_duration = conn.execute("""
            SELECT AVG(duration_ms) as avg_duration
            FROM llm_logs
            WHERE duration_ms IS NOT NULL AND status = 'success'
        """).fetchone()
        stats['avg_duration_ms'] = round(avg_duration['avg_duration'], 2) if avg_duration and avg_duration['avg_duration'] else None
        
        return stats
    except Exception as e:
        logger.error(f"获取LLM日志统计失败: {str(e)}")
        return {}
    finally:
        conn.close()


# 初始化表（如果不存在）
try:
    init_llm_logs_table()
except Exception as e:
    logger.warning(f"初始化LLM日志表时出错: {str(e)}")

