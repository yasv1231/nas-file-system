#!/usr/bin/env python3
import os
from flask import Flask, render_template_string
from datetime import datetime

app = Flask(__name__)
app.config['SECRET_KEY'] = 'test-key'

@app.route('/')
def index():
    return render_template_string('''
    <!DOCTYPE html>
    <html>
    <head><title>NAS 测试</title></head>
    <body>
        <h1>NAS 系统测试页面</h1>
        <p>如果您看到这个页面，说明 Flask 应用正常运行。</p>
        <p>时间: {{ now }}</p>
    </body>
    </html>
    ''', now=str(datetime.now()))

if __name__ == '__main__':
    print("启动测试应用...")
    app.run(host='0.0.0.0', port=8080, debug=True)
