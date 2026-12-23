"""Local model allowlist and deterministic, multilingual intent selection."""
import re
from dataclasses import dataclass

from ..schemas import ChatRequest


@dataclass(frozen=True)
class Model:
    name: str
    role: str
    thinking: str = "off"


CODER = Model("qwen2.5-coder:7b", "coding")
REASONER = Model("deepseek-r1:7b", "reasoning", "always")
EMBEDDER = Model("nomic-embed-text:latest", "embedding")


def registry(default: str) -> tuple[Model, ...]:
    # Only the custom Bodhastra template uses the optional thinking switch.
    return (Model(default, "general", "optional" if default == "bodhastra:4b" else "off"),
            CODER, REASONER, EMBEDDER)


_CODE = re.compile(
    r"\b(?:debug(?:ging)?|programming|coding|refactor(?:ing)?|traceback|syntaxerror|"
    r"typeerror|runtimeerror|stack trace|compiler|unit tests?|pull request|regex|sql|"
    r"html|css|javascript|typescript|react(?:\.js)? (?:app|component|hook)|node\.?js|"
    r"fastapi|django|rest(?:ful)? api|api endpoint|python|java|golang|rust code|pseudocode|"
    r"source code|code (?:review|snippet|likh\w*|bana\w*|karo|samjha\w*|mein|me)|"
    r"bug (?:fix|theek|in)|(?:my|this|the|some) code|(?:program|script) (?:to|that|likh\w*)|"
    r"(?:write|fix|explain|review|optimize|generate|implement|build|create) "
    r"(?:(?:this|a|an|the|my|some|simple|new) ){0,3}"
    r"(?:code|function|script|algorithm|api|bug|program|website|app))\b|"
    r"\b(?:def|function) \w+\(|\bc(?:\+\+|#)|\x60{3}\w+|"
    r"पायथन|पाइथन|प्रोग्राम|कोडिंग|डीबग|डिबग|बग ठीक|कोड (?:लिख|बना|समझा|ठीक|में|दो)|"
    r"एपीआई|जावास्क्रिप्ट|फंक्शन"
)
_MATH = re.compile(
    r"\b(?:reasoning|logic(?:al)? (?:puzzle|problem|deduction)|puzzle|riddle|"
    r"prove|proof by|theorem|math(?:s|ematics|ematical)?|algebra|calculus|"
    r"equations?|integrate|integral|differentiate|derivative|probability|"
    r"factorial|quadratic|solve for|ganit|samikaran|paheli|tarkik|pramaan)\b|"
    r"\d\s*[+*^×÷=]\s*[\d(]|\d\s+[-/]\s*\d|[∫√∑]|"
    r"(?:solve|calculate|हल|सुलझा).{0,80}(?:[=^]|\d[-/]\d)|"
    r"गणित|समीकरण|पहेली|तार्किक|तर्कशक्ति|प्रायिकता|प्रमेय|सिद्ध कर|साबित कर|समाकल|अवकल"
)
_FOLLOW_UP = re.compile(
    r"^(?:continue|go on|why|what about|try again|explain (?:it|that|this)|"
    r"(?:fix|change|optimize|improve|rewrite|simplify|expand|shorten) (?:it|that|this)|"
    r"add (?:tests|comments)|aur batao|aage|isko|ise|samjhao|आगे|इसे|इसको|और बताओ)(?:\s|[.?!।]|$)"
)


def intent(text: str) -> str:
    text = " ".join(text.casefold().split())
    if _CODE.search(text):
        return "coding"
    if _MATH.search(text):
        return "reasoning"
    if _FOLLOW_UP.match(text):
        return "follow_up"
    return "general"


def select(chat: ChatRequest, default: str) -> Model:
    general, coder, reasoner, _ = registry(default)
    choices = (general, coder, reasoner)
    if chat.model != "auto":
        for model in choices:
            if chat.model == model.name:
                return model
        raise ValueError("Unknown chat model")
    role = intent(chat.messages[-1].content)
    if role == "follow_up" and len(chat.messages) >= 3:
        for model in choices:
            if model.name == chat.previous_model:
                return model
        for message in reversed(chat.messages[:-1]):
            if message.role == "user":
                role = intent(message.content)
                if role != "follow_up":
                    break
    return next((m for m in choices if m.role == role), general)
