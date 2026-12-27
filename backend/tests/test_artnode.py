import asyncio
import io
import os
import sys
import time
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient
from PIL import Image

# Ensure backend directory is importable
BACKEND_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BACKEND_DIR))

import image_utils  # noqa: E402
import main  # noqa: E402
import prompts  # noqa: E402
import schemas  # noqa: E402


def _make_rgba_png(width=200, height=200, fg_color=(220, 40, 40, 255)) -> bytes:
    """Create a transparent RGBA PNG with a colored center square."""
    img = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    for x in range(width // 4, 3 * width // 4):
        for y in range(height // 4, 3 * height // 4):
            img.putpixel((x, y), fg_color)
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def _make_rgb_jpeg(width=3000, height=2000, color=(40, 120, 200)) -> bytes:
    img = Image.new("RGB", (width, height), color)
    buf = io.BytesIO()
    img.save(buf, format="JPEG")
    return buf.getvalue()


# ── 1. SSRF Defense Tests ──

@pytest.mark.parametrize(
    "bad_url",
    [
        "file:///C:/Windows/win.ini",
        "ftp://example.com/image.png",
        "http://127.0.0.1:8765/health",
        "http://169.254.169.254/latest/meta-data",
        "http://192.168.1.1/admin.png",
        "http://10.0.0.1/internal.jpg",
    ],
)
def test_ssrf_blocks_non_public_urls(bad_url):
    with pytest.raises(ValueError):
        image_utils.is_safe_public_url(bad_url)


# ── 2. Image Processing, Palette & Value Check Tests ──

def test_transparent_png_composited_on_neutral_gray():
    raw = _make_rgba_png(200, 200, fg_color=(250, 250, 250, 255))
    proc_bytes, mime, ow, oh = image_utils.validate_and_preprocess_image(raw)
    assert mime == "image/jpeg"
    assert (ow, oh) == (200, 200)

    out_img = Image.open(io.BytesIO(proc_bytes))
    corner = out_img.getpixel((5, 5))
    # Transparent corner must be neutral gray (~128), NOT pitch black (0,0,0)
    assert all(115 <= c <= 140 for c in corner), f"Expected neutral gray corner, got {corner}"


def test_large_image_resized_to_max_edge():
    raw = _make_rgb_jpeg(3000, 2000)
    proc_bytes, _, ow, oh = image_utils.validate_and_preprocess_image(raw, max_edge=1536)
    assert (ow, oh) == (3000, 2000)
    out_img = Image.open(io.BytesIO(proc_bytes))
    assert max(out_img.size) == 1536


def test_extract_palette_ignores_transparent_background():
    raw = _make_rgba_png(120, 120, fg_color=(200, 50, 60, 255))
    palette = image_utils.extract_palette(raw, num_colors=4)
    assert len(palette) >= 1
    top = palette[0]
    assert top["rgb"][0] > 180 and top["rgb"][1] < 80
    assert top["ratio"] > 0.9


def test_compute_value_stats_returns_valid_ratios():
    raw = _make_rgb_jpeg(100, 100, color=(30, 30, 30))
    stats = image_utils.compute_value_stats(raw)
    assert stats["shadow_ratio"] == 1.0
    assert "低调" in stats["key_label"]


# ── 3. Purity Auditor & Cleaner Tests ──

def test_purity_audit_and_clean_content():
    dirty = "一座古戏台，红色灯笼，赛博朋克厚涂风格"
    audit = prompts.audit_prompt_purity(dirty, "CONTENT", "zh")
    assert not audit["clean"]
    assert audit["score"] < 100

    cleaned, removed = prompts.clean_prompt_pollution(dirty, "CONTENT", "zh")
    assert len(removed) >= 2
    assert "厚涂" not in cleaned
    after = prompts.audit_prompt_purity(cleaned, "CONTENT", "zh")
    assert after["score"] > audit["score"]


def test_purity_audit_style_object_leakage():
    dirty_style = "cinematic oil painting with dramatic chiaroscuro lighting and a castle and woman"
    audit = prompts.audit_prompt_purity(dirty_style, "STYLE", "en")
    assert not audit["clean"]
    terms = {w["term"].lower() for w in audit["warnings"]}
    assert "castle" in terms and "woman" in terms


# ── 4. Multi-Engine Compiler Tests ──

@pytest.mark.parametrize("engine", ["general", "gemini", "flux", "midjourney", "sdxl"])
def test_compile_prompt_all_engines(engine):
    res = prompts.compile_prompt(
        content_prompt="An ancient wooden opera stage in an empty courtyard",
        style_prompt="Moody Chinese folk impasto with cool moonlight",
        lang="en",
        engine=engine,
        aspect_ratio="9:16",
        negative_prompt="blurry",
        style_dims={"style_tag": "folk suspense impasto", "lighting": "cool moonlight", "medium": "digital painting"},
    )
    assert res["engine"] == engine
    assert len(res["compiled_prompt"]) > 20
    if engine == "midjourney":
        assert "--ar 9:16" in res["compiled_prompt"]
        assert "--no" in res["compiled_prompt"]
    if engine == "sdxl":
        assert "masterpiece" in res["compiled_prompt"]
        assert "blurry" in res["negative_prompt"]


# ── 5. FastAPI Endpoints & Concurrency Mock Tests ──

def test_health_and_static_assets():
    client = TestClient(main.app)
    r = client.get("/health")
    assert r.status_code == 200
    data = r.json()
    assert data["version"] == "2.0.0"
    assert "sdxl" in data["engines"]

    for path in ["/", "/styles.css", "/app.js", "/canvas_tools.js"]:
        sr = client.get(path)
        assert sr.status_code == 200, f"Static asset missing: {path}"


def test_cors_policy():
    client = TestClient(main.app)
    ok_resp = client.options(
        "/health",
        headers={"Origin": "http://localhost:8765", "Access-Control-Request-Method": "GET"},
    )
    assert ok_resp.headers.get("access-control-allow-origin") == "http://localhost:8765"

    ext_resp = client.options(
        "/health",
        headers={"Origin": "chrome-extension://abcdefghijklmnop", "Access-Control-Request-Method": "GET"},
    )
    assert ext_resp.headers.get("access-control-allow-origin") == "chrome-extension://abcdefghijklmnop"

    evil_resp = client.options(
        "/health",
        headers={"Origin": "https://evil.example.com", "Access-Control-Request-Method": "GET"},
    )
    assert evil_resp.headers.get("access-control-allow-origin") is None


def test_analyze_structured_and_key_passthrough():
    captured_keys = []

    class FakeAioModels:
        async def generate_content(self, model, contents, config):
            parsed = schemas.ContentAnalysisResult(
                zh=schemas.ContentLangBlock(
                    dimensions=schemas.ContentDimensions(
                        subject="古戏台",
                        scene="荒村前院",
                        composition="9:16安全区15%-85%分布",
                        camera="微俯视中远景",
                        geometry="梯形透视",
                        details="右侧预留动态锚点",
                    ),
                    prompt="荒村前院中的木质古戏台，9:16安全区中远景微俯视构图，右侧预留独立净空。",
                ),
                en=schemas.ContentLangBlock(
                    dimensions=schemas.ContentDimensions(
                        subject="Wooden opera stage",
                        scene="Deserted village courtyard",
                        composition="Placed within 15%-85% 9:16 safe zone",
                        camera="Slight high-angle medium-long shot",
                        geometry="Trapezoidal perspective",
                        details="Isolated dynamic anchor on right",
                    ),
                    prompt="A wooden opera stage in a deserted courtyard, slight high-angle 9:16 safe-zone framing.",
                ),
            )
            return SimpleNamespace(text=parsed.model_dump_json(), parsed=parsed)

    class FakeClient:
        def __init__(self, api_key):
            captured_keys.append(api_key)
            self.aio = SimpleNamespace(models=FakeAioModels())

    raw = _make_rgba_png(120, 120)
    with patch("main.genai.Client", FakeClient):
        client = TestClient(main.app)
        resp = client.post(
            "/analyze",
            headers={"X-Gemini-Key": "AIza-TEST-CLIENT-KEY"},
            files={"image": ("test.png", raw, "image/png")},
            data={"role": "content", "lang": "zh"},
        )
    assert resp.status_code == 200
    body = resp.json()
    assert captured_keys == ["AIza-TEST-CLIENT-KEY"]
    assert body["structured"] is True
    assert "古戏台" in body["zh_prompt"]
    assert "opera stage" in body["en_prompt"]
    assert len(body["palette"]) >= 1
    assert "key_label" in body["value_stats"]


def test_analyze_fallback_when_schema_fails():
    calls = {"count": 0}

    class FakeAioModels:
        async def generate_content(self, model, contents, config):
            calls["count"] += 1
            if getattr(config, "response_schema", None) is not None:
                raise RuntimeError("Schema unsupported in mock")
            return SimpleNamespace(
                text="## ZH\n[CONTENT-1 主体]\n戏台\n```prompt\n荒村古戏台构图\n```\n## EN\n[CONTENT-1 Subject]\nStage\n```prompt\nAncient opera stage framing\n```"
            )

    class FakeClient:
        def __init__(self, api_key):
            self.aio = SimpleNamespace(models=FakeAioModels())

    raw = _make_rgb_jpeg(100, 100)
    with patch("main.genai.Client", FakeClient):
        client = TestClient(main.app)
        resp = client.post(
            "/analyze",
            headers={"X-Gemini-Key": "AIza-FALLBACK"},
            files={"image": ("test.jpg", raw, "image/jpeg")},
            data={"role": "content", "lang": "en"},
        )
    assert resp.status_code == 200
    body = resp.json()
    assert calls["count"] == 2
    assert body["structured"] is False
    assert body["final_prompt"] == "Ancient opera stage framing"


def test_empty_response_safety_block_returns_422():
    class FakeAioModels:
        async def generate_content(self, model, contents, config):
            return SimpleNamespace(
                text="",
                candidates=[SimpleNamespace(finish_reason="SAFETY")],
            )

    class FakeClient:
        def __init__(self, api_key):
            self.aio = SimpleNamespace(models=FakeAioModels())

    raw = _make_rgb_jpeg(80, 80)
    with patch("main.genai.Client", FakeClient):
        client = TestClient(main.app)
        resp = client.post(
            "/analyze",
            headers={"X-Gemini-Key": "AIza-SAFETY"},
            files={"image": ("test.jpg", raw, "image/jpeg")},
            data={"role": "style", "lang": "zh"},
        )
    assert resp.status_code == 422
    assert "SAFETY" in resp.json()["detail"]


def test_reverse_runs_content_and_style_concurrently():
    class FakeAioModels:
        async def generate_content(self, model, contents, config):
            await asyncio.sleep(0.15)
            if config.response_schema is schemas.ContentAnalysisResult:
                parsed = schemas.ContentAnalysisResult(
                    zh=schemas.ContentLangBlock(
                        dimensions=schemas.ContentDimensions(
                            subject="戏台", scene="前院", composition="9:16",
                            camera="微俯视", geometry="纵深", details="锚点",
                        ),
                        prompt="荒村古戏台前院构图",
                    ),
                    en=schemas.ContentLangBlock(
                        dimensions=schemas.ContentDimensions(
                            subject="stage", scene="courtyard", composition="9:16",
                            camera="high angle", geometry="depth", details="anchors",
                        ),
                        prompt="Ancient opera stage courtyard framing",
                    ),
                )
                return SimpleNamespace(text=parsed.model_dump_json(), parsed=parsed)
            parsed = schemas.StyleAnalysisResult(
                zh=schemas.StyleLangBlock(
                    dimensions=schemas.StyleDimensions(
                        medium="厚涂", palette="#112233", lighting="冷暖对比",
                        texture="粗粝笔触", mood="悬疑", signature="雾气", style_tag="民俗悬疑",
                    ),
                    prompt="中式民俗悬疑厚涂，冷暖双色温对比",
                    hex_colors=["#112233"],
                ),
                en=schemas.StyleLangBlock(
                    dimensions=schemas.StyleDimensions(
                        medium="impasto", palette="#112233", lighting="warm cool contrast",
                        texture="rough brushwork", mood="suspense", signature="mist", style_tag="folk suspense",
                    ),
                    prompt="Folk suspense digital impasto with dual color temperature",
                    hex_colors=["#112233"],
                ),
            )
            return SimpleNamespace(text=parsed.model_dump_json(), parsed=parsed)

    class FakeClient:
        def __init__(self, api_key):
            self.aio = SimpleNamespace(models=FakeAioModels())

    raw = _make_rgb_jpeg(100, 100)
    with patch("main.genai.Client", FakeClient):
        client = TestClient(main.app)
        t0 = time.perf_counter()
        resp = client.post(
            "/reverse",
            headers={"X-Gemini-Key": "AIza-CONCURRENT"},
            files={"image": ("test.jpg", raw, "image/jpeg")},
            data={"mode": "both", "lang": "zh", "engine": "flux"},
        )
        elapsed = time.perf_counter() - t0

    assert resp.status_code == 200
    assert elapsed < 0.28, f"Expected concurrent execution <0.28s, took {elapsed:.3f}s"
    assert "荒村古戏台前院构图" in resp.json()["final_prompt"]


def test_local_palette_and_clean_pollution_endpoints():
    client = TestClient(main.app)
    raw = _make_rgba_png(80, 80, fg_color=(50, 180, 90, 255))
    r1 = client.post("/palette", files={"image": ("p.png", raw, "image/png")})
    assert r1.status_code == 200
    assert len(r1.json()["palette"]) >= 1

    r2 = client.post(
        "/clean-pollution",
        data={"text": "古戏台，赛博朋克厚涂，红色灯笼", "role": "content", "lang": "zh"},
    )
    assert r2.status_code == 200
    assert "厚涂" not in r2.json()["cleaned_text"]
