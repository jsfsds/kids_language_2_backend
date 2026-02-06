import os
import sys
import argparse
from dotenv import load_dotenv
from langchain_community.utilities import SQLDatabase
from langchain_community.agent_toolkits import SQLDatabaseToolkit
from deepagents import create_deep_agent
from deepagents.backends import FilesystemBackend
from langchain_openai import ChatOpenAI
from rich.console import Console
from rich.panel import Panel

# 加载环境变量
load_dotenv()

console = Console()


def create_sql_deep_agent():
    """创建并返回一个文本转 SQL 的 Deep Agent"""

    # 获取当前脚本所在目录
    base_dir = os.path.dirname(os.path.abspath(__file__))

    # 连接 Chinook 示例数据库
    db_path = os.path.join(base_dir, "chinook.db")
    db = SQLDatabase.from_uri(
        f"sqlite:///{db_path}",
        sample_rows_in_table_info=3
    )

    # 初始化 GLM-4.7（用于工具包与 SQL 相关调用）
    model = ChatOpenAI(
        # 智谱 API 配置
        base_url="https://open.bigmodel.cn/api/paas/v4",  # 智谱 API 端点
        api_key=os.getenv("ZHIPU_API_KEY", ""),  # 从环境变量读取
        model="glm-4.7",  # 或 "glm-4-plus", "glm-4-flash" 等
        temperature=0
    )

    # 创建 SQL 工具包并获取可用工具
    toolkit = SQLDatabaseToolkit(db=db, llm=model)
    sql_tools = toolkit.get_tools()

    # 创建 Deep Agent 并注入所有参数
    agent = create_deep_agent(
        model=model,                                  # GLM-4.7（temperature=0）
        memory=["/AGENTS.md"],                        # 代理身份与通用指令（AGENTS.md 记忆）
        skills=["/skills/"],                          # 专项技能（写查询、探索 schema）
        tools=sql_tools,                              # SQL 数据库工具
        subagents=[],                                 # 本示例无需子代理
        backend=FilesystemBackend(root_dir=base_dir, virtual_mode=True)  # 持久化文件存储（虚拟路径模式）
    )

    return agent


def main():
    """SQL Deep Agent CLI 的主入口"""
    parser = argparse.ArgumentParser(
        description="Text-to-SQL Deep Agent powered by LangChain DeepAgents and Claude Sonnet 4.5",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  python agent.py "What are the top 5 best-selling artists?"
  python agent.py "Which employee generated the most revenue by country?"
  python agent.py "How many customers are from Canada?"
        """
    )
    parser.add_argument(
        "question",
        type=str,
        help="Natural language question to answer using the Chinook database"
    )

    args = parser.parse_args()

    # 展示用户问题
    console.print(Panel(
        f"[bold cyan]Question:[/bold cyan] {args.question}",
        border_style="cyan"
    ))
    console.print()

    # 创建代理
    console.print("[dim]Creating SQL Deep Agent...[/dim]")
    agent = create_sql_deep_agent()

    # 调用代理
    console.print("[dim]Processing query...[/dim]\n")

    try:
        result = agent.invoke({
            "messages": [{"role": "user", "content": args.question}]
        })

        # 提取并展示最终答案
        final_message = result["messages"][-1]
        answer = final_message.content if hasattr(final_message, 'content') else str(final_message)

        console.print(Panel(
            f"[bold green]Answer:[/bold green]\n\n{answer}",
            border_style="green"
        ))

    except Exception as e:
        console.print(Panel(
            f"[bold red]Error:[/bold red]\n\n{str(e)}",
            border_style="red"
        ))
        sys.exit(1)


if __name__ == "__main__":
    main()
