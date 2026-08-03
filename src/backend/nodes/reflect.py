import json
from langchain_anthropic import ChatAnthropic
from ..state import State
from ..config import Config
from ..prompts import REFLECT_PROMPT


def reflect(state: State) -> dict:
    """
    反思节点：评估搜索结果是否充足

    Args:
        state: 当前状态，包含 search_results 和 user_query

    Returns:
        更新后的状态，包含 is_sufficient 和 missing_aspects
    """
    llm = ChatAnthropic(model=Config.MODEL_NAME)

    # 格式化搜索结果摘要
    results_summary = ""
    for result in state['search_results']:
        results_summary += f"[{result['source_id']}] {result['title']}\n"

    prompt = REFLECT_PROMPT.format(
        user_query=state['user_query'],
        num_results=len(state['search_results']),
        results_summary=results_summary
    )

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
        reflection = json.loads(content)


        is_sufficient = reflection.get('is_sufficient', False)
        missing_aspects = reflection.get('missing_aspects', [])
        reason = reflection.get('reason', '')

        print(f"\n【反思评估】")
        print(f"信息是否充足: {'是' if is_sufficient else '否'}")
        if not is_sufficient:
            print(f"缺失角度: {', '.join(missing_aspects)}")
        print(f"理由: {reason}")

        return {
            "is_sufficient": is_sufficient,
            "missing_aspects": missing_aspects,
            "iteration": state.get('iteration', 0) + 1
        }

    except json.JSONDecodeError:
        print("反思解析失败，默认认为信息充足")
        # 兜底：解析失败就认为充足，避免死循环
        return {
            "is_sufficient": True,
            "missing_aspects": [],
            "iteration": state.get('iteration', 0) + 1
        }
