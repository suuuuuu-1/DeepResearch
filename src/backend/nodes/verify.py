import json
import re

from langchain_anthropic import ChatAnthropic

from ..config import Config
from ..prompts import REPORT_VERIFIER_PROMPT
from ..state import State
from ..time_context import current_date_iso


_CITATION_PATTERN = re.compile(r"\[(S\d+)\]")


def _guard_source_attribution(report: str, sources: list[dict]) -> str:
    """"官方"属于可机械核验的来源属性，不允许由主笔自由推断。"""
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


async def verify(state: State) -> dict:
    """验证节点：基于最终正文证据复核主笔草稿，阻断无证据主张进入最终报告"""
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
