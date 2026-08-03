from ..state import State
from ..tool import search


def research(state: State) -> dict:
    """
    执行批量搜索

    Args:
        state: 当前状态，包含 search_queries

    Returns:
        更新后的状态，包含 search_results
    """
    # 保留上一轮结果，基础上累加
    all_results = list(state.get('search_results', []))
    seen_urls = {item['url'] for item in all_results}  # 全局去重

    for query_info in state['search_queries']:
        query = query_info['query']

        # 调用搜索工具
        results = search(query)

        # 全局 URL 去重
        for result in results:
            if result['url'] not in seen_urls:
                seen_urls.add(result['url'])
                all_results.append(result)

    # 重新分配 source_id（因为去重后索引变了）
    for idx, result in enumerate(all_results):
        result['source_id'] = f'S{idx + 1}'

    print(f"总共找到 {len(all_results)} 条去重后的搜索结果")

    return {"search_results": all_results}
