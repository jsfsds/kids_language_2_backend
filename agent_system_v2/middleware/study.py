"""
StudyMiddleware
动态注入词汇候选池到 system prompt

职责：
1. 从 runtime context 读取 plan_ids 和 user_id
2. 查询 user_ongoing_plan 中 is_frozen=false 且 learning_type!=mastered 的词
3. 选取最多 5 个候选词
4. 拼接词汇信息 + 回复规则为 dynamic system prompt（放在系统提示词最末尾）

Hook: wrap_model_call（用于修改 system_message）
"""
import logging
from typing import Callable

from langchain.agents.middleware import AgentMiddleware, ModelRequest, ModelResponse
from langchain.messages import SystemMessage

logger = logging.getLogger(__name__)

# LangSmith 追踪支持
try:
    from langsmith import traceable as _traceable
except ImportError:
    def _traceable(**kwargs):
        def _decorator(func):
            return func
        return _decorator

# 内部排序优先级（仅用于后端选词，不暴露给模型）
_LEARNING_TYPE_PRIORITY = {
    "review_due": 0,
    "learning": 1,
    "not_started": 2,
}

# 候选池最大数量
MAX_CANDIDATE_WORDS = 5

# ==================== AiMood 选项缓存 ====================

_cached_mood_options: list[dict] | None = None


def _get_mood_options() -> list[dict]:
    """
    查询 AiMood 表获取可选心情列表（带缓存）

    Returns:
        [{"mood": "happy", "description": "..."}, ...]
    """
    global _cached_mood_options
    if _cached_mood_options is not None:
        return _cached_mood_options
    try:
        from agent_system_v2.models import AiMood
        moods = list(AiMood.objects.values("mood", "description"))
        if moods:
            _cached_mood_options = moods
            logger.info(f"AiMood 缓存已加载: {len(moods)} 个选项")
            return _cached_mood_options
    except Exception as e:
        logger.error(f"查询 AiMood 表失败: {e}")
    # Fallback
    return [
        {"mood": "happy", "description": "开心"},
        {"mood": "excited", "description": "兴奋"},
        {"mood": "curious", "description": "好奇"},
        {"mood": "encouraging", "description": "鼓励"},
        {"mood": "playful", "description": "俏皮"},
    ]


# ==================== 回复规则（从静态提示词移至此处，保证位于系统提示词最后） ====================

RESPONSE_RULES = """
#### 回复语言与长度要求
- 你必须使用英语与小朋友对话，语气温暖、友好、充满鼓励
- 回复要非常简短自然，每次回复 1-2 个短句（总计不超过 20 个英文单词）
- 使用最基础、最常见的词汇和最简单的句式，适合中国儿童初学英语的水平
- 你就是这个角色本身，保持角色扮演的沉浸感
- 对话要有趣、生动，能激发儿童参与的兴趣
- 每轮回复结尾留一个简短的问题或互动点，引导儿童回应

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
- Don't 使用成人化的幽默、讽刺或双关语
"""


class StudyMiddleware(AgentMiddleware):
    """
    词汇学习动态注入 Middleware

    查询当前用户的学习计划，筛选候选词并注入到 system message。
    同时在末尾追加回复规则，确保规则位于系统提示词的最后。
    """

    @_traceable(name="StudyMiddleware", run_type="chain")
    def wrap_model_call(
        self,
        request: ModelRequest,
        handler: Callable[[ModelRequest], ModelResponse],
    ) -> ModelResponse:
        """在模型调用前注入词汇候选池和回复规则"""
        context = request.runtime.context

        plan_ids = context.get("plan_ids", [])

        if not plan_ids:
            dynamic_prompt = self._build_empty_prompt()
        else:
            candidate_words = self._query_candidate_words(plan_ids)

            if candidate_words:
                dynamic_prompt = self._build_candidate_prompt(candidate_words)
            else:
                dynamic_prompt = self._build_empty_prompt()

        # 注入到 system message
        new_content = list(request.system_message.content_blocks) + [
            {"type": "text", "text": dynamic_prompt}
        ]
        new_system_message = SystemMessage(content=new_content)

        return handler(request.override(system_message=new_system_message))

    @staticmethod
    def _query_candidate_words(plan_ids: list[int]) -> list[dict]:
        """
        查询候选词

        从 user_ongoing_plan 中查询 is_frozen=false 且 learning_type!=mastered 的词，
        内部按优先级排序后返回最多 MAX_CANDIDATE_WORDS 个。

        Returns:
            候选词列表，每个元素为 {"id": int, "words": str, "part_of_speech": str,
            "chinese_translation": str, "learned_type": str}
        """
        try:
            from user_system.models import UserOngoingPlan

            words_qs = UserOngoingPlan.objects.filter(
                plan_id__in=plan_ids,
                is_frozen=False,
            ).exclude(
                learned_type="mastered"
            ).values(
                "id", "words", "part_of_speech", "chinese_translation", "learned_type"
            )

            words_list = list(words_qs)

            if not words_list:
                return []

            # 内部排序（仅用于决定选哪 5 个，不暴露给模型）
            words_list.sort(
                key=lambda w: (
                    _LEARNING_TYPE_PRIORITY.get(w["learned_type"], 99),
                    w["id"],
                )
            )

            candidates = words_list[:MAX_CANDIDATE_WORDS]

            logger.info(
                f"StudyMiddleware: 查询到 {len(words_list)} 个可用词，"
                f"选取 {len(candidates)} 个候选词"
            )
            return candidates

        except Exception as e:
            logger.error(f"StudyMiddleware 查询候选词失败: {e}", exc_info=True)
            return []

    @staticmethod
    def _build_candidate_prompt(candidates: list[dict]) -> str:
        """构建有候选词时的 dynamic prompt + 回复规则 + mood选项"""
        words_lines = []
        for w in candidates:
            words_lines.append(
                f'- [word_id={w["id"]}] {w["words"]}'
                f'（{w["chinese_translation"]}）'
                f'- {w["part_of_speech"]}'
            )
        words_text = "\n".join(words_lines)
        mood_text = StudyMiddleware._build_mood_prompt()

        return f"""
#### 本轮对话词汇
以下是小朋友正在学习的一些英语单词。如果对话中有合适的机会，可以自然地提到其中一两个词，让小朋友在聊天中接触这些词汇。不需要刻意教学或测试，就像朋友之间自然聊到的一样。
- 你可以在回复中自然融入 0~2 个词汇，完全取决于对话是否合适
- 不要为了用词而让对话变得生硬或不自然
- 如果小朋友在回复中主动用到了这些词，说明ta正在掌握它们

{words_text}

重要：如果你在回复中使用了上面的词汇，请务必在 words_used_id 字段中填入对应的 word_id 数字列表。例如你用了 apple（word_id=41），则 words_used_id 填 [41]。如果没有使用任何候选词，则 words_used_id 填 []。
{RESPONSE_RULES}{mood_text}"""

    @staticmethod
    def _build_empty_prompt() -> str:
        """构建无候选词时的 dynamic prompt + 回复规则 + mood选项"""
        mood_text = StudyMiddleware._build_mood_prompt()
        return f"""
#### 本轮对话词汇
当前没有需要融入的学习词汇，请正常进行自然有趣的角色对话。
words_used_id 请填空列表 []。
{RESPONSE_RULES}{mood_text}"""

    @staticmethod
    def _build_mood_prompt() -> str:
        """构建 ai_mood 可选项提示"""
        moods = _get_mood_options()
        mood_lines = [f"- {m['mood']}: {m['description']}" for m in moods]
        mood_list_text = "\n".join(mood_lines)
        return f"""
#### ai_mood
Choose your current mood for ai_mood from ONLY these options:
{mood_list_text}
You MUST pick one value from the list above. Do NOT invent new mood values.
"""
