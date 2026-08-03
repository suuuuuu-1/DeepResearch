from pydantic import BaseModel


class SearchQueryItem(BaseModel):
    query: str
    purpose: str


class SearchQueryList(BaseModel):
    queries: list[SearchQueryItem]


class ReflectionResult(BaseModel):
    is_sufficient: bool
    missing_aspects: list[str]
    reason: str
