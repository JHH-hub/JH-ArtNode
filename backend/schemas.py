"""
Pydantic v2 schemas for Gemini Structured Outputs and API responses.
"""
from __future__ import annotations

from pydantic import BaseModel, Field


class ContentDimensions(BaseModel):
    subject: str = Field(description="[CONTENT-1] Core subjects, characters, props, poses, counts")
    scene: str = Field(description="[CONTENT-2] Environment, setting, spatial architecture")
    composition: str = Field(description="[CONTENT-3] Depth layers, asymmetric balance, 9:16 safe zone (15%-85% Y) distribution")
    camera: str = Field(description="[CONTENT-4] Camera angle, framing, focal length feel")
    geometry: str = Field(description="[CONTENT-5] Geometric structure, perspective lines, silhouettes")
    details: str = Field(description="[CONTENT-6] Static props vs isolated Spine/inpaint anchors and occlusion separation")


class ContentLangBlock(BaseModel):
    dimensions: ContentDimensions
    prompt: str = Field(description="Cohesive content-only prompt (60-120 chars/words), strictly NO color, style, or medium words")


class ContentAnalysisResult(BaseModel):
    zh: ContentLangBlock = Field(description="Simplified Chinese analysis and prompt")
    en: ContentLangBlock = Field(description="English analysis and prompt")


class StyleDimensions(BaseModel):
    medium: str = Field(description="[STYLE-1] Art medium, rendering technique, digital/traditional pipeline")
    palette: str = Field(description="[STYLE-2] Color palette description with 3-5 hex codes or color names")
    lighting: str = Field(description="[STYLE-3] Lighting language, contrast, color temperature")
    texture: str = Field(description="[STYLE-4] Brushwork, surface grain, material rendering")
    mood: str = Field(description="[STYLE-5] Emotional atmosphere and mood keywords")
    signature: str = Field(description="[STYLE-6] Signature stylistic cues and visual motifs")
    style_tag: str = Field(description="[STYLE-7] Concise one-liner style tag")


class StyleLangBlock(BaseModel):
    dimensions: StyleDimensions
    prompt: str = Field(description="Cohesive style-only prompt (60-100 chars/words), strictly NO concrete object nouns")
    hex_colors: list[str] = Field(default_factory=list, description="3 to 5 representative hex color codes like #1A2B3C")


class StyleAnalysisResult(BaseModel):
    zh: StyleLangBlock = Field(description="Simplified Chinese style analysis and prompt")
    en: StyleLangBlock = Field(description="English style analysis and prompt")


class ClarifyStructuredResult(BaseModel):
    full_prompt: str = Field(description="Complete structured scene brief with 9:16 safe zone and static/dynamic split")
    pure_content_prompt: str = Field(
        description="Content-only prompt (subject, spatial layout, safe-zone anchors) with ZERO color, style, or medium words"
    )
    style_notes: str = Field(description="Extracted art style, mood, and lighting notes")
    negative_prompt: str = Field(description="Negative constraints: no gibberish text, no dynamic layer tangling, no UI dead-zone clipping")
    static_elements: list[str] = Field(default_factory=list, description="Static base-map elements")
    dynamic_anchors: list[str] = Field(default_factory=list, description="Dynamic Spine / post-inpaint reserved anchors")
