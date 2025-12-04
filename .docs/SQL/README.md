# 词典数据插入操作指南

## 文件说明

- `词典数据插入模板.sql` - SQL 模板文件，包含所有插入操作

---

## 操作流程

### 情况1：插入新词典

**准备工作**：从合作方获取 `doc_1.xlsx`（单词）、`doc_2.xlsx`（释义）、md文档（词典信息）

**步骤**：

1. 打开 `词典数据插入模板.sql`
2. 根据 xlsx 数据修改步骤1-4 的 VALUES
3. 依次执行各步骤的 SQL

### 情况2：插入关卡数据

**准备工作**：从合作方获取岛屿数量和各岛屿的 `island_N_words.xlsx`、`island_N_meanings.xlsx`

**步骤**：

1. 先执行步骤1更新 `island_num`
2. 根据各岛屿的 xlsx 数据，修改步骤2的 VALUES
3. 执行步骤2插入关卡数据

---

## Navicat 操作方法

### 执行 SQL

1. 连接到 PostgreSQL 数据库
2. 右键数据库 → **新建查询**
3. 将 SQL 粘贴到查询窗口
4. 修改 `★★★` 标记的变量值
5. **选中要执行的 SQL 语句** → 点击 **运行已选择的**（或 Ctrl+Shift+R）
6. 分步执行，每步执行后检查结果

### 从 Excel 导入（可选）

如果数据量大，可以使用 Navicat 的导入功能：
1. 右键表 → **导入向导**
2. 选择 Excel 格式
3. 映射字段
4. 执行导入

---

## PgAdmin 操作方法

### 执行 SQL

1. 连接到 PostgreSQL 数据库
2. 右键数据库 → **Query Tool**
3. 将 SQL 粘贴到查询窗口
4. 修改 `★★★` 标记的变量值
5. **选中要执行的 SQL 语句** → 点击 **Execute/Refresh**（或 F5）
6. 分步执行，每步执行后检查结果

### 从 CSV 导入（可选）

PgAdmin 支持 CSV 导入：
1. 将 Excel 另存为 CSV
2. 右键表 → **Import/Export Data**
3. 选择 Import，指定 CSV 文件
4. 配置分隔符、编码等
5. 执行导入

---

## 注意事项

1. **执行顺序**：必须按步骤顺序执行，因为后续步骤依赖前面的数据
2. **变量修改**：注意修改所有 `★★★` 标记的变量
3. **事务安全**：建议在测试环境先执行，确认无误后再在生产环境执行
4. **备份**：生产环境执行前建议备份数据库

---

## 常见问题

### Q: 如何获取刚插入的词典 ID？

```sql
SELECT id FROM dictionaries WHERE dict_name = '词典名称';
```

### Q: 如何检查单词是否已存在？

```sql
SELECT * FROM words WHERE words IN ('apple', 'book', 'cat');
```

### Q: 如何批量删除测试数据？

```sql
-- 先删除关卡数据
DELETE FROM dict_island WHERE dictionary_id = ?;
-- 再删除映射数据
DELETE FROM dict_word_meanings WHERE dictionary_id = ?;
-- 最后删除词典
DELETE FROM dictionaries WHERE id = ?;
```

