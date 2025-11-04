# ==================== 数据库配置 ====================
DB_ENGINE=...
DB_NAME=...
DB_USER=...
DB_PASSWORD=...
DB_HOST=...
DB_PORT=...

# ==================== CORS 配置 ====================
CORS_ALLOWED_ORIGINS=http://localhost:3000,http://127.0.0.1:3000,http://localhost:8000

# ==================== MQTT 配置 ====================
MQTT_BROKER_HOST=localhost
MQTT_BROKER_PORT=1883
MQTT_BROKER_USERNAME=
MQTT_BROKER_PASSWORD=
MQTT_KEEPALIVE=60
MQTT_CLIENT_ID_PREFIX=kids_language_server

# ==================== SILICONFLOW大模型连接配置 ====================
SILICONFLOW_API_KEY=your_api_key
SILICONFLOW_API_BASE=https://api.siliconflow.cn/v1

# ==================== LangChain上下文存储 ====================
DB_URI=postgresql://postgres:jsfsds1127@localhost:5432/kids_language_2?sslmode=disable


# ==================== LangSmith监控 ====================
LANGSMITH_API_KEY=xxx
LANGSMITH_TRACING=true
LANGSMITH_PROJECT=kid_language
LANGSMITH_ENDPOINT=https://api.smith.langchain.com