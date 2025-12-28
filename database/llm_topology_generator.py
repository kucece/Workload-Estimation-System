#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
LLM拓扑排序生成器
负责生成模块拓扑排序建议
"""

import logging
from typing import Dict, List

from llm_base import call_llm_api, parse_llm_json_response

logger = logging.getLogger(__name__)


def generate_topology_sort(modules_info: List[Dict], system_id: int = None) -> Dict:
    """
    使用LLM生成拓扑排序建议
    
    Args:
        modules_info: 模块信息列表,每个模块包含:
            - module_code: 模块代码
            - module_name: 模块名称
            - description: 模块描述
            - category: 分类
            - priority: 优先级 (P0/P1/P2)
            - expected: 期望工作量
            - current_sort_order: 当前排序
            - depends_on: 依赖的模块名称列表
        system_id: 系统ID（可选，用于日志记录）
    
    Returns:
        包含排序结果和分析说明的字典
    """
    # 构建模块信息文本
    modules_text = "模块列表:\n"
    for idx, module in enumerate(modules_info, 1):
        modules_text += f"{idx}. {module['module_name']} ({module['module_code']})\n"
        modules_text += f"   分类: {module['category']}\n"
        modules_text += f"   优先级: {module['priority']}\n"
        modules_text += f"   工作量: {module['expected']} 人天\n"
        if module['description']:
            modules_text += f"   描述: {module['description']}\n"
        if module['depends_on']:
            modules_text += f"   依赖: {', '.join(module['depends_on'])}\n"
        modules_text += f"   当前排序: {module['current_sort_order']}\n"
        modules_text += "\n"
    
    # 构建提示词
    prompt = f"""你是一个专业的软件开发项目管理专家,擅长分析模块间的依赖关系并确定最优的开发顺序.

请分析以下模块信息,考虑以下因素:
1. 模块间的依赖关系(必须先完成被依赖的模块)
2. 模块的优先级(P0 > P1 > P2)
3. 模块的工作量(合理分配开发资源)
4. 模块的分类(同类模块可以集中开发)
5. 业务逻辑的连贯性

{modules_text}

请为这些模块生成一个合理的拓扑排序,确保:
- 被依赖的模块排在依赖它的模块之前
- 高优先级模块优先
- 工作量分布合理
- 同类模块尽量集中

请以JSON格式返回结果:
{{
    "reasoning": "排序理由和分析说明(2-3句话)",
    "sorted_modules": [
        {{
            "module_code": "模块代码",
            "module_name": "模块名称",
            "new_sort_order": 新的排序号(从1开始,整数),
            "original_sort_order": 原始排序号,
            "category": "分类",
            "priority": "优先级",
            "expected": 工作量
        }}
    ]
}}

要求:
1. 所有模块都必须包含在sorted_modules中
2. new_sort_order必须从1开始,连续递增,不重复
3. 必须严格遵守依赖关系(被依赖的模块排序号必须小于依赖它的模块)
4. 在满足依赖关系的前提下,优先考虑优先级
5. 只返回JSON,不要包含其他文字说明

现在请生成JSON:"""

    messages = [
        {"role": "system", "content": "你是一个专业的软件开发项目管理专家,擅长分析模块间的依赖关系并确定最优的开发顺序.你总是以JSON格式返回结果."},
        {"role": "user", "content": prompt}
    ]

    try:
        # 调用LLM API（自动记录日志）
        logger.info("开始调用LLM API生成拓扑排序")
        response_data, log_id = call_llm_api(
            request_type='topology_sort',
            messages=messages,
            prompt=prompt,
            temperature=0.3,
            max_tokens=8000,
            request_id=f"topology_sort_{len(modules_info)}modules",
            system_id=system_id
        )
        
        content = response_data['content']
        if content is None:
            logger.error("LLM返回的内容为空")
            raise Exception("LLM返回的内容为空")
        
        content = content.strip()
        logger.info(f"LLM返回内容长度: {len(content)} 字符")
        logger.debug(f"LLM返回完整内容:\n{content}")
        
        # 解析JSON
        result = parse_llm_json_response(content, " - 拓扑排序生成")
        
        # 更新日志中的解析结果
        if log_id:
            from llm_logger import log_llm_response
            log_llm_response(
                log_id=log_id,
                response_parsed=result
            )
        
        # 验证结果
        if 'sorted_modules' not in result:
            raise ValueError("LLM返回的JSON缺少'sorted_modules'字段")
        
        if 'reasoning' not in result:
            result['reasoning'] = "AI已根据模块依赖关系,优先级和工作量生成最优排序方案."
        
        logger.info(f"拓扑排序生成成功 - 模块数量: {len(result['sorted_modules'])}")
        return result
        
    except Exception as e:
        error_msg = f"调用LLM API失败: {str(e)}"
        logger.error(error_msg, exc_info=True)
        raise Exception(error_msg)

