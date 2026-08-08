import os
from dotenv import load_dotenv

load_dotenv()

class Config:
    ANTHROPIC_API_KEY = os.getenv("ANTHROPIC_API_KEY")
    ANTHROPIC_BASE_URL = os.getenv("ANTHROPIC_BASE_URL")
    TAVILY_API_KEY = os.getenv("TAVILY_API_KEY")
    # 模型配置
    MODEL_NAME = "claude-opus-4-8"
    
    # 搜索配置
    MAX_SEARCH_RESULTS = 3
    SEARCH_PROVIDER = "tavily"  # 将来可以换成 serper, exa
    
    # 查询配置
    MIN_QUERIES = 3
    MAX_QUERIES = 5

    # Agent研究预算
    MAX_SPECIALISTS = 3
    MAX_AGENT_TURNS = 6
    MAX_AGENT_SEARCH_CALLS = 3
    MAX_AGENT_EXTRACT_CALLS = 2
    MAX_AGENT_SOURCES = 6
    
    # 超时配置
    SEARCH_TIMEOUT = 30
    LLM_TIMEOUT = 60
