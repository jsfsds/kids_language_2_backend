"""
ObjectPersonaMiddleware
动态注入物体人格特质模板到 system prompt

职责：
1. 从 runtime context 读取 object_persona 和 conversation_id
2. 如果 object_persona 为空 → 随机抽取 1-12 → 存入 conversations 表 → 更新 context
3. 读取对应 personas/{x}.md 文件内容
4. 拼接为 dynamic system prompt

Hook: wrap_model_call（用于修改 system_message）
"""
import os
import random
import logging
from typing import Callable

from langchain.agents.middleware import AgentMiddleware, ModelRequest, ModelResponse
from langchain.messages import SystemMessage

logger = logging.getLogger(__name__)

# personas 目录路径
PERSONAS_DIR = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
    "personas"
)

# LangSmith 追踪支持
try:
    from langsmith import traceable as _traceable
except ImportError:
    def _traceable(**kwargs):
        def _decorator(func):
            return func
        return _decorator


class ObjectPersonaMiddleware(AgentMiddleware):
    """
    物体人格特质动态注入 Middleware

    从 personas/ 目录读取人格模板 MD 文件并注入到 system message。
    如果 conversation 还没有分配人格，则随机抽取一个。
    """

    @_traceable(name="ObjectPersonaMiddleware", run_type="chain")
    def wrap_model_call(
        self,
        request: ModelRequest,
        handler: Callable[[ModelRequest], ModelResponse],
    ) -> ModelResponse:
        """在模型调用前注入人格特质模板"""
        context = request.runtime.context

        object_persona = context.get("object_persona")
        conversation_id = context.get("conversation_id")

        return self._process_persona(object_persona, conversation_id, request, handler)

    def _process_persona(
        self,
        object_persona: int | None,
        conversation_id: int | None,
        request: ModelRequest,
        handler: Callable[[ModelRequest], ModelResponse],
    ) -> ModelResponse:
        """处理人格特质的核心逻辑"""
        # 如果 object_persona 为空，随机抽取
        if not object_persona:
            object_persona = random.randint(1, 12)
            logger.info(f"ObjectPersonaMiddleware: 随机分配人格 P{object_persona:02d}")

            # 存入 conversations 表
            if conversation_id:
                try:
                    from agent_system_v2.models import Conversation
                    Conversation.objects.filter(id=conversation_id).update(
                        object_persona=object_persona
                    )
                    logger.info(f"人格 ID {object_persona} 已写入 conversation {conversation_id}")
                except Exception as e:
                    logger.error(f"写入 object_persona 失败: {e}")

        # 读取人格模板文件
        persona_content = self._load_persona_template(object_persona)

        if persona_content:
            # 构建动态 prompt
            dynamic_prompt = f"""
#### 你的人格特质
（以下是你这个角色的性格模板，请在对话中自然体现这些特质）

{persona_content}
"""
            # 注入到 system message
            new_content = list(request.system_message.content_blocks) + [
                {"type": "text", "text": dynamic_prompt}
            ]
            new_system_message = SystemMessage(content=new_content)
            return handler(request.override(system_message=new_system_message))
        else:
            logger.warning(
                f"ObjectPersonaMiddleware: 未找到人格模板 {object_persona}.md，跳过注入"
            )
            return handler(request)

    @staticmethod
    def _load_persona_template(persona_id: int) -> str | None:
        """
        读取人格模板文件

        Args:
            persona_id: 人格 ID（1-12）

        Returns:
            模板内容或 None
        """
        filepath = os.path.join(PERSONAS_DIR, f"{persona_id}.md")
        try:
            if os.path.exists(filepath):
                with open(filepath, "r", encoding="utf-8") as f:
                    content = f.read().strip()
                logger.debug(f"已加载人格模板: {filepath}")
                return content
            else:
                logger.warning(f"人格模板文件不存在: {filepath}")
                return None
        except Exception as e:
            logger.error(f"读取人格模板文件失败: {e}")
            return None
