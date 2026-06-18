"""Helpers for inspecting uploaded image bytes."""
from __future__ import annotations

import io

from PIL import Image, UnidentifiedImageError


class ImageProbeError(Exception):
    """Raised when we cannot read dimensions from an image blob."""


def probe_dimensions(image_bytes: bytes) -> tuple[int, int]:
    """Return (width, height) of the given image bytes. Raises ImageProbeError."""
    try:
        with Image.open(io.BytesIO(image_bytes)) as im:
            im.load()
            return im.size  # (width, height)
    except (UnidentifiedImageError, OSError, ValueError) as e:
        raise ImageProbeError(f"cannot read image dimensions: {e}") from e
