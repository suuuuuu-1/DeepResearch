import asyncio

from ..agents import ResearchAgent
from ..schemas import ResearchBrief
from ..state import State


def _remap_report(report: dict, source_map: dict[str, str]) -> dict:
    """将专家报告中的本地来源ID重映射为全局ID"""
    remapped = dict(report)
    if "findings" in remapped:
        remapped["findings"] = [
            {
                **finding,
                "source_ids": [
                    source_map.get(source_id, source_id)
                    for source_id in finding.get("source_ids", [])
                ],
            }
            for finding in remapped["findings"]
        ]
    if "selected_source_ids" in remapped:
        remapped["selected_source_ids"] = [
            source_map.get(source_id, source_id)
            for source_id in remapped["selected_source_ids"]
        ]
    return remapped


async def research(state: State) -> dict:
    """研究节点：并行执行多个专家，收集证据并去重来源"""
    briefs = [ResearchBrief.model_validate(item) for item in state.get("research_plan", [])]
    if not briefs:
        return {
            "missing_aspects": ["Supervisor没有生成可执行的专家任务"],
            "is_sufficient": False,
        }
    outputs = await asyncio.gather(
        *(
            ResearchAgent().run(state["user_query"], brief)
            for brief in briefs
        ),
        return_exceptions=True,
    )

    research_sources = [dict(source) for source in state.get("research_sources", [])]
    url_to_id = {source["url"]: source["source_id"] for source in research_sources}
    specialist_reports = list(state.get("specialist_reports", []))
    agent_trace = list(state.get("agent_trace", []))
    executed_queries = []

    for brief, output in zip(briefs, outputs):
        if isinstance(output, Exception):
            agent_trace.append(
                {
                    "agent_name": brief.agent_name,
                    "objective": brief.objective,
                    "error": f"{type(output).__name__}: {output}",
                }
            )
            continue
        source_map = {}
        for source in output.sources:
            url = source["url"]
            global_id = url_to_id.get(url)
            if global_id is None:
                global_id = f"E{len(research_sources) + 1}"
                url_to_id[url] = global_id
                research_sources.append(
                    {
                        **source,
                        "source_id": global_id,
                        "agent_name": output.agent_name,
                    }
                )
            source_map[source["source_id"]] = global_id
        specialist_reports.append(
            {
                "agent_name": output.agent_name,
                "objective": output.objective,
                **_remap_report(output.report.model_dump(), source_map),
            }
        )
        executed_queries.extend(
            {"query": query, "purpose": output.objective}
            for query in output.search_queries
        )
        agent_trace.append(
            {
                "agent_name": output.agent_name,
                "objective": output.objective,
                "required_domains": brief.required_domains,
                "turns": output.turns,
                "tool_calls": output.tool_calls,
                "search_queries": output.search_queries,
                "sources": len(output.sources),
            }
        )

    print(
        f"【专家研究】完成 {len(briefs)} 个任务，"
        f"累计 {len(research_sources)} 个正文来源"
    )
    return {
        "research_sources": research_sources,
        "search_results": research_sources,
        "specialist_reports": specialist_reports,
        "agent_trace": agent_trace,
        "search_queries": executed_queries,
    }
