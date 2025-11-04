"""
LangChain Agent 服务层 (AgentService)

集成：
1. Deepseek LLM (via SiliconFlow)
2. RAG 检索 (Chroma 向量库)
3. 上下文管理 (PostgreSQL 持久化)
4. 流式输出 (SSE)
5. 中间件 (消息总结)
"""
import os
import logging
from typing import Generator, Any, Dict
from dotenv import load_dotenv

from langchain_openai import ChatOpenAI
from langchain.agents import create_agent
from langchain.tools import tool, ToolRuntime
from langchain.messages import SystemMessage, HumanMessage, AIMessage
from langchain_core.runnables import RunnableConfig
from langchain.agents.middleware import SummarizationMiddleware
from langgraph.checkpoint.postgres import PostgresSaver
from langgraph.config import get_stream_writer
from langchain_chroma import Chroma
from langchain_core.embeddings import Embeddings
from langsmith import traceable, Client
from langsmith.run_helpers import trace, get_current_run_tree
import requests
import time

load_dotenv()
logger = logging.getLogger(__name__)

# ============ 配置项 ============
SILICONFLOW_API_KEY = os.getenv("SILICONFLOW_API_KEY", "")
SILICONFLOW_API_BASE = os.getenv("SILICONFLOW_API_BASE", "")
DB_URI = os.getenv("DATABASE_URL", "postgresql://postgres:jsfsds1127@localhost:5432/tryagent?sslmode=disable")
CHROMA_PATH = os.getenv("CHROMA_PATH", "./chroma_db")

# LangSmith
LANGCHAIN_TRACING = os.getenv("LANGCHAIN_TRACING", "false").lower() == "true"
LANGCHAIN_API_KEY = os.getenv("LANGCHAIN_API_KEY", "")
LANGCHAIN_PROJECT = os.getenv("LANGCHAIN_PROJECT", "fruitopia-agent")

# 游戏背景提示词
FRUITOPIA_SYSTEM_PROMPT = """你是水果国（Fruitopia）的官方知识助手。

## 职责
1. 回答关于水果国的所有问题（居民、地点、货币、技能等）
2. 当用户询问水果国相关信息时，使用 search_fruitopia_knowledge 工具进行检索
3. 基于检索结果，用友好、生动的语言回答
4. 如果无关问题，礼貌地说"抱歉，我只是游戏的助手，不太清楚关于xxx的事情"

## 水果国背景
- 首都：果核城 (Seed City)
- 政体：君主立宪制，由草莓王室统治
- 货币：果币 (Fruit Coin)
- 位置：大陆东方的肥沃谷地
- 特色：水果魔法、友善的居民

## 交互指南
- 保持热情和沉浸式体验
- 如果用户问的问题与游戏无关，不要硬编码拒答，而是自然地说明你的限制
- 当需要更多信息时，主动使用RAG工具检索
"""


class SiliconFlowEmbeddings(Embeddings):
    """SiliconFlow Embedding 模型封装"""

    def __init__(
        self,
        api_key: str,
        model: str = "Qwen/Qwen3-Embedding-0.6B",
        base_url: str = "https://api.siliconflow.cn/v1/embeddings",
    ):
        self.api_key = api_key
        self.model = model
        self.base_url = base_url

    @traceable(name="siliconflow_embedding")  # 追踪 embedding 调用
    def _get_embedding(self, text: str) -> list:
        """调用 API 获取 embedding"""
        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
        }
        payload = {
            "model": self.model,
            "input": text,
            "encoding_format": "float",
        }

        try:
            response = requests.post(self.base_url, json=payload, headers=headers, timeout=30)
            response.raise_for_status()
            result = response.json()
            return result["data"][0]["embedding"]
        except Exception as e:
            logger.error(f"Embedding API 调用失败: {str(e)}")
            raise

    @traceable(name="embed_documents_batch")        
    def embed_documents(self, texts: list) -> list:
        """批量嵌入文档"""
        embeddings = []
        for text in texts:
            embeddings.append(self._get_embedding(text))
            time.sleep(0.2)  # 避免请求过快
        return embeddings

    @traceable(name="embed_query")
    def embed_query(self, text: str) -> list:
        """嵌入查询文本"""
        return self._get_embedding(text)


class AgentService:
    """LangChain Agent 服务类"""

    def __init__(self):
        """初始化Agent服务"""
        # 初始化 LLM
        self.llm = ChatOpenAI(
            model="Pro/deepseek-ai/DeepSeek-V3.2-Exp",
            temperature=0.7,
            api_key=SILICONFLOW_API_KEY,
            base_url=SILICONFLOW_API_BASE,
        )

        # 初始化 Embedding 模型
        self.embeddings = SiliconFlowEmbeddings(api_key=SILICONFLOW_API_KEY)

        # 初始化向量库
        self.vector_store = Chroma(
            persist_directory=CHROMA_PATH,
            embedding_function=self.embeddings,
            collection_name="langchain",
        )

        # PostgreSQL 检查点（用于上下文持久化）
        # 注意：使用 __enter__ 来正确初始化上下文管理器
        self.checkpointer_cm = PostgresSaver.from_conn_string(DB_URI)
        self.checkpointer = self.checkpointer_cm.__enter__()
        self.checkpointer.setup()

        # Agent 和中间件在 create_agent 时初始化
        self.agent = None

    def _setup_agent(self):
        """创建和配置 Agent（延迟初始化）"""
        if self.agent is None:
            @tool("search_fruitopia_knowledge", description="搜索水果国（Fruitopia）的知识库，包括居民信息、地点、货币、技能等。")
            def search_fruitopia_knowledge(query: str, runtime: ToolRuntime) -> str:
                """
                从水果国知识库中检索相关信息
                
                Args:
                    query: 用户的问题或查询关键词
                    runtime: 工具运行时环境
                
                Returns:
                    检索到的相关知识
                """
                writer = runtime.stream_writer
                
                # 工具开始
                writer({"type": "tool_start", "tool": "search_fruitopia_knowledge", "query": query})
                
                try:
                    # 加载向量数据库
                    writer({"type": "tool_step", "tool": "search_fruitopia_knowledge", "message": "正在加载知识库..."})
                    
                    # 创建检索器（返回最相关的3个文档块）
                    retriever = self.vector_store.as_retriever(search_kwargs={"k": 3})
                    
                    # 执行检索
                    writer({"type": "tool_step", "tool": "search_fruitopia_knowledge", "message": f"正在检索：{query}"})
                    docs = retriever.invoke(query)
                    
                    if not docs:
                        result = "抱歉，没有找到相关信息。"
                    else:
                        # 合并检索结果
                        result = "\n\n---\n\n".join([
                            f"📄 相关信息 {i+1}:\n{doc.page_content}" 
                            for i, doc in enumerate(docs)
                        ])
                        writer({"type": "tool_step", "tool": "search_fruitopia_knowledge", "message": f"成功检索到 {len(docs)} 条相关信息"})
                    
                    # 工具完成
                    writer({"type": "tool_end", "tool": "search_fruitopia_knowledge", "result": f"检索完成，返回 {len(docs) if docs else 0} 条结果"})
                    
                    return result
                
                except Exception as e:
                    error_msg = f"检索失败: {str(e)}"
                    logger.error(f"RAG 检索失败: {error_msg}")
                    writer({"type": "tool_error", "tool": "search_fruitopia_knowledge", "error": error_msg})
                    return error_msg

            # 创建 Agent
            self.agent = create_agent(
                self.llm,
                tools=[search_fruitopia_knowledge],
                middleware=[
                    # SummarizationMiddleware(
                    #     model=self.llm,
                    #     max_tokens_before_summary=2000,
                    #     messages_to_keep=3,
                    #     summary_prompt="总结上下文，提炼ai和用户的对话内容", 
                    # )
                ],
                checkpointer=self.checkpointer,
            )

    def stream_agent_response(
        self, conversation_id: str, user_message: str
    ) -> Generator[Dict[str, Any], None, None]:
        """
        流式调用 Agent 并返回响应

        Args:
            conversation_id: 会话ID（用作 thread_id）
            user_message: 用户消息

        Yields:
            包含流式事件的字典
        """
        self._setup_agent()

        config: RunnableConfig = {
            "configurable": {"thread_id": str(conversation_id)}
        }

        try:
            # 发送"正在思考"状态
            yield {"type": "status", "message": "正在思考..."}

            # 注释掉 stream()，只保留 invoke() 避免重复执行
            # for chunk in self.agent.stream(
            #     {"messages": [SystemMessage(FRUITOPIA_SYSTEM_PROMPT), HumanMessage(user_message)]},
            #     config,
            #     stream_mode="custom",
            # ):
            #     # 处理流事件
            #     if isinstance(chunk, dict):
            #         yield chunk
            #     elif isinstance(chunk, list):
            #         for item in chunk:
            #             if isinstance(item, dict):
            #                 yield item

            # 获取最终结果
            result = self.agent.invoke(
                {"messages": [SystemMessage(FRUITOPIA_SYSTEM_PROMPT), HumanMessage(user_message)]},
                config,
            )

            # 提取 AI 回复
            ai_message = None
            if "messages" in result:
                for msg in reversed(result["messages"]):
                    if isinstance(msg, AIMessage) and msg.content:
                        ai_message = msg.content
                        break

            if ai_message:
                yield {
                    "type": "message_complete",
                    "content": ai_message,
                }
            else:
                yield {
                    "type": "error",
                    "message": "无法生成回复",
                }

        except Exception as e:
            logger.error(f"❌ Agent 执行失败: {str(e)}")
            yield {
                "type": "error",
                "message": f"处理失败: {str(e)}",
            }

    def get_conversation_history(self, conversation_id: str) -> Dict[str, Any]:
        """
        获取会话历史

        Args:
            conversation_id: 会话ID

        Returns:
            包含消息历史的字典
        """
        self._setup_agent()

        try:
            config: RunnableConfig = {
                "configurable": {"thread_id": str(conversation_id)}
            }

            # 从检查点获取状态
            state = self.checkpointer.get(config)

            if state and "values" in state:
                return {
                    "status": "success",
                    "messages": state["values"].get("messages", []),
                }
            else:
                return {
                    "status": "success",
                    "messages": [],
                }

        except Exception as e:
            logger.error(f"获取会话历史失败: {str(e)}")
            return {
                "status": "error",
                "message": str(e),
            }

    def close(self):
        """关闭服务，清理资源"""
        try:
            if hasattr(self, 'checkpointer_cm'):
                self.checkpointer_cm.__exit__(None, None, None)
                logger.info("AgentService 资源已清理")
        except Exception as e:
            logger.error(f"清理 AgentService 资源失败: {str(e)}")
