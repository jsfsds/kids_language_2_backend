"""
StudyMiddleware
动态注入词汇候选池到 system prompt

职责：
1. 从 runtime context 读取 plan_ids 和 user_id
2. 查询 user_ongoing_plan 中 is_frozen=false 且 learning_type!=mastered 的词
3. 按优先级排序（review_due > learning > not_started）
4. 选取最多 5 个候选词
5. 拼接为 dynamic system prompt

Hook: wrap_model_call（用于修改 system_message）
"""
import logging
from typing import Callable

from langchain.agents.middleware import AgentMiddleware, ModelRequest, ModelResponse
from langchain.messages import SystemMessage

logger = logging.getLogger(__name__)

# 学习类型优先级映射
LEARNING_TYPE_PRIORITY = {
    "review_due": 0,
    "learning": 1,
    "not_started": 2,
}

# 候选池最大数量
MAX_CANDIDATE_WORDS = 5


class StudyMiddleware(AgentMiddleware):
    """
    词汇学习动态注入 Middleware

    查询当前用户的学习计划，筛选出可考察的候选词，
    按优先级排序后注入到 system message。
    """

    def wrap_model_call(
        self,
        request: ModelRequest,
        handler: Callable[[ModelRequest], ModelResponse],
    ) -> ModelResponse:
        """在模型调用前注入词汇候选池"""
        context = request.runtime.context

        plan_ids = context.get("plan_ids", [])
        user_id = context.get("user_id", "")

        if not plan_ids:
            # 无学习计划，使用情况 B 模板
            dynamic_prompt = self._build_empty_prompt()
        else:
            # 查询候选词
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
        按优先级排序后返回最多 MAX_CANDIDATE_WORDS 个。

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

            # 按优先级排序
            words_list.sort(
                key=lambda w: (
                    LEARNING_TYPE_PRIORITY.get(w["learned_type"], 99),
                    w["id"],  # 同优先级按 id 升序保证稳定
                )
            )

            # 取最多 5 个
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
        """构建情况 A：候选词非空的 dynamic prompt"""
        # 只展示可用词汇，不显示后端业务逻辑
        if candidates:
            words_text = ", ".join([f'"{w["words"]}"' for w in candidates])
        else:
            words_text = "(暂无)"

        return f"""
本轮可用词汇：{words_text}

你可以选择使用这些词汇，也可以不使用。如果使用，请在对话中自然地融入，让学习过程像聊天一样轻松愉快。我们会根据小朋友的回复来判断他是否掌握了这些单词。

回复要求：
- 每次回复不超过1-2个短句，总计不超过20个英文单词
- 使用非常简单的词汇，适合4-8岁儿童
- 保持自然、轻松的对话氛围
"""

    @staticmethod
    def _build_empty_prompt() -> str:
        """构建情况 B：候选词为空的 dynamic prompt"""
        return """
本轮没有特定的学习词汇，自然聊天就好。保持轻松愉快的氛围，专注于和小朋友的互动乐趣。
"""
