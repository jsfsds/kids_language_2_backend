# Agent System 详细设计文档

> 本文档详细描述了儿童第二语言学习玩具后台系统中 Agent 模块的设计架构、数据流和实现细节。

## 目录

1. [系统概述](#1-系统概述)
2. [Agent 架构总览](#2-agent-架构总览)
3. [主对话 Agent](#3-主对话-agent)
4. [单词掌握度判断 Agent](#4-单词掌握度判断-agent)
5. [对话总结生成 Agent](#5-对话总结生成-agent)
6. [数据库模型](#6-数据库模型)
7. [MQTT 消息流](#7-mqtt-消息流)
8. [当前设计的局限性](#8-当前设计的局限性)
9. [重构建议](#9-重构建议)

---

## 1. 系统概述

### 1.1 产品背景

本系统是一个儿童英语口语学习平台的后台服务，采用"物国（Thingdom）"的故事世界观。系统通过以下方式实现沉浸式学习：

- **实体玩具端**：儿童手持类似听诊器的工具，扫描周围物体
- **YOLO模型**：识别物体并将其名称发送到后台
- **AI Agent**：赋予物体"物国"角色身份，用英语与儿童互动
- **学习计划**：根据用户选择的单词本动态调整教学内容

### 1.2 物国世界观

物国包含5个区域（对应5个学习模块）：

| 区域 | 英文名 | 学习阶段 | 主题 |
|------|--------|----------|------|
| 果灵平原 | Fruit Plains | 启蒙阶段 | 自然、色彩、形状 |
| 兽灵森林 | Beast Forest | 部落社会 | 尊重差异、合作 |
| 味匠山崖 | Food Cliffs | 工坊城镇 | 创造、动手、表达 |
| 旅路海洋 | Travel Seas | 文明城邦 | 规则、秩序、互助 |
| 学宫天空 | School Skies | 未来世界 | 学习与表达整合 |

### 1.3 技术栈

- **后端框架**：Django REST Framework
- **AI框架**：LangChain + LangGraph
- **LLM Provider**：Siliconflow API (DeepSeek-V3.1-Terminus)
- **数据库**：PostgreSQL（同时作为 LangGraph Checkpointer）
- **消息通信**：MQTT (EMQX Broker)
- **监控**：LangSmith（可选）

---

## 2. Agent 架构总览

### 2.1 三层 Agent 设计

```
┌─────────────────────────────────────────────────────────────────┐
│                        MQTT 消息层                               │
│  device/object_detected  │  device/user_response  │  device/user_stop │
└─────────────────────────────────────────────────────────────────┘
                              │
                              ▼
┌─────────────────────────────────────────────────────────────────┐
│                     mqtt_handlers.py                             │
│  • 消息解析与验证                                                │
│  • 数据库查询与准备                                              │
│  • Agent 调用协调                                                │
│  • 结果处理与响应                                                │
└─────────────────────────────────────────────────────────────────┘
                              │
          ┌───────────────────┼───────────────────┐
          │                   │                   │
          ▼                   ▼                   ▼
┌─────────────────┐ ┌─────────────────┐ ┌─────────────────┐
│   主对话 Agent   │ │ 单词掌握度 Agent │ │ 对话总结 Agent   │
│ agent_service.py│ │ word_mastery_   │ │ conversation_   │
│                 │ │ agent.py        │ │ summary_agent.py│
│ • 角色扮演对话   │ │ • 评估掌握度     │ │ • 生成中文总结   │
│ • 词汇融入       │ │ • 判断通过/未通过│ │ • 记录对话要点   │
│ • 状态持久化     │ │                 │ │                 │
└─────────────────┘ └─────────────────┘ └─────────────────┘
          │                   │                   │
          └───────────────────┼───────────────────┘
                              │
                              ▼
┌─────────────────────────────────────────────────────────────────┐
│                        PostgreSQL                                │
│  conversations │ messages │ long_term_memory │ user_ongoing_plan │
└─────────────────────────────────────────────────────────────────┘
```

### 2.2 Agent 职责分工

| Agent | 主要职责 | 调用时机 | 特点 |
|-------|----------|----------|------|
| 主对话 Agent | 生成英文对话回复，融入学习词汇 | 接口I（物体检测）和接口II（用户响应） | 有状态持久化（Checkpointer） |
| 单词掌握度 Agent | 判断儿童是否正确使用单词 | 接口II（用户响应后） | 无状态，单次调用 |
| 对话总结 Agent | 生成对话的中文摘要 | 接口III（用户停止对话） | 无状态，单次调用 |

---

## 3. 主对话 Agent

### 3.1 文件位置

```
agent_system/agent_service.py
```

### 3.2 Agent 职责

1. **角色扮演**：根据物体名称和岛屿类型，赋予物体一个"物国"角色身份
2. **英语对话**：用简单、清晰、符合儿童认知水平的英语与儿童交流
3. **词汇融入**：在对话中自然融入当前学习计划中的词汇
4. **情感表达**：根据对话内容表达适当的情绪（happy/excited/confused）
5. **上下文记忆**：通过 PostgreSQL Checkpointer 保持多轮对话的上下文

### 3.3 输入参数

```python
def invoke_agent(
    conversation_id: int,        # 对话ID，用作 thread_id 保持上下文
    device_id: str,              # 设备ID
    island_type: str,            # 当前岛屿类型（如 "Fruit Plains"）
    object_identification: str,  # 物体身份（可能为空，需要 Agent 创造）
    object_name: str,            # YOLO 识别的物体名称
    learning_requirements: str,  # 学习需求字符串（包含待学习/待复习词汇）
    system_prompt_1: str,        # 岛屿描述提示词
    system_prompt_2: str,        # 预留提示词2
    system_prompt_3: str,        # 预留提示词3
    system_prompt_4: str,        # 预留提示词4
    conversation_num: int,       # 与该物体的对话次数
    last_conversation_summary: str,  # 上次对话摘要
    is_first_talk: bool,         # 是否是本次会话的第一轮对话
    human_message: str           # 用户消息（接口I为None，接口II为实际语音转文字）
) -> AgentResponse
```

### 3.4 输出结构

```python
class AgentResponse(BaseModel):
    object_identification: str   # 物体的身份标识
    message: str                 # AI 生成的英文对话文本
    words_used: list[str]        # 本次使用的单词列表（1-2个）
    part_of_speech: list[str]    # 对应词性列表
    chinese_translation: list[str]  # 对应中文翻译列表
    ai_mood: str                 # AI心情（happy/excited/confused）
```

### 3.5 动态提示词机制

Agent 使用动态提示词（Dynamic System Prompt）机制，根据5种不同情况生成不同的系统提示词：

```
┌──────────────────────────────────────────────────────────────────────┐
│                        情况判断逻辑                                    │
├──────────────────────────────────────────────────────────────────────┤
│                                                                      │
│  情况1: is_first_talk=True AND conversation_num=1 AND no identity   │
│        → 儿童与物体初次见面，需要创造身份                               │
│                                                                      │
│  情况2: is_first_talk=True AND conversation_num=1 AND has identity  │
│        → 儿童与物体初次见面，使用预设身份                               │
│                                                                      │
│  情况3: is_first_talk=True AND conversation_num>1 AND has identity  │
│        → 儿童与物体再次见面，参考历史对话摘要                           │
│                                                                      │
│  情况4: is_first_talk=False AND conversation_num=1 AND has identity │
│        → 本次会话的后续对话，维持角色                                   │
│                                                                      │
│  情况5: is_first_talk=False AND conversation_num>1 AND has identity │
│        → 本次会话的后续对话，维持角色                                   │
│                                                                      │
└──────────────────────────────────────────────────────────────────────┘
```

### 3.6 静态提示词结构

```
┌────────────────────────────────────────────────────┐
│ 1. 你的身份与使命                                    │
│    - 描述 Agent 在系统中的角色                       │
│    - 儿童英语口语学习系统中的智能翻译官               │
└────────────────────────────────────────────────────┘
                    │
                    ▼
┌────────────────────────────────────────────────────┐
│ 2. 物国世界观                                        │
│    - 物国背景介绍                                    │
│    - 5个岛屿的简介                                   │
│    - 当前所在岛屿                                    │
└────────────────────────────────────────────────────┘
                    │
                    ▼
┌────────────────────────────────────────────────────┐
│ 3. 岛屿描述（可选）                                  │
│    - system_prompt_1 的内容                         │
└────────────────────────────────────────────────────┘
                    │
                    ▼
┌────────────────────────────────────────────────────┐
│ 4. 当前交互的物体                                    │
│    - object_name                                    │
└────────────────────────────────────────────────────┘
                    │
                    ▼
┌────────────────────────────────────────────────────┐
│ 5. 语言交互要求                                      │
│    - 使用英语对话                                    │
│    - 简单清晰的表达                                  │
│    - 温暖友好的语气                                  │
└────────────────────────────────────────────────────┘
                    │
                    ▼
┌────────────────────────────────────────────────────┐
│ 6. 词语建议                                          │
│    - learning_requirements 内容                     │
│    - 待学习和待复习词汇列表                          │
└────────────────────────────────────────────────────┘
                    │
                    ▼
┌────────────────────────────────────────────────────┐
│ 7. 输出要求                                          │
│    - 结构化输出格式说明                              │
└────────────────────────────────────────────────────┘
```

### 3.7 数据库交互

#### 3.7.1 读取操作

| 表名 | 读取字段 | 用途 |
|------|----------|------|
| `users` | `user_id`, `island_type` | 获取用户信息和当前岛屿 |
| `preset_object_identification` | `object_identification`, `description` | 获取预设物体身份 |
| `long_term_memory` | `conversation_num`, `last_conversation_summary` | 获取历史对话信息 |
| `agent_system_prompt` | `system_prompt_1-4` | 获取岛屿提示词 |
| `user_study_plan` | `is_activated`, `is_locked` | 获取学习计划状态 |
| `user_ongoing_plan` | `words`, `part_of_speech`, `chinese_translation`, `is_learned`, `reviewed_typed` | 获取词汇学习状态 |

#### 3.7.2 写入操作

| 表名 | 写入字段 | 触发条件 |
|------|----------|----------|
| `conversations` | 新建记录 | 物体检测时创建对话 |
| `conversations` | `object_identification` | Agent 创造新身份时更新 |
| `long_term_memory` | 新建/更新记录 | 物体检测时维护记忆 |
| `messages` | 新建记录（sender='ai'） | 每次 Agent 生成回复 |
| `ai_mood` | 读取 `mood_id` | 映射心情字符串到ID |

#### 3.7.3 Checkpointer（LangGraph 状态持久化）

```python
with PostgresSaver.from_conn_string(db_uri) as checkpointer:
    checkpointer.setup()  # 自动创建表（如果不存在）
    
    agent = create_agent(
        model=model,
        tools=[],
        response_format=ToolStrategy(AgentResponse),
        middleware=[dynamic_prompt_func],
        checkpointer=checkpointer  # PostgreSQL 持久化
    )
    
    config = {"configurable": {"thread_id": str(conversation_id)}}
    result = agent.invoke({"messages": [HumanMessage(content=user_message)]}, config)
```

**Checkpointer 表结构**（由 LangGraph 自动创建）：
- `checkpoints` - 存储状态快照
- `checkpoint_blobs` - 存储大型数据块
- `checkpoint_writes` - 存储待处理写入

---

## 4. 单词掌握度判断 Agent

### 4.1 文件位置

```
agent_system/agents/word_mastery_agent.py
```

### 4.2 Agent 职责

1. **分析用户响应**：解析儿童的语音转文字内容
2. **判断掌握度**：评估儿童是否正确使用了指定单词
3. **返回结果**：为每个单词返回 `is_passed` 布尔值

### 4.3 输入参数

```python
def invoke_word_mastery_agent(
    human_message: str,   # 用户的语音文本消息
    words_info: Dict[str, Optional[Dict[str, str]]]  # 单词信息字典
) -> WordMasteryResponse
```

**words_info 结构示例**：
```python
{
    "verb": {"word": "run", "chinese_translation": "跑"},
    "noun": {"word": "apple", "chinese_translation": "苹果"},
    "adjective": None,
    "exclamation": None,
    "discourse_marker": None,
    "adverb": None
}
```

### 4.4 输出结构

```python
class WordMasteryResponse(BaseModel):
    verb: Optional[Dict[str, Any]] = None
    noun: Optional[Dict[str, Any]] = None
    adjective: Optional[Dict[str, Any]] = None
    exclamation: Optional[Dict[str, Any]] = None
    discourse_marker: Optional[Dict[str, Any]] = None
    adverb: Optional[Dict[str, Any]] = None
```

**每个词性字段结构**：
```python
{
    "word": "apple",
    "chinese_translation": "苹果",
    "is_passed": True  # 或 False
}
```

### 4.5 评估标准

Agent 使用以下标准判断掌握度：

```
┌────────────────────────────────────────────────────┐
│ 掌握（is_passed=true）                              │
│ • 儿童在对话中正确使用了该单词                       │
│ • 表达清晰                                          │
│ • 使用场景恰当                                      │
└────────────────────────────────────────────────────┘

┌────────────────────────────────────────────────────┐
│ 未掌握（is_passed=false）                           │
│ • 儿童没有使用该单词                                │
│ • 使用错误                                          │
│ • 表达不清晰                                        │
└────────────────────────────────────────────────────┘
```

### 4.6 数据库交互

此 Agent 本身不直接与数据库交互。判断结果由 `mqtt_handlers.py` 处理：

| 操作 | 表名 | 条件 | 更新内容 |
|------|------|------|----------|
| 读取 | `user_ongoing_plan` | `user_id` + `words` + `part_of_speech` + `chinese_translation` | 获取当前学习状态 |
| 更新 | `user_ongoing_plan` | `is_passed=true` 且 `is_learned=false` | `is_learned=true`, `learned_time=now()` |
| 更新 | `user_ongoing_plan` | `is_passed=true` 且 `is_learned=true` 且 `reviewed_typed=1` | `reviewed_typed=2`, `is_reviewed=true` |

### 4.7 学习状态流转图

```
┌───────────────┐    pass     ┌───────────────┐    pass     ┌───────────────┐
│ 待学习         │ ─────────▶ │ 待复习         │ ─────────▶ │ 已掌握         │
│ is_learned=F  │            │ is_learned=T  │            │ is_reviewed=T │
│ reviewed_typed│            │ reviewed_typed│            │ reviewed_typed│
│ =0            │            │ =1            │            │ =2            │
└───────────────┘            └───────────────┘            └───────────────┘
```

---

## 5. 对话总结生成 Agent

### 5.1 文件位置

```
agent_system/agents/conversation_summary_agent.py
```

### 5.2 Agent 职责

1. **阅读对话历史**：处理本次对话的所有消息记录
2. **生成中文摘要**：生成50-150字的中文总结
3. **包含关键信息**：物体身份、对话主题、主要内容

### 5.3 输入参数

```python
def invoke_conversation_summary_agent(
    object_identification: str,      # 物体的身份标识
    messages: List[Dict[str, str]]   # 消息列表
) -> str
```

**messages 结构示例**：
```python
[
    {"sender": "ai", "message": "Hello! I'm Apple...", "created_at": "2024-01-01T10:00:00"},
    {"sender": "human", "message": "Hi apple!", "created_at": "2024-01-01T10:00:05"},
    {"sender": "ai", "message": "Nice to meet you!", "created_at": "2024-01-01T10:00:10"}
]
```

### 5.4 输出结构

```python
class ConversationSummaryResponse(BaseModel):
    summary: str   # 对话总结文本（中文）
```

### 5.5 总结要求

```
┌────────────────────────────────────────────────────┐
│ 总结内容要求：                                       │
│ 1. 必须包含物体的身份（物国中的角色）                 │
│ 2. 必须包含对话主题和主要内容                        │
│ 3. 使用简洁清晰的中文                               │
│ 4. 适合家长阅读                                     │
│ 5. 长度控制在 50-150 字                             │
│ 6. 如有用户信息（名字等），需包含                    │
└────────────────────────────────────────────────────┘
```

### 5.6 数据库交互

| 操作 | 表名 | 字段 | 说明 |
|------|------|------|------|
| 读取 | `messages` | `sender`, `message`, `created_at` | 按时间顺序获取消息 |
| 写入 | `conversations` | `conversation_summary`, `is_active=False` | 保存总结并标记结束 |
| 写入 | `long_term_memory` | `last_conversation_summary` | 更新长期记忆 |

---

## 6. 数据库模型

### 6.1 实体关系图

```
┌─────────────────────┐
│       User          │
│─────────────────────│
│ id (UUID PK)        │
│ username            │
│ device_id           │◀──────────┐
│ island_type         │           │
│ device_battery      │           │
└─────────────────────┘           │
         │                        │
         │ 1:N                    │
         ▼                        │
┌─────────────────────┐           │
│   Conversation      │           │
│─────────────────────│           │
│ id (PK)             │           │
│ user_id (FK)        │           │
│ device_id           │───────────┘
│ object_name         │
│ object_identification│
│ conversation_summary│
│ island_type         │
│ is_active           │
│ created_at          │
└─────────────────────┘
         │
         │ 1:N
         ▼
┌─────────────────────┐     ┌─────────────────────┐
│      Message        │     │      AiMood         │
│─────────────────────│     │─────────────────────│
│ id (PK)             │     │ id (PK)             │
│ user_id (FK)        │     │ mood                │
│ device_id           │     │ description         │
│ conversation_id (FK)│     └─────────────────────┘
│ sender (ai/human)   │              │
│ message             │              │
│ words_used (JSON)   │              │
│ mood_id (FK)        │──────────────┘
│ created_at          │
└─────────────────────┘

┌─────────────────────┐     ┌──────────────────────────┐
│  LongTermMemory     │     │ PresetObjectIdentification│
│─────────────────────│     │──────────────────────────│
│ id (PK)             │     │ id (PK)                  │
│ user_id (FK)        │     │ island_type              │
│ device_id           │     │ object_name              │
│ object_name         │     │ object_identification    │
│ object_identification│     │ description              │
│ island_type         │     └──────────────────────────┘
│ conversation_num    │
│ last_conversation_  │     ┌─────────────────────┐
│   summary           │     │ AgentSystemPrompt   │
│ created_at          │     │─────────────────────│
└─────────────────────┘     │ id (PK)             │
                            │ island_type (unique)│
                            │ system_prompt_1     │
                            │ system_prompt_2     │
                            │ system_prompt_3     │
                            │ system_prompt_4     │
                            │ created_at          │
                            │ updated_at          │
                            └─────────────────────┘
```

### 6.2 学习计划相关表

```
┌─────────────────────┐     ┌─────────────────────┐
│   UserStudyPlan     │     │  UserOngoingPlan    │
│─────────────────────│     │─────────────────────│
│ id (PK)             │◀───│ plan_id (FK)        │
│ user_id (FK)        │     │ id (PK)             │
│ dict_id (FK)        │     │ user_id (FK)        │
│ island_inner_id     │     │ words               │
│ is_activated        │     │ part_of_speech      │
│ is_locked           │     │ chinese_translation │
│ learned_percentage  │     │ is_learned          │
│ created_at          │     │ is_reviewed         │
│ updated_at          │     │ reviewed_typed      │
└─────────────────────┘     │ learned_time        │
                            │ reviewed_time       │
                            │ created_at          │
                            │ updated_at          │
                            └─────────────────────┘
```

---

## 7. MQTT 消息流

### 7.1 接口 I：物体检测触发对话

```
硬件设备                    MQTT Broker                    后台服务
    │                           │                              │
    │ device/object_detected    │                              │
    │ {device_id, object_name}  │                              │
    │ ─────────────────────────▶│                              │
    │                           │──────────────────────────────▶│
    │                           │                              │
    │                           │     1. 查询用户、物体身份     │
    │                           │     2. 创建 conversation     │
    │                           │     3. 更新 long_term_memory │
    │                           │     4. 生成 learning_requirements │
    │                           │     5. 查询 system_prompt    │
    │                           │                              │
    │                           │◀─────────────────────────────│
    │ server/device/{id}/       │ {status, agent_data}         │
    │ object_detected/response  │                              │
    │◀──────────────────────────│                              │
    │                           │                              │
    │                           │     6. 调用主对话 Agent      │
    │                           │     7. 处理 Agent 响应       │
    │                           │     8. 保存 message 到数据库 │
    │                           │                              │
    │                           │◀─────────────────────────────│
    │ server/device/{id}/       │ {object_identification,      │
    │ object_detected/          │  message, words, mood_id}    │
    │ agent_response            │                              │
    │◀──────────────────────────│                              │
```

### 7.2 接口 II：用户响应

```
硬件设备                    MQTT Broker                    后台服务
    │                           │                              │
    │ device/user_response      │                              │
    │ {device_id, conversation_id, │                           │
    │  human_audio_message,     │                              │
    │  verb, noun, adjective...}│                              │
    │ ─────────────────────────▶│                              │
    │                           │──────────────────────────────▶│
    │                           │                              │
    │                           │  1. 调用单词掌握度 Agent     │
    │                           │  2. 更新单词学习状态         │
    │                           │  3. 生成 learning_requirements │
    │                           │  4. 查询对话上下文           │
    │                           │                              │
    │                           │◀─────────────────────────────│
    │ server/device/{id}/       │ {agent_data, words_mastery}  │
    │ user_response/response    │                              │
    │◀──────────────────────────│                              │
    │                           │                              │
    │                           │  5. 调用主对话 Agent         │
    │                           │  6. 处理 Agent 响应          │
    │                           │  7. 保存 human 和 ai message │
    │                           │                              │
    │                           │◀─────────────────────────────│
    │ server/device/{id}/       │ {object_identification,      │
    │ user_response/            │  message, words, mood_id}    │
    │ agent_response            │                              │
    │◀──────────────────────────│                              │
```

### 7.3 接口 III：用户停止对话

```
硬件设备                    MQTT Broker                    后台服务
    │                           │                              │
    │ device/user_stop          │                              │
    │ {device_id, conversation_id} │                           │
    │ ─────────────────────────▶│                              │
    │                           │──────────────────────────────▶│
    │                           │                              │
    │                           │  1. 查询 conversation        │
    │                           │  2. 读取所有 messages        │
    │                           │  3. 调用对话总结 Agent       │
    │                           │  4. 保存 summary 到 conversation │
    │                           │  5. 更新 long_term_memory    │
    │                           │  6. 设置 is_active=false     │
    │                           │                              │
    │                           │◀─────────────────────────────│
    │ server/device/{id}/       │ {conversation_summary}       │
    │ user_stop/response        │                              │
    │◀──────────────────────────│                              │
```

---

## 8. 当前设计的局限性

### 8.1 架构层面问题

| 问题 | 描述 | 影响 |
|------|------|------|
| **全局变量传递上下文** | 使用 `_current_context` 全局变量传递动态提示词参数 | 线程不安全，多并发时可能混淆上下文 |
| **同步阻塞调用** | Agent 调用是同步的，在 MQTT handler 中阻塞执行 | 响应延迟大，无法流式输出 |
| **无流式输出** | 整个回复生成完成后才返回 | 用户等待时间长，体验差 |
| **提示词硬编码** | 提示词写死在代码中 | 修改需重新部署，不够灵活 |

### 8.2 Agent 设计问题

| 问题 | 描述 | 影响 |
|------|------|------|
| **无规划能力** | Agent 只是简单的 LLM 调用 + 结构化输出 | 无法处理复杂任务，无法自主决策 |
| **无 Tool 使用** | 当前 `tools=[]`，Agent 没有任何工具 | 无法执行查询、计算等操作 |
| **提示词过长** | 每次调用都传入完整的世界观描述 | Token 消耗大，可能超出上下文限制 |
| **词汇融入靠运气** | 只是在提示词中"建议"使用词汇 | 无法保证词汇一定被使用 |

### 8.3 性能问题

| 问题 | 描述 | 影响 |
|------|------|------|
| **第二轮后响应变慢** | Checkpointer 加载历史消息越来越多 | 上下文变长，推理时间增加 |
| **每次重建 Agent** | 每次调用都重新创建 Agent 实例 | 额外开销，无法复用 |
| **数据库查询分散** | 在 handler 中进行多次独立的数据库查询 | 数据库往返次数多 |

### 8.4 功能缺失

| 缺失功能 | 描述 |
|----------|------|
| **流式输出** | 无法边生成边输出，用户需等待完整回复 |
| **TodoList / 规划** | 无法管理复杂的多步骤任务 |
| **上下文窗口管理** | 没有自动总结或裁剪机制，历史消息无限累积 |
| **错误恢复** | 生成失败时没有重试或降级机制 |
| **A/B 测试** | 无法对不同提示词进行实验 |

---

## 9. 重构建议

### 9.1 是否建议使用 Deep Agent？

#### 结论：**建议采用 Deep Agent 的部分理念，但不必完全重构**

#### 原因分析：

**Deep Agent 的核心特性**：
1. **Planning Tool（规划工具）** - 任务分解和 TodoList
2. **Sub-Agents（子代理）** - 任务委托
3. **File System（文件系统）** - 上下文管理
4. **Detailed Prompts（详细提示词）** - 结构化指导

**你的项目特点**：
- 任务相对简单：对话生成、单词判断、总结生成
- 实时性要求高：硬件设备等待响应
- 角色固定：翻译官 + 物品角色
- 上下文有限：单次对话，有明确结束点

**建议的改进方向**：

### 9.2 推荐的重构方案

#### 方案 A：渐进式优化（推荐）

保持现有架构，针对性优化：

```python
# 1. 使用 LangGraph 的流式输出
async def invoke_agent_streaming(conversation_id: int, ...):
    async for chunk in agent.astream({...}, config):
        yield chunk["messages"][-1].content

# 2. 使用 LangGraph 的 InMemorySaver + PostgresSaver 组合
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.checkpoint.postgres import PostgresSaver

# 热数据用内存，冷数据用 PostgreSQL
checkpointer = CompositeCheckpointer(
    hot=InMemorySaver(),
    cold=PostgresSaver.from_conn_string(db_uri)
)

# 3. 添加上下文窗口管理中间件
from langgraph.prebuilt import create_react_agent
from langchain.memory import ConversationSummaryBufferMemory

# 自动总结超过阈值的历史消息
```

#### 方案 B：引入 Deep Agent 的部分组件

如果未来需要更复杂的功能：

```python
from deepagents import create_deep_agent
from deepagents.backends import StateBackend

# 使用 Deep Agent 的 TodoList 中间件
agent = create_deep_agent(
    model=model,
    backend=StateBackend(),
    tools=[
        vocabulary_lookup_tool,  # 查询词汇表
        learning_progress_tool,  # 查询学习进度
    ],
    system_prompt=system_prompt
)
```

### 9.3 具体优化建议

| 优先级 | 优化项 | 实现方式 | 预期效果 |
|--------|--------|----------|----------|
| P0 | 流式输出 | 使用 `agent.astream()` + WebSocket/SSE | 响应感知延迟从 3-5s 降到 < 1s |
| P0 | 异步处理 | 将 Agent 调用改为异步 | 不阻塞 MQTT handler |
| P1 | 上下文窗口管理 | 使用 `ConversationSummaryBufferMemory` | 防止上下文过长 |
| P1 | Agent 单例 | 复用 Agent 实例，只更新 thread_id | 减少创建开销 |
| P2 | Tool 化词汇查询 | 将词汇查询封装为 Tool | 更可靠的词汇融入 |
| P2 | 提示词外部化 | 提示词存储在数据库/配置文件 | 无需重新部署即可调整 |
| P3 | 引入 Planning | 使用 Deep Agent 的 TodoList | 支持复杂多步骤任务 |

### 9.4 流式输出改造示例

```python
# agent_service.py 改造
import asyncio
from typing import AsyncGenerator

async def invoke_agent_streaming(
    conversation_id: int,
    device_id: str,
    # ... 其他参数
) -> AsyncGenerator[str, None]:
    """流式调用 Agent，逐步返回生成内容"""
    
    # 准备上下文
    _current_context = {...}
    dynamic_prompt_func = create_dynamic_prompt_factory()
    
    model = ChatOpenAI(
        model="deepseek-ai/DeepSeek-V3.1-Terminus",
        streaming=True,  # 启用流式
        api_key=api_key,
        base_url=base_url
    )
    
    async with AsyncPostgresSaver.from_conn_string(db_uri) as checkpointer:
        agent = create_agent(
            model=model,
            tools=[],
            response_format=ToolStrategy(AgentResponse),
            middleware=[dynamic_prompt_func],
            checkpointer=checkpointer
        )
        
        config = {"configurable": {"thread_id": str(conversation_id)}}
        
        # 流式输出
        async for event in agent.astream_events(
            {"messages": [HumanMessage(content=user_message)]},
            config,
            version="v2"
        ):
            if event["event"] == "on_chat_model_stream":
                chunk = event["data"]["chunk"]
                if chunk.content:
                    yield chunk.content
```

### 9.5 MQTT 异步处理改造

```python
# mqtt_handlers.py 改造
import asyncio
from concurrent.futures import ThreadPoolExecutor

executor = ThreadPoolExecutor(max_workers=4)

def handle_device_object_detected(topic, payload):
    """同步入口，将实际处理委托给异步函数"""
    device_id = json.loads(payload).get('device_id')
    
    # 快速响应，确认收到请求
    _send_object_detected_response(device_id, "processing", "请求已收到，正在处理...")
    
    # 异步处理 Agent 调用
    asyncio.create_task(_async_handle_object_detected(topic, payload))

async def _async_handle_object_detected(topic, payload):
    """异步处理物体检测"""
    # ... 数据准备 ...
    
    # 流式调用 Agent
    full_response = ""
    async for chunk in invoke_agent_streaming(...):
        full_response += chunk
        # 可选：通过 WebSocket 实时推送 chunk
    
    # 处理完整响应
    response_data = _process_agent_response(full_response, ...)
    _send_agent_response(device_id, "success", "Agent生成回复成功", response_data)
```

---

## 附录

### A. 环境变量配置

```env
# LLM 配置
SILICONFLOW_API_KEY=your_api_key
SILICONFLOW_API_BASE=https://api.siliconflow.cn/v1

# 数据库配置
DB_URI=postgresql://postgres:password@localhost:5432/kids_language_db?sslmode=disable

# LangSmith 监控（可选）
LANGSMITH_TRACING=true
LANGSMITH_API_KEY=your_langsmith_key
LANGSMITH_PROJECT=kid_language
```

### B. 调试技巧

1. **查看 LangSmith 追踪**：访问 https://smith.langchain.com 查看每次 Agent 调用的详细日志
2. **PostgreSQL Checkpointer 表**：查询 `checkpoints` 表可以看到所有保存的状态
3. **MQTT 调试**：使用 EMQX Web UI（http://localhost:18083）查看消息流

### C. 参考资源

- [LangChain 官方文档](https://python.langchain.com/)
- [LangGraph 文档](https://langchain-ai.github.io/langgraph/)
- [Deep Agents 仓库](https://github.com/langchain-ai/deepagents)
- [EMQX MQTT Broker](https://www.emqx.io/)
