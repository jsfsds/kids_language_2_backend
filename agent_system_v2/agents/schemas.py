"""
Pydantic 结构化输出 Schema
定义主 Agent 和命名子 Agent 的输出格式
"""
from pydantic import BaseModel, Field
from typing import TypedDict
from typing_extensions import NotRequired


# ==================== 命名子 Agent 输出 ====================

class NamingAgentResponse(BaseModel):
    """命名子 Agent 的结构化输出"""
    object_identification: str = Field(
        description="中文身份名，4-10个中文字的角色化称谓"
    )
    description: str = Field(
        description="中文简介，1句话，28-55字，描述角色在章节里的职责/价值"
    )
    object_identification_english: str = Field(
        description="英文身份名，Title Case，2-5个英文词"
    )
    description_english: str = Field(
        description="英文简介，1句话，约14-26个英文词"
    )


# ==================== 主 Agent 输出 ====================

class MainAgentResponse(BaseModel):
    """主 Agent 的结构化输出（使用 ToolStrategy）"""
    ai_message: str = Field(
        description="你的英文回复，1-2个简短句子，总计不超过20个英文单词"
    )
    words_used_id: list[int] = Field(
        default_factory=list,
        description=(
            "你在本轮回复中实际使用了哪些候选词汇？"
            "填入这些词汇的 word_id 数字列表。"
            "例如回复中包含了 apple(word_id=41) 和 banana(word_id=42)，则填 [41, 42]。"
            "如果没有使用任何候选词，则填 []。"
        ),
    )
    ai_mood: str = Field(
        default="happy",
        description=(
            "Your current mood. "
            "MUST be one of the mood options listed in the system prompt. "
            "Do NOT invent new values."
        ),
    )


# ==================== Runtime Context ====================

class AgentContext(TypedDict):
    """主 Agent 的 Runtime Context，通过 context_schema 传递"""
    object_name: str
    object_identification: NotRequired[str]
    object_identification_english: NotRequired[str]
    description_english: NotRequired[str]
    object_persona: NotRequired[int]
    chapter_type: str
    conversation_id: int
    user_id: str
    plan_ids: list[int]
    meet_count: int
    device_id: str
