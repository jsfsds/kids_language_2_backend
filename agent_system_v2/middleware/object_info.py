"""
ObjectInfoMiddleware
动态注入物体信息和章节描述到 system prompt

职责：
1. 从 runtime context 读取 object_identification / conversation_id / chapter_type
2. 如果 object_identification 为空 → 调用命名子 Agent → 写入 conversations 表 → 更新 context
3. 拼接物体信息 + 章节信息为 dynamic system prompt

Hook: wrap_model_call（用于修改 system_message）
"""
import logging
from typing import Callable

from langchain.agents.middleware import AgentMiddleware, ModelRequest, ModelResponse
from langchain.messages import SystemMessage

logger = logging.getLogger(__name__)


class ObjectInfoMiddleware(AgentMiddleware):
    """
    物体信息动态注入 Middleware

    从 runtime context 获取物体信息，如果缺失则调用命名子 Agent 生成。
    最终将物体身份、描述、章节信息拼接到 system message。
    """

    def wrap_model_call(
        self,
        request: ModelRequest,
        handler: Callable[[ModelRequest], ModelResponse],
    ) -> ModelResponse:
        """在模型调用前注入物体信息"""
        context = request.runtime.context

        object_name = context.get("object_name", "")
        object_identification = context.get("object_identification")
        object_identification_english = context.get("object_identification_english")
        description_english = context.get("description_english")
        chapter_type = context.get("chapter_type", "")
        conversation_id = context.get("conversation_id")

        # 如果 object_identification 为空，调用命名子 Agent
        if not object_identification:
            try:
                from agent_system_v2.agents.naming_agent import invoke_naming_agent
                from agent_system_v2.models import Conversation

                naming_result = invoke_naming_agent(chapter_type, object_name)

                # 更新 conversations 表
                if conversation_id:
                    Conversation.objects.filter(id=conversation_id).update(
                        object_identification=naming_result.object_identification,
                        object_description=naming_result.description,
                        object_identification_english=naming_result.object_identification_english,
                        description_english=naming_result.description_english,
                    )
                    logger.info(f"命名结果已写入 conversation {conversation_id}")

                # 使用命名结果
                object_identification = naming_result.object_identification
                object_identification_english = naming_result.object_identification_english
                description_english = naming_result.description_english

                logger.info(
                    f"ObjectInfoMiddleware: 命名完成 - "
                    f"{object_identification_english} ({object_identification})"
                )

            except Exception as e:
                logger.error(f"ObjectInfoMiddleware: 命名子Agent调用失败: {e}", exc_info=True)
                # 使用 fallback
                object_identification = object_name
                object_identification_english = object_name
                description_english = f"A friendly {object_name} from Thingdom."

        # 查询章节描述信息
        chapter_name = self._get_chapter_name(chapter_type)
        chapter_description = self._get_chapter_description(chapter_type)

        # 构建动态 system prompt 片段
        dynamic_prompt = self._build_prompt(
            object_name=object_name,
            object_identification=object_identification,
            object_identification_english=object_identification_english,
            description_english=description_english,
            chapter_name=chapter_name,
            chapter_type=chapter_type,
            chapter_description=chapter_description,
        )

        # 注入到 system message
        new_content = list(request.system_message.content_blocks) + [
            {"type": "text", "text": dynamic_prompt}
        ]
        new_system_message = SystemMessage(content=new_content)

        return handler(request.override(system_message=new_system_message))

    @staticmethod
    def _get_chapter_name(chapter_type: str) -> str:
        """获取章节中文名"""
        chapter_name_map = {
            "fruit": "果灵平原",
            "animal": "兽灵森林",
            "food": "味匠山崖",
            "travel": "旅路海洋",
            "school": "学宫天空",
        }
        return chapter_name_map.get(chapter_type, chapter_type)

    @staticmethod
    def _get_chapter_description(chapter_type: str) -> str:
        """从 agent_system_prompt 表查询章节描述"""
        try:
            from agent_system_v2.models import AgentSystemPrompt
            prompt_record = AgentSystemPrompt.objects.filter(
                chapter_name=chapter_type
            ).first()
            if prompt_record and prompt_record.system_prompt_1:
                return prompt_record.system_prompt_1
        except Exception as e:
            logger.error(f"查询章节描述失败: {e}")

        # Fallback 章节描述
        fallback_map = {
            "fruit": "果灵平原（Fruit Plains）是一片宁静的果园平原，孩子在这里认识自然、颜色与形状。",
            "animal": "兽灵森林（Beast Forest）是神秘的部落社会，孩子学习尊重差异与合作。",
            "food": "味匠山崖（Food Cliffs）是繁忙的工坊城镇，孩子锻炼动手能力与表达。",
            "travel": "旅路海洋（Travel Seas）是有序的文明城邦，孩子理解规则与互助。",
            "school": "学宫天空（School Skies）是未来世界学院，孩子整合知识并表达自我。",
        }
        return fallback_map.get(chapter_type, "物国的一个神秘角落。")

    @staticmethod
    def _build_prompt(
        object_name: str,
        object_identification: str,
        object_identification_english: str,
        description_english: str,
        chapter_name: str,
        chapter_type: str,
        chapter_description: str,
    ) -> str:
        """构建物体信息动态 prompt"""
        return f"""
#### 当前章节
你位于：{chapter_name}
{chapter_description}

#### 当前交互物体信息
你现在扮演的是：{object_identification_english}（{object_identification}）
角色简介：{description_english}
儿童接触到的实际物体是：{object_name}
"""
