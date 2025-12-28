#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
LLM配置管理模块
负责读取和保存LLM API配置
支持多配置管理和切换
"""

import os
import json
import uuid
from typing import Dict, List, Optional


def _get_config_file():
    """获取配置文件路径"""
    return os.path.join(os.path.dirname(__file__), 'llm_config.json')


def _load_config_data() -> Dict:
    """加载配置文件数据"""
    config_file = _get_config_file()
    
    # 默认数据结构
    default_data = {
        'configs': [],
        'active_config_id': None
    }
    
    # 如果文件不存在，返回默认数据
    if not os.path.exists(config_file):
        return default_data
    
    try:
        with open(config_file, 'r', encoding='utf-8') as f:
            data = json.load(f)
            
            # 兼容旧格式：如果是旧格式，转换为新格式
            if 'api_key' in data and 'configs' not in data:
                # 旧格式，转换为新格式
                config_id = str(uuid.uuid4())
                old_config = {
                    'id': config_id,
                    'name': '默认配置',
                    'api_key': data.get('api_key'),
                    'api_base': data.get('api_base', 'https://api.openai.com/v1'),
                    'model': data.get('model', 'gpt-3.5-turbo')
                }
                return {
                    'configs': [old_config],
                    'active_config_id': config_id
                }
            
            # 确保数据结构正确
            if 'configs' not in data:
                data['configs'] = []
            if 'active_config_id' not in data:
                data['active_config_id'] = None
            
            return data
    except Exception as e:
        print(f"警告: 读取配置文件失败: {e}")
        return default_data


def _save_config_data(data: Dict) -> bool:
    """保存配置数据到文件"""
    config_file = _get_config_file()
    try:
        with open(config_file, 'w', encoding='utf-8') as f:
            json.dump(data, f, indent=2, ensure_ascii=False)
        return True
    except Exception as e:
        print(f"保存配置文件失败: {e}")
        return False


def get_llm_config():
    """获取当前激活的LLM配置
    
    配置优先级(从高到低):
    1. 配置文件中的激活配置
    2. 环境变量
    3. 默认值
    
    返回格式保持向后兼容，与旧版本一致
    """
    data = _load_config_data()
    
    # 默认配置
    config = {
        'api_key': None,
        'api_base': 'https://api.openai.com/v1',
        'model': 'gpt-3.5-turbo'
    }
    
    # 1. 优先从配置文件读取激活的配置
    active_config_id = data.get('active_config_id')
    if active_config_id:
        configs = data.get('configs', [])
        active_config = next((c for c in configs if c.get('id') == active_config_id), None)
        if active_config:
            config.update({
                'api_key': active_config.get('api_key'),
                'api_base': active_config.get('api_base', 'https://api.openai.com/v1'),
                'model': active_config.get('model', 'gpt-3.5-turbo')
            })
    
    # 2. 环境变量覆盖(如果配置文件中的值为空)
    if not config.get('api_key'):
        config['api_key'] = os.getenv('OPENAI_API_KEY')
    if not config.get('api_base') or config['api_base'] == 'https://api.openai.com/v1':
        env_base = os.getenv('OPENAI_API_BASE')
        if env_base:
            config['api_base'] = env_base
    if not config.get('model') or config['model'] == 'gpt-3.5-turbo':
        env_model = os.getenv('OPENAI_MODEL')
        if env_model:
            config['model'] = env_model
    
    return config


def get_all_configs() -> List[Dict]:
    """获取所有配置列表"""
    data = _load_config_data()
    return data.get('configs', [])


def get_active_config() -> Optional[Dict]:
    """获取当前激活的配置（完整信息，包含id和name）"""
    data = _load_config_data()
    active_config_id = data.get('active_config_id')
    if not active_config_id:
        return None
    
    configs = data.get('configs', [])
    return next((c for c in configs if c.get('id') == active_config_id), None)


def add_config(name: str, api_key: str, api_base: str = None, model: str = None, set_as_active: bool = False) -> Optional[str]:
    """添加新配置
    
    Args:
        name: 配置名称
        api_key: API密钥
        api_base: API基础地址
        model: 模型名称
        set_as_active: 是否设置为激活配置
    
    Returns:
        配置ID，失败返回None
    """
    if not name or not api_key:
        return None
    
    data = _load_config_data()
    configs = data.get('configs', [])
    
    # 检查名称是否重复
    if any(c.get('name') == name for c in configs):
        return None
    
    # 创建新配置
    config_id = str(uuid.uuid4())
    new_config = {
        'id': config_id,
        'name': name,
        'api_key': api_key,
        'api_base': api_base or 'https://api.openai.com/v1',
        'model': model or 'gpt-3.5-turbo'
    }
    
    configs.append(new_config)
    data['configs'] = configs
    
    # 如果设置为激活配置，或者这是第一个配置
    if set_as_active or not data.get('active_config_id'):
        data['active_config_id'] = config_id
    
    if _save_config_data(data):
        return config_id
    return None


def update_config(config_id: str, name: str = None, api_key: str = None, api_base: str = None, model: str = None) -> bool:
    """更新配置
    
    Args:
        config_id: 配置ID
        name: 配置名称（可选）
        api_key: API密钥（可选）
        api_base: API基础地址（可选）
        model: 模型名称（可选）
    
    Returns:
        是否成功
    """
    data = _load_config_data()
    configs = data.get('configs', [])
    
    # 查找配置
    config = next((c for c in configs if c.get('id') == config_id), None)
    if not config:
        return False
    
    # 更新字段
    if name is not None:
        # 检查名称是否与其他配置重复
        if any(c.get('name') == name and c.get('id') != config_id for c in configs):
            return False
        config['name'] = name
    if api_key is not None:
        config['api_key'] = api_key
    if api_base is not None:
        config['api_base'] = api_base
    if model is not None:
        config['model'] = model
    
    if _save_config_data(data):
        return True
    return False


def delete_config(config_id: str) -> bool:
    """删除配置
    
    Args:
        config_id: 配置ID
    
    Returns:
        是否成功
    """
    data = _load_config_data()
    configs = data.get('configs', [])
    
    # 查找配置
    config = next((c for c in configs if c.get('id') == config_id), None)
    if not config:
        return False
    
    # 删除配置
    configs = [c for c in configs if c.get('id') != config_id]
    data['configs'] = configs
    
    # 如果删除的是激活配置，需要重新设置激活配置
    if data.get('active_config_id') == config_id:
        if configs:
            data['active_config_id'] = configs[0].get('id')
        else:
            data['active_config_id'] = None
    
    if _save_config_data(data):
        return True
    return False


def set_active_config(config_id: str) -> bool:
    """设置激活配置
    
    Args:
        config_id: 配置ID
    
    Returns:
        是否成功
    """
    data = _load_config_data()
    configs = data.get('configs', [])
    
    # 检查配置是否存在
    if not any(c.get('id') == config_id for c in configs):
        return False
    
    data['active_config_id'] = config_id
    return _save_config_data(data)


def save_llm_config(api_key: str, api_base: str = None, model: str = None):
    """保存LLM配置到配置文件（向后兼容函数）
    
    如果已有配置，则更新第一个配置；如果没有配置，则创建新配置
    """
    data = _load_config_data()
    configs = data.get('configs', [])
    
    if configs:
        # 更新第一个配置
        first_config = configs[0]
        return update_config(
            first_config.get('id'),
            api_key=api_key,
            api_base=api_base,
            model=model
        )
    else:
        # 创建新配置
        config_id = add_config('默认配置', api_key, api_base, model, set_as_active=True)
        return config_id is not None

