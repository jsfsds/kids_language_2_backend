# Agent System API 文档

## MQTT 消息处理

### 1. 设备 Agent Type 上报

**主题：** `device/agent_type`

**消息方向：** 硬件设备 → 服务器

**消息格式（JSON）：**
```json
{
    "device_id": "string",
    "island_type": "string",
    "device_battery": number | null
}
```

**字段说明：**
- `device_id`: 设备ID（必需）
- `island_type`: 岛屿类型（必需）
- `device_battery`: 设备电量百分比（可选），如 `85.5` 表示 85.5%

**处理逻辑：**
- 服务器订阅该主题，接收硬件设备发送的 agent_type 信息
- 根据 `device_id` 在 `users` 表中查找绑定的用户
- 如果找到用户，更新该用户的 `island_type` 字段
- 如果提供了 `device_battery`，同时更新用户的 `device_battery` 字段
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
    "island_type": "string",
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
- 成功：`已更新用户 {username} (device_id: {device_id}) 的 island_type 为 {island_type}`
- 电量更新：`已更新用户 {username} 的 device_battery 为 {device_battery}`
- 失败：`收到 device/agent_type 消息，但未找到绑定 device_id={device_id} 的用户`
- 重复请求：`设备 {device_id} 的 agent_type 请求正在处理中，拒绝重复请求`

**说明：**
- QoS 级别：1（至少送达一次）
- 该主题在 Django 应用启动时自动订阅
- 消息处理是异步的，不会阻塞其他操作
- **硬件设备需要订阅响应主题 `server/device/{device_id}/agent_type/response` 来接收处理结果**
- 响应消息的 QoS 级别为 1，确保设备能收到响应
- `device_battery` 字段为可选，硬件可以选择性上报电量信息
- **防重复请求**：同一设备的请求在处理完成前，后续重复请求会被拒绝（返回 `busy` 状态）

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
        "last_conversation_summary": "string" | null,
        "islands_progress": [
            {
                "island_inner_id": 1,
                "learned_percentage": "50.00",
                "is_locked": false
            },
            {
                "island_inner_id": 2,
                "learned_percentage": "0.00",
                "is_locked": true
            }
        ] | null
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
- `learning_requirements`: 学习需求字符串（指导 agent 使用哪些词汇，仅包含激活且未锁定的岛屿中的单词）
- `system_prompt_1` ~ `system_prompt_4`: 系统提示词（可能为空）
- `conversation_num`: 与该物体对话的次数
- `last_conversation_summary`: 上次对话摘要（可能为空）
- `islands_progress`: 当前激活的所有岛屿学习进度数组，每个元素包含：
  - `island_inner_id`: 岛屿序号
  - `learned_percentage`: 学习进度百分比（字符串格式）
  - `is_locked`: 是否锁定（`true` 表示锁定，`false` 表示已解锁）
  - 如果用户没有激活的学习计划则为 `null`

**响应状态码说明：**
- `success`: 处理成功，数据已准备完成
- `error`: 处理失败（可能的原因：缺少字段、用户不存在、island_type未设置、数据库错误等）
- `busy`: 请求正在处理中，拒绝重复请求

**日志输出：**
- 成功：`物体识别处理完成: conversation_id={conversation_id}, object_name={object_name}`
- 失败：`收到 device/object_detected 消息，但未找到绑定 device_id={device_id} 的用户` 或其他错误信息
- 重复请求：`设备 {device_id} 的 object_detected 请求正在处理中，拒绝重复请求`

**说明：**
- QoS 级别：1（至少送达一次）
- 该主题在 Django 应用启动时自动订阅
- 消息处理使用数据库事务，确保数据一致性
- **硬件设备需要订阅响应主题 `server/device/{device_id}/object_detected/response` 来接收处理结果**
- 响应消息的 QoS 级别为 1，确保设备能收到响应
- `agent_data` 中的所有字段都已准备好，可以直接提供给 agent 系统使用
- `object_identification`、`last_conversation_summary` 和 `system_prompt_*` 字段可能为空，agent 会根据这些字段是否为空做相应处理
- **注意：** 此响应仅包含步骤1的数据准备结果，用于调试。Agent生成的实际回复会发送到另一个响应主题（见下文）
- **防重复请求**：同一设备的请求在处理完成前，后续重复请求会被拒绝（返回 `busy` 状态）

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
    "verb": {
        "word": "word",
        "chinese_translation": "中文翻译"
    } | null,
    "noun": {
        "word": "word",
        "chinese_translation": "中文翻译"
    } | null,
    "adjective": {
        "word": "word",
        "chinese_translation": "中文翻译"
    } | null,
    "exclamation": {
        "word": "word",
        "chinese_translation": "中文翻译"
    } | null,
    "discourse_marker": {
        "word": "word",
        "chinese_translation": "中文翻译"
    } | null,
    "adverb": {
        "word": "word",
        "chinese_translation": "中文翻译"
    } | null,
    "mood_id": 1,
    "islands_progress": [
        {
            "island_inner_id": 1,
            "learned_percentage": "50.00",
            "is_locked": false
        },
        {
            "island_inner_id": 2,
            "learned_percentage": "0.00",
            "is_locked": true
        }
    ] | null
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
- `verb`: 使用的动词单词信息对象，包含 `word`（单词）和 `chinese_translation`（中文翻译）。如果没有匹配的动词，则为 `null`
- `noun`: 使用的名词单词信息对象，包含 `word`（单词）和 `chinese_translation`（中文翻译）。如果没有匹配的名词，则为 `null`
- `adjective`: 使用的形容词单词信息对象，包含 `word`（单词）和 `chinese_translation`（中文翻译）。如果没有匹配的形容词，则为 `null`
- `exclamation`: 使用的感叹词单词信息对象，包含 `word`（单词）和 `chinese_translation`（中文翻译）。如果没有匹配的感叹词，则为 `null`
- `discourse_marker`: 使用的语篇标记词信息对象，包含 `word`（单词）和 `chinese_translation`（中文翻译）。如果没有匹配的语篇标记词，则为 `null`
- `adverb`: 使用的副词单词信息对象，包含 `word`（单词）和 `chinese_translation`（中文翻译）。如果没有匹配的副词，则为 `null`
- `mood_id`: AI心情的ID（对应 `ai_mood` 表中的id）
- `islands_progress`: 当前激活的所有岛屿学习进度数组，每个元素包含：
  - `island_inner_id`: 岛屿序号
  - `learned_percentage`: 学习进度百分比（字符串格式）
  - `is_locked`: 是否锁定（`true` 表示锁定，`false` 表示已解锁）
  - 如果用户没有激活的学习计划则为 `null`

**词性字段说明：**
- 词性字段（`verb`、`noun`、`adjective`、`exclamation`、`discourse_marker`、`adverb`）会根据Agent返回的 `words_used`、`part_of_speech` 和 `chinese_translation` 在 `user_ongoing_plan` 表中查询匹配
- 查询条件：`user_id` + `words` + `part_of_speech` + `chinese_translation` 必须完全匹配
- 只有找到完全匹配的记录（用户ID、单词、词性、中文翻译都一致）时，才会将单词信息（包含单词和中文翻译）写入对应的词性字段
- 如果未找到匹配或单词不在用户的学习计划中，对应字段为 `null`
- 一个单词只会映射到一个词性字段（根据词性优先级）
- 每个词性字段返回的对象结构：`{"word": "单词", "chinese_translation": "中文翻译"}`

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
   - 根据 `words_used`、`part_of_speech`、`chinese_translation` 在 `user_ongoing_plan` 表中查询匹配（匹配条件：`user_id` + `words` + `part_of_speech` + `chinese_translation`）
   - 将匹配的单词信息（包含单词和中文翻译）映射到对应的词性字段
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
- `ai_mood` 只能是以下选项之一：happy, excited, confused
- `islands_progress` 字段包含当前激活的所有岛屿学习进度，格式与接口I的数据准备响应相同

---

### 4. 用户响应触发对话（接口II）

**主题：** `device/user_response`

**消息方向：** 硬件设备 → 服务器

**消息格式（JSON）：**
```json
{
    "human_audio_message": "string",
    "device_id": "string",
    "conversation_id": int,
    "verb": {
        "word": "string",
        "chinese_translation": "string"
    } | null,
    "noun": {
        "word": "string",
        "chinese_translation": "string"
    } | null,
    "adjective": {
        "word": "string",
        "chinese_translation": "string"
    } | null,
    "exclamation": {
        "word": "string",
        "chinese_translation": "string"
    } | null,
    "discourse_marker": {
        "word": "string",
        "chinese_translation": "string"
    } | null,
    "adverb": {
        "word": "string",
        "chinese_translation": "string"
    } | null
}
```

**处理逻辑：**

1. **步骤1：单词掌握度判断**
   - 如果所有词性字段都是 `null`，跳过单词掌握度判断，直接进入下一步
   - 如果有单词需要判断，调用单词掌握度判断Agent（`word_mastery_agent`）
   - Agent返回每个单词的 `is_passed` 状态（true/false）

2. **步骤2：更新学习状态**
   - 对于 `is_passed=true` 的单词：
     - 查询 `user_ongoing_plan` 表
     - 如果 `is_learned=true` 且 `reviewed_typed=1`：设置 `reviewed_typed=2`，`is_reviewed=true`
     - 否则：设置 `is_learned=true`，`reviewed_typed=1`，记录 `learned_time`
   - 对于 `is_passed=false` 的单词：查询状态但不更新，用于后续生成学习需求

3. **步骤3：生成学习需求**
   - 如果存在未pass的单词：根据 `is_learned` 和 `is_reviewed` 状态分类为待学习/待复习
   - 如果所有单词都pass或没有单词：使用接口I的learning_requirements生成逻辑

4. **步骤4：查询对话上下文**
   - 根据 `conversation_id` 查询 `conversations` 表，获取 `device_id`、`island_type`、`object_identification`、`object_name`
   - 根据 `island_type` 查询 `agent_system_prompt` 表，获取系统提示词
   - 根据 `user_id` + `device_id` + `object_name` + `island_type` 查询 `long_term_memory` 表，获取 `conversation_num` 和 `last_conversation_summary`
   - 设置 `is_first_talk=False`

5. **步骤5：调用主Agent生成回复**
   - 调用 `agent_service.py` 中的 `invoke_agent` 函数
   - 处理Agent返回结果（同接口I）
   - 保存用户消息到 `messages` 表（`sender='human'`）

**响应主题1：** `server/device/{device_id}/user_response/response`（数据处理完成）

**响应消息格式（JSON）：**

成功响应：
```json
{
    "status": "success",
    "message": "用户响应处理成功，数据已准备完成",
    "device_id": "string",
    "agent_data": {
        "conversation_id": int,
        "device_id": "string",
        "island_type": "string",
        "object_identification": "string" | null,
        "object_name": "string",
        "learning_requirements": "string",
        "system_prompt_1": "string" | null,
        "system_prompt_2": "string" | null,
        "system_prompt_3": "string" | null,
        "system_prompt_4": "string" | null,
        "conversation_num": int,
        "last_conversation_summary": "string" | null,
        "is_first_talk": false,
        "islands_progress": [
            {
                "island_inner_id": 1,
                "learned_percentage": "50.00",
                "is_locked": false
            }
        ] | null
    },
    "words_mastery": {
        "verb": {
            "word": "string",
            "chinese_translation": "string",
            "is_passed": true | false
        } | null,
        "noun": {
            "word": "string",
            "chinese_translation": "string",
            "is_passed": true | false
        } | null,
        "adjective": {
            "word": "string",
            "chinese_translation": "string",
            "is_passed": true | false
        } | null,
        "exclamation": {
            "word": "string",
            "chinese_translation": "string",
            "is_passed": true | false
        } | null,
        "discourse_marker": {
            "word": "string",
            "chinese_translation": "string",
            "is_passed": true | false
        } | null,
        "adverb": {
            "word": "string",
            "chinese_translation": "string",
            "is_passed": true | false
        } | null
    } | null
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

**响应主题2：** `server/device/{device_id}/user_response/agent_response`（Agent生成结果）

**响应消息格式（JSON）：**

成功响应：
```json
{
    "status": "success",
    "message": "Agent生成回复成功",
    "device_id": "string",
    "conversation_id": int,
    "object_identification": "string",
    "message": "AI生成的英文对话文本",
    "verb": {
        "word": "word",
        "chinese_translation": "中文翻译"
    } | null,
    "noun": {
        "word": "word",
        "chinese_translation": "中文翻译"
    } | null,
    "adjective": {
        "word": "word",
        "chinese_translation": "中文翻译"
    } | null,
    "exclamation": {
        "word": "word",
        "chinese_translation": "中文翻译"
    } | null,
    "discourse_marker": {
        "word": "word",
        "chinese_translation": "中文翻译"
    } | null,
    "adverb": {
        "word": "word",
        "chinese_translation": "中文翻译"
    } | null,
    "mood_id": int,
    "islands_progress": [
        {
            "island_inner_id": 1,
            "learned_percentage": "50.00",
            "is_locked": false
        },
        {
            "island_inner_id": 2,
            "learned_percentage": "0.00",
            "is_locked": true
        }
    ] | null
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

第一个响应（数据处理完成）：
- `agent_data`: 准备给主Agent的数据（格式同接口I，包含 `islands_progress` 字段）
  - `islands_progress`: 当前激活的所有岛屿学习进度数组（格式同接口I），如果用户没有激活的学习计划则为 `null`
- `words_mastery`: 单词掌握度判断结果
  - 每个词性字段包含 `word`、`chinese_translation` 和 `is_passed`（布尔值）
  - 如果没有单词需要判断，该字段为 `null`

第二个响应（Agent生成结果）：
- 格式和字段说明同接口I的最终响应，包含 `islands_progress` 字段

**单词掌握度判断说明：**
- 使用独立的单词掌握度判断Agent（`word_mastery_agent`）
- Agent分析用户的语音文本消息，判断是否掌握了指定单词
- `is_passed=true` 表示掌握，`is_passed=false` 表示未掌握
- 判断标准：儿童是否正确使用单词、表达是否清晰、使用场景是否恰当

**学习状态更新说明：**
- 对于 `is_passed=true` 的单词：
  - 如果之前 `is_learned=false`：设置为 `is_learned=true`，`reviewed_typed=1`
  - 如果之前 `is_learned=true` 且 `reviewed_typed=1`：设置为 `reviewed_typed=2`，`is_reviewed=true`
- 未pass的单词不更新状态，但会用于生成后续的学习需求

**学习需求生成说明：**
- 如果存在未pass的单词：根据单词的 `is_learned` 和 `is_reviewed` 状态，分类为待学习或待复习
- 如果所有单词都pass或没有单词：使用接口I的生成逻辑（查询用户学习计划）

**响应状态码说明：**
- `success`: 处理成功
- `error`: 处理失败（可能的原因：缺少字段、用户不存在、conversation不存在、Agent调用失败等）
- `busy`: 请求正在处理中，拒绝重复请求

**日志输出：**
- 成功：`用户响应处理完成: conversation_id={conversation_id}`
- 失败：`处理 device/user_response 消息时出错: {错误信息}`
- 重复请求：`设备 {device_id} 的 user_response 请求正在处理中，拒绝重复请求`

**说明：**
- QoS 级别：1（至少送达一次）
- 该主题在 Django 应用启动时自动订阅
- 消息处理使用数据库事务，确保数据一致性
- **硬件设备需要订阅两个响应主题**：
  - `server/device/{device_id}/user_response/response`：接收数据处理完成结果和单词掌握度判断
  - `server/device/{device_id}/user_response/agent_response`：接收Agent生成的最终回复
- 响应消息的 QoS 级别为 1，确保设备能收到响应
- 主Agent使用PostgreSQL作为checkpointer，保持对话上下文记忆
- `is_first_talk` 始终为 `false`（接口II不是第一次对话）
- 用户消息会保存到 `messages` 表（`sender='human'`）
- **防重复请求**：同一设备的请求在处理完成前，后续重复请求会被拒绝（返回 `busy` 状态）

---

### 5. 用户停止对话并生成总结

**主题：** `device/user_stop`

**消息方向：** 硬件设备 → 服务器

**消息格式（JSON）：**
```json
{
    "device_id": "string",
    "conversation_id": int
}
```

**处理逻辑：**

1. **步骤1：查询对话信息**
   - 根据 `conversation_id` 查询 `conversations` 表
   - 获取 `user_id`、`island_type`、`object_name`、`object_identification`
   - 如果对话不存在，返回错误

2. **步骤2：读取对话消息**
   - 从 `messages` 表中读取该 `conversation_id` 的所有消息（`sender='human'` 和 `sender='ai'`）
   - 按 `created_at` 时间顺序排列
   - 如果没有任何消息记录，返回错误

3. **步骤3：生成对话总结**
   - 调用对话总结生成Agent（`conversation_summary_agent`）
   - Agent接收物体身份和所有消息记录
   - Agent生成中文总结，包括：
     - 物体的身份（在"物国"中的角色）
     - 对话内容总结（儿童和物体之间的对话主题和主要内容）
   - 总结长度控制在50-150字之间

4. **步骤4：保存总结**
   - 将生成的 `conversation_summary` 保存到 `conversations` 表的 `conversation_summary` 字段
   - 将 `is_active` 设置为 `false`（标记对话已结束）

5. **步骤5：更新长期记忆**
   - 根据 `user_id`、`device_id`、`island_type`、`object_name` 精确查询 `long_term_memory` 表
   - 将 `last_conversation_summary` 更新为当前生成的 `conversation_summary`
   - 如果未找到记录，记录警告日志但不影响流程

**响应主题：** `server/device/{device_id}/user_stop/response`

**响应消息格式（JSON）：**

成功响应：
```json
{
    "status": "success",
    "message": "对话已结束，总结已生成",
    "device_id": "string",
    "conversation_summary": "这是对话的中文总结，包括物体身份和对话内容..."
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

忙碌响应：
```json
{
    "status": "busy",
    "message": "请求正在处理中，请稍后重试",
    "device_id": "string"
}
```

**响应字段说明：**
- `conversation_summary`: 对话总结文本（中文），包含物体身份和对话内容总结
  - 仅在成功时包含
  - 长度通常在50-150字之间
  - 格式简洁清晰，适合家长阅读

**响应状态码说明：**
- `success`: 处理成功，对话已结束并生成总结
- `error`: 处理失败（可能的原因：缺少字段、conversation不存在、没有消息记录、Agent调用失败等）
- `busy`: 请求正在处理中，拒绝重复请求

**处理流程说明：**
1. 使用数据库事务确保数据一致性
2. 对话总结生成使用独立的Agent（`conversation_summary_agent`）
3. Agent会根据所有消息记录生成综合性总结
4. 总结会同时保存到 `conversations` 和 `long_term_memory` 表
5. 对话结束后，`is_active` 字段会被设置为 `false`，该对话将不再接受新的消息

**日志输出：**
- 成功：`用户停止对话处理完成: conversation_id={conversation_id}`
- 失败：`处理 device/user_stop 消息时出错: {错误信息}`
- 重复请求：`设备 {device_id} 的 user_stop 请求正在处理中，拒绝重复请求`

**说明：**
- QoS 级别：1（至少送达一次）
- 该主题在 Django 应用启动时自动订阅
- 消息处理使用数据库事务，确保数据一致性
- **硬件设备需要订阅响应主题 `server/device/{device_id}/user_stop/response` 来接收处理结果**
- 响应消息的 QoS 级别为 1，确保设备能收到响应
- 对话总结生成是异步的，可能需要几秒钟时间
- 如果对话没有消息记录，无法生成总结，会返回错误
- 生成的总结会保存到数据库中，可用于后续查询和展示
- `long_term_memory` 表中的 `last_conversation_summary` 会被更新，用于下次对话时提供上下文
- **防重复请求**：同一设备的请求在处理完成前，后续重复请求会被拒绝（返回 `busy` 状态）

---