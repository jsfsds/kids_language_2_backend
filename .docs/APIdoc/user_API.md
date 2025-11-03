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
        "username": "string"
    },
    "tokens": {
        "access": "string",
        "refresh": "string"
    }
}
```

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
        "username": "string"
    },
    "tokens": {
        "access": "string",
        "refresh": "string"
    }
}
```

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

## 用户相关 API

### 5. 绑定设备ID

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

### 6. 获取所有字典列表

**接口地址：** `GET /api/user/dictionaries/`

**请求头：**
```
Authorization: Bearer <access_token>
```

**响应示例：**
```json
[
    {
        "dict_name": "string",
        "dict_num": 0,
        "cover_url": "string",
        "description": "string",
        "level": "string"
    },
    {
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
- 字典按创建时间排序（可后续优化）
- 所有字段都可能为null（除了dict_name和dict_num有默认值）

---

