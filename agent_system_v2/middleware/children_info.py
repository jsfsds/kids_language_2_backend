"""
ChildrenInfoMiddleware（占位文件）
将来用于动态注入儿童个人信息（如学习偏好、互动风格等）到 system prompt

当前版本暂不启用，后续补充实现

Hook: wrap_model_call（预留）
"""
import logging
from typing import Callable

from langchain.agents.middleware import AgentMiddleware, ModelRequest, ModelResponse

logger = logging.getLogger(__name__)


class ChildrenInfoMiddleware(AgentMiddleware):
    """
    儿童信息动态注入 Middleware（占位）

    当前暂不启用。后续将从 LongtermMemory 和 User 表中读取儿童的：
    - 性格特征（personality_traits）
    - 兴趣话题（interest_topics）
    - 英语水平（english_level）
    - 激励触发点（motivation_triggers）

    并将这些信息拼接到 system prompt 中，帮助 AI 更好地适应每个儿童。
    """

    def wrap_model_call(
        self,
        request: ModelRequest,
        handler: Callable[[ModelRequest], ModelResponse],
    ) -> ModelResponse:
        """占位实现：直接透传"""
        # TODO: 后续实现儿童信息注入逻辑
        logger.debug("ChildrenInfoMiddleware: 占位，直接透传")
        return handler(request)
