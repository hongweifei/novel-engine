"""表达层公开接口。"""

from novel_engine.expression.consistency import ConsistencyChecker
from novel_engine.expression.dialogue import DialogueManager
from novel_engine.expression.layer import ExpressionLayer
from novel_engine.expression.lexicon import LexiconRegistry
from novel_engine.expression.narration import Narrator
from novel_engine.expression.style import StyleContext, StyleFilter
from novel_engine.expression.templates import TemplateContext, TemplateRegistry
from novel_engine.expression.weaver import Weaver

__all__ = [
    "ConsistencyChecker",
    "DialogueManager",
    "ExpressionLayer",
    "LexiconRegistry",
    "Narrator",
    "StyleContext",
    "StyleFilter",
    "TemplateContext",
    "TemplateRegistry",
    "Weaver",
]
