from __future__ import annotations

import base64
import json
from pathlib import Path

import httpx
import pytest

from novel_engine.config.repository import ConfigRepository
from novel_engine.config.schemas import LLMConfig
from novel_engine.expression.llm_renderer import LLMResponseError
from novel_engine.visual.assets import Asset, AssetLibrary
from novel_engine.visual.generator import ImageGenerator, ImageResponseError, request_image
from novel_engine.visual.prompts import chapter_prompt, cover_prompt, scene_prompt

PNG = base64.b64encode(b"\x89PNG fake").decode("ascii")


def _bundle(tmp_path: Path):
    repository = ConfigRepository(Path(__file__).resolve().parent / "test_content" / "content" / "stacks")
    bundle = repository.load_stack("noir")
    bundle.visual.enabled = True
    return bundle


def _config() -> LLMConfig:
    return LLMConfig(
        models=[
            {
                "id": "art",
                "base_url": "http://example.test/v1",
                "model": "image-model",
                "api_key_env": "ART_KEY",
                "output_modalities": ["image"],
            }
        ],
        active_model="art",
        tasks={"cover": "art", "chapter": "art", "scene": "art"},
    )


def _capture(payload: dict, seen: list[dict]) -> httpx.MockTransport:
    def handler(request: httpx.Request) -> httpx.Response:
        seen.append({"url": str(request.url), "body": json.loads(request.content.decode("utf-8"))})
        return httpx.Response(200, json=payload)

    return httpx.MockTransport(handler)


def test_cover_prompt_uses_configured_template(tmp_path: Path) -> None:
    bundle = _bundle(tmp_path)
    style = bundle.style("noir_cold")
    prompt = cover_prompt(bundle, style, "第三码头")
    assert "黑色侦探" in prompt
    assert "《第三码头》" in prompt
    assert "电影剧照质感" in prompt


def test_chapter_prompt_has_chapter_and_location(tmp_path: Path) -> None:
    bundle = _bundle(tmp_path)
    prompt = chapter_prompt(bundle, bundle.style("noir_cold"), 3, "弧线", "发展期", "第三码头", "压抑")
    assert "第 3 章" in prompt
    assert "第三码头" in prompt
    assert "压抑" in prompt


def test_scene_prompt_has_participants(tmp_path: Path) -> None:
    bundle = _bundle(tmp_path)
    prompt = scene_prompt(
        bundle,
        bundle.style("noir_cold"),
        {"location": "醉生酒馆", "goal": "套出仓库钥匙", "participants": ["林墨", "老周"]},
        "紧张",
    )
    assert "醉生酒馆" in prompt
    assert "套出仓库钥匙" in prompt
    assert "林墨、老周" in prompt


def test_missing_template_fails(tmp_path: Path) -> None:
    bundle = _bundle(tmp_path)
    bundle.visual.templates.pop("cover")
    with pytest.raises(KeyError, match="配图模板"):
        cover_prompt(bundle, bundle.style("noir_cold"), "第三码头")


def test_request_image_reads_base64() -> None:
    seen: list[dict] = []
    model = _config().get_model()
    client = httpx.Client(transport=_capture({"data": [{"b64_json": PNG}]}, seen))
    data, suffix = request_image(client, model, "提示词", "1024x1536")
    assert data == b"\x89PNG fake"
    assert suffix == ".png"
    assert seen[0]["url"].endswith("/images/generations")
    assert seen[0]["body"]["size"] == "1024x1536"
    assert seen[0]["body"]["n"] == 1


def test_request_image_reads_url() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith("/images/generations"):
            return httpx.Response(200, json={"data": [{"url": "http://example.test/image.png"}]})
        return httpx.Response(200, content=b"image-bytes", headers={"content-type": "image/png"})

    client = httpx.Client(transport=httpx.MockTransport(handler))
    data, suffix = request_image(client, _config().get_model(), "提示词", "1024x1536")
    assert data == b"image-bytes"
    assert suffix == ".png"


def test_request_image_reports_missing_image() -> None:
    client = httpx.Client(transport=_capture({"data": []}, []))
    with pytest.raises(ImageResponseError, match="缺少图像"):
        request_image(client, _config().get_model(), "提示词", "")


def test_generator_caches_and_stores(tmp_path: Path) -> None:
    seen: list[dict] = []
    library = AssetLibrary(tmp_path / "assets")
    generator = ImageGenerator(
        _config(),
        _bundle(tmp_path).visual,
        library,
        client=httpx.Client(transport=_capture({"data": [{"b64_json": PNG}]}, seen)),
        cache_dir=tmp_path / "cache",
    )
    first = generator.generate("cover", "提示词", chapter=1)
    second = generator.generate("cover", "提示词", chapter=1)
    assert first.asset_id == second.asset_id
    assert len(seen) == 1
    assert (library.root / first.file).read_bytes() == b"\x89PNG fake"
    assert library.find(first.asset_id) is not None


def test_generator_requires_image_model(tmp_path: Path) -> None:
    config = LLMConfig(models=[{"id": "a", "model": "x"}], active_model="a")
    library = AssetLibrary(tmp_path / "assets")
    generator = ImageGenerator(config, _bundle(tmp_path).visual, library, client=httpx.Client())
    with pytest.raises(LLMResponseError, match="不支持图像输出"):
        generator.generate("cover", "提示词")


def test_library_round_trip(tmp_path: Path) -> None:
    library = AssetLibrary(tmp_path)
    library.add(
        Asset(
            asset_id="abc",
            task="chapter",
            prompt="p",
            model="m",
            provider="p",
            size="1536x864",
            file="abc.png",
            created_at="2026-12-31T00:00:00+00:00",
            chapter=2,
        )
    )
    reloaded = AssetLibrary.load(tmp_path)
    assert [item.asset_id for item in reloaded.query(chapter=2)] == ["abc"]
    assert reloaded.query(task="scene") == []


def test_asset_request_schema_rejects_unknown_task() -> None:
    from pydantic import ValidationError

    from novel_engine.access.schemas import AssetRequest

    with pytest.raises(ValidationError):
        AssetRequest(task="poster")


def test_prompts_fill_empty_values_from_config(tmp_path: Path) -> None:
    bundle = _bundle(tmp_path)
    style = bundle.style("noir_cold")
    assert "未定卷" in chapter_prompt(bundle, style, 1, "", "", "", "")
    assert "室内" in scene_prompt(bundle, style, {}, "")
    assert "未定书名" in cover_prompt(bundle, style, "")


def test_unknown_placeholder_fails(tmp_path: Path) -> None:
    bundle = _bundle(tmp_path)
    bundle.visual.templates["cover"] = "{genre} {missing}"
    with pytest.raises(KeyError):
        cover_prompt(bundle, bundle.style("noir_cold"), "第三码头")


def _tagged(tmp_path: Path):
    bundle = _bundle(tmp_path)
    bundle.visual.prompting = "tags"
    bundle.visual.tagging = bundle.visual.tagging.__class__(
        prefix=["masterpiece"],
        suffix=["highly detailed"],
        mapping={
            "genre": {"黑色侦探 · 第三码头": ["noir", "hardboiled"]},
            "location": {"第三码头": ["dock", "night", "rain"]},
            "mood": {"平静": ["calm"]},
            "phase": {"铺陈": ["quiet", "establishing"]},
        },
        task_tags={"cover": ["book cover"]},
    )
    return bundle


def test_tags_prompt_joins_mapped_tags(tmp_path: Path) -> None:
    bundle = _tagged(tmp_path)
    style = bundle.style("noir_cold")
    assert cover_prompt(bundle, style, "第三码头") == "masterpiece, book cover, noir, hardboiled, highly detailed"
    assert (
        chapter_prompt(bundle, style, 1, "", "", "第三码头", "平静")
        == "masterpiece, noir, hardboiled, dock, night, rain, calm, highly detailed"
    )


def test_tags_prompt_ignores_natural_templates(tmp_path: Path) -> None:
    bundle = _tagged(tmp_path)
    bundle.visual.templates["cover"] = "这句不会出现"
    assert "这句不会出现" not in cover_prompt(bundle, bundle.style("noir_cold"), "第三码头")


def test_tags_prompt_uses_fallback(tmp_path: Path) -> None:
    bundle = _tagged(tmp_path)
    bundle.visual.tagging.fallback["location"] = ["indoor"]
    prompt = chapter_prompt(bundle, bundle.style("noir_cold"), 1, "", "", "未知码头", "平静")
    assert "indoor" in prompt
    assert "dock" not in prompt


def test_tags_prompt_fails_on_unmapped_value(tmp_path: Path) -> None:
    bundle = _tagged(tmp_path)
    with pytest.raises(KeyError, match="标签词表缺少"):
        chapter_prompt(bundle, bundle.style("noir_cold"), 1, "", "", "未知地点", "平静")


def test_tags_prompt_dedupes(tmp_path: Path) -> None:
    bundle = _tagged(tmp_path)
    bundle.visual.tagging.suffix = ["noir"]
    assert cover_prompt(bundle, bundle.style("noir_cold"), "第三码头").count("noir") == 1


def test_tag_sources_reject_unknown() -> None:
    from pydantic import ValidationError

    from novel_engine.config.schemas import TaggingConfig

    with pytest.raises(ValidationError, match="标签来源不受支持"):
        TaggingConfig(sources=["weather"])


def test_validate_requires_tag_mapping(tmp_path: Path) -> None:
    from novel_engine.config.validate import validate_bundle

    bundle = _tagged(tmp_path)
    bundle.visual.tagging.mapping = {}
    bundle.visual.tagging.fallback = {}
    report = validate_bundle(bundle)
    assert any(item.code == "tag_mapping_missing" for item in report.issues)


def test_validate_accepts_complete_tag_mapping(tmp_path: Path) -> None:
    from novel_engine.config.validate import validate_bundle

    bundle = _tagged(tmp_path)
    report = validate_bundle(bundle)
    assert not any(item.code == "tag_mapping_missing" for item in report.issues)


def test_assist_rewrites_prompt_and_caches(tmp_path: Path) -> None:
    from novel_engine.config.schemas import LLMConfig
    from novel_engine.visual.assist import PromptAssist

    seen: list[dict] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(json.loads(request.content.decode("utf-8")))
        return httpx.Response(200, json={"choices": [{"message": {"content": "noir, dock, night"}}]})

    class Clients:
        def get(self, base_url: str, timeout: float) -> httpx.Client:
            return httpx.Client(transport=httpx.MockTransport(handler))

    config = LLMConfig(
        models=[
            {
                "id": "writer",
                "base_url": "http://example.test/v1",
                "model": "text-model",
                "api_key_env": "TEXT_KEY",
            }
        ],
        active_model="writer",
        tasks={"visual": "writer"},
    )
    visual = _tagged(tmp_path).visual
    visual.assist = True
    visual.assist_template = "把下面的中文需求改写成英文标签：{prompt}（用途 {task}）"
    assist = PromptAssist(config, visual, Clients(), cache_dir=tmp_path / "cache")
    first = assist.rewrite("雨夜码头", "cover")
    second = assist.rewrite("雨夜码头", "cover")
    assert first == second == "noir, dock, night"
    assert len(seen) == 1
    assert "雨夜码头" in seen[0]["messages"][0]["content"]
    assert "cover" in seen[0]["messages"][0]["content"]


def test_assist_template_requires_placeholders(tmp_path: Path) -> None:
    from novel_engine.visual.assist import PromptAssist

    config = _config()
    visual = _bundle(tmp_path).visual
    visual.assist = True
    visual.assist_template = "没有占位符"

    class Clients:
        def get(self, base_url: str, timeout: float) -> httpx.Client:
            return httpx.Client(transport=httpx.MockTransport(lambda request: httpx.Response(200)))

    assist = PromptAssist(config, visual, Clients(), cache_dir=None)
    with pytest.raises(KeyError, match="占位符"):
        assist.rewrite("需求", "cover")
