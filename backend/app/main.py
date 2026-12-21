import logging
import time
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from slowapi import Limiter
from slowapi.util import get_remote_address
from slowapi.errors import RateLimitExceeded

from app.core.config import settings
from app.core.database import SessionLocal, engine, init_db, seed_default_plans
from app.modules.ai_coach.router import router as v1_ai_coach_router, chat_history_router as v1_chat_history_router
from app.modules.billing.router import router as v1_billing_router
from app.modules.goals.router import router as v1_goals_router
from app.modules.graph.router import router as v1_graph_router
from app.modules.mcp import create_mcp_asgi_app, mcp_server, router as v1_mcp_router
from app.modules.portfolio.router import router as v1_portfolio_router
from app.modules.profiles.router import router as v1_profiles_router
from app.modules.roadmaps.router import router as v1_roadmaps_router
from app.modules.skills.router import router as v1_skills_router
from app.modules.tasks.router import router as v1_tasks_router
from app.modules.vault.router import router as v1_vault_router
from app.routes.career import router as career_router
from app.routes.students import router as students_router
from app.routes.progress import router as progress_router
from app.routes.gap_analyzer import router as gap_analyzer_router
from app.routes.ai import router as ai_router
from app.routes.recommender import router as recommender_router
from app.utils.firebase import init_firebase_app

# ── Logging ────────────────────────────────────────────────────────────────
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)-8s [%(name)s] %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)
logger = logging.getLogger("levelup")

# ── Rate Limiter ───────────────────────────────────────────────────────────
limiter = Limiter(key_func=get_remote_address, default_limits=["60/minute"])

# ── Lifespan ───────────────────────────────────────────────────────────────
@asynccontextmanager
async def lifespan(app: FastAPI):
    init_firebase_app()
    await init_db(engine)
    await seed_default_plans(SessionLocal)
    logger.info("DBMS + Firebase initialized, %s is ready (%s)", settings.PROJECT_NAME, settings.ENV)
    async with mcp_server.session_manager.run():
        yield
    logger.info("Shutting down %s", settings.PROJECT_NAME)

app = FastAPI(
    title=settings.PROJECT_NAME,
    description="LevelUP – AI-powered self-study & career roadmap platform",
    version="3.0.0",
    lifespan=lifespan,
)

app.state.limiter = limiter

# ── Rate limit error handler ──────────────────────────────────────────────
@app.exception_handler(RateLimitExceeded)
async def rate_limit_handler(request: Request, exc: RateLimitExceeded):
    return JSONResponse(
        status_code=429,
        content={"detail": "Rate limit exceeded. Please try again later."},
    )

# ── Global exception handler ─────────────────────────────────────────────
@app.exception_handler(Exception)
async def global_exception_handler(request: Request, exc: Exception):
    logger.error("Unhandled error on %s %s: %s", request.method, request.url.path, exc, exc_info=True)
    return JSONResponse(
        status_code=500,
        content={"detail": "Internal server error"},
    )

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# ── Request logging middleware ─────────────────────────────────────────────
@app.middleware("http")
async def log_requests(request: Request, call_next):
    start = time.perf_counter()
    response = await call_next(request)
    duration_ms = (time.perf_counter() - start) * 1000
    logger.info(
        "%s %s %d %.0fms",
        request.method,
        request.url.path,
        response.status_code,
        duration_ms,
    )
    return response

# ── Routes ─────────────────────────────────────────────────────────────────
app.include_router(v1_profiles_router)
app.include_router(v1_skills_router)
app.include_router(v1_tasks_router)
app.include_router(v1_goals_router)
app.include_router(v1_roadmaps_router)
app.include_router(v1_billing_router)
app.include_router(v1_ai_coach_router)
app.include_router(v1_chat_history_router)
app.include_router(v1_portfolio_router)
app.include_router(v1_vault_router)
app.include_router(v1_graph_router)
app.include_router(v1_mcp_router)
app.include_router(career_router)
app.include_router(students_router)
app.include_router(progress_router)
app.include_router(gap_analyzer_router)
app.include_router(ai_router)
app.include_router(recommender_router)

@app.get("/")
def root():
    return {"app": settings.PROJECT_NAME, "env": settings.ENV, "status": "running"}


@app.get("/health")
def health():
    return {"status": "healthy"}


# Mount stateless Streamable HTTP MCP endpoint (/mcp) AFTER FastAPI routes
app.mount("/", create_mcp_asgi_app())
