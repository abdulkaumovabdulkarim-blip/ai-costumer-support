import asyncio
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from app.api.errors import register_exception_handlers
from app.api.routes import analytics, chat, conversations, escalations, faq, health, products, store
from app.config import get_settings
from app.db.seed import seed_database
from app.db.session import dispose_engine, get_session_factory, init_db
from app.logging_config import setup_logging

STATIC_DIR = Path(__file__).parent / "static"

_init_lock = asyncio.Lock()
_initialized = False


async def _ensure_initialized() -> None:
    global _initialized
    if _initialized:
        return
    async with _init_lock:
        if _initialized:
            return
        settings = get_settings()
        setup_logging(settings.log_level)
        await init_db()
        # Auto-seed only when running local/demo SQLite with empty DB
        if settings.database_url.startswith("sqlite"):
            factory = get_session_factory()
            async with factory() as session:
                await seed_database(session, include_demo_conversations=True)
        _initialized = True


@asynccontextmanager
async def lifespan(_app: FastAPI):
    await _ensure_initialized()
    yield
    await dispose_engine()


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(
        title=f"{settings.store_name} — AI Customer Support API",
        description=(
            "E-commerce AI support backend powered by FastAPI, SQLAlchemy (async), "
            "Aiogram v3, and strict database-grounding anti-hallucination guardrails."
        ),
        version=settings.app_version,
        lifespan=lifespan,
    )

    @app.middleware("http")
    async def ensure_db_ready(request: Request, call_next):
        if request.url.path.startswith("/api/"):
            await _ensure_initialized()
        return await call_next(request)

    register_exception_handlers(app)

    app.include_router(health.router)
    app.include_router(store.router)
    app.include_router(products.router)
    app.include_router(faq.router)
    app.include_router(conversations.router)
    app.include_router(escalations.router)
    app.include_router(chat.router)
    app.include_router(analytics.router)

    if STATIC_DIR.exists():
        app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")

    @app.get("/", include_in_schema=False)
    async def serve_landing() -> FileResponse:
        return FileResponse(STATIC_DIR / "landing.html")

    @app.get("/design/{option}", include_in_schema=False)
    async def serve_design_option(option: str) -> FileResponse:
        pages = {"a": "landing.html", "b": "design-b.html", "c": "design-c.html"}
        return FileResponse(STATIC_DIR / pages.get(option.lower(), "landing.html"))

    @app.get("/demo", include_in_schema=False)
    async def serve_demo() -> FileResponse:
        return FileResponse(STATIC_DIR / "demo.html")

    @app.get("/setup", include_in_schema=False)
    async def serve_setup() -> FileResponse:
        return FileResponse(STATIC_DIR / "setup.html")

    @app.get("/favicon.png", include_in_schema=False)
    @app.get("/favicon.ico", include_in_schema=False)
    async def favicon() -> FileResponse:
        return FileResponse(STATIC_DIR / "favicon.png", media_type="image/png")

    return app


app = create_app()
