from langgraph.graph import StateGraph, START, END
from .state import State
from .nodes import plan_queries, research, write_report, reflect


def should_continue(state: State) -> str:
    """判断是否需要继续搜索"""
    # 信息充足
    if state.get('is_sufficient', False):
        print("\n✓ 信息充足，开始写报告")
        return "write"

    # 达到最大迭代次数
    if state.get('iteration', 0) >= 3:
        print(f"\n✓ 已达到最大迭代次数，开始写报告")
        return "write"

    # 继续搜索
    print(f"\n→ 第 {state.get('iteration', 0)} 轮补充搜索")
    return "plan"


def create_graph():
    """
    构建 LangGraph 工作流

    流程：START → plan → research → reflect → 判断↑________|
    """
    workflow = StateGraph(State)

    # 添加节点
    workflow.add_node("plan", plan_queries)
    workflow.add_node("research", research)
    workflow.add_node("reflect", reflect)
    workflow.add_node("write", write_report)

    # 连接节点
    workflow.add_edge(START, "plan")
    workflow.add_edge("plan", "research")
    workflow.add_edge("research", "reflect")

    # 条件边：根据 reflect 的结果决定下一步
    workflow.add_conditional_edges(
        "reflect",
        should_continue,
        {
            "plan": "plan",
            "write": "write"
        }
    )

    workflow.add_edge("write", END)

    return workflow.compile()
