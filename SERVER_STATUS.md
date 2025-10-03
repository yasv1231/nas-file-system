# 服务器状态快照

## 系统信息
- 操作系统: $(uname -a)
- 用户: $(whoami)
- 当前目录: $(pwd)
- 时间: $(date)

## 服务状态
- 端口8080: $(netstat -tlnp | grep :8080 || echo "未检测到端口8080")
- 进程状态: $(ps aux | grep python | grep -v grep || echo "未检测到Python进程")

## 磁盘使用
$(df -h)

## 内存使用
$(free -h)

## 网络连接
$(netstat -tlnp | head -10)
