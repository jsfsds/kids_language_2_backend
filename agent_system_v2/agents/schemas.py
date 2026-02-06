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
        description="AI生成的英文对话文本，简短自然，不超过2-3个短句（总计不超过30个英文单词）"
    )
    words_used_id: list[int] = Field(
        default_factory=list,
        description="本轮使用的候选词 word_id 列表（来自 StudyMiddleware 候选池，可为空列表）"
    )
    ai_mood: str = Field(
        default="happy",
        description="AI当前心情：happy / excited / curious / encouraging / playful"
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
