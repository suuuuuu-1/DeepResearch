from typing import NotRequired, TypedDict

class SearchQuery(TypedDict):
    query:str
    purpose:str

class SearchResult(TypedDict):
    title:str
    url:str
    content:str
    source_id:str
    raw_content: NotRequired[str]
    score: NotRequired[float]
    search_query: NotRequired[str]
    has_evidence: NotRequired[bool]
    agent_name: NotRequired[str]
    evidence_id: NotRequired[str]
    is_official: NotRequired[bool]

class State(TypedDict):
    user_query:str
    search_queries:list[SearchQuery]
    search_results:list[SearchResult]
    final_report:str
    draft_report: NotRequired[str]
    is_sufficient: bool       # 信息是否充足
    missing_aspects: list[str] # 缺失的角度
    iteration: int            # 当前第几轮
    research_plan: NotRequired[list[dict]]
    synthesis_requirements: NotRequired[list[str]]
    specialist_reports: NotRequired[list[dict]]
    research_sources: NotRequired[list[SearchResult]]
    agent_trace: NotRequired[list[dict]]
    required_domains: NotRequired[list[str]]
    core_required_domains: NotRequired[list[str]]
