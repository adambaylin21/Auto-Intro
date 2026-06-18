"""Persistent storage for templates (single config.json)."""
from __future__ import annotations

import json
import logging
import os
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .image_utils import ImageProbeError, probe_dimensions
from .models import (
    CanvasConfig,
    NAME_PATTERN,
    Template,
    TemplateCreate,
    TemplateSummary,
    TemplateUpdate,
    TextConfig,
)

log = logging.getLogger(__name__)

ALLOWED_IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".webp", ".bmp"}


class StorageError(Exception):
    """Raised for user-facing storage errors (404, 409, etc.)."""


class ConfigStore:
    """Thread-safe read/write access to data/config.json."""

    def __init__(self, project_root: Path):
        self.project_root = project_root.resolve()
        self.config_path = self.project_root / "data" / "config.json"
        self.images_dir = self.project_root / "data" / "images"
        self.fonts_dir = self.project_root / "data" / "fonts"
        self.output_dir = self.project_root / "output"
        self._lock = threading.RLock()
        self._ensure_dirs()
        if not self.config_path.exists():
            self._write_raw({"templates": {}})

    # ------------------------------------------------------------------ utils
    def _ensure_dirs(self) -> None:
        for d in (self.images_dir, self.fonts_dir, self.output_dir):
            d.mkdir(parents=True, exist_ok=True)

    def _read_raw(self) -> dict[str, Any]:
        with self._lock:
            try:
                with self.config_path.open("r", encoding="utf-8") as f:
                    data = json.load(f)
            except FileNotFoundError:
                data = {"templates": {}}
            except json.JSONDecodeError as e:
                raise StorageError(f"config.json is corrupted: {e}") from e
            if "templates" not in data or not isinstance(data["templates"], dict):
                data["templates"] = {}
            return data

    def _write_raw(self, data: dict[str, Any]) -> None:
        with self._lock:
            tmp_path = self.config_path.with_suffix(".json.tmp")
            with tmp_path.open("w", encoding="utf-8") as f:
                json.dump(data, f, ensure_ascii=False, indent=2)
            os.replace(tmp_path, self.config_path)

    def _now(self) -> str:
        return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

    # ------------------------------------------------------------------ images
    def save_image(self, name: str, image_bytes: bytes, ext: str) -> str:
        """Save background image for `name`; returns relative path."""
        ext = ext.lower()
        if ext not in ALLOWED_IMAGE_EXTS:
            raise StorageError(
                f"unsupported image extension '{ext}'; allowed: {sorted(ALLOWED_IMAGE_EXTS)}"
            )
        for old in self.images_dir.glob(f"{name}.*"):
            try:
                old.unlink()
            except OSError:
                pass
        dest = self.images_dir / f"{name}{ext}"
        with self._lock:
            dest.write_bytes(image_bytes)
        return f"data/images/{name}{ext}"

    def delete_image(self, rel_path: str) -> None:
        p = self.project_root / rel_path
        if p.exists() and p.is_file():
            try:
                p.unlink()
            except OSError:
                pass

    def image_abs_path(self, rel_path: str) -> Path:
        p = (self.project_root / rel_path).resolve()
        return p

    # ------------------------------------------------------------------ fonts
    def list_fonts(self) -> list[str]:
        if not self.fonts_dir.exists():
            return []
        names = []
        for p in sorted(self.fonts_dir.glob("*.ttf")):
            names.append(p.stem)
        return names

    # ------------------------------------------------------------------ templates
    def list_templates(self) -> list[TemplateSummary]:
        raw = self._read_raw()
        out: list[TemplateSummary] = []
        for name, data in raw["templates"].items():
            try:
                tpl = Template.model_validate(data)
            except Exception:
                continue
            out.append(
                TemplateSummary(
                    name=tpl.name,
                    background_image=tpl.background_image,
                    canvas=tpl.canvas,
                    updated_at=tpl.updated_at,
                )
            )
        out.sort(key=lambda s: s.name)
        return out

    def get_template(self, name: str) -> Template:
        raw = self._read_raw()
        if name not in raw["templates"]:
            raise StorageError(f"template '{name}' not found")
        return Template.model_validate(raw["templates"][name])

    def create_template(
        self,
        payload: TemplateCreate,
        image_bytes: bytes,
        image_ext: str,
    ) -> Template:
        if not NAME_PATTERN.fullmatch(payload.name):
            raise StorageError("invalid template name")
        raw = self._read_raw()
        if payload.name in raw["templates"]:
            raise StorageError(f"template '{payload.name}' already exists")

        rel_path = self.save_image(payload.name, image_bytes, image_ext)

        # Auto-detect canvas dimensions from the uploaded image if not provided.
        canvas = payload.canvas
        if canvas is None:
            try:
                w, h = probe_dimensions(image_bytes)
                canvas = CanvasConfig(width=w, height=h)
            except ImageProbeError as e:
                # Clean up the just-saved image; nothing else to do without dims
                self.delete_image(rel_path)
                raise StorageError(str(e)) from e
        # Clamp canvas size to model limits (in case caller provided odd values)
        if canvas.width > 8000 or canvas.height > 8000 or canvas.width < 1 or canvas.height < 1:
            self.delete_image(rel_path)
            raise StorageError("canvas dimensions out of range (1..8000)")

        now = self._now()
        tpl = Template(
            name=payload.name,
            background_image=rel_path,
            canvas=canvas,
            text=payload.text or TextConfig(),
            created_at=now,
            updated_at=now,
        )
        raw["templates"][payload.name] = tpl.model_dump()
        self._write_raw(raw)
        return tpl

    def update_template(
        self,
        name: str,
        patch: TemplateUpdate,
        image_bytes: bytes | None = None,
        image_ext: str | None = None,
    ) -> Template:
        raw = self._read_raw()
        if name not in raw["templates"]:
            raise StorageError(f"template '{name}' not found")
        current = Template.model_validate(raw["templates"][name])

        new_canvas = current.canvas
        if image_bytes is not None and image_ext is not None:
            self.delete_image(current.background_image)
            rel_path = self.save_image(name, image_bytes, image_ext)
            current = current.model_copy(update={"background_image": rel_path})

            # When image is replaced and caller didn't explicitly set new canvas,
            # auto-detect dimensions from the new image.
            if patch.canvas is None:
                try:
                    w, h = probe_dimensions(image_bytes)
                    new_canvas = CanvasConfig(width=w, height=h)
                except ImageProbeError as e:
                    raise StorageError(str(e)) from e
            else:
                new_canvas = patch.canvas
        elif patch.canvas is not None:
            new_canvas = patch.canvas

        if new_canvas.width > 8000 or new_canvas.height > 8000 or new_canvas.width < 1 or new_canvas.height < 1:
            raise StorageError("canvas dimensions out of range (1..8000)")

        update_kwargs: dict[str, Any] = {
            "updated_at": self._now(),
            "canvas": new_canvas,
        }
        if patch.text is not None:
            update_kwargs["text"] = patch.text

        new = current.model_copy(update=update_kwargs)
        raw["templates"][name] = new.model_dump()
        self._write_raw(raw)
        return new

    def delete_template(self, name: str) -> None:
        raw = self._read_raw()
        if name not in raw["templates"]:
            raise StorageError(f"template '{name}' not found")
        tpl = Template.model_validate(raw["templates"][name])
        self.delete_image(tpl.background_image)
        out_dir = self.output_dir / name
        if out_dir.exists():
            for child in out_dir.rglob("*"):
                if child.is_file():
                    try:
                        child.unlink()
                    except OSError:
                        pass
            for child in sorted(out_dir.glob("**/*"), reverse=True):
                if child.is_dir():
                    try:
                        child.rmdir()
                    except OSError:
                        pass
            try:
                out_dir.rmdir()
            except OSError:
                pass
        del raw["templates"][name]
        self._write_raw(raw)
