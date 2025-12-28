#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
LLM工作量重估模块
用于重新评估模块或子功能的工作量
"""

import logging
from typing import Dict, Optional

from llm_base import call_llm_api, parse_llm_json_response

logger = logging.getLogger(__name__)


def reestimate_module_workload(
    module_name: str,
    module_description: str,
    current_optimistic: float,
    current_most_likely: float,
    current_pessimistic: float,
    current_expected: float,
    additional_info: str = "",
    background_info: str = "",
    system_id: int = None,
    module_code: str = None
) -> Dict:
    """
    使用LLM重新评估模块工作量
    
    Args:
        module_name: 模块名称
        module_description: 模块描述
        current_optimistic: 当前乐观估计
        current_most_likely: 当前最可能估计
        current_pessimistic: 当前悲观估计
        current_expected: 当前期望值
        additional_info: 用户补充描述（可选）
        background_info: 背景信息（可选）
        system_id: 系统ID（可选）
        module_code: 模块代码（可选）
    
    Returns:
        包含重新评估的工作量信息的字典
    """
    # 构建提示词
    prompt = f"""你是一个专业的软件开发工作量评估专家.请根据以下模块信息,重新评估该模块的工作量.

模块名称: {module_name}
模块描述: {module_description if module_description else "(未提供)"}

当前工作量评估:
- 乐观估计(O): {current_optimistic} 人天
- 最可能估计(M): {current_most_likely} 人天
- 悲观估计(P): {current_pessimistic} 人天
- 期望值(E): {current_expected} 人天

{f"用户补充描述: {additional_info}" if additional_info else ""}
{f"背景信息: {background_info}" if background_info else ""}

请仔细分析以上信息,特别是用户提供的补充描述和背景信息,重新评估该模块的工作量,并以JSON格式返回:

{{
    "optimistic": 重新评估的乐观估计人天数(数字),
    "most_likely": 重新评估的最可能估计人天数(数字),
    "pessimistic": 重新评估的悲观估计人天数(数字),
    "reasoning": "重估理由和说明(2-3句话,说明为什么调整工作量)",
    "necessity_justification": "必要性说明(3-5句话,说明为什么需要这个工作量,包括业务价值、技术复杂度、风险因素等,用于说服用户)"
}}

要求:
1. 如果用户提供了补充描述或背景信息,必须充分考虑这些信息对工作量的影响
2. 工作量估算要合理,考虑实际开发复杂度
3. 乐观估计,最可能估计,悲观估计要符合三点估计法的逻辑(乐观 < 最可能 < 悲观)
4. 如果补充信息表明工作量应该增加,则相应调整;如果表明工作量可以减少,也要相应调整
5. 在reasoning中说明调整的依据
6. 只返回JSON,不要包含其他文字说明

现在请生成JSON:"""

    messages = [
        {"role": "system", "content": "你是一个专业的软件开发工作量评估专家,擅长根据补充信息重新评估工作量.你总是以JSON格式返回结果."},
        {"role": "user", "content": prompt}
    ]

    try:
        logger.info(f"开始调用LLM重新评估模块工作量 - 模块: {module_name}")
        response_data, log_id = call_llm_api(
            request_type='module_workload_reestimate',
            messages=messages,
            prompt=prompt,
            temperature=0.5,
            max_tokens=2000,
            request_id=f"reestimate_module_{module_code or module_name[:20]}" if module_code or module_name else None,
            system_id=system_id,
            module_code=module_code
        )
        
        content = response_data['content']
        if content is None:
            raise Exception("LLM返回的内容为空")
        
        content = content.strip()
        logger.debug(f"开始解析JSON,内容前100字符: {content[:100]}")
        
        # 解析JSON
        result = parse_llm_json_response(content, " - 模块工作量重估")
        
        # 更新日志中的解析结果
        if log_id:
            from llm_logger import log_llm_response
            log_llm_response(
                log_id=log_id,
                response_parsed=result
            )
        
        # 验证结果
        if 'optimistic' not in result or 'most_likely' not in result or 'pessimistic' not in result:
            raise ValueError("LLM返回的JSON缺少必需的工作量字段")
        
        # 确保数值有效
        result['optimistic'] = float(result.get('optimistic', 0))
        result['most_likely'] = float(result.get('most_likely', 0))
        result['pessimistic'] = float(result.get('pessimistic', 0))
        result.setdefault('reasoning', 'AI已根据提供的信息重新评估工作量')
        
        logger.info(f"模块工作量重估成功 - 乐观: {result['optimistic']}, 最可能: {result['most_likely']}, 悲观: {result['pessimistic']}")
        return result
        
    except Exception as e:
        error_msg = f"调用LLM API失败: {str(e)}"
        logger.error(error_msg, exc_info=True)
        raise Exception(error_msg)


def reestimate_subfunction_workload(
    function_name: str,
    function_overview: str,
    work_content: str,
    technical_points: str,
    risk_points: str,
    current_optimistic: float,
    current_most_likely: float,
    current_pessimistic: float,
    current_expected: float,
    module_context: str = "",
    additional_info: str = "",
    background_info: str = "",
    system_id: int = None,
    module_code: str = None
) -> Dict:
    """
    使用LLM重新评估子功能工作量
    
    Args:
        function_name: 子功能名称
        function_overview: 功能概述
        work_content: 工作内容
        technical_points: 技术要点
        risk_points: 风险点
        current_optimistic: 当前乐观估计
        current_most_likely: 当前最可能估计
        current_pessimistic: 当前悲观估计
        current_expected: 当前期望值
        module_context: 模块上下文（可选）
        additional_info: 用户补充描述（可选）
        background_info: 背景信息（可选）
        system_id: 系统ID（可选）
        module_code: 模块代码（可选）
    
    Returns:
        包含重新评估的工作量信息的字典
    """
    # 构建提示词
    prompt = f"""你是一个专业的软件开发工作量评估专家.请根据以下子功能信息,重新评估该子功能的工作量.

子功能名称: {function_name}
{f"模块上下文: {module_context}" if module_context else ""}
功能概述: {function_overview if function_overview else "(未提供)"}
工作内容: {work_content if work_content else "(未提供)"}
技术要点: {technical_points if technical_points else "(未提供)"}
风险点: {risk_points if risk_points else "(未提供)"}

当前工作量评估:
- 乐观估计(O): {current_optimistic} 人天
- 最可能估计(M): {current_most_likely} 人天
- 悲观估计(P): {current_pessimistic} 人天
- 期望值(E): {current_expected} 人天

{f"用户补充描述: {additional_info}" if additional_info else ""}
{f"背景信息: {background_info}" if background_info else ""}

请仔细分析以上信息,特别是用户提供的补充描述和背景信息,重新评估该子功能的工作量,并以JSON格式返回:

{{
    "optimistic": 重新评估的乐观估计人天数(数字),
    "most_likely": 重新评估的最可能估计人天数(数字),
    "pessimistic": 重新评估的悲观估计人天数(数字),
    "reasoning": "重估理由和说明(2-3句话,说明为什么调整工作量)",
    "necessity_justification": "必要性说明(3-5句话,说明为什么需要这个工作量,包括功能价值、技术复杂度、风险因素等,用于说服用户)"
}}

要求:
1. 如果用户提供了补充描述或背景信息,必须充分考虑这些信息对工作量的影响
2. 工作量估算要合理,考虑实际开发复杂度
3. 乐观估计,最可能估计,悲观估计要符合三点估计法的逻辑(乐观 < 最可能 < 悲观)
4. 如果补充信息表明工作量应该增加,则相应调整;如果表明工作量可以减少,也要相应调整
5. 在reasoning中说明调整的依据
6. 只返回JSON,不要包含其他文字说明

现在请生成JSON:"""

    messages = [
        {"role": "system", "content": "你是一个专业的软件开发工作量评估专家,擅长根据补充信息重新评估工作量.你总是以JSON格式返回结果."},
        {"role": "user", "content": prompt}
    ]

    try:
        logger.info(f"开始调用LLM重新评估子功能工作量 - 功能: {function_name}")
        response_data, log_id = call_llm_api(
            request_type='subfunction_workload_reestimate',
            messages=messages,
            prompt=prompt,
            temperature=0.7,
            max_tokens=5000,
            request_id=f"reestimate_subfunc_{function_name[:20]}" if function_name else None,
            system_id=system_id,
            module_code=module_code
        )
        
        content = response_data['content']
        if content is None:
            raise Exception("LLM返回的内容为空")
        
        content = content.strip()
        logger.debug(f"开始解析JSON,内容前100字符: {content[:100]}")
        
        # 解析JSON
        result = parse_llm_json_response(content, " - 子功能工作量重估")
        
        # 更新日志中的解析结果
        if log_id:
            from llm_logger import log_llm_response
            log_llm_response(
                log_id=log_id,
                response_parsed=result
            )
        
        # 验证结果
        if 'optimistic' not in result or 'most_likely' not in result or 'pessimistic' not in result:
            raise ValueError("LLM返回的JSON缺少必需的工作量字段")
        
        # 确保数值有效
        result['optimistic'] = float(result.get('optimistic', 0))
        result['most_likely'] = float(result.get('most_likely', 0))
        result['pessimistic'] = float(result.get('pessimistic', 0))
        result.setdefault('reasoning', 'AI已根据提供的信息重新评估工作量')
        
        logger.info(f"子功能工作量重估成功 - 乐观: {result['optimistic']}, 最可能: {result['most_likely']}, 悲观: {result['pessimistic']}")
        return result
        
    except Exception as e:
        error_msg = f"调用LLM API失败: {str(e)}"
        logger.error(error_msg, exc_info=True)
        raise Exception(error_msg)

