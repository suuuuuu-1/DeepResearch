import json
from urllib.parse import urlparse

from langchain_anthropic import ChatAnthropic

from ..config import Config
from ..schemas import ResearchBrief, SynthesisAudit
from ..state import State
from ..structured_output import invoke_structured
from ..time_context import current_date_iso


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


def _select_sources(
    sources: list[dict],
    selected_ids: list[str],
    required_domains: list[str],
) -> list[dict]:
    """选择最终来源，优先官方域名"""
    required_sources = []
    selected_sources = []
    other_sources = []

    for source in sources:
        domain = _extract_domain(source["url"])
        is_required = any(
            req_domain.lower() in domain for req_domain in required_domains
        )
        source_id = source["source_id"]

        if is_required:
            required_sources.append(source)
        elif source_id in selected_ids:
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
你是Evidence Auditor，评估专家收集的证据能否完整、可靠地回答用户问题。

原始问题：{state['user_query']}
当前日期：{current_date_iso()}
综合任务：{json.dumps(requirements, ensure_ascii=False)}
专家报告：{report_text}
已提取正文：
{source_text}

要求：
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
