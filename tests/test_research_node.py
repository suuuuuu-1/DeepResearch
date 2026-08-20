"""
测试 nodes/research.py - 研究节点
"""
import unittest
from unittest.mock import AsyncMock, MagicMock, patch

from src.backend.nodes.research import _remap_report, research
from src.backend.schemas import ResearchBrief, SpecialistFinding, SpecialistReport
from tests.conftest import create_mock_source, create_mock_state


class TestResearchNode(unittest.IsolatedAsyncioTestCase):
    """测试研究节点"""

    def test_remap_report_updates_source_ids(self):
        """测试重映射报告中的来源ID"""
        report = {
            "findings": [
                {
                    "claim": "Test claim",
                    "source_ids": ["R1", "R2"],
                }
            ],
            "selected_source_ids": ["R1", "R3"],
        }
        source_map = {
            "R1": "E1",
            "R2": "E2",
            "R3": "E3",
        }

        remapped = _remap_report(report, source_map)

        self.assertEqual(remapped["findings"][0]["source_ids"], ["E1", "E2"])
        self.assertEqual(remapped["selected_source_ids"], ["E1", "E3"])

    async def test_research_executes_specialists_in_parallel(self):
        """测试研究节点并行执行专家"""
        mock_output1 = MagicMock()
        mock_output1.agent_name = "specialist_1"
        mock_output1.objective = "Objective 1"
        mock_output1.sources = [
            {
                "source_id": "R1",
                "title": "Source 1",
                "url": "https://example.com/1",
                "content": "Content 1",
            }
        ]
        mock_output1.report.model_dump.return_value = {
            "findings": [],
            "selected_source_ids": ["R1"],
        }
        mock_output1.turns = 3
        mock_output1.tool_calls = 5
        mock_output1.search_queries = ["query1"]

        mock_output2 = MagicMock()
        mock_output2.agent_name = "specialist_2"
        mock_output2.objective = "Objective 2"
        mock_output2.sources = [
            {
                "source_id": "R1",
                "title": "Source 2",
                "url": "https://example.com/2",
                "content": "Content 2",
            }
        ]
        mock_output2.report.model_dump.return_value = {
            "findings": [],
            "selected_source_ids": ["R1"],
        }
        mock_output2.turns = 2
        mock_output2.tool_calls = 3
        mock_output2.search_queries = ["query2"]

        with patch(
            "src.backend.nodes.research.ResearchAgent"
        ) as MockAgent:
            mock_agent = MockAgent.return_value
            mock_agent.run = AsyncMock(side_effect=[mock_output1, mock_output2])

            state = create_mock_state(
                research_plan=[
                    ResearchBrief(
                        agent_name="specialist_1",
                        objective="Objective 1",
                        questions=["Q1"],
                        suggested_queries=["query1"],
                        required_domains=[],
                    ).model_dump(),
                    ResearchBrief(
                        agent_name="specialist_2",
                        objective="Objective 2",
                        questions=["Q2"],
                        suggested_queries=["query2"],
                        required_domains=[],
                    ).model_dump(),
                ]
            )
            result = await research(state)

        # 验证返回结构
        self.assertIn("research_sources", result)
        self.assertIn("specialist_reports", result)
        self.assertIn("agent_trace", result)

        # 验证来源去重
        self.assertEqual(len(result["research_sources"]), 2)
        self.assertEqual(result["research_sources"][0]["source_id"], "E1")
        self.assertEqual(result["research_sources"][1]["source_id"], "E2")

        # 验证专家报告
        self.assertEqual(len(result["specialist_reports"]), 2)
        self.assertEqual(result["specialist_reports"][0]["agent_name"], "specialist_1")

        # 验证 agent_trace
        self.assertEqual(len(result["agent_trace"]), 2)
        self.assertEqual(result["agent_trace"][0]["turns"], 3)

    async def test_research_handles_agent_errors(self):
        """测试研究节点处理专家错误"""
        with patch(
            "src.backend.nodes.research.ResearchAgent"
        ) as MockAgent:
            mock_agent = MockAgent.return_value
            mock_agent.run = AsyncMock(side_effect=RuntimeError("Agent failed"))

            state = create_mock_state(
                research_plan=[
                    ResearchBrief(
                        agent_name="failing_agent",
                        objective="Test",
                        questions=["Q"],
                        suggested_queries=["q"],
                        required_domains=[],
                    ).model_dump()
                ]
            )
            result = await research(state)

        # 验证错误被记录
        self.assertEqual(len(result["agent_trace"]), 1)
        self.assertIn("error", result["agent_trace"][0])
        self.assertIn("RuntimeError", result["agent_trace"][0]["error"])

    async def test_research_returns_error_when_no_briefs(self):
        """测试研究节点在没有任务时返回错误"""
        state = create_mock_state(research_plan=[])
        result = await research(state)

        self.assertFalse(result["is_sufficient"])
        self.assertIn("Supervisor没有生成可执行的专家任务", result["missing_aspects"])


if __name__ == "__main__":
    unittest.main()
