import asyncio
import re
from langchain_anthropic import ChatAnthropic

from ..config import Config
from ..prompts import EVIDENCE_PROMPT
from ..schemas import EvidenceBundle
from ..state import State
from ..structured_output import invoke_structured
from ..time_context import current_date_iso
from ..tool import async_search


MAX_FINAL_SOURCES = 5
MAX_EXTRACTION_CANDIDATES = 10
MAX_PAGE_CHARS = 8_000


def _select_candidates(
    results: list[dict],
    limit: int = MAX_FINAL_SOURCES,
    preferred_queries: list[str] | None = None,
) -> list[dict]:
    """优先覆盖本轮查询和不同研究角度，再按相关度补齐。"""
    ranked = sorted(
        (item for item in results if item.get('raw_content')),
        key=lambda item: item.get('score', 0),
        reverse=True,
    )
    selected = []
    selected_urls = set()
    covered_queries = set()

    for query in preferred_queries or []:
        match = next(
            (
                result
                for result in ranked
                if result.get('search_query') == query
                and result['url'] not in selected_urls
            ),
            None,
        )
        if match:
            selected.append(match)
            selected_urls.add(match['url'])
            covered_queries.add(query)
        if len(selected) >= limit:
            return selected

    for result in ranked:
        query = result.get('search_query', '')
        if (
            result['url'] not in selected_urls
            and query
            and query not in covered_queries
        ):
            selected.append(result)
            selected_urls.add(result['url'])
            covered_queries.add(query)
        if len(selected) >= limit:
            return selected

    for result in ranked:
        if result['url'] in selected_urls:
            continue
        selected.append(result)
        selected_urls.add(result['url'])
        if len(selected) >= limit:
            break

    return selected


def _normalize_whitespace(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip()


def _format_source_documents(results: list[dict]) -> str:
    documents = []
    for result in results:
        raw_content = result['raw_content']
        documents.append(
            f"""<{result['source_id']}>
标题：{result['title']}
URL：{result['url']}
网页正文：
{raw_content[:MAX_PAGE_CHARS]}
</{result['source_id']}>"""
        )
    return "\n\n".join(documents)


async def _extract_evidence(user_query: str, results: list[dict]) -> list[dict]:
    if not results:
        return []

    llm = ChatAnthropic(model=Config.MODEL_NAME)
    prompt = EVIDENCE_PROMPT.format(
        user_query=user_query,
        current_date=current_date_iso(),
        source_documents=_format_source_documents(results),
    )
    bundle = await invoke_structured(llm, prompt, EvidenceBundle)
    evidence_by_id = {item.source_id: item for item in bundle.sources}

    evidence_results = []
    for result in results:
        evidence = evidence_by_id.get(result['source_id'])
        raw_content = result['raw_content']
        normalized_raw = _normalize_whitespace(raw_content)
        valid_excerpts = []
        if evidence:
            valid_excerpts = [
                _normalize_whitespace(excerpt)
                for excerpt in evidence.excerpts
                if _normalize_whitespace(excerpt)
                and _normalize_whitespace(excerpt) in normalized_raw
            ]

        if evidence and valid_excerpts:
            lines = []
            if (
                evidence.publication_date
                and _normalize_whitespace(evidence.publication_date) in normalized_raw
            ):
                lines.append(f"网页发布日期：{evidence.publication_date}")
            lines.append("相关正文片段：")
            lines.extend(f"- {excerpt}" for excerpt in valid_excerpts)
            result['content'] = "\n".join(lines)
            result['has_evidence'] = True
        else:
            result['content'] = "未从该网页正文中提取到与问题直接相关的证据。"
            result['has_evidence'] = False
        evidence_results.append(result)

    return evidence_results

async def research(state: State) -> dict:
    all_results = list(state.get('search_results', []))
    seen_urls = {item['url'] for item in all_results}

    tasks = [async_search(q['query']) for q in state['search_queries']]
    results_list = await asyncio.gather(*tasks, return_exceptions=True)

    for results in results_list:
        if isinstance(results, Exception):
            print(f"某条查询失败: {results}")
            continue
        for result in results:
            if result['url'] not in seen_urls:
                seen_urls.add(result['url'])
                all_results.append(result)

    current_queries = [item['query'] for item in state.get('search_queries', [])]
    extraction_candidates = _select_candidates(
        all_results,
        limit=MAX_EXTRACTION_CANDIDATES,
        preferred_queries=current_queries,
    )
    for idx, result in enumerate(extraction_candidates):
        result['source_id'] = f'S{idx + 1}'

    try:
        extraction_candidates = await _extract_evidence(
            state['user_query'],
            extraction_candidates,
        )
    except Exception as exc:
        print(f"正文证据提取失败: {exc}")
        for result in extraction_candidates:
            result['content'] = "网页正文证据提取失败，本来源不可用于事实陈述。"
            result['has_evidence'] = False

    usable_results = [
        result for result in extraction_candidates if result.get('has_evidence')
    ]
    selected_results = _select_candidates(
        usable_results,
        limit=MAX_FINAL_SOURCES,
        preferred_queries=current_queries,
    )
    for idx, result in enumerate(selected_results):
        result['source_id'] = f'S{idx + 1}'

    print(
        f"总共找到 {len(all_results)} 条去重结果，"
        f"从 {len(extraction_candidates)} 个候选网页中提取，"
        f"保留 {len(selected_results)} 个有效证据来源"
    )
    return {"search_results": selected_results}
