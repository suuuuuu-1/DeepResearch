import argparse
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import patch

from evals.compare import build_report
from evals.pairwise import _normalize, build_pairwise_report
from evals.models import (
    CaseResult,
    ClaimAssessment,
    DeterministicScore,
    EvalCase,
    EvalRun,
    JudgeScore,
    PairwiseCaseResult,
    PairwiseDimensionAssessment,
    PairwiseJudgment,
    PairwiseRun,
    RubricAssessment,
    RunMetadata,
    RunSummary,
    SourceSnapshot,
    SourceAssessment,
)
from evals.reporting import build_case_report, build_run_report, write_report_bundle
from evals.run import async_main
from evals.scoring import score_result
from evals.usage import UsageTracker


def source(source_id: str) -> SourceSnapshot:
    return SourceSnapshot(
        source_id=source_id,
        title=f"Source {source_id}",
        url=f"https://example.com/{source_id}",
        content="相关正文片段：\n- Evidence",
        has_evidence=True,
    )


class DeterministicScoringTests(unittest.TestCase):
    def setUp(self):
        self.case = EvalCase(
            id="example",
            query="问题",
            category="test",
            rubric=["回答问题"],
            min_sources=2,
            max_sources=3,
        )

    def test_valid_report_passes(self):
        score = score_result(
            self.case,
            "结论一[S1]。结论二[S2]。",
            [source("S1"), source("S2")],
            iteration=1,
        )

        self.assertTrue(score.passed)
        self.assertEqual(score.score, 100)
        self.assertEqual(score.invalid_citation_ids, [])

    def test_invalid_citation_is_detected(self):
        score = score_result(
            self.case,
            "错误引用[S9]。",
            [source("S1"), source("S2")],
            iteration=1,
        )

        self.assertFalse(score.citations_valid)
        self.assertEqual(score.invalid_citation_ids, ["S9"])
        self.assertLess(score.score, 80)

    def test_deterministic_weights_are_stable(self):
        scenarios = [
            (
                "来源超出范围",
                "结论[S1][S2][S3][S4]",
                [source("S1"), source("S2"), source("S3"), source("S4")],
                1,
                85.0,
            ),
            (
                "只利用一半来源",
                "结论[S1]",
                [source("S1"), source("S2")],
                1,
                92.5,
            ),
            (
                "存在无正文证据来源",
                "结论[S1][S2]",
                [source("S1"), source("S2").model_copy(update={"has_evidence": False})],
                1,
                85.0,
            ),
            (
                "超过反思轮次",
                "结论[S1][S2]",
                [source("S1"), source("S2")],
                4,
                95.0,
            ),
        ]

        for name, report, sources, iteration, expected in scenarios:
            with self.subTest(name=name):
                score = score_result(self.case, report, sources, iteration)
                self.assertEqual(score.score, expected)

    def test_required_domain_coverage_is_auditable(self):
        case = self.case.model_copy(update={"required_domains": ["official.example"]})
        missing = score_result(case, "结论[S1][S2]", [source("S1"), source("S2")], 1)
        official = source("S2").model_copy(
            update={"url": "https://docs.official.example/reference"}
        )
        covered = score_result(case, "结论[S1][S2]", [source("S1"), official], 1)

        self.assertEqual(missing.required_domain_coverage, 0)
        self.assertEqual(missing.missing_required_domains, ["official.example"])
        self.assertEqual(covered.required_domain_coverage, 1)
        self.assertEqual(covered.missing_required_domains, [])


class ComparisonTests(unittest.TestCase):
    def test_report_contains_score_delta(self):
        def make_run(label: str, judge_value: int) -> EvalRun:
            deterministic = DeterministicScore(
                report_present=True,
                source_count_in_range=True,
                has_citations=True,
                citations_valid=True,
                source_utilization=1,
                evidence_integrity=True,
                iteration_within_limit=True,
                cited_source_ids=["S1"],
                invalid_citation_ids=[],
                score=100,
                passed=True,
            )
            judge = JudgeScore(
                correctness=judge_value,
                completeness=judge_value,
                evidence_grounding=judge_value,
                source_quality=judge_value,
                temporal_rigor=judge_value,
                analysis_depth=judge_value,
                reason="评分理由",
            )
            result = CaseResult(
                case_id="example",
                query="问题",
                category="test",
                duration_seconds=10,
                iteration=1,
                is_sufficient=True,
                report="回答[S1]",
                sources=[source("S1")],
                deterministic=deterministic,
                judge=judge,
            )
            return EvalRun(
                metadata=RunMetadata(
                    label=label,
                    created_at="2026-08-08T00:00:00+08:00",
                    git_commit="a" * 40,
                    model_name="model",
                    cases_file="cases.jsonl",
                    cases_sha256="b" * 64,
                    judge_enabled=True,
                    judge_model="judge-model",
                ),
                summary=RunSummary(
                    total_cases=1,
                    completed_cases=1,
                    failed_cases=0,
                    average_deterministic_score=100,
                    average_judge_score=judge.quality_score,
                    average_duration_seconds=10,
                    average_sources=1,
                    average_iterations=1,
                    core_cases=1,
                    core_average_quality_score=judge.quality_score,
                ),
                results=[result],
            )

        report = build_report(make_run("before", 3), make_run("after", 4))

        self.assertIn("| 核心用例平均质量分 | 60.00 | 80.00 | +20.00 |", report)
        self.assertIn("| example | 核心 | 通过 | 通过 | 60.00 | 80.00 | +20.00 |", report)

    def test_quality_score_uses_documented_weights(self):
        judge = JudgeScore(
            correctness=4,
            completeness=3,
            evidence_grounding=2,
            source_quality=5,
            temporal_rigor=1,
            analysis_depth=4,
            reason="评分理由",
        )

        self.assertEqual(judge.quality_score, 62.0)

    def test_audited_score_caps_judge_when_artifacts_contradict_full_marks(self):
        result = CaseResult(
            case_id="audited",
            query="问题",
            category="test",
            required_domains=["official.example"],
            duration_seconds=1,
            iteration=1,
            is_sufficient=True,
            report="回答[S1]",
            sources=[source("S1")],
            deterministic=DeterministicScore(
                report_present=True,
                source_count_in_range=True,
                has_citations=True,
                citations_valid=True,
                source_utilization=1,
                evidence_integrity=True,
                iteration_within_limit=True,
                cited_source_ids=["S1"],
                invalid_citation_ids=[],
                required_domain_coverage=0,
                missing_required_domains=["official.example"],
                score=100,
                passed=True,
            ),
        )
        result.judge = JudgeScore(
            correctness=5,
            completeness=5,
            evidence_grounding=5,
            source_quality=5,
            temporal_rigor=5,
            analysis_depth=5,
            rubric_assessments=[
                RubricAssessment(criterion="官方来源", score=5, reason="误判")
            ],
            claim_assessments=[
                ClaimAssessment(
                    claim="无支持主张",
                    verdict="unsupported",
                    reason="引用不支持",
                )
            ],
            source_assessments=[
                SourceAssessment(
                    source_id="S1",
                    tier="secondary",
                    reason="二手来源",
                )
            ],
            reason="裁判错误地给出满分",
        )

        self.assertEqual(result.judge.quality_score, 100.0)
        self.assertEqual(result.audited_quality_score, 65.0)
        self.assertEqual(len(result.quality_adjustments), 4)

    def test_auditable_quality_rates(self):
        judge = JudgeScore(
            correctness=3,
            completeness=3,
            evidence_grounding=3,
            source_quality=3,
            temporal_rigor=3,
            analysis_depth=3,
            rubric_assessments=[
                RubricAssessment(criterion="A", score=5, reason="满足"),
                RubricAssessment(criterion="B", score=3, reason="遗漏"),
            ],
            claim_assessments=[
                ClaimAssessment(
                    claim="主张一",
                    citation_ids=["S1"],
                    verdict="supported",
                    reason="支持",
                ),
                ClaimAssessment(
                    claim="主张二",
                    citation_ids=["S2"],
                    verdict="partial",
                    reason="部分支持",
                ),
            ],
            source_assessments=[
                SourceAssessment(source_id="S1", tier="primary", reason="官方"),
                SourceAssessment(source_id="S2", tier="secondary", reason="二手"),
            ],
            reason="评分理由",
        )

        self.assertEqual(judge.rubric_coverage_rate, 0.5)
        self.assertEqual(judge.claim_support_rate, 0.75)
        self.assertEqual(judge.trusted_source_rate, 0.5)


class PairwiseTests(unittest.TestCase):
    def test_position_winners_are_normalized(self):
        self.assertEqual(_normalize("A", a_is_baseline=True), "baseline")
        self.assertEqual(_normalize("B", a_is_baseline=True), "candidate")
        self.assertEqual(_normalize("A", a_is_baseline=False), "candidate")
        self.assertEqual(_normalize("B", a_is_baseline=False), "baseline")
        self.assertEqual(_normalize("tie", a_is_baseline=False), "tie")

    def test_pairwise_report_uses_core_win_rate(self):
        judgment = PairwiseJudgment(
            winner="B",
            confidence=80,
            dimensions=[
                PairwiseDimensionAssessment(
                    dimension="evidence_grounding",
                    winner="B",
                    reason="证据更完整",
                )
            ],
            reason="候选更好",
        )
        run = PairwiseRun(
            created_at="2026-08-08T00:00:00+08:00",
            baseline_label="before",
            candidate_label="after",
            judge_model="judge",
            bidirectional=True,
            cases_sha256="a" * 64,
            results=[
                PairwiseCaseResult(
                    case_id="core-case",
                    suite="core",
                    winner="candidate",
                    order_consistent=True,
                    first_judgment=judgment,
                    reversed_judgment=judgment.model_copy(update={"winner": "A"}),
                ),
                PairwiseCaseResult(
                    case_id="smoke-case",
                    suite="smoke",
                    winner="tie",
                    order_consistent=True,
                    first_judgment=judgment.model_copy(update={"winner": "tie"}),
                ),
            ],
        )

        report = build_pairwise_report(run)

        self.assertIn("| 核心评测 | 0 | 1 | 0 | 0 | 100.0% |", report)
        self.assertIn("Smoke只验证基础链路", report)


class UsageTrackingTests(unittest.TestCase):
    def test_tracks_tokens_and_estimates_cost(self):
        tracker = UsageTracker()
        response = SimpleNamespace(
            generations=[
                [
                    SimpleNamespace(
                        message=SimpleNamespace(
                            usage_metadata={
                                "input_tokens": 1_000_000,
                                "output_tokens": 500_000,
                                "total_tokens": 1_500_000,
                            }
                        )
                    )
                ]
            ],
            llm_output=None,
        )

        tracker.on_llm_end(response)
        usage = tracker.snapshot(
            search_queries=5,
            input_cost_per_million=2,
            output_cost_per_million=4,
        )

        self.assertEqual(usage.llm_calls, 1)
        self.assertEqual(usage.total_tokens, 1_500_000)
        self.assertEqual(usage.search_queries, 5)
        self.assertEqual(usage.estimated_cost_usd, 4.0)

    def test_single_run_report_is_chinese(self):
        deterministic = DeterministicScore(
            report_present=True,
            source_count_in_range=True,
            has_citations=True,
            citations_valid=True,
            source_utilization=1,
            evidence_integrity=True,
            iteration_within_limit=True,
            cited_source_ids=["S1"],
            invalid_citation_ids=[],
            score=100,
            passed=True,
        )
        result = CaseResult(
            case_id="example",
            query="问题",
            category="test",
            rubric=["回答问题", "引用证据"],
            min_sources=1,
            max_sources=2,
            tags=["smoke"],
            duration_seconds=10,
            iteration=1,
            is_sufficient=True,
            report="回答[S1]",
            sources=[source("S1")],
            deterministic=deterministic,
        )
        run = EvalRun(
            metadata=RunMetadata(
                label="baseline",
                created_at="2026-08-08T00:00:00+08:00",
                git_commit="a" * 40,
                model_name="model",
                cases_file="cases.jsonl",
                cases_sha256="b" * 64,
                judge_enabled=False,
            ),
            summary=RunSummary(
                total_cases=1,
                completed_cases=1,
                failed_cases=0,
                average_deterministic_score=100,
                average_judge_score=None,
                average_duration_seconds=10,
                average_sources=1,
                average_iterations=1,
            ),
            results=[result],
        )

        report = build_run_report(run)

        self.assertIn("# DeepResearch 评测总览", report)
        self.assertIn("## 总体结果", report)
        self.assertIn("核心用例平均质量分", report)
        self.assertNotIn("硬指标得分", report)

        case_report = build_case_report(result, "baseline.md")
        self.assertIn("## 六、完整生成报告", case_report)
        self.assertIn("回答[S1]", case_report)
        self.assertIn("## 八、正文证据快照", case_report)
        self.assertIn("相关正文片段", case_report)

        with TemporaryDirectory() as directory:
            overview = Path(directory) / "baseline.md"
            case_dir = write_report_bundle(run, overview)
            self.assertTrue(overview.is_file())
            self.assertTrue((case_dir / "example.md").is_file())
            self.assertIn(
                "[example](baseline-cases/example.md)",
                overview.read_text(encoding="utf-8"),
            )


class IncrementalPersistenceTests(unittest.IsolatedAsyncioTestCase):
    async def test_finished_case_is_saved_before_next_case_stops(self):
        class StopRun(BaseException):
            pass

        class FakeGraph:
            calls = 0

            async def astream(self, _state, **_kwargs):
                self.calls += 1
                if self.calls == 2:
                    raise StopRun()
                yield {
                    "plan": {
                        "search_queries": [{"query": "检索词", "purpose": "验证"}]
                    }
                }
                yield {
                    "research": {
                        "search_results": [
                            {
                                "source_id": "S1",
                                "title": "来源",
                                "url": "https://example.com",
                                "content": "相关正文片段：证据",
                                "has_evidence": True,
                            }
                        ]
                    }
                }
                yield {
                    "reflect": {
                        "missing_aspects": [],
                        "iteration": 1,
                        "is_sufficient": True,
                    }
                }
                yield {"write": {"final_report": "完成回答[S1]"}}

        graph = FakeGraph()
        with TemporaryDirectory() as directory:
            root = Path(directory)
            cases = root / "cases.jsonl"
            cases.write_text(
                "\n".join(
                    [
                        '{"id":"first","query":"问题一","category":"test","rubric":["回答"],"min_sources":1,"max_sources":1}',
                        '{"id":"second","query":"问题二","category":"test","rubric":["回答"],"min_sources":1,"max_sources":1}',
                    ]
                ),
                encoding="utf-8",
            )
            output = root / "run.json"
            args = argparse.Namespace(
                cases=str(cases),
                output=str(output),
                report=None,
                label="incremental",
                limit=None,
                case=None,
                judge=False,
                judge_model=None,
            )
            with (
                patch("evals.run.create_graph", return_value=graph),
                patch("evals.run._workspace_state", return_value=(False, "hash")),
                patch("evals.run._git_commit", return_value="commit"),
                self.assertRaises(StopRun),
            ):
                await async_main(args)

            saved = EvalRun.model_validate_json(output.read_text(encoding="utf-8"))
            self.assertEqual([result.case_id for result in saved.results], ["first"])
            self.assertEqual(saved.summary.pending_cases, 1)
            self.assertTrue((root / "run-cases" / "first.md").is_file())


if __name__ == "__main__":
    unittest.main()
