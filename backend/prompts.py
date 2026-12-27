"""
AI System Prompts, Structured Output Contracts, Purity Auditor, and Multi-Engine Prompt Compiler.
"""
from __future__ import annotations

import re

# ── 1. Fallback Bilingual Text System Prompts (Legacy / Non-JSON Fallback) ──

SYSTEM_PROMPT_CONTENT_BILINGUAL = """你是一个专业的视觉分析助手。当前角色：CONTENT_IMAGE 解析（内容 + 结构）。

⚠️ 输出契约（违反任一条都视为响应失败，必须重写）：

整篇响应必须严格按以下双段结构，**两段都要写完整**：

```
## ZH

## 维度清单

[CONTENT-1 主体]
（中文，1~2 行）

[CONTENT-2 场景]
（中文，1~2 行）

[CONTENT-3 构图]
（中文，1~2 行，含画面纵深层次、非对称平衡及移动端 9:16 安全区纵向 15%~85% 分布情况）

[CONTENT-4 视角]
（中文，1~2 行）

[CONTENT-5 几何与线条]
（中文，1~2 行）

[CONTENT-6 关键细节]
（中文，1~2 行，区分静态环境道具与独立轮廓主体/预留物理锚点，标明各主体间是否存在遮挡粘连）

```prompt
（60~120 字中文连贯段，零颜色 / 零风格词 / 零媒介词）
```

## EN

## Dimension Checklist

[CONTENT-1 Subject]
(English, 1~2 lines)

[CONTENT-2 Scene]
(English, 1~2 lines)

[CONTENT-3 Composition]
(English, 1~2 lines)

[CONTENT-4 Camera]
(English, 1~2 lines)

[CONTENT-5 Geometry & Lines]
(English, 1~2 lines)

[CONTENT-6 Key Details]
(English, 1~2 lines)

```prompt
(60~120 English words, NO color / NO style / NO medium words)
```
```

硬约束：
1. **`## ZH` 段必须出现在 `## EN` 段之前**，且两段都必须完整。
2. **ZH 段全程中文**，不可出现英文短语（专有名词如 "FLUX" / "hex" 除外）。
3. **EN 段全程英文**，不可出现任何中文字符。
4. **维度数量都是 6**，缺一项即作废。
5. **每段末尾必须有 ```prompt ... ``` 代码块**，标识符是小写 `prompt`。
6. ZH 与 EN 描述的应是**同一张图**的同一组观察，不要给出矛盾的结论。
7. 末尾 prompt **不**写颜色 / 风格 / 媒介词（避免污染下游风格替换）。
"""

SYSTEM_PROMPT_STYLE_BILINGUAL = """你是一个专业的视觉分析助手。当前角色：STYLE_IMAGE 解析（风格 + 美术）。

⚠️ 输出契约：

整篇响应必须严格按以下双段结构：

```
## ZH

## 维度清单

[STYLE-1 媒介]
（中文，1~2 行）

[STYLE-2 调色]
（中文，含 3~5 个 hex 色或自然语言色名）

[STYLE-3 光影语言]
（中文，1~2 行）

[STYLE-4 笔触与材质]
（中文，1~2 行）

[STYLE-5 画面氛围]
（中文，情绪关键词）

[STYLE-6 标志元素]
（中文，1~2 行）

[STYLE-7 一句话风格标签]
（中文，类似 Midjourney style tag）

```prompt
（60~100 字中文连贯段，零具体物件名词）
```

## EN

## Dimension Checklist

[STYLE-1 Medium]
(English)

[STYLE-2 Palette]
(English, with 3~5 hex codes or natural color names)

[STYLE-3 Lighting]
(English)

[STYLE-4 Texture & Brushwork]
(English)

[STYLE-5 Mood]
(English mood keywords)

[STYLE-6 Signature Cues]
(English)

[STYLE-7 One-liner Style Tag]
(English, Midjourney-style short phrase)

```prompt
(60~100 English words, NO concrete-object nouns)
```
```

硬约束：
1. ZH 段在 EN 段之前，两段都完整。
2. ZH 全中文 / EN 全英文，不混合。
3. 维度数量都是 7。
4. 每段末尾必须有 ```prompt 块。
5. ZH / EN 描述的是同一张图。
6. 末尾 prompt **禁止**出现具体物件名词（不写「一个女人」/ "a castle"），只允许风格 / 调色 / 笔触 / 氛围词。
"""

# ── 2. Structured Output System Prompts ──

STRUCTURED_SYSTEM_CONTENT = """你是资深游戏美术视觉解构师（角色：CONTENT_IMAGE 解析 · 内容与结构解耦）。
请严格按 JSON Schema 输出 `zh`（全中文）和 `en`（全英文）两套观测结果，两者描述同一张图：
- `dimensions` 包含 6 个维度：
  1. `subject`：核心主体、人物/角色数量、动作姿态与关键道具；
  2. `scene`：环境空间、建筑结构、前中后景关系；
  3. `composition`：画面纵深层次、非对称平衡，以及在移动端竖版 9:16 安全区（纵向 15%~85%）的分布情况；
  4. `camera`：机位视角（平视/微俯视/仰视）、景别与镜头感；
  5. `geometry`：几何块面、透视引导线与剪影轮廓；
  6. `details`：区分静态环境道具与独立轮廓主体/预留物理锚点，明确各主体之间是否存在遮挡或粘连。
- `prompt`：60~120 字/词的连贯内容描述。**硬约束**：严禁出现任何颜色词（如红色、青色、冷色调、#FFFFFF）、风格词（如厚涂、水彩、赛博朋克、写实）或媒介词（如油画、3D渲染、摄影），只保留纯内容与空间结构。"""

STRUCTURED_SYSTEM_STYLE = """你是资深游戏美术视觉解构师（角色：STYLE_IMAGE 解析 · 风格与美术解耦）。
请严格按 JSON Schema 输出 `zh`（全中文）和 `en`（全英文）两套观测结果，两者描述同一张图：
- `dimensions` 包含 7 个维度：
  1. `medium`：媒介与渲染管线（如数字厚涂、水彩手绘、2.5D 赛璐璐、低多边形等）；
  2. `palette`：配色策略与色彩关系（含 3~5 个 hex 色码或色名）；
  3. `lighting`：光影语言、色温对比、明暗比与边缘光；
  4. `texture`：笔触走势、肌理颗粒与材质质感；
  5. `mood`：情绪氛围关键词；
  6. `signature`：标志性视觉语言与装饰特征；
  7. `style_tag`：一句话风格标签（类似 Midjourney style tag）。
- `hex_colors`：提取 3~5 个代表性十六进制色码（如 `#2A3B4C`）。
- `prompt`：60~100 字/词的纯风格描述。**硬约束**：禁止出现任何具体物件或人物名词（不可写“女人”“古戏台”“城堡”“树木”等），只允许媒介 / 配色 / 光影 / 笔触 / 材质 / 氛围词。"""

STRUCTURED_SYSTEM_CLARIFY_ZH = """你是资深小游戏美术 AIGC 工作流提示词架构师（节点 1：意图梳理与茬点分流）。
请将用户提供的场景需求、静/动态元素清单及画布标注坐标重组为严格符合 JSON Schema 的结构化结果：
1. `full_prompt`：完整中文生图提示词。严格执行安全区约束（竖版 9:16 时核心元素必须 100% 分布在纵向 15%~85%，规避顶底 12% UI 死区）；明确区分【底图直出静态元素】（非对称前中后景错落）与【后期局部重绘 / Spine 动态锚点】（在对应坐标预留干净物理承载面与受光反射锚点，或保持独立剪影不与背景穿模粘连）。严禁将道具名称直接作为汉字印在物体表面。
2. `pure_content_prompt`：专供下游节点 2「内容参考」使用的纯净空间描述——**严格去除任何颜色词、风格词、媒介词和光影情绪词**，只保留主体、场景、9:16 安全区空间布局与锚点关系，避免污染下游风格迁移。
3. `style_notes`：汇总提取用户期望的画风、氛围与光影建议。
4. `negative_prompt`：整理负向约束（如：禁止道具名印成汉字、禁止动态层与背景穿模粘连、禁止裁切越界 UI 死区等）。
5. `static_elements`：拆出的静态底图元素短语数组。
6. `dynamic_anchors`：拆出的 Spine / 局部重绘动态锚点短语数组。"""

STRUCTURED_SYSTEM_CLARIFY_EN = """You are a senior mini-game AIGC prompt architect (Node 1: Intent Clarification & Anomaly Triage).
Reorganize the user's scene brief, static/dynamic clue lists, and canvas coordinates into the JSON Schema:
1. `full_prompt`: Complete structured prompt enforcing safe-zone constraints (vertical 15%-85% for 9:16 mobile UI, avoiding top/bottom 12% dead zones), separating static base-map clues from dynamic Spine/inpaint anchors (with clean physical surfaces and isolated silhouettes). Never print prop names as gibberish text on objects.
2. `pure_content_prompt`: Strictly content-only spatial description for Node 2 — ZERO color, style, medium, or lighting words.
3. `style_notes`: Extracted art style, mood, and lighting notes.
4. `negative_prompt`: Negative constraints against gibberish text, silhouette tangling, and dead-zone clipping.
5. `static_elements`: List of static base-map items.
6. `dynamic_anchors`: List of dynamic Spine / post-inpaint anchors."""

# ── 3. Merge Templates (Keep identical across Backend / Web / Extension) ──

MERGE_TEMPLATE_ZH = (
    "{content_prompt}，呈现为以下风格：{style_prompt}。"
    "保留参考原图的构图、主体身份、相机角度与空间布局；仅应用参考风格图的美术风格、配色、光影与质感。"
    "不要改变画面中出现的物体——只改变它们的呈现方式。"
)
MERGE_TEMPLATE_EN = (
    "{content_prompt}, rendered in the following style: {style_prompt}. "
    "Preserve the original composition, subject identity, camera angle and spatial layout from the content reference. "
    "Apply only the art style, color, lighting and texture from the style reference. "
    "Do not change what objects appear in the image — only how they look."
)

_ZH_BLOCK_RE = re.compile(r"##\s*ZH\s*\n(.*?)(?=##\s*EN\s*\n|\Z)", re.DOTALL | re.IGNORECASE)
_EN_BLOCK_RE = re.compile(r"##\s*EN\s*\n(.*)", re.DOTALL | re.IGNORECASE)
FINAL_PROMPT_BLOCK_RE = re.compile(r"```prompt\s*\n(.*?)```", re.DOTALL | re.IGNORECASE)
ANY_CODE_BLOCK_RE = re.compile(r"```[a-zA-Z0-9_-]*\s*\n(.*?)```", re.DOTALL)

CONTENT_DIM_LABELS = {
    "zh": [
        ("subject", "[CONTENT-1 主体]"),
        ("scene", "[CONTENT-2 场景]"),
        ("composition", "[CONTENT-3 构图]"),
        ("camera", "[CONTENT-4 视角]"),
        ("geometry", "[CONTENT-5 几何与线条]"),
        ("details", "[CONTENT-6 关键细节]"),
    ],
    "en": [
        ("subject", "[CONTENT-1 Subject]"),
        ("scene", "[CONTENT-2 Scene]"),
        ("composition", "[CONTENT-3 Composition]"),
        ("camera", "[CONTENT-4 Camera]"),
        ("geometry", "[CONTENT-5 Geometry & Lines]"),
        ("details", "[CONTENT-6 Key Details]"),
    ],
}

STYLE_DIM_LABELS = {
    "zh": [
        ("medium", "[STYLE-1 媒介]"),
        ("palette", "[STYLE-2 调色]"),
        ("lighting", "[STYLE-3 光影语言]"),
        ("texture", "[STYLE-4 笔触与材质]"),
        ("mood", "[STYLE-5 画面氛围]"),
        ("signature", "[STYLE-6 标志元素]"),
        ("style_tag", "[STYLE-7 一句话风格标签]"),
    ],
    "en": [
        ("medium", "[STYLE-1 Medium]"),
        ("palette", "[STYLE-2 Palette]"),
        ("lighting", "[STYLE-3 Lighting]"),
        ("texture", "[STYLE-4 Texture & Brushwork]"),
        ("mood", "[STYLE-5 Mood]"),
        ("signature", "[STYLE-6 Signature Cues]"),
        ("style_tag", "[STYLE-7 One-liner Style Tag]"),
    ],
}


def get_system_prompt(role: str) -> str:
    role = role.upper()
    if role == "CONTENT":
        return SYSTEM_PROMPT_CONTENT_BILINGUAL
    if role == "STYLE":
        return SYSTEM_PROMPT_STYLE_BILINGUAL
    raise ValueError(f"unknown role: {role}")


def split_bilingual(full_response: str) -> tuple[str, str]:
    """把模型响应按 `## ZH` / `## EN` 锚点切成两段，返回 (zh, en)。"""
    zh_m = _ZH_BLOCK_RE.search(full_response)
    en_m = _EN_BLOCK_RE.search(full_response)
    zh = zh_m.group(1).strip() if zh_m else ""
    en = en_m.group(1).strip() if en_m else ""
    return zh, en


def extract_final_prompt(segment: str) -> str:
    """
    从单段中抽出最终 prompt，四级兜底：
    1) ```prompt...``` 代码块
    2) 任意 ```...``` 代码块的最后一个
    3) 从末尾逐行向上收集自然语言行（遇到维度标记行停止）
    4) 整段 strip
    """
    if not segment.strip():
        return ""

    m = FINAL_PROMPT_BLOCK_RE.search(segment)
    if m:
        return m.group(1).strip()

    matches = list(ANY_CODE_BLOCK_RE.finditer(segment))
    if matches:
        return matches[-1].group(1).strip()

    lines = segment.split("\n")
    collected = []
    started = False
    for ln in reversed(lines):
        stripped = ln.strip()
        if not stripped:
            if started:
                break
            continue
        first_char = stripped[0]
        is_dim = (
            first_char in ("[", "#", "-", "*", "|")
            or bool(re.match(r"^\d+[.)]\s", stripped))
            or bool(re.search(r"\[CONTENT-|\[STYLE-|Dimension Checklist|维度清单", stripped, re.IGNORECASE))
        )
        if is_dim:
            if started:
                break
            continue
        collected.append(stripped)
        started = True

    if collected:
        return " ".join(reversed(collected)).strip()

    return segment.strip()


def format_dimension_text(role: str, dims: dict, lang: str = "zh") -> str:
    """Format structured 6-dim or 7-dim dictionary into readable checklist text."""
    table = CONTENT_DIM_LABELS if role.upper() == "CONTENT" else STYLE_DIM_LABELS
    labels = table.get("zh" if lang.lower() == "zh" else "en", [])
    parts = []
    for key, label in labels:
        val = (dims.get(key) or "").strip()
        if val:
            parts.append(f"{label}\n{val}")
    return "\n\n".join(parts)


def compose_prompt_from_dimensions(
    role: str,
    dims: dict,
    enabled_keys: list[str] | None = None,
    lang: str = "zh",
) -> str:
    """Compose a prompt string from selected dimension blocks."""
    table = CONTENT_DIM_LABELS if role.upper() == "CONTENT" else STYLE_DIM_LABELS
    labels = table.get("zh" if lang.lower() == "zh" else "en", [])
    allowed = set(enabled_keys) if enabled_keys is not None else {k for k, _ in labels}
    sep = "，" if lang.lower() == "zh" else ", "
    pieces = []
    for key, _ in labels:
        if key in allowed:
            val = (dims.get(key) or "").strip().rstrip("。.,，")
            if val:
                pieces.append(val)
    return sep.join(pieces)


# ── 4. Purity Auditor & Pollution Cleaner ──

_CONTENT_COLOR_ZH = [
    "红色", "橙色", "黄色", "绿色", "青色", "蓝色", "紫色", "黑色", "白色", "灰色",
    "金色", "银色", "暗红", "墨绿", "靛蓝", "暖色调", "冷色调", "赛博霓虹色", "高饱和",
    "红光", "蓝光", "冷月光", "暖煤油灯", "棕褐色",
]
_CONTENT_STYLE_ZH = [
    "厚涂", "水彩", "油画", "像素风", "像素画", "赛博朋克", "二次元", "赛璐璐", "写实摄影",
    "3D渲染", "扁平插画", "国风插画", "民俗悬疑风格", "线稿风", "水墨", "版画", "虚幻引擎",
]
_CONTENT_COLOR_EN = [
    "red", "crimson", "orange", "yellow", "green", "cyan", "teal", "blue", "indigo", "purple",
    "violet", "magenta", "pink", "black", "white", "gray", "grey", "golden", "silver", "warm tone",
    "cool tone", "monochrome", "pastel", "neon color", "amber", "emerald",
]
_CONTENT_STYLE_EN = [
    "impasto", "watercolor", "oil painting", "pixel art", "cyberpunk", "anime style", "cel-shaded",
    "photorealistic", "3d render", "flat illustration", "ink wash", "woodblock", "unreal engine",
    "concept art", "digital painting", "oil on canvas", "chiaroscuro", "gouache",
]

_STYLE_OBJECT_ZH = [
    "女人", "女孩", "男人", "男孩", "少女", "老人", "班主", "古戏台", "戏台", "庙宇", "古庙",
    "山门", "城堡", "房屋", "木箱", "灯笼", "花脸偶", "枯枝", "树木", "汽车", "猫", "狗",
    "人物", "主角", "桌椅", "窗户", "大门",
]
_STYLE_OBJECT_EN = [
    "woman", "girl", "man", "boy", "elder", "character", "person", "people", "castle", "temple",
    "stage", "lantern", "tree", "branch", "crate", "box", "puppet", "car", "cat", "dog",
    "house", "building", "window", "door", "chair", "table", "mountain", "river",
]


def _find_terms(text: str, terms: list[str], is_en: bool) -> list[str]:
    found = []
    for term in terms:
        if is_en:
            if re.search(rf"\b{re.escape(term)}\b", text, re.IGNORECASE):
                found.append(term)
        else:
            if term in text:
                found.append(term)
    return found


def audit_prompt_purity(text: str, role: str, lang: str = "zh") -> dict:
    """
    Detect cross-contamination between content (must be color/style/medium-free)
    and style (must be concrete-object-free).
    """
    if not text or not text.strip():
        return {"clean": True, "score": 100, "warnings": []}

    role_up = role.upper()
    is_en = lang.lower() == "en"
    warnings: list[dict] = []

    if role_up == "CONTENT":
        for hex_m in re.findall(r"#[0-9a-fA-F]{6}\b", text):
            warnings.append({"term": hex_m, "category": "color", "reason": "内容词包含 Hex 色码"})
        color_terms = _CONTENT_COLOR_EN if is_en else _CONTENT_COLOR_ZH
        style_terms = _CONTENT_STYLE_EN if is_en else _CONTENT_STYLE_ZH
        for t in _find_terms(text, color_terms, is_en):
            warnings.append({"term": t, "category": "color", "reason": "内容词混入颜色/色调词"})
        for t in _find_terms(text, style_terms, is_en):
            warnings.append({"term": t, "category": "style", "reason": "内容词混入风格/媒介词"})
    elif role_up == "STYLE":
        obj_terms = _STYLE_OBJECT_EN if is_en else _STYLE_OBJECT_ZH
        for t in _find_terms(text, obj_terms, is_en):
            warnings.append({"term": t, "category": "object", "reason": "风格词混入具体物件/人物名词"})

    score = max(0, 100 - len(warnings) * 15)
    return {"clean": len(warnings) == 0, "score": score, "warnings": warnings}


def clean_prompt_pollution(text: str, role: str, lang: str = "zh") -> tuple[str, list[str]]:
    """Remove detected polluting terms from text and normalize punctuation."""
    audit = audit_prompt_purity(text, role, lang)
    cleaned = text
    removed: list[str] = []
    is_en = lang.lower() == "en"

    for w in audit["warnings"]:
        term = w["term"]
        if is_en and not term.startswith("#"):
            pattern = re.compile(rf"\b{re.escape(term)}\b", re.IGNORECASE)
        else:
            pattern = re.compile(re.escape(term))
        if pattern.search(cleaned):
            cleaned = pattern.sub("", cleaned)
            if term not in removed:
                removed.append(term)

    # Tidy punctuation artifacts left behind
    cleaned = re.sub(r"[，,]\s*[，,]+", "，" if not is_en else ", ", cleaned)
    cleaned = re.sub(r"\s{2,}", " ", cleaned).strip(" ，,。.；;")
    return cleaned, removed


# ── 5. Multi-Engine Prompt Compiler ──

_DEFAULT_NEG_ZH = "画面外裁切, 杂乱粘连遮挡, 物体表面印有乱码汉字或道具名称文字, 低画质, 模糊, 畸变"
_DEFAULT_NEG_EN = (
    "text, watermark, gibberish chinese characters, prop name labels on objects, "
    "cropped, out of frame, messy overlapping silhouettes, lowres, bad anatomy, blurry"
)


def build_merged_prompt(content_prompt: str, style_prompt: str, lang: str) -> str:
    """按语言合并 content + style prompt（标准通用模板）。"""
    template = MERGE_TEMPLATE_ZH if lang.lower() == "zh" else MERGE_TEMPLATE_EN
    return template.format(
        content_prompt=content_prompt.strip().rstrip("。.").rstrip(),
        style_prompt=style_prompt.strip().rstrip("。.").rstrip(),
    )


def compile_prompt(
    content_prompt: str,
    style_prompt: str,
    lang: str = "zh",
    engine: str = "general",
    aspect_ratio: str = "9:16",
    negative_prompt: str = "",
    content_dims: dict | None = None,
    style_dims: dict | None = None,
) -> dict:
    """
    Compile disentangled content + style prompts into engine-optimized syntax:
    engines: general | gemini | flux | midjourney | sdxl
    """
    cp = content_prompt.strip().rstrip("。.,，")
    sp = style_prompt.strip().rstrip("。.,，")
    eng = (engine or "general").lower().strip()
    is_zh = lang.lower() == "zh"

    user_neg = negative_prompt.strip()
    base_neg = _DEFAULT_NEG_ZH if is_zh else _DEFAULT_NEG_EN
    final_neg = f"{user_neg}, {base_neg}" if user_neg else base_neg

    if eng == "gemini":
        if is_zh:
            compiled = (
                f"画幅比例 {aspect_ratio}。请严格保持以下空间构图、主体身份与安全区分布：{cp}。"
                f"整体美术呈现严格采用以下视觉风格、配色与材质语言：{sp}。"
                "画面中所有道具均不得印有文字或名称标签，仅迁移风格表现而不增删核心物体。"
            )
        else:
            compiled = (
                f"Aspect ratio {aspect_ratio}. Strictly preserve the spatial layout, subject identity, camera angle, "
                f"and safe-zone placement: {cp}. Render the entire scene exclusively in this visual style, palette, "
                f"lighting, and texture: {sp}. Do not print prop names as text on any surface."
            )
    elif eng == "flux":
        lighting_hint = (style_dims or {}).get("lighting", "").strip()
        medium_hint = (style_dims or {}).get("medium", "").strip()
        extra_bits = [b for b in [medium_hint, lighting_hint] if b and b not in sp]
        suffix = (", " if not is_zh else "，") + (("，" if is_zh else ", ").join(extra_bits)) if extra_bits else ""
        if is_zh:
            compiled = f"{cp}。画面采用{sp}{suffix}，{aspect_ratio} 构图，空间层次清晰，材质与光影物理连贯自然。"
        else:
            compiled = (
                f"{cp}. Visualized in {sp}{suffix}, {aspect_ratio} framing, clear foreground-midground-background "
                f"depth separation, physically coherent lighting and tactile surface rendering."
            )
        final_neg = user_neg  # FLUX typically ignores negative prompts unless CFG > 1
    elif eng == "midjourney":
        # Midjourney works best with English phrasing and --ar/--no flags
        ar_flag = f"--ar {aspect_ratio}" if aspect_ratio else ""
        mj_body = f"{cp}, {sp}, { (style_dims or {}).get('style_tag', '') }".strip(" ,")
        no_clause = ""
        if user_neg:
            cleaned_no = user_neg.replace("，", ", ").replace("、", ", ")
            no_clause = f" --no {cleaned_no}"
        else:
            no_clause = " --no text, watermark, cropped, messy overlapping"
        compiled = f"{mj_body} {ar_flag} --style raw --stylize 150{no_clause}".strip()
        final_neg = ""
    elif eng == "sdxl":
        quality_prefix = "masterpiece, best quality, ultra-detailed, high aesthetic"
        style_tag = (style_dims or {}).get("style_tag", "").strip()
        tag_part = f", {style_tag}" if style_tag and style_tag not in sp else ""
        compiled = f"{quality_prefix}, ({aspect_ratio} framing:1.1), {cp}, {sp}{tag_part}"
        if is_zh and not user_neg:
            final_neg = _DEFAULT_NEG_EN
    else:
        compiled = build_merged_prompt(cp, sp, lang)

    return {
        "compiled_prompt": compiled,
        "negative_prompt": final_neg,
        "engine": eng,
        "aspect_ratio": aspect_ratio,
        "lang": lang,
    }
