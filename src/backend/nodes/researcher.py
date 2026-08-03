import asyncio
from ..state import State
from ..tool import search, async_search

async def research(state: State) -> dict:
    all_results = list(state.get('search_results', []))
    seen_urls = {item['url'] for item in all_results}

    tasks = [async_search(q['query']) for q in state['search_queries']]
    results_list = await asyncio.gather(*tasks, return_exceptions=True)

    for results in results_list:
        if isinstance(results, Exception):
            print(f"某条查询失败: {results}")
            continue
        for result in results:
            if result['url'] not in seen_urls:
                seen_urls.add(result['url'])
                all_results.append(result)

    for idx, result in enumerate(all_results):
        result['source_id'] = f'S{idx + 1}'

    print(f"总共找到 {len(all_results)} 条去重后的搜索结果")
    return {"search_results": all_results}
