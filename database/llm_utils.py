#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
LLM工具函数模块
提供JSON修复、字符转换等工具函数
"""

import logging
from typing import Optional

logger = logging.getLogger(__name__)


def try_fix_json(json_str: str) -> Optional[str]:
    """尝试修复常见的JSON格式错误"""
    try:
        logger.debug("尝试修复JSON格式错误")
        
        # 统计开括号和闭括号
        open_braces = json_str.count('{')
        close_braces = json_str.count('}')
        open_brackets = json_str.count('[')
        close_brackets = json_str.count(']')
        
        logger.debug(f"括号统计 - 对象: {open_braces}/{close_braces}, 数组: {open_brackets}/{close_brackets}")
        
        fixed = json_str
        
        # 如果数组未闭合,尝试闭合
        if open_brackets > close_brackets:
            missing = open_brackets - close_brackets
            fixed += ']' * missing
            logger.debug(f"修复未闭合的数组,添加 {missing} 个 ']'")
        
        # 如果对象未闭合,尝试闭合
        if open_braces > close_braces:
            missing = open_braces - close_braces
            fixed += '}' * missing
            logger.debug(f"修复未闭合的对象,添加 {missing} 个 '}}'")
        
        # 尝试修复常见的JSON错误:未闭合的字符串,缺少引号等
        # 查找可能的问题位置并尝试修复
        
        return fixed
    except Exception as e:
        logger.error(f"JSON修复函数出错: {str(e)}")
        return None


def fix_json_chars(text: str) -> str:
    """修复JSON中的全角字符"""
    # 全角括号转半角
    text = text.replace('（', '(').replace('）', ')')
    # 全角逗号转半角
    text = text.replace('，', ',')
    # 全角冒号转半角
    text = text.replace('：', ':')
    # 全角分号转半角
    text = text.replace('；', ';')
    return text

