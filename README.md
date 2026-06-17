# Kids Language 2 Backend

儿童第二语言学习产品后端。这个项目完成于 **2025 年 11 月 - 2026 年 2 月**，核心目标是为一套“智能硬件 + 儿童英语对话 + 个性化学习进度”的课程产品提供后端能力。

项目使用 Django / Django REST Framework 承载账号、词典、学习计划和数据模型，使用 MQTT 对接硬件设备，使用 LangChain / LangGraph 组织可流式输出的 Agent 对话流程。当前主线实现位于 `agent_system_v2`，旧版 `agent_system` 仅作为兼容模块保留。

## 项目定位

这是一个产品项目的后端，不是单纯的 Agent Demo。系统面向的真实场景是：儿童拿着硬件设备接触生活中的物体，设备识别物体后通过 MQTT 触发后端，后端让物体“拟人化”并用简单英语与孩子对话，同时记录孩子的学习状态、单词掌握度和长期画像。

项目重点能力包括：

- 用户注册、JWT 登录、设备绑定和当前用户信息查询。
- 词典、章节、单词释义和用户学习计划管理。
- 硬件侧 MQTT 接入，支持物体识别、儿童语音文本回复、对话停止等事件。
- 基于 LangChain / LangGraph 的主对话 Agent，支持流式 token 返回。
- 命名 Agent、主对话 Agent、单词掌握度 Agent、长期记忆 Summary Agent 的分工协作。
- 输入/输出安全 Guardrails、物体信息注入、人格模板注入、学习词汇注入、儿童画像注入。
- PostgreSQL 双库路由，保留 legacy Agent 数据，同时让 v2 流程落到新库。

## 技术栈

- Python 3.10+
- Django 5.x
- Django REST Framework
- Simple JWT
- PostgreSQL
- paho-mqtt 2.x
- LangChain 1.x / LangGraph
- LangGraph PostgreSQL Checkpointer
- Pydantic
- python-dotenv

## 目录结构

```text
kids_language_2/
├── kids_language_2/          # Django 项目配置：settings、urls、db_router、gunicorn
├── user_system/              # 用户、设备、词典、章节、学习计划、学习进度
├── agent_system/             # legacy Agent 流程，保留兼容，不作为当前主线
├── agent_system_v2/          # 当前主线：MQTT、Agent、Middleware、Persona、v2 数据模型
├── manage.py
├── requirements.txt
└── .env.example
```

`.docs/` 和 `.docs2/` 是历史文档目录，已在 `.gitignore` 中忽略，不作为 GitHub 展示的主要入口。

## 整体架构

```mermaid
flowchart LR
    Device["硬件设备 / 语音与物体识别"] --> MQTT["MQTT Broker"]
    MQTT --> Handlers["agent_system_v2.mqtt_handlers"]
    Handlers --> UserDB["user_system 学习数据"]
    Handlers --> Agent["LangGraph Main Agent"]
    Agent --> MW["Middleware Pipeline"]
    MW --> LLM["Zhipu / Minimax 模型"]
    Agent --> Checkpoint["PostgreSQL Checkpointer"]
    Handlers --> ConvDB["agent_system_v2 对话与记忆数据"]
    Handlers --> MQTT
    Web["Web / App 客户端"] --> REST["Django REST API"]
    REST --> UserDB
```

### Django 分层

- `kids_language_2/settings.py`：项目配置、JWT、CORS、双 PostgreSQL 数据库、MQTT 参数。
- `kids_language_2/db_router.py`：按 app label 路由数据库。
- `user_system`：产品后台数据核心，包括用户、词典、学习计划、章节进度。
- `agent_system_v2`：当前 Agent 主流程，包括 MQTT 订阅、消息处理、Agent 构建、Middleware 和定时任务。
- `agent_system`：早期版本，保留旧数据结构和旧 Agent 服务。

### 数据库路由

项目使用两个 PostgreSQL 数据库：

- `default`：`user_system`、`agent_system_v2` 和 Django 内置应用。
- `legacy`：`agent_system` 旧版应用。

这样可以保留早期实验数据和旧流程，又能让当前 v2 流程在新表结构上演进。

## Agent 设计

当前主线在 `agent_system_v2`。

### Main Agent

入口：`agent_system_v2/agents/main_agent.py`

职责：

- 使用 `create_agent` 构建 LangGraph Agent。
- 通过 PostgreSQL Checkpointer 保存对话状态。
- 使用结构化输出 `MainAgentResponse`，返回 `ai_message`、`words_used_id`、`ai_mood`。
- 支持 MQTT 侧流式 token 回调，给硬件端更快的响应体验。

### Middleware Pipeline

主 Agent 运行前后会经过一组 Middleware：

- `BeforeGuardrailsMiddleware`：检测儿童输入是否安全。
- `ObjectInfoMiddleware`：注入当前物体身份、英文身份、章节描述；缺失时调用命名 Agent 生成。
- `ObjectPersonaMiddleware`：为物体随机或复用 1-12 号人格模板。
- `StudyMiddleware`：从用户当前学习计划中选取候选词，注入词汇教学约束。
- `ChildrenInfoMiddleware`：读取长期记忆，按孩子画像调节对话风格。
- `SummarizationMiddleware`：对长上下文做摘要压缩。
- `AfterGuardrailsMiddleware`：检查模型输出是否适合儿童。

### 子 Agent

- `Naming Agent`：当数据库没有物体身份时，为物体生成中文身份、英文身份和简介。
- `Word Mastery Agent`：根据 AI 上一轮话术、孩子回复和目标单词，评估 recognition / usage / fluency / confidence。
- `Summary Agent`：对一次会话做保守总结，更新儿童长期画像，包括性格、兴趣、激励方式和英语等级。

## 数据模型设计

### user_system

| 模型 | 数据表 | 作用 |
| --- | --- | --- |
| `User` | `user` | 自定义用户，UUID 主键，保存设备 ID、当前章节类型、电量等信息。 |
| `Dictionary` | `dictionaries` | 词典/课程包，包含名称、封面、描述、章节数量。 |
| `Word` | `words` | 单词主表，按英文单词唯一索引。 |
| `WordMeaning` | `words_meanings` | 单词释义，支持同一单词多个词性和释义。 |
| `DictWordMeaning` | `dict_word_meanings` | 词典、单词和释义的多对多映射，并保存排序。 |
| `DictChapter` | `dict_chapter` | 词典章节结构，定义每个章节包含哪些单词释义。 |
| `UserStudyPlan` | `user_study_plan` | 用户选择某个词典后生成的章节级学习计划。 |
| `UserOngoingPlan` | `user_ongoing_plan` | 用户当前学习词的明细状态，记录 `not_started`、`learning`、`review_due`、`mastered`。 |

学习计划的核心关系是：

```text
Dictionary -> DictChapter -> DictWordMeaning -> Word / WordMeaning
User -> UserStudyPlan -> UserOngoingPlan
```

`UserOngoingPlan` 会被 Agent 用作候选词池，单词通过 Word Mastery 评估后推进学习状态，并根据规则冻结一段时间，避免短时间重复刷同一批词。

### agent_system_v2

| 模型 | 数据表 | 作用 |
| --- | --- | --- |
| `Conversation` | `conversations` | 设备、用户、物体和章节维度的对话会话，保存物体身份、人格、会面次数和活跃状态。 |
| `Message` | `messages` | 对话消息，区分 `ai` / `human`，保存 AI 使用过的学习词和 mood。 |
| `AiMood` | `ai_mood` | AI 可选情绪配置。 |
| `PresetObjectIdentification` | `preset_object_identification` | 预设物体身份映射，减少常见物体的动态命名成本。 |
| `AgentSystemPrompt` | `agent_system_prompt` | 章节/主题维度的系统提示词配置。 |
| `LongtermMemory` | `longterm_memories` | 儿童长期画像，保存性格、兴趣、激励方式、英语水平。 |
| `WordsMastery` | `words_mastery` | 每次会面中的单词掌握度评估结果。 |

### legacy agent_system

旧版模型包括 `Conversation`、`LongTermMemory`、`Message`、`PresetObjectIdentification`、`AgentSystemPrompt` 等。该模块保留给旧数据库和历史流程，不建议继续扩展新功能。

## API 接口设计

REST API 主要服务用户系统和学习计划；Agent v2 主链路主要通过 MQTT 与硬件通信。

### 认证

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| `POST` | `/api/user/auth/register/` | 用户注册，返回用户信息和 JWT。 |
| `POST` | `/api/user/auth/login/` | 用户登录，返回用户信息和 JWT。 |
| `POST` | `/api/user/auth/logout/` | 用户登出，可提交 refresh token。 |
| `GET` | `/api/user/auth/me/` | 获取当前登录用户。 |
| `POST` | `/api/auth/token/` | Simple JWT 原生 token 获取接口。 |
| `POST` | `/api/auth/token/refresh/` | Simple JWT refresh 接口。 |

鉴权方式：

```http
Authorization: Bearer <access_token>
```

### 用户与设备

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| `POST` | `/api/user/device/bind/` | 将当前用户与硬件 `device_id` 绑定。 |

请求示例：

```json
{
  "device_id": "device_001"
}
```

### 词典与章节

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| `GET` | `/api/user/dictionaries/` | 获取所有词典/课程包。 |
| `GET` | `/api/user/dictionaries/<dict_id>/words/` | 获取词典下所有单词和释义。 |
| `GET` | `/api/user/dictionaries/<dict_id>/chapters/words/` | 按章节获取词典单词。 |

### 学习计划

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| `PUT` | `/api/user/study-plan/select/` | 选择/切换词典，并生成章节学习计划。 |
| `PUT` | `/api/user/study-plan/delete/` | 删除指定词典对应的学习计划。 |
| `GET` | `/api/user/study-plan/progress/?dict_id=<id>` | 获取学习计划进度和单词状态。 |
| `POST` | `/api/user/study-plan/update-percentage/` | 重新计算当前用户学习进度百分比。 |

选择学习计划示例：

```json
{
  "dict_id": 1
}
```

## MQTT 协议设计

后端启动时会在 `AgentSystemV2Config.ready()` 中初始化 MQTT v2 客户端并订阅主题。

### 设备上行主题

| 主题 | 作用 |
| --- | --- |
| `device/agent_type` | 更新用户当前章节类型 `chapter_type` 和设备电量。 |
| `device/object_detected_v2` | 硬件识别到物体，触发或恢复一次对话。 |
| `device/user_response_v2` | 儿童回复文本进入后端，触发消息保存、单词掌握评估和下一轮 AI 回复。 |
| `device/user_stop_v2` | 儿童结束对话，触发长期记忆 Summary。 |

### 后端下行主题

| 主题 | 作用 |
| --- | --- |
| `server/device/{device_id}/agent_type/response` | 章节类型更新结果。 |
| `server/device/{device_id}/object_detected/response_v2` | 物体识别事件处理结果。 |
| `server/device/{device_id}/object_detected/agent_response_v2` | 物体识别后 AI 回复，包含 stream / complete / error。 |
| `server/device/{device_id}/user_response/response_v2` | 儿童回复事件处理结果，包含单词掌握度结果。 |
| `server/device/{device_id}/user_response/agent_response_v2` | 儿童回复后的 AI 回复，包含 stream / complete / error。 |
| `server/device/{device_id}/user_stop/response_v2` | 对话结束与长期记忆更新结果。 |

### 对话流程

```text
1. 设备发送 device/agent_type，后端记录章节类型和电量。
2. 设备发送 device/object_detected_v2，后端查找用户、物体身份、学习计划并启动 Main Agent。
3. 后端向 agent_response_v2 流式发送 AI 文本，并在 complete 消息中返回完整结构化结果。
4. 设备发送 device/user_response_v2，后端保存儿童消息，必要时调用 Word Mastery Agent。
5. Main Agent 根据儿童回复和候选词继续生成下一轮对话。
6. 设备发送 device/user_stop_v2，后端关闭会话并调用 Summary Agent 更新长期记忆。
```

## 学习状态推进

单词状态保存在 `UserOngoingPlan.learned_type`：

```text
not_started -> learning -> review_due -> mastered
```

推进规则：

- 当 Word Mastery Agent 判断通过时，单词进入下一阶段。
- `learning` 阶段冻结 24 小时后解冻。
- `review_due` 阶段冻结 3 天后解冻。
- `mastered` 阶段表示掌握，默认不再进入候选词池。

后台定时任务每 30 分钟执行一次：

- 解冻到期单词。
- 重新计算学习计划 `learned_percentage`。

## 本地启动

1. 创建虚拟环境：

```bash
python -m venv .venv
.venv\Scripts\activate
```

2. 安装依赖：

```bash
pip install -r requirements.txt
```

3. 配置环境变量：

```bash
copy .env.example .env
```

至少需要配置：

- `SECRET_KEY`
- `DB_NAME` / `DB_USER` / `DB_PASSWORD` / `DB_HOST` / `DB_PORT`
- `DB_URI`
- `MQTT_BROKER_HOST` / `MQTT_BROKER_PORT`
- `ZHIPU_API_KEY`
- `MINIMAX_API_KEY`，如果使用 Summary Agent 的 Minimax 配置

4. 执行迁移：

```bash
python manage.py migrate
```

如需维护旧版 `agent_system` 数据库，可单独对 legacy 数据库执行迁移。

5. 启动服务：

```bash
python manage.py runserver
```

服务启动后：

- REST API: `http://localhost:8000/`
- Django Admin: `http://localhost:8000/admin/`
- MQTT 客户端会自动尝试连接配置的 Broker。

## 安全与配置

- API Key 不应写入代码，统一通过 `.env` 注入。
- `SECRET_KEY` 必须通过环境变量提供，仓库中不保留默认密钥。
- `.env`、虚拟环境、编辑器缓存、`.docs/`、`.docs2/` 已加入 `.gitignore`。
- GitHub 展示时建议只保留必要源码、README 和 `.env.example`，历史设计文档可在本地保留。

## 代码质量

```bash
python manage.py test
black .
flake8 .
```

## 当前状态

- `agent_system_v2` 是当前主线。
- `agent_system` 是 legacy 兼容模块。
- REST API 主要覆盖用户、设备绑定、词典和学习计划。
- Agent v2 的产品主流程由 MQTT 驱动，适合硬件设备接入。
