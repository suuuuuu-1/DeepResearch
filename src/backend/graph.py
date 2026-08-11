from langgraph.graph import StateGraph, START, END
from .state import State
from .nodes import (
    audit_evidence,
    plan_agent_team,
    run_specialists,
    verify_report,
    write_report,
)


def should_continue(state: State) -> str:
    """判断是否需要继续搜索"""
    # 信息充足
    if state.get('is_sufficient', False):
        print("\n✓ 信息充足，开始写报告")
        return "write"

    # 达到最大迭代次数
    if state.get('iteration', 0) >= 2 or not state.get("research_plan"):
        print(f"\n✓ 已完成证据审计，开始写报告")
        return "write"

    # 继续搜索
    print(f"\n→ 启动一次定向修复专家")
    return "research"


def create_graph():
    """
    构建 LangGraph 工作流

    流程：START → Supervisor → 并行专家 → Evidence Auditor → 定向修复/Writer → Verifier
    """
    workflow = StateGraph(State)

    # 添加节点
    workflow.add_node("plan", plan_agent_team)
    workflow.add_node("research", run_specialists)
    workflow.add_node("reflect", audit_evidence)
    workflow.add_node("write", write_report)
    workflow.add_node("verify", verify_report)

    # 连接节点
    workflow.add_edge(START, "plan")
    workflow.add_edge("plan", "research")
    workflow.add_edge("research", "reflect")

    # 条件边：根据 reflect 的结果决定下一步
    workflow.add_conditional_edges(
        "reflect",
        should_continue,
        {
            "research": "research",
            "write": "write"
        }
    )

    workflow.add_edge("write", "verify")
    workflow.add_edge("verify", END)

    return workflow.compile()
