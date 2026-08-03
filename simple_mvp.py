from typing import TypedDict
from langgraph.graph import StateGraph,END,START
from langchain_anthropic import ChatAnthropic
from tavily import TavilyClient
from dotenv import load_dotenv

import os

class State(TypedDict):
    query:str
    keywords:str
    search_results:str
    final_answer:str

def analyze_node(state:State)->dict:
    llm=ChatAnthropic(model='claude-opus-4-8')
    prompt=f"""
分析这个问题，提取适合网络搜索的关键词（英文）。
只返回关键词，不要其他内容。

问题：{state['query']}
"""
    response=llm.invoke(prompt)
    keywords=response.content
    print(f"提取的关键词: {keywords}")
    return {"keywords": keywords}

def search_node(state:State)->dict:
    keywords=state['keywords']
    tavily = TavilyClient(api_key=os.environ["TAVILY_API_KEY"])
    response = tavily.search(query=keywords, max_results=3)
    results_text = ""
    for result in response['results']:
        results_text += f"标题: {result['title']}\n"
        results_text += f"内容: {result['content']}\n\n"
    print(f"搜索完成，找到 {len(response['results'])} 条结果")
    return {"search_results": results_text}

def summarize_node(state:State)->dict:
    llm=ChatAnthropic(model="claude-opus-4-8")
    prompt = f"""
基于以下搜索结果，回答用户的问题。

用户问题：{state['query']}
搜索结果：{state['search_results']}

请用中文给出简洁准确的回答：
"""

    response = llm.invoke(prompt)
    final_answer = response.content

    print(f"生成答案完成")
    return {"final_answer": final_answer}

def create_graph():
    workflow=StateGraph(State)

    workflow.add_node("analyze",analyze_node)
    workflow.add_node("search",search_node)
    workflow.add_node("summarize",summarize_node)

    workflow.add_edge(START, "analyze")
    workflow.add_edge("analyze", "search")
    workflow.add_edge("search", "summarize")
    workflow.add_edge("summarize", END)

    return workflow.compile()

def main():

    load_dotenv()

    app=create_graph()

    user_query= "什么是 LangGraph？"

    print(f"\n用户问题: {user_query}\n")

    result = app.invoke({"query": user_query})

    print(f"\n最终答案:\n{result['final_answer']}")


if __name__ == "__main__":
    main()