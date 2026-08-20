import json

from langchain_anthropic import ChatAnthropic

from ..config import Config
from ..prompts import AGENTIC_WRITER_PROMPT, WRITER_PROMPT
from ..state import State
from ..time_context import current_date_iso


async def write(state: State) -> dict:
    """写作节点：基于搜索结果生成研究报告草稿"""
    llm = ChatAnthropic(model=Config.MODEL_NAME)

    # 格式化搜索结果
    formatted_results = ""
    for result in state['search_results']:
        evidence_id = result.get("evidence_id")
        evidence_mapping = f"（内部证据编号：{evidence_id}）" if evidence_id else ""
        source_kind = "一手优先域名候选" if result.get("is_official") else "其他来源"
        formatted_results += f"""
[{result['source_id']}] {result['title']}{evidence_mapping}
URL: {result['url']}
来源属性: {source_kind}
内容: {result['content']}

"""

    specialist_reports = state.get("specialist_reports", [])
    if specialist_reports:
        research_coverage = [
            {
                "agent_name": report.get("agent_name", ""),
                "objective": report.get("objective", ""),
                "gaps": report.get("gaps", []),
            }
            for report in specialist_reports
        ]
        prompt = AGENTIC_WRITER_PROMPT.format(
            user_query=state['user_query'],
            search_results=formatted_results,
            current_date=current_date_iso(),
            synthesis_requirements=json.dumps(
                state.get("synthesis_requirements", []),
                ensure_ascii=False,
            ),
            missing_aspects=json.dumps(
                state.get("missing_aspects", []),
                ensure_ascii=False,
            ),
            research_coverage=json.dumps(
                research_coverage,
                ensure_ascii=False,
            ),
        )
    else:
        prompt = WRITER_PROMPT.format(
            user_query=state['user_query'],
            search_results=formatted_results,
            current_date=current_date_iso(),
        )

    response = await llm.ainvoke(prompt)
    draft_report = response.content

    print("研究报告草稿生成完成")

    return {"draft_report": draft_report}
