from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from pathlib import Path
from app.database import init_db
from config.settings import settings
from app.routes import subjects, questions, quiz, stats, wrong_book, sources, auth, video, materials, review, agent_admin, upload


@asynccontextmanager
async def lifespan(app: FastAPI):
    await init_db()
    # Run migrations on startup
    _run_migrations()
    yield


def _run_migrations():
    """Apply any pending schema migrations."""
    migrations = [
        "migrate_add_related_question_ids.py",
        "migrate_add_agent_traces.py",
    ]
    base = Path(__file__).resolve().parent.parent / "scripts"
    for m in migrations:
        try:
            mpath = base / m
            if mpath.exists():
                import runpy
                runpy.run_path(str(mpath))
        except Exception:
            pass


app = FastAPI(
    title=settings.app_name,
    version=settings.app_version,
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# API routes
app.include_router(auth.router)
app.include_router(subjects.router)
app.include_router(questions.router)
app.include_router(quiz.router)
app.include_router(stats.router)
app.include_router(wrong_book.router)
app.include_router(sources.router)
app.include_router(video.router)
app.include_router(materials.router)
app.include_router(review.router)
app.include_router(agent_admin.router)
app.include_router(upload.router)


@app.get("/api/v1/health")
async def health_check():
    return {"status": "ok", "version": settings.app_version}


# Serve question images and screenshots statically
images_dir = Path(__file__).resolve().parent.parent.parent / "_local" / "工程材料_复习资料" / "images"
if images_dir.exists():
    app.mount("/api/v1/images/questions", StaticFiles(directory=str(images_dir)), name="question_images")

output_dir = Path(settings.output_dir)
if output_dir.exists():
    app.mount("/api/v1/images/screenshots", StaticFiles(directory=str(output_dir)), name="screenshots")

# Serve frontend static files if built
frontend_dist = Path(__file__).resolve().parent.parent.parent / "frontend" / "dist"
if frontend_dist.exists():
    app.mount("/", StaticFiles(directory=str(frontend_dist), html=True), name="frontend")
