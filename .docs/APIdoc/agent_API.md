# Agent System API 文档

## MQTT 消息处理

### 1. 设备 Agent Type 上报

**主题：** `device/agent_type`

**消息方向：** 硬件设备 → 服务器

**消息格式（JSON）：**
```json
{
    "device_id": "string",
    "island_type": "string"
}
```

**处理逻辑：**
- 服务器订阅该主题，接收硬件设备发送的 agent_type 信息
- 根据 `device_id` 在 `users` 表中查找绑定的用户
- 如果找到用户，更新该用户的 `island_type` 字段
- 如果未找到绑定用户，记录警告日志
- **处理完成后，服务器会发送响应消息到响应主题**

**响应主题：** `server/device/{device_id}/agent_type/response`

**响应消息格式（JSON）：**

成功响应：
```json
{
    "status": "success",
    "message": "island_type 已更新为 {island_type}",
    "device_id": "string",
    "island_type": "string"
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

**响应状态码说明：**
- `success`: 更新成功
- `error`: 更新失败（可能的原因：缺少字段、用户不存在、数据库错误等）

**日志输出：**
- 成功：`已更新用户 {username} (device_id: {device_id}) 的 island_type 为 {island_type}`
- 失败：`收到 device/agent_type 消息，但未找到绑定 device_id={device_id} 的用户`

**说明：**
- QoS 级别：1（至少送达一次）
- 该主题在 Django 应用启动时自动订阅
- 消息处理是异步的，不会阻塞其他操作
- **硬件设备需要订阅响应主题 `server/device/{device_id}/agent_type/response` 来接收处理结果**
- 响应消息的 QoS 级别为 1，确保设备能收到响应

---

### 2. 物体识别触发对话（步骤I - 数据处理部分）

**主题：** `device/object_detected`

**消息方向：** 硬件设备 → 服务器

**消息格式（JSON）：**
```json
{
    "device_id": "string",
    "object_name": "string"
}
```

**处理逻辑：**
1. **1.1** 根据 `device_id` 查询用户表，获取 `user_id` 和 `island_type`
   - 同时根据 `object_name` 和 `island_type` 查询预设物体身份映射表
   - 如果找到预设映射，读取 `object_identification` 和 `description`（提供给 agent）
   - 如果未找到，保持 `object_identification` 为空（agent 会处理）

2. **1.2** 在 `conversations` 表中创建新记录
   - 设置 `is_active=True`，`conversation_summary` 为空
   - 保存 `user_id`、`device_id`、`island_type`、`object_identification`、`object_name`

3. **1.3** 查询/更新 `long_term_memory` 表
   - 如果已有记录：`conversation_num` 加 1，读取 `last_conversation_summary`
   - 如果 `object_identification` 不为空，同时更新 `conversation` 和 `memory` 中的 `object_identification`
   - 如果没有记录：创建新记录，`conversation_num=1`，`last_conversation_summary` 为空

4. **1.4** 生成 `learning_requirements` 字段（根据用户学习计划状态，共5种情况）：
   - **1.4-1** 没有激活的学习计划：`"当前没有正在进行的单词学习计划，和儿童进行英语自然对话即可，无需针对性使用词汇。"`
   - **1.4-2** 既有待学习词语（`is_learned=false`），也有待复习词语（`reviewed_typed=1`）：列出词汇状态和指令
   - **1.4-3** 只有待学习词语，没有待复习词语：列出待学习词汇和指令
   - **1.4-4** 没有待学习词语，只有待复习词语：列出待复习词汇和指令
   - **1.4-5** 全部掌握：`"进行自然对话即可，无需针对性使用词汇。"`

5. **1.5** 根据 `island_type` 查询 `agent_system_prompt` 表，获取系统提示词（`system_prompt_1` 到 `system_prompt_4`）
   - 如果未找到配置，所有提示词字段为空

**响应主题：** `server/device/{device_id}/object_detected/response`

**响应消息格式（JSON）：**

成功响应：
```json
{
    "status": "success",
    "message": "物体识别处理成功，数据已准备完成",
    "device_id": "string",
    "agent_data": {
        "conversation_id": 1,
        "device_id": "string",
        "island_type": "string",
        "object_identification": "string" | null,
        "object_name": "string",
        "learning_requirements": "string",
        "system_prompt_1": "string" | null,
        "system_prompt_2": "string" | null,
        "system_prompt_3": "string" | null,
        "system_prompt_4": "string" | null,
        "conversation_num": 1,
        "last_conversation_summary": "string" | null
    }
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
- `conversation_id`: 新创建的对话会话ID
- `device_id`: 设备ID
- `island_type`: 游戏类型/岛屿类型
- `object_identification`: 物体身份（可能为空，由 agent 处理）
- `object_name`: 物体名称（YOLO识别结果）
- `learning_requirements`: 学习需求字符串（指导 agent 使用哪些词汇）
- `system_prompt_1` ~ `system_prompt_4`: 系统提示词（可能为空）
- `conversation_num`: 与该物体对话的次数
- `last_conversation_summary`: 上次对话摘要（可能为空）

**响应状态码说明：**
- `success`: 处理成功，数据已准备完成
- `error`: 处理失败（可能的原因：缺少字段、用户不存在、island_type未设置、数据库错误等）

**日志输出：**
- 成功：`物体识别处理完成: conversation_id={conversation_id}, object_name={object_name}`
- 失败：`收到 device/object_detected 消息，但未找到绑定 device_id={device_id} 的用户` 或其他错误信息

**说明：**
- QoS 级别：1（至少送达一次）
- 该主题在 Django 应用启动时自动订阅
- 消息处理使用数据库事务，确保数据一致性
- **硬件设备需要订阅响应主题 `server/device/{device_id}/object_detected/response` 来接收处理结果**
- 响应消息的 QoS 级别为 1，确保设备能收到响应
- `agent_data` 中的所有字段都已准备好，可以直接提供给 agent 系统使用
- `object_identification`、`last_conversation_summary` 和 `system_prompt_*` 字段可能为空，agent 会根据这些字段是否为空做相应处理
- **注意：** 此响应仅包含步骤1的数据准备结果，用于调试。Agent生成的实际回复会发送到另一个响应主题（见下文）

---

### 3. 物体识别触发对话（步骤I - Agent生成结果）

**说明：** 此响应是在步骤2（Agent生成）和步骤3（结果处理）完成后发送的，包含Agent生成的最终回复内容。

**响应主题：** `server/device/{device_id}/object_detected/agent_response`

**响应消息格式（JSON）：**

成功响应：
```json
{
    "status": "success",
    "message": "Agent生成回复成功",
    "device_id": "string",
    "conversation_id": 1,
    "object_identification": "string",
    "message": "AI生成的英文对话文本",
    "verb": "word" | null,
    "noun": "word" | null,
    "adjective": "word" | null,
    "exclamation": "word" | null,
    "discourse_marker": "word" | null,
    "adverb": "word" | null,
    "mood_id": 1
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
- `conversation_id`: 对话会话ID（与步骤1返回的conversation_id相同）
- `object_identification`: 物体的身份标识
  - 如果数据库中已有，则使用已有的身份
  - 如果数据库中没有，则由Agent根据物体特点和岛屿类型创造性地赋予
- `message`: Agent生成的英文对话文本，用于与儿童交互
- `verb`: 使用的动词单词（如果有且词性匹配），否则为 `null`
- `noun`: 使用的名词单词（如果有且词性匹配），否则为 `null`
- `adjective`: 使用的形容词单词（如果有且词性匹配），否则为 `null`
- `exclamation`: 使用的感叹词单词（如果有且词性匹配），否则为 `null`
- `discourse_marker`: 使用的语篇标记词（如果有且词性匹配），否则为 `null`
- `adverb`: 使用的副词单词（如果有且词性匹配），否则为 `null`
- `mood_id`: AI心情的ID（对应 `ai_mood` 表中的id）

**词性字段说明：**
- 词性字段（`verb`、`noun`、`adjective`、`exclamation`、`discourse_marker`、`adverb`）会根据Agent返回的 `words_used`、`part_of_speech` 和 `chinese_translation` 在数据库中查询匹配
- 只有找到完全匹配的记录（单词、词性、中文翻译都一致）时，才会将单词写入对应的词性字段
- 如果未找到匹配或单词不在学习计划中，对应字段为 `null`
- 一个单词只会映射到一个词性字段（根据词性优先级）

**响应状态码说明：**
- `success`: Agent生成和处理成功
- `error`: Agent处理失败（可能的原因：Agent调用失败、数据库错误、AI心情不存在等）

**处理流程：**
1. **步骤2：** 调用LangChain Agent生成结构化回复
   - 使用 `conversation_id` 作为 `thread_id` 保持上下文记忆
   - Agent根据动态系统提示词生成回复
   - 返回结构化数据：`object_identification`、`message`、`words_used`、`part_of_speech`、`chinese_translation`、`ai_mood`

2. **步骤3：** 处理Agent生成的结果
   - 更新 `conversations` 和 `long_term_memory` 表中的 `object_identification`（如果Agent生成了新身份）
   - 查询 `ai_mood` 表获取心情ID
   - 将消息写入 `messages` 表（`sender='ai'`）
   - 根据 `words_used`、`part_of_speech`、`chinese_translation` 查询词性并映射到对应字段
   - 发送MQTT响应消息

**日志输出：**
- 成功：`Agent处理完成: conversation_id={conversation_id}`
- 失败：`调用Agent或处理结果时出错: {错误信息}`

**说明：**
- QoS 级别：1（至少送达一次）
- **硬件设备需要订阅响应主题 `server/device/{device_id}/object_detected/agent_response` 来接收Agent生成的回复**
- 响应消息的 QoS 级别为 1，确保设备能收到响应
- Agent使用PostgreSQL作为checkpointer，保持对话上下文记忆
- `object_identification` 可能由Agent创造性地生成，符合"物国"世界观
- `message` 字段包含简单、清晰、符合儿童认知水平的英语表达
- `ai_mood` 只能是以下选项之一：happy, excited, curious, proud, sad, confused, sleepy, playful, caring, surprised

---

