## 后端整体架构概览

本项目的后端基于 **Django 5.2 + Django REST Framework + PostgreSQL** 搭建，采用典型的多应用拆分结构：`user_system` 负责用户、词典和学习计划等「相对静态、结构化」的数据域，`agent_system` 负责与实体玩具交互、对话记忆、以及基于 LangChain 的智能体推理逻辑。通过 `MQTT` 与硬件设备通信，用 `HTTP REST API` 支撑家长端/管理端应用，二者共同围绕同一套 PostgreSQL 数据模型运转。这样的分层可以把「业务状态管理」和「智能推理引擎」清晰解耦：前者强调一致性和事务，后者强调灵活性与可扩展的 AI 能力。

在运行时，设备通过 `device/xxx` 主题上报状态或事件，后端由 `agent_system.mqtt_client.MQTTClient` 维护与 Broker 的长连接，并在 `agent_system.mqtt_handlers` 中完成主题到具体业务处理函数的路由。每条 MQTT 消息在独立线程池中处理，并在每个线程里单独维护数据库连接，避免阻塞主循环和连接泄漏。完成数据准备后，`agent_system.agent_service.invoke_agent` 调用 LangChain 的 Agent，使用 PostgreSQL Checkpointer（`langgraph.checkpoint.postgres.PostgresSaver`）以 `conversation_id` 为 `thread_id` 持久化对话上下文，最终将结构化结果写回数据库并通过 MQTT 反馈给实体玩具。

## 用户模块（user_system）的数据模型与职责

`user_system.models.User` 基于 `AbstractUser` 扩展，引入 `UUID` 作为主键，同时增加 `device_id`、`island_type` 与 `device_battery` 字段。`device_id` 唯一约束并建立索引，使服务器可以在收到设备侧 MQTT 消息时用 O(1) 复杂度快速反查到绑定用户；`island_type` 表示当前游戏/岛屿类型，是后续在 `agent_system` 中选择系统提示词和物体身份映射的关键，也是 `device/agent_type` 消息的核心负载；`device_battery` 则通过十进制字段记录设备电量百分比，便于在家长端展示和做低电量提醒。之所以选择在用户表上直接挂载这三个字段，而不是单独建「设备表」，是因为在当前版本中设备与用户是一对一绑定，直接放在 `User` 上可以减少一次关联查询，简化 MQTT 处理逻辑。

围绕「词典与学习计划」，后端采用了相对细粒度的拆表设计。`Dictionary` 定义了一本单词书的基本元数据；`Word` 代表唯一的英文单词拼写；`WordMeaning` 以多行记录承载同一个单词的不同词性、中文释义与内部序号；`DictWordMeaning` 作为三元关系表，把某本词典里的某个单词的某个释义与排序信息绑定起来。进一步地，`DictIsland` 把词典拆分为若干「岛屿/关卡」，记录「这本词典的第 N 个岛屿包含哪些具体单词释义」。这种层层映射的设计，使得词库和分册结构是高度可重用的：一个 `WordMeaning` 可以被多个字典、多条岛屿记录复用，而关卡调整也只需要在 `DictIsland` 层面操作，不影响底层词库。

面向用户个体的学习进度管理，则由 `UserStudyPlan` 和 `UserOngoingPlan` 共同完成。前者是「概要层面的学习计划」，一条记录对应某个用户在某本字典中、某个 `island_inner_id` 下的进度状态，包含 `is_activated`（是否属于当前激活的字典）、`is_locked`（是否解锁）、`learned_percentage`（整体掌握度）等字段。通过 `unique_together(user, dictionary, island_inner_id)` 保证一个用户在一本文本的某个岛屿上只有一条计划记录，便于后续做简单的过滤和更新。后者 `UserOngoingPlan` 可以理解为「AI 工作表」：每一行存储某个用户在某个学习计划下的一个具体单词 + 词性 + 中文释义，以及与记忆相关的状态位（`is_learned`、`is_reviewed`、`reviewed_typed` 和对应时间戳）。在 Agent 返回使用了哪些单词后，系统可以精确更新对应行的学习状态，再通过工具函数按「已学 + 已复习」数量反推回 `UserStudyPlan.learned_percentage`。

从 API 设计上，`user_system` 提供了一整套围绕上述模型的 REST 接口：如获取词典列表和详细单词释义、按字典创建/切换/删除学习计划、查看各个岛屿的学习进度，以及触发统一的进度百分比重算。接口返回的数据结构与模型是一一对应的，例如 `GET /api/user/study-plan/progress/` 会对每个岛屿返回 `island_inner_id`、`plan_id`、`is_activated`、`is_locked` 与按 `UserOngoingPlan` 汇总出的学习百分比，并附带该岛屿下所有单词的学习/复习状态。这种「API 紧贴模型」的设计，使前端在展示和状态同步时不需要做额外推断，也为后续在 Agent 侧精准筛选「待学习/待复习」词汇打下基础。

## 智能体模块（agent_system）与 MQTT 流程

`agent_system` 的核心职责，是把来自实体玩具的 MQTT 事件转化为「有上下文记忆的语言任务」，再通过 LangChain Agent 生成结构化的教学对话结果，同时把这些结果和对话轨迹沉淀回数据库。围绕这一目标，模块内部又拆分为三类模型：对话与记忆（`Conversation`、`LongTermMemory`、`Message`）、世界观与提示词配置（`PresetObjectIdentification`、`AgentSystemPrompt`、`AiMood`），以及 MQTT 客户端与处理流程。

在数据层面，`Conversation` 用于记录一次以「物体」为中心的会话：包括所属用户、设备 ID、YOLO 识别出的 `object_name`、可能存在的 `object_identification`（物国中的身份）、当前 `island_type` 与是否仍在进行中的标记 `is_active`。`LongTermMemory` 则是跨多轮会话的「长期记忆」：按 `user + device_id + island_type + object_name` 建立唯一约束，记录「与这个物体一共有多少轮对话」以及「上一轮的总结」。这样的拆分让系统既可以快速获取「当前这轮对话的详细消息」（通过 `Message`），又能在构造 Agent 提示词时拿到更高层级的历史概览（对话次数和中文总结），使提示词在保持稳定结构的同时具备足够个性化的上下文。

在提示词和情绪设计上，`AgentSystemPrompt` 以 `island_type` 为主键，为每种岛屿提供最多四段可配置的系统提示词，用于补充基础世界观下的场景细节；`AiMood` 预置了有限集合的 AI 心情枚举（如 happy / excited / confused），并提供中文解释，便于运营或家长侧理解；`Message` 则通过 `sender` 区分「ai」与「human」，在 `words_used` JSON 字段中记录 Agent 使用的单词列表，并通过外键 `mood_id` 关联心情。这样的设计一方面让 Agent 输出被严格约束为 `AgentResponse` 模型中定义的结构（包括 `words_used`、`part_of_speech`、`chinese_translation` 和 `ai_mood`），另一方面又通过 `UserOngoingPlan` 的回查，把这些抽象输出重新落地为具体的词汇掌握度。

在通信层面，`MQTTClient` 被实现为单例，负责集中管理连接、订阅和发布，并使用线程池处理消息回调。在 `mqtt_handlers` 中，每类主题被拆成独立的处理函数，并通过 `(device_id, topic_type)` 级别的细粒度锁防止同一设备上的并发冲突：  
`device/agent_type` 用于同步 `User.device_id` 绑定的用户的 `island_type` 和 `device_battery`；  
`device/object_detected` 在收到 `device_id + object_name` 后，首先查找绑定用户及其 `island_type`，再查找 `PresetObjectIdentification` 中是否已有预设身份，创建新的 `Conversation` 与更新/创建 `LongTermMemory`，生成一段「学习需求字符串」（只基于当前激活且未锁定的岛屿计划中的待学/待复习单词），并根据 `island_type` 读取 `AgentSystemPrompt`。这些数据被打包成 `agent_data`，既通过 MQTT 返回给设备，也作为后续 LangChain Agent 的上下文输入。

紧接着，处理函数会调用 `invoke_agent`：该函数将上述上下文写入 `_current_context`，通过 `@dynamic_prompt` 装饰器构造一段包含世界观、岛屿设定、物体信息、学习需求以及「五种对话情境」的系统提示词，并用 `conversation_id` 映射到 LangGraph 的 `thread_id`，在 PostgreSQL 中持久化对话上下文。模型使用 SiliconFlow 托管的 `deepseek-ai/DeepSeek-V3.1-Terminus`，通过 `ToolStrategy(AgentResponse)` 强制输出为结构化 JSON。处理结果 `_process_agent_response` 会更新 `Conversation` 与 `LongTermMemory` 中的 `object_identification`，按 `ai_mood` 查表获取 `mood_id`，落盘一条 AI 消息记录，并基于 `UserOngoingPlan` 识别出本轮真正被用到且属于当前学习计划的动词、名词、形容词等，最终连同各岛屿的学习进度一起，通过 `server/device/.../agent_response` 主题回传给硬件。

`device/user_response` 则在此基础上增加了一层「单词掌握度判定」：当设备上传儿童语音转写文本和可能涉及到的若干词性单词后，系统调用小 Agent `word_mastery_agent`，为每个词返回 `is_passed` 标志；对于通过的词，更新 `UserOngoingPlan` 中对应行的 `is_learned` / `is_reviewed` 状态并在需要时触发 `UserStudyPlan.learned_percentage` 的重算；对于未通过的词，则整理成 `failed_words_info` 交给 `_generate_learning_requirements_for_user_response`，在下一轮对话中有意识地聚焦这些薄弱点。随后流程再次回到 `invoke_agent`，这次传入真实的 `human_message` 且 `is_first_talk=False`，形成「基于儿童上一轮表达实时自适应」的循环。

最后，`device/user_stop` 提供了一个显式的「对话收尾」入口：在收到终止请求后，系统读取该会话下所有 `Message` 记录，按时间顺序整理为列表，调用 `conversation_summary_agent` 生成一段 50–150 字的中文总结，并同时写入当前 `Conversation` 和对应的 `LongTermMemory.last_conversation_summary`。这样既能在家长侧以简洁自然语言回顾本次互动，也能在下次与同一物体再开启对话时，把这段总结作为高阶语境输入到主 Agent 的动态提示词中。

## 架构设计取舍与扩展性考虑

整体来看，后端并没有追求过度复杂的微服务拆分，而是在单一 Django 项目中，通过应用级隔离把「用户与学习计划」和「对话智能体」划分成两个协作域。`user_system` 中的模型尽量保持范式化，强调的是可维护的业务约束与查询效率；`agent_system` 则更多围绕 LangChain 的调用模式和 MQTT 消息流设计，强调边界清晰、幂等性以及在失败情况下的可恢复性（大量逻辑都包裹在数据库事务中，同时对 JSON 解析错误、用户不存在、学习计划缺失等场景做了明确的错误响应）。在 AI 相关部分选择结构化输出、有限心情枚举和外键映射，也是为了让智能体在「儿童友好、世界观统一」的前提下，能稳定地与现有学习计划数据结构对齐，而不是生成不可落地的自由文本。

这套设计使得后端既能支撑当前版本「一个用户绑定一台设备、围绕单词书和岛屿推进学习」的核心需求，也为后续演进留下空间：例如未来若需要支持一人多设备，可以在 `User` 之外增设独立 `Device` 表，并复用现有的 `device_id` 关联逻辑；若要扩展更多 Agent 能力（如家长端报告生成），也可以在不改动 `user_system` 的前提下，在 `agent_system` 中新增专用的 AgentService 和 MQTT/HTTP 入口，从而保持架构的稳定与演进的灵活度。


