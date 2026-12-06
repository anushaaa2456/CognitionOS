from contextlib import asynccontextmanager
import os

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.routers import academic, assessments, auth, cognitive, documents, planning, pyq, rag, workspace
from app.core.config import settings
from app.db.base import Base
from app.db.session import engine
import app.models.entities  # noqa: F401


@asynccontextmanager
async def lifespan(fastapi_app: FastAPI):
    """Ensure SQLAlchemy schema exists in serverless/managed Postgres deployments."""
    if not os.environ.get("PYTEST_CURRENT_TEST") and not fastapi_app.dependency_overrides:
        Base.metadata.create_all(bind=engine)
    yield


app = FastAPI(
    title=settings.app_name,
    version="0.1.0",
    description="CognitionOS Adaptive Academic Intelligence & Examination Preparation API",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/health")
@app.get(f"{settings.api_v1_prefix}/health")
def health():
    return {"status": "ok", "service": "cognitionos-api"}


app.include_router(auth.router, prefix=settings.api_v1_prefix)
app.include_router(academic.router, prefix=settings.api_v1_prefix)
app.include_router(documents.router, prefix=settings.api_v1_prefix)
app.include_router(pyq.router, prefix=settings.api_v1_prefix)
app.include_router(assessments.router, prefix=settings.api_v1_prefix)
app.include_router(planning.router, prefix=settings.api_v1_prefix)
app.include_router(cognitive.router, prefix=settings.api_v1_prefix)
app.include_router(workspace.router, prefix=settings.api_v1_prefix)
app.include_router(rag.router, prefix=settings.api_v1_prefix)
