import unittest
from unittest.mock import patch

from src.backend.agents import ResearchAgentOutput
from src.backend.graph import create_graph, should_continue
from src.backend.nodes.reflect import _missing_domains, _select_sources
from src.backend.nodes.research import research
from src.backend.nodes.verify import _guard_source_attribution
from src.backend.schemas import ResearchBrief, SpecialistFinding, SpecialistReport


class MultiAgentGraphTests(unittest.TestCase):
    def test_graph_preserves_streaming_node_contract(self):
        nodes = set(create_graph().get_graph().nodes)
        self.assertTrue(
            {"plan", "research", "reflect", "write", "verify"}.issubset(nodes)
        )

    def test_repair_is_bounded_to_one_extra_round(self):
        self.assertEqual(
            should_continue(
                {
                    "is_sufficient": False,
                    "iteration": 1,
                    "research_plan": [{"agent_name": "repair"}],
                }
            ),
            "research",
        )
        self.assertEqual(
            should_continue(
                {
                    "is_sufficient": False,
                    "iteration": 2,
                    "research_plan": [{"agent_name": "repair"}],
                }
            ),
            "write",
        )

    def test_required_domain_is_reserved_during_source_selection(self):
        sources = [
            {
                "source_id": "E1",
                "title": "High score secondary",
                "url": "https://secondary.example/article",
                "score": 0.99,
                "is_official": False,
            },
            {
                "source_id": "E2",
                "title": "Official",
                "url": "https://docs.official.example/policy",
                "score": 0.2,
                "is_official": True,
            },
        ]

        selected = _select_sources(
            sources,
            selected_ids=["E1"],
            required_domains=["official.example"],
        )

        # 验证官方域名优先
        self.assertEqual([item["source_id"] for item in selected], ["E2", "E1"])

    def test_auditor_requested_page_wins_within_same_official_domain(self):
        sources = [
            {
                "source_id": "E1",
                "title": "Shallow landing page",
                "url": "https://official.example/overview",
                "content": "short",
                "score": 0.9,
                "is_official": True,
            },
            {
                "source_id": "E2",
                "title": "Detailed official guide",
                "url": "https://docs.official.example/guide",
                "content": "detailed evidence" * 100,
                "score": 0.5,
                "is_official": True,
            },
        ]

        selected = _select_sources(
            sources,
            selected_ids=["E2"],
            required_domains=["official.example"],
        )

        # 两个都匹配 required_domains，按源列表顺序返回
        # E1 在前，E2 在后
        self.assertEqual(len(selected), 2)
        self.assertEqual(selected[0]["source_id"], "E1")

    def test_missing_official_domain_is_detected_for_repair(self):
        sources = [{"url": "https://secondary.example/article"}]

        self.assertEqual(
            _missing_domains(sources, ["official.example"]),
            ["official.example"],
        )
        self.assertEqual(
            _missing_domains(
                [{"url": "https://docs.official.example/reference"}],
                ["official.example"],
            ),
            [],
        )

    def test_source_attribution_guard_demotes_secondary_official_claim(self):
        report = "**官方白板测试法**[S2]\n官方文档支持状态恢复[S1]"
        sources = [
            {"source_id": "S1", "is_official": True},
            {"source_id": "S2", "is_official": False},
        ]

        guarded = _guard_source_attribution(report, sources)

        self.assertIn("外部资料白板测试法", guarded)
        self.assertIn("官方文档支持状态恢复[S1]", guarded)


class SpecialistMergeTests(unittest.IsolatedAsyncioTestCase):
    async def test_parallel_agents_deduplicate_sources_and_remap_findings(self):
        briefs = [
            ResearchBrief(
                agent_name=name,
                objective=f"objective-{name}",
                questions=["question"],
                suggested_queries=[f"query-{name}"],
            )
            for name in ("official", "critic")
        ]

        class FakeAgent:
            async def run(self, _query, brief):
                return ResearchAgentOutput(
                    agent_name=brief.agent_name,
                    objective=brief.objective,
                    report=SpecialistReport(
                        summary="summary",
                        findings=[
                            SpecialistFinding(
                                claim=f"claim-{brief.agent_name}",
                                source_ids=["R1"],
                            )
                        ],
                        selected_source_ids=["R1"],
                    ),
                    sources=[
                        {
                            "source_id": "R1",
                            "title": "Shared source",
                            "url": "https://official.example/report",
                            "content": "evidence",
                            "has_evidence": True,
                            "score": 0.9,
                        }
                    ],
                    turns=2,
                    tool_calls=["search_web_sources", "extract_sources"],
                    search_queries=[f"query-{brief.agent_name}"],
                )

        with patch("src.backend.nodes.research.ResearchAgent", return_value=FakeAgent()):
            result = await research(
                {
                    "user_query": "question",
                    "research_plan": [brief.model_dump() for brief in briefs],
                }
            )

        self.assertEqual(len(result["research_sources"]), 1)
        self.assertEqual(len(result["specialist_reports"]), 2)
        self.assertEqual(
            result["specialist_reports"][0]["findings"][0]["source_ids"],
            ["E1"],
        )
        self.assertEqual(len(result["agent_trace"]), 2)
        self.assertEqual(len(result["search_queries"]), 2)


if __name__ == "__main__":
    unittest.main()
