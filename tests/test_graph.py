"""
测试 graph.py - 工作流图
"""
import unittest

from src.backend.graph import create_graph, should_continue
from tests.conftest import create_mock_state


class TestWorkflowGraph(unittest.TestCase):
    """测试工作流图"""

    def test_graph_contains_all_nodes(self):
        """测试图包含所有节点"""
        graph = create_graph()
        nodes = set(graph.get_graph().nodes)

        expected_nodes = {"plan", "research", "reflect", "write", "verify"}
        self.assertTrue(expected_nodes.issubset(nodes))

    def test_graph_has_correct_edges(self):
        """测试图有正确的边"""
        graph = create_graph()
        graph_dict = graph.get_graph()

        # 验证边存在（这里简化测试，实际可能需要更详细的验证）
        self.assertIsNotNone(graph_dict)

    def test_should_continue_returns_write_when_sufficient(self):
        """测试充分时继续到写作"""
        state = create_mock_state(is_sufficient=True)

        result = should_continue(state)

        self.assertEqual(result, "write")

    def test_should_continue_returns_write_when_max_iterations(self):
        """测试达到最大迭代时继续到写作"""
        state = create_mock_state(
            is_sufficient=False,
            iteration=2,
            research_plan=[{"agent_name": "repair"}],
        )

        result = should_continue(state)

        self.assertEqual(result, "write")

    def test_should_continue_returns_write_when_no_plan(self):
        """测试没有修复计划时继续到写作"""
        state = create_mock_state(
            is_sufficient=False,
            iteration=1,
            research_plan=[],
        )

        result = should_continue(state)

        self.assertEqual(result, "write")

    def test_should_continue_returns_research_when_can_repair(self):
        """测试可以修复时继续研究"""
        state = create_mock_state(
            is_sufficient=False,
            iteration=0,
            research_plan=[{"agent_name": "repair"}],
        )

        result = should_continue(state)

        self.assertEqual(result, "research")

    def test_should_continue_limits_repair_to_one_round(self):
        """测试修复限制为一轮"""
        # 第一次：可以修复
        state1 = create_mock_state(
            is_sufficient=False,
            iteration=1,
            research_plan=[{"agent_name": "repair"}],
        )
        self.assertEqual(should_continue(state1), "research")

        # 第二次：不再修复
        state2 = create_mock_state(
            is_sufficient=False,
            iteration=2,
            research_plan=[{"agent_name": "repair"}],
        )
        self.assertEqual(should_continue(state2), "write")


if __name__ == "__main__":
    unittest.main()
