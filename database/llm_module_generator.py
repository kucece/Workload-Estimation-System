#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
LLM模块信息生成器
负责生成模块和子功能信息
"""

import logging
from typing import Dict

from llm_base import call_llm_api, parse_llm_json_response

logger = logging.getLogger(__name__)


def generate_module_info(requirement_text: str, module_description: str = "", category_name: str = "", system_id: int = None, module_code: str = None) -> Dict:
    """
    使用LLM生成模块信息
    
    Args:
        requirement_text: 需求描述(开放性文本,可以是模块名称或详细需求描述)
        module_description: 模块描述(可选)
        category_name: 分类名称(可选)
    
    Returns:
        包含模块信息和子功能列表的字典
    """
    # 构建提示词
    prompt = f"""你是一个专业的软件开发工作量评估专家.请根据以下需求描述,生成一个完整的模块工作量评估信息.

需求描述: {requirement_text}
补充描述: {module_description if module_description else "(未提供)"}
分类: {category_name if category_name else "(未提供)"}

请仔细分析需求描述,提取或推断出模块名称,然后生成以下信息,并以JSON格式返回(注意:work_content,technical_points,risk_points必须是字符串,每项用换行符分隔,每行以"- "开头):

{{
    "module": {{
        "module_name": "模块名称(从需求描述中提取或推断,简洁明确)",
        "module_code": "模块代码(例如:01-basic-module,基于模块名称生成,使用小写字母和连字符,格式:序号-模块名称的拼音或英文)",
        "file_path": "文件路径(例如:desktop/01-basic-module.md,基于模块代码生成)",
        "description": "模块的详细描述(2-3句话,基于需求描述生成)",
        "optimistic": 乐观估计的人天数(数字),
        "most_likely": 最可能的人天数(数字),
        "pessimistic": 悲观估计的人天数(数字),
        "priority": "优先级(P0/P1/P2)"
    }},
    "sub_functions": [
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
    ]
}}

要求:
1. 仔细分析需求描述,提取或推断出准确的模块名称
2. 根据需求描述,合理推断该模块应该包含哪些子功能(建议3-5个子功能)
3. 工作量估算要合理,考虑实际开发复杂度
4. 乐观估计,最可能估计,悲观估计要符合三点估计法的逻辑(乐观<最可能<悲观)
5. 工作内容,技术要点,风险点要具体,专业,要基于需求描述中的具体功能点
6. 只返回JSON,不要包含其他文字说明

现在请生成JSON："""

    messages = [
        {"role": "system", "content": "你是一个专业的软件开发工作量评估专家,擅长将需求转化为详细的工作量评估信息.你总是以JSON格式返回结果."},
        {"role": "user", "content": prompt}
    ]

    try:
        logger.info(f"开始调用LLM API生成模块信息 - requirement_text长度: {len(requirement_text)}")
        # 调用LLM API（自动记录日志）
        response_data, log_id = call_llm_api(
            request_type='module_info',
            messages=messages,
            prompt=prompt,
            temperature=0.7,
            max_tokens=32000,
            request_id=f"module_{requirement_text[:20]}" if requirement_text else None,
            system_id=system_id,
            module_code=module_code
        )
        
        logger.info(f"LLM API调用完成，log_id: {log_id}")
        
        content = response_data['content']
        if content is None:
            logger.error("LLM返回的内容为空")
            raise Exception("LLM返回的内容为空")
        
        content = content.strip()
        logger.debug(f"开始解析JSON,内容前100字符: {content[:100]}")
        
        # 解析JSON
        result = parse_llm_json_response(content, " - 模块信息生成")
        
        # 更新日志中的解析结果
        if log_id:
            from llm_logger import log_llm_response
            log_llm_response(
                log_id=log_id,
                response_parsed=result
            )
        
        logger.debug(f"JSON解析成功,结果类型: {type(result)}")
        
        # 验证和清理结果
        if 'module' not in result:
            error_msg = f"LLM返回的JSON缺少'module'字段.返回的键: {list(result.keys())}"
            logger.error(error_msg)
            raise ValueError(error_msg)
        
        if 'sub_functions' not in result:
            logger.warning("LLM返回的JSON缺少'sub_functions'字段,使用空数组")
            result['sub_functions'] = []
        
        # 确保所有必需字段存在
        module_info = result['module']
        module_info.setdefault('module_name', '')
        module_info.setdefault('module_code', '')
        module_info.setdefault('file_path', '')
        module_info.setdefault('description', '')
        module_info.setdefault('optimistic', 0)
        module_info.setdefault('most_likely', 0)
        module_info.setdefault('pessimistic', 0)
        module_info.setdefault('priority', 'P1')
        
        # 清理子功能数据,处理数组格式的字符串
        for sf in result['sub_functions']:
            sf.setdefault('function_name', '')
            sf.setdefault('function_code', '')
            sf.setdefault('overview', '')
            
            # 处理work_content:如果是数组,转换为字符串
            work_content = sf.get('work_content', '')
            if isinstance(work_content, list):
                sf['work_content'] = '\n'.join([str(item) for item in work_content])
            else:
                sf.setdefault('work_content', '')
            
            # 处理technical_points:如果是数组,转换为字符串
            technical_points = sf.get('technical_points', '')
            if isinstance(technical_points, list):
                sf['technical_points'] = '\n'.join([str(item) for item in technical_points])
            else:
                sf.setdefault('technical_points', '')
            
            # 处理risk_points:如果是数组,转换为字符串
            risk_points = sf.get('risk_points', '')
            if isinstance(risk_points, list):
                sf['risk_points'] = '\n'.join([str(item) for item in risk_points])
            else:
                sf.setdefault('risk_points', '')
            
            sf.setdefault('optimistic', 0)
            sf.setdefault('most_likely', 0)
            sf.setdefault('pessimistic', 0)
        
        logger.info(f"模块信息生成成功 - 子功能数量: {len(result['sub_functions'])}")
        return result
        
    except Exception as e:
        error_msg = f"调用LLM API失败: {str(e)}"
        logger.error(error_msg, exc_info=True)
        raise Exception(error_msg)

