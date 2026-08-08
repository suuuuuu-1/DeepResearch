from langchain_anthropic import ChatAnthropic
from ..state import State
from ..config import Config
import json
import re

from ..prompts import AGENTIC_WRITER_PROMPT, REPORT_VERIFIER_PROMPT, WRITER_PROMPT
from ..time_context import current_date_iso


_CITATION_PATTERN = re.compile(r"\[(S\d+)\]")


def _guard_source_attribution(report: str, sources: list[dict]) -> str:
    """“官方”属于可机械核验的来源属性，不允许由主笔自由推断。"""
    official_ids = {
        source["source_id"]
        for source in sources
        if source.get("is_official")
    }
    replacements = (
        ("官方文档", "所引资料"),
        ("官方明确", "所引资料指出"),
        ("官方推荐", "所引资料建议"),
        ("官方表述", "所引资料表述"),
        ("官方示例", "外部资料示例"),
        ("官方支持", "来源支持"),
        ("官方", "外部资料"),
    )
    guarded_lines = []
    for line in report.splitlines():
        citation_ids = set(_CITATION_PATTERN.findall(line))
        if "官方" in line and citation_ids and not citation_ids <= official_ids:
            for old, new in replacements:
                line = line.replace(old, new)
        guarded_lines.append(line)
    return "\n".join(guarded_lines)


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


async def verify_report(state: State) -> dict:
    """基于最终正文证据复核主笔草稿，阻断无证据主张进入最终报告。"""
    formatted_results = ""
    for result in state["search_results"]:
        source_kind = "一手优先域名候选" if result.get("is_official") else "其他来源"
        formatted_results += f"""
[{result['source_id']}] {result['title']}
URL: {result['url']}
来源属性: {source_kind}
内容: {result['content']}

"""
    prompt = REPORT_VERIFIER_PROMPT.format(
        user_query=state["user_query"],
        current_date=current_date_iso(),
        synthesis_requirements=json.dumps(
            state.get("synthesis_requirements", []),
            ensure_ascii=False,
        ),
        draft_report=state.get("draft_report", ""),
        search_results=formatted_results,
    )
    response = await ChatAnthropic(model=Config.MODEL_NAME).ainvoke(prompt)
    print("Report Verifier校验完成")
    return {
        "final_report": _guard_source_attribution(
            response.content,
            state["search_results"],
        )
    }
