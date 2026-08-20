"""
测试配置和通用工具
"""
import os
from typing import Any


# 测试时使用 mock API key
os.environ.setdefault("ANTHROPIC_API_KEY", "test-key")
os.environ.setdefault("TAVILY_API_KEY", "test-key")


class MockSearchProvider:
    """Mock 搜索提供者"""

    def __init__(self, results: list[dict] | None = None):
        self.calls: list[tuple] = []
        self.results = results or []

    async def __call__(
        self, query: str, max_results: int = 5, include_domains: list[str] | None = None
    ) -> list[dict]:
        self.calls.append((query, max_results, include_domains))
        return self.results


class MockExtractProvider:
    """Mock 提取提供者"""

    def __init__(self, results: dict[str, str] | None = None):
        self.calls: list[tuple] = []
        self.results = results or {}

    async def __call__(
        self, urls: list[str], query: str, chunks_per_source: int = 3
    ) -> list[dict]:
        self.calls.append((urls, query, chunks_per_source))
        return [
            {"url": url, "content": self.results.get(url, f"Content for {url}")}
            for url in urls
        ]


def create_mock_source(
    source_id: str = "E1",
    title: str = "Test Source",
    url: str = "https://example.com/article",
    content: str = "Test content",
    score: float = 0.9,
    is_official: bool = False,
) -> dict:
    """创建 Mock 来源"""
    return {
        "source_id": source_id,
        "title": title,
        "url": url,
        "content": content,
        "score": score,
        "snippet": content[:100],
        "is_official": is_official,
        "search_query": "test query",
    }


def create_mock_state(**kwargs: Any) -> dict:
    """创建 Mock State"""
    default_state = {
        "user_query": "Test question?",
        "research_plan": [],
        "research_sources": [],
        "search_results": [],
        "specialist_reports": [],
        "agent_trace": [],
        "search_queries": [],
        "synthesis_requirements": [],
        "required_domains": [],
        "core_required_domains": [],
        "missing_aspects": [],
        "is_sufficient": False,
        "iteration": 0,
        "draft_report": "",
        "final_report": "",
    }
    default_state.update(kwargs)
    return default_state
