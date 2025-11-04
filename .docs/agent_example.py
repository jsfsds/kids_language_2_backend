from pydantic import BaseModel, Field
from langchain.agents import create_agent
from langchain.agents.structured_output import ToolStrategy
from langchain.agents.middleware import dynamic_prompt, ModelRequest
from langchain.messages import HumanMessage, AIMessage
from langgraph.checkpoint.postgres import PostgresSaver
from dotenv import load_dotenv
import os
from langchain_openai import ChatOpenAI

load_dotenv()

api_key = os.getenv("SILICONFLOW_API_KEY")
base_url = os.getenv("SILICONFLOW_API_BASE")

# ===== PostgreSQL 数据库连接配置 =====
DB_URI = "postgresql://postgres:jsfsds1127@localhost:5432/postgres?sslmode=disable"

class SentenceExample(BaseModel):
    """使用英语单词造句的结构化输出"""
    sentence: str = Field(description="使用给定单词造的英文句子，必须使用1-2个单词")
    mood: str = Field(description="这句话表达的心情或情感，用中文描述，如：开心、悲伤、兴奋、平静等")
    used_words: list[str] = Field(description="在这句话中使用的单词列表，必须是从给定单词中选择的1-2个")

# ===== 在 agent 外部定义布尔字段，控制句子口吻 =====
# True: 严肃口吻  False: 轻快口吻
is_serious_tone = True  # 可以随时修改这个值来改变口吻

# ===== 使用 dynamic_prompt 装饰器创建动态系统提示词 =====
# 根据官方文档：https://docs.langchain.com/oss/python/langchain/structured-output#tool-calling-strategy
@dynamic_prompt
def tone_adjusting_prompt(request: ModelRequest) -> str:
    """
    根据 is_serious_tone 的值动态调整系统提示词
    request.messages 是 request.state["messages"] 的快捷方式
    """
    base_prompt = "你是一个英语造句助手。请从给定的单词中选择1-2个单词，造一个英文句子。"
    
    if is_serious_tone:
        base_prompt += "\n重要要求：句子的口吻必须严肃、正式、庄重。使用正式的语言风格，避免使用口语化或轻松的表达。"
    else:
        base_prompt += "\n重要要求：句子的口吻必须轻快、活泼、轻松。使用轻松愉快的语言风格，可以使用口语化或俏皮的表达。"
    
    return base_prompt

model = ChatOpenAI(
    model="deepseek-ai/DeepSeek-V3.1-Terminus",
    temperature=0,
    api_key=api_key,
    base_url=base_url
)

# ===== 给定的十个英语单词 =====
words = ["adventure", "beautiful", "challenge", "discover", "excited", 
         "fantastic", "grateful", "happiness", "inspire", "journey"]

# ===== 配置 thread_id（用于区分不同的对话线程） =====
# 同一个 thread_id 下的对话会保持上下文记忆
THREAD_ID = "sentence_generator_session_1"

def run_sentence_generation():
    """运行句子生成任务，展示上下文记忆功能"""
    print("=" * 50)
    print("生成式任务：使用英语单词造句（带上下文记忆）")
    print("=" * 50)
    print(f"当前口吻设置：{'严肃' if is_serious_tone else '轻快'}")
    print(f"给定的单词：{', '.join(words)}")
    print(f"对话线程ID：{THREAD_ID}")
    print("\n" + "=" * 50)
    
    # ✅ 使用 PostgreSQL 作为 checkpointer，保持数据库连接在整个程序生命周期中打开
    with PostgresSaver.from_conn_string(DB_URI) as checkpointer:
        # 自动在 PostgreSQL 中创建表（如果不存在）
        checkpointer.setup()
        
        # ===== 创建 Agent，添加 dynamic_prompt 中间件和 checkpointer =====
        agent = create_agent(
            model=model,
            tools=[],  # 空列表，因为此示例不需要其他工具
            response_format=ToolStrategy(SentenceExample),  # 使用 ToolStrategy 而不是直接传入 SentenceExample
            middleware=[tone_adjusting_prompt],  # 添加动态提示词中间件
            checkpointer=checkpointer  # 添加上下文记忆功能
        )
        
        # ===== 配置对象，指定 thread_id =====
        config = {"configurable": {"thread_id": THREAD_ID}}
        
        # ===== 第一轮对话 =====
        print("\n📝 第一轮：生成第一个句子\n")
        result1 = agent.invoke(
            {
                "messages": [
                    HumanMessage(content=f"请从以下10个英语单词中选择1-2个单词，造一个英文句子，并告诉我这句话表达的心情和使用的单词：\n\n{', '.join(words)}")
                ]
            },
            config
        )
        
        structured_response1 = result1["structured_response"]
        print("=" * 50)
        print("生成的结果：")
        print("=" * 50)
        print(f"句子：{structured_response1.sentence}")
        print(f"心情：{structured_response1.mood}")
        print(f"使用的单词：{', '.join(structured_response1.used_words)}")
        print("=" * 50)
        
        # ===== 第二轮对话（展示上下文记忆） =====
        print("\n📝 第二轮：使用不同的单词，AI 会记住之前的对话\n")
        result2 = agent.invoke(
            {
                "messages": [
                    HumanMessage(content=f"请再用不同的单词造一个句子，使用与上次不同的单词。可用单词：{', '.join(words)}")
                ]
            },
            config
        )
        
        structured_response2 = result2["structured_response"]
        print("=" * 50)
        print("生成的结果：")
        print("=" * 50)
        print(f"句子：{structured_response2.sentence}")
        print(f"心情：{structured_response2.mood}")
        print(f"使用的单词：{', '.join(structured_response2.used_words)}")
        print("=" * 50)
        
        # ===== 第三轮对话（展示可以引用之前的对话） =====
        print("\n📝 第三轮：AI 可以引用之前生成的句子\n")
        result3 = agent.invoke(
            {
                "messages": [
                    HumanMessage(content="请总结一下之前生成的两个句子，并告诉我它们的共同点")
                ]
            },
            config
        )
        
        # 注意：第三轮可能不是结构化输出，因为问题是总结性的
        print("=" * 50)
        print("AI 的回复：")
        print("=" * 50)
        if "structured_response" in result3:
            print(result3["structured_response"])
        else:
            # 如果返回的是普通消息，提取最后一条 AI 消息
            messages = result3.get("messages", [])
            ai_response = None
            for msg in reversed(messages):
                if isinstance(msg, AIMessage) and msg.content:
                    ai_response = msg.content
                    break
            if ai_response:
                print(ai_response)
            else:
                print("（无法提取回复）")
        print("=" * 50)
        
        print("\n✅ 上下文记忆功能演示完成！")
        print(f"💾 对话历史已保存到 PostgreSQL，thread_id: {THREAD_ID}")
        print("💡 下次使用相同的 thread_id 可以继续之前的对话")


if __name__ == "__main__":
    run_sentence_generation()