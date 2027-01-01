from fastapi import FastAPI
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from sqlalchemy.exc import SQLAlchemyError

from app.api_jobs import router as jobs_router
from app.api_input_versions import router as input_versions_router
from app.api_knowledge_jobs import router as knowledge_jobs_router
from app.api_document_inputs import router as document_inputs_router
from app.api_document_inputs import DocumentInputBodyLimitMiddleware
from app.api_profiles import router as profiles_router
from app.api_repo_jobs import router as repo_jobs_router
from app.api_repo_review import router as repo_review_router
from app.health import router as health_router

app = FastAPI(title="SkillProof AI", version="0.1.0")
app.include_router(health_router)
app.include_router(profiles_router)
app.include_router(repo_jobs_router)
app.include_router(repo_review_router)
app.include_router(jobs_router)
app.include_router(knowledge_jobs_router)
app.include_router(document_inputs_router)
app.include_router(input_versions_router)
app.add_middleware(DocumentInputBodyLimitMiddleware)


@app.exception_handler(SQLAlchemyError)
async def database_unavailable(_request, _exc: SQLAlchemyError) -> JSONResponse:
    """Do not expose SQL, credentials or connection failures in HTTP errors."""
    return JSONResponse({"detail": "Database unavailable"}, status_code=503)


class ApplicationInfo(BaseModel):
    name: str
    version: str


@app.get("/api/v1", response_model=ApplicationInfo)
def application_info() -> ApplicationInfo:
    """Application metadata, not a database readiness check."""
    return ApplicationInfo(name=app.title, version=app.version)
