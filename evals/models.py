from typing import Literal

from pydantic import BaseModel, Field


class EvalCase(BaseModel):
    id: str = Field(pattern=r"^[a-z0-9][a-z0-9_-]*$")
    query: str
    category: str
    rubric: list[str] = Field(min_length=1)
    min_sources: int = Field(default=3, ge=0)
    max_sources: int = Field(default=5, ge=1)
    tags: list[str] = Field(default_factory=list)
    suite: Literal["smoke", "core"] = "core"
    required_domains: list[str] = Field(default_factory=list)


class SourceSnapshot(BaseModel):
    source_id: str
    title: str
    url: str
    content: str
    has_evidence: bool = False
    agent_name: str | None = None
    evidence_id: str | None = None


class SearchQuerySnapshot(BaseModel):
    query: str
    purpose: str = ""
    round: int = Field(default=1, ge=1)


class ReflectionSnapshot(BaseModel):
    round: int = Field(ge=1)
    is_sufficient: bool
    missing_aspects: list[str] = Field(default_factory=list)


class UsageMetrics(BaseModel):
    llm_calls: int = Field(default=0, ge=0)
    search_queries: int = Field(default=0, ge=0)
    input_tokens: int = Field(default=0, ge=0)
    output_tokens: int = Field(default=0, ge=0)
    total_tokens: int = Field(default=0, ge=0)
    estimated_cost_usd: float | None = Field(default=None, ge=0)


class DeterministicScore(BaseModel):
    report_present: bool
    source_count_in_range: bool
    has_citations: bool
    citations_valid: bool
    source_utilization: float = Field(ge=0, le=1)
    evidence_integrity: bool
    iteration_within_limit: bool
    cited_source_ids: list[str]
    invalid_citation_ids: list[str]
    required_domain_coverage: float = Field(default=1, ge=0, le=1)
    missing_required_domains: list[str] = Field(default_factory=list)
    score: float = Field(ge=0, le=100)
    passed: bool


class RubricAssessment(BaseModel):
    criterion: str
    score: int = Field(ge=0, le=5)
    reason: str


class ClaimAssessment(BaseModel):
    claim: str
    citation_ids: list[str] = Field(default_factory=list)
    verdict: Literal["supported", "partial", "unsupported", "unverifiable"]
    reason: str


class SourceAssessment(BaseModel):
    source_id: str
    tier: Literal["primary", "authoritative", "secondary", "low_quality"]
    reason: str


class JudgeScore(BaseModel):
    correctness: int = Field(ge=0, le=5)
    completeness: int = Field(ge=0, le=5)
    evidence_grounding: int = Field(ge=0, le=5)
    source_quality: int = Field(default=0, ge=0, le=5)
    temporal_rigor: int = Field(ge=0, le=5)
    analysis_depth: int = Field(default=0, ge=0, le=5)
    rubric_assessments: list[RubricAssessment] = Field(default_factory=list)
    claim_assessments: list[ClaimAssessment] = Field(default_factory=list)
    source_assessments: list[SourceAssessment] = Field(default_factory=list)
    temporal_issues: list[str] = Field(default_factory=list)
    critical_issues: list[str] = Field(default_factory=list)
    reason: str

    @property
    def average(self) -> float:
        return round(
            (
                self.correctness
                + self.completeness
                + self.evidence_grounding
                + self.source_quality
                + self.temporal_rigor
                + self.analysis_depth
            )
            / 6,
            2,
        )

    @property
    def quality_score(self) -> float:
        weighted = (
            self.correctness * 25
            + self.completeness * 20
            + self.evidence_grounding * 25
            + self.source_quality * 10
            + self.temporal_rigor * 10
            + self.analysis_depth * 10
        ) / 5
        return round(weighted, 2)

    @property
    def rubric_coverage_rate(self) -> float | None:
        if not self.rubric_assessments:
            return None
        covered = sum(item.score >= 4 for item in self.rubric_assessments)
        return round(covered / len(self.rubric_assessments), 4)

    @property
    def claim_support_rate(self) -> float | None:
        if not self.claim_assessments:
            return None
        weights = {"supported": 1.0, "partial": 0.5}
        supported = sum(weights.get(item.verdict, 0.0) for item in self.claim_assessments)
        return round(supported / len(self.claim_assessments), 4)

    @property
    def trusted_source_rate(self) -> float | None:
        if not self.source_assessments:
            return None
        trusted = sum(
            item.tier in {"primary", "authoritative"}
            for item in self.source_assessments
        )
        return round(trusted / len(self.source_assessments), 4)


class CaseResult(BaseModel):
    case_id: str
    query: str
    category: str
    rubric: list[str] = Field(default_factory=list)
    min_sources: int | None = None
    max_sources: int | None = None
    tags: list[str] = Field(default_factory=list)
    suite: Literal["smoke", "core"] = "core"
    required_domains: list[str] = Field(default_factory=list)
    search_queries: list[SearchQuerySnapshot] = Field(default_factory=list)
    reflections: list[ReflectionSnapshot] = Field(default_factory=list)
    agent_trace: list[dict] = Field(default_factory=list)
    missing_aspects: list[str] = Field(default_factory=list)
    duration_seconds: float = Field(ge=0)
    iteration: int = Field(ge=0)
    is_sufficient: bool
    report: str
    sources: list[SourceSnapshot]
    deterministic: DeterministicScore
    usage: UsageMetrics = Field(default_factory=UsageMetrics)
    judge: JudgeScore | None = None
    judge_error: str | None = None
    error: str | None = None

    @property
    def audited_quality_dimensions(self) -> dict[str, int] | None:
        """用可审计产物约束裁判自报分，避免内部结论与分数矛盾。"""
        if self.judge is None:
            return None
        dimensions = {
            "correctness": self.judge.correctness,
            "completeness": self.judge.completeness,
            "evidence_grounding": self.judge.evidence_grounding,
            "source_quality": self.judge.source_quality,
            "temporal_rigor": self.judge.temporal_rigor,
            "analysis_depth": self.judge.analysis_depth,
        }
        verdicts = {item.verdict for item in self.judge.claim_assessments}
        if verdicts & {"unsupported", "unverifiable"}:
            dimensions["correctness"] = min(dimensions["correctness"], 3)
            dimensions["evidence_grounding"] = min(
                dimensions["evidence_grounding"], 2
            )
        elif "partial" in verdicts:
            dimensions["evidence_grounding"] = min(
                dimensions["evidence_grounding"], 4
            )

        rubric_scores = [item.score for item in self.judge.rubric_assessments]
        if rubric_scores and min(rubric_scores) < 3:
            dimensions["completeness"] = min(dimensions["completeness"], 3)
        elif rubric_scores and min(rubric_scores) < 4:
            dimensions["completeness"] = min(dimensions["completeness"], 4)

        trusted_rate = self.judge.trusted_source_rate
        if trusted_rate == 0:
            dimensions["source_quality"] = min(dimensions["source_quality"], 2)
        elif trusted_rate is not None and trusted_rate < 0.5:
            dimensions["source_quality"] = min(dimensions["source_quality"], 3)
        if any(
            item.tier == "low_quality"
            for item in self.judge.source_assessments
        ):
            dimensions["source_quality"] = min(dimensions["source_quality"], 4)

        if self.required_domains and self.deterministic.required_domain_coverage < 1:
            dimensions["source_quality"] = min(dimensions["source_quality"], 2)
            dimensions["completeness"] = min(dimensions["completeness"], 4)
        if self.judge.temporal_issues:
            dimensions["temporal_rigor"] = min(dimensions["temporal_rigor"], 3)
        return dimensions

    @property
    def audited_quality_score(self) -> float | None:
        dimensions = self.audited_quality_dimensions
        if dimensions is None:
            return None
        capped_weighted = (
            dimensions["correctness"] * 25
            + dimensions["completeness"] * 20
            + dimensions["evidence_grounding"] * 25
            + dimensions["source_quality"] * 10
            + dimensions["temporal_rigor"] * 10
            + dimensions["analysis_depth"] * 10
        ) / 5
        judge = self.judge
        assert judge is not None
        if not (
            judge.rubric_assessments
            and judge.claim_assessments
            and judge.source_assessments
        ):
            return round(capped_weighted, 2)
        rubric = judge.rubric_coverage_rate or 0
        claims = judge.claim_support_rate or 0
        trusted = judge.trusted_source_rate or 0
        domain = self.deterministic.required_domain_coverage
        temporal = 1.0 if not judge.temporal_issues else 0.0
        auditable_component = (
            rubric * 25
            + claims * 35
            + trusted * 20
            + domain * 10
            + temporal * 10
        )
        blended = judge.quality_score * 0.6 + auditable_component * 0.4
        return round(min(capped_weighted, blended), 2)

    @property
    def auditable_component_score(self) -> float | None:
        judge = self.judge
        if not judge or not (
            judge.rubric_assessments
            and judge.claim_assessments
            and judge.source_assessments
        ):
            return None
        return round(
            (judge.rubric_coverage_rate or 0) * 25
            + (judge.claim_support_rate or 0) * 35
            + (judge.trusted_source_rate or 0) * 20
            + self.deterministic.required_domain_coverage * 10
            + (10 if not judge.temporal_issues else 0),
            2,
        )

    @property
    def quality_adjustments(self) -> list[str]:
        if self.judge is None or self.audited_quality_dimensions is None:
            return []
        raw = {
            "correctness": self.judge.correctness,
            "completeness": self.judge.completeness,
            "evidence_grounding": self.judge.evidence_grounding,
            "source_quality": self.judge.source_quality,
            "temporal_rigor": self.judge.temporal_rigor,
            "analysis_depth": self.judge.analysis_depth,
        }
        labels = {
            "correctness": "事实正确性",
            "completeness": "任务完整性",
            "evidence_grounding": "证据支撑",
            "source_quality": "来源质量",
            "temporal_rigor": "时间严谨性",
            "analysis_depth": "分析深度",
        }
        return [
            f"{labels[key]}：裁判{raw[key]}分 → 审计封顶{value}分"
            for key, value in self.audited_quality_dimensions.items()
            if value < raw[key]
        ]


class RunMetadata(BaseModel):
    schema_version: int = 3
    label: str
    created_at: str
    git_commit: str
    git_dirty: bool = False
    workspace_sha256: str | None = None
    model_name: str
    cases_file: str
    cases_sha256: str
    judge_enabled: bool
    judge_model: str | None = None
    input_cost_per_million: float | None = None
    output_cost_per_million: float | None = None


class RunSummary(BaseModel):
    total_cases: int
    completed_cases: int
    failed_cases: int
    pending_cases: int = 0
    average_deterministic_score: float
    average_judge_score: float | None
    average_duration_seconds: float
    average_sources: float
    average_iterations: float
    total_llm_calls: int = 0
    total_search_queries: int = 0
    total_input_tokens: int = 0
    total_output_tokens: int = 0
    total_tokens: int = 0
    total_estimated_cost_usd: float | None = None
    smoke_cases: int = 0
    core_cases: int = 0
    core_average_quality_score: float | None = None


class EvalRun(BaseModel):
    metadata: RunMetadata
    summary: RunSummary
    results: list[CaseResult]


class PairwiseDimensionAssessment(BaseModel):
    dimension: Literal[
        "task_coverage",
        "factual_correctness",
        "evidence_grounding",
        "source_quality",
        "temporal_rigor",
        "analysis_depth",
    ]
    winner: Literal["A", "B", "tie"]
    reason: str


class PairwiseJudgment(BaseModel):
    winner: Literal["A", "B", "tie"]
    confidence: int = Field(ge=0, le=100)
    dimensions: list[PairwiseDimensionAssessment]
    reason: str


class PairwiseCaseResult(BaseModel):
    case_id: str
    suite: Literal["smoke", "core"]
    winner: Literal["baseline", "candidate", "tie"]
    order_consistent: bool
    first_judgment: PairwiseJudgment | None = None
    reversed_judgment: PairwiseJudgment | None = None
    error: str | None = None


class PairwiseRun(BaseModel):
    created_at: str
    baseline_label: str
    candidate_label: str
    judge_model: str
    bidirectional: bool
    cases_sha256: str
    results: list[PairwiseCaseResult]
