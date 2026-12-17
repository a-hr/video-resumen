"""Montaje de la API: seguridad local, errores, rutas bajo /api y la web compilada en «/»."""

from __future__ import annotations

import mimetypes
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from urllib.parse import urlsplit

from fastapi import FastAPI, Request
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from starlette.middleware.trustedhost import TrustedHostMiddleware
from starlette.types import ASGIApp, Receive, Scope, Send

from resumen.core import paths
from resumen.core.errors import UserError
from resumen.core.folder_dialog import close_dialog

from .routes import album, files, folders, jobs, music, trips, video

LOCAL_HOSTS = ["127.0.0.1", "localhost", "testserver"]  # «testserver»: el cliente de los tests
READ_ONLY = {"GET", "HEAD", "OPTIONS"}


class LocalOriginMiddleware:
    """Solo la propia web puede pedir cambios: cualquier página abierta en el navegador alcanza 127.0.0.1."""

    def __init__(self, app: ASGIApp):
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] == "http" and scope["method"] not in READ_ONLY:
            origin = Request(scope).headers.get("origin")
            if origin is not None and urlsplit(origin).hostname not in LOCAL_HOSTS:
                denied = JSONResponse({"detail": "Petición rechazada: viene de otra página web"}, status_code=403)
                return await denied(scope, receive, send)
        await self.app(scope, receive, send)


class Web(StaticFiles):
    """La web compilada. La página se vuelve a pedir siempre: si no, tras actualizar la app se vería la vieja."""

    def file_response(self, full_path, *args, **kwargs):
        response = super().file_response(full_path, *args, **kwargs)
        if isinstance(response, FileResponse) and str(full_path).endswith(".html"):
            response.headers["Cache-Control"] = "no-cache"
        return response


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    """Al arrancar, crea las carpetas que falten (en un clon recién hecho no hay ninguna); las que hay no se tocan.
    Al parar, cierra la ventana de elegir carpeta si se quedó abierta."""
    for folder in (paths.SAMPLES, paths.MUSIC, paths.CACHE, paths.OUTPUT):
        if not folder.is_symlink():  # un enlace a un disco sin conectar también «no existe»
            folder.mkdir(parents=True, exist_ok=True)
    yield
    close_dialog()


async def explain(request: Request, error: Exception) -> JSONResponse:
    return JSONResponse({"detail": str(error)}, status_code=400)


def create_app(web: bool = True) -> FastAPI:
    app = FastAPI(
        title="Vídeo-resumen y álbum",
        docs_url="/api/docs",
        redoc_url=None,
        openapi_url="/api/openapi.json",
        lifespan=lifespan,
    )
    app.add_middleware(LocalOriginMiddleware)
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=LOCAL_HOSTS)
    app.add_exception_handler(UserError, explain)
    for routes in (folders, trips, video, music, jobs, files, album):
        app.include_router(routes.router)
    if web and paths.WEB.is_dir():  # el último: se queda con todo lo que no sea de la API
        # En Windows los tipos salen del registro, donde «.js» puede ser texto: el navegador no ejecutaría la web
        mimetypes.add_type("text/javascript", ".js")
        mimetypes.add_type("text/css", ".css")
        app.mount("/", Web(directory=paths.WEB, html=True), name="web")
    return app


def dev_app() -> FastAPI:
    """Solo la API: en desarrollo la web la sirve Vite, y una compilada antes confundiría."""
    return create_app(web=False)


app = create_app()
