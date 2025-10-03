#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
简单的 NAS 系统 - 支持文件上传和下载
包含用户认证、数据库存储、完整的交互反馈
"""

import os
import hashlib
import mimetypes
import logging
from datetime import datetime, timedelta
from functools import wraps
from flask import Flask, request, render_template, send_file, redirect, url_for, flash, jsonify, session, abort
from flask_sqlalchemy import SQLAlchemy
from flask_login import LoginManager, UserMixin, login_user, logout_user, login_required, current_user
from flask_wtf import FlaskForm
from flask_wtf.file import FileField
from wtforms import StringField, PasswordField, BooleanField, SubmitField
from wtforms.validators import DataRequired, Length, EqualTo
from werkzeug.utils import secure_filename
from werkzeug.security import check_password_hash, generate_password_hash
import bcrypt

# 创建Flask应用
app = Flask(__name__)

# 配置
app.config['SECRET_KEY'] = os.environ.get('SECRET_KEY') or 'your-secret-key-change-this-in-production'
app.config['SQLALCHEMY_DATABASE_URI'] = os.environ.get('DATABASE_URL') or 'sqlite:///nas_system.db'
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False
app.config['UPLOAD_FOLDER'] = os.environ.get('UPLOAD_FOLDER') or 'uploads'
app.config['MAX_CONTENT_LENGTH'] = 16 * 1024 * 1024 * 1024  # 16GB

# 初始化扩展
db = SQLAlchemy(app)
login_manager = LoginManager()
login_manager.init_app(app)
login_manager.login_view = 'login'
login_manager.login_message = '请先登录以访问此页面'
login_manager.login_message_category = 'info'

# 确保上传目录存在
UPLOAD_FOLDER = app.config['UPLOAD_FOLDER']
os.makedirs(UPLOAD_FOLDER, exist_ok=True)

# 配置日志
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler('nas.log', encoding='utf-8'),
        logging.StreamHandler()
    ]
)
logger = logging.getLogger(__name__)

# 数据库模型
class User(UserMixin, db.Model):
    """用户模型"""
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(80), unique=True, nullable=False, index=True)
    email = db.Column(db.String(120), unique=True, nullable=True)
    password_hash = db.Column(db.String(128), nullable=False)
    is_active = db.Column(db.Boolean, default=True)
    is_admin = db.Column(db.Boolean, default=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    last_login = db.Column(db.DateTime)
    login_count = db.Column(db.Integer, default=0)
    
    def set_password(self, password):
        """设置密码"""
        self.password_hash = generate_password_hash(password)
    
    def check_password(self, password):
        """验证密码"""
        return check_password_hash(self.password_hash, password)
    
    def __repr__(self):
        return f'<User {self.username}>'

class FileRecord(db.Model):
    """文件记录模型"""
    id = db.Column(db.Integer, primary_key=True)
    filename = db.Column(db.String(255), nullable=False)
    original_filename = db.Column(db.String(255), nullable=False)
    file_size = db.Column(db.BigInteger, nullable=False)
    file_hash = db.Column(db.String(64), nullable=True)
    mime_type = db.Column(db.String(100), nullable=True)
    upload_time = db.Column(db.DateTime, default=datetime.utcnow)
    uploader_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    download_count = db.Column(db.Integer, default=0)
    is_deleted = db.Column(db.Boolean, default=False)
    
    uploader = db.relationship('User', backref=db.backref('uploaded_files', lazy=True))
    
    def __repr__(self):
        return f'<FileRecord {self.filename}>'

# 表单类
class LoginForm(FlaskForm):
    """登录表单"""
    username = StringField('用户名', validators=[DataRequired(), Length(min=3, max=80)])
    password = PasswordField('密码', validators=[DataRequired()])
    remember_me = BooleanField('记住我')
    submit = SubmitField('登录')

class RegisterForm(FlaskForm):
    """注册表单"""
    username = StringField('用户名', validators=[DataRequired(), Length(min=3, max=80)])
    email = StringField('邮箱', validators=[Length(max=120)])
    password = PasswordField('密码', validators=[DataRequired(), Length(min=6)])
    password2 = PasswordField('确认密码', validators=[DataRequired(), EqualTo('password')])
    submit = SubmitField('注册')

# Flask-Login 用户加载器
@login_manager.user_loader
def load_user(user_id):
    return User.query.get(int(user_id))

# 工具函数
def allowed_file(filename):
    """检查文件是否允许上传"""
    forbidden_extensions = {'.exe', '.bat', '.cmd', '.scr', '.pif', '.com', '.msi'}
    _, ext = os.path.splitext(filename.lower())
    return ext not in forbidden_extensions

def get_file_size(filepath):
    """获取文件大小"""
    try:
        return os.path.getsize(filepath)
    except:
        return 0

def format_file_size(size):
    """格式化文件大小显示"""
    for unit in ['B', 'KB', 'MB', 'GB', 'TB']:
        if size < 1024.0:
            return f"{size:.1f} {unit}"
        size /= 1024.0
    return f"{size:.1f} PB"

def calculate_file_hash(filepath):
    """计算文件哈希值"""
    hash_sha256 = hashlib.sha256()
    try:
        with open(filepath, "rb") as f:
            for chunk in iter(lambda: f.read(4096), b""):
                hash_sha256.update(chunk)
        return hash_sha256.hexdigest()
    except:
        return None

# 路由
@app.route('/register', methods=['GET', 'POST'])
def register():
    """用户注册"""
    if current_user.is_authenticated:
        return redirect(url_for('index'))
    
    form = RegisterForm()
    if form.validate_on_submit():
        if User.query.filter_by(username=form.username.data).first():
            flash('用户名已存在，请选择其他用户名', 'error')
            return render_template('register.html', form=form)
        
        if form.email.data and User.query.filter_by(email=form.email.data).first():
            flash('邮箱已被注册，请使用其他邮箱', 'error')
            return render_template('register.html', form=form)
        
        try:
            user = User(
                username=form.username.data,
                email=form.email.data if form.email.data else None
            )
            user.set_password(form.password.data)
            
            if User.query.count() == 0:
                user.is_admin = True
            
            db.session.add(user)
            db.session.commit()
            
            flash('注册成功！请登录', 'success')
            logger.info(f"新用户注册: {user.username}")
            return redirect(url_for('login'))
            
        except Exception as e:
            db.session.rollback()
            flash(f'注册失败: {str(e)}', 'error')
            logger.error(f"用户注册失败: {e}")
    
    return render_template('register.html', form=form)

@app.route('/login', methods=['GET', 'POST'])
def login():
    """用户登录"""
    if current_user.is_authenticated:
        return redirect(url_for('index'))
    
    form = LoginForm()
    if form.validate_on_submit():
        user = User.query.filter_by(username=form.username.data).first()
        
        if user and user.check_password(form.password.data) and user.is_active:
            user.last_login = datetime.utcnow()
            user.login_count += 1
            db.session.commit()
            
            login_user(user, remember=form.remember_me.data)
            
            flash(f'欢迎回来，{user.username}！', 'success')
            logger.info(f"用户登录: {user.username}")
            
            next_page = request.args.get('next')
            if not next_page or not next_page.startswith('/'):
                next_page = url_for('index')
            return redirect(next_page)
        else:
            flash('用户名或密码错误', 'error')
            logger.warning(f"登录失败: {form.username.data}")
    
    return render_template('login.html', form=form)

@app.route('/logout')
@login_required
def logout():
    """用户登出"""
    username = current_user.username
    logout_user()
    flash(f'再见，{username}！', 'success')
    logger.info(f"用户登出: {username}")
    return redirect(url_for('login'))

@app.route('/')
@login_required
def index():
    """主页 - 显示文件列表"""
    try:
        file_records = FileRecord.query.filter_by(is_deleted=False).order_by(FileRecord.upload_time.desc()).all()
        
        files = []
        for record in file_records:
            filepath = os.path.join(UPLOAD_FOLDER, record.filename)
            if os.path.exists(filepath):
                files.append({
                    'id': record.id,
                    'name': record.original_filename,
                    'filename': record.filename,
                    'size': format_file_size(record.file_size),
                    'size_bytes': record.file_size,
                    'modified': record.upload_time.strftime('%Y-%m-%d %H:%M:%S'),
                    'uploader': record.uploader.username,
                    'download_count': record.download_count,
                    'mime_type': record.mime_type
                })
            else:
                record.is_deleted = True
                db.session.commit()
        
        return render_template('index.html', files=files)
        
    except Exception as e:
        flash(f'读取文件列表时出错: {str(e)}', 'error')
        logger.error(f"读取文件列表错误: {e}")
        return render_template('index.html', files=[])

@app.route('/upload', methods=['GET', 'POST'])
@login_required
def upload_file():
    """文件上传"""
    if request.method == 'POST':
        if 'file' not in request.files:
            flash('没有选择文件', 'error')
            return redirect(request.url)
        
        files = request.files.getlist('file')
        if not files or all(f.filename == '' for f in files):
            flash('没有选择有效文件', 'error')
            return redirect(request.url)
        
        uploaded_count = 0
        failed_count = 0
        
        for file in files:
            if file.filename == '':
                continue
                
            if not allowed_file(file.filename):
                flash(f'文件 {file.filename} 类型不被允许', 'error')
                failed_count += 1
                continue
            
            try:
                original_filename = file.filename
                filename = secure_filename(original_filename)
                
                counter = 1
                base_filename = filename
                while os.path.exists(os.path.join(UPLOAD_FOLDER, filename)) or FileRecord.query.filter_by(filename=filename, is_deleted=False).first():
                    name, ext = os.path.splitext(base_filename)
                    filename = f"{name}_{counter}{ext}"
                    counter += 1
                
                filepath = os.path.join(UPLOAD_FOLDER, filename)
                file.save(filepath)
                
                file_size = get_file_size(filepath)
                file_hash = calculate_file_hash(filepath)
                mime_type = mimetypes.guess_type(filepath)[0]
                
                file_record = FileRecord(
                    filename=filename,
                    original_filename=original_filename,
                    file_size=file_size,
                    file_hash=file_hash,
                    mime_type=mime_type,
                    uploader_id=current_user.id
                )
                
                db.session.add(file_record)
                db.session.commit()
                
                uploaded_count += 1
                logger.info(f"文件上传成功: {filename} by {current_user.username}")
                
            except Exception as e:
                failed_count += 1
                flash(f'上传文件 {file.filename} 时出错: {str(e)}', 'error')
                logger.error(f"文件上传失败: {file.filename} - {e}")
                
                if 'filepath' in locals() and os.path.exists(filepath):
                    try:
                        os.remove(filepath)
                    except:
                        pass
        
        if uploaded_count > 0:
            flash(f'成功上传 {uploaded_count} 个文件', 'success')
        if failed_count > 0:
            flash(f'{failed_count} 个文件上传失败', 'error')
        
        if uploaded_count > 0:
            return redirect(url_for('index'))
    
    return render_template('upload.html')

@app.route('/download/<int:file_id>')
@login_required
def download_file(file_id):
    """文件下载"""
    try:
        file_record = FileRecord.query.get_or_404(file_id)
        
        if file_record.is_deleted:
            flash('文件已被删除', 'error')
            return redirect(url_for('index'))
        
        filepath = os.path.join(UPLOAD_FOLDER, file_record.filename)
        if not os.path.exists(filepath):
            flash('文件不存在', 'error')
            file_record.is_deleted = True
            db.session.commit()
            return redirect(url_for('index'))
        
        file_record.download_count += 1
        db.session.commit()
        
        logger.info(f"文件下载: {file_record.original_filename} by {current_user.username}")
        return send_file(filepath, as_attachment=True, download_name=file_record.original_filename)
        
    except Exception as e:
        flash(f'下载文件时出错: {str(e)}', 'error')
        logger.error(f"文件下载错误: {e}")
        return redirect(url_for('index'))

@app.route('/delete/<int:file_id>')
@login_required
def delete_file(file_id):
    """删除文件"""
    try:
        file_record = FileRecord.query.get_or_404(file_id)
        
        if file_record.uploader_id != current_user.id and not current_user.is_admin:
            flash('您没有权限删除此文件', 'error')
            return redirect(url_for('index'))
        
        filepath = os.path.join(UPLOAD_FOLDER, file_record.filename)
        
        if os.path.exists(filepath):
            os.remove(filepath)
        
        file_record.is_deleted = True
        db.session.commit()
        
        flash(f'文件 {file_record.original_filename} 删除成功', 'success')
        logger.info(f"文件删除: {file_record.original_filename} by {current_user.username}")
        
    except Exception as e:
        flash(f'删除文件时出错: {str(e)}', 'error')
        logger.error(f"文件删除错误: {e}")
    
    return redirect(url_for('index'))

@app.route('/profile')
@login_required
def profile():
    """用户个人资料"""
    user_files = FileRecord.query.filter_by(uploader_id=current_user.id, is_deleted=False).count()
    total_size = db.session.query(db.func.sum(FileRecord.file_size)).filter_by(uploader_id=current_user.id, is_deleted=False).scalar() or 0
    
    return render_template('profile.html', 
                         user_files=user_files, 
                         total_size=format_file_size(total_size))

# 错误处理
@app.errorhandler(404)
def not_found_error(error):
    return render_template('errors/404.html'), 404

@app.errorhandler(500)
def internal_error(error):
    db.session.rollback()
    return render_template('errors/500.html'), 500

@app.errorhandler(413)
def too_large(error):
    flash('文件太大，请选择小于16GB的文件', 'error')
    return redirect(url_for('upload_file'))

# 初始化数据库
def init_db():
    """初始化数据库"""
    with app.app_context():
        db.create_all()
        
        if User.query.count() == 0:
            admin = User(
                username='admin',
                email='admin@example.com',
                is_admin=True
            )
            admin.set_password('admin123')
            db.session.add(admin)
            db.session.commit()
            logger.info("创建默认管理员用户: admin/admin123")

# 应用上下文处理器
@app.context_processor
def inject_user():
    return dict(current_user=current_user)

if __name__ == '__main__':
    init_db()
    print("=" * 50)
    print("NAS 文件系统启动中...")
    print(f"上传目录: {os.path.abspath(UPLOAD_FOLDER)}")
    print("访问地址: http://localhost:8080")
    print("默认管理员: admin/admin123")
    print("=" * 50)
    
    app.run(host='0.0.0.0', port=8080, debug=False)
