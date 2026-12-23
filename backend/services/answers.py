"""Separate answer and reasoning across split JSON escapes and tags."""

import re

from pydantic_core import from_json


ANSWER_FORMAT = {
    "type": "object",
    "properties": {"answer": {"type": "string"}},
    "required": ["answer"],
    "additionalProperties": False,
}
_TAG = re.compile(r"</?(?:think|thinking|analysis|reasoning)\s*>", re.I)


class AnswerStream:
    def __init__(self, structured: bool, *, implicit: bool = True):
        self.structured = structured
        self.awaiting_boundary = implicit and not structured
        self.prefix = ""
        self.reasoning = ""
        self.raw = ""
        self.answer = ""

    def feed(self, content: str, done: bool, *, thinking: bool = False) -> str:
        # Qwen may start inside an implicit <think> block. Without a dedicated
        # Ollama thinking field, do not emit a prefix that could be reasoning.
        if self.awaiting_boundary and thinking:
            self.raw = ""
            self.awaiting_boundary = False
        self.raw += content
        if self.awaiting_boundary:
            marker = _TAG.search(self.raw)
            if not marker:
                if done:
                    raise ValueError("Deep Thinking returned no answer boundary")
                return ""
            start = marker.end() if marker[0].startswith("</") else marker.start()
            if marker[0].startswith("</"):
                self.prefix = self.raw[:marker.start()]
            self.raw = self.raw[start:]
            self.awaiting_boundary = False

        text = self.raw
        if self.structured:
            # Parse only complete characters. Never forward an undecoded frame.
            try:
                obj = from_json(text, allow_partial=False if done else "trailing-strings")
            except ValueError:
                if not done:
                    return ""
                raise
            if not isinstance(obj, dict) or set(obj) - {"answer"}:
                raise ValueError("Unexpected output fields")
            text = obj.get("answer", "")
            if not isinstance(text, str):
                raise ValueError("Unexpected answer type")

        # Ollama normally separates thinking. Suppress inline blocks as well.
        visible = []
        hidden = [self.prefix]
        depth = start = 0
        for tag in _TAG.finditer(text):
            (hidden if depth else visible).append(text[start:tag.start()])
            depth += -1 if tag[0].startswith("</") else 1
            if depth < 0:
                raise ValueError("Unexpected closing tag")
            start = tag.end()
        if depth and done:
            raise ValueError("Unfinished thinking block")
        tail = text[start:]
        # Never emit a split marker, even if generation stopped mid-tag.
        if "<" in tail:
            suffix = tail[tail.rindex("<"):]
            if (not done or len(suffix) >= 3) and any(
                tag.startswith(suffix.lower().rstrip()) for tag in (
                    "<think>", "</think>", "<thinking>", "</thinking>",
                    "<analysis>", "</analysis>", "<reasoning>", "</reasoning>",
                )
            ):
                tail = tail[:-len(suffix)]
        (hidden if depth else visible).append(tail)
        self.reasoning = "".join(hidden)

        answer = "".join(visible)
        if not answer.startswith(self.answer):
            # Partial Unicode escapes can temporarily shorten the parsed string.
            if not done and self.answer.startswith(answer):
                return ""
            raise ValueError("Inconsistent answer")
        delta = answer[len(self.answer):]
        self.answer = answer
        return delta
