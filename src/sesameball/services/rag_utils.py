import os
from langchain_openai import OpenAIEmbeddings
from langchain_core.vectorstores import InMemoryVectorStore
from dotenv import load_dotenv

load_dotenv(override=True)

# 智谱的 Embedding 模型，完全兼容 OpenAI 接口规范
# 这里我们使用最新的 embedding-3 模型（2048维）
embeddings_model = OpenAIEmbeddings(
    model="embedding-3",
    api_key=os.getenv("ZHIPU_API_KEY"),
    base_url="https://open.bigmodel.cn/api/paas/v4/",
    check_embedding_ctx_length=False  # 避免第三方兼容接口的长度校验报错
)