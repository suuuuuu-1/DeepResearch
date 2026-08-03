import asyncio
from src.backend import create_graph


async def main():
    """运行深度研究系统"""

    # 创建工作流
    app = create_graph()

    # 用户问题
    user_query = input("请输入你的问题：")

    print(f"\n开始研究: {user_query}\n")
    print("=" * 60)

    # 执行流程（初始化所有 State 字段）
    result = await app.ainvoke({
        "user_query": user_query,
        "search_queries": [],
        "search_results": [],
        "final_report": "",
        "is_sufficient": False,
        "missing_aspects": [],
        "iteration": 0
    })

    # 输出报告
    print("\n" + "=" * 60)
    print("\n【研究报告】\n")
    print(result['final_report'])
    print("\n" + "=" * 60)

    # 输出引用来源
    print("\n【引用来源】\n")
    for r in result['search_results']:
        print(f"{r['source_id']}: {r['title']}")
        print(f"    {r['url']}\n")
    # 输出统计信息
    print("\n【统计信息】")
    print(f"总搜索结果数: {len(result['search_results'])}")
    print(f"迭代轮数: {result.get('iteration', 0)}")
    print(f"信息是否充足: {'是' if result.get('is_sufficient', False) else '否'}")


if __name__ == "__main__":
    asyncio.run(main())
