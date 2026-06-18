"""Pillow-based renderer that composites text onto a template background."""
from __future__ import annotations

import io
import logging
import re
import unicodedata
from datetime import datetime, timezone
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

from .models import Template
from .storage import ConfigStore

log = logging.getLogger(__name__)

SLUG_MAX_LEN = 60
SLUG_KEEP = re.compile(r"[a-z0-9]+", re.IGNORECASE)


class RenderError(Exception):
    """Raised for user-facing render errors."""


def _slugify(text: str, max_len: int = SLUG_MAX_LEN) -> str:
    text = unicodedata.normalize("NFKD", text)
    text = text.encode("ascii", "ignore").decode("ascii")
    parts = SLUG_KEEP.findall(text.lower())
    slug = "_".join(parts) if parts else "image"
    slug = slug.strip("_") or "image"
    if len(slug) > max_len:
        slug = slug[:max_len].rstrip("_")
    return slug


def _color_to_rgba(hex_color: str) -> tuple[int, int, int, int]:
    h = hex_color.lstrip("#")
    if len(h) != 6:
        raise RenderError(f"invalid color: {hex_color}")
    r, g, b = int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)
    return (r, g, b, 255)


def _resolve_font_path(store: ConfigStore, font_name: str) -> Path:
    """Resolve a font file in data/fonts/. Falls back to DejaVuSans if missing."""
    candidate = store.fonts_dir / f"{font_name}.ttf"
    if candidate.exists():
        return candidate
    fallback = store.fonts_dir / "DejaVuSans.ttf"
    if fallback.exists():
        log.warning("font '%s' not found, falling back to DejaVuSans", font_name)
        return fallback
    # Last resort: Pillow's built-in (limited size but always present)
    log.warning("no fonts found in %s, using Pillow default font", store.fonts_dir)
    raise RenderError("no usable font available")


def _wrap_text(
    text: str,
    font: ImageFont.FreeTypeFont,
    max_width: int,
) -> list[str]:
    """Greedy word wrap. Empty text becomes a single empty line."""
    if max_width <= 0 or not text:
        return [text] if text == "" else [text]

    lines: list[str] = []
    for paragraph in text.split("\n"):
        if not paragraph:
            lines.append("")
            continue
        words = paragraph.split(" ")
        current = ""
        for word in words:
            trial = word if not current else f"{current} {word}"
            bbox = font.getbbox(trial)
            width = bbox[2] - bbox[0]
            if width <= max_width or not current:
                current = trial
            else:
                lines.append(current)
                # If a single word is wider than max_width, keep it as-is on its own line
                bbox_word = font.getbbox(word)
                if bbox_word[2] - bbox_word[0] > max_width:
                    lines.append(word)
                    current = ""
                else:
                    current = word
        if current:
            lines.append(current)
    return lines


class Renderer:
    def __init__(self, store: ConfigStore):
        self.store = store

    def render(self, template: Template, text: str) -> Path:
        """Render `text` over `template.background_image`. Returns output file path."""
        bg_path = self.store.image_abs_path(template.background_image)
        if not bg_path.exists():
            raise RenderError(f"background image not found: {bg_path}")

        try:
            bg = Image.open(bg_path).convert("RGBA")
        except Exception as e:
            raise RenderError(f"failed to open background image: {e}") from e

        canvas_w = template.canvas.width
        canvas_h = template.canvas.height
        if bg.size != (canvas_w, canvas_h):
           bg = bg.resize((canvas_w, canvas_h), Image.LANCZOS)

        # Load font
        font_path = _resolve_font_path(self.store, template.text.font)
        font = ImageFont.truetype(str(font_path), template.text.size)
        color = _color_to_rgba(template.text.color)

        if template.text.uppercase:
            text = text.upper()

        # Wrap text
        lines = _wrap_text(text, font, template.text.max_width)

        # Measure text block
        line_px = int(round(template.text.size * template.text.line_height))
        widths = []
        for line in lines:
            if not line:
                widths.append(0)
                continue
            bbox = font.getbbox(line)
            widths.append(bbox[2] - bbox[0])
        block_w = max(widths) if widths else 0
        block_h = line_px * len(lines) if lines else 0
        if lines and lines[-1] != "":
            block_h = line_px * (len(lines) - 1) + template.text.size

        # Compute top-left origin from anchor (x, y) + alignments
        x = template.text.x
        y = template.text.y
        if template.text.x_align == "left":
            x0 = x
        elif template.text.x_align == "right":
            x0 = x - block_w
        else:  # center
            x0 = x - block_w // 2

        if template.text.y_align == "top":
            y0 = y
        elif template.text.y_align == "bottom":
            y0 = y - block_h
        else:  # middle
            y0 = y - block_h // 2

        # Draw on overlay
        overlay = Image.new("RGBA", bg.size, (0, 0, 0, 0))
        draw = ImageDraw.Draw(overlay)

        ascent = font.getmetrics()[0]
        for i, line in enumerate(lines):
            if not line:
                continue
            lw = widths[i]
            # x per line based on alignment (so left/right align works for each line)
            if template.text.x_align == "left":
                lx = x0
            elif template.text.x_align == "right":
                lx = x0 + (block_w - lw)
            else:
                lx = x0 + (block_w - lw) // 2
            ly = y0 + i * line_px
            # Pillow draws text at the baseline; adjust by ascent
            draw.text((lx, ly - ascent // 4), line, font=font, fill=color)

        composite = Image.alpha_composite(bg, overlay)

        # Determine output path
        out_dir = self.store.output_dir / template.name
        out_dir.mkdir(parents=True, exist_ok=True)
        ts = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        slug = _slugify(text)
        out_path = self._unique_path(out_dir, f"{ts}_{slug}.png")
        composite.save(out_path, format="PNG", optimize=True)
        return out_path

    def _unique_path(self, directory: Path, base: str) -> Path:
        candidate = directory / base
        if not candidate.exists():
            return candidate
        stem = candidate.stem
        suffix = candidate.suffix
        i = 1
        while True:
            candidate = directory / f"{stem}-{i}{suffix}"
            if not candidate.exists():
                return candidate
            i += 1
