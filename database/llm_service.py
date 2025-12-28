#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
LLM服务模块 - 统一入口
提供向后兼容的接口，实际功能委托给各个专门的生成器模块
"""

# 向后兼容：导入所有公开接口
from llm_config import get_llm_config, save_llm_config
from llm_module_generator import generate_module_info
from llm_subfunction_generator import generate_sub_function_info
from llm_topology_generator import generate_topology_sort
from llm_workload_reestimate import reestimate_module_workload, reestimate_subfunction_workload

# 导出所有公开接口，保持向后兼容
__all__ = [
    'get_llm_config',
    'save_llm_config',
    'generate_module_info',
    'generate_sub_function_info',
    'generate_topology_sort',
    'reestimate_module_workload',
    'reestimate_subfunction_workload',
]
