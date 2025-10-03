#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
NAS 系统配置文件
"""

import os
from werkzeug.security import generate_password_hash

class Config:
    """基础配置"""
    SECRET_KEY = os.environ.get('SECRET_KEY') or 'your-secret-key-change-this-in-production'
    UPLOAD_FOLDER = os.environ.get('UPLOAD_FOLDER') or 'uploads'
    MAX_CONTENT_LENGTH = 16 * 1024 * 1024 * 1024  # 16GB
    
    # 服务器配置
    HOST = os.environ.get('HOST') or '0.0.0.0'
    PORT = int(os.environ.get('PORT') or 8080)
    DEBUG = os.environ.get('DEBUG', 'False').lower() == 'true'
    
    # 用户认证配置
    USERS = {
        'admin': generate_password_hash(os.environ.get('ADMIN_PASSWORD') or 'admin123')
    }
    
    # 允许的文件扩展名（空表示允许所有）
    ALLOWED_EXTENSIONS = set()
    
    # 禁止的文件扩展名
    FORBIDDEN_EXTENSIONS = {'.exe', '.bat', '.cmd', '.scr', '.pif', '.com'}
    
    # 文件上传限制
    MAX_FILES_PER_UPLOAD = 50
    
    # 安全配置
    ENABLE_AUTH = os.environ.get('ENABLE_AUTH', 'False').lower() == 'true'
    SESSION_TIMEOUT = 3600  # 1小时
    
    # 日志配置
    LOG_LEVEL = os.environ.get('LOG_LEVEL') or 'INFO'
    LOG_FILE = os.environ.get('LOG_FILE') or 'nas.log'

class DevelopmentConfig(Config):
    """开发环境配置"""
    DEBUG = True
    
class ProductionConfig(Config):
    """生产环境配置"""
    DEBUG = False
    ENABLE_AUTH = True
    
# 配置映射
config = {
    'development': DevelopmentConfig,
    'production': ProductionConfig,
    'default': DevelopmentConfig
}
