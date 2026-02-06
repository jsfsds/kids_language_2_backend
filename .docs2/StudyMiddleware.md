非常好，这里按你“简化后的约束”给你最终版。

---

## StudyMiddleware 逻辑概述（before_model）


### 1) 查询候选词（硬过滤）

从当前激活学习计划中查询满足条件的词：

- `is_frozen = false`
    
- `learning_type != mastered`
    

### 2) 排序（你同意的逻辑）

按优先级排序：

1. `review_due`（最高）
    
2. `learning`
    
3. `not_started`
    

同优先级内再按“最近考察时间最久优先”（若有该字段），否则按 `word_id` 升序保证稳定可复现。

### 3) 固定候选池数量

- **默认候选池固定为 5 个**（不是区间）
    
- 若可用词 < 5，则取实际数量
    

### 4) 注入策略（不做场景适配）

- 本轮“建议考察”是**可选**：可放 0~2 个词
    
- 优先建议放 1 个；若自然可再放第 2 个
    
- 如果放词会导致句子生硬，就允许 0 个
    

### 5) 输出给主模型的方式

StudyMiddleware 产出一段 **dynamic_system_prompt 片段**（结构化文本），供主 Agent 在生成时参考。  
这符合 LangChain middleware 在 `before_model` 钩子做动态上下文注入的典型用法。([LangChain Docs](https://docs.langchain.com/oss/python/langchain/middleware/custom?utm_source=chatgpt.com "Custom middleware - Docs by LangChain"))

---

## 中文 system_prompt 注入模板（完整）

> 你要的是“不同情况下最终注入内容”，下面给可直接使用的**完整文本**。

### 情况 A：候选词非空（常见）

```text
【StudyMiddleware 注入上下文】

你正在进行“儿童英语词汇学习”对话，本轮词汇考察规则如下：

1) 候选词来源
- 仅来自当前学习计划中：is_frozen=false 且 learning_type!=mastered 的词。

2) 候选词优先级
- 优先级从高到低：review_due > learning > not_started。
- 同优先级按“最近考察时间更久优先”（若无该信息则按 word_id 升序）。

3) 本轮使用规则（非常重要）
- 你可以在本轮对话中选择使用 0~2 个候选词来进行自然考察。
- 优先使用 1 个候选词。
- 只有在不影响自然度与连贯性的前提下，才使用第 2 个词。
- 如果加入候选词会让表达生硬或不合理，则本轮不要强行加入（允许使用 0 个）。

4) 语气要求
- 保持角色化、自然、儿童友好，不要出现“考试口吻”。
- 不要为了考词而牺牲剧情连贯性与语义合理性。

5) 候选词列表（按优先级排序）
- [word_id=202] word="sweet", pos="adj", learning_type="review_due"
- [word_id=101] word="apple", pos="noun", learning_type="learning"
- [word_id=305] word="red", pos="adj", learning_type="not_started"
- ...
- ...

6) 输出约束
- 若你选择加入候选词，请确保句子自然、上下文通顺。
- 若未加入候选词，也完全允许。
```

---

### 情况 B：候选词为空（无可考察词）

```text
【StudyMiddleware 注入上下文】

你正在进行“儿童英语词汇学习”对话。

当前没有可用于本轮考察的候选词（原因：当前学习计划中不存在 is_frozen=false 且 learning_type!=mastered 的词）。

本轮规则：
1) 不进行词汇考察，不要强行插入学习词。
2) 正常进行沉浸式角色对话，优先保证自然性、趣味性和剧情连贯性。
3) 保持儿童友好表达，避免考试口吻。
```

-