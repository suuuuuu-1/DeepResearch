import os
import asyncio
from typing import List
from tavily import TavilyClient
from ..state import SearchResult
from ..config import Config

def search(query:str,max_results:int=None)->List[SearchResult]:
    if max_results is None:
        max_results=Config.MAX_SEARCH_RESULTS
    try:
        client=TavilyClient(api_key=Config.TAVILY_API_KEY)
        response=client.search(
            query=query,
            max_results=max_results,
            search_depth="advanced",
            include_raw_content="markdown"
        )
        results=[]
        seen_urls=set()
        for idx,result in enumerate(response.get('results',[])):
            url = result.get('url','')
            if url in seen_urls:
                continue
            seen_urls.add(url)
            results.append({
                'title':result.get('title',''),
                'url':url,
                'content':result.get('content',''),
                'raw_content':result.get('raw_content') or '',
                'score':float(result.get('score') or 0),
                'search_query':query,
                'source_id':f'S{idx+1}'
            })
        print(f"搜索完成: {query} -> 找到 {len(results)} 条结果")
        return results
    except Exception as e:
        print(f"搜索失败: {query} -> {str(e)}")
        return []

async def async_search(query: str, max_results: int = None) -> List[SearchResult]:
    for attempt in range(2):
        try:
            return await asyncio.wait_for(
                asyncio.to_thread(search, query, max_results),
                timeout=Config.SEARCH_TIMEOUT
            )
        except asyncio.TimeoutError:
            print(f"搜索超时 ({attempt + 1}/2): {query}")
        except Exception as e:
            print(f"搜索异常 ({attempt + 1}/2): {query} -> {e}")
    print(f"搜索最终失败，跳过: {query}")
    return []
