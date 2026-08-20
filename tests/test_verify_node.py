"""
测试 nodes/verify.py - 验证节点
"""
import unittest
from unittest.mock import AsyncMock, MagicMock, patch

from src.backend.nodes.verify import _guard_source_attribution, verify
from tests.conftest import create_mock_source, create_mock_state


class TestVerifyHelpers(unittest.TestCase):
    """测试辅助函数"""

    def test_guard_source_attribution_replaces_official_claims(self):
        """测试防护函数替换无根据的'官方'主张"""
        sources = [
            create_mock_source(source_id="S1", is_official=False),
            create_mock_source(source_id="S2", is_official=True),
        ]

        # 引用非官方来源但声称"官方"
        report = "根据官方文档[S1]，系统支持..."

        guarded = _guard_source_attribution(report, sources)

        # "官方"应该被替换为"所引资料"
        self.assertNotIn("官方文档", guarded)
        self.assertIn("所引资料", guarded)

    def test_guard_preserves_valid_official_citations(self):
        """测试防护函数保留有效的官方引用"""
        sources = [
            create_mock_source(source_id="S1", is_official=True),
        ]

        report = "根据官方文档[S1]，系统支持..."

        guarded = _guard_source_attribution(report, sources)

        # 引用的是官方来源，保持原样
        self.assertIn("官方文档", guarded)

    def test_guard_handles_multiple_citations(self):
        """测试防护函数处理多个引用"""
        sources = [
            create_mock_source(source_id="S1", is_official=True),
            create_mock_source(source_id="S2", is_official=False),
            create_mock_source(source_id="S3", is_official=True),
        ]

        report = """
官方明确指出[S1][S3]系统稳定。
但官方推荐[S2]使用该方案。
        """

        guarded = _guard_source_attribution(report, sources)

        # 第一行引用全是官方，保持
        lines = guarded.split("\n")
        self.assertIn("官方明确", lines[1])

        # 第二行引用了非官方，替换
        self.assertNotIn("官方推荐[S2]", guarded)
        self.assertIn("所引资料", lines[2])

    def test_guard_handles_lines_without_citations(self):
        """测试防护函数处理没有引用的行"""
        sources = []

        report = """
这是没有引用的行，提到官方。
这是有引用的行[S1]，提到官方。
        """

        guarded = _guard_source_attribution(report, sources)

        lines = guarded.split("\n")
        # 没有引用的行不变（不会被替换）
        self.assertIn("没有引用的行，提到官方", guarded)
        # 有引用且引用非官方来源的行会被替换
        self.assertIn("外部资料", guarded)


class TestVerifyNode(unittest.IsolatedAsyncioTestCase):
    """测试验证节点"""

    async def test_verify_generates_final_report(self):
        """测试验证节点生成最终报告"""
        mock_response = MagicMock()
        mock_response.content = "# Final Report\n\nVerified content [S1]."

        with patch(
            "src.backend.nodes.verify.ChatAnthropic"
        ) as MockLLM:
            mock_llm = MockLLM.return_value
            mock_llm.ainvoke = AsyncMock(return_value=mock_response)

            state = create_mock_state(
                draft_report="Draft report",
                search_results=[
                    create_mock_source(
                        source_id="S1",
                        is_official=True,
                    )
                ],
                synthesis_requirements=["Verify claims"],
            )
            result = await verify(state)

        # 验证返回结构
        self.assertIn("final_report", result)
        self.assertIn("# Final Report", result["final_report"])

    async def test_verify_guards_official_claims(self):
        """测试验证节点防护无根据的官方主张"""
        mock_response = MagicMock()
        mock_response.content = "根据官方文档[S1]，系统稳定。"

        with patch(
            "src.backend.nodes.verify.ChatAnthropic"
        ) as MockLLM:
            mock_llm = MockLLM.return_value
            mock_llm.ainvoke = AsyncMock(return_value=mock_response)

            state = create_mock_state(
                draft_report="Draft",
                search_results=[
                    create_mock_source(
                        source_id="S1",
                        is_official=False,  # 非官方来源
                    )
                ],
            )
            result = await verify(state)

        # "官方文档"应该被替换
        self.assertNotIn("官方文档", result["final_report"])
        self.assertIn("所引资料", result["final_report"])

    async def test_verify_includes_synthesis_requirements(self):
        """测试验证节点包含综合要求"""
        mock_response = MagicMock()
        mock_response.content = "Verified report"

        with patch(
            "src.backend.nodes.verify.ChatAnthropic"
        ) as MockLLM:
            mock_llm = MockLLM.return_value
            mock_llm.ainvoke = AsyncMock(return_value=mock_response)

            state = create_mock_state(
                draft_report="Draft",
                search_results=[create_mock_source()],
                synthesis_requirements=[
                    "Compare approaches",
                    "Identify trade-offs",
                ],
            )
            await verify(state)

            call_args = mock_llm.ainvoke.call_args[0][0]
            # 验证包含综合要求（中文标签 "最终综合要求"）
            self.assertIn("最终综合要求", call_args)
            self.assertIn("Compare approaches", call_args)


if __name__ == "__main__":
    unittest.main()
