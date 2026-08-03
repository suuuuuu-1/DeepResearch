# Prompt 模板集中管理

PLANNER_PROMPT = """
你是一个研究规划专家。用户提出了一个问题，你需要生成 3-5 条不同角度的搜索查询。

用户问题：{user_query}

要求：
1. 生成 3-5 条英文搜索查询（英文搜索结果更丰富）
2. 每条查询要有不同的目的和角度
3. 返回 JSON 格式，不要其他内容

返回格式：
[
  {{"query": "查询内容", "purpose": "查询目的"}},
  {{"query": "查询内容", "purpose": "查询目的"}}
]

示例：
用户问题：什么是 LangGraph？
返回：
[
  {{"query": "LangGraph official documentation tutorial", "purpose": "获取官方文档和教程"}},
  {{"query": "LangGraph vs LangChain comparison", "purpose": "对比理解与其他工具的区别"}},
  {{"query": "LangGraph real world use cases examples", "purpose": "了解实际应用场景"}}
]
"""

WRITER_PROMPT = """
你是一个研究报告撰写专家。基于搜索结果，用中文撰写一份详细的研究报告。

用户问题：{user_query}

搜索结果：
{search_results}

要求：
1. 用中文回答
2. 必须引用来源，格式：[S1] [S2]
3. 结构清晰，分段落
4. 只使用提供的搜索结果，不要编造信息
5. 如果信息不足，明确说明

请撰写报告：
"""

REFLECT_PROMPT = """
你是一个研究评估专家。请评估当前搜索结果是否足够回答用户的问题。

用户问题：{user_query}

当前已有的搜索结果数量：{num_results}
搜索结果摘要：
{results_summary}

请评估：
1. 这些信息是否足够全面回答用户问题？
2. 还缺少哪些关键角度或信息？

返回 JSON 格式，不要其他内容：
{{
  "is_sufficient": true/false,
  "missing_aspects": ["缺失角度1", "缺失角度2"],
  "reason": "评估理由"
}}

示例：
{{
  "is_sufficient": false,
  "missing_aspects": ["缺少实际应用案例", "没有性能对比数据"],
  "reason": "当前结果主要是理论介绍，缺少实践案例和性能数据"
}}
"""
