/**
 * PM2 进程管理配置文件
 * 用于生产环境部署
 * 
 * 使用方法：
 * pm2 start ecosystem.config.js
 * pm2 save
 * pm2 startup
 */

module.exports = {
  apps: [
    {
      name: 'kids_language_2',
      script: '.venv/bin/gunicorn',
      args: '-c kids_language_2/gunicorn_config.py kids_language_2.wsgi:application',
      cwd: '/opt/kids_language_2',  // 部署时修改为实际路径
      instances: 1,
      exec_mode: 'fork',
      autorestart: true,
      watch: false,
      max_memory_restart: '1G',
      min_uptime: '10s',
      max_restarts: 10,
      restart_delay: 4000,
      env: {
        NODE_ENV: 'production',
        PYTHONUNBUFFERED: '1',
      },
      // 日志配置
      error_file: './logs/pm2-error.log',
      out_file: './logs/pm2-out.log',
      log_date_format: 'YYYY-MM-DD HH:mm:ss Z',
      merge_logs: true,
      time: true,
      // 日志轮转
      log_type: 'json',
      // 健康检查（可选）
      // health_check_grace_period: 3000,
    },
  ],
};
