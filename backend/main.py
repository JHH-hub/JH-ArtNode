"""
ArtNode v2.0 - FastAPI Backend (Async, SSRF-Hardened, Structured Outputs, Multi-Engine Compiler)
"""
from __future__ import annotations

import asyncio
import base64
import json
import os
from typing import Any, Literal

from dotenv import load_dotenv
from fastapi import FastAPI, File, Form, Header, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from google import genai
from google.genai import types as genai_types

from image_utils import (
    MAX_IMAGE_BYTES,
    compute_value_stats,
    extract_palette,
    safe_fetch_image,
    validate_and_preprocess_image,
)
from prompts import (
    STRUCTURED_SYSTEM_CLARIFY_EN,
    STRUCTURED_SYSTEM_CLARIFY_ZH,
    STRUCTURED_SYSTEM_CONTENT,
    STRUCTURED_SYSTEM_STYLE,
    audit_prompt_purity,
    clean_prompt_pollution,
    compile_prompt,
    extract_final_prompt,
    format_dimension_text,
    get_system_prompt,
    split_bilingual,
)
from schemas import (
    ClarifyStructuredResult,
    ContentAnalysisResult,
    StyleAnalysisResult,
)

load_dotenv()

app = FastAPI(title="ArtNode API", version="2.0.0")

_extra_origins = [
    o.strip() for o in os.getenv("ALLOWED_ORIGINS", "").split(",") if o.strip()
]

app.add_middleware(
    CORSMiddleware,
    allow_origins=_extra_origins,
    allow_origin_regex=r"^(https?://(localhost|127\.0\.0\.1)(:\d+)?|chrome-extension://[a-z]+)$",
    allow_methods=["GET", "POST", "OPTIONS"],
    allow_headers=["*"],
)

RETRY_DELAYS = [2, 5, 10]
ENGINES = ["general", "gemini", "flux", "midjourney", "sdxl"]

_ARTSAFE_SETTINGS = [
    genai_types.SafetySetting(
        category="HARM_CATEGORY_HARASSMENT",
        threshold="BLOCK_ONLY_HIGH",
    ),
    genai_types.SafetySetting(
        category="HARM_CATEGORY_HATE_SPEECH",
        threshold="BLOCK_ONLY_HIGH",
    ),
    genai_types.SafetySetting(
        category="HARM_CATEGORY_SEXUALLY_EXPLICIT",
        threshold="BLOCK_ONLY_HIGH",
    ),
    genai_types.SafetySetting(
        category="HARM_CATEGORY_DANGEROUS_CONTENT",
        threshold="BLOCK_ONLY_HIGH",
    ),
]


def _get_client(api_key_override: str | None = None) -> genai.Client:
    api_key = (api_key_override or "").strip() or os.getenv("GOOGLE_API_KEY", "").strip()
    if not api_key:
        raise HTTPException(
            status_code=500,
            detail="GOOGLE_API_KEY not configured (请在 .env 配置或在页面顶部填入 Gemini Key)",
        )
    return genai.Client(api_key=api_key)


def _is_retryable_error(msg: str) -> bool:
    upper = msg.upper()
    return any(
        token in upper
        for token in (
            "503",
            "429",
            "500",
            "UNAVAILABLE",
            "RESOURCE_EXHAUSTED",
            "OVERLOADED",
            "TIMEOUT",
            "INTERNAL",
        )
    )


def _extract_finish_reason(response: Any) -> str:
    try:
        candidates = getattr(response, "candidates", None) or []
        if candidates:
            return str(getattr(candidates[0], "finish_reason", "UNKNOWN"))
    except Exception:
        pass
    return "UNKNOWN"


async def _generate_with_retry(
    client: genai.Client,
    model_name: str,
    contents: list[Any],
    config: genai_types.GenerateContentConfig,
) -> Any:
    last_err: Exception | None = None
    for attempt, delay in enumerate([-1] + RETRY_DELAYS):
        if attempt > 0:
            await asyncio.sleep(delay)
        try:
            response = await client.aio.models.generate_content(
                model=model_name,
                contents=contents,
                config=config,
            )
            text = getattr(response, "text", None)
            if not text or not str(text).strip():
                reason = _extract_finish_reason(response)
                raise HTTPException(
                    status_code=422,
                    detail=f"Gemini returned empty response (finish_reason={reason})",
                )
            return response
        except HTTPException:
            raise
        except Exception as e:
            last_err = e
            msg = str(e)
            if _is_retryable_error(msg) and attempt < len(RETRY_DELAYS):
                continue
            if _is_retryable_error(msg):
                raise HTTPException(
                    status_code=503,
                    detail=f"Gemini service unavailable: {msg}",
                )
            raise HTTPException(status_code=502, detail=f"Gemini call failed: {msg}")
    raise HTTPException(status_code=503, detail=f"Gemini service unavailable: {last_err}")


async def _analyze_image_structured(
    role: str,
    proc_bytes: bytes,
    proc_mime: str,
    api_key_override: str | None = None,
) -> dict[str, Any]:
    """
    Call Gemini with Structured Outputs (Pydantic response_schema).
    Falls back to legacy bilingual text + regex extraction if schema parsing fails.
    """
    client = _get_client(api_key_override)
    model_name = os.getenv("ANALYZE_MODEL", "gemini-2.5-flash")
    role_up = role.upper()
    schema_cls = ContentAnalysisResult if role_up == "CONTENT" else StyleAnalysisResult
    sys_prompt = STRUCTURED_SYSTEM_CONTENT if role_up == "CONTENT" else STRUCTURED_SYSTEM_STYLE

    image_part = genai_types.Part(
        inline_data=genai_types.Blob(
            mime_type=proc_mime,
            data=base64.b64encode(proc_bytes).decode(),
        )
    )
    user_contents = [
        genai_types.Content(
            role="user",
            parts=[
                image_part,
                genai_types.Part(
                    text="Analyze this image and populate both zh and en blocks strictly per the schema."
                ),
            ],
        )
    ]

    try:
        resp = await _generate_with_retry(
            client,
            model_name,
            user_contents,
            genai_types.GenerateContentConfig(
                system_instruction=sys_prompt,
                temperature=0.35,
                response_mime_type="application/json",
                response_schema=schema_cls,
                safety_settings=_ARTSAFE_SETTINGS,
            ),
        )
        parsed = getattr(resp, "parsed", None)
        if not isinstance(parsed, schema_cls):
            parsed = schema_cls.model_validate_json(resp.text)

        dims_zh = parsed.zh.dimensions.model_dump()
        dims_en = parsed.en.dimensions.model_dump()
        zh_prompt = parsed.zh.prompt.strip()
        en_prompt = parsed.en.prompt.strip()
        zh_seg = format_dimension_text(role_up, dims_zh, "zh") + f"\n\n```prompt\n{zh_prompt}\n```"
        en_seg = format_dimension_text(role_up, dims_en, "en") + f"\n\n```prompt\n{en_prompt}\n```"
        hex_colors_ai = (
            getattr(parsed.zh, "hex_colors", None)
            or getattr(parsed.en, "hex_colors", None)
            or []
        )

        return {
            "structured": True,
            "zh_prompt": zh_prompt,
            "en_prompt": en_prompt,
            "dimensions_zh": dims_zh,
            "dimensions_en": dims_en,
            "zh_segment": zh_seg,
            "en_segment": en_seg,
            "hex_colors_ai": hex_colors_ai,
            "raw_response": resp.text,
        }
    except HTTPException as he:
        if he.status_code in (422, 503):
            raise
    except Exception:
        pass

    # Fallback to legacy bilingual text contract
    legacy_sys = get_system_prompt(role_up)
    legacy_contents = [
        genai_types.Content(
            role="user",
            parts=[
                image_part,
                genai_types.Part(
                    text="Please analyze this image following your system instructions."
                ),
            ],
        )
    ]
    resp = await _generate_with_retry(
        client,
        model_name,
        legacy_contents,
        genai_types.GenerateContentConfig(
            system_instruction=legacy_sys,
            temperature=0.4,
            safety_settings=_ARTSAFE_SETTINGS,
        ),
    )
    raw = resp.text
    zh_seg, en_seg = split_bilingual(raw)
    zh_prompt = extract_final_prompt(zh_seg)
    en_prompt = extract_final_prompt(en_seg)
    return {
        "structured": False,
        "zh_prompt": zh_prompt,
        "en_prompt": en_prompt,
        "dimensions_zh": {},
        "dimensions_en": {},
        "zh_segment": zh_seg,
        "en_segment": en_seg,
        "hex_colors_ai": [],
        "raw_response": raw,
    }


async def _build_analyze_response(
    role: str,
    lang: str,
    analysis: dict[str, Any],
    raw_bytes: bytes,
    orig_w: int,
    orig_h: int,
) -> dict[str, Any]:
    palette, value_stats = await asyncio.gather(
        asyncio.to_thread(extract_palette, raw_bytes),
        asyncio.to_thread(compute_value_stats, raw_bytes),
    )

    zh_prompt = analysis["zh_prompt"]
    en_prompt = analysis["en_prompt"]
    purity_zh = audit_prompt_purity(zh_prompt, role, "zh")
    purity_en = audit_prompt_purity(en_prompt, role, "en")

    is_zh = lang.lower() == "zh"
    return {
        "role": role,
        "lang": lang,
        "structured": analysis["structured"],
        "final_prompt": zh_prompt if is_zh else en_prompt,
        "dimension_text": analysis["zh_segment"] if is_zh else analysis["en_segment"],
        "zh_segment": analysis["zh_segment"],
        "en_segment": analysis["en_segment"],
        "zh_prompt": zh_prompt,
        "en_prompt": en_prompt,
        "dimensions_zh": analysis["dimensions_zh"],
        "dimensions_en": analysis["dimensions_en"],
        "hex_colors_ai": analysis["hex_colors_ai"],
        "palette": palette,
        "value_stats": value_stats,
        "purity_zh": purity_zh,
        "purity_en": purity_en,
        "image_size": {"width": orig_w, "height": orig_h},
        "raw_response": analysis["raw_response"],
    }


@app.get("/health")
def health():
    return {
        "status": "ok",
        "version": "2.0.0",
        "model": os.getenv("ANALYZE_MODEL", "gemini-2.5-flash"),
        "has_server_key": bool(os.getenv("GOOGLE_API_KEY", "").strip()),
        "engines": ENGINES,
    }


@app.post("/clarify")
async def clarify(
    subject: str = Form(...),
    static_clues: str = Form(""),
    dynamic_clues: str = Form(""),
    safe_zone: str = Form("9:16_15_85"),
    style: str = Form(""),
    mood: str = Form(""),
    composition: str = Form(""),
    lighting: str = Form(""),
    negative: str = Form(""),
    extra: str = Form(""),
    canvas_annotations: str = Form(""),
    lang: Literal["zh", "en"] = Form("zh"),
    x_gemini_key: str | None = Header(default=None, alias="X-Gemini-Key"),
):
    """
    节点 1：意图梳理与茬点分流。
    输出完整提示词 + 无风格污染的 pure_content_prompt + 负向约束 + 静/动态清单。
    """
    client = _get_client(x_gemini_key)
    model_name = os.getenv("ANALYZE_MODEL", "gemini-2.5-flash")

    fields = [f"Subject / Scene Overview: {subject}"]
    if static_clues:
        fields.append(f"Static Base-Map Clues (direct generation): {static_clues}")
    if dynamic_clues:
        fields.append(
            f"Dynamic Spine / Post-Inpaint Clues (reserve clean anchors or isolated silhouettes): {dynamic_clues}"
        )
    if safe_zone:
        fields.append(f"UI Safe-Zone Constraint: {safe_zone}")
    if canvas_annotations.strip():
        fields.append(f"Normalized Canvas Bounding-Box Annotations: {canvas_annotations.strip()}")
    if style:
        fields.append(f"Style Preference: {style}")
    if mood:
        fields.append(f"Mood: {mood}")
    if composition:
        fields.append(f"Composition / Camera: {composition}")
    if lighting:
        fields.append(f"Lighting: {lighting}")
    if negative:
        fields.append(f"Exclude / Negative: {negative}")
    if extra:
        fields.append(f"Extra Notes: {extra}")

    user_input = "\n".join(fields)
    sys_prompt = STRUCTURED_SYSTEM_CLARIFY_ZH if lang == "zh" else STRUCTURED_SYSTEM_CLARIFY_EN
    contents = [genai_types.Content(role="user", parts=[genai_types.Part(text=user_input)])]

    try:
        resp = await _generate_with_retry(
            client,
            model_name,
            contents,
            genai_types.GenerateContentConfig(
                system_instruction=sys_prompt,
                temperature=0.5,
                response_mime_type="application/json",
                response_schema=ClarifyStructuredResult,
                safety_settings=_ARTSAFE_SETTINGS,
            ),
        )
        parsed = getattr(resp, "parsed", None)
        if not isinstance(parsed, ClarifyStructuredResult):
            parsed = ClarifyStructuredResult.model_validate_json(resp.text)
        return {
            "result": parsed.full_prompt.strip(),
            "pure_content_prompt": parsed.pure_content_prompt.strip(),
            "style_notes": parsed.style_notes.strip(),
            "negative_prompt": parsed.negative_prompt.strip(),
            "static_elements": parsed.static_elements,
            "dynamic_anchors": parsed.dynamic_anchors,
            "lang": lang,
        }
    except HTTPException:
        raise
    except Exception:
        # Fallback plain-text clarify
        resp = await _generate_with_retry(
            client,
            model_name,
            contents,
            genai_types.GenerateContentConfig(
                system_instruction=sys_prompt,
                temperature=0.6,
                safety_settings=_ARTSAFE_SETTINGS,
            ),
        )
        text = resp.text.strip()
        return {
            "result": text,
            "pure_content_prompt": text,
            "style_notes": style,
            "negative_prompt": negative,
            "static_elements": [],
            "dynamic_anchors": [],
            "lang": lang,
        }


@app.post("/analyze")
async def analyze(
    image: UploadFile = File(...),
    role: Literal["content", "style"] = Form(...),
    lang: Literal["zh", "en"] = Form("zh"),
    x_gemini_key: str | None = Header(default=None, alias="X-Gemini-Key"),
):
    raw_bytes = await image.read()
    if len(raw_bytes) > MAX_IMAGE_BYTES:
        raise HTTPException(status_code=400, detail="Image exceeds 10MB")

    try:
        proc_bytes, proc_mime, orig_w, orig_h = await asyncio.to_thread(
            validate_and_preprocess_image, raw_bytes
        )
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))

    analysis = await _analyze_image_structured(role.upper(), proc_bytes, proc_mime, x_gemini_key)
    return await _build_analyze_response(role, lang, analysis, raw_bytes, orig_w, orig_h)


@app.post("/analyze-url")
async def analyze_url(
    image_url: str = Form(...),
    role: Literal["content", "style"] = Form(...),
    lang: Literal["zh", "en"] = Form("zh"),
    x_gemini_key: str | None = Header(default=None, alias="X-Gemini-Key"),
):
    try:
        raw_bytes, _ = await safe_fetch_image(image_url)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=f"Invalid or blocked image URL: {e}")
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"Failed to download image: {e}")

    try:
        proc_bytes, proc_mime, orig_w, orig_h = await asyncio.to_thread(
            validate_and_preprocess_image, raw_bytes
        )
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))

    analysis = await _analyze_image_structured(role.upper(), proc_bytes, proc_mime, x_gemini_key)
    return await _build_analyze_response(role, lang, analysis, raw_bytes, orig_w, orig_h)


@app.post("/merge")
async def merge(
    content_prompt: str = Form(...),
    style_prompt: str = Form(...),
    lang: Literal["zh", "en"] = Form("zh"),
    engine: Literal["general", "gemini", "flux", "midjourney", "sdxl"] = Form("general"),
    aspect_ratio: str = Form("9:16"),
    negative_prompt: str = Form(""),
    content_dims: str = Form(""),
    style_dims: str = Form(""),
):
    if not content_prompt.strip() or not style_prompt.strip():
        raise HTTPException(
            status_code=400,
            detail="content_prompt and style_prompt are required",
        )

    c_dims_dict = json.loads(content_dims) if content_dims.strip().startswith("{") else None
    s_dims_dict = json.loads(style_dims) if style_dims.strip().startswith("{") else None

    compiled = compile_prompt(
        content_prompt=content_prompt,
        style_prompt=style_prompt,
        lang=lang,
        engine=engine,
        aspect_ratio=aspect_ratio,
        negative_prompt=negative_prompt,
        content_dims=c_dims_dict,
        style_dims=s_dims_dict,
    )
    return {
        "merged_prompt": compiled["compiled_prompt"],
        **compiled,
        "purity_content": audit_prompt_purity(content_prompt, "CONTENT", lang),
        "purity_style": audit_prompt_purity(style_prompt, "STYLE", lang),
    }


@app.post("/reverse")
async def reverse(
    image: UploadFile = File(...),
    mode: Literal["both", "content", "style"] = Form("both"),
    lang: Literal["zh", "en"] = Form("zh"),
    engine: Literal["general", "gemini", "flux", "midjourney", "sdxl"] = Form("general"),
    aspect_ratio: str = Form("9:16"),
    x_gemini_key: str | None = Header(default=None, alias="X-Gemini-Key"),
):
    """
    执行鸿沟辅助接口：上传目标效果图，并发解耦分析内容与风格，按目标引擎编译可用提示词。
    """
    raw_bytes = await image.read()
    if len(raw_bytes) > MAX_IMAGE_BYTES:
        raise HTTPException(status_code=400, detail="Image exceeds 10MB")

    try:
        proc_bytes, proc_mime, orig_w, orig_h = await asyncio.to_thread(
            validate_and_preprocess_image, raw_bytes
        )
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))

    tasks = []
    roles = []
    if mode in ("both", "content"):
        roles.append("content")
        tasks.append(_analyze_image_structured("CONTENT", proc_bytes, proc_mime, x_gemini_key))
    if mode in ("both", "style"):
        roles.append("style")
        tasks.append(_analyze_image_structured("STYLE", proc_bytes, proc_mime, x_gemini_key))

    results = await asyncio.gather(*tasks)
    by_role = dict(zip(roles, results))

    palette, value_stats = await asyncio.gather(
        asyncio.to_thread(extract_palette, raw_bytes),
        asyncio.to_thread(compute_value_stats, raw_bytes),
    )

    is_zh = lang.lower() == "zh"
    c_res = by_role.get("content")
    s_res = by_role.get("style")

    content_prompt = (c_res["zh_prompt"] if is_zh else c_res["en_prompt"]) if c_res else ""
    style_prompt = (s_res["zh_prompt"] if is_zh else s_res["en_prompt"]) if s_res else ""

    negative_prompt = ""
    if mode == "both" and content_prompt and style_prompt:
        compiled = compile_prompt(
            content_prompt=content_prompt,
            style_prompt=style_prompt,
            lang=lang,
            engine=engine,
            aspect_ratio=aspect_ratio,
            content_dims=c_res["dimensions_zh" if is_zh else "dimensions_en"] if c_res else None,
            style_dims=s_res["dimensions_zh" if is_zh else "dimensions_en"] if s_res else None,
        )
        final_prompt = compiled["compiled_prompt"]
        negative_prompt = compiled["negative_prompt"]
    else:
        final_prompt = content_prompt or style_prompt

    return {
        "mode": mode,
        "lang": lang,
        "engine": engine,
        "final_prompt": final_prompt,
        "negative_prompt": negative_prompt,
        "content_prompt": content_prompt,
        "style_prompt": style_prompt,
        "content_data": c_res,
        "style_data": s_res,
        "palette": palette,
        "value_stats": value_stats,
        "image_size": {"width": orig_w, "height": orig_h},
    }


@app.post("/clean-pollution")
async def clean_pollution_endpoint(
    text: str = Form(...),
    role: Literal["content", "style"] = Form(...),
    lang: Literal["zh", "en"] = Form("zh"),
):
    cleaned, removed = clean_prompt_pollution(text, role.upper(), lang)
    return {
        "cleaned_text": cleaned,
        "removed_terms": removed,
        "purity_after": audit_prompt_purity(cleaned, role.upper(), lang),
    }


@app.post("/palette")
async def palette_endpoint(image: UploadFile = File(...)):
    """纯本地 Pillow 接口（0 API 消耗）：提取像素色板与明度分布。"""
    raw_bytes = await image.read()
    if len(raw_bytes) > MAX_IMAGE_BYTES:
        raise HTTPException(status_code=400, detail="Image exceeds 10MB")
    try:
        _, _, orig_w, orig_h = await asyncio.to_thread(validate_and_preprocess_image, raw_bytes)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))

    palette, value_stats = await asyncio.gather(
        asyncio.to_thread(extract_palette, raw_bytes),
        asyncio.to_thread(compute_value_stats, raw_bytes),
    )
    return {
        "palette": palette,
        "value_stats": value_stats,
        "image_size": {"width": orig_w, "height": orig_h},
    }


_frontend_dir = os.path.join(os.path.dirname(__file__), "..", "frontend", "public")
if os.path.isdir(_frontend_dir):
    app.mount("/", StaticFiles(directory=_frontend_dir, html=True), name="static")


if __name__ == "__main__":
    import uvicorn

    host = os.getenv("HOST", "127.0.0.1")
    port = int(os.getenv("PORT", "8765"))
    uvicorn.run("main:app", host=host, port=port, reload=True)
