from __future__ import annotations

from novel_engine.config.repository import ConfigRepository
from novel_engine.core.models import Chapter
from novel_engine.market.beats import BeatLedger
from novel_engine.market.contract import ChapterContract
from novel_engine.market.evaluator import MarketEvaluator
from novel_engine.market.growth import GrowthLedger
from novel_engine.market.recipe import GenreRecipe, RecipeBeats, RecipeContract, RecipeMarket, RecipePace
from novel_engine.orchestration.engine import Engine
from novel_engine.tuning.schemas import TuningConfig


def _chapter(text: str, categories: list[str]) -> Chapter:
    actions = [
        {"action_id": f"a{index}", "category": category, "scene": {"scene_id": "s1"}}
        for index, category in enumerate(categories)
    ]
    return Chapter(
        number=1,
        title="测试",
        text=text,
        word_count=len(text),
        phase="setup",
        arc="",
        intensity=0.5,
        actions=actions,
    )


def test_recipes_load() -> None:
    repository = ConfigRepository()
    for stack_id in ("noir", "infinite", "urban"):
        recipe = repository.load_stack(stack_id).recipe
        assert recipe.id == stack_id
        assert recipe.pace.words >= 600
    assert repository.load_stack("urban").recipe.market.growth is True
    assert repository.load_stack("noir").recipe.market.growth is False


def test_contract_requires_hooks() -> None:
    contract = ChapterContract(
        TuningConfig().market,
        GenreRecipe(
            pace=RecipePace(words=600, min_words_ratio=0.3),
            contract=RecipeContract(min_scenes=1),
        ),
    )
    result = contract.check(_chapter("他走进房间，坐下。", ["investigation"]))
    assert result.opening is False
    assert result.closing is False
    assert result.mid_beats == 0
    assert "opening_hook_missing" in result.violations
    assert "closing_hook_missing" in result.violations
    assert "mid_beats_insufficient" in result.violations


def test_contract_accepts_structured_chapter() -> None:
    contract = ChapterContract(
        TuningConfig().market,
        GenreRecipe(
            pace=RecipePace(words=600, min_words_ratio=0.3),
            contract=RecipeContract(min_scenes=1),
        ),
    )
    text = "门是从里面反锁的，钥匙为什么在死者手里？" + "他查了一遍。" * 40 + "门外传来脚步声，和他的一模一样……"
    result = contract.check(_chapter(text, ["investigation", "dialogue", "combat"]))
    assert result.opening is True
    assert result.closing is True
    assert result.mid_beats == 2
    assert result.ok


def test_contract_uses_structural_flags(engine: Engine) -> None:
    contract = ChapterContract(engine.tuning.market, engine.bundle.recipe)
    chapter = _chapter("普通开头。" + "普通正文。" * 40 + "普通结尾。", ["investigation", "dialogue"])
    chapter.market = {"opening_hook": True, "closing_hook": True}
    result = contract.check(chapter)
    assert result.opening is True
    assert result.closing is True


def test_beat_ledger_forces_release(engine: Engine) -> None:
    recipe = GenreRecipe(beats=RecipeBeats(release_every=2))
    ledger = BeatLedger(engine.blackboard, recipe)
    assert ledger.should_force_release(1) is True
    ledger.record(1, True)
    assert ledger.should_force_release(2) is False
    assert ledger.released_in(1) is True
    ledger.record(2, False)
    assert ledger.should_force_release(3) is True


def test_growth_requires_cost(engine: Engine) -> None:
    assert engine.blackboard is not None
    recipe = GenreRecipe(market=RecipeMarket(growth=True))
    ledger = GrowthLedger(engine.blackboard, recipe, TuningConfig().market)
    engine.blackboard.set("characters.lin_mo.persistent.level", 1)
    ledger.begin(1, "lin_mo")
    engine.blackboard.set("characters.lin_mo.persistent.level", 2)
    result = ledger.settle(1, "lin_mo")
    assert result.gained is True
    assert result.paid is False
    assert "growth_without_cost" in result.violations

    engine.blackboard.set("characters.lin_mo.persistent.level", 2)
    ledger.begin(2, "lin_mo")
    engine.blackboard.set("characters.lin_mo.persistent.level", 3)
    engine.blackboard.set("characters.lin_mo.current.hp", 50)
    paid = ledger.settle(2, "lin_mo")
    assert paid.gained is True
    assert paid.paid is True
    assert paid.violations == []


def test_market_evaluator_scores(engine: Engine) -> None:
    evaluator = MarketEvaluator(engine.bundle, engine.bundle.recipe, engine.tuning, engine.blackboard)
    text = (
        "门是从里面反锁的，钥匙为什么在死者手里？"
        + "林墨在第三码头查了一遍。" * 60
        + "门外传来脚步声，和他的一模一样……"
    )
    chapter = _chapter(text, ["investigation", "dialogue", "combat", "investigation"])
    result = evaluator.evaluate(chapter, "lin_mo")
    assert 0 <= result.scores["retention"]["value"] <= 100
    assert 0 <= result.scores["market_fit"]["value"] <= 100
    assert result.metrics["opening_hook"] == 1.0
    assert result.metrics["closing_hook"] == 1.0
    assert result.metrics["scenes"] == 1.0


def test_urban_stack_loads() -> None:
    bundle = ConfigRepository().load_stack("urban")
    assert bundle.meta.protagonist == "chen_mo"
    assert bundle.recipe.market.growth is True
    assert "check_panel" in bundle.actions
    assert bundle.trees["chen_mo_bt"].default_root == "root_task"
    assert bundle.lexicon["place_props:apartment"]


def test_level_advances_once_per_chapter() -> None:
    from novel_engine.config.repository import ConfigRepository
    from novel_engine.core.blackboard import Blackboard
    from novel_engine.decision.power import create_power_system
    from novel_engine.orchestration.state import build_initial_state

    bundle = ConfigRepository().load_stack("urban")
    board = Blackboard(build_initial_state(bundle))
    power = create_power_system(board, bundle.world.power_system.model_dump())
    board.set("current_chapter", 1)
    board.set("characters.chen_mo.persistent.exp", 500)
    assert power.check_advancement("chen_mo") == ["执行者"]
    assert power.check_advancement("chen_mo") == []
    board.set("current_chapter", 2)
    assert power.check_advancement("chen_mo") == ["猎手"]


def test_feedback_source_reads_jsonl(tmp_path) -> None:
    from novel_engine.market.feedback import JsonlFeedbackSource

    path = tmp_path / "feedback.jsonl"
    path.write_text(
        '{"chapter": 2, "retention": 71, "market_fit": 64, "source": "platform"}\n',
        encoding="utf-8",
    )
    entry = JsonlFeedbackSource(path).get(2)
    assert entry is not None
    assert entry.retention == 71
    assert entry.market_fit == 64
    assert entry.source == "platform"
    assert JsonlFeedbackSource(path).get(3) is None


def test_market_evaluator_blends_feedback(engine: Engine) -> None:
    from novel_engine.market.feedback import FeedbackEntry
    from novel_engine.tuning.schemas import MarketTuning

    class FixedFeedback:
        def get(self, chapter: int):
            return FeedbackEntry(chapter=chapter, retention=10, market_fit=20)

    tuning = TuningConfig(market=MarketTuning(feedback_weight=1.0))
    evaluator = MarketEvaluator(
        engine.bundle,
        engine.bundle.recipe,
        tuning,
        engine.blackboard,
        engine._growth,
        FixedFeedback(),
    )
    chapter = _chapter(
        "门是从里面反锁的，钥匙为什么在死者手里？" + "林墨查了一遍。" * 60 + "门外传来脚步声……",
        ["investigation", "dialogue"],
    )
    result = evaluator.evaluate(chapter, "lin_mo")
    assert result.scores["retention"]["value"] == 10
    assert result.scores["market_fit"]["value"] == 20
    assert result.metrics["feedback"] == 1.0


def test_write_feedback_filters_invalid_rows(tmp_path) -> None:
    from novel_engine.market.feedback import JsonlFeedbackSource, write_feedback

    path = tmp_path / "feedback.jsonl"
    count = write_feedback(
        path,
        [
            {"chapter": "1", "retention": "70", "market_fit": "60", "source": "platform"},
            {"chapter": 0, "retention": 70, "market_fit": 60},
            {"chapter": 2, "retention": 120, "market_fit": 60},
            {"chapter": 3, "retention": 70},
        ],
    )
    assert count == 1
    entry = JsonlFeedbackSource(path).get(1)
    assert entry is not None
    assert entry.retention == 70
    assert entry.source == "platform"


def test_growth_curve_flags_ahead(engine: Engine) -> None:
    recipe = GenreRecipe(market=RecipeMarket(growth=True))
    ledger = GrowthLedger(engine.blackboard, recipe, TuningConfig().market)
    engine.blackboard.set("characters.lin_mo.persistent.level", 4)
    ledger.begin(1, "lin_mo")
    result = ledger.settle(1, "lin_mo")
    assert "growth_ahead" in result.violations
    assert result.level_gap > 1


def test_growth_curve_flags_behind(engine: Engine) -> None:
    recipe = GenreRecipe(market=RecipeMarket(growth=True))
    ledger = GrowthLedger(engine.blackboard, recipe, TuningConfig().market)
    engine.blackboard.set("characters.lin_mo.persistent.level", 1)
    ledger.begin(5, "lin_mo")
    result = ledger.settle(5, "lin_mo")
    assert "growth_behind" in result.violations
    assert result.level_gap < -1
