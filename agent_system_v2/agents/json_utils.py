"""
共享 JSON 清理和解析工具
用于处理非 OpenAI 模型（如智谱、Minimax）返回的非标准 JSON 输出

常见问题：
- 模型返回 markdown 包裹的 JSON（```json ... ```）
- 模型输出 <think> 推理标签
- 模型输出多余的前后文本
"""
import json
import logging
import re
from typing import TypeVar

from pydantic import BaseModel

logger = logging.getLogger(__name__)

T = TypeVar("T", bound=BaseModel)


def clean_and_parse_json(raw_text: str, schema: type[T]) -> T:
    """
    清理模型原始输出并解析为 Pydantic 模型

    处理步骤：
    1. 剥离 <think>...</think> 标签
    2. 剥离 markdown 代码块包裹 (```json ... ```)
    3. 提取第一个 JSON 对象/数组
    4. json.loads() 解析
    5. Pydantic model_validate() 验证

    Args:
        raw_text: 模型返回的原始文本
        schema: 目标 Pydantic BaseModel 类

    Returns:
        解析后的 Pydantic 模型实例

    Raises:
        ValueError: 无法从文本中提取有效 JSON
    """
    if not raw_text or not raw_text.strip():
        raise ValueError("模型返回空文本")

    cleaned = raw_text

    # Step 1: 剥离 <think>...</think> 标签（Minimax 等模型的推理输出）
    cleaned = re.sub(r"<think>.*?</think>", "", cleaned, flags=re.DOTALL)

    # Step 2: 剥离 markdown 代码块包裹
    # 匹配 ```json ... ``` 或 ``` ... ```
    md_match = re.search(r"```(?:json)?\s*\n?(.*?)\n?\s*```", cleaned, re.DOTALL)
    if md_match:
        cleaned = md_match.group(1)

    # Step 3: 尝试提取第一个 JSON 对象或数组
    cleaned = cleaned.strip()

    # 尝试直接解析
    try:
        data = json.loads(cleaned)
        return schema.model_validate(data)
    except (json.JSONDecodeError, Exception):
        pass

    # 尝试提取 { ... } 或 [ ... ]
    json_text = _extract_json_block(cleaned)
    if json_text:
        try:
            data = json.loads(json_text)
            return schema.model_validate(data)
        except (json.JSONDecodeError, Exception) as e:
            logger.warning(f"提取的 JSON 块解析失败: {e}")

    raise ValueError(
        f"无法从模型输出中解析有效 JSON。"
        f"原始文本前 200 字符: {raw_text[:200]}"
    )


def _extract_json_block(text: str) -> str | None:
    """
    从文本中提取第一个完整的 JSON 对象或数组

    通过计数大括号/方括号的嵌套深度来定位完整的 JSON 块
    """
    start = -1
    open_char = None
    close_char = None

    for i, ch in enumerate(text):
        if ch == '{':
            start = i
            open_char = '{'
            close_char = '}'
            break
        elif ch == '[':
            start = i
            open_char = '['
            close_char = ']'
            break

    if start == -1:
        return None

    depth = 0
    in_string = False
    escape_next = False

    for i in range(start, len(text)):
        ch = text[i]

        if escape_next:
            escape_next = False
            continue

        if ch == '\\' and in_string:
            escape_next = True
            continue

        if ch == '"' and not escape_next:
            in_string = not in_string
            continue

        if in_string:
            continue

        if ch == open_char:
            depth += 1
        elif ch == close_char:
            depth -= 1
            if depth == 0:
                return text[start:i + 1]

    return None
