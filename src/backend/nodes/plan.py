from langchain_anthropic import ChatAnthropic

from ..config import Config
from ..schemas import ResearchPlan
from ..state import State
from ..structured_output import invoke_structured
from ..time_context import current_date_iso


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
