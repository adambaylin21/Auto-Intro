"""Auto Intro — FastAPI entry point."""
from __future__ import annotations

import logging
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from app.api import router as api_router
from app.renderer import Renderer
from app.storage import ConfigStore

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
)
log = logging.getLogger("auto-intro")

PROJECT_ROOT = Path(__file__).resolve().parent


def create_app() -> FastAPI:
    app = FastAPI(
        title="Auto Intro",
        description="Template-based image generator with text overlay.",
        version="1.0.0",
    )

    store = ConfigStore(PROJECT_ROOT)
    renderer = Renderer(store)
    app.state.store = store
    app.state.renderer = renderer
    app.state.project_root = PROJECT_ROOT

    app.include_router(api_router)

    web_dir = PROJECT_ROOT / "web"
    if web_dir.exists():
        app.mount("/static", StaticFiles(directory=str(web_dir)), name="static")

        @app.get("/")
        def index() -> FileResponse:
            return FileResponse(web_dir / "index.html")

        @app.get("/editor")
        def editor_page() -> FileResponse:
            return FileResponse(web_dir / "editor.html")

    # Serve user assets (background images + rendered output) — restricted paths only.
    @app.get("/files/{full_path:path}")
    def serve_asset(full_path: str) -> FileResponse:
        # Only allow reading from data/images and output
        allowed_roots = [
            (PROJECT_ROOT / "data" / "images").resolve(),
            (PROJECT_ROOT / "output").resolve(),
        ]
        target = (PROJECT_ROOT / full_path).resolve()
        for root in allowed_roots:
            try:
                target.relative_to(root)
            except ValueError:
                continue
            if target.is_file():
                return FileResponse(target)
        raise HTTPException(status_code=404, detail="not found")

    return app


app = create_app()


if __name__ == "__main__":
    import uvicorn

    uvicorn.run("main:app", host="127.0.0.1", port=8000, reload=False)
