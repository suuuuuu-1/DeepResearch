"""增强结构化输出解析的稳定性。"""

from typing import TypeVar

from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.messages import BaseMessage
from langchain_core.output_parsers import PydanticOutputParser
from pydantic import BaseModel


StructuredModel = TypeVar("StructuredModel", bound=BaseModel)


def _message_text(message: BaseMessage | None) -> str:
    """从字符串或 Anthropic content blocks 中提取文本。"""
    if message is None:
        return ""
    if isinstance(message.content, str):
        return message.content
    return "\n".join(
        block.get("text", "")
        for block in message.content
        if isinstance(block, dict) and block.get("type") == "text"
    )


async def invoke_structured(
    llm: BaseChatModel,
    prompt: str,
    schema: type[StructuredModel],
) -> StructuredModel:
    """调用结构化输出，并在标准解析为空时尝试文本JSON降级。"""
    parser = PydanticOutputParser(pydantic_object=schema)
    result = await llm.with_structured_output(
        schema,
        include_raw=True,
    ).ainvoke(prompt)

    parsed = result.get("parsed")
    if isinstance(parsed, schema):
        return parsed

    # 某些异常响应可能没有生成可解析的 tool call，但普通文本中仍包含 JSON。
    raw = result.get("raw")
    raw_text = _message_text(raw)
    if raw_text:
        try:
            return parser.parse(raw_text)
        except Exception:
            pass

    # 最后使用普通消息调用，避免单次结构化输出异常直接中断工作流。
    fallback_prompt = (
        f"{prompt.rstrip()}\n\n"
        "严格只返回一个符合以下 JSON Schema 的 JSON 对象，不要使用 Markdown 代码块，"
        "不要添加解释：\n"
        f"{parser.get_format_instructions()}"
    )
    fallback_response = await llm.ainvoke(fallback_prompt)
    try:
        return parser.parse(_message_text(fallback_response))
    except Exception as exc:
        parsing_error = result.get("parsing_error")
        detail = f"；工具调用解析错误：{parsing_error}" if parsing_error else ""
        raise RuntimeError(f"模型未返回有效的 {schema.__name__} 结构化数据{detail}") from exc
