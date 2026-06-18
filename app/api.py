"""FastAPI router for templates and rendering."""
from __future__ import annotations

import io
import json
import logging
from pathlib import Path
from typing import Annotated, Optional

from fastapi import APIRouter, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, Response

from .models import (
    CanvasConfig,
    FontList,
    RenderBatchRequest,
    RenderBatchResponse,
    RenderRequest,
    RenderResponse,
    RenderedFile,
    Template,
    TemplateCreate,
    TemplateSummary,
    TemplateUpdate,
    TextConfig,
)
from .renderer import RenderError, Renderer
from .storage import ConfigStore, StorageError

log = logging.getLogger(__name__)

router = APIRouter()

# --- helpers ---------------------------------------------------------------

IMAGE_CONTENT_TYPES = {
    "image/png": ".png",
    "image/jpeg": ".jpg",
    "image/jpg": ".jpg",
    "image/webp": ".webp",
    "image/bmp": ".bmp",
    "image/x-ms-bmp": ".bmp",
}


def _store(request: Request) -> ConfigStore:
    return request.app.state.store


def _renderer(request: Request) -> Renderer:
    return request.app.state.renderer


def _to_response(path: Path, project_root: Path) -> RenderedFile:
    rel = path.relative_to(project_root).as_posix()
    return RenderedFile(
        path=rel,
        absolute_path=str(path.resolve()),
        url=f"/files/{rel}",
    )


def _http_from_storage_error(e: StorageError) -> HTTPException:
    msg = str(e)
    if "not found" in msg:
        return HTTPException(status_code=404, detail=msg)
    if "already exists" in msg:
        return HTTPException(status_code=409, detail=msg)
    return HTTPException(status_code=400, detail=msg)


def _http_from_render_error(e: RenderError) -> HTTPException:
    return HTTPException(status_code=400, detail=str(e))


# --- font listing ----------------------------------------------------------


@router.get("/api/fonts", response_model=FontList)
def list_fonts(request: Request) -> FontList:
    return FontList(fonts=_store(request).list_fonts())


# --- template CRUD ---------------------------------------------------------


@router.get("/api/templates", response_model=list[TemplateSummary])
def list_templates(request: Request) -> list[TemplateSummary]:
    return _store(request).list_templates()


@router.post("/api/templates", response_model=Template, status_code=201)
async def create_template(
    request: Request,
    image: Annotated[UploadFile, File(description="Background image")],
    config: Annotated[str, Form(description="JSON: {name, canvas?, text?}")],
) -> Template:
    store = _store(request)
    try:
        payload_dict = json.loads(config)
        payload = TemplateCreate.model_validate(payload_dict)
    except json.JSONDecodeError as e:
        raise HTTPException(status_code=400, detail=f"invalid config JSON: {e}") from e
    except Exception as e:
        raise HTTPException(status_code=422, detail=str(e)) from e

    ct = (image.content_type or "").lower()
    if ct not in IMAGE_CONTENT_TYPES:
        raise HTTPException(status_code=400, detail=f"unsupported content-type: {ct}")
    ext = IMAGE_CONTENT_TYPES[ct]
    body = await image.read()
    if not body:
        raise HTTPException(status_code=400, detail="empty image")
    try:
        return store.create_template(payload, body, ext)
    except StorageError as e:
        raise _http_from_storage_error(e) from e


@router.get("/api/templates/{name}", response_model=Template)
def get_template(name: str, request: Request) -> Template:
    try:
        return _store(request).get_template(name)
    except StorageError as e:
        raise _http_from_storage_error(e) from e


@router.put("/api/templates/{name}", response_model=Template)
async def update_template(
    name: str,
    request: Request,
    image: Annotated[Optional[UploadFile], File()] = None,
    config: Annotated[Optional[str], Form()] = None,
) -> Template:
    store = _store(request)
    patch: TemplateUpdate
    if config is not None:
        try:
            data = json.loads(config)
            patch = TemplateUpdate.model_validate(data)
        except json.JSONDecodeError as e:
            raise HTTPException(status_code=400, detail=f"invalid config JSON: {e}") from e
        except Exception as e:
            raise HTTPException(status_code=422, detail=str(e)) from e
    else:
        patch = TemplateUpdate()

    image_bytes: Optional[bytes] = None
    image_ext: Optional[str] = None
    if image is not None:
        ct = (image.content_type or "").lower()
        if ct not in IMAGE_CONTENT_TYPES:
            raise HTTPException(status_code=400, detail=f"unsupported content-type: {ct}")
        image_ext = IMAGE_CONTENT_TYPES[ct]
        image_bytes = await image.read()
        if not image_bytes:
            raise HTTPException(status_code=400, detail="empty image")

    try:
        return store.update_template(name, patch, image_bytes, image_ext)
    except StorageError as e:
        raise _http_from_storage_error(e) from e


@router.delete("/api/templates/{name}", status_code=204)
def delete_template(name: str, request: Request) -> Response:
    try:
        _store(request).delete_template(name)
    except StorageError as e:
        raise _http_from_storage_error(e) from e
    return Response(status_code=204)


# --- rendering -------------------------------------------------------------


@router.post("/api/templates/{name}/render", response_model=RenderResponse)
def render_one(name: str, payload: RenderRequest, request: Request) -> RenderResponse:
    store = _store(request)
    try:
        tpl = store.get_template(name)
        out_path = _renderer(request).render(tpl, payload.text)
    except StorageError as e:
        raise _http_from_storage_error(e) from e
    except RenderError as e:
        raise _http_from_render_error(e) from e
    return _to_response(out_path, store.project_root)


@router.post("/api/templates/{name}/render-batch", response_model=RenderBatchResponse)
def render_batch(
    name: str, payload: RenderBatchRequest, request: Request
) -> RenderBatchResponse:
    store = _store(request)
    try:
        tpl = store.get_template(name)
    except StorageError as e:
        raise _http_from_storage_error(e) from e
    renderer = _renderer(request)
    results: list[RenderedFile] = []
    for text in payload.texts:
        try:
            out_path = renderer.render(tpl, text)
        except RenderError as e:
            raise _http_from_render_error(e) from e
        results.append(_to_response(out_path, store.project_root))
    return RenderBatchResponse(paths=results)


@router.post("/api/templates/{name}/preview")
def render_preview(name: str, payload: RenderRequest, request: Request) -> Response:
    """Returns the PNG bytes for in-editor live preview."""
    store = _store(request)
    try:
        tpl = store.get_template(name)
        out_path = _renderer(request).render(tpl, payload.text)
    except StorageError as e:
        raise _http_from_storage_error(e) from e
    except RenderError as e:
        raise _http_from_render_error(e) from e
    data = out_path.read_bytes()
    return Response(content=data, media_type="image/png")
