# 数据库更新记录

## 数据库表结构更新

### 变更概述
优化性能 + 添加关卡功能 + 删除冗余字段

---

### 1. user 表
| 操作 | 字段 | 类型 | 说明 |
|------|------|------|------|
| 新增 | `device_battery` | DecimalField(4,1) | 设备电量，可空，默认null |

### 2. dictionaries 表
| 操作 | 字段 | 类型 | 说明 |
|------|------|------|------|
| 删除 | `level` | - | 无用字段 |
| 新增 | `island_num` | IntegerField | 关卡数量，默认0 |

### 3. dict_word_meanings 表
| 操作 | 字段 | 类型 | 说明 |
|------|------|------|------|
| 删除 | `is_key_meaning` | - | 冗余字段（通过 dict_id + meaning_id 已可确定） |

### 4. dict_island 表（新增）
| 字段 | 类型 | 说明 |
|------|------|------|
| `id` | BigAutoField | 主键 |
| `dictionary` | FK → dictionaries | 所属词典 |
| `dict_word_meaning` | FK → dict_word_meanings | 关联的单词释义 |
| `island_inner_id` | IntegerField | 关卡序号 |
| `created_time` | DateTimeField | 创建时间 |

**用途**：定义词典中每个关卡包含哪些单词

### 5. user_study_plan 表
| 操作 | 字段 | 类型 | 说明 |
|------|------|------|------|
| 新增 | `dict_island` | FK → dict_island | 当前所在关卡，可空 |
| 新增 | `is_locked` | BooleanField | 是否锁定，默认True |

### 6. user_ongoing_plan 表
| 操作 | 字段 | 类型 | 说明 |
|------|------|------|------|
| 新增 | `dict_island` | FK → dict_island | 单词所属关卡，可空 |

---

### 文件修改记录

#### models.py
- `user_system/models.py`：更新 User、Dictionary、DictWordMeaning、UserStudyPlan、UserOngoingPlan 模型，新增 DictIsland 模型

#### serializers.py
- `user_system/serializers.py`：DictionarySerializer 字段 `level` → `island_num`

#### admin.py
- `user_system/admin.py`：
  - DictionaryAdmin：`level` → `island_num`
  - DictWordMeaningAdmin：移除 `is_key_meaning`
  - 新增 DictIslandAdmin
  - UserStudyPlanAdmin：新增 `dict_island`、`is_locked`
  - UserOngoingPlanAdmin：新增 `dict_island`

#### apps.py
- `agent_system/apps.py`：暂时禁用定时任务（待业务逻辑更新后重新启用）

---

### 迁移命令
```bash
python manage.py makemigrations user_system
python manage.py migrate
```

---

## 业务接口更新记录

### 用户认证接口（2024-12-04）

#### 1. 获取当前用户信息 `GET /api/user/auth/me/`
- 响应新增 `device_battery` 字段

#### 2. 获取字典单词详情 `GET /api/user/dictionaries/{dict_id}/words/`
- 移除 `is_key_meaning=True` 过滤条件（字段已删除）

#### 3. 选择学习计划 `PUT /api/user/study-plan/select/`
- 移除 `is_key_meaning=True` 过滤条件（字段已删除）

**文件修改**：`user_system/views.py`

#### 4. 获取字典岛屿单词详情 `GET /api/user/dictionaries/{dict_id}/islands/words/`（新增）
- 返回指定字典中已分配到各岛屿的单词详情
- 只返回 `dict_island` 表中已有的单词
- 按 `island_inner_id` 分组，每组内按 `sort_order` 排序

**文件修改**：
- `user_system/views.py`：新增 `get_dictionary_island_words` 视图
- `user_system/urls.py`：新增路由 `dictionaries/<int:dict_id>/islands/words/`

---

### 学习计划接口重构（2024-12-04）

#### 模型变更
- `UserStudyPlan.dict_island`（外键）→ `UserStudyPlan.island_inner_id`（IntegerField）
- 新增 `unique_together = ['user', 'dictionary', 'island_inner_id']`
- 每个岛屿一条 `UserStudyPlan` 记录

#### 接口变更

| 接口 | 变更内容 |
|------|----------|
| `PUT /api/user/study-plan/select/` | 创建时为每个岛屿创建一条记录；从 `dict_island` 拉取单词；响应返回所有岛屿计划列表 |
| `PUT /api/user/study-plan/delete/` | 请求参数 `plan_id` → `dict_id`；删除该字典的所有岛屿计划 |
| `GET /api/user/study-plan/progress/` | 查询参数 `plan_id` → `dict_id`；按岛屿分组返回进度 |
| `POST /api/user/study-plan/update-percentage/` | 进度计算改为按岛屿：`dict_island` 记录数作为分母 |

#### 文件修改
- `user_system/models.py`：`UserStudyPlan` 模型重构
- `user_system/admin.py`：更新 Admin 配置
- `user_system/views.py`：重写 4 个学习计划接口
- `user_system/utils.py`：重写 `update_learned_percentage` 函数
- `.docs/APIdoc/user_API.md`：更新接口文档

#### 需要执行的迁移
```bash
python manage.py makemigrations user_system
python manage.py migrate
```

---

### 岛屿解锁逻辑（2024-12-04）

#### 功能说明
实现"上一章节学得差不多了，就开启下个章节的学习"的功能

#### 解锁规则
- 创建学习计划时，第一个岛屿（`island_inner_id` 最小的）自动解锁
- 当某个已解锁岛屿的 `learned_percentage >= 80%` 时，自动解锁下一个岛屿
- 解锁阈值：`80%`

#### 触发时机
1. **定时任务**：每 30 分钟检查一次
2. **手动调用**：`POST /api/user/study-plan/update-percentage/`

#### 文件修改
- `user_system/views.py`：创建计划时第一个岛屿 `is_locked=False`
- `user_system/utils.py`：新增 `check_and_unlock_next_island` 函数，`update_learned_percentage` 调用解锁检查

---

## SQL 模板文档

新增 `.docs/SQL/` 目录：
- `词典数据插入模板.sql`：词典、单词、释义、关卡数据插入 SQL 模板
- `README.md`：Navicat / PgAdmin 操作指南

---

## Agent System MQTT 接口更新

### device/agent_type 接口升级（2024-12-04）

#### 变更内容
- 请求新增 `device_battery` 可选字段（设备电量）
- 响应新增 `device_battery` 字段

#### 请求格式变更
```json
{
    "device_id": "string",
    "island_type": "string",
    "device_battery": number | null  // 新增，可选
}
```

#### 响应格式变更
```json
{
    "status": "success",
    "message": "...",
    "device_id": "string",
    "island_type": "string",
    "device_battery": "string" | null  // 新增
}
```

#### 文件修改
- `agent_system/mqtt_handlers.py`：`handle_device_agent_type` 和 `_send_response` 函数
- `.docs/APIdoc/agent_API.md`：更新接口文档

---

### device/object_detected 接口升级（2024-12-04）

#### 问题
- `_generate_learning_requirements` 只查第一个激活计划
- `learned_percentage` 只返回一个值

#### 修改内容

**1. `_generate_learning_requirements` 函数**
- 查询条件：`is_activated=True` 且 `is_locked=False` 的所有岛屿计划
- 从所有符合条件的计划中拉取待学习/待复习单词

**2. 响应字段变更**
- `learned_percentage`（单值）→ `islands_progress`（数组）
- 新格式：
```json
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
]
```

#### 影响范围
- 接口 I：`device/object_detected` → `server/device/{device_id}/object_detected/response`
- 接口 II：`device/user_response` → `server/device/{device_id}/user_response/response`

#### 文件修改
- `agent_system/mqtt_handlers.py`：
  - `_generate_learning_requirements` 函数重构
  - `handle_device_object_detected` 中的 learned_percentage → islands_progress
  - `handle_device_user_response` 中的 learned_percentage → islands_progress
- `.docs/APIdoc/agent_API.md`：更新接口文档

---

### 防重复请求锁机制（2024-12-04）

#### 问题
同一设备在请求处理期间可能重复发送 MQTT 消息，导致重复处理

#### 解决方案
为每个 `(device_id, topic_type)` 组合维护一个处理锁，在请求处理期间拒绝重复请求

#### 影响的接口
| 接口 | 主题 | 锁标识 |
|------|------|--------|
| agent_type | `device/agent_type` | `agent_type` |
| 接口 I | `device/object_detected` | `object_detected` |
| 接口 II | `device/user_response` | `user_response` |
| 接口 III | `device/user_stop` | `user_stop` |

#### 响应变更
所有接口新增 `busy` 状态码：
```json
{
    "status": "busy",
    "message": "请求正在处理中，请稍后重试",
    "device_id": "string"
}
```

#### 新增函数
- `_get_processing_lock(device_id, topic_type)` - 获取/创建锁
- `_try_acquire_lock(device_id, topic_type)` - 尝试获取锁（非阻塞）
- `_release_lock(device_id, topic_type)` - 释放锁
- `_is_processing(device_id, topic_type)` - 检查是否正在处理

#### 文件修改
- `agent_system/mqtt_handlers.py`：
  - 添加锁机制相关函数
  - `handle_device_agent_type` 添加锁检查
  - `handle_device_object_detected` 添加锁检查
  - `handle_device_user_response` 添加锁检查
  - `handle_device_user_stop` 添加锁检查（2024-12-04 新增）
- `agent_system/mqtt_client.py`：
  - 添加 `ThreadPoolExecutor` 消息处理线程池
  - `_on_message` 改为在线程池中异步执行 handler
  - 新增 `_execute_handler` 方法处理数据库连接
- `.docs/APIdoc/agent_API.md`：更新接口文档，添加 `busy` 状态说明

#### 技术说明
原 MQTT 回调是串行执行的（单线程），导致第二个请求会等第一个完成后才处理，锁机制无效。
修改后消息在线程池中并行处理，锁机制才能正确拦截重复请求。

---

### Agent响应增加islands_progress字段（2024-12-04）

#### 变更内容
在Agent生成结果的响应中添加 `islands_progress` 字段，与数据准备阶段的响应保持一致。

#### 影响的接口
- 接口 I：`server/device/{device_id}/object_detected/agent_response`
- 接口 II：`server/device/{device_id}/user_response/agent_response`

#### 响应字段变更
两个Agent响应主题新增 `islands_progress` 字段：
```json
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
```

#### 文件修改
- `agent_system/mqtt_handlers.py`：
  - `_process_agent_response` 函数新增查询 `islands_progress` 的逻辑
  - 在返回的 `response_data` 中添加 `islands_progress` 字段
- `.docs/APIdoc/agent_API.md`：更新两个Agent响应主题的文档，添加 `islands_progress` 字段说明

#### 说明
- `islands_progress` 字段格式与数据准备阶段的响应相同
- 如果用户没有激活的学习计划，该字段为 `null`
- 硬件设备可以在Agent响应中直接获取学习进度信息，无需额外查询

