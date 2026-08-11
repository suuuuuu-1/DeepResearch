import asyncio
from collections.abc import Sequence

from tavily import TavilyClient

from ..config import Config


def search_web(
    query: str,
    max_results: int = 5,
    include_domains: Sequence[str] | None = None,
) -> list[dict]:
    """只返回候选来源元数据；正文由extract工具按需读取。"""
    client = TavilyClient(api_key=Config.TAVILY_API_KEY)
    response = client.search(
        query=query,
        max_results=max_results,
        search_depth="advanced",
        include_domains=list(include_domains or []),
        include_raw_content=False,
    )
    results = []
    for result in response.get("results", []):
        url = result.get("url", "")
        if not url:
            continue
        results.append(
            {
                "title": result.get("title", ""),
                "url": url,
                "snippet": result.get("content", ""),
                "score": float(result.get("score") or 0),
                "search_query": query,
            }
        )
    return results


async def async_search_web(
    query: str,
    max_results: int = 5,
    include_domains: Sequence[str] | None = None,
) -> list[dict]:
    return await asyncio.wait_for(
        asyncio.to_thread(search_web, query, max_results, include_domains),
        timeout=Config.SEARCH_TIMEOUT,
    )


def extract_web_pages(
    urls: Sequence[str],
    query: str,
    chunks_per_source: int = 3,
) -> list[dict]:
    """使用Tavily Extract按研究问题定向提取正文块。"""
    if not urls:
        return []
    client = TavilyClient(api_key=Config.TAVILY_API_KEY)
    response = client.extract(
        urls=list(urls),
        query=query,
        chunks_per_source=chunks_per_source,
        extract_depth="advanced",
        format="markdown",
        timeout=Config.SEARCH_TIMEOUT,
    )
    return [
        {
            "url": item.get("url", ""),
            "content": item.get("raw_content") or "",
        }
        for item in response.get("results", [])
        if item.get("url")
    ]


async def async_extract_web_pages(
    urls: Sequence[str],
    query: str,
    chunks_per_source: int = 3,
) -> list[dict]:
    return await asyncio.wait_for(
        asyncio.to_thread(extract_web_pages, urls, query, chunks_per_source),
        timeout=Config.SEARCH_TIMEOUT,
    )
