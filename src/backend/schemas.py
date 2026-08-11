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


class SourceEvidence(BaseModel):
    source_id: str = Field(description="来源编号，例如 S1")
    publication_date: str | None = Field(
        default=None,
        description="正文明确给出的发布日期；未明确时为 null",
    )
    excerpts: list[str] = Field(
        max_length=3,
        description="0-3 条与问题直接相关、可在正文中原样找到的证据片段",
    )


class EvidenceBundle(BaseModel):
    sources: list[SourceEvidence] = Field(description="逐个来源提取的证据")


class ResearchBrief(BaseModel):
    agent_name: str = Field(description="简短稳定的英文专家名称")
    objective: str = Field(description="该专家需要独立完成的研究目标")
    questions: list[str] = Field(
        min_length=1,
        max_length=3,
        description="该专家必须回答的具体子问题",
    )
    suggested_queries: list[str] = Field(
        min_length=1,
        max_length=3,
        description="可作为起点的英文搜索查询，专家可自行调整",
    )
    required_domains: list[str] = Field(
        default_factory=list,
        max_length=2,
        description="优先覆盖的1-2个政府、标准机构或一手官方域名；第一个是核心必须域名",
    )


class ResearchPlan(BaseModel):
    briefs: list[ResearchBrief] = Field(
        min_length=2,
        max_length=2,
        description="相互补充、避免重复的专家研究任务",
    )
    synthesis_requirements: list[str] = Field(
        min_length=1,
        max_length=6,
        description="最终报告必须满足的综合要求",
    )


class SpecialistFinding(BaseModel):
    claim: str = Field(description="证据能够支持的研究结论")
    source_ids: list[str] = Field(
        min_length=1,
        description="支持该结论的本地来源编号",
    )
    caveat: str | None = Field(
        default=None,
        description="证据的时间、范围、冲突或其他限制",
    )


class SpecialistReport(BaseModel):
    summary: str = Field(description="该专家对研究目标的简明结论")
    findings: list[SpecialistFinding] = Field(
        max_length=8,
        description="逐条列出有证据支撑的发现",
    )
    selected_source_ids: list[str] = Field(
        max_length=6,
        description="最值得交给主报告使用的本地来源编号",
    )
    gaps: list[str] = Field(
        default_factory=list,
        max_length=5,
        description="预算内仍无法获得可靠证据的缺口",
    )


class SynthesisAudit(BaseModel):
    is_sufficient: bool = Field(description="当前多专家证据是否足以生成可靠报告")
    missing_aspects: list[str] = Field(
        default_factory=list,
        max_length=5,
        description="仍会实质影响最终回答的证据缺口",
    )
    selected_source_ids: list[str] = Field(
        max_length=5,
        description="最终报告最应使用的全局来源编号",
    )
    reason: str = Field(description="证据充分性、来源质量和冲突处理的审计理由")
    repair_brief: ResearchBrief | None = Field(
        default=None,
        description="信息不足时用于一次定向修复的专家任务；充分时为null",
    )
