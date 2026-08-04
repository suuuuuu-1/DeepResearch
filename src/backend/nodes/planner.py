from langchain_anthropic import ChatAnthropic
from ..state import State
from ..config import Config
from ..prompts import PLANNER_PROMPT
from ..schemas import SearchQueryList
from ..structured_output import invoke_structured
from ..time_context import current_date_iso


async def plan_queries(state: State) -> dict:
    """
    生成多条搜索查询

    Args:
        state: 当前状态，包含 user_query 和可能的 missing_aspects

    Returns:
        更新后的状态，包含 search_queries
    """
    llm = ChatAnthropic(model=Config.MODEL_NAME)
    current_date = current_date_iso()
    current_year = current_date[:4]

    # 检查是否是补充查询（Reflection 后）
    missing_aspects = state.get('missing_aspects', [])

    if missing_aspects:
        # 针对缺失角度生成补充查询
        prompt = f"""
你是一个研究规划专家。当前研究缺少以下角度：
{', '.join(missing_aspects)}

原始问题：{state['user_query']}
当前日期：{current_date}

请针对这些缺失角度，生成 2-3 条补充搜索查询（英文）。
涉及“当前、最新、现状、进展”时，查询必须以 {current_year} 年为时间基准，不能沿用旧年份。
优先寻找官方资料、原始论文或权威机构的一手信息，不要只搜索新闻汇总和个人观点。

返回 JSON 格式：
{{
  "queries": [
    {{"query": "查询内容", "purpose": "查询目的"}}
  ]
}}
"""
        print(f"\n【生成补充查询】针对缺失角度: {', '.join(missing_aspects)}")
    else:
        # 初始查询
        prompt = PLANNER_PROMPT.format(
            user_query=state['user_query'],
            current_date=current_date,
            current_year=current_year,
        )
        print(f"\n【生成初始查询】")

    result = await invoke_structured(llm, prompt, SearchQueryList)
    queries = [{"query": q.query, "purpose": q.purpose} for q in result.queries]

    # 限制查询数量
    queries = queries[:Config.MAX_QUERIES]

    print(f"生成了 {len(queries)} 条搜索查询：")
    for q in queries:
        print(f"  - {q['query']} ({q['purpose']})")

    return {"search_queries": queries}
