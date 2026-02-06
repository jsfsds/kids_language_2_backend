"""
流式 JSON ai_message 字段提取器
用于从 ToolStrategy 的 tool_call_chunks 中实时提取 ai_message 字段内容

ToolStrategy 输出是一个 JSON 格式的 tool_call（如 {"ai_message": "Hello...", "words_used_id": [...], "ai_mood": "happy"}）
本模块用状态机追踪 JSON 解析状态，当检测到 ai_message 字段的字符串值时逐步提取新增字符。
"""
import logging

logger = logging.getLogger(__name__)


class StreamingAiMessageExtractor:
    """
    从 tool_call_chunks 的 args 增量字符串中实时提取 ai_message 字段的值。

    使用状态机追踪 JSON 解析过程：
    1. 累积 args 字符串
    2. 检测是否进入 "ai_message" 字段的字符串值
    3. 进入后，每次新增字符通过回调发送
    4. 检测到 ai_message 值结束（未转义的 "）时停止

    典型用法：
        extractor = StreamingAiMessageExtractor(on_token=callback)
        for chunk in stream:
            if chunk.tool_call_chunks:
                for tc in chunk.tool_call_chunks:
                    if tc.get("args"):
                        extractor.feed(tc["args"])
        # 流结束后可选：extractor.get_accumulated_message()
    """

    # 状态常量
    STATE_SEARCHING = "searching"           # 正在寻找 "ai_message" 键
    STATE_FOUND_KEY = "found_key"           # 找到了键，等待冒号和值的开头
    STATE_IN_VALUE = "in_value"             # 正在 ai_message 字符串值内
    STATE_DONE = "done"                     # ai_message 值已完成

    def __init__(self, on_token=None):
        """
        Args:
            on_token: 回调函数，每当提取到新的 ai_message 内容片段时调用
                      签名: on_token(text: str) -> None
        """
        self._buffer = ""          # 累积的全部 args 字符串
        self._state = self.STATE_SEARCHING
        self._message_buffer = ""  # 累积的 ai_message 内容
        self._on_token = on_token
        self._escape_next = False  # JSON 字符串中的转义标志
        self._prev_len = 0        # 上次处理到的 buffer 位置

    def feed(self, args_chunk: str):
        """
        喂入一段新的 tool_call args 字符串片段

        Args:
            args_chunk: 新的 JSON 片段
        """
        if self._state == self.STATE_DONE:
            return

        self._buffer += args_chunk
        self._process()

    def _process(self):
        """处理 buffer 中新增的部分"""
        buf = self._buffer
        i = self._prev_len

        while i < len(buf):
            char = buf[i]

            if self._state == self.STATE_SEARCHING:
                # 寻找 "ai_message" 键
                key_pattern = '"ai_message"'
                if buf[i:].startswith(key_pattern):
                    self._state = self.STATE_FOUND_KEY
                    i += len(key_pattern)
                    continue
                i += 1

            elif self._state == self.STATE_FOUND_KEY:
                # 寻找冒号后面的第一个双引号（值的开头）
                if char == '"':
                    self._state = self.STATE_IN_VALUE
                    self._escape_next = False
                    i += 1
                    continue
                i += 1

            elif self._state == self.STATE_IN_VALUE:
                if self._escape_next:
                    # 转义字符：将转义后的字符加入消息
                    actual_char = self._unescape(char)
                    self._message_buffer += actual_char
                    if self._on_token:
                        self._on_token(actual_char)
                    self._escape_next = False
                    i += 1
                elif char == '\\':
                    self._escape_next = True
                    i += 1
                elif char == '"':
                    # ai_message 值结束
                    self._state = self.STATE_DONE
                    i += 1
                    break
                else:
                    self._message_buffer += char
                    if self._on_token:
                        self._on_token(char)
                    i += 1

            else:
                break

        self._prev_len = i

    @staticmethod
    def _unescape(char: str) -> str:
        """处理 JSON 字符串转义"""
        escape_map = {
            'n': '\n',
            't': '\t',
            'r': '\r',
            '"': '"',
            '\\': '\\',
            '/': '/',
        }
        return escape_map.get(char, char)

    def get_accumulated_message(self) -> str:
        """获取已累积的完整 ai_message 内容"""
        return self._message_buffer

    @property
    def is_done(self) -> bool:
        """ai_message 字段是否已完整提取"""
        return self._state == self.STATE_DONE

    def reset(self):
        """重置提取器状态"""
        self._buffer = ""
        self._state = self.STATE_SEARCHING
        self._message_buffer = ""
        self._escape_next = False
        self._prev_len = 0
