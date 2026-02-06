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
        words_lines = []
        for w in candidates:
            words_lines.append(
                f'- [word_id={w["id"]}] word="{w["words"]}", '
                f'pos="{w["part_of_speech"]}", '
                f'learning_type="{w["learned_type"]}"'
            )
        words_text = "\n".join(words_lines)

        return f"""
【StudyMiddleware 注入上下文】

你正在进行"儿童英语词汇学习"对话，本轮词汇考察规则如下：

1) 候选词来源
- 仅来自当前学习计划中：is_frozen=false 且 learning_type!=mastered 的词。

2) 候选词优先级
- 优先级从高到低：review_due > learning > not_started。
- 同优先级按"最近考察时间更久优先"（若无该信息则按 word_id 升序）。

3) 本轮使用规则（非常重要）
- 你可以在本轮对话中选择使用 0~2 个候选词来进行自然考察。
- 优先使用 1 个候选词。
- 只有在不影响自然度与连贯性的前提下，才使用第 2 个词。
- 如果加入候选词会让表达生硬或不合理，则本轮不要强行加入（允许使用 0 个）。

4) 语气与难度要求
- 保持角色化、自然、儿童友好，不要出现"考试口吻"。
- 不要为了考词而牺牲剧情连贯性与语义合理性。
- 使用简单词汇和短句，适合 6-12 岁中国儿童的英语认知水平。
- 每次回复不超过 2-3 个短句，总计不超过 30 个英文单词。

5) 候选词列表（按优先级排序）
{words_text}

6) 输出约束
- 若你选择加入候选词，请确保句子自然、上下文通顺。
- 若未加入候选词，也完全允许。
- 在 words_used_id 字段中填入你实际使用的候选词 word_id 列表。
"""

    @staticmethod
    def _build_empty_prompt() -> str:
        """构建情况 B：候选词为空的 dynamic prompt"""
        return """
【StudyMiddleware 注入上下文】

你正在进行"儿童英语词汇学习"对话。

当前没有可用于本轮考察的候选词（原因：当前学习计划中不存在 is_frozen=false 且 learning_type!=mastered 的词）。

本轮规则：
1) 不进行词汇考察，不要强行插入学习词。
2) 正常进行沉浸式角色对话，优先保证自然性、趣味性和剧情连贯性。
3) 保持儿童友好表达，避免考试口吻。
4) 使用简单词汇和短句，适合 6-12 岁中国儿童的英语认知水平。
5) 每次回复不超过 2-3 个短句，总计不超过 30 个英文单词。
6) words_used_id 填空列表 []。
"""
