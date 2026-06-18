"""Pydantic models for templates and API requests/responses."""
from __future__ import annotations

import re
from datetime import datetime, timezone
from typing import Literal, Optional

from pydantic import BaseModel, Field, field_validator

XAlign = Literal["left", "center", "right"]
YAlign = Literal["top", "middle", "bottom"]

NAME_PATTERN = re.compile(r"^[a-z0-9_]{1,32}$")


def _now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


class CanvasConfig(BaseModel):
    width: int = Field(ge=1, le=8000, default=1920)
    height: int = Field(ge=1, le=8000, default=1080)


class TextConfig(BaseModel):
    x: int = Field(ge=0, le=8000, default=960)
    y: int = Field(ge=0, le=8000, default=540)
    x_align: XAlign = "center"
    y_align: YAlign = "middle"
    font: str = "DejaVuSans-Bold"
    size: int = Field(ge=8, le=2000, default=72)
    color: str = "#FFFFFF"
    max_width: int = Field(ge=0, le=8000, default=1600)
    line_height: float = Field(gt=0.1, le=5.0, default=1.2)
    uppercase: bool = False

    @field_validator("color")
    @classmethod
    def _validate_color(cls, v: str) -> str:
        if not re.fullmatch(r"#[0-9A-Fa-f]{6}", v):
            raise ValueError("color must be hex like #RRGGBB")
        return v.upper()


class Template(BaseModel):
    name: str
    background_image: str
    canvas: CanvasConfig = CanvasConfig()
    text: TextConfig = TextConfig()
    created_at: str = Field(default_factory=_now_iso)
    updated_at: str = Field(default_factory=_now_iso)


class TemplateCreate(BaseModel):
    name: str
    canvas: Optional[CanvasConfig] = None
    text: Optional[TextConfig] = None

    @field_validator("name")
    @classmethod
    def _validate_name(cls, v: str) -> str:
        if not NAME_PATTERN.fullmatch(v):
            raise ValueError(
                "name must match ^[a-z0-9_]{1,32}$ (lowercase letters, digits, underscore)"
            )
        return v


class TemplateUpdate(BaseModel):
    canvas: Optional[CanvasConfig] = None
    text: Optional[TextConfig] = None


class TemplateSummary(BaseModel):
    name: str
    background_image: str
    canvas: CanvasConfig
    updated_at: str


class RenderRequest(BaseModel):
    text: str = Field(min_length=0, max_length=2000)


class RenderBatchRequest(BaseModel):
    texts: list[str] = Field(min_length=1, max_length=500)
    filename_pattern: Optional[str] = None


class RenderedFile(BaseModel):
    path: str
    absolute_path: str
    url: str


class RenderResponse(BaseModel):
    path: str
    absolute_path: str
    url: str


class RenderBatchResponse(BaseModel):
    paths: list[RenderedFile]


class FontList(BaseModel):
    fonts: list[str]


class ErrorResponse(BaseModel):
    detail: str
