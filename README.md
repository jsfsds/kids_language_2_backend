# 儿童第二语言学习系统（后端）

本仓库是儿童英语对话学习系统的后端服务，基于 Django + DRF + MQTT + LangChain/LangGraph。

## 项目状态（重要）

- `agent_system` 已进入**废弃/兼容保留**状态，不再作为主迭代模块。
- 当前主流程全部迁移到 `agent_system_v2`。
- 数据库结构已更新，详见：`.docs2/database_changed.md`。
- Agent 架构文档已更新到 `.docs2`（Main Conversation / Summary / Word Mastery 等）。

## 技术栈

- Python 3.10+
- Django 5.x + Django REST Framework
- PostgreSQL
- MQTT（EMQX，paho-mqtt v2 API）
- LangChain 1.x + LangGraph

## 目录结构

```text
kids_language_2/
├─ kids_language_2/            # Django 项目配置（settings/urls/db_router/gunicorn）
├─ user_system/                # 用户、词典、学习计划 HTTP API
├─ agent_system/               # 旧版 Agent（已废弃，兼容保留）
├─ agent_system_v2/            # 新版 Agent + MQTT 主流程（当前主线）
├─ .docs/                      # 历史文档
├─ .docs2/                     # 新版设计文档与 API 文档
├─ manage.py
└─ requirements.txt
```

## 本地开发启动

1. 创建并激活虚拟环境（Windows）

```bash
python -m venv .venv
.venv\Scripts\activate
```

2. 安装依赖

```bash
pip install -r requirements.txt
```

3. 配置环境变量

- 复制 `.env.example` 到 `.env`，并补全数据库、MQTT、模型 Key。

4. 迁移数据库

```bash
python manage.py migrate --database=default
```

仅在需要维护旧系统时才运行：

```bash
python manage.py migrate --database=legacy
```

5. 启动服务

```bash
python manage.py runserver
```

生产环境：

```bash
gunicorn -c kids_language_2/gunicorn_config.py kids_language_2.wsgi:application
```

## 数据库与路由说明

项目采用双库路由（见 `kids_language_2/db_router.py`）：

- `default`：`user_system`、`agent_system_v2`、Django 内置应用
- `legacy`：`agent_system`（仅兼容）

默认建议只关注 `default` 库；新功能不要落到 `agent_system`。

## MQTT v2 主流程（硬件侧必须对接）

后端启动后，会自动订阅以下主题：

- `device/agent_type`
- `device/object_detected_v2`
- `device/user_response_v2`
- `device/user_stop_v2`

对应响应主题（按 `device_id` 分发）：

- `server/device/{device_id}/agent_type/response`
- `server/device/{device_id}/object_detected/response_v2`
- `server/device/{device_id}/object_detected/agent_response_v2`（流式 + 完整）
- `server/device/{device_id}/user_response/response_v2`
- `server/device/{device_id}/user_response/agent_response_v2`（流式 + 完整）
- `server/device/{device_id}/user_stop/response_v2`

## 开发常用命令

```bash
python manage.py test
black .
flake8 .
```

## 关键文档导航

- 数据库变更：`.docs2/database_changed.md`
- MQTT API 参考：`.docs2/APIdoc/mqtt_API.md`
- Main Agent 设计：`.docs2/Main Conversation Agent设计.md`
- Word Mastery 设计：`.docs2/Word Mastery Agent设计.md`
- Summary 设计：`.docs2/Conversation Summary Agent设计.md`
- 硬件对接指南（本次新增）：`.docs2/hardware_mqtt_integration_guide.md`

## 迁移建议

若你是新接入开发者：

1. 优先阅读 `.docs2` 文档，不要以 `.docs` 的旧说明作为实现依据。
2. 新增接口或消息协议时，仅在 `agent_system_v2` 上扩展。
3. 提交前至少跑通 `black .`、`flake8 .`、`python manage.py test`。
