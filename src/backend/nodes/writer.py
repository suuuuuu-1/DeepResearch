from langchain_anthropic import ChatAnthropic
from ..state import State
from ..config import Config
from ..prompts import WRITER_PROMPT
from ..time_context import current_date_iso


async def write_report(state: State) -> dict:
    """
    基于搜索结果生成研究报告

    Args:
        state: 当前状态，包含 user_query 和 search_results

    Returns:
        更新后的状态，包含 final_report
    """
    llm = ChatAnthropic(model=Config.MODEL_NAME)

    # 格式化搜索结果
    formatted_results = ""
    for result in state['search_results']:
        formatted_results += f"""
[{result['source_id']}] {result['title']}
URL: {result['url']}
内容: {result['content']}

"""

    prompt = WRITER_PROMPT.format(
        user_query=state['user_query'],
        search_results=formatted_results,
        current_date=current_date_iso(),
    )

    response = await llm.ainvoke(prompt)
    final_report = response.content

    print("研究报告生成完成")

    return {"final_report": final_report}
