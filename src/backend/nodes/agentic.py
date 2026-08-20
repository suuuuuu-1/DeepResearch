import asyncio
import json
from urllib.parse import urlparse

from langchain_anthropic import ChatAnthropic

from ..agents import ResearchAgent
from ..config import Config
from ..schemas import ResearchBrief, ResearchPlan, SynthesisAudit
from ..state import State
from ..structured_output import invoke_structured
from ..time_context import current_date_iso


# ============================================================
# Public Node Functions (exported and used in graph.py)
# ============================================================

async def plan(state: State) -> dict:
    """规划节点：将用户问题拆分为多个专家任务"""
    prompt = f"""
你是DeepResearch Supervisor。请把用户问题拆成恰好2个相互补充、可以隔离并行执行的研究专家任务。

用户问题：{state['user_query']}
当前日期：{current_date_iso()}

要求：
1. 专家之间减少重复，合起来必须覆盖用户问题的所有核心部分
2. 第一个专家负责问题主线、官方/一手来源和时间事实；第二个专家负责补充角度、取舍、冲突、限制或反例
3. 比较类问题安排一致维度和数字条件检查；政策类问题安排官方原文与实施时间检查
4. 只有第一个专家填写required_domains，最多2个，按"政府/监管/标准机构 > 官方技术文档 > 厂商资料"排序；第一个域名是必须覆盖的核心来源，第二个是优先来源。第二个专家必须留空以便开放检索
5. required_domains只允许填写官方一手域名：第一个最终必须覆盖，第二个用于提高来源多样性。新闻、咨询、测评、商业博客和内容聚合站一律不能填写
6. 高风险或强数值问题优先识别公共机构/行业标准的一手域名，例如AGI分级框架使用deepmind.google、欧盟法规使用europa.eu、美国家庭能源使用energy.gov、Web/LLM安全使用owasp.org；例子只在主题相关时采用
7. 每个专家最多3个子问题和2条互补起始查询，后续由专家自主选择工具
8. synthesis_requirements列出最终报告必须完成的综合任务，不能只是复述子问题
"""
    plan = await invoke_structured(
        ChatAnthropic(model=Config.MODEL_NAME),
        prompt,
        ResearchPlan,
    )
    briefs = plan.briefs[: Config.MAX_SPECIALISTS]
    seen_names = set()
    normalized_briefs = []
    for index, brief in enumerate(briefs, 1):
        name = brief.agent_name.strip().lower().replace(" ", "_") or f"specialist_{index}"
        if name in seen_names:
            name = f"{name}_{index}"
        seen_names.add(name)
        normalized_briefs.append(
            brief.model_copy(
                update={
                    "agent_name": name,
                    "required_domains": (
                        brief.required_domains[:2] if index == 1 else []
                    ),
                }
            )
        )

    queries = [
        {"query": query, "purpose": brief.objective}
        for brief in normalized_briefs
        for query in brief.suggested_queries
    ]
    required_domains = list(dict.fromkeys(
        domain.lower().removeprefix("www.")
        for brief in normalized_briefs
        for domain in brief.required_domains
        if domain.strip()
    ))
    print(f"\n【Supervisor规划】生成 {len(normalized_briefs)} 个专家任务")
    for brief in normalized_briefs:
        print(f"  - {brief.agent_name}: {brief.objective}")
    return {
        "research_plan": [brief.model_dump() for brief in normalized_briefs],
        "synthesis_requirements": plan.synthesis_requirements,
        "required_domains": required_domains,
        "core_required_domains": required_domains[:1],
        "search_queries": queries,
    }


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


async def reflect(state: State) -> dict:
    """审计节点：验证证据质量，决定是否需要修复"""
    sources = state.get("research_sources", [])
    reports = state.get("specialist_reports", [])
    requirements = state.get("synthesis_requirements", [])
    required_domains = state.get("required_domains", [])
    source_text = "\n\n".join(
        f"[{source['source_id']}] {source['title']}\nURL: {source['url']}\n"
        f"来源属性: {'一手优先域名' if not _missing_domains([source], required_domains) else '其他来源'}\n"
        f"{source.get('content', '')[:2500]}"
        for source in sources
    ) or "没有正文来源"
    report_text = json.dumps(reports, ensure_ascii=False)
    prompt = f"""
你是多Agent研究系统的Evidence Auditor。请审计专家发现和网页正文，决定是否足以生成可靠报告，并选择最多5个最终来源。

用户问题：{state['user_query']}
当前日期：{current_date_iso()}
综合要求：{json.dumps(requirements, ensure_ascii=False)}
优先官方域名：{json.dumps(required_domains, ensure_ascii=False)}

专家报告：
{report_text}

正文来源：
{source_text}

审计规则：
1. 关键结论必须有正文直接支持；标题和搜索摘要不算证据
2. 优先保留官方、一手、原始论文或原始数据来源，并覆盖不同专家角度
3. 检查时间边界、数字条件、来源冲突、预测与事实的区别
4. 不要因专家写得流畅就判充分；但不要为了非核心细节无限搜索
5. 若存在会实质影响回答的缺口且当前是第1轮，生成一个窄范围repair_brief
6. repair_brief只解决最关键缺口，最多3个问题、2条查询；充分时必须为null
7. selected_source_ids必须选择正文中确实包含关键结论的来源；仅有链接目录、营销摘要或泛泛介绍的页面不能作为主要证据
8. 当同一官方域名有多个页面时，选择正文最直接、最完整的规范、指南或原始页面，不要选择浅层目录页
"""
    audit = await invoke_structured(
        ChatAnthropic(model=Config.MODEL_NAME),
        prompt,
        SynthesisAudit,
    )
    repair_domains = state.get("core_required_domains", required_domains[:1])
    missing_domains = _missing_domains(sources, repair_domains)
    audit_missing = list(audit.missing_aspects)
    repair_brief = audit.repair_brief
    effective_sufficient = audit.is_sufficient
    if missing_domains:
        effective_sufficient = False
        audit_missing.append(
            "缺少指定的一手来源域名：" + "、".join(missing_domains)
        )
        repair_brief = ResearchBrief(
            agent_name="official_source_repair",
            objective="只补齐缺失的官方一手来源，并提取能直接回答问题的正文",
            questions=["官方原文如何直接支持用户问题中的核心结论？"],
            suggested_queries=[
                f"site:{domain} official documentation {state['user_query']}"
                for domain in missing_domains[:2]
            ],
            required_domains=missing_domains[:2],
        )

    final_sources = _select_sources(
        sources,
        audit.selected_source_ids,
        required_domains,
    )
    iteration = state.get("iteration", 0) + 1
    can_repair = (
        not effective_sufficient
        and iteration < 2
        and repair_brief is not None
    )
    print("\n【Evidence Auditor】")
    print(f"信息是否充足: {'是' if effective_sufficient else '否'}")
    print(f"理由: {audit.reason}")
    if can_repair:
        print(f"定向修复: {repair_brief.objective}")
    return {
        "is_sufficient": effective_sufficient,
        "missing_aspects": list(dict.fromkeys(audit_missing)),
        "iteration": iteration,
        "search_results": final_sources,
        "research_plan": (
            [repair_brief.model_dump()] if can_repair else []
        ),
    }


# ============================================================
# Private Helper Functions
# ============================================================

def _remap_report(report: dict, source_map: dict[str, str]) -> dict:
    """将报告中的本地来源ID转换为全局ID"""
    remapped = dict(report)
    findings = []
    for finding in remapped.get("findings", []):
        remapped_ids = [
            source_map.get(source_id, source_id)
            for source_id in finding.get("source_ids", [])
        ]
        findings.append(
            {
                **finding,
                "source_ids": remapped_ids,
            }
        )
    remapped["findings"] = findings
    remapped["selected_source_ids"] = [
        source_map.get(source_id, source_id)
        for source_id in remapped.get("selected_source_ids", [])
    ]
    return remapped


def _select_sources(
    sources: list[dict],
    selected_ids: list[str],
    required_domains: list[str],
) -> list[dict]:
    """
    选择最终来源，优先保留required_domains和selected_ids中的来源。
    最多返回5个来源。
    """
    by_id = {source["source_id"]: source for source in sources}
    required_sources = []
    selected_sources = []
    other_sources = []

    for source in sources:
        domain = _extract_domain(source["url"])
        is_required = any(
            req_domain.lower() in domain.lower() for req_domain in required_domains
        )
        is_selected = source["source_id"] in selected_ids

        if is_required:
            required_sources.append(source)
        elif is_selected:
            selected_sources.append(source)
        else:
            other_sources.append(source)

    final_sources = []
    final_sources.extend(required_sources[:3])
    remaining_slots = 5 - len(final_sources)
    if remaining_slots > 0:
        final_sources.extend(selected_sources[:remaining_slots])
    remaining_slots = 5 - len(final_sources)
    if remaining_slots > 0:
        final_sources.extend(other_sources[:remaining_slots])

    return final_sources


def _extract_domain(url: str) -> str:
    """从URL中提取域名"""
    try:
        parsed = urlparse(url)
        domain = parsed.netloc.lower().removeprefix("www.")
        return domain
    except Exception:
        return ""


def _missing_domains(sources: list[dict], required_domains: list[str]) -> list[str]:
    """检查哪些必需域名缺失"""
    if not required_domains:
        return []
    found_domains = {_extract_domain(source["url"]) for source in sources}
    missing = [
        domain
        for domain in required_domains
        if not any(
            domain.lower() in found_domain for found_domain in found_domains
        )
    ]
    return missing
