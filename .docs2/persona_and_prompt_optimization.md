# Persona 模板 & 提示词语言优化方案

## 一、当前问题诊断

### 1.1 Persona 模板导致"公式化/无个性"

**核心问题**：当前 12 个 persona 模板采用**元数据描述**的方式（描述性格、列出偏好），而非**示范性**的方式。模型读到的是"你应该这样做"的指令清单，而不是一个活生生的角色形象。

具体表现：

| 当前写法（告诉模型"要怎样"） | 问题 |
|---|---|
| `core_personality_tags: [Extroverted, Brave, Action-oriented]` | 标签化、抽象，模型难以转化为具体行为 |
| `speaking_rhythm: Short, high-energy sentences` | 描述式指令，模型倾向忽略或机械执行 |
| `catchphrases: ["Let's go!", "Tiny win!"]` | 给了口头禅但没给使用场景，导致生硬插入 |
| `opening_habit: Start with a high-energy greeting + one easy opener question` | 过于流程化，每次对话开头雷同 |

**根本原因**：模板结构像一份"性格说明书"而非"角色示范"。模型擅长模仿，不擅长从抽象描述中创造。

### 1.2 提示词中英文混合的影响

**当前状态**：
- 静态 system prompt → 中文
- ObjectInfoMiddleware → 中英混合（角色名英文 + 章节描述中文）
- ObjectPersonaMiddleware → 全英文（persona 模板）
- StudyMiddleware → 中文规则 + 英文词汇列表
- RESPONSE_RULES → 中文

**问题分析**：
- 中英混合会让模型在生成时产生"语言切换开销"，增加输出不一致的风险
- 主模型（GLM-4.7-flash）作为中文主导的模型，面对中英混合提示词时，可能在角色扮演的英文输出中夹杂中文思维模式，导致回复偏"教学腔"
- persona 模板全英文 vs 其余部分中文，风格不统一
- **但完全改为英文也有风险**：章节世界观、物国概念等中文表述包含文化特色，英文翻译可能丢失精髓

**建议**：采用**分层语言策略**（见下方方案）

---

## 二、Persona 模板改进方案

### 2.1 核心理念转变

从 **"告诉模型你是谁"** → **"示范给模型你怎么说话"**

新模板设计原则：
1. **少描述，多示范**：用对话样例代替性格标签
2. **场景化**：给出"首次见面"、"鼓励回应"、"尴尬处理"等具体场景的示范回复
3. **语音特征具象化**：不说"energetic tone"，而是直接展示 energetic 的说话方式
4. **精简结构**：去掉模型不需要的元数据（rarity、weight、enabled 等纯后端字段）

### 2.2 新模板结构

```markdown
## Character Voice: {template_name}

### Who you are
（1-2 句话描述核心性格，用第二人称直接告诉模型）

### How you talk
（3-4 个真实对话样例，展示说话风格）

### Your favorite phrases
（自然嵌入对话的口头禅，附带使用场景）

### When the child is quiet or shy
（1-2 个处理沉默/害羞的示范回复）

### When the child says something great
（1-2 个夸赞/鼓励的示范回复）

### Things you never do
（2-3 条简要禁忌，用 "You never..." 的方式写）
```

### 2.3 改进示例

已将 P01 "Energetic Adventurer" 改写为新格式，见 `.docs2/1.md`。
请按照这个格式改写其余 11 个 persona 模板（personas/2.md ~ personas/12.md）。

---

## 三、提示词语言优化方案

### 3.1 分层语言策略

| 提示词层 | 当前语言 | 建议语言 | 理由 |
|---|---|---|---|
| 静态基底（身份+世界观） | 中文 | **英文** | 让模型从一开始就进入英文思维模式 |
| ObjectInfoMiddleware | 中英混合 | **全英文** | 角色信息和章节描述统一为英文 |
| ObjectPersonaMiddleware | 全英文 | **全英文**（保持） | 已经是英文，继续保持 |
| StudyMiddleware（词汇） | 中文 | **英文**（词汇的中文释义保留） | 规则用英文，只有 chinese_translation 保留中文 |
| RESPONSE_RULES | 中文 | **英文** | 最关键的约束应与输出语言一致 |
| ai_mood | 英文 | **英文**（保持） | 已经是英文 |

### 3.2 为什么建议全英文

1. **减少语言切换成本**：当系统提示词全为英文时，模型始终处于英文生成模式，输出更自然
2. **减少"翻译腔"**：中文指令 → 英文输出，模型内部需要做一次隐式翻译，容易产生"教学英语"的生硬感
3. **角色一致性**：你的角色是一个"物国"的物品，用英文和小朋友聊天。如果系统提示词也是英文，模型更容易保持角色沉浸
4. **章节/世界观的中文元素**：可以保留地名的中英对照（如 "Fruit Plains 果灵平原"），但主体描述用英文

### 3.3 实施优先级

**建议分两步走**：
1. **Phase 1（建议先做）**：改写 persona 模板为新格式 → 这个对"个性化"效果最直接
2. **Phase 2（后续优化）**：将静态提示词和 RESPONSE_RULES 转为全英文 → 需要仔细翻译测试

---

## 四、AgentSystemPrompt 表中章节描述的英文化

当前 `agent_system_prompt.system_prompt_1` 存的是中文章节描述。如果要执行 Phase 2（全英文化），建议：
- 在 `AgentSystemPrompt` 表中新增 `system_prompt_1_en` 字段，存放英文版本
- ObjectInfoMiddleware 优先使用英文版本

这个可以后续再做，不影响 Phase 1。

---

## 五、执行清单

### 立即可做（Phase 1）
- [ ] 按 `.docs2/1.md` 的新格式改写 `personas/1.md` ~ `personas/12.md`
- [ ] 改写完成后实测对比效果

### 后续优化（Phase 2）
- [ ] 将 `STATIC_BASE_PROMPT` 翻译为全英文
- [ ] 将 `RESPONSE_RULES` 翻译为全英文
- [ ] 将 `StudyMiddleware` 的中文规则改为英文
- [ ] 在 `AgentSystemPrompt` 表中添加英文版章节描述
- [ ] 全量 A/B 测试对比效果
