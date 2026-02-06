"""
模型工厂
封装智谱（Zhipu）和 Minimax 的 ChatOpenAI 初始化
"""
import os
import logging
from langchain_openai import ChatOpenAI
from dotenv import load_dotenv

load_dotenv()

logger = logging.getLogger(__name__)


def get_zhipu_model(
    model_name: str = "glm-4.7",
    temperature: float = 0.7,
    streaming: bool = False,
    **kwargs,
) -> ChatOpenAI:
    """
    获取智谱 ChatOpenAI 模型实例

    可用模型：glm-4.7 / glm-4.7-flash / glm-4-flash
    """
    return ChatOpenAI(
        base_url=os.getenv("ZHIPU_BASE_URL", "https://open.bigmodel.cn/api/paas/v4"),
        api_key=os.getenv("ZHIPU_API_KEY", ""),
        model=model_name,
        temperature=temperature,
        streaming=streaming,
        **kwargs,
    )


def get_minimax_model(
    model_name: str = "Minimax-M2.1",
    temperature: float = 0.7,
    streaming: bool = True,
    **kwargs,
) -> ChatOpenAI:
    """
    获取 Minimax ChatOpenAI 模型实例

    可用模型：Minimax-M2.1
    """
    return ChatOpenAI(
        base_url=os.getenv("MINIMAX_BASE_URL", ""),
        api_key=os.getenv("MINIMAX_API_KEY", ""),
        model=model_name,
        temperature=temperature,
        streaming=streaming,
        **kwargs,
    )
