"""
Gunicorn 配置文件
用于生产环境部署
"""
import multiprocessing
import os

# 服务器配置
bind = os.getenv("GUNICORN_BIND", "0.0.0.0:8000")
# 暂时只启动1个worker
workers = 1
worker_class = os.getenv("GUNICORN_WORKER_CLASS", "sync")
worker_connections = int(os.getenv("GUNICORN_WORKER_CONNECTIONS", "1000"))
timeout = int(os.getenv("GUNICORN_TIMEOUT", "120"))
keepalive = int(os.getenv("GUNICORN_KEEPALIVE", "5"))

# 日志配置
accesslog = os.getenv("GUNICORN_ACCESS_LOG", "-")  # "-" 表示输出到 stdout
errorlog = os.getenv("GUNICORN_ERROR_LOG", "-")  # "-" 表示输出到 stderr
loglevel = os.getenv("GUNICORN_LOG_LEVEL", "info")
access_log_format = '%(h)s %(l)s %(u)s %(t)s "%(r)s" %(s)s %(b)s "%(f)s" "%(a)s" %(D)s'

# 进程命名
proc_name = "kids_language_2"

# 性能优化
# 注意：preload_app 设置为 False，确保 MQTT 客户端在每个 worker 进程中正确初始化
# MQTT 连接需要在 worker 进程中建立，而不是在主进程中
preload_app = False
max_requests = int(os.getenv("GUNICORN_MAX_REQUESTS", "1000"))  # 每个 worker 处理请求数后重启
max_requests_jitter = int(os.getenv("GUNICORN_MAX_REQUESTS_JITTER", "50"))  # 随机抖动，避免同时重启

# 安全配置
limit_request_line = 4094
limit_request_fields = 100
limit_request_field_size = 8190

# 优雅重启
graceful_timeout = int(os.getenv("GUNICORN_GRACEFUL_TIMEOUT", "30"))

def on_starting(server):
    """服务器启动时调用"""
    server.log.info("Gunicorn 服务器正在启动...")

def on_reload(server):
    """重载时调用"""
    server.log.info("Gunicorn 服务器正在重载...")

def when_ready(server):  
    """服务器就绪时调用"""
    server.log.info(f"Gunicorn 服务器已就绪，监听 {server.address}")

def on_exit(server):
    """服务器退出时调用"""
    server.log.info("Gunicorn 服务器正在退出...")

def post_fork(server, worker):
    """Worker 进程 fork 后调用"""
    # 这个钩子确保每个 worker 进程都有机会初始化
    # Django 的 ready() 方法应该会自动调用，但这里可以添加额外的日志
    server.log.info(f"Worker {worker.pid} 已启动，等待 Django 应用初始化...")

