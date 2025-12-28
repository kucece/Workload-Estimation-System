#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
LLM子功能信息生成器
负责生成单个子功能的详细信息
"""

import logging
from typing import Dict

from llm_base import call_llm_api, parse_llm_json_response
from llm_utils import try_fix_json

logger = logging.getLogger(__name__)


def generate_sub_function_info(function_name: str, module_context: str = "") -> Dict:
    """
    使用LLM生成单个子功能信息
    
    Args:
        function_name: 子功能名称
        module_context: 模块上下文信息(可选)
    
    Returns:
        包含子功能信息的字典
    """
    client, model = create_openai_client()
    
    logger.info(f"开始生成子功能信息 - 功能名称: {function_name}")
    from llm_config import get_llm_config
    config = get_llm_config()
    api_key = config.get('api_key')
    logger.debug(f"配置信息 - API地址: {config.get('api_base')}, 模型: {model}, API密钥: {'已设置' if api_key else '未设置'}")
    
    # 构建提示词
    prompt = f"""你是一个专业的软件开发工作量评估专家.请根据以下信息,生成一个子功能的详细工作量评估信息.

子功能名称: {function_name}
模块上下文: {module_context if module_context else "(未提供)"}

请生成以下信息,并以JSON格式返回

{{
    "function_name": "子功能名称",
    "function_code": "功能代码(可选)",
    "overview": "功能概述(2-3句话)",
    "work_content": "具体工作内容(列表形式,每项一行,以"- "开头)",
    "technical_points": "技术要点(列表形式,每项一行,以"- "开头)",
    "risk_points": "风险点(列表形式,每项一行,以"- "开头)",
    "optimistic": 乐观估计的人天数(数字),
    "most_likely": 最可能的人天数(数字),
    "pessimistic": 悲观估计的人天数(数字)
}}

要求:
1. 工作量估算要合理,考虑实际开发复杂度
2. 乐观估计,最可能估计,悲观估计要符合三点估计法的逻辑(乐观<最可能<悲观)
3. 工作内容,技术要点,风险点要具体,专业
4. 只返回JSON,不要包含其他文字说明

现在请生成JSON："""

    try:
        logger.info(f"正在调用LLM API - 模型: {model}, prompt长度: {len(prompt)}")
        
        # 调用LLM API
        response = client.chat.completions.create(
            model=model,
            messages=[
                {"role": "system", "content": "你是一个专业的软件开发工作量评估专家,擅长将需求转化为详细的工作量评估信息.你总是以JSON格式返回结果."},
                {"role": "user", "content": prompt}
            ],
            temperature=0.7,
            max_tokens=32000
        )
        
        logger.debug(f"API调用成功 - 响应ID: {response.id if hasattr(response, 'id') else 'N/A'}")
        
        # 检查响应结果
        if not hasattr(response, 'choices') or not response.choices:
            error_msg = f"API响应格式异常: 缺少choices字段.响应对象: {response}"
            logger.error(error_msg)
            raise Exception(error_msg)
        
        if not response.choices[0]:
            error_msg = "API响应格式异常: choices数组为空"
            logger.error(error_msg)
            raise Exception(error_msg)
        
        if not hasattr(response.choices[0], 'message'):
            error_msg = f"API响应格式异常: choices[0]缺少message字段"
            logger.error(error_msg)
            raise Exception(error_msg)
        
        # 提取响应内容
        message = response.choices[0].message
        content = message.content if hasattr(message, 'content') else None
        
        logger.debug(f"响应内容类型: {type(content)}, 长度: {len(content) if content else 0}")
        
        if content is None:
            error_msg = f"LLM返回的内容为空.响应详情: id={getattr(response, 'id', 'N/A')}, model={getattr(response, 'model', 'N/A')}, choices数量={len(response.choices)}"
            logger.error(error_msg)
            logger.debug(f"完整响应对象: {response}")
            logger.debug(f"Message对象: {message}")
            logger.debug(f"Message对象属性: {dir(message)}")
            raise Exception("LLM返回的内容为空,请检查API配置和网络连接")
        
        if not content.strip():
            error_msg = "LLM返回的内容为空字符串"
            logger.error(error_msg)
            raise Exception(error_msg)
        
        content = content.strip()
        logger.info(f"成功获取LLM响应,内容长度: {len(content)}")
        
        # 解析JSON
        result = parse_llm_json_response(content, " - 子功能信息生成")
        
        logger.debug(f"JSON解析成功,结果类型: {type(result)}")
        
        # 确保所有必需字段存在,并处理数组格式的字符串
        result.setdefault('function_name', function_name)
        result.setdefault('function_code', '')
        result.setdefault('overview', '')
        
        # 处理work_content:如果是数组,转换为字符串
        work_content = result.get('work_content', '')
        if isinstance(work_content, list):
            result['work_content'] = '\n'.join([str(item) for item in work_content])
            logger.debug("work_content从数组转换为字符串")
        else:
            result.setdefault('work_content', '')
        
        # 处理technical_points:如果是数组,转换为字符串
        technical_points = result.get('technical_points', '')
        if isinstance(technical_points, list):
            result['technical_points'] = '\n'.join([str(item) for item in technical_points])
            logger.debug("technical_points从数组转换为字符串")
        else:
            result.setdefault('technical_points', '')
        
        # 处理risk_points:如果是数组,转换为字符串
        risk_points = result.get('risk_points', '')
        if isinstance(risk_points, list):
            result['risk_points'] = '\n'.join([str(item) for item in risk_points])
            logger.debug("risk_points从数组转换为字符串")
        else:
            result.setdefault('risk_points', '')
        
        result.setdefault('optimistic', 0)
        result.setdefault('most_likely', 0)
        result.setdefault('pessimistic', 0)
        
        logger.info("子功能信息生成成功")
        return result
        
    except Exception as e:
        error_msg = f"调用LLM API失败: {str(e)}"
        logger.error(error_msg, exc_info=True)
        raise Exception(error_msg)

