from __future__ import annotations

import json
import shutil
import sys
from pathlib import Path

from fastapi.testclient import TestClient

from novel_engine.access.app import Runtime, create_app

CONTENT_ROOT = Path(__file__).resolve().parent / "test_content" / "content"


def _client(tmp_path: Path) -> TestClient:
    runtime = Runtime(project_root=tmp_path / "projects")
    return TestClient(create_app(runtime))


def _isolated_client(tmp_path: Path, monkeypatch) -> TestClient:
    shutil.copytree(CONTENT_ROOT, tmp_path / "content")
    llm_path = tmp_path / "content" / "global" / "llm.json"
    llm = json.loads(llm_path.read_text(encoding="utf-8"))
    llm["renderer"] = "template"
    llm_path.write_text(json.dumps(llm, ensure_ascii=False, indent=2), encoding="utf-8")
    monkeypatch.setenv("NOVEL_ENV_FILE", str(tmp_path / ".env"))
    runtime = Runtime(
        stacks_root=tmp_path / "content" / "stacks",
        project_root=tmp_path / "projects",
    )
    return TestClient(create_app(runtime))


def _llm_payload(**overrides):
    models = overrides.pop(
        "models",
        [
            {
                "id": "local",
                "label": "本地模型",
                "base_url": "http://localhost:11434/v1",
                "model": "qwen2.5:7b",
                "api_key_env": "NOVEL_TEST_KEY",
                "input_modalities": ["text"],
                "output_modalities": ["text"],
                "temperature": 0.7,
                "max_tokens": 800,
                "timeout": 10,
            }
        ],
    )
    return {
        "renderer": "template",
        "active_model": "local",
        "models": models,
        "cache": True,
        "cache_dir": ".cache/llm",
        **overrides,
    }


def test_health_and_stacks(tmp_path: Path) -> None:
    client = _client(tmp_path)
    assert client.get("/api/health").json()["status"] == "ok"
    stacks = client.get("/api/stacks").json()["stacks"]
    assert any(item["id"] == "noir" for item in stacks)


def test_start_generate_and_export(tmp_path: Path) -> None:
    client = _client(tmp_path)
    response = client.post("/api/engine/start", json={"stack_id": "noir", "new_book": True})
    assert response.status_code == 200
    generated = client.post("/api/engine/generate-sync")
    assert generated.status_code == 200
    body = generated.json()
    assert body["chapter"]["number"] == 1
    assert client.get("/api/chapters").json()["chapters"][0]["number"] == 1
    exported = client.get("/api/export", params={"format": "md"})
    assert exported.status_code == 200
    assert "第1章" in exported.text


def test_state_and_goal_edit(tmp_path: Path) -> None:
    client = _client(tmp_path)
    client.post("/api/engine/start", json={"stack_id": "noir", "new_book": True})
    assert (
        client.patch(
            "/api/blackboard/character",
            json={"character_id": "lin_mo", "attr": "hp", "value": 33},
        ).status_code
        == 200
    )
    assert (
        client.patch(
            "/api/blackboard/goal",
            json={"goal_id": "goal_find_truth", "urgency": 95},
        ).status_code
        == 200
    )
    board = client.get("/api/blackboard").json()
    assert board["characters"]["lin_mo"]["current"]["hp"] == 33
    assert board["characters"]["lin_mo"]["goals"]["goal_find_truth"]["urgency"] == 95


def test_config_read(tmp_path: Path) -> None:
    client = _client(tmp_path)
    files = client.get("/api/config/files", params={"stack_id": "noir"}).json()["files"]
    assert "meta.json" in files
    content = client.get(
        "/api/config/file",
        params={"stack_id": "noir", "path": "meta.json"},
    ).json()["content"]
    assert "黑色侦探" in content


def test_write_generated_config(tmp_path: Path) -> None:
    runtime = Runtime(stacks_root=tmp_path / "stacks", project_root=tmp_path / "projects")
    client = TestClient(create_app(runtime))
    response = client.post(
        "/api/ai/write-config",
        json={"description": "雨夜、旧港、失踪的船医", "name": "自定义堆叠"},
    )
    assert response.status_code == 200
    body = response.json()
    assert body["stack_id"].startswith("custom_")
    assert body["name"] == "自定义堆叠"
    stacks = client.get("/api/stacks").json()["stacks"]
    assert any(item["id"] == body["stack_id"] and item["name"] == "自定义堆叠" for item in stacks)


def test_interactive_choice(tmp_path: Path) -> None:
    client = _client(tmp_path)
    client.post("/api/engine/start", json={"stack_id": "noir", "new_book": True})
    assert client.post("/api/engine/interactive", json={"enabled": True}).status_code == 200
    generated = client.post("/api/engine/generate-sync")
    assert generated.status_code == 200
    body = generated.json()
    assert body["chapter"] is None
    choices = body["status"]["pending_choices"]
    assert choices
    resolved = client.post("/api/engine/choice", json={"action_id": choices[0]["action_id"]})
    assert resolved.status_code == 200
    assert resolved.json()["chapter"]["number"] == 1


def test_ab_endpoint(tmp_path: Path) -> None:
    client = _client(tmp_path)
    response = client.post("/api/ai/ab", json={"stack_id": "noir"})
    assert response.status_code == 200
    assert response.json()["scenes"]


def test_llm_config_endpoints(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setenv("NOVEL_TEST_KEY", "")
    client = _isolated_client(tmp_path, monkeypatch)
    initial = client.get("/api/llm/config").json()
    assert initial["renderer"] == "template"
    assert initial["models"][0]["input_modalities"]
    assert initial["modalities"]

    saved = client.put(
        "/api/llm/config",
        json=_llm_payload(renderer="llm", secrets={"local": "sk-test"}),
    )
    assert saved.status_code == 200
    body = saved.json()
    assert body["renderer"] == "llm"
    assert body["models"][0]["has_api_key"] is True
    assert "sk-test" not in str(body)
    assert "sk-test" in (tmp_path / ".env").read_text(encoding="utf-8")
    assert "qwen2.5:7b" in (tmp_path / "content" / "global" / "llm.json").read_text(encoding="utf-8")


def test_llm_config_rejects_image_only_renderer(tmp_path: Path, monkeypatch) -> None:
    client = _isolated_client(tmp_path, monkeypatch)
    models = [
        {
            "id": "vision",
            "base_url": "https://api.openai.com/v1",
            "model": "gpt-image",
            "input_modalities": ["image"],
            "output_modalities": ["image"],
        }
    ]
    response = client.put(
        "/api/llm/config",
        json=_llm_payload(renderer="llm", active_model="vision", models=models),
    )
    assert response.status_code == 422
    assert "文本" in response.text


def test_llm_test_endpoint(tmp_path: Path, monkeypatch) -> None:
    client = _isolated_client(tmp_path, monkeypatch)
    module = sys.modules["novel_engine.access.app"]
    monkeypatch.setattr(
        module,
        "probe_model",
        lambda model, api_key=None: {"ok": True, "latency_ms": 3, "reply": "连接正常"},
    )
    response = client.post("/api/llm/test", json={"model": {"id": "local"}})
    assert response.status_code == 200
    assert response.json()["ok"] is True


def test_chapter_summary_carries_review_and_images(tmp_path: Path) -> None:
    client = _client(tmp_path)
    client.post("/api/engine/start", json={"stack_id": "noir", "new_book": True})
    client.post("/api/engine/generate", json={})
    chapters = client.get("/api/chapters").json()["chapters"]
    assert chapters
    chapter = chapters[0]
    assert "ship_ready" in chapter
    assert "meets_floor" in chapter
    assert chapter["images"] == 0
    assert chapter["scenes"] >= 1


def test_llm_config_exposes_providers_and_tasks(tmp_path: Path) -> None:
    client = _client(tmp_path)
    view = client.get("/api/llm/config").json()
    assert "providers" in view
    assert view["tasks"] == {}
    assert [item["id"] for item in view["task_options"]] == [
        "scene",
        "polish",
        "dialogue",
        "diagnosis",
        "readers",
        "editorial",
        "repair",
        "cover",
        "chapter",
        "visual",
    ]
    assert view["structured_capable"] is True
    assert "demonstrations" in view["continuation"]
