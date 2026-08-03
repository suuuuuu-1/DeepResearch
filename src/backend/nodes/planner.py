import json
from langchain_anthropic import ChatAnthropic
from ..state import State
from ..config import Config
from ..prompts import PLANNER_PROMPT


def plan_queries(state: State) -> dict:
    """
    生成多条搜索查询

    Args:
        state: 当前状态，包含 user_query 和可能的 missing_aspects

    Returns:
        更新后的状态，包含 search_queries
    """
    llm = ChatAnthropic(model=Config.MODEL_NAME)

    # 检查是否是补充查询（Reflection 后）
    missing_aspects = state.get('missing_aspects', [])

    if missing_aspects:
        # 针对缺失角度生成补充查询
        prompt = f"""
你是一个研究规划专家。当前研究缺少以下角度：
{', '.join(missing_aspects)}

原始问题：{state['user_query']}

请针对这些缺失角度，生成 2-3 条补充搜索查询（英文）。

返回 JSON 格式：
[
  {{"query": "查询内容", "purpose": "查询目的"}}
]
"""
        print(f"\n【生成补充查询】针对缺失角度: {', '.join(missing_aspects)}")
    else:
        # 初始查询
        prompt = PLANNER_PROMPT.format(user_query=state['user_query'])
        print(f"\n【生成初始查询】")

    response = llm.invoke(prompt)

    try:
        # 解析 JSON 响应
        content = response.content.strip()
        # 去掉 markdown 代码块
        if content.startswith("```"):
            content = content.split("```")[1]
            if content.startswith("json"):
                content = content[4:]
        content = content.strip()
        queries = json.loads(content)


        # 限制查询数量
        queries = queries[:Config.MAX_QUERIES]

        print(f"生成了 {len(queries)} 条搜索查询：")
        for q in queries:
            print(f"  - {q['query']} ({q['purpose']})")

        return {"search_queries": queries}

    except json.JSONDecodeError:
        print("解析查询失败，使用原始问题作为查询")
        # 兜底：如果解析失败，用原始问题
        return {
            "search_queries": [
                {"query": state['user_query'], "purpose": "原始查询"}
            ]
        }
