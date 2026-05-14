from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.core.config import get_settings
from app.db.session import init_db
from app.api.auth import router as auth_router
from app.api.audit import router as audit_router

settings = get_settings()


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Startup
    print("Initialising database tables...")
    await init_db()
    print("Database ready.")
    yield
    # Shutdown (nothing to clean up for now)


app = FastAPI(
    title="Appointment Scheduling AI",
    description="Multi-agent AI system for scheduling appointments across domains.",
    version="0.1.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # Tighten in production
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Routers
app.include_router(auth_router)
app.include_router(audit_router)


@app.get("/")
async def root():
    return {
        "service": "Appointment Scheduling AI",
        "status": "running",
        "docs": "/docs",
    }


@app.get("/health")
async def health():
    return {"status": "ok"}