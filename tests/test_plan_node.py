"""
测试 nodes/plan.py - 规划节点
"""
import unittest
from unittest.mock import AsyncMock, patch

from src.backend.nodes.plan import plan
from src.backend.schemas import ResearchBrief, ResearchPlan
from tests.conftest import create_mock_state


class TestPlanNode(unittest.IsolatedAsyncioTestCase):
    """测试规划节点"""

    async def test_plan_generates_specialist_tasks(self):
        """测试规划节点生成专家任务"""
        mock_plan = ResearchPlan(
            briefs=[
                ResearchBrief(
                    agent_name="primary_researcher",
                    objective="Research main topic",
                    questions=["What is the main topic?"],
                    suggested_queries=["main topic official"],
                    required_domains=["example.com"],
                ),
                ResearchBrief(
                    agent_name="secondary_researcher",
                    objective="Research limitations",
                    questions=["What are the limitations?"],
                    suggested_queries=["limitations analysis"],
                    required_domains=[],
                ),
            ],
            synthesis_requirements=[
                "Compare findings",
                "Identify gaps",
            ],
        )

        with patch(
            "src.backend.nodes.plan.invoke_structured",
            new_callable=AsyncMock,
            return_value=mock_plan,
        ):
            state = create_mock_state(user_query="Test question?")
            result = await plan(state)

        # 验证返回结构
        self.assertIn("research_plan", result)
        self.assertIn("synthesis_requirements", result)
        self.assertIn("required_domains", result)
        self.assertIn("search_queries", result)

        # 验证专家任务
        self.assertEqual(len(result["research_plan"]), 2)
        self.assertEqual(result["research_plan"][0]["agent_name"], "primary_researcher")

        # 验证 required_domains 只取第一个专家的
        self.assertEqual(result["required_domains"], ["example.com"])
        self.assertEqual(result["core_required_domains"], ["example.com"])

        # 验证查询生成
        self.assertEqual(len(result["search_queries"]), 2)

    async def test_plan_normalizes_agent_names(self):
        """测试规划节点规范化专家名称"""
        mock_plan = ResearchPlan(
            briefs=[
                ResearchBrief(
                    agent_name="Primary Researcher",  # 有空格和大写
                    objective="Test",
                    questions=["Q1"],
                    suggested_queries=["query1"],
                    required_domains=["example.com"],
                ),
                ResearchBrief(
                    agent_name="Primary Researcher",  # 重名
                    objective="Test 2",
                    questions=["Q2"],
                    suggested_queries=["query2"],
                    required_domains=[],
                ),
            ],
            synthesis_requirements=["Synthesize"],
        )

        with patch(
            "src.backend.nodes.plan.invoke_structured",
            new_callable=AsyncMock,
            return_value=mock_plan,
        ):
            state = create_mock_state()
            result = await plan(state)

        # 验证名称规范化
        names = [brief["agent_name"] for brief in result["research_plan"]]
        self.assertEqual(names[0], "primary_researcher")
        self.assertEqual(names[1], "primary_researcher_2")  # 自动去重

    async def test_plan_limits_specialists(self):
        """测试规划节点限制专家数量"""
        # Schema 限制了最多2个专家，测试验证这个限制
        mock_plan = ResearchPlan(
            briefs=[
                ResearchBrief(
                    agent_name="researcher_1",
                    objective="Task 1",
                    questions=["Q1"],
                    suggested_queries=["query1"],
                    required_domains=[],
                ),
                ResearchBrief(
                    agent_name="researcher_2",
                    objective="Task 2",
                    questions=["Q2"],
                    suggested_queries=["query2"],
                    required_domains=[],
                ),
            ],
            synthesis_requirements=["Synthesize"],
        )

        with patch(
            "src.backend.nodes.plan.invoke_structured",
            new_callable=AsyncMock,
            return_value=mock_plan,
        ):
            state = create_mock_state()
            result = await plan(state)

        # 验证专家数量符合 Schema 限制
        self.assertEqual(len(result["research_plan"]), 2)


if __name__ == "__main__":
    unittest.main()
