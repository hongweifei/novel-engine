"""引擎异常体系。错误在发生位置抛出，由接入层决定如何呈现。"""

from __future__ import annotations

from typing import Any


class NovelEngineError(Exception):
    """引擎基础异常。"""


class ModelError(NovelEngineError):
    """模型请求失败、响应缺少内容或能力不足。"""


class ConfigError(NovelEngineError):
    """配置缺失、格式错误或引用失效。"""


class ConfigStackError(ConfigError):
    """配置堆叠声明或合并失败。"""


class ConditionError(NovelEngineError):
    """条件表达式解析失败或求值失败。"""


class BlackboardError(NovelEngineError):
    """黑板路径非法或类型不匹配。"""


class GoalError(NovelEngineError):
    """目标激活、仲裁或生命周期处理失败。"""


class NeedError(NovelEngineError):
    """需求衰减、满足或阈值处理失败。"""


class MemoryError(NovelEngineError):
    """记忆匹配、衰减或共享失败。"""


class DecisionError(NovelEngineError):
    """行为树没有产出动作。"""


class DecisionPending(NovelEngineError):
    """行为树遇到交互式决策点，等待用户选择。"""

    def __init__(self, choices: list[dict[str, Any]], prompt: str = "") -> None:
        super().__init__("等待用户选择")
        self.choices = choices
        self.prompt = prompt


class TemplateError(NovelEngineError):
    """模板缺失、变量解析失败或条件不满足。"""


class StyleError(NovelEngineError):
    """风格配置或风格过滤失败。"""


class ConsistencyError(NovelEngineError):
    """一致性检查发现阻塞性矛盾。"""


class WorldError(NovelEngineError):
    """地图、时间、事件或传闻处理失败。"""


class ProjectError(NovelEngineError):
    """书稿存储读写失败。"""


class EngineStateError(NovelEngineError):
    """引擎当前状态不允许该操作。"""
