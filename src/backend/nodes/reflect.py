from langchain_anthropic import ChatAnthropic
from ..state import State
from ..config import Config
from ..prompts import REFLECT_PROMPT
from ..schemas import ReflectionResult
from ..structured_output import invoke_structured


async def reflect(state: State) -> dict:
    """
    反思节点：评估搜索结果是否充足

    Args:
        state: 当前状态，包含 search_results 和 user_query

    Returns:
        更新后的状态，包含 is_sufficient 和 missing_aspects
    """
    llm = ChatAnthropic(model=Config.MODEL_NAME)

    # 格式化搜索结果摘要（包含内容摘要）
    results_summary = ""
    for result in state['search_results']:
        results_summary += f"[{result['source_id']}] {result['title']}\n"
        results_summary += f"内容: {result['content'][:400]}\n\n"

    # 格式化已执行的搜索目的
    queries_summary = ""
    for q in state.get('search_queries', []):
        queries_summary += f"- {q['query']} （目的：{q['purpose']}）\n"

    prompt = REFLECT_PROMPT.format(
        user_query=state['user_query'],
        num_results=len(state['search_results']),
        results_summary=results_summary,
        queries_summary=queries_summary
    )

    reflection = await invoke_structured(llm, prompt, ReflectionResult)

    print(f"\n【反思评估】")
    print(f"信息是否充足: {'是' if reflection.is_sufficient else '否'}")
    if not reflection.is_sufficient:
        print(f"缺失角度: {', '.join(reflection.missing_aspects)}")
    print(f"理由: {reflection.reason}")

    return {
        "is_sufficient": reflection.is_sufficient,
        "missing_aspects": reflection.missing_aspects,
        "iteration": state.get('iteration', 0) + 1
    }
