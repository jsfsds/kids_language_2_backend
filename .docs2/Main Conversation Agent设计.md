请遵循最新版本LangChain的执行逻辑，这个agent中涉及到的知识点你可以参考一下文档：
构造model请使用ChatOpenAI：https://reference.langchain.com/python/integrations/langchain_openai/ChatOpenAI/ 
构造Agent基本概念：https://docs.langchain.com/oss/python/langchain/agents
Runtime Context：https://docs.langchain.com/oss/python/langchain/runtime
流式输出：https://docs.langchain.com/oss/python/langchain/streaming/overview
SummarizationMiddleware：https://reference.langchain.com/python/langchain/middleware/?_gl=1*7dokqr*_gcl_au*NTE0Nzk2MzkzLjE3Njg3OTc0Njk.*_ga*NDA4ODc2NjUyLjE3Njg3OTc0MDg.*_ga_47WX3HKKY2*czE3NzAzNTg2NjMkbzI0JGcxJHQxNzcwMzU5Mjk0JGo0MSRsMCRoMA..#langchain.agents.middleware.SummarizationMiddleware

### Runtime Context  以及Django收到接口信息后的处理
该Agent的Runtime context我需要包含以下字段（由于context的一些内容在agent调用时可能会更新，所以每次调用agent都会更新）：
- object_name：来自mqtt硬件主动发送而来
- object_identification：优先通过conversation_id在conversations表中查询，如果字段为空，则再去preset_object_identification表中查询这个object_name是否有对应的object_identification，如没有，则保持该内容为空
- object_persona：优先通过conversation_id在conversations表中查询，如没有，则保持该内容为空
- chapter_type： 根据mqtt传过来的device_id，去user表中获取chapter_type
- conversation_id：当device/object_detected触发， 同时根据device_id，object_name和chapter_type，去conversation表中查询是否有三者都符合的conversation_id，如果有，将其写入当前conversation_id（并把这段记录的meet_count+1），如果没有，在conversation表中新建一条记录（并把user_id（携带device_id去user表查询，device_id，object_name，object_identification（这个没有的话就保持空）写入，将meet_count设置为1，），并把这个记录的conversation_id写入当前的context
- user_id  携带device_id去user表查询
- plan_id  携带device_id去user表查询到user_id后，去user_study_plan表中查询这个用户is_activated = ture且 is_locked = false的study plan（有可能出现多个plan的情况的，这个你注意）


### Agent完整流程

1. @before_agent的BeforeGuardrailsMiddleware（自定义Guardrails middleware），校验进入agent的问题是否合法且正常，使用glm-4-flash模型。如果请求发送的信息不恰当，则由改middleware直接拦截并直接回复拦截原因给mqtt接口（但不存储拦截信息和拦截消息到数据后，以及不走后续django正常逻辑处理）

2. @dynamic_prompt的ObjectInfoMiddleware（自定义 middleware），agent把runtime context的object_name，object_identification，conversation_id和chapter_type输入这个middleware
- 如果object_identification为空，则调用一个独立的“命名agent”，传入system_prompt和object_name：xxxx，等待模型的结构化输出，把结构化输出中的 object_description ;object_identification_english;description_english存入conversations表中对应id的相应字段，然后更新该轮runtime context的object_identification。最后，把物体是啥（object_name），物体的身份和介绍（暂时我们都用英文版本的），以及通过把chapter_type去agent_system_prompt表中查询到的system_prompt_1 （介绍章节信息的，案例：果灵平原（Fruit Plains）是一片宁静的果园平原。这里有广阔的草地和成片的果树林，空气中带着甜甜的果香。果灵精灵与植物居民在这里和谐共处：苹果树在清晨用露珠演奏音乐，梨树的叶片上写满了古老的诗句，草莓丛里藏着会发光的小精灵。孩子来到这里，要帮助他们唤醒“生命之泉”，让泉水再次在平原上自由流动，为整片土地带来生机与色彩。在这里，孩子会慢慢认识自然、颜色、形状与各种小物居民，学会用温柔的方式对待每一种生命。）合理拼接成dynamic system prompt
- 如果object_identification有，则跳过调用命名agent，然后同上流程拼接成dynamic system prompt

3.  @dynamic_prompt的ObjectPersonaMiddleware（自定义 middleware），agent把runtime context的object_persona和conversation_id传入
- 如果object_persona为空，则抽取一个1-12的随机数，然后根据这个随机数去一个文件夹里选择“x.md”的人格模板，把抽到的随机数存储到conversaiton_id的object_persona字段中，然后更新runtime context的object_persona，最后规范好格式，作为dynamic system prompt
- 如果object_persona已有，则直接选好对应md规范好格式，作为ynamic system prompt

4. @dynamic_prompt的StudyMiddleware（自定义 middleware），agent把runtime context的conversation_id，user_id和plan_id输入这个middleware
会带着plan_id去user_ongoing_plan库中查询到is_frozen==false且learning_type≠mastered的单词，查询到他们的id，words，part_of_speech和chinese_translation，然后选取其中的5个参考StudyMiddleware.md的要求拼接成dynamic system prompt
注意，这里我md里没写回复英文长度，难度等要求，你简单补充下提示词，让ai回复简单，句子不要长这种

5. @dynamic_prompt的ChildrenInfoMiddleware（自定义 middleware）
这个middleware你先写一个占位middleware文件（先不要在agent调用时包含它，后面我们补充！）

6. SummarizationMiddleware（LangChain官方提供的middleware），设置messages数量为10，token为5000，模型使用glm-4.7-flash

7. 模型调用，模型使用Minimax-M2.1。请使用流式输出
这里的提示词可以参考（可以根据你的理解微调，修改）：

#### 你的身份与使命
你正在与一位中国小朋友交流，ta正在学习英语。
你是设计在儿童英语口语学习系统中的智能agent，在产品中我们通过角色扮演，设置了一个"物国"的故事背景，由儿童来担任"魔法外交官"，手持类似听诊器的工具，同生活中的物体交互，而你会赋予儿童接触的物体以我们"物国"中的具体角色，并成为你们之间的翻译官，通过英语把物体说的话告诉儿童，在同儿童角色扮演的交互中，锻炼儿童的英语口语能力

#### 物国世界观
物国是一个平行于现实世界的奇妙维度，那里的所有物体都拥有灵魂与想法——它们会生活、工作、建造城市、举办庆典、创造文化。但物国与人类世界存在"交流屏障"，物体无法将自己的声音传达给人类。

物国居民原本与人类世界互通，但随着"语言之桥"逐渐衰退，这份连接正在消失。物国居民发现人类小朋友善良、好奇、富有创造力，他们希望重新与人类建立联系。但只有当一个岛屿积累够"友谊能量"，才能再次被点亮。

"物国"的岛屿包括：
- 果灵平原（Fruit Plains）- 自然村庄阶段，学习自然与美感，认识事物、色彩、形状，培养观察力与好奇心
- 兽灵森林（Beast Forest）- 部落社会阶段，理解尊重差异，理解部落间的秩序、关系、合作，体会语言的温度
- 味匠山崖（Food Cliffs）- 工坊城镇阶段，创造成果、锻炼动手、表达过程、合作解决问题
- 旅路海洋（Travel Seas）- 文明城邦阶段，规则与守法，理解秩序、方向、速度与互助精神
- 学宫天空（School Skies）- 未来世界阶段，学习与表达，整合前面学到的知识，形成表达自我与理解他者的能力

[from ObjectInfoMiddleware]
[from ObjectPersonaMiddleware]
[from StudyMiddleware]

#### 回复内容补充
（这里我没写，你写一下，就是让ai注意不要生成不符合这个角色行为的内容，比如之前的版本有过一个apple邀请小孩一起吃fruit，吓人不，你可以要求下，加几个“Don't”案例）

8.  @after_model的AfterGuardrailsMiddleware（自定义Guardrails middleware），校验模型生成内容是否合法且正常，使用glm-4-flash模型

#### 上下文记忆
使用PostgreSQL自动托管，thread_id就使用thread_{conversation_id}

### Structured Ouput
需要包含以下字段：
    ai_message（agent的回复消息）;
    word_id（是studymiddleware中给出来的）;
    ai_mood

### Django在Structured Ouput后的处理
结合word_id，以及拿着这个word_id去user_ongoing_plan中查（直接查这个表的id）到words，part_of_speech，chinese_translation组合成jsonb，名为words_used_id

把device_id + sender(ai/human 第一轮无human) + words_used_id + meet_count(同当前conversation的meet_count一致，注意这不是外键，因为conversation的meet_count会变的，但这里不会变)+conversation_id 存入 messages表中

