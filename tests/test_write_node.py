"""
测试 nodes/write.py - 写作节点
"""
import unittest
from unittest.mock import AsyncMock, MagicMock, patch

from src.backend.nodes.write import write
from tests.conftest import create_mock_source, create_mock_state


class TestWriteNode(unittest.IsolatedAsyncioTestCase):
    """测试写作节点"""

    async def test_write_generates_draft_report(self):
        """测试写作节点生成草稿报告"""
        mock_response = MagicMock()
        mock_response.content = "# Test Report\n\nThis is a draft report [S1]."

        with patch(
            "src.backend.nodes.write.ChatAnthropic"
        ) as MockLLM:
            mock_llm = MockLLM.return_value
            mock_llm.ainvoke = AsyncMock(return_value=mock_response)

            state = create_mock_state(
                user_query="Test question?",
                search_results=[
                    create_mock_source(
                        source_id="S1",
                        title="Test Source",
                        url="https://example.com/article",
                        content="Test content",
                    )
                ],
            )
            result = await write(state)

        # 验证返回结构
        self.assertIn("draft_report", result)
        self.assertIn("# Test Report", result["draft_report"])
        self.assertIn("[S1]", result["draft_report"])

    async def test_write_uses_agentic_prompt_when_specialists_present(self):
        """测试写作节点在有专家报告时使用 agentic prompt"""
        mock_response = MagicMock()
        mock_response.content = "Draft report"

        with patch(
            "src.backend.nodes.write.ChatAnthropic"
        ) as MockLLM:
            mock_llm = MockLLM.return_value
            mock_llm.ainvoke = AsyncMock(return_value=mock_response)

            state = create_mock_state(
                search_results=[create_mock_source()],
                specialist_reports=[
                    {
                        "agent_name": "specialist_1",
                        "objective": "Research task",
                        "gaps": [],
                    }
                ],
                synthesis_requirements=["Synthesize findings"],
                missing_aspects=["Some gaps"],
            )
            await write(state)

            # 验证调用了 ainvoke
            self.assertTrue(mock_llm.ainvoke.called)
            call_args = mock_llm.ainvoke.call_args[0][0]
            # Agentic prompt 包含 "最终综合要求"（中文）
            self.assertIn("最终综合要求", call_args)
            self.assertIn("Synthesize findings", call_args)

    async def test_write_uses_simple_prompt_without_specialists(self):
        """测试写作节点在没有专家报告时使用简单 prompt"""
        mock_response = MagicMock()
        mock_response.content = "Simple draft"

        with patch(
            "src.backend.nodes.write.ChatAnthropic"
        ) as MockLLM:
            mock_llm = MockLLM.return_value
            mock_llm.ainvoke = AsyncMock(return_value=mock_response)

            state = create_mock_state(
                search_results=[create_mock_source()],
                specialist_reports=[],  # 没有专家报告
            )
            await write(state)

            call_args = mock_llm.ainvoke.call_args[0][0]
            # 简单 prompt 不包含 synthesis_requirements
            self.assertNotIn("synthesis_requirements", call_args)

    async def test_write_formats_search_results(self):
        """测试写作节点格式化搜索结果"""
        mock_response = MagicMock()
        mock_response.content = "Draft"

        with patch(
            "src.backend.nodes.write.ChatAnthropic"
        ) as MockLLM:
            mock_llm = MockLLM.return_value
            mock_llm.ainvoke = AsyncMock(return_value=mock_response)

            state = create_mock_state(
                search_results=[
                    create_mock_source(
                        source_id="S1",
                        title="Official Source",
                        url="https://official.gov/doc",
                        content="Official content",
                        is_official=True,
                    ),
                    create_mock_source(
                        source_id="S2",
                        title="Secondary Source",
                        url="https://blog.com/article",
                        content="Blog content",
                        is_official=False,
                    ),
                ],
            )
            await write(state)

            call_args = mock_llm.ainvoke.call_args[0][0]
            # 验证包含来源信息
            self.assertIn("[S1]", call_args)
            self.assertIn("Official Source", call_args)
            self.assertIn("一手优先域名候选", call_args)
            self.assertIn("[S2]", call_args)
            self.assertIn("其他来源", call_args)


if __name__ == "__main__":
    unittest.main()
