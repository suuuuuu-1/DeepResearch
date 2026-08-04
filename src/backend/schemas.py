from pydantic import BaseModel, Field


class SearchQueryItem(BaseModel):
    query: str = Field(description="用于网络搜索的英文查询词")
    purpose: str = Field(description="该查询要覆盖的研究目的或角度")


class SearchQueryList(BaseModel):
    queries: list[SearchQueryItem] = Field(description="需要执行的搜索查询列表")


class ReflectionResult(BaseModel):
    is_sufficient: bool = Field(description="当前资料是否足以回答用户问题")
    missing_aspects: list[str] = Field(description="仍缺少的研究角度；信息充分时为空列表")
    reason: str = Field(description="判断信息是否充分的理由")
