"""
可运行的测试示例（不依赖外部包）
演示测试逻辑的正确性
"""
import asyncio
import json


# ========== Mock 实现 ==========

class MockChatAnthropic:
    """Mock LLM"""
    def __init__(self, model=None):
        self.model = model
        self.last_prompt = None

    async def ainvoke(self, prompt):
        self.last_prompt = prompt
        mock_response = type('obj', (object,), {
            'content': f"# Mock Report\n\nBased on the query, here is the result."
        })()
        return mock_response


class MockConfig:
    MODEL_NAME = "test-model"


def mock_current_date_iso():
    return "2024-08-20"


# ========== 被测代码（简化版） ==========

async def write(state: dict, llm_class=MockChatAnthropic) -> dict:
    """写作节点（简化版用于测试）"""
    llm = llm_class(model=MockConfig.MODEL_NAME)

    # 格式化搜索结果
    formatted_results = ""
    for result in state['search_results']:
        source_kind = "一手优先域名候选" if result.get("is_official") else "其他来源"
        formatted_results += f"""
[{result['source_id']}] {result['title']}
URL: {result['url']}
来源属性: {source_kind}
内容: {result['content']}

"""

    specialist_reports = state.get("specialist_reports", [])
    if specialist_reports:
        # Agentic prompt
        research_coverage = [
            {
                "agent_name": report.get("agent_name", ""),
                "objective": report.get("objective", ""),
            }
            for report in specialist_reports
        ]
        prompt = f"""
Agentic Writer Prompt
User Query: {state['user_query']}
Search Results: {formatted_results}
Synthesis Requirements: {json.dumps(state.get("synthesis_requirements", []))}
Research Coverage: {json.dumps(research_coverage)}
"""
    else:
        # Simple prompt
        prompt = f"""
Simple Writer Prompt
User Query: {state['user_query']}
Search Results: {formatted_results}
"""

    response = await llm.ainvoke(prompt)
    return {"draft_report": response.content, "_last_prompt": prompt}


# ========== 测试 ==========

async def test_write_with_specialists():
    """测试有专家报告时使用 agentic prompt"""
    state = {
        "user_query": "Test question?",
        "search_results": [
            {
                "source_id": "S1",
                "title": "Test Source",
                "url": "https://example.com",
                "content": "Test content",
                "is_official": False,
            }
        ],
        "specialist_reports": [
            {
                "agent_name": "specialist_1",
                "objective": "Research task",
            }
        ],
        "synthesis_requirements": ["Synthesize findings"],
    }

    result = await write(state)

    # 验证
    assert "draft_report" in result
    assert "Agentic Writer Prompt" in result["_last_prompt"]
    assert "Synthesis Requirements" in result["_last_prompt"]
    assert "specialist_1" in result["_last_prompt"]
    print("✓ test_write_with_specialists 通过")


async def test_write_without_specialists():
    """测试没有专家报告时使用简单 prompt"""
    state = {
        "user_query": "Test question?",
        "search_results": [
            {
                "source_id": "S1",
                "title": "Test Source",
                "url": "https://example.com",
                "content": "Test content",
                "is_official": False,
            }
        ],
        "specialist_reports": [],
    }

    result = await write(state)

    # 验证
    assert "draft_report" in result
    assert "Simple Writer Prompt" in result["_last_prompt"]
    assert "Synthesis Requirements" not in result["_last_prompt"]
    print("✓ test_write_without_specialists 通过")


async def test_write_formats_search_results():
    """测试搜索结果格式化"""
    state = {
        "user_query": "Test?",
        "search_results": [
            {
                "source_id": "S1",
                "title": "Official Source",
                "url": "https://official.gov",
                "content": "Official content",
                "is_official": True,
            },
            {
                "source_id": "S2",
                "title": "Blog Source",
                "url": "https://blog.com",
                "content": "Blog content",
                "is_official": False,
            },
        ],
        "specialist_reports": [],
    }

    result = await write(state)

    prompt = result["_last_prompt"]
    # 验证包含来源信息
    assert "[S1]" in prompt
    assert "Official Source" in prompt
    assert "一手优先域名候选" in prompt
    assert "[S2]" in prompt
    assert "其他来源" in prompt
    print("✓ test_write_formats_search_results 通过")


async def main():
    print("运行 write 节点测试...\n")
    await test_write_with_specialists()
    await test_write_without_specialists()
    await test_write_formats_search_results()
    print("\n✅ 所有测试通过")


if __name__ == "__main__":
    asyncio.run(main())
