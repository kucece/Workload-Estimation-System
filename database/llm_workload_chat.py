#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
LLM工作量评估聊天模块
支持多轮对话，反复评议论证工作量，达成共识
"""

import logging
import json
from typing import Dict, List, Optional

from llm_base import call_llm_api, parse_llm_json_response

logger = logging.getLogger(__name__)


def chat_about_workload(
    target_type: str,  # 'module' or 'subfunction'
    target_name: str,
    current_workload: Dict,
    context_info: Dict,
    chat_history: List[Dict],
    user_message: str,
    system_id: int = None,
    module_code: str = None
) -> Dict:
    """
    工作量评估聊天对话
    
    Args:
        target_type: 目标类型 ('module' 或 'subfunction')
        target_name: 目标名称
        current_workload: 当前工作量评估 {'optimistic': float, 'most_likely': float, 'pessimistic': float, 'expected': float}
        context_info: 上下文信息（模块描述、子功能信息等）
        chat_history: 聊天历史记录 [{'role': 'user'|'assistant', 'content': str}, ...]
        user_message: 用户当前消息
        system_id: 系统ID（可选）
        module_code: 模块代码（可选）
    
    Returns:
        包含AI回复和可能的工作量调整建议的字典
    """
    # 构建系统提示词
    system_prompt = f"""你是一个专业的软件开发工作量评估专家和顾问.你的任务是帮助用户评估和论证工作量,通过多轮对话达成共识.

当前评估目标: {target_name} ({target_type})

当前工作量评估:
- 乐观估计(O): {current_workload.get('optimistic', 0)} 人天
- 最可能估计(M): {current_workload.get('most_likely', 0)} 人天
- 悲观估计(P): {current_workload.get('pessimistic', 0)} 人天
- 期望值(E): {current_workload.get('expected', 0)} 人天

上下文信息:
{json.dumps(context_info, ensure_ascii=False, indent=2)}

你的职责:
1. 认真倾听用户的疑问和反馈
2. 提供专业的工作量评估理由和必要性说明
3. 如果用户提出合理的质疑,可以调整工作量评估
4. 通过多轮对话,帮助用户理解并接受工作量评估
5. 最终达成共识

回复格式要求:
- 如果用户询问工作量合理性,请提供详细的必要性说明和支撑理由
- 如果用户质疑工作量,请分析质疑点并给出回应
- 如果用户要求调整,请评估是否合理,如果合理则提供调整建议
- 如果达成共识,请明确确认

请以自然、专业、友好的对话方式回复,不要使用JSON格式,直接使用自然语言."""

    # 构建消息列表
    messages = [{"role": "system", "content": system_prompt}]
    
    # 添加聊天历史（最多保留最近10轮对话）
    recent_history = chat_history[-10:] if len(chat_history) > 10 else chat_history
    for msg in recent_history:
        messages.append({"role": msg.get('role', 'user'), "content": msg.get('content', '')})
    
    # 添加当前用户消息
    messages.append({"role": "user", "content": user_message})
    
    try:
        logger.info(f"开始工作量评估聊天对话 - 目标: {target_name}, 类型: {target_type}")
        response_data, log_id = call_llm_api(
            request_type='workload_chat',
            messages=messages,
            prompt=user_message,
            temperature=0.7,
            max_tokens=4000,
            request_id=f"workload_chat_{target_type}_{module_code or target_name[:20]}" if module_code or target_name else None,
            system_id=system_id,
            module_code=module_code
        )
        
        content = response_data['content']
        if content is None:
            raise Exception("LLM返回的内容为空")
        
        content = content.strip()
        
        # 尝试从回复中提取工作量调整建议（如果AI在回复中提到了新的工作量）
        adjusted_workload = None
        try:
            # 尝试查找类似 "乐观: X, 最可能: Y, 悲观: Z" 的模式
            import re
            # 匹配数字模式
            numbers = re.findall(r'[乐观|最可能|悲观|期望].*?(\d+\.?\d*)', content)
            if len(numbers) >= 3:
                # 尝试提取工作量数值
                workload_pattern = re.search(r'乐观[估计]?[：:]\s*(\d+\.?\d*).*?最可能[估计]?[：:]\s*(\d+\.?\d*).*?悲观[估计]?[：:]\s*(\d+\.?\d*)', content, re.IGNORECASE)
                if workload_pattern:
                    adjusted_workload = {
                        'optimistic': float(workload_pattern.group(1)),
                        'most_likely': float(workload_pattern.group(2)),
                        'pessimistic': float(workload_pattern.group(3))
                    }
        except Exception as e:
            logger.debug(f"未能从回复中提取工作量调整建议: {str(e)}")
        
        result = {
            'reply': content,
            'adjusted_workload': adjusted_workload
        }
        
        logger.info(f"工作量评估聊天回复生成成功")
        return result
        
    except Exception as e:
        error_msg = f"工作量评估聊天失败: {str(e)}"
        logger.error(error_msg, exc_info=True)
        raise Exception(error_msg)


def generate_workload_justification(
    target_type: str,
    target_name: str,
    workload: Dict,
    context_info: Dict,
    system_id: int = None,
    module_code: str = None
) -> str:
    """
    生成工作量评估的必要性说明和支撑理由
    
    Args:
        target_type: 目标类型 ('module' 或 'subfunction')
        target_name: 目标名称
        workload: 工作量评估
        context_info: 上下文信息
        system_id: 系统ID（可选）
        module_code: 模块代码（可选）
    
    Returns:
        必要性说明文本
    """
    prompt = f"""你是一个专业的软件开发工作量评估专家.请为以下工作量评估生成一份详细的必要性说明,用于说服用户接受这个评估.

评估目标: {target_name} ({target_type})

工作量评估:
- 乐观估计(O): {workload.get('optimistic', 0)} 人天
- 最可能估计(M): {workload.get('most_likely', 0)} 人天
- 悲观估计(P): {workload.get('pessimistic', 0)} 人天
- 期望值(E): {workload.get('expected', 0)} 人天

上下文信息:
{json.dumps(context_info, ensure_ascii=False, indent=2)}

请生成一份3-5句话的必要性说明,包括:
1. 业务价值和必要性
2. 技术复杂度和工作量来源
3. 潜在风险和应对措施
4. 工作量评估的合理性

要求:
- 语言专业、有说服力
- 具体、有依据
- 直接返回说明文本,不要使用JSON格式
- 不要包含"必要性说明"等标题

现在请生成说明:"""

    messages = [
        {"role": "system", "content": "你是一个专业的软件开发工作量评估专家,擅长生成有说服力的工作量评估说明.你总是直接返回自然语言文本."},
        {"role": "user", "content": prompt}
    ]

    try:
        logger.info(f"开始生成工作量必要性说明 - 目标: {target_name}")
        response_data, log_id = call_llm_api(
            request_type='workload_justification',
            messages=messages,
            prompt=prompt,
            temperature=0.7,
            max_tokens=2000,
            request_id=f"justification_{target_type}_{module_code or target_name[:20]}" if module_code or target_name else None,
            system_id=system_id,
            module_code=module_code
        )
        
        content = response_data['content']
        if content is None:
            raise Exception("LLM返回的内容为空")
        
        justification = content.strip()
        
        logger.info(f"工作量必要性说明生成成功")
        return justification
        
    except Exception as e:
        error_msg = f"生成工作量必要性说明失败: {str(e)}"
        logger.error(error_msg, exc_info=True)
        raise Exception(error_msg)

