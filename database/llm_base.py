#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
LLM基础模块
提供通用的LLM客户端初始化和JSON解析功能
"""

import json
import re
import logging
import time
from typing import Dict, Optional, List, Tuple

try:
    import openai
    OPENAI_AVAILABLE = True
except ImportError:
    OPENAI_AVAILABLE = False

from llm_config import get_llm_config
from llm_utils import try_fix_json, fix_json_chars
from llm_logger import log_llm_request, log_llm_response

logger = logging.getLogger(__name__)


def create_openai_client():
    """创建OpenAI客户端"""
    if not OPENAI_AVAILABLE:
        raise Exception("OpenAI库未安装,请运行: pip install openai")
    
    config = get_llm_config()
    api_key = config.get('api_key')
    api_base = config.get('api_base', 'https://api.openai.com/v1')
    model = config.get('model', 'gpt-3.5-turbo')
    
    if not api_key:
        raise Exception("未配置LLM API密钥,请在Web界面配置或设置环境变量OPENAI_API_KEY")
    
    if not api_base:
        api_base = 'https://api.openai.com/v1'
    if not model:
        model = 'gpt-3.5-turbo'
    
    client = openai.OpenAI(
        api_key=api_key,
        base_url=api_base
    )
    
    return client, model, api_base


def call_llm_api(
    request_type: str,
    messages: List[Dict],
    prompt: str,
    temperature: float = 0.7,
    max_tokens: int = 32000,
    request_id: str = None,
    system_id: int = None,
    module_code: str = None
) -> Tuple[Dict, Optional[int]]:
    """
    调用LLM API并记录日志
    
    Args:
        request_type: 请求类型 (module_info, sub_function, topology_sort)
        messages: 消息列表
        prompt: 完整的prompt文本
        temperature: 温度参数
        max_tokens: 最大token数
        request_id: 请求唯一标识（可选）
        system_id: 系统ID（可选）
        module_code: 模块代码（可选）
    
    Returns:
        (response_dict, log_id) 元组
        response_dict包含: content, response_id, model, usage等
        log_id是日志记录的ID
    """
    client, model, api_base = create_openai_client()
    
    logger.info(f"准备调用LLM API - 类型: {request_type}, 模型: {model}, API地址: {api_base}")
    logger.debug(f"请求参数 - temperature: {temperature}, max_tokens: {max_tokens}")
    
    # 记录请求（即使失败也不影响API调用）
    log_id = None
    try:
        log_id = log_llm_request(
            request_type=request_type,
            model=model,
            api_base=api_base,
            prompt=prompt,
            messages=messages,
            temperature=temperature,
            max_tokens=max_tokens,
            request_id=request_id,
            system_id=system_id,
            module_code=module_code
        )
        logger.debug(f"请求日志已记录，日志ID: {log_id}")
    except Exception as log_error:
        logger.warning(f"记录请求日志失败（不影响API调用）: {str(log_error)}")
    
    start_time = time.time()
    try:
        logger.info(f"开始发送LLM API请求 - 模型: {model}, prompt长度: {len(prompt)}")
        # 调用LLM API
        response = client.chat.completions.create(
            model=model,
            messages=messages,
            temperature=temperature,
            max_tokens=max_tokens
        )
        logger.info(f"LLM API请求已发送，等待响应...")
        
        duration_ms = int((time.time() - start_time) * 1000)
        
        logger.info(f"LLM API响应已收到，耗时: {duration_ms}ms")
        
        # 提取响应信息
        content = response.choices[0].message.content if response.choices else None
        response_id = getattr(response, 'id', None)
        response_model = getattr(response, 'model', None)
        usage = None
        if hasattr(response, 'usage') and response.usage:
            usage = {
                'prompt_tokens': getattr(response.usage, 'prompt_tokens', None),
                'completion_tokens': getattr(response.usage, 'completion_tokens', None),
                'total_tokens': getattr(response.usage, 'total_tokens', None)
            }
        
        logger.debug(f"响应内容长度: {len(content) if content else 0} 字符")
        logger.debug(f"响应ID: {response_id}, 模型: {response_model}")
        if usage:
            logger.debug(f"Token使用情况: {usage}")
        
        # 更新响应日志（即使失败也不影响返回结果）
        if log_id:
            try:
                log_llm_response(
                    log_id=log_id,
                    response_content=content,
                    response_id=response_id,
                    response_model=response_model,
                    response_usage=usage,
                    status='success',
                    duration_ms=duration_ms
                )
                logger.debug(f"响应日志已更新，日志ID: {log_id}")
            except Exception as log_error:
                logger.warning(f"更新响应日志失败（不影响结果返回）: {str(log_error)}")
        
        return {
            'content': content,
            'response_id': response_id,
            'model': response_model,
            'usage': usage
        }, log_id
        
    except Exception as e:
        duration_ms = int((time.time() - start_time) * 1000)
        error_msg = str(e)
        
        logger.error(f"LLM API调用失败: {error_msg}")
        logger.error(f"错误类型: {type(e).__name__}")
        import traceback
        logger.error(f"错误堆栈:\n{traceback.format_exc()}")
        
        # 记录错误（即使失败也不影响异常抛出）
        if log_id:
            try:
                log_llm_response(
                    log_id=log_id,
                    status='error',
                    error_message=error_msg,
                    duration_ms=duration_ms
                )
            except Exception as log_error:
                logger.warning(f"记录错误日志失败: {str(log_error)}")
        
        raise


def parse_llm_json_response(content: str, context: str = "") -> Dict:
    """解析LLM返回的JSON响应
    
    Args:
        content: LLM返回的原始内容
        context: 上下文信息，用于日志记录
    
    Returns:
        解析后的JSON字典
    """
    if content is None:
        raise Exception("LLM返回的内容为空")
    
    content = content.strip()
    logger.debug(f"开始解析JSON{context},内容前500字符: {content[:500]}")
    
    # 使用原始字符串，避免f-string中的转义问题
    json_pattern = r'\{.*\}'
    json_match = re.search(json_pattern, content, re.DOTALL)
    
    if json_match:
        json_str = json_match.group(0)
        logger.info(f"提取到JSON字符串{context},长度: {len(json_str)} 字符")
        logger.debug(f"提取的JSON字符串前500字符:\n{json_str[:500]}")
        
        # 修复全角字符
        json_str_fixed = fix_json_chars(json_str)
        if json_str_fixed != json_str:
            logger.warning("检测到全角字符,已自动转换为半角字符")
            logger.debug(f"修复后的JSON前500字符:\n{json_str_fixed[:500]}")
            json_str = json_str_fixed
        
        try:
            result = json.loads(json_str)
            logger.info(f"JSON解析成功{context}")
            return result
        except json.JSONDecodeError as e:
            logger.error(f"JSON解析失败{context}: {str(e)}")
            logger.error(f"错误位置: 行 {e.lineno}, 列 {e.colno}")
            logger.error(f"错误消息: {e.msg}")
            logger.error(f"JSON内容前2000字符:\n{json_str[:2000]}")
            logger.error(f"JSON内容完整长度: {len(json_str)} 字符")
            
            # 尝试找到错误位置附近的文本
            if e.pos is not None and e.pos < len(json_str):
                start = max(0, e.pos - 50)
                end = min(len(json_str), e.pos + 50)
                logger.error(f"错误位置附近的文本 (位置 {e.pos}):\n{json_str[start:end]}")
                logger.error(f"错误字符: {repr(json_str[e.pos]) if e.pos < len(json_str) else 'N/A'}")
            
            # 尝试修复JSON
            fixed_json = try_fix_json(json_str)
            if fixed_json:
                try:
                    result = json.loads(fixed_json)
                    logger.warning("JSON修复成功,继续处理")
                    return result
                except json.JSONDecodeError as fix_error:
                    logger.error(f"修复后的JSON仍然无效: {str(fix_error)}")
                    # 尝试截取到最后一个完整的对象
                    last_brace = json_str.rfind('}')
                    if last_brace > 0:
                        truncated = json_str[:last_brace + 1]
                        try:
                            result = json.loads(truncated)
                            logger.warning("通过截取JSON成功解析")
                            return result
                        except:
                            pass
            
            raise Exception(f"LLM返回的内容不是有效的JSON: {str(e)} (位置: 行{e.lineno}, 列{e.colno})")
    else:
        # 如果没找到JSON,尝试直接解析
        logger.warning("未找到JSON格式,尝试直接解析整个内容")
        try:
            result = json.loads(content)
            return result
        except json.JSONDecodeError as e:
            logger.error(f"直接解析JSON失败: {str(e)}")
            logger.error(f"原始内容: {content[:1000]}")
            raise Exception(f"LLM返回的内容不是有效的JSON: {str(e)}")

