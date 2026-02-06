构造model请使用ChatOpenAI：https://reference.langchain.com/python/integrations/langchain_openai/ChatOpenAI/ 
如果使用质谱API，参考：
    return ChatOpenAI(
        base_url="https://open.bigmodel.cn/api/paas/v4", （我在.env中定义好了ZHIPU_BASE_URL了）
        api_key=os.getenv("ZHIPU_API_KEY", ""),          （我在.env中定义好了ZHIPU_API_KEY了）
        model="glm-4.7", 
        temperature=temperature,
        streaming=streaming
    )

如果使用MINIMAX API，我也定义好MINIMAX_BASE_URL和MINIMAX_API_KEY了

质谱模型可以用：glm-4.7 / glm-4.7-flash / glm-4-flash
MINIMAX模型可以用：Minimax-M2.1