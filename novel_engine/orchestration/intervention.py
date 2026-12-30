"""人工干预：把一句自然语言指令匹配到配置里的动作。"""

from __future__ import annotations

from novel_engine.config.repository import ConfigBundle


def match_intervention(bundle: ConfigBundle, text: str) -> str | None:
    best: tuple[int, str] | None = None
    for action_id, profile in bundle.actions.items():
        keywords = list(profile.intervention_keywords)
        if profile.label:
            keywords.append(profile.label)
        keywords.extend(profile.tags)
        keywords.append(profile.category)
        score = sum(1 for keyword in keywords if keyword and keyword in text)
        if score and (best is None or score > best[0]):
            best = (score, action_id)
    return best[1] if best else None
