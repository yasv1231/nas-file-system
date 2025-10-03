#!/usr/bin/env python3
# -*- coding: utf-8 -*-
import os
import mimetypes
from datetime import datetime
from flask import Flask, request, render_template, send_file, redirect, url_for, flash
from flask_sqlalchemy import SQLAlchemy
from flask_login import LoginManager, UserMixin, login_user, logout_user, login_required, current_user
from werkzeug.utils import secure_filename
from werkzeug.security import check_password_hash, generate_password_hash

app = Flask(__name__)
app.config['SECRET_KEY'] = 'your-secret-key-change-this'
app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///nas_system.db'
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False
app.config['UPLOAD_FOLDER'] = 'uploads'
app.config['MAX_CONTENT_LENGTH'] = 16 * 1024 * 1024 * 1024  # 16GB

db = SQLAlchemy(app)
login_manager = LoginManager()
login_manager.init_app(app)
login_manager.login_view = 'login'
login_manager.login_message = '请先登录以访问此页面'

os.makedirs('uploads', exist_ok=True)

class User(UserMixin, db.Model):
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(80), unique=True, nullable=False)
    email = db.Column(db.String(120), unique=True, nullable=True)
    password_hash = db.Column(db.String(128), nullable=False)
    is_active = db.Column(db.Boolean, default=True)
    is_admin = db.Column(db.Boolean, default=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    last_login = db.Column(db.DateTime)
    login_count = db.Column(db.Integer, default=0)
    
    def set_password(self, password):
        self.password_hash = generate_password_hash(password)
    
    def check_password(self, password):
        return check_password_hash(self.password_hash, password)

class FileRecord(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    filename = db.Column(db.String(255), nullable=False)
    original_filename = db.Column(db.String(255), nullable=False)
    file_size = db.Column(db.BigInteger, nullable=False)
    mime_type = db.Column(db.String(100), nullable=True)
    upload_time = db.Column(db.DateTime, default=datetime.utcnow)
    uploader_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    download_count = db.Column(db.Integer, default=0)
    is_deleted = db.Column(db.Boolean, default=False)
    
    uploader = db.relationship('User', backref=db.backref('uploaded_files', lazy=True))

@login_manager.user_loader
def load_user(user_id):
    return User.query.get(int(user_id))

def allowed_file(filename):
    forbidden_extensions = {'.exe', '.bat', '.cmd', '.scr', '.pif', '.com', '.msi'}
    _, ext = os.path.splitext(filename.lower())
    return ext not in forbidden_extensions

def format_file_size(size):
    for unit in ['B', 'KB', 'MB', 'GB', 'TB']:
        if size < 1024.0:
            return f"{size:.1f} {unit}"
        size /= 1024.0
    return f"{size:.1f} PB"

@app.route('/login', methods=['GET', 'POST'])
def login():
    if current_user.is_authenticated:
        return redirect(url_for('index'))
    
    if request.method == 'POST':
        username = request.form['username']
        password = request.form['password']
        remember = 'remember' in request.form
        
        user = User.query.filter_by(username=username).first()
        
        if user and user.check_password(password) and user.is_active:
            user.last_login = datetime.utcnow()
            user.login_count += 1
            db.session.commit()
            
            login_user(user, remember=remember)
            flash(f'欢迎回来，{user.username}！', 'success')
            
            next_page = request.args.get('next')
            if not next_page or not next_page.startswith('/'):
                next_page = url_for('index')
            return redirect(next_page)
        else:
            flash('用户名或密码错误', 'error')
    
    return render_template('login.html')

@app.route('/register', methods=['GET', 'POST'])
def register():
    if current_user.is_authenticated:
        return redirect(url_for('index'))
    
    if request.method == 'POST':
        username = request.form['username']
        email = request.form.get('email', '')
        password = request.form['password']
        password2 = request.form['password2']
        
        if password != password2:
            flash('密码不匹配', 'error')
            return render_template('register.html')
        
        if User.query.filter_by(username=username).first():
            flash('用户名已存在', 'error')
            return render_template('register.html')
        
        try:
            user = User(username=username, email=email if email else None)
            user.set_password(password)
            
            if User.query.count() == 0:
                user.is_admin = True
            
            db.session.add(user)
            db.session.commit()
            
            flash('注册成功！请登录', 'success')
            return redirect(url_for('login'))
            
        except Exception as e:
            db.session.rollback()
            flash(f'注册失败: {str(e)}', 'error')
    
    return render_template('register.html')

@app.route('/logout')
@login_required
def logout():
    username = current_user.username
    logout_user()
    flash(f'再见，{username}！', 'success')
    return redirect(url_for('login'))

@app.route('/')
@login_required
def index():
    """私人网盘 - 只显示用户自己的文件"""
    try:
        # 从数据库获取当前用户的文件记录
        file_records = FileRecord.query.filter_by(
            uploader_id=current_user.id, 
            is_deleted=False
        ).order_by(FileRecord.upload_time.desc()).all()
        
        files = []
        for record in file_records:
            filepath = os.path.join('uploads', record.filename)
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
                # 文件不存在，标记为已删除
                record.is_deleted = True
                db.session.commit()
        
        return render_template('index.html', files=files)
        
    except Exception as e:
        flash(f'读取文件列表时出错: {str(e)}', 'error')
        return render_template('private_nas.html', files=[])
@app.route('/upload', methods=['GET', 'POST'])
@login_required
def upload_file():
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
                while os.path.exists(os.path.join('uploads', filename)):
                    name, ext = os.path.splitext(base_filename)
                    filename = f"{name}_{counter}{ext}"
                    counter += 1
                
                filepath = os.path.join('uploads', filename)
                file.save(filepath)
                
                file_size = os.path.getsize(filepath)
                mime_type = mimetypes.guess_type(filepath)[0]
                
                file_record = FileRecord(
                    filename=filename,
                    original_filename=original_filename,
                    file_size=file_size,
                    mime_type=mime_type,
                    uploader_id=current_user.id
                )
                
                db.session.add(file_record)
                db.session.commit()
                
                uploaded_count += 1
                
            except Exception as e:
                failed_count += 1
                flash(f'上传文件 {file.filename} 时出错: {str(e)}', 'error')
        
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
    try:
        file_record = FileRecord.query.get_or_404(file_id)
        
        if file_record.is_deleted:
            flash('文件已被删除', 'error')
            return redirect(url_for('index'))
        
        filepath = os.path.join('uploads', file_record.filename)
        if not os.path.exists(filepath):
            flash('文件不存在', 'error')
            file_record.is_deleted = True
            db.session.commit()
            return redirect(url_for('index'))
        
        file_record.download_count += 1
        db.session.commit()
        
        return send_file(filepath, as_attachment=True, download_name=file_record.original_filename)
        
    except Exception as e:
        flash(f'下载文件时出错: {str(e)}', 'error')
        return redirect(url_for('index'))

@app.route('/delete/<int:file_id>')
@login_required
def delete_file(file_id):
    try:
        file_record = FileRecord.query.get_or_404(file_id)
        
        if file_record.uploader_id != current_user.id and not current_user.is_admin:
            flash('您没有权限删除此文件', 'error')
            return redirect(url_for('index'))
        
        filepath = os.path.join('uploads', file_record.filename)
        
        if os.path.exists(filepath):
            os.remove(filepath)
        
        file_record.is_deleted = True
        db.session.commit()
        
        flash(f'文件 {file_record.original_filename} 删除成功', 'success')
        
    except Exception as e:
        flash(f'删除文件时出错: {str(e)}', 'error')
    
    return redirect(url_for('index'))

@app.route('/profile')
@login_required
def profile():
    user_files = FileRecord.query.filter_by(uploader_id=current_user.id, is_deleted=False).count()
    total_size = db.session.query(db.func.sum(FileRecord.file_size)).filter_by(uploader_id=current_user.id, is_deleted=False).scalar() or 0
    
    return render_template('profile.html', 
                         user_files=user_files, 
                         total_size=format_file_size(total_size))

@app.context_processor
def inject_user():
    return dict(current_user=current_user)

def init_db():
    with app.app_context():
        db.create_all()
        
        if User.query.count() == 0:
            admin = User(username='admin', email='admin@example.com', is_admin=True)
            admin.set_password('admin123')
            db.session.add(admin)
            db.session.commit()
            print("创建默认管理员用户: admin/admin123")
@app.route('/public')
@login_required
def public_nas():
    """公共网盘 - 显示所有用户的文件"""
    try:
        # 从数据库获取所有用户的文件记录
        file_records = FileRecord.query.filter_by(is_deleted=False).order_by(FileRecord.upload_time.desc()).all()
        
        files = []
        for record in file_records:
            filepath = os.path.join('uploads', record.filename)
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
                    'mime_type': record.mime_type,
                    'can_delete': record.uploader_id == current_user.id
                })
            else:
                # 文件不存在，标记为已删除
                record.is_deleted = True
                db.session.commit()
        
        return render_template('index.html', files=files)
        
    except Exception as e:
        flash(f'读取文件列表时出错: {str(e)}', 'error')
        return render_template('public_nas.html', files=[])

@app.route('/transfer_to_public/<int:file_id>')
@login_required
def transfer_to_public(file_id):
    """将私人网盘文件传输到公共网盘"""
    try:
        # 获取原文件记录
        original_record = FileRecord.query.get_or_404(file_id)
        
        # 检查权限（只有文件所有者可以传输）
        if original_record.uploader_id != current_user.id:
            flash('您没有权限传输此文件', 'error')
            return redirect(url_for('index'))
        
        # 检查文件是否存在
        filepath = os.path.join('uploads', original_record.filename)
        if not os.path.exists(filepath):
            flash('原文件不存在', 'error')
            return redirect(url_for('index'))
        
        # 创建新的文件记录（复制到公共网盘）
        new_record = FileRecord(
            filename=original_record.filename,
            original_filename=original_record.original_filename,
            file_size=original_record.file_size,
            file_hash=original_record.file_hash,
            mime_type=original_record.mime_type,
            uploader_id=current_user.id
        )
        
        db.session.add(new_record)
        db.session.commit()
        
        flash(f'文件 {original_record.original_filename} 已成功传输到公共网盘', 'success')
        return redirect(url_for('index'))
        
    except Exception as e:
        flash(f'传输文件时出错: {str(e)}', 'error')
        return redirect(url_for('index'))
if __name__ == '__main__':
    init_db()
    print("=" * 50)
    print("NAS 文件系统启动中...")
    print(f"上传目录: {os.path.abspath('uploads')}")
    print("访问地址: http://localhost:8080")
    print("默认管理员: admin/admin123")
    print("=" * 50)
    
    app.run(host='0.0.0.0', port=8080, debug=False)
