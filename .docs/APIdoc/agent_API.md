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

