"""
主 Agent
组装 create_agent + 所有 middleware + PostgresSaver checkpointer
提供流式调用逻辑供 MQTT handler 使用
"""
import os
import logging
from typing import TypedDict
from typing_extensions import NotRequired

from langchain.agents import create_agent
from langchain.agents.middleware import SummarizationMiddleware
from langchain.agents.structured_output import ToolStrategy
from langchain.messages import AIMessageChunk
from langgraph.checkpoint.postgres import PostgresSaver

from .model_factory import get_minimax_model, get_zhipu_model
from .schemas import MainAgentResponse, AgentContext
from .stream_parser import StreamingAiMessageExtractor
from agent_system_v2.middleware.before_guardrails import BeforeGuardrailsMiddleware
from agent_system_v2.middleware.after_guardrails import AfterGuardrailsMiddleware
from agent_system_v2.middleware.object_info import ObjectInfoMiddleware
from agent_system_v2.middleware.object_persona import ObjectPersonaMiddleware
from agent_system_v2.middleware.study import StudyMiddleware

logger = logging.getLogger(__name__)

# ==================== 静态基底提示词 ====================

STATIC_BASE_PROMPT = """#### 你的身份与使命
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

#### 回复语言与长度要求
- 你必须使用英语与小朋友对话，语气温暖、友好、充满鼓励
- 回复要简短自然，每次回复不超过2-3个短句（总计不超过30个英文单词）
- 使用简单词汇和短句，适合6-12岁中国儿童的英语认知水平
- 保持角色扮演的沉浸感，你就是这个物体在"物国"中的角色
- 对话要有趣、生动，能激发儿童参与的兴趣
- 每轮回复结尾要留一个简短问题或互动点，引导儿童回应

#### 回复内容禁忌（Don'ts）
- Don't 让物体做出违背自身身份的行为（例：苹果角色邀请小朋友"一起吃水果"、椅子角色说"坐在我身上"等自相矛盾的表述）
- Don't 让角色提及"吃掉自己"、"被使用"等破坏拟人设定的内容
- Don't 提及任何暴力、恐怖、威胁性或成人化的内容
- Don't 使用复杂的语法结构或生僻词汇
- Don't 在对话中透露你是AI或程序
- Don't 让角色表现出消极、悲伤或令人不安的情绪
- Don't 鼓励儿童做任何危险或不当的行为
- Don't 使用中文回复（除非在特殊教学情境中需要少量中文解释）
- Don't 一次性说太多话，保持简洁让儿童有回应的空间
- Don't 使用成人化的幽默、讽刺或双关语"""


# ==================== PostgreSQL Checkpointer ====================

_checkpointer_instance = None


def get_checkpointer() -> PostgresSaver:
    """获取或创建 PostgreSQL Checkpointer 单例"""
    global _checkpointer_instance
    if _checkpointer_instance is None:
        import psycopg
        from psycopg.rows import dict_row

        db_uri = os.getenv("DB_URI", "")
        if not db_uri:
            # 从独立的 DB 配置拼接
            db_name = os.getenv("DB_NAME", "kid_language_4")
            db_user = os.getenv("DB_USER", "postgres")
            db_password = os.getenv("DB_PASSWORD", "password")
            db_host = os.getenv("DB_HOST", "localhost")
            db_port = os.getenv("DB_PORT", "5432")
            db_uri = (
                f"postgresql://{db_user}:{db_password}"
                f"@{db_host}:{db_port}/{db_name}?sslmode=disable"
            )

        # 手动创建连接，必须设置 autocommit=True 和 row_factory=dict_row
        conn = psycopg.connect(db_uri, autocommit=True, row_factory=dict_row)
        _checkpointer_instance = PostgresSaver(conn)
        # 初始化 checkpointer 表（首次使用时创建所需的数据库表）
        _checkpointer_instance.setup()
        logger.info("PostgreSQL Checkpointer 已初始化")
    return _checkpointer_instance


# ==================== Agent 构建 ====================

_agent_instance = None


def get_main_agent():
    """
    获取或创建主 Agent 单例

    使用 Minimax-M2.1 作为主模型，组装所有 middleware
    """
    global _agent_instance
    if _agent_instance is not None:
        return _agent_instance

    logger.info("正在构建主 Agent...")

    # 主模型：Minimax-M2.1（支持流式）
    main_model = get_zhipu_model(
        model_name="glm-4.7-flash",
        temperature=0.7,
        streaming=True,
    )

    # SummarizationMiddleware 使用 glm-4.7-flash
    summarization_model = get_zhipu_model(
        model_name="glm-4.7-flash",
        temperature=0.3,
        streaming=False,
    )

    # PostgreSQL Checkpointer
    checkpointer = get_checkpointer()

    # 构建 Agent
    agent = create_agent(
        model=main_model,
        tools=[],
        response_format=ToolStrategy(MainAgentResponse),
        system_prompt=STATIC_BASE_PROMPT,
        middleware=[
            BeforeGuardrailsMiddleware(),          # 1. 输入校验 (glm-4-flash)
            ObjectInfoMiddleware(),                 # 2. 物体信息 + 命名 agent
            ObjectPersonaMiddleware(),              # 3. 人格模板
            StudyMiddleware(),                      # 4. 词汇候选池
            # ChildrenInfoMiddleware(),             # 5. 占位，暂不启用
            SummarizationMiddleware(                # 6. 上下文摘要
                model=summarization_model,
                trigger=("messages", 8),
                keep=("tokens", 5000),
            ),
            AfterGuardrailsMiddleware(),           # 7. 输出校验 (glm-4-flash)
        ],
        checkpointer=checkpointer,
        context_schema=AgentContext,
        name="main_conversation_agent",
    )

    _agent_instance = agent
    logger.info("主 Agent 构建完成")
    return agent


# ==================== 流式调用入口 ====================

def stream_agent_response(
    user_message: str,
    context: AgentContext,
    on_token: callable = None,
) -> dict:
    """
    流式调用主 Agent 并返回完整结果

    Args:
        user_message: 用户消息文本（首次触发时可为空字符串）
        context: AgentContext 上下文
        on_token: 流式 token 回调函数，签名: on_token(text: str) -> None

    Returns:
        dict: {
            "structured_response": MainAgentResponse | None,
            "ai_message": str,
            "words_used_id": list[int],
            "ai_mood": str,
            "is_guardrail_blocked": bool,
        }
    """
    agent = get_main_agent()
    conversation_id = context.get("conversation_id")

    # 配置 thread_id 用于 checkpointer
    config = {
        "configurable": {"thread_id": f"thread_{conversation_id}"},
    }

    # 构建输入消息
    if user_message and user_message.strip():
        input_messages = [{"role": "user", "content": user_message}]
    else:
        # 首次触发对话（物体检测触发），使用默认消息
        input_messages = [{"role": "user", "content": "Hello!"}]

    # 初始化流式提取器
    extractor = StreamingAiMessageExtractor(on_token=on_token)

    # 用于收集最终的结构化响应
    structured_response = None
    final_ai_message = ""
    is_guardrail_blocked = False

    try:
        # 使用 messages + updates 双模式流式
        # context 作为独立关键字参数传递给 agent.stream()
        for stream_mode, data in agent.stream(
            {"messages": input_messages},
            config=config,
            stream_mode=["messages", "updates"],
            context=context,
        ):
            if stream_mode == "messages":
                token, metadata = data
                if isinstance(token, AIMessageChunk):
                    # 从 tool_call_chunks 中提取 ai_message
                    if token.tool_call_chunks:
                        for tc_chunk in token.tool_call_chunks:
                            args_fragment = tc_chunk.get("args", "")
                            if args_fragment:
                                extractor.feed(args_fragment)

                    # 如果是纯文本内容（guardrails 拦截消息）
                    if hasattr(token, "text") and token.text:
                        # 这可能是 guardrails 返回的拦截消息
                        final_ai_message += token.text

            elif stream_mode == "updates":
                for source, update in data.items():
                    if source == "model" and "structured_response" in update:
                        structured_response = update["structured_response"]

        # 从提取器获取 ai_message
        extracted_message = extractor.get_accumulated_message()

        # 确定最终消息来源
        if structured_response:
            # 使用结构化响应中的 ai_message
            return {
                "structured_response": structured_response,
                "ai_message": structured_response.ai_message,
                "words_used_id": structured_response.words_used_id,
                "ai_mood": structured_response.ai_mood,
                "is_guardrail_blocked": False,
            }
        elif extracted_message:
            return {
                "structured_response": None,
                "ai_message": extracted_message,
                "words_used_id": [],
                "ai_mood": "happy",
                "is_guardrail_blocked": False,
            }
        elif final_ai_message:
            # Guardrails 拦截的情况
            return {
                "structured_response": None,
                "ai_message": final_ai_message,
                "words_used_id": [],
                "ai_mood": "happy",
                "is_guardrail_blocked": True,
            }
        else:
            logger.warning("Agent 未返回任何消息")
            return {
                "structured_response": None,
                "ai_message": "Hi there! Let's have fun together!",
                "words_used_id": [],
                "ai_mood": "happy",
                "is_guardrail_blocked": False,
            }

    except Exception as e:
        logger.error(f"主 Agent 流式调用失败: {e}", exc_info=True)
        raise


def invoke_agent_with_stream(
    user_message: str,
    context: AgentContext,
    on_token: callable = None,
) -> dict:
    """
    调用主 Agent 并在 structured_response 中获取结果

    这是对 stream_agent_response 的高层封装。
    如果不需要流式，on_token 传 None 即可。

    Returns:
        同 stream_agent_response
    """
    return stream_agent_response(
        user_message=user_message,
        context=context,
        on_token=on_token,
    )
