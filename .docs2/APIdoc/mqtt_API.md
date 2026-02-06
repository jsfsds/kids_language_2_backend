# MQTT API 文档

## MQTT 消息处理

### 1. 设备 Agent Type 上报

**主题：** `device/agent_type`

**消息方向：** 硬件设备 → 服务器

**消息格式（JSON）：**
```json
{
    "device_id": "string",
    "chapter_type": "string",
    "device_battery": number | null
}
```

**字段说明：**
- `device_id`: 设备ID（必需）
- `chapter_type`: 章节类型（必需）
- `device_battery`: 设备电量百分比（可选），如 `85.5` 表示 85.5%

**处理逻辑：**
- 服务器订阅该主题，接收硬件设备发送的 agent_type 信息
- 根据 `device_id` 在 `user` 表中查找绑定的用户
- 如果找到用户，更新该用户的 `chapter_type` 字段
- 如果提供了 `device_battery`，同时更新用户的 `device_battery` 字段
- 如果未找到绑定用户，记录警告日志
- **处理完成后，服务器会发送响应消息到响应主题**

**响应主题：** `server/device/{device_id}/agent_type/response`

**响应消息格式（JSON）：**

成功响应：
```json
{
    "status": "success",
    "message": "chapter_type 已更新为 {chapter_type}",
    "device_id": "string",
    "chapter_type": "string",
    "device_battery": "string" | null
}
```

错误响应：
```json
{
    "status": "error",
    "message": "错误描述信息",
    "device_id": "string"
}
```

**响应字段说明：**
- `device_battery`: 设备电量（字符串格式，如 `"85.5"`），如果用户未设置电量则为 `null`

**响应状态码说明：**
- `success`: 更新成功
- `error`: 更新失败（可能的原因：缺少字段、用户不存在、数据库错误等）
- `busy`: 请求正在处理中，拒绝重复请求

**日志输出：**
- 成功：`已更新用户 {username} (device_id: {device_id}) 的 chapter_type 为 {chapter_type}`
- 电量更新：`已更新用户 {username} 的 device_battery 为 {device_battery}`
- 失败：`收到 device/agent_type 消息，但未找到绑定 device_id={device_id} 的用户`
- 重复请求：`设备 {device_id} 的 agent_type 请求正在处理中，拒绝重复请求`

**说明：**
- QoS 级别：1（至少送达一次）
- 该主题在 Django 应用启动时自动订阅（由 `agent_system_v2` 应用负责）
- 使用 paho-mqtt v2 `CallbackAPIVersion.VERSION2` API
- 消息处理是异步的，不会阻塞其他操作
- **硬件设备需要订阅响应主题 `server/device/{device_id}/agent_type/response` 来接收处理结果**
- 响应消息的 QoS 级别为 1，确保设备能收到响应
- `device_battery` 字段为可选，硬件可以选择性上报电量信息
- **防重复请求**：同一设备的请求在处理完成前，后续重复请求会被拒绝（返回 `busy` 状态）

---

### 2. 物体识别触发对话

**主题：** `device/object_detected_v2`

**消息方向：** 硬件设备 → 服务器

**消息格式（JSON）：**
```json
{
    "device_id": "string",
    "object_name": "string"
}
```

**字段说明：**
- `device_id`: 设备ID（必需）
- `object_name`: YOLO 检测到的物体名称（必需）

**处理逻辑：**
1. 根据 `device_id` 查找绑定用户，获取 `chapter_type`、`user_id`
2. 根据 `device_id` + `object_name` + `chapter_type` 查找或创建 `conversation` 记录
   - 如果存在：`meet_count` + 1
   - 如果不存在：新建记录（尝试从 `preset_object_identification` 表查预设身份）
3. 查询用户激活的学习计划（`is_activated=true` 且 `is_locked=false`）
4. 发送非流式成功响应 `response_v2`
5. 构建 Agent Context，调用主 Agent（流式输出）
6. 流式过程中逐步发送 `agent_response_v2` `{type: "stream"}` 消息
7. Agent 完成后，进行后处理（存 DB、组装 words_used_id 详情），发送 `agent_response_v2` `{type: "complete"}` 消息

---

#### 2.1 成功响应（非流式）

**响应主题：** `server/device/{device_id}/object_detected/response_v2`

**消息方向：** 服务器 → 硬件设备

**成功响应格式：**
```json
{
    "status": "success",
    "message": "物体识别处理成功，Agent正在生成回复",
    "device_id": "string",
    "conversation_id": 123,
    "object_name": "string",
    "object_identification": "string" | null,
    "object_identification_english": "string" | null,
    "meet_count": 1,
    "chapter_type": "string"
}
```

**错误响应格式：**
```json
{
    "status": "error",
    "message": "错误描述",
    "device_id": "string"
}
```

**忙碌响应格式：**
```json
{
    "status": "busy",
    "message": "请求正在处理中，请稍后重试",
    "device_id": "string"
}
```

**字段说明：**
- `conversation_id`: 对话会话 ID
- `object_identification`: 物体中文身份名（首次对话可能为 null，等待命名 Agent 生成）
- `object_identification_english`: 物体英文身份名
- `meet_count`: 当前物体的见面次数
- `chapter_type`: 当前用户所在章节

---

#### 2.2 Agent 响应（流式 + 完整）

**响应主题：** `server/device/{device_id}/object_detected/agent_response_v2`

**消息方向：** 服务器 → 硬件设备

##### 流式消息（逐步发送，仅含 ai_message 文本片段）

在 Agent 生成过程中，每产生一小段文本就立即发送：

```json
{
    "type": "stream",
    "content": "Hello"
}
```

**说明：**
- QoS: 0（尽力送达，追求速度）
- 多条消息会连续发送，硬件端应按顺序拼接 `content` 字段
- 每条流式消息的 `content` 包含 3 个左右字符（按缓冲逻辑发送）

##### 完整消息（流式结束后发送一次）

```json
{
    "type": "complete",
    "status": "success",
    "device_id": "string",
    "conversation_id": 123,
    "message": "Hello little friend! I am Dawn Path Lamp. What color do you like?",
    "meet_count": 1,
    "object_identification": "晨光引路灯",
    "object_identification_english": "Dawn Path Lamp",
    "words_used_id": [
        {
            "id": 202,
            "words": "sweet",
            "part_of_speech": "adj",
            "chinese_translation": "甜的"
        }
    ],
    "ai_mood": "happy"
}
```

**字段说明：**
- `message`: Agent 生成的完整英文对话文本
- `object_identification`: 物体中文身份名
- `object_identification_english`: 物体英文身份名
- `words_used_id`: 本轮使用的候选词详情列表，每个元素包含：
  - `id`: user_ongoing_plan 表的记录 ID
  - `words`: 英文单词
  - `part_of_speech`: 词性
  - `chinese_translation`: 中文翻译
- `ai_mood`: AI 心情（happy / excited / curious / encouraging / playful）

##### 错误消息

```json
{
    "type": "error",
    "status": "error",
    "message": "错误描述",
    "device_id": "string"
}
```

---

#### 2.3 说明

- QoS 级别：订阅主题 QoS=1；流式消息 QoS=0；成功/错误/完整响应 QoS=1
- 该主题在 Django 应用启动时自动订阅（由 `agent_system_v2` 应用负责）
- 使用 paho-mqtt v2 `CallbackAPIVersion.VERSION2` API
- 消息处理在线程池中异步执行，不阻塞其他操作
- **硬件设备需要同时订阅以下两个响应主题：**
  - `server/device/{device_id}/object_detected/response_v2` — 接收处理状态
  - `server/device/{device_id}/object_detected/agent_response_v2` — 接收 Agent 流式和完整响应
- **防重复请求**：同一设备的请求在处理完成前，后续重复请求会被拒绝（返回 `busy` 状态）
- Agent 使用 PostgreSQL Checkpointer 进行上下文记忆管理，`thread_id` 为 `conversation_id`
- 首次识别新物体时，如果 preset_object_identification 表中无预设，会调用命名子 Agent 自动生成身份和描述

---

#### 2.4 MQTTX 测试方法

1. **连接 EMQX Broker**
   - Host: `localhost`（或你的 EMQX 服务器地址）
   - Port: `1883`（TCP）或 `8083`（WebSocket）
   - Client ID: 任意（如 `test_hardware_001`）

2. **订阅响应主题**
   - 订阅 `server/device/test_001/object_detected/response_v2`
   - 订阅 `server/device/test_001/object_detected/agent_response_v2`

3. **发布测试消息**
   - 主题: `device/object_detected_v2`
   - Payload:
   ```json
   {
       "device_id": "test_001",
       "object_name": "lamp"
   }
   ```
   - QoS: 1

4. **预期接收顺序**
   1. 在 `response_v2` 主题收到一条成功响应（包含 conversation_id 等信息）
   2. 在 `agent_response_v2` 主题收到多条 `{type: "stream", content: "..."}` 消息
   3. 在 `agent_response_v2` 主题收到一条 `{type: "complete", ...}` 完整响应

5. **前置条件**
   - 数据库中需要有一个 `device_id="test_001"` 的用户记录
   - 该用户需要有 `chapter_type` 值（如 `"fruit"`）
   - 建议先通过 `device/agent_type` 接口设置好 `chapter_type`

---
