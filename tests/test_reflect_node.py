"""
测试 nodes/reflect.py - 审计节点
"""
import unittest
from unittest.mock import AsyncMock, patch

from src.backend.nodes.reflect import (
    _extract_domain,
    _missing_domains,
    _select_sources,
    reflect,
)
from src.backend.schemas import ResearchBrief, SynthesisAudit
from tests.conftest import create_mock_source, create_mock_state


class TestReflectHelpers(unittest.TestCase):
    """测试辅助函数"""

    def test_extract_domain(self):
        """测试域名提取"""
        self.assertEqual(
            _extract_domain("https://www.example.com/path"),
            "example.com",
        )
        self.assertEqual(
            _extract_domain("https://sub.example.com/path"),
            "sub.example.com",
        )
        self.assertEqual(_extract_domain("invalid-url"), "")

    def test_missing_domains(self):
        """测试缺失域名检测"""
        sources = [
            create_mock_source(url="https://example.com/1"),
            create_mock_source(url="https://other.com/2"),
        ]
        required = ["example.com", "required.com"]

        missing = _missing_domains(sources, required)

        self.assertEqual(missing, ["required.com"])

    def test_select_sources_prioritizes_required_domains(self):
        """测试来源选择优先官方域名"""
        sources = [
            create_mock_source(
                source_id="E1",
                url="https://secondary.com/1",
                score=0.99,
            ),
            create_mock_source(
                source_id="E2",
                url="https://required.com/official",
                score=0.5,
            ),
            create_mock_source(
                source_id="E3",
                url="https://other.com/3",
                score=0.8,
            ),
        ]
        selected_ids = ["E1"]
        required_domains = ["required.com"]

        final = _select_sources(sources, selected_ids, required_domains)

        # 验证官方域名优先
        self.assertEqual(final[0]["source_id"], "E2")
        # 验证 selected_ids 其次
        self.assertEqual(final[1]["source_id"], "E1")

    def test_select_sources_limits_to_five(self):
        """测试来源选择限制为5个"""
        sources = [
            create_mock_source(source_id=f"E{i}", url=f"https://example.com/{i}")
            for i in range(10)
        ]
        selected_ids = [f"E{i}" for i in range(10)]

        final = _select_sources(sources, selected_ids, [])

        self.assertEqual(len(final), 5)


class TestReflectNode(unittest.IsolatedAsyncioTestCase):
    """测试审计节点"""

    async def test_reflect_validates_evidence_quality(self):
        """测试审计节点验证证据质量"""
        mock_audit = SynthesisAudit(
            is_sufficient=True,
            reason="Evidence is complete",
            selected_source_ids=["E1", "E2"],
            missing_aspects=[],
            repair_brief=None,
        )

        with patch(
            "src.backend.nodes.reflect.invoke_structured",
            new_callable=AsyncMock,
            return_value=mock_audit,
        ):
            state = create_mock_state(
                research_sources=[
                    create_mock_source(source_id="E1"),
                    create_mock_source(source_id="E2"),
                ],
                specialist_reports=[],
                synthesis_requirements=["Synthesize findings"],
            )
            result = await reflect(state)

        # 验证返回结构
        self.assertTrue(result["is_sufficient"])
        self.assertEqual(result["iteration"], 1)
        self.assertEqual(len(result["search_results"]), 2)
        self.assertEqual(result["research_plan"], [])

    async def test_reflect_triggers_repair_when_missing_domains(self):
        """测试审计节点在缺失官方域名时触发修复"""
        mock_audit = SynthesisAudit(
            is_sufficient=True,  # 即使 LLM 说充分
            reason="Evidence seems complete",
            selected_source_ids=["E1"],
            missing_aspects=[],
            repair_brief=None,
        )

        with patch(
            "src.backend.nodes.reflect.invoke_structured",
            new_callable=AsyncMock,
            return_value=mock_audit,
        ):
            state = create_mock_state(
                research_sources=[
                    create_mock_source(
                        source_id="E1",
                        url="https://secondary.com/article",
                    )
                ],
                required_domains=["official.gov"],
                core_required_domains=["official.gov"],
                iteration=0,
            )
            result = await reflect(state)

        # 验证强制修复
        self.assertFalse(result["is_sufficient"])  # 覆盖 LLM 判断
        self.assertIn("缺少指定的一手来源域名", result["missing_aspects"][0])
        self.assertEqual(len(result["research_plan"]), 1)
        self.assertEqual(
            result["research_plan"][0]["agent_name"],
            "official_source_repair",
        )

    async def test_reflect_stops_repair_after_max_iterations(self):
        """测试审计节点在达到最大迭代后停止修复"""
        mock_audit = SynthesisAudit(
            is_sufficient=False,
            reason="Still missing info",
            selected_source_ids=["E1"],
            missing_aspects=["Missing key details"],
            repair_brief=ResearchBrief(
                agent_name="repair",
                objective="Fill gaps",
                questions=["What's missing?"],
                suggested_queries=["missing details"],
                required_domains=[],
            ),
        )

        with patch(
            "src.backend.nodes.reflect.invoke_structured",
            new_callable=AsyncMock,
            return_value=mock_audit,
        ):
            state = create_mock_state(
                research_sources=[create_mock_source(source_id="E1")],
                iteration=1,  # 已经第2轮了
            )
            result = await reflect(state)

        # 验证不再修复
        self.assertEqual(result["research_plan"], [])

    async def test_reflect_allows_first_round_repair(self):
        """测试审计节点允许第一轮修复"""
        mock_audit = SynthesisAudit(
            is_sufficient=False,
            reason="Missing details",
            selected_source_ids=["E1"],
            missing_aspects=["Need more data"],
            repair_brief=ResearchBrief(
                agent_name="repair_agent",
                objective="Get missing data",
                questions=["What data?"],
                suggested_queries=["data query"],
                required_domains=[],
            ),
        )

        with patch(
            "src.backend.nodes.reflect.invoke_structured",
            new_callable=AsyncMock,
            return_value=mock_audit,
        ):
            state = create_mock_state(
                research_sources=[create_mock_source(source_id="E1")],
                iteration=0,  # 第一轮
            )
            result = await reflect(state)

        # 验证允许修复
        self.assertEqual(len(result["research_plan"]), 1)
        self.assertEqual(result["research_plan"][0]["agent_name"], "repair_agent")


if __name__ == "__main__":
    unittest.main()
