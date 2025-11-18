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
        "island_type": "string" | null
    },
    "tokens": {
        "access": "string",
        "refresh": "string"
    }
}
```

**响应字段说明：**
- `user.device_id`: 设备ID，如果用户未绑定设备则为 `null`
- `user.island_type`: 岛屿类型，如果未设置则为 `null`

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
        "island_type": "string" | null
    },
    "tokens": {
        "access": "string",
        "refresh": "string"
    }
}
```

**响应字段说明：**
- `user.device_id`: 设备ID，如果用户未绑定设备则为 `null`
- `user.island_type`: 岛屿类型，如果未设置则为 `null`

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
    "island_type": "string" | null
}
```

**错误响应：**
- `401 Unauthorized`: 未提供认证token或token无效
- `200 OK`: 获取成功

**响应字段说明：**
- `id`: 用户ID（UUID格式）
- `username`: 用户名
- `device_id`: 设备ID，如果用户未绑定设备则为 `null`
- `island_type`: 岛屿类型，如果未设置则为 `null`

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
        "level": "string"
    },
    {
        "id": 2,
        "dict_name": "string",
        "dict_num": 0,
        "cover_url": "string",
        "description": "string",
        "level": "string"
    }
]
```

**错误响应：**
- `401 Unauthorized`: 未提供认证token
- `200 OK`: 获取成功

**说明：**
- 返回所有可用的字典列表
- 每个字典包含 `id` 字段，可用于后续查询字典详情
- 字典按创建时间排序（可后续优化）
- 所有字段都可能为null（除了id、dict_name和dict_num有默认值）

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
- 返回指定字典的所有关键单词释义（`is_key_meaning=True`）
- 同一个单词的不同用法（不同词性和翻译）会合并到同一个对象的 `meanings` 数组中
- 每个单词对象包含：英文单词和该单词的所有含义数组
- 每个含义包含：词性、中文翻译、排序顺序

---

## 学习计划相关 API

### 9. 选择/切换学习计划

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
    "plan": {
        "id": 1,
        "dict_id": 1,
        "dict_name": "基础英语词汇",
        "is_activated": true,
        "learned_percentage": "0.00"
    }
}
```

**错误响应：**
- `400 Bad Request`: 请求参数错误
- `401 Unauthorized`: 未提供认证token
- `404 Not Found`: 字典不存在
- `200 OK`: 操作成功

**说明：**
- 如果用户之前没有选择过该字典的学习计划：
  - 创建新的学习计划记录（`learned_percentage=0.00`, `is_activated=true`）
  - 将该字典的所有关键单词（`is_key_meaning=True`）写入 `user_ongoing_plan` 表
  - 将该用户的其他计划设置为非激活状态（`is_activated=false`）
  - 返回消息："学习计划已创建并激活"
- 如果用户之前已经选择过该字典的学习计划：
  - 将该计划设置为激活状态（`is_activated=true`）
  - 将该用户的其他计划设置为非激活状态（`is_activated=false`）
  - 不修改 `user_ongoing_plan` 表（保留之前的学习进度）
  - 返回消息："学习计划已激活"
- 一次只能有一个学习计划处于激活状态
- 创建学习计划时，`user_ongoing_plan` 中的 `is_learned`、`is_reviewed`、`reviewed_typed` 都设置为默认值（False/0），`learned_time` 和 `reviewed_time` 保持为空

---

### 10. 删除学习计划

**接口地址：** `PUT /api/user/study-plan/delete/`

**请求头：**
```
Authorization: Bearer <access_token>
```

**请求体：**
```json
{
    "plan_id": 1
}
```

**响应示例：**
```json
{
    "message": "学习计划已删除"
}
```

**错误响应：**
- `400 Bad Request`: 请求参数错误
- `401 Unauthorized`: 未提供认证token
- `404 Not Found`: 学习计划不存在或无权访问
- `200 OK`: 删除成功

**说明：**
- 删除指定ID的学习计划
- 只能删除属于当前用户的学习计划
- 删除学习计划时，会同时删除 `user_ongoing_plan` 表中该计划的所有单词记录
- 删除操作不可恢复，请谨慎操作

---

### 11. 查看学习计划进度

 **接口地址：** `GET /api/user/study-plan/progress/?plan_id={plan_id}`

**请求头：**
```
Authorization: Bearer <access_token>
```

**查询参数：**
- `plan_id`: 学习计划ID（整数，必需）

**响应示例：**
```json
{
    "plan": {
        "id": 1,
        "dict_id": 1,
        "dict_name": "基础英语词汇",
        "learned_percentage": "25.50"
    },
    "words": [
        {
            "word": "orange",
            "meanings": [
                {
                    "part_of_speech": "noun",
                    "chinese_translation": "橙子",
                    "is_learned": true,
                    "is_reviewed": false
                },
                {
                    "part_of_speech": "adjective",
                    "chinese_translation": "橙色的",
                    "is_learned": false,
                    "is_reviewed": false
                }
            ]
        },
        {
            "word": "book",
            "meanings": [
                {
                    "part_of_speech": "n.",
                    "chinese_translation": "书",
                    "is_learned": true,
                    "is_reviewed": true
                }
            ]
        }
    ]
}
```

**错误响应：**
- `400 Bad Request`: plan_id参数缺失或格式错误
- `401 Unauthorized`: 未提供认证token
- `404 Not Found`: 学习计划不存在或无权访问
- `200 OK`: 获取成功

**说明：**
- 返回指定学习计划的进度信息
- `plan` 对象包含学习计划的基本信息和学习进度百分比
- `words` 数组包含该计划的所有单词及其学习状态
- 同一个单词的不同用法（不同词性和翻译）会合并到同一个对象的 `meanings` 数组中
- 每个含义包含：词性、中文翻译、是否已学习、是否已复习
- 单词按字母顺序排序，同一单词的不同含义按词性排序

---

### 12. 更新学习进度百分比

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
    "updated_plans": 2
}
```

**错误响应：**
- `401 Unauthorized`: 未提供认证token或token无效
- `500 Internal Server Error`: 更新失败（服务器内部错误）
- `200 OK`: 更新成功

**说明：**
- 更新当前用户所有学习计划的 `learned_percentage` 字段
- `learned_percentage` 计算公式：`(is_learned=true的数量 + is_reviewed=true的数量) / (对应dictionaries的dict_num * 2) * 100`
- `updated_plans` 表示成功更新的学习计划数量
- 该接口会重新计算并更新用户所有学习计划的进度百分比
- 如果某个计划的字典 `dict_num` 为 0，会跳过该计划的更新（避免除零错误）

---

