# User System API 文档

## 认证相关 API

### 1. 用户注册

**接口地址：** `POST /api/user/auth/register/`

**请求头：** 无需认证

**请求体：**
```json
{
    "username": "string",
    "password": "string",
    "password_confirmed": "string"
}
```

**响应示例：**
```json
{
    "message": "注册成功",
    "user": {
        "id": "uuid",
        "username": "string",
        "device_id": "string" | null,
        "chapter_type": "string" | null
    },
    "tokens": {
        "access": "string",
        "refresh": "string"
    }
}
```

**响应字段说明：**
- `user.device_id`: 设备ID，如果用户未绑定设备则为 `null`
- `user.chapter_type`: 章节类型，如果未设置则为 `null`

**错误响应：**
- `400 Bad Request`: 密码不一致、密码格式不符合要求、用户名已存在等
- `201 Created`: 注册成功

---

### 2. 用户登录

**接口地址：** `POST /api/user/auth/login/`

**请求头：** 无需认证

**请求体：**
```json
{
    "username": "string",
    "password": "string"
}
```

**响应示例：**
```json
{
    "message": "登录成功",
    "user": {
        "id": "uuid",
        "username": "string",
        "device_id": "string" | null,
        "chapter_type": "string" | null
    },
    "tokens": {
        "access": "string",
        "refresh": "string"
    }
}
```

**响应字段说明：**
- `user.device_id`: 设备ID，如果用户未绑定设备则为 `null`
- `user.chapter_type`: 章节类型，如果未设置则为 `null`

**错误响应：**
- `400 Bad Request`: 请求参数错误
- `401 Unauthorized`: 用户名或密码错误
- `403 Forbidden`: 账户已被禁用
- `200 OK`: 登录成功

---

### 3. 用户登出

**接口地址：** `POST /api/user/auth/logout/`

**请求头：**
```
Authorization: Bearer <access_token>
```

**请求体：**
```json
{
    "refresh_token": "string"
}
```

**响应示例：**
```json
{
    "message": "登出成功"
}
```

**错误响应：**
- `400 Bad Request`: 登出失败（token无效等）
- `401 Unauthorized`: 未提供认证token
- `200 OK`: 登出成功

**说明：**
- `access_token` 用于API认证，**有效期1小时**
- `refresh_token` 用于刷新access_token，有效期7天
- 登出时会尝试将refresh_token加入黑名单，使token失效
- 登出后旧的token将无法使用，但用户可以重新登录获取新token

---

### 4. 刷新 Access Token

**接口地址：** `POST /api/auth/token/refresh/`

**请求头：** 无需认证

**请求体：**
```json
{
    "refresh": "string"
}
```

**响应示例：**
```json
{
    "access": "string"
}
```

**错误响应：**
- `400 Bad Request`: refresh_token无效或已过期
- `401 Unauthorized`: refresh_token已被加入黑名单
- `200 OK`: 刷新成功

**说明：**
- 使用refresh_token获取新的access_token
- 如果启用了 `ROTATE_REFRESH_TOKENS`，旧的refresh_token将失效
- 刷新后的access_token有效期仍为1小时

---

### 5. 获取当前用户信息

**接口地址：** `GET /api/user/auth/me/`

**请求头：**
```
Authorization: Bearer <access_token>
```

**响应示例：**
```json
{
    "id": "uuid",
    "username": "string",
    "device_id": "string" | null,
    "chapter_type": "string" | null,
    "device_battery": number | null
}
```

**错误响应：**
- `401 Unauthorized`: 未提供认证token或token无效
- `200 OK`: 获取成功

**响应字段说明：**
- `id`: 用户ID（UUID格式）
- `username`: 用户名
- `device_id`: 设备ID，如果用户未绑定设备则为 `null`
- `chapter_type`: 章节类型，如果未设置则为 `null`
- `device_battery`: 设备电量（0-100，保留1位小数），如果未上报则为 `null`

**说明：**
- 需要有效的 access_token 进行认证
- 返回当前登录用户的基本信息
- 可用于前端获取用户状态和显示用户信息

---

## 用户相关 API

### 6. 绑定设备ID

**接口地址：** `POST /api/user/device/bind/`

**请求头：**
```
Authorization: Bearer <access_token>
```

**请求体：**
```json
{
    "device_id": "string"
}
```

**响应示例：**
```json
{
    "message": "设备绑定成功",
    "user": {
        "id": "uuid",
        "username": "string",
        "device_id": "string"
    }
}
```

**错误响应：**
- `400 Bad Request`: 设备已被其他用户绑定、请求参数错误
- `401 Unauthorized`: 未提供认证token
- `200 OK`: 绑定成功

**说明：**
- 每个device_id只能绑定一个用户
- 如果当前用户已有device_id，会被新值覆盖
- 绑定后device_id将写入用户记录

---

## 字典相关 API

### 7. 获取所有字典列表

**接口地址：** `GET /api/user/dictionaries/`

**请求头：**
```
Authorization: Bearer <access_token>
```

**响应示例：**
```json
[
    {
        "id": 1,
        "dict_name": "string",
        "dict_num": 0,
        "cover_url": "string",
        "description": "string",
        "chapter_num": 0
    },
    {
        "id": 2,
        "dict_name": "string",
        "dict_num": 0,
        "cover_url": "string",
        "description": "string",
        "chapter_num": 0
    }
]
```

**错误响应：**
- `401 Unauthorized`: 未提供认证token
- `200 OK`: 获取成功

**说明：**
- 返回所有可用的字典列表
- 每个字典包含 `id` 字段，可用于后续查询字典详情
- `chapter_num`: 词典包含的章节数量
- 字典按创建时间排序（可后续优化）
- 所有字段都可能为null（除了id、dict_name、dict_num和chapter_num有默认值）

---

### 8. 获取字典单词详情

**接口地址：** `GET /api/user/dictionaries/{dict_id}/words/`

**请求头：**
```
Authorization: Bearer <access_token>
```

**路径参数：**
- `dict_id`: 字典ID（整数）

**响应示例：**
```json
[
    {
        "word": "orange",
        "meanings": [
            {
                "part_of_speech": "noun",
                "chinese_translation": "橙子",
                "sort_order": 3
            },
            {
                "part_of_speech": "adjective",
                "chinese_translation": "橙色的",
                "sort_order": 4
            }
        ]
    },
    {
        "word": "book",
        "meanings": [
            {
                "part_of_speech": "n.",
                "chinese_translation": "书",
                "sort_order": 5
            }
        ]
    }
]
```

**错误响应：**
- `401 Unauthorized`: 未提供认证token
- `404 Not Found`: 字典不存在
- `200 OK`: 获取成功

**说明：**
- 返回指定字典的所有单词释义
- 同一个单词的不同用法（不同词性和翻译）会合并到同一个对象的 `meanings` 数组中
- 每个单词对象包含：英文单词和该单词的所有含义数组
- 每个含义包含：词性、中文翻译、排序顺序

---

### 9. 获取字典章节单词详情

**接口地址：** `GET /api/user/dictionaries/{dict_id}/chapters/words/`

**请求头：**
```
Authorization: Bearer <access_token>
```

**路径参数：**
- `dict_id`: 字典ID（整数）

**响应示例：**
```json
[
    {
        "chapter_inner_id": 1,
        "words": [
            {
                "word": "apple",
                "meanings": [
                    {
                        "part_of_speech": "n.",
                        "chinese_translation": "苹果",
                        "sort_order": 1
                    }
                ]
            },
            {
                "word": "book",
                "meanings": [
                    {
                        "part_of_speech": "n.",
                        "chinese_translation": "书",
                        "sort_order": 2
                    },
                    {
                        "part_of_speech": "v.",
                        "chinese_translation": "预订",
                        "sort_order": 3
                    }
                ]
            }
        ]
    },
    {
        "chapter_inner_id": 2,
        "words": [
            {
                "word": "cat",
                "meanings": [
                    {
                        "part_of_speech": "n.",
                        "chinese_translation": "猫",
                        "sort_order": 4
                    }
                ]
            }
        ]
    }
]
```

**错误响应：**
- `401 Unauthorized`: 未提供认证token
- `404 Not Found`: 字典不存在
- `200 OK`: 获取成功

**说明：**
- 返回指定字典中已分配到各章节的单词详情
- **只返回 `dict_chapter` 表中已有的单词**（已分配到章节的单词）
- 如果词典有 115 个单词，但只有前 2 个章节共 40 个单词已分配，则只返回这 40 个单词
- 如果某个章节还未分配单词，则该章节不会出现在结果中
- 结果按 `chapter_inner_id` 升序排列，每个章节内的单词按 `sort_order` 排序
- 同一个单词的不同释义会合并到同一个对象的 `meanings` 数组中

---

## 学习计划相关 API

### 10. 选择/切换学习计划

**接口地址：** `PUT /api/user/study-plan/select/`

**请求头：**
```
Authorization: Bearer <access_token>
```

**请求体：**
```json
{
    "dict_id": 1
}
```

**响应示例：**
```json
{
    "message": "学习计划已创建并激活",
    "dict_id": 1,
    "dict_name": "基础英语词汇",
    "chapter_num": 5,
    "plans": [
        {
            "id": 1,
            "chapter_inner_id": 1,
            "is_activated": true,
            "is_locked": true,
            "learned_percentage": "0.00"
        },
        {
            "id": 2,
            "chapter_inner_id": 2,
            "is_activated": true,
            "is_locked": true,
            "learned_percentage": "0.00"
        }
    ]
}
```

**错误响应：**
- `400 Bad Request`: 请求参数错误、字典尚未配置章节数据
- `401 Unauthorized`: 未提供认证token
- `404 Not Found`: 字典不存在
- `200 OK`: 操作成功

**说明：**
- 创建时会为该字典的每个章节创建一条 `user_study_plan` 记录
- 只有 `dict_chapter` 表中已有的章节才会被创建
- 每条记录的 `is_locked` 默认为 `true`，`is_activated` 为 `true`
- 从 `dict_chapter` 表拉取单词，创建 `user_ongoing_plan` 记录
- 激活时会激活该字典的所有章节计划，取消激活其他字典的计划
- 如果用户之前已创建过该字典的学习计划，则只进行激活切换

---

### 11. 删除学习计划

**接口地址：** `PUT /api/user/study-plan/delete/`

**请求头：**
```
Authorization: Bearer <access_token>
```

**请求体：**
```json
{
    "dict_id": 1
}
```

**响应示例：**
```json
{
    "message": "学习计划已删除",
    "deleted_plans": 5
}
```

**错误响应：**
- `400 Bad Request`: dict_id参数缺失或格式错误
- `401 Unauthorized`: 未提供认证token
- `404 Not Found`: 学习计划不存在或无权访问
- `200 OK`: 删除成功

**说明：**
- 删除该用户该字典的所有章节学习计划
- 同时删除关联的 `user_ongoing_plan` 记录
- `deleted_plans` 返回删除的计划数量（即章节数量）
- 删除操作不可恢复，请谨慎操作

---

### 12. 查看学习计划进度

**接口地址：** `GET /api/user/study-plan/progress/?dict_id={dict_id}`

**请求头：**
```
Authorization: Bearer <access_token>
```

**查询参数：**
- `dict_id`: 字典ID（整数，必需）

**响应示例：**
```json
{
    "dict_id": 1,
    "dict_name": "基础英语词汇",
    "chapter_num": 5,
    "chapters": [
        {
            "chapter_inner_id": 1,
            "plan_id": 1,
            "is_activated": true,
            "is_locked": false,
            "learned_percentage": "50.00",
            "words": [
                {
                    "word": "apple",
                    "meanings": [
                        {
                            "part_of_speech": "n.",
                            "chinese_translation": "苹果",
                            "learned_type": "mastered",
                            "is_frozen": false
                        }
                    ]
                },
                {
                    "word": "book",
                    "meanings": [
                        {
                            "part_of_speech": "n.",
                            "chinese_translation": "书",
                            "learned_type": "learning",
                            "is_frozen": false
                        }
                    ]
                }
            ]
        },
        {
            "chapter_inner_id": 2,
            "plan_id": 2,
            "is_activated": true,
            "is_locked": true,
            "learned_percentage": "0.00",
            "words": [...]
        }
    ]
}
```

**错误响应：**
- `400 Bad Request`: dict_id参数缺失或格式错误
- `401 Unauthorized`: 未提供认证token
- `404 Not Found`: 字典不存在、学习计划不存在
- `200 OK`: 获取成功

**说明：**
- 返回指定字典的所有章节学习进度
- 按 `chapter_inner_id` 升序排列
- 每个章节包含：章节序号、计划ID、激活状态、锁定状态、学习进度、单词列表
- 同一个单词的不同释义会合并到 `meanings` 数组中
- 每个释义包含：词性、中文翻译、学习状态（`learned_type`）、是否冻结（`is_frozen`）
- `learned_type` 可选值：`not_started`（未开始）、`learning`（学习中）、`review_due`（待复习）、`mastered`（已掌握）

---

### 13. 更新学习进度百分比

**接口地址：** `POST /api/user/study-plan/update-percentage/`

**请求头：**
```
Authorization: Bearer <access_token>
```

**请求体：** 无

**响应示例：**
```json
{
    "message": "学习进度已更新",
    "updated_plans": 10
}
```

**错误响应：**
- `401 Unauthorized`: 未提供认证token或token无效
- `500 Internal Server Error`: 更新失败（服务器内部错误）
- `200 OK`: 更新成功

**说明：**
- 更新当前用户所有学习计划的 `learned_percentage` 字段
- `learned_percentage` 计算公式（加权计分制）：
  - 每个单词根据 `learned_type` 分配权重：
    - `not_started` → 0 分
    - `learning` → 1 分
    - `review_due` → 2 分
    - `mastered` → 3 分
  - `learned_percentage = (总分 / 60) × 100`
  - 示例：20 个单词全部为 `review_due` → 20×2 = 40 → 40/60×100 = 66.67%
  - 上限为 100.00%
- `updated_plans` 表示成功更新的学习计划数量（按章节计算）
- 该接口会重新计算并更新用户所有章节学习计划的进度百分比
- 如果某个章节在 `user_ongoing_plan` 中没有记录，会跳过该计划的更新
- **解锁逻辑**：当某个已解锁章节的 `learned_percentage >= 80%` 时，自动解锁下一个章节

---
