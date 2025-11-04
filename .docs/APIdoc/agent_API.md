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

---

