# 儿童第二语言学习系统 - 后端服务

这是一个全栈儿童第二语言学习产品的后端系统，支持实体玩具与后台系统的MQTT通信，以及基于LangChain的AI Agent对话功能。

## 📋 目录

- [系统要求](#系统要求)
- [部署流程](#部署流程)
  - [1. PostgreSQL 数据库安装](#1-postgresql-数据库安装)
  - [2. EMQX MQTT Broker 部署](#2-emqx-mqtt-broker-部署)
  - [3. Python 环境配置](#3-python-环境配置)
  - [4. 环境变量配置](#4-环境变量配置)
  - [5. 数据库迁移](#5-数据库迁移)
  - [6. 启动服务](#6-启动服务)
- [API 文档](#api-文档)
- [项目结构](#项目结构)
- [技术栈](#技术栈)

## 🖥️ 系统要求

- **操作系统**: Windows 10/11, macOS, 或 Linux
- **Python**: 3.10 或更高版本
- **PostgreSQL**: 14 或更高版本
- **Docker**: 用于运行 EMQX（如果使用Docker部署）
- **Git**: 用于克隆项目

## 🚀 部署流程

### 1. PostgreSQL 数据库安装

#### Windows 系统

1. **下载 PostgreSQL**
   - 访问 [PostgreSQL 官网](https://www.postgresql.org/download/windows/)
   - 下载并运行 PostgreSQL Windows 安装程序

2. **安装步骤**
   - 运行安装程序，选择安装路径（建议默认）
   - 设置 PostgreSQL 超级用户密码（记住这个密码，后续配置需要）
   - 选择端口（默认5432）
   - 选择数据库区域设置（建议选择"Chinese, China"）

3. **创建数据库**
   ```sql
   -- 使用 psql 命令行工具或 pgAdmin
   CREATE DATABASE kids_language_db;
   ```

#### macOS 系统

```bash
# 使用 Homebrew 安装
brew install postgresql@14

# 启动 PostgreSQL 服务
brew services start postgresql@14

# 创建数据库
createdb kids_language_db
```

#### Linux 系统（Ubuntu/Debian）

```bash
# 安装 PostgreSQL
sudo apt update
sudo apt install postgresql postgresql-contrib

# 启动服务
sudo systemctl start postgresql
sudo systemctl enable postgresql

# 切换到 postgres 用户并创建数据库
sudo -u postgres psql
CREATE DATABASE kids_language_db;
\q
```

### 2. EMQX MQTT Broker 部署

#### 使用 Docker 部署（推荐）

1. **拉取 EMQX 镜像**
   ```bash
   docker pull emqx/emqx:latest
   ```

2. **运行 EMQX 容器**
   ```bash
   docker run -d \
     --name emqx \
     -p 1883:1883 \
     -p 8083:8083 \
     -p 8084:8084 \
     -p 8883:8883 \
     -p 18083:18083 \
     emqx/emqx:latest
   ```

3. **验证 EMQX 运行状态**
   - 访问 Web 管理界面: http://localhost:18083
   - 默认用户名: `admin`
   - 默认密码: `public`
   - 首次登录后请修改密码

4. **配置说明**
   - **1883**: MQTT TCP 端口（本系统使用）
   - **8083**: MQTT WebSocket 端口
   - **8084**: MQTT WebSocket SSL 端口
   - **8883**: MQTT SSL 端口
   - **18083**: Web 管理界面端口

#### 本地安装（可选）

- 访问 [EMQX 官网](https://www.emqx.io/zh/downloads) 下载对应平台的安装包
- 按照官方文档进行安装和配置

### 3. Python 环境配置

1. **克隆项目**
   ```bash
   git clone <repository-url>
   cd kids_language_2
   ```

2. **创建虚拟环境**
   ```bash
   # Windows
   python -m venv venv
   venv\Scripts\activate

   # macOS/Linux
   python3 -m venv venv
   source venv/bin/activate
   ```

3. **安装依赖**
   ```bash
   pip install -r requirements.txt
   ```

### 4. 环境变量配置

1. **创建 `.env` 文件**
   在项目根目录创建 `.env` 文件（可参考 `.docs/envexample.md`）

2. **配置数据库连接**
   ```env
   # ==================== 数据库配置 ====================
   DB_ENGINE=django.db.backends.postgresql
   DB_NAME=kids_language_db
   DB_USER=postgres
   DB_PASSWORD=你的PostgreSQL密码
   DB_HOST=localhost
   DB_PORT=5432
   ```

3. **配置 MQTT Broker**
   ```env
   # ==================== MQTT 配置 ====================
   MQTT_BROKER_HOST=localhost
   MQTT_BROKER_PORT=1883
   MQTT_BROKER_USERNAME=
   MQTT_BROKER_PASSWORD=
   MQTT_KEEPALIVE=60
   MQTT_CLIENT_ID_PREFIX=kids_language_server
   ```
   
   > **注意**: 如果 EMQX 设置了用户名密码，请在 `MQTT_BROKER_USERNAME` 和 `MQTT_BROKER_PASSWORD` 中填写。

4. **配置 Siliconflow 大模型 API**
   
   - 访问 [硅基流动 Siliconflow 平台](https://siliconflow.cn/)
   - 注册账号并登录
   - 在控制台获取 API Key
   - 配置环境变量：
   
   ```env
   # ==================== SILICONFLOW大模型连接配置 ====================
   SILICONFLOW_API_KEY=你的API_Key
   SILICONFLOW_API_BASE=https://api.siliconflow.cn/v1
   ```

5. **配置 LangChain 上下文存储**
   ```env
   # ==================== LangChain上下文存储 ====================
   DB_URI=postgresql://postgres:你的密码@localhost:5432/kids_language_db?sslmode=disable
   ```
   
   > **格式说明**: `postgresql://用户名:密码@主机:端口/数据库名?sslmode=disable`

6. **配置 LangSmith 监控（可选）**
   ```env
   # ==================== LangSmith监控 ====================
   LANGSMITH_API_KEY=你的LangSmith_API_Key
   LANGSMITH_TRACING=true
   LANGSMITH_PROJECT=kid_language
   LANGSMITH_ENDPOINT=https://api.smith.langchain.com
   ```
   
   > **注意**: LangSmith 是 LangChain 的可选监控工具，如果不使用可以删除这些配置。

7. **配置 CORS（跨域）**
   ```env
   # ==================== CORS 配置 ====================
   CORS_ALLOWED_ORIGINS=http://localhost:3000,http://127.0.0.1:3000,http://localhost:5173
   ```

8. **配置 Django 密钥（生产环境必填）**
   ```env
   SECRET_KEY=你的Django密钥（生产环境请使用强随机字符串）
   DEBUG=True
   ALLOWED_HOSTS=localhost,127.0.0.1
   ```

### 5. 数据库迁移

1. **运行数据库迁移**
   ```bash
   python manage.py migrate
   ```

2. **创建超级用户（可选）**
   ```bash
   python manage.py createsuperuser
   ```
   
   用于访问 Django 管理后台 (http://localhost:8000/admin/)

3. **初始化 AI 心情数据（可选）**
   
   如果需要预设的 AI 心情数据，可以通过 Django 管理后台或直接执行 SQL 插入。

### 6. 启动服务

#### 开发环境

1. **启动开发服务器**
   ```bash
   python manage.py runserver
   ```

2. **验证服务**
   - API 服务地址: http://localhost:8000
   - Django 管理后台: http://localhost:8000/admin/
   - API 文档: 参考 `.docs/APIdoc/` 目录下的文档

3. **检查 MQTT 连接**
   - 查看控制台日志，确认 MQTT 客户端已连接
   - 日志应显示: `MQTT 客户端已连接到 localhost:1883`
   - 日志应显示: `Agent System 应用已初始化，MQTT 主题订阅完成`

#### 生产环境（使用 Gunicorn）

1. **使用配置文件启动（推荐）**
   ```bash
   gunicorn -c kids_language_2/gunicorn_config.py kids_language_2.wsgi:application
   ```

2. **使用命令行参数启动**
   ```bash
   gunicorn kids_language_2.wsgi:application \
     --bind 0.0.0.0:8000 \
     --workers 4 \
     --timeout 120 \
     --access-logfile - \
     --error-logfile - \
     --log-level info
   ```

3. **使用环境变量配置（可选）**
   
   在 `.env` 文件中添加以下配置：
   ```env
   # ==================== Gunicorn 配置 ====================
   GUNICORN_BIND=0.0.0.0:8000
   GUNICORN_WORKERS=4
   GUNICORN_WORKER_CLASS=sync
   GUNICORN_TIMEOUT=120
   GUNICORN_KEEPALIVE=5
   GUNICORN_LOG_LEVEL=info
   GUNICORN_MAX_REQUESTS=1000
   GUNICORN_GRACEFUL_TIMEOUT=30
   ```

4. **使用 systemd 管理服务（Linux）**
   
   创建 `/etc/systemd/system/kids_language.service`：
   ```ini
   [Unit]
   Description=Kids Language Gunicorn daemon
   After=network.target

   [Service]
   User=your_user
   Group=your_group
   WorkingDirectory=/path/to/kids_language_2
   Environment="PATH=/path/to/venv/bin"
   ExecStart=/path/to/venv/bin/gunicorn \
     -c kids_language_2/gunicorn_config.py \
     kids_language_2.wsgi:application

   [Install]
   WantedBy=multi-user.target
   ```
   
   然后启动服务：
   ```bash
   sudo systemctl daemon-reload
   sudo systemctl start kids_language
   sudo systemctl enable kids_language
   ```

5. **生产环境注意事项**
   - 确保 `DEBUG=False` 在 `.env` 文件中
   - 设置强密码的 `SECRET_KEY`
   - 配置正确的 `ALLOWED_HOSTS`（包含服务器域名或IP）
   - 建议使用 Nginx 作为反向代理
   - 确保 MQTT Broker 和 PostgreSQL 服务正常运行

## 📚 API 文档

详细的 API 文档请参考：

- **用户系统 API**: [`.docs/APIdoc/user_API.md`](.docs/APIdoc/user_API.md)
- **Agent 系统 API**: [`.docs/APIdoc/agent_API.md`](.docs/APIdoc/agent_API.md)

### MQTT 主题说明

系统会自动订阅以下 MQTT 主题：

- `device/agent_type` - 设备上报 Agent 类型
- `device/object_detected` - 物体识别触发对话
- `device/user_response` - 用户响应触发对话
- `device/user_stop` - 用户停止对话

响应主题格式: `server/device/{device_id}/{topic}/response`

## 📁 项目结构

```
kids_language_2/
├── agent_system/          # Agent 系统应用
│   ├── agents/            # Agent 实现
│   │   ├── conversation_summary_agent.py  # 对话总结生成
│   │   └── word_mastery_agent.py          # 单词掌握度判断
│   ├── mqtt_client.py    # MQTT 客户端
│   ├── mqtt_handlers.py  # MQTT 消息处理
│   ├── agent_service.py  # 主 Agent 服务
│   └── models.py         # 数据模型
├── user_system/           # 用户系统应用
│   ├── models.py         # 数据模型
│   ├── views.py          # API 视图
│   └── serializers.py    # 序列化器
├── kids_language_2/      # Django 项目配置
│   ├── settings.py       # 项目设置
│   └── urls.py           # URL 路由
├── .docs/                # 文档目录
│   └── APIdoc/           # API 文档
├── requirements.txt       # Python 依赖
└── manage.py            # Django 管理脚本
```

## 🛠️ 技术栈

### 后端框架
- **Django 5.2** - Web 框架
- **Django REST Framework** - RESTful API
- **PostgreSQL** - 关系型数据库

### AI & 对话
- **LangChain 1.0** - AI 应用开发框架
- **LangGraph** - 状态机式 Agent 编排
- **Siliconflow** - 大模型 API 服务（DeepSeek V3.1）

### 物联网通信
- **EMQX** - MQTT Broker
- **paho-mqtt** - MQTT 客户端库

### 认证与安全
- **JWT (Simple JWT)** - Token 认证
- **CORS** - 跨域资源共享

### 开发工具
- **python-dotenv** - 环境变量管理
- **pydantic** - 数据验证
- **LangSmith** - LangChain 监控（可选）

## 🧪 MQTT 测试工具

### WebSocket 连接测试

EMQX 支持 WebSocket 连接，你可以使用以下工具在浏览器中测试 MQTT 连接：

1. **MQTT.js + 浏览器控制台**
   ```javascript
   // 在浏览器控制台中运行
   const mqtt = require('mqtt');
   const client = mqtt.connect('ws://localhost:8083/mqtt');
   
   client.on('connect', () => {
     console.log('已连接到 EMQX');
     client.subscribe('device/object_detected');
   });
   
   client.on('message', (topic, message) => {
     console.log('收到消息:', topic, message.toString());
   });
   ```

2. **在线 MQTT 客户端工具**
   - [MQTTX Web](https://mqttx.app/web) - 浏览器版 MQTT 客户端
   - [HiveMQ WebSocket Client](http://www.hivemq.com/demos/websocket-client/)
   
   连接配置：
   - **Broker URL**: `ws://localhost:8083/mqtt`（非SSL）或 `wss://localhost:8084/mqtt`（SSL）
   - **Client ID**: 任意唯一标识符
   - **Username/Password**: 如果EMQX设置了认证，填写相应信息

3. **测试主题**
   - 订阅主题: `server/device/{device_id}/object_detected/response`
   - 发布主题: `device/object_detected`
   - 消息格式: `{"device_id": "test_device", "object_name": "apple"}`

### 后端 MQTT 连接

后端服务使用 TCP 连接（端口 1883），这是服务器端的标准做法，无需修改。WebSocket 主要用于前端和测试场景。

## 🔧 常见问题

### 1. MQTT 连接失败

**问题**: 日志显示 `MQTT 客户端连接失败`

**解决方案**:
- 确认 EMQX 容器正在运行: `docker ps | grep emqx`
- 检查端口 1883 是否被占用
- 确认 `.env` 文件中的 `MQTT_BROKER_HOST` 和 `MQTT_BROKER_PORT` 配置正确

### 2. 数据库连接失败

**问题**: `django.db.utils.OperationalError: could not connect to server`

**解决方案**:
- 确认 PostgreSQL 服务正在运行
- 检查 `.env` 文件中的数据库配置（用户名、密码、数据库名）
- 确认数据库 `kids_language_db` 已创建

### 3. Siliconflow API 调用失败

**问题**: `ValueError: SILICONFLOW_API_KEY 和 SILICONFLOW_API_BASE 必须在环境变量中设置`

**解决方案**:
- 确认 `.env` 文件中已配置 `SILICONFLOW_API_KEY`
- 确认 API Key 有效（在 Siliconflow 控制台检查）
- 重启 Django 服务以加载新的环境变量

### 4. 找不到 long_term_memory 记录

**问题**: 日志显示 `未找到long_term_memory记录，跳过更新`

**解决方案**:
- 这是正常情况，表示该用户和物体的组合还没有长期记忆记录
- 长期记忆记录会在首次对话时自动创建

## 📝 开发说明

### 运行测试

```bash
python manage.py test
```

### 代码格式化

```bash
black .
```

### 代码检查

```bash
flake8 .
```

## 📄 许可证

[在此添加许可证信息]

## 👥 贡献

[在此添加贡献指南]

---

**注意**: 本系统依赖多个外部服务，请确保所有服务正常运行后再进行开发或部署。

