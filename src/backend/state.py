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

class State(TypedDict):
    user_query:str
    search_queries:list[SearchQuery]
    search_results:list[SearchResult]
    final_report:str
    is_sufficient: bool       # 信息是否充足
    missing_aspects: list[str] # 缺失的角度
    iteration: int            # 当前第几轮
